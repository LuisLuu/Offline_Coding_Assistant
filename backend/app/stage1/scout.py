from __future__ import annotations
from pathlib import Path
from typing import Awaitable, Callable
from pydantic import BaseModel, Field
from app.schemas.dossier import ProjectDossier
from app.llm.client import LocalLLMClient

class ModuleSummary(BaseModel):
    path: str
    role: str = ""
    summary: str = ""
    risks: list[str] = Field(default_factory=list)

class ScoutOutput(BaseModel):
    module_summaries: list[ModuleSummary] = Field(default_factory=list)
    scanner_triage: list[dict] = Field(default_factory=list)

PRIORITY_HINTS = ("server", "index", "app", "main", "route", "auth", "db", "schema", "config", "middleware", "controller")

class Stage1ScoutRunner:
    def __init__(self, llm: LocalLLMClient, model_id: str = "scout") -> None:
        self.llm = llm
        self.model_id = model_id

    def _select_high_value_files(self, dossier: ProjectDossier, limit: int = 10) -> list[str]:
        scored: list[tuple[int, str]] = []
        for f in dossier.ast_files:
            score = len(f.routes) * 5 + len(f.exports) * 2
            low = f.path.lower()
            if any(h in low for h in PRIORITY_HINTS):
                score += 6
            scored.append((score, f.path))
        for tbl in dossier.sql_map.tables:
            scored.append((8, tbl.source_file))
        seen, ordered = set(), []
        for _, p in sorted(scored, key=lambda x: x[0], reverse=True):
            if p not in seen:
                seen.add(p)
                ordered.append(p)
            if len(ordered) >= limit:
                break
        return ordered

    async def run(
        self,
        repo_root: Path,
        dossier: ProjectDossier,
        on_progress: Callable[[str], Awaitable[None]] | None = None,
    ) -> ScoutOutput:
        targets = self._select_high_value_files(dossier)
        summaries: list[ModuleSummary] = []

        for idx, rel in enumerate(targets, 1):
            if on_progress:
                await on_progress(f"Scout summarizing ({idx}/{len(targets)}): {rel}")
            fp = repo_root / rel
            if not fp.is_file():
                continue
            code = fp.read_text(encoding="utf-8", errors="ignore")[:3500]
            raw = await self.llm.chat(
                model=self.model_id,
                system=(
                    "You are a fast code scout. Return ONLY valid JSON with keys: "
                    "role (string), summary (2-3 sentences), risks (array of short strings)."
                ),
                user=f"File: {rel}\n\n```\n{code}\n```",
                max_tokens=450,
            )
            parsed = self.llm.extract_json(raw)
            summaries.append(ModuleSummary(
                path=rel,
                role=str(parsed.get("role", "module")),
                summary=str(parsed.get("summary", parsed.get("raw_fallback", "")))[:600],
                risks=[str(r) for r in (parsed.get("risks") or [])][:6],
            ))

        triage: list[dict] = []
        if dossier.security_findings:
            if on_progress:
                await on_progress(f"Scout triaging {len(dossier.security_findings)} scanner findings...")
            findings_blob = "\n".join(
                f"- [{f.severity}] ({f.tool}/{f.rule_id}) {f.file_path}:{f.line or ''} — {f.title} | {f.detail}"
                for f in dossier.security_findings[:25]
            )
            raw_triage = await self.llm.chat(
                model=self.model_id,
                system=(
                    "You are a security triage analyst. Return ONLY JSON: "
                    '{"items": [{"rule_id": "...", "verdict": "true_positive|likely_false_positive|needs_review", "reason": "..."}]}'
                ),
                user=f"Triage these Stage 0 findings:\n{findings_blob}",
                max_tokens=700,
            )
            triage = self.llm.extract_json(raw_triage).get("items") or []

        # Explicitly unload Scout before Stage 2 loads Architect
        if on_progress:
            await on_progress("Unloading Scout to free 8 GB VRAM for Architect...")
        await self.llm.unload_model(self.model_id)
        return ScoutOutput(module_summaries=summaries, scanner_triage=triage)