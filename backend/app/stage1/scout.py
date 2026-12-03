from __future__ import annotations
import re
import json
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
    truncated: bool = False

class ScoutOutput(BaseModel):
    module_summaries: list[ModuleSummary] = Field(default_factory=list)
    scanner_triage: list[dict] = Field(default_factory=list)

PRIORITY_HINTS = ("server", "index", "app", "main", "route", "auth", "db", "schema", "config", "middleware", "controller", "stream", "vault", "graph")

class Stage1ScoutRunner:
    def __init__(self, llm: LocalLLMClient, model_id: str = "scout") -> None:
        self.llm = llm
        self.model_id = model_id

    def _select_high_value_files(self, dossier: ProjectDossier, limit: int = 12) -> list[str]:
        backend_scored: list[tuple[int, str]] = []
        frontend_scored: list[tuple[int, str]] = []
        for f in dossier.ast_files:
            score = len(f.routes) * 5 + len(f.exports) * 2
            low = f.path.lower()
            if any(h in low for h in PRIORITY_HINTS):
                score += 6
            if f.language in ("jsx", "tsx") or "client/" in low or "components/" in low:
                frontend_scored.append((score, f.path))
            else:
                backend_scored.append((score, f.path))
        for tbl in dossier.sql_map.tables:
            backend_scored.append((8, tbl.source_file))

        # Guarantee frontend representation (up to 3 slots) so UI code is never overlooked
        ordered: list[str] = []
        seen: set[str] = set()
        for _, p in sorted(frontend_scored, key=lambda x: x[0], reverse=True)[:3]:
            if p not in seen:
                seen.add(p)
                ordered.append(p)
        for _, p in sorted(backend_scored, key=lambda x: x[0], reverse=True):
            if p not in seen:
                seen.add(p)
                ordered.append(p)
            if len(ordered) >= limit:
                break
        return ordered


    def _read_one_hop_imports(self, repo_root: Path, rel_path: str, code: str) -> str:
        rel_imports = re.findall(r"""(?:from\s+|require\(\s*)['"](\.\.?/[^'"]+)['"]""", code)
        if not rel_imports:
            return ""
        base_dir = (repo_root / rel_path).parent
        chunks: list[str] = []
        seen: set[str] = set()
        for imp in rel_imports[:4]:
            for cand in (
                base_dir / imp,
                base_dir / f"{imp}.js",
                base_dir / f"{imp}.ts",
                base_dir / f"{imp}.mjs",
                base_dir / imp / "index.js",
                base_dir / imp / "index.ts",
            ):
                if cand.is_file():
                    try:
                        crel = cand.resolve().relative_to(repo_root.resolve()).as_posix()
                    except Exception:
                        continue
                    if crel in seen:
                        break
                    seen.add(crel)
                    snippet = cand.read_text(encoding="utf-8", errors="ignore")[:1200]
                    chunks.append(f"[1-HOP IMPORT: {crel}]\n{snippet}")
                    break
        return "\n\n".join(chunks)

    def _read_with_guardrail(self, fp: Path, max_chars: int = 6500) -> tuple[str, bool]:
        full = fp.read_text(encoding="utf-8", errors="ignore")
        if len(full) <= max_chars:
            return full, False
        head = full[:3800]
        tail = full[-2400:]
        return f"{head}\n\n... [MIDDLE TRUNCATED — {len(full)} total chars; see full AST symbol/route list above before claiming anything is missing] ...\n\n{tail}", True

    async def run(
        self,
        repo_root: Path,
        dossier: ProjectDossier,
        on_progress: Callable[[str], Awaitable[None]] | None = None,
    ) -> ScoutOutput:
        targets = self._select_high_value_files(dossier)
        ast_by_path = {f.path: f for f in dossier.ast_files}
        sql_schema_blob = json.dumps(
            [{"table": t.name, "column_types": t.column_types, "pks": t.primary_keys} for t in dossier.sql_map.tables],
            indent=1,
        )[:2500]
        summaries: list[ModuleSummary] = []

        for idx, rel in enumerate(targets, 1):
            if on_progress:
                await on_progress(f"Scout summarizing ({idx}/{len(targets)}): {rel}")
            fp = repo_root / rel
            if not fp.is_file():
                continue
            code, was_truncated = self._read_with_guardrail(fp)
            ast_info = ast_by_path.get(rel)
            ast_header = ""
            if ast_info:
                ast_header = (
                    f"COMPLETE FILE AST (100% of file parsed — NEVER claim these are missing):\n"
                    f"- routes: {ast_info.routes}\n"
                    f"- functions: {ast_info.functions[:25]}\n"
                    f"- exports: {ast_info.exports[:25]}\n\n"
                )
            sql_hint = ""
            if sql_schema_blob != "[]" and any(k in code for k in (".query(", ".execute(", "SELECT ", "INSERT ", "UPDATE ", "DELETE ")):
                sql_hint = f"DATABASE TABLE COLUMN TYPES (check for SQL type mismatches like MIN(uuid)):\n{sql_schema_blob}\n\n"

            raw = await self.llm.chat(
                model=self.model_id,
                system=(
                    "You are a fast code scout. Return ONLY valid JSON with keys: "
                    "role (string), summary (2-3 sentences), risks (array of short strings). "
                    "NEVER claim an endpoint or function is missing if it appears in COMPLETE FILE AST or if the file was truncated."
                ),
                user=f"File: {rel}\n{ast_header}{sql_hint}```\n{code}\n```",
                max_tokens=450,
                enable_thinking=False,
            )
            parsed = self.llm.extract_json(raw)
            summaries.append(ModuleSummary(
                path=rel,
                role=str(parsed.get("role", "module")),
                summary=str(parsed.get("summary", parsed.get("raw_fallback", "")))[:600],
                risks=[str(r) for r in (parsed.get("risks") or [])][:6],
                truncated=was_truncated,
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
                enable_thinking=False,
            )
            triage = self.llm.extract_json(raw_triage).get("items") or []

        if on_progress:
            await on_progress("Unloading Scout to free VRAM for Architect...")
        await self.llm.unload_model(self.model_id)
        return ScoutOutput(module_summaries=summaries, scanner_triage=triage)