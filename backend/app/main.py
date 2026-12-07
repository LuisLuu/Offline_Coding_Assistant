from __future__ import annotations

import asyncio
import base64
import io
import json
import os
import shutil
import subprocess
import uuid
import zipfile
from pathlib import Path
from typing import Any

import httpx
from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.db.store import AuditStore
from app.llm.client import LocalLLMClient
from app.pipeline.orchestrator import AuditPipeline
from app.stage2.architect import Stage2ArchitectRunner
from app.system.hardware import analyze_hardware

APP_ROOT = Path(__file__).resolve().parents[2]
WORKSPACES_DIR = APP_ROOT / "workspaces"
CONFIG_DIR = APP_ROOT / "config"
ENGINE_DIR = APP_ROOT / "engine"
MODELS_DIR = APP_ROOT / "models-active"
LOGS_DIR = APP_ROOT / "logs"
ROUTER_URL = os.environ.get("LLM_ROUTER_URL", "http://127.0.0.1:8081").rstrip("/")

for _d in (WORKSPACES_DIR, CONFIG_DIR, MODELS_DIR, LOGS_DIR):
    _d.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Local Coding Office API", version="1.3.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

store = AuditStore()
orchestrator = AuditPipeline(store)


class LocalAuditRequest(BaseModel):
    repo_path: str


class RenameAuditRequest(BaseModel):
    project_name: str


class QARequest(BaseModel):
    question: str
    model: str = "architect"
    pinned_files: list[str] = []
    attachment_ids: list[str] = []


class UnloadRequest(BaseModel):
    model: str


class PreferencesRequest(BaseModel):
    include_tldr: bool = True
    include_code_fixes: bool = True
    tone: str = "balanced"
    custom_instructions: str = ""


class SaveModelsIniRequest(BaseModel):
    content: str


def _find_llama_server() -> Path | None:
    base = ENGINE_DIR / "llama-cpp"
    direct = base / "llama-server.exe"
    if direct.is_file():
        return direct
    if base.exists():
        for p in base.rglob("llama-server.exe"):
            if p.is_file():
                return p
    return None


def _find_tool(exe_name: str) -> Path | None:
    local = ENGINE_DIR / "tools" / exe_name
    if local.is_file():
        return local
    found = shutil.which(exe_name)
    return Path(found) if found else None


async def _probe_router() -> dict[str, Any]:
    cfg = store.get_llm_config()
    if cfg.get("mode") == "external" and cfg.get("base_url"):
        return {
            "url": cfg["base_url"],
            "online": True,
            "mode": "external",
            "provider": cfg.get("provider_preset", "custom"),
            "models": [
                {"id": f"scout -> {cfg.get('scout_model', '')}", "status": "external"},
                {"id": f"architect -> {cfg.get('architect_model', '')}", "status": "external"},
            ],
            "error": None,
        }
    return await _probe_local_router()


async def _probe_local_router() -> dict[str, Any]:
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            r = await client.get(f"{ROUTER_URL}/models")
            r.raise_for_status()
            payload = r.json()
        models = []
        for m in payload.get("data", []):
            st = m.get("status")
            status_val = st.get("value", "unknown") if isinstance(st, dict) else str(st or "unknown")
            models.append({"id": m.get("id", "unknown"), "status": status_val})
        return {"url": ROUTER_URL, "online": True, "models": models, "error": None}
    except Exception as exc:
        return {"url": ROUTER_URL, "online": False, "models": [], "error": str(exc)}


_HW_CACHE: dict[str, Any] | None = None


def _check_gguf_file(path: Path, expected_gb: float | None = None) -> dict[str, Any]:
    actual_gb = round(path.stat().st_size / (1024**3), 2)
    valid_magic = False
    try:
        with path.open("rb") as fh:
            valid_magic = fh.read(4) == b"GGUF"
    except Exception:
        valid_magic = False

    if not valid_magic or actual_gb < 0.05:
        status = "corrupt"
    elif expected_gb and actual_gb < expected_gb * 0.85:
        status = "incomplete"
    else:
        status = "ok"

    return {
        "name": path.name,
        "expected_gb": expected_gb,
        "actual_gb": actual_gb,
        "present": True,
        "valid_magic": valid_magic,
        "status": status,
    }


async def _build_preflight(hw_report: dict[str, Any] | None = None) -> dict[str, Any]:
    llama_dir = ENGINE_DIR / "llama-cpp"
    llama_exe = _find_llama_server()
    ini_path = CONFIG_DIR / "models.ini"
    ini_txt_mistake = (CONFIG_DIR / "models.ini.txt").is_file()
    unextracted_zips = (
        sorted(z.name for z in llama_dir.glob("*.zip"))
        if (not llama_exe and llama_dir.exists())
        else []
    )

    partial_exts = (".crdownload", ".part", ".tmp", ".download")
    partial_downloads = (
        sorted(f.name for f in MODELS_DIR.iterdir() if f.is_file() and f.name.lower().endswith(partial_exts))
        if MODELS_DIR.exists()
        else []
    )

    rec_models = (hw_report or {}).get("recommended_models") or []
    rec_by_name = {m["name"]: float(m.get("size_gb") or 0) for m in rec_models}
    present_ggufs = {f.name: f for f in MODELS_DIR.glob("*.gguf")} if MODELS_DIR.exists() else {}

    model_checks: list[dict[str, Any]] = []
    for m in rec_models:
        name = m["name"]
        exp_gb = float(m.get("size_gb") or 0)
        if name in present_ggufs:
            model_checks.append(_check_gguf_file(present_ggufs[name], exp_gb))
        else:
            model_checks.append(
                {
                    "name": name,
                    "expected_gb": exp_gb,
                    "actual_gb": 0.0,
                    "present": False,
                    "valid_magic": False,
                    "status": "missing",
                }
            )
    for name, fp in sorted(present_ggufs.items()):
        if name not in rec_by_name:
            model_checks.append(_check_gguf_file(fp, None))

    warnings: list[dict[str, str]] = []
    root_str = str(APP_ROOT)
    root_lower = root_str.lower()

    # 1. Cloud-synced folder hazard
    for cloud in ("onedrive", "dropbox", "google drive", "icloud"):
        if cloud in root_lower:
            warnings.append(
                {
                    "level": "error",
                    "title": f"Installed inside cloud-synced folder ({cloud})",
                    "detail": "Cloud sync locks node_modules and SQLite files and can break npm. Move the project to a local folder like C:/Offline_Coding_Assistant or D:/Offline_Coding_Assistant.",
                }
            )
            break

    # 2. Non-ASCII path hazard
    if not root_str.isascii():
        warnings.append(
            {
                "level": "warning",
                "title": "Folder path contains non-ASCII characters",
                "detail": f"Accented or special characters in '{root_str}' can trip Windows batch/PowerShell scripts. Use a simple ASCII path if you hit launch errors.",
            }
        )

    # 3. Drive filesystem & disk space check
    install_drive = APP_ROOT.drive.upper() if APP_ROOT.drive else ""
    drive_info = next(
        (d for d in ((hw_report or {}).get("drives") or []) if d.get("drive", "").upper() == install_drive),
        None,
    )
    if drive_info:
        fs = str(drive_info.get("fs") or "").upper()
        if fs == "FAT32":
            warnings.append(
                {
                    "level": "error",
                    "title": f"Drive {install_drive} is formatted as FAT32",
                    "detail": "FAT32 cannot store files larger than 4 GB, so GGUF models will fail to save. Move this project to an NTFS drive.",
                }
            )
        elif fs and fs != "NTFS":
            warnings.append(
                {
                    "level": "warning",
                    "title": f"Drive {install_drive} uses {fs} (external or non-NTFS drive)",
                    "detail": "Running from an external/exFAT drive slows down model loading and can corrupt the local SQLite database if unplugged while running. An internal NTFS drive is recommended.",
                }
            )
        needed_gb = round(sum(float(m.get("size_gb") or 0) for m in rec_models if m["name"] not in present_ggufs), 1)
        free_gb = float(drive_info.get("free_gb") or 0)
        if needed_gb > 0 and free_gb < needed_gb + 2.0:
            warnings.append(
                {
                    "level": "error",
                    "title": f"Low disk space on {install_drive} ({free_gb} GB free)",
                    "detail": f"Remaining recommended models need ~{needed_gb} GB plus 2 GB headroom. Free up space or move the project to a drive with more room.",
                }
            )

    # 4. Unextracted llama.cpp zip
    if unextracted_zips:
        warnings.append(
            {
                "level": "warning",
                "title": "Unextracted llama.cpp archive found",
                "detail": f"Found {', '.join(unextracted_zips)} inside engine/llama-cpp/. Right-click and Extract All so llama-server.exe is unpacked.",
            }
        )

    # 5. Notepad models.ini.txt mistake
    if not ini_path.is_file() and ini_txt_mistake:
        warnings.append(
            {
                "level": "warning",
                "title": "Found config/models.ini.txt instead of models.ini",
                "detail": "Windows Notepad added a hidden .txt extension. Click 'Save models.ini Automatically' below to write the proper file.",
            }
        )

    # 6. Partial downloads in models-active
    if partial_downloads:
        warnings.append(
            {
                "level": "warning",
                "title": "Incomplete download detected in models-active/",
                "detail": f"Found partial file(s): {', '.join(partial_downloads)}. Wait for your browser download to finish completely.",
            }
        )

    # 7. Corrupt or half-downloaded GGUFs
    for mc in model_checks:
        if mc["status"] == "corrupt":
            warnings.append(
                {
                    "level": "error",
                    "title": f"Invalid or corrupt GGUF file: {mc['name']}",
                    "detail": f"File is {mc['actual_gb']} GB and does not start with a valid GGUF header (often caused by saving a webpage instead of the direct download link). Delete it and re-download using the button below.",
                }
            )
        elif mc["status"] == "incomplete":
            warnings.append(
                {
                    "level": "error",
                    "title": f"Half-downloaded model: {mc['name']}",
                    "detail": f"File is only {mc['actual_gb']} GB (expected ~{mc['expected_gb']} GB). Delete the partial file and re-download it completely.",
                }
            )

    # 8. Stale model paths inside models.ini (e.g. user moved project folder)
    stale_ini_paths: list[str] = []
    if ini_path.is_file():
        for line in ini_path.read_text(encoding="utf-8-sig", errors="ignore").splitlines():
            s = line.strip()
            if s.lower().startswith(("model =", "model=")):
                val = s.split("=", 1)[1].strip().strip('"')
                if val and not Path(val).is_file():
                    stale_ini_paths.append(val)
    if stale_ini_paths:
        warnings.append(
            {
                "level": "warning",
                "title": "models.ini points to missing model file path(s)",
                "detail": f"Path not found on disk: {stale_ini_paths[0]}. If you moved or renamed the project folder, click 'Save models.ini Automatically' below to update the paths.",
            }
        )

    router = await _probe_router()
    return {
        "install_root": root_str,
        "llama_server_found": llama_exe is not None,
        "llama_server_path": str(llama_exe) if llama_exe else None,
        "models_ini_found": ini_path.is_file() and ini_path.stat().st_size > 0,
        "models_ini_path": str(ini_path),
        "stale_ini_paths": stale_ini_paths,
        "gguf_files": sorted(present_ggufs.keys()),
        "model_checks": model_checks,
        "warnings": warnings,
        "router_online": router["online"],
        "router_models": router["models"],
        "router_error": router["error"],
        "trivy_found": _find_tool("trivy.exe") is not None,
        "gitleaks_found": _find_tool("gitleaks.exe") is not None,
    }


def _storage_vitals() -> list[dict[str, Any]]:
    install_drive = APP_ROOT.drive.upper() if APP_ROOT.drive else "C:"
    drives_to_check = [(install_drive, "Install Drive")]
    for d, role in (("C:", "OS Drive"), ("D:", "Workspace Drive"), ("F:", "Cold Vault")):
        if d != install_drive and Path(f"{d}\\").exists():
            drives_to_check.append((d, role))
    out: list[dict[str, Any]] = []
    for d, role in drives_to_check:
        root_p = Path(f"{d}\\")
        if not root_p.exists():
            out.append({"drive": d, "role": role, "present": False})
            continue
        usage = shutil.disk_usage(root_p)
        total_gb = round(usage.total / (1024**3), 1)
        used_gb = round(usage.used / (1024**3), 1)
        free_gb = round(usage.free / (1024**3), 1)
        used_pct = round((usage.used / usage.total) * 100, 1) if usage.total else 0.0
        out.append(
            {
                "drive": d,
                "role": role,
                "present": True,
                "total_gb": total_gb,
                "used_gb": used_gb,
                "free_gb": free_gb,
                "used_pct": used_pct,
            }
        )
    return out


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/system/vitals")
async def get_system_vitals() -> dict[str, Any]:
    router = await _probe_router()
    audits = store.list_audits()
    counts = {
        "total": len(audits),
        "completed": sum(1 for a in audits if a["status"] == "completed"),
        "running": sum(1 for a in audits if a["status"] in ("queued", "running")),
        "failed": sum(1 for a in audits if a["status"] == "failed"),
    }
    return {
        "backend": "ok",
        "llm_router": router,
        "scanners": {
            "trivy": _find_tool("trivy.exe") is not None,
            "gitleaks": _find_tool("gitleaks.exe") is not None,
        },
        "storage": _storage_vitals(),
        "audits": counts,
    }


@app.post("/api/system/unload")
async def unload_model(req: UnloadRequest) -> dict[str, Any]:
    llm = LocalLLMClient.from_store(store)
    ok = await llm.unload_model(req.model)
    return {"ok": ok}


@app.get("/api/system/preferences")
async def get_preferences() -> dict[str, Any]:
    return store.get_preferences()


@app.put("/api/system/preferences")
async def save_preferences(req: PreferencesRequest) -> dict[str, Any]:
    return store.save_preferences(req.model_dump())


@app.get("/api/system/onboarding")
async def get_onboarding(refresh: bool = False) -> dict[str, Any]:
    global _HW_CACHE
    if _HW_CACHE is None or refresh:
        _HW_CACHE = analyze_hardware()
    report = dict(_HW_CACHE)
    report["preflight"] = await _build_preflight(report)
    return report


@app.post("/api/system/save-models-ini")
async def save_models_ini(req: SaveModelsIniRequest) -> dict[str, Any]:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    ini_path = CONFIG_DIR / "models.ini"
    clean = req.content.replace("\r\n", "\n").lstrip("\ufeff")
    ini_path.write_text(clean, encoding="utf-8")
    return {"ok": True, "path": str(ini_path)}


@app.post("/api/system/restart-router")
async def restart_router() -> dict[str, Any]:
    llama_exe = _find_llama_server()
    ini_path = CONFIG_DIR / "models.ini"
    if not llama_exe:
        raise HTTPException(
            status_code=400,
            detail=f"llama-server.exe not found under {ENGINE_DIR / 'llama-cpp'}",
        )
    if not ini_path.is_file():
        raise HTTPException(status_code=400, detail=f"models.ini not found at {ini_path}")

    raw = ini_path.read_text(encoding="utf-8-sig")
    ini_path.write_text(raw, encoding="utf-8")

    kill_cmd = (
        "Get-NetTCPConnection -LocalPort 8081 -State Listen -ErrorAction SilentlyContinue "
        "| ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }"
    )
    subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", kill_cmd],
        capture_output=True,
    )
    await asyncio.sleep(0.8)

    out_log = open(LOGS_DIR / "router.log", "wb")
    err_log = open(LOGS_DIR / "router.err.log", "wb")
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.Popen(
        [
            str(llama_exe),
            "--models-preset",
            str(ini_path),
            "--models-max",
            "1",
            "--host",
            "127.0.0.1",
            "--port",
            "8081",
        ],
        cwd=str(llama_exe.parent),
        stdout=out_log,
        stderr=err_log,
        creationflags=creationflags,
    )

    for _ in range(10):
        await asyncio.sleep(0.6)
        router = await _probe_router()
        if router["online"]:
            return {"ok": True, "router": router}

    router = await _probe_router()
    return {"ok": False, "router": router}


def _schedule_stop(wipe: bool = False) -> None:
    launcher = ENGINE_DIR / "launcher.ps1"
    wipe_part = ""
    if wipe:
        wipe_part = (
            f"Remove-Item -Recurse -Force '{APP_ROOT / 'data'}','{APP_ROOT / 'workspaces'}','{APP_ROOT / 'logs'}' "
            "-ErrorAction SilentlyContinue; "
        )
    cmd = f"Start-Sleep -Milliseconds 600; & '{launcher}' -Action stop; {wipe_part}"
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.Popen(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", cmd],
        creationflags=creationflags,
    )


@app.post("/api/system/shutdown")
async def shutdown_app(background_tasks: BackgroundTasks) -> dict[str, bool]:
    background_tasks.add_task(_schedule_stop, False)
    return {"ok": True}


@app.post("/api/system/wipe-shutdown")
async def wipe_shutdown_app(background_tasks: BackgroundTasks) -> dict[str, bool]:
    background_tasks.add_task(_schedule_stop, True)
    return {"ok": True}


@app.get("/api/audits")
async def list_audits() -> dict[str, Any]:
    return {"audits": store.list_audits()}


@app.get("/api/audits/{audit_id}")
async def get_audit(audit_id: str) -> dict[str, Any]:
    audit = store.get_audit(audit_id)
    if not audit:
        raise HTTPException(status_code=404, detail="Audit not found")
    return audit


@app.patch("/api/audits/{audit_id}")
async def rename_audit(audit_id: str, req: RenameAuditRequest) -> dict[str, Any]:
    audit = store.get_audit(audit_id)
    if not audit:
        raise HTTPException(status_code=404, detail="Audit not found")
    store.rename_audit(audit_id, req.project_name)
    return {"ok": True, "project_name": req.project_name.strip()}


@app.delete("/api/audits/{audit_id}")
async def delete_audit(audit_id: str) -> dict[str, bool]:
    audit = store.get_audit(audit_id)
    if not audit:
        raise HTTPException(status_code=404, detail="Audit not found")
    store.delete_audit(audit_id)
    ws_dir = WORKSPACES_DIR / audit_id
    if ws_dir.exists():
        shutil.rmtree(ws_dir, ignore_errors=True)
    return {"ok": True}


@app.post("/api/audits/{audit_id}/rerun")
async def rerun_audit(audit_id: str, background_tasks: BackgroundTasks) -> dict[str, Any]:
    audit = store.get_audit(audit_id)
    if not audit:
        raise HTTPException(status_code=404, detail="Audit not found")
    repo_path = Path(audit["repo_path"])
    if not repo_path.exists():
        raise HTTPException(status_code=400, detail=f"Repo path no longer exists: {repo_path}")
    store.reset_audit_for_rerun(audit_id)
    background_tasks.add_task(orchestrator.run_audit, audit_id, repo_path)
    return {"ok": True, "audit_id": audit_id}


@app.post("/api/audits/local")
async def start_local_audit(
    req: LocalAuditRequest, background_tasks: BackgroundTasks
) -> dict[str, str]:
    repo_path = Path(req.repo_path).expanduser().resolve()
    if not repo_path.exists() or not repo_path.is_dir():
        raise HTTPException(status_code=400, detail=f"Directory not found: {req.repo_path}")
    audit_id = uuid.uuid4().hex[:12]
    store.create_audit(audit_id, str(repo_path), repo_path.name)
    background_tasks.add_task(orchestrator.run_audit, audit_id, repo_path)
    return {"audit_id": audit_id}


@app.post("/api/audits/upload")
async def start_upload_audit(
    background_tasks: BackgroundTasks,
    files: list[UploadFile] = File(...),
    reports: str = Form(default=""),
) -> dict[str, str]:
    if not files:
        raise HTTPException(status_code=400, detail="No files uploaded")
    audit_id = uuid.uuid4().hex[:12]
    target_dir = WORKSPACES_DIR / audit_id
    target_dir.mkdir(parents=True, exist_ok=True)

    project_name = f"upload-{audit_id[:6]}"
    if len(files) == 1 and (files[0].filename or "").lower().endswith(".zip"):
        raw = await files[0].read()
        project_name = Path(files[0].filename or project_name).stem
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            for member in zf.infolist():
                if member.is_dir():
                    continue
                rel = Path(member.filename)
                if rel.is_absolute() or ".." in rel.parts:
                    continue
                dest = (target_dir / rel).resolve()
                if not str(dest).startswith(str(target_dir.resolve())):
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(zf.read(member))
    else:
        first_name = files[0].filename or ""
        if "/" in first_name:
            project_name = first_name.split("/", 1)[0]
        for f in files:
            rel_str = (f.filename or "file").replace("\\", "/").lstrip("/")
            rel = Path(rel_str)
            if ".." in rel.parts:
                continue
            dest = (target_dir / rel).resolve()
            if not str(dest).startswith(str(target_dir.resolve())):
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(await f.read())

    store.create_audit(audit_id, str(target_dir), project_name)
    selected = [r.strip() for r in reports.split(",") if r.strip()]
    background_tasks.add_task(orchestrator.run_audit, audit_id, target_dir, selected)
    return {"audit_id": audit_id}


@app.get("/api/audits/{audit_id}/events")
async def audit_events(audit_id: str) -> StreamingResponse:
    return StreamingResponse(orchestrator.subscribe(audit_id), media_type="text/event-stream")


@app.get("/api/audits/{audit_id}/export")
async def export_audit(audit_id: str) -> StreamingResponse:
    audit = store.get_audit(audit_id)
    if not audit:
        raise HTTPException(status_code=404, detail="Audit not found")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, content in (audit.get("reports") or {}).items():
            zf.writestr(name, content)
        if audit.get("dossier"):
            zf.writestr("DOSSIER.json", json.dumps(audit["dossier"], indent=2))
    buf.seek(0)
    filename = f"{audit['project_name']}_audit.zip"
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/audits/{audit_id}/attachments")
async def list_attachments(audit_id: str) -> dict[str, Any]:
    return {"attachments": store.list_attachments(audit_id)}


@app.post("/api/audits/{audit_id}/attachments")
async def upload_attachment(audit_id: str, file: UploadFile = File(...)) -> dict[str, Any]:
    audit = store.get_audit(audit_id)
    if not audit:
        raise HTTPException(status_code=404, detail="Audit not found")
    att_id = uuid.uuid4().hex[:10]
    att_dir = WORKSPACES_DIR / audit_id / "_attachments"
    att_dir.mkdir(parents=True, exist_ok=True)
    fname = Path(file.filename or "attachment").name
    dest = att_dir / f"{att_id}_{fname}"
    data = await file.read()
    dest.write_bytes(data)

    mime = file.content_type or "application/octet-stream"
    kind = "image" if mime.startswith("image/") else "pdf" if fname.lower().endswith(".pdf") else "file"
    extracted = ""
    if kind == "pdf":
        try:
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(data))
            extracted = "\n\n".join((p.extract_text() or "") for p in reader.pages)[:12000]
        except Exception as exc:
            extracted = f"[PDF text extraction failed: {exc}]"

    return store.add_attachment(att_id, audit_id, fname, kind, mime, str(dest), extracted)


@app.delete("/api/audits/{audit_id}/attachments/{att_id}")
async def delete_attachment(audit_id: str, att_id: str) -> dict[str, bool]:
    store.delete_attachment(audit_id, att_id)
    return {"ok": True}


def _require_ready_audit(audit_id: str) -> dict[str, Any]:
    audit = store.get_audit(audit_id)
    if not audit:
        raise HTTPException(status_code=404, detail="Audit not found")
    if not audit.get("dossier"):
        raise HTTPException(status_code=400, detail="Audit dossier not ready yet")
    return audit


@app.post("/api/audits/{audit_id}/qa")
async def ask_question(audit_id: str, req: QARequest) -> dict[str, Any]:
    audit = _require_ready_audit(audit_id)
    llm = LocalLLMClient.from_store(store)
    runner = Stage2ArchitectRunner(llm, model_id=req.model or "architect")
    import asyncio
    from app.stage2.compactor import build_qa_memory, maybe_compact_qa
    memory_block, recent_turns = build_qa_memory(store, audit_id)
    store.add_qa_message(audit_id, "user", req.question)
    try:
        answer, refs = await runner.answer_question(
            repo_root=Path(audit["repo_path"]),
            dossier_dict=audit["dossier"],
            reports=audit.get("reports") or {},
            question=req.question,
            model_override=req.model or "architect",
            pinned_files=req.pinned_files or None,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"LLM Q&A failed: {exc}")
    store.add_qa_message(audit_id, "assistant", answer, referenced_files=refs)
    return {"answer": answer, "referenced_files": refs}


@app.post("/api/audits/{audit_id}/qa/stream")
async def ask_question_stream(audit_id: str, req: QARequest) -> StreamingResponse:
    import asyncio
    from app.stage2.compactor import build_qa_memory, maybe_compact_qa
    audit = _require_ready_audit(audit_id)
    llm = LocalLLMClient.from_store(store)
    model_id = req.model or "architect"
    runner = Stage2ArchitectRunner(llm, model_id=model_id)
    memory_block, recent_turns = build_qa_memory(store, audit_id)
    store.add_qa_message(audit_id, "user", req.question)

    attachments = [
        a for a in store.list_attachments(audit_id) if a["id"] in set(req.attachment_ids or [])
    ]
    extra_text = "\n\n".join(
        f"[Attached PDF: {a['filename']}]\n{a['extracted_text']}"
        for a in attachments
        if a["kind"] == "pdf" and a.get("extracted_text")
    )
    question_full = f"{req.question}\n\n{extra_text}".strip() if extra_text else req.question

    async def event_gen():
        full_answer = ""
        full_reasoning = ""
        refs: list[str] = []
        try:
            prep = runner.prepare_qa_prompt(
                repo_root=Path(audit["repo_path"]),
                dossier_dict=audit["dossier"],
                reports=audit.get("reports") or {},
                question=question_full,
                pinned_files=req.pinned_files or None,
            )
            if len(prep) == 3:
                sys_prompt, usr_prompt, refs = prep
                messages: list[dict[str, Any]] = [
                    {"role": "system", "content": sys_prompt + memory_block},
                    *recent_turns,
                    {"role": "user", "content": usr_prompt},
                ]
            else:
                messages, refs = prep

            image_atts = [a for a in attachments if a["kind"] == "image"]
            if image_atts and messages:
                parts: list[dict[str, Any]] = [{"type": "text", "text": str(messages[-1]["content"])}]
                for img in image_atts:
                    raw = Path(img["file_path"]).read_bytes()
                    b64 = base64.b64encode(raw).decode("ascii")
                    parts.append(
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:{img['mime_type']};base64,{b64}"},
                        }
                    )
                messages[-1]["content"] = parts
                model_to_use = "scout"
            else:
                model_to_use = model_id

            yield f"data: {json.dumps({'type': 'status', 'text': f'{model_to_use} reading context...', 'referenced_files': refs})}\n\n"
            async for chunk in llm.chat_stream(
                model=model_to_use, messages=messages, max_tokens=3072
            ):
                if chunk.get("type") == "reasoning":
                    full_reasoning += chunk["text"]
                    yield f"data: {json.dumps({'type': 'reasoning', 'text': chunk['text']})}\n\n"
                else:
                    full_answer += chunk["text"]
                    yield f"data: {json.dumps({'type': 'token', 'text': chunk['text']})}\n\n"

            store.add_qa_message(
                audit_id,
                "assistant",
                full_answer,
                reasoning=full_reasoning,
                referenced_files=refs,
            )
            asyncio.create_task(maybe_compact_qa(store, audit_id, llm))
            yield f"data: {json.dumps({'type': 'done', 'answer': full_answer, 'reasoning': full_reasoning, 'referenced_files': refs})}\n\n"
        except Exception as exc:
            yield f"data: {json.dumps({'type': 'error', 'text': f'Error: {exc}'})}\n\n"

    return StreamingResponse(event_gen(), media_type="text/event-stream")


@app.get("/api/audits/{audit_id}/qa/memory")
def get_qa_memory(audit_id: str) -> dict[str, Any]:
    _require_ready_audit(audit_id)
    return {
        "episodes": store.list_qa_compactions(audit_id),
        "uncompacted_count": len(store.list_uncompacted_qa(audit_id)),
    }


class LLMConfigRequest(BaseModel):
    mode: str = "local"
    provider_preset: str = "ollama"
    base_url: str = "http://127.0.0.1:11434/v1"
    api_key: str = ""
    provider_keys: dict[str, str] = {}
    scout_model: str = "qwen2.5-coder:7b"
    architect_model: str = "qwen2.5-coder:7b"


@app.get("/api/system/llm-config")
async def get_llm_config() -> dict[str, Any]:
    return store.get_llm_config()


@app.put("/api/system/llm-config")
async def save_llm_config(req: LLMConfigRequest) -> dict[str, Any]:
    d = req.model_dump()
    pkeys = dict(d.get("provider_keys") or {})
    pkeys[d["provider_preset"]] = d.get("api_key", "")
    d["provider_keys"] = pkeys
    return store.save_llm_config(d)


@app.post("/api/system/llm-config/test")
async def test_llm_config(req: LLMConfigRequest) -> dict[str, Any]:
    import time
    t0 = time.perf_counter()
    if req.mode == "external":
        client = LocalLLMClient(
            base_url=req.base_url,
            api_key=req.api_key,
            is_external=True,
            model_map={"architect": req.architect_model or req.scout_model},
        )
    else:
        client = LocalLLMClient(base_url=ROUTER_URL, is_external=False)
    try:
        reply = await client.chat("architect", "Reply with OK only.", "Ping", max_tokens=16, temperature=0.0)
        return {"ok": True, "latency_ms": round((time.perf_counter() - t0) * 1000), "reply": reply[:80], "error": None}
    except Exception as exc:
        return {"ok": False, "latency_ms": round((time.perf_counter() - t0) * 1000), "reply": "", "error": str(exc)}


class GenerateReportRequest(BaseModel):
    report_name: str


@app.post("/api/audits/{audit_id}/generate-report")
async def generate_single_report(audit_id: str, req: GenerateReportRequest) -> dict[str, Any]:
    try:
        md = await orchestrator.generate_single_report(audit_id, req.report_name)
        return {"ok": True, "report_name": req.report_name, "content": md}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/audits/{audit_id}/sync")
async def sync_audit_files(
    audit_id: str,
    files: list[UploadFile] = File(...),
) -> dict[str, Any]:
    audit = store.get_audit(audit_id)
    if not audit:
        raise HTTPException(status_code=404, detail="Audit not found")
    target_dir = Path(audit["repo_path"])
    target_dir.mkdir(parents=True, exist_ok=True)
    for f in files:
        rel_str = (f.filename or "file").replace("\\", "/").lstrip("/")
        rel = Path(rel_str)
        if ".." in rel.parts:
            continue
        dest = (target_dir / rel).resolve()
        if not str(dest).startswith(str(target_dir.resolve())):
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(await f.read())
    return await orchestrator.sync_stage0(audit_id, target_dir)
