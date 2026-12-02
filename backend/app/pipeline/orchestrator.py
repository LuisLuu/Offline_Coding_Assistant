from __future__ import annotations
import asyncio, json
from pathlib import Path
from typing import Any, AsyncGenerator
from app.db.store import AuditStore
from app.llm.client import LocalLLMClient
from app.stage0.runner import Stage0ReconRunner
from app.stage1.scout import Stage1ScoutRunner
from app.stage2.architect import Stage2ArchitectRunner

WORKSPACES_DIR = Path(__file__).resolve().parents[3] / "workspaces"

class AuditPipeline:
    def __init__(self, store: AuditStore) -> None:
        self.store = store
        self.llm = LocalLLMClient()
        self.stage0 = Stage0ReconRunner()
        self.stage1 = Stage1ScoutRunner(self.llm)
        self.stage2 = Stage2ArchitectRunner(self.llm)
        self._queues: dict[str, list[asyncio.Queue]] = {}
        self._history: dict[str, list[dict[str, Any]]] = {}

    async def _emit(self, audit_id: str, event: str, message: str, extra: dict | None = None) -> None:
        payload = {"event": event, "message": message, **(extra or {})}
        self._history.setdefault(audit_id, []).append(payload)
        for q in self._queues.get(audit_id, []):
            await q.put(payload)

    async def subscribe(self, audit_id: str) -> AsyncGenerator[str, None]:
        q: asyncio.Queue = asyncio.Queue()
        self._queues.setdefault(audit_id, []).append(q)
        try:
            for past in list(self._history.get(audit_id, [])):
                yield f"data: {json.dumps(past)}\n\n"
                if past["event"] in ("done", "error"):
                    return
            while True:
                item = await q.get()
                yield f"data: {json.dumps(item)}\n\n"
                if item["event"] in ("done", "error"):
                    break
        finally:
            self._queues.get(audit_id, []).remove(q)

    async def run_audit(self, audit_id: str, repo_path: Path) -> None:
        out_dir = WORKSPACES_DIR / audit_id / "reports"
        out_dir.mkdir(parents=True, exist_ok=True)
        try:
            # --- Stage 0 (Deterministic) ---
            await self._emit(audit_id, "stage0_start", "Stage 0: Running deterministic AST, SQL, Trivy & Gitleaks recon...")
            dossier = await asyncio.to_thread(self.stage0.run, repo_path, out_dir / "project_dossier.json")
            self.store.update_audit(
                audit_id,
                project_name=dossier.manifest.project_name or repo_path.name,
                stage="stage1",
                dossier_json=dossier.model_dump_json(),
            )
            await self._emit(
                audit_id, "stage0_done",
                f"Stage 0 complete in {dossier.duration_seconds}s ({dossier.total_files_indexed} files, {len(dossier.security_findings)} findings).",
            )

            # --- Stage 1 (Fast GPU Scout -> Unload) ---
            await self._emit(audit_id, "stage1_start", "Stage 1: Loading Fast GPU Scout (Qwen3.5-9B)...")
            scout = await self.stage1.run(
                repo_path, dossier,
                on_progress=lambda msg: self._emit(audit_id, "stage1_progress", msg),
            )
            self.store.update_audit(audit_id, stage="stage2", scout_json=scout.model_dump_json())
            await self._emit(audit_id, "stage1_done", f"Stage 1 complete ({len(scout.module_summaries)} modules summarized, Scout unloaded).")

            # --- Stage 2 (Deep MoE Architect) ---
            await self._emit(audit_id, "stage2_start", "Stage 2: Loading Deep MoE Architect (Qwen3-Coder-30B-A3B)...")

            async def save_rep(name: str, md: str) -> None:
                self.store.save_report(audit_id, name, md)
                (out_dir / name).write_text(md, encoding="utf-8")
                await self._emit(audit_id, "stage2_report", f"Saved {name}", {"report": name})

            await self.stage2.run(
                dossier, scout,
                on_report=save_rep,
                on_progress=lambda msg: self._emit(audit_id, "stage2_progress", msg),
            )
            self.store.update_audit(audit_id, status="completed", stage="done")
            await self._emit(audit_id, "done", "Audit complete! All 4 engineering reports are ready.")
        except Exception as exc:
            self.store.update_audit(audit_id, status="failed", error=str(exc))
            await self._emit(audit_id, "error", f"Pipeline failed: {exc}")