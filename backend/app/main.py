from __future__ import annotations
import asyncio, io, uuid, zipfile
from pathlib import Path
from fastapi import BackgroundTasks, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from app.db.store import AuditStore
from app.pipeline.orchestrator import AuditPipeline, WORKSPACES_DIR
from app.stage0.filters import IGNORE_DIRS

app = FastAPI(title="Local Coding Office — V1 Read-and-Answer API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

store = AuditStore()
pipeline = AuditPipeline(store)

class LocalAuditRequest(BaseModel):
    repo_path: str

class QARequest(BaseModel):
    question: str
    model: str | None = None  # "architect" (default) or "scout" for quick answers

@app.get("/api/health")
def health():
    return {"status": "ok"}

@app.get("/api/audits")
def list_audits():
    return {"audits": store.list_audits()}

@app.post("/api/audits/local")
async def start_local_audit(req: LocalAuditRequest, bg: BackgroundTasks):
    repo = Path(req.repo_path).resolve()
    if not repo.is_dir():
        raise HTTPException(status_code=400, detail=f"Folder not found: {repo}")
    audit_id = uuid.uuid4().hex[:12]
    store.create_audit(audit_id, str(repo))
    bg.add_task(pipeline.run_audit, audit_id, repo)
    return {"audit_id": audit_id, "status": "running"}

@app.post("/api/audits/upload")
async def start_upload_audit(bg: BackgroundTasks, files: list[UploadFile] = File(...)):
    audit_id = uuid.uuid4().hex[:12]
    dest = WORKSPACES_DIR / audit_id / "repo"
    dest.mkdir(parents=True, exist_ok=True)

    if len(files) == 1 and (files[0].filename or "").lower().endswith(".zip"):
        raw = await files[0].read()
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            for member in zf.infolist():
                parts = Path(member.filename).parts
                if member.is_dir() or any(p in IGNORE_DIRS or p == ".." for p in parts):
                    continue
                target = dest.joinpath(*parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(zf.read(member))
    else:
        for uf in files:
            rel = Path((uf.filename or "file").replace("\\", "/"))
            if any(p in IGNORE_DIRS or p == ".." for p in rel.parts):
                continue
            target = dest.joinpath(*rel.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(await uf.read())

    store.create_audit(audit_id, str(dest), project_name=f"upload-{audit_id}")
    bg.add_task(pipeline.run_audit, audit_id, dest)
    return {"audit_id": audit_id, "status": "running"}

@app.get("/api/audits/{audit_id}")
def get_audit(audit_id: str):
    audit = store.get_audit(audit_id)
    if not audit:
        raise HTTPException(status_code=404, detail="Audit not found")
    return audit

@app.get("/api/audits/{audit_id}/events")
async def stream_events(audit_id: str):
    return StreamingResponse(pipeline.subscribe(audit_id), media_type="text/event-stream")

@app.post("/api/audits/{audit_id}/qa")
async def ask_followup(audit_id: str, req: QARequest):
    audit = store.get_audit(audit_id)
    if not audit or not audit.get("dossier"):
        raise HTTPException(status_code=404, detail="Completed audit dossier not found")
    store.add_qa_message(audit_id, "user", req.question)
    answer, refs = await pipeline.stage2.answer_question(
        Path(audit["repo_path"]), audit["dossier"], audit["reports"], req.question, model_override=req.model
    )
    store.add_qa_message(audit_id, "assistant", answer)
    return {"answer": answer, "referenced_files": refs}

@app.get("/api/audits/{audit_id}/export")
def export_bundle(audit_id: str):
    audit = store.get_audit(audit_id)
    if not audit:
        raise HTTPException(status_code=404, detail="Audit not found")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, md in audit["reports"].items():
            zf.writestr(name, md)
        if audit.get("dossier"):
            import json
            zf.writestr("project_dossier.json", json.dumps(audit["dossier"], indent=2))
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="audit-{audit_id}.zip"'},
    )
@app.get("/api/system/onboarding")
def system_onboarding():
    from app.system.hardware import analyze_hardware
    return analyze_hardware()