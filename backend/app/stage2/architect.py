from __future__ import annotations
import json, re
from pathlib import Path
from typing import Awaitable, Callable
from app.schemas.dossier import ProjectDossier
from app.stage1.scout import ScoutOutput
from app.llm.client import LocalLLMClient

REPORT_SPECS = [
    ("START_HERE.md",
     "Write START_HERE.md: exact local setup steps, required .env variables (never invent fake values), "
     "database/Docker boot order, exact npm/yarn scripts from package.json, and likely startup gotchas."),
    ("ARCHITECTURE.md",
     "Write ARCHITECTURE.md: include a clean Mermaid diagram (```mermaid ... ```), tech stack breakdown, "
     "API-to-database request flow, and SQL schema overview (tables, keys, relationships)."),
    ("SECURITY.md",
     "Write SECURITY.md: rank all triaged CVEs, secrets, SQL injection, auth/input risks by severity "
     "(CRITICAL/HIGH/MEDIUM/LOW) with exact file paths, line numbers, and concrete remediation steps."),
    ("IMPROVEMENTS.md",
     "Write IMPROVEMENTS.md: concrete tech debt, coupling issues, SQL anti-patterns/indexing improvements, "
     "and a prioritized refactor roadmap (Quick Wins, Near-Term, Strategic)."),
]

class Stage2ArchitectRunner:
    def __init__(self, llm: LocalLLMClient, model_id: str = "architect") -> None:
        self.llm = llm
        self.model_id = model_id

    def _build_context_pack(self, dossier: ProjectDossier, scout: ScoutOutput) -> str:
        compact = {
            "manifest": dossier.manifest.model_dump(),
            "files_by_extension": dossier.files_by_extension,
            "repo_map": dossier.repo_map_text[:6000],
            "sql_map": dossier.sql_map.model_dump(),
            "security_findings": [f.model_dump() for f in dossier.security_findings[:30]],
            "scout_summaries": [m.model_dump() for m in scout.module_summaries],
            "scout_triage": scout.scanner_triage,
        }
        return json.dumps(compact, indent=2)[:22000]

    async def run(
        self,
        dossier: ProjectDossier,
        scout: ScoutOutput,
        on_report: Callable[[str, str], Awaitable[None]] | None = None,
        on_progress: Callable[[str], Awaitable[None]] | None = None,
    ) -> dict[str, str]:
        context_pack = self._build_context_pack(dossier, scout)
        reports: dict[str, str] = {}

        for idx, (filename, instruction) in enumerate(REPORT_SPECS, 1):
            if on_progress:
                await on_progress(f"Architect generating {filename} ({idx}/{len(REPORT_SPECS)})...")
            md = await self.llm.chat(
                model=self.model_id,
                system=(
                    "You are a principal software architect performing a read-only engineering audit. "
                    "Ground EVERY file path, script, table, and finding strictly in the provided dossier. "
                    "Never hallucinate files or dependencies not present in the context. Output clean Markdown."
                ),
                user=f"{instruction}\n\n=== PROJECT DOSSIER & SCOUT SUMMARIES ===\n{context_pack}",
                max_tokens=2048,
                temperature=0.2,
            )
            reports[filename] = md
            if on_report:
                await on_report(filename, md)

        return reports

    async def answer_question(
        self,
        repo_root: Path,
        dossier_dict: dict,
        reports: dict[str, str],
        question: str,
        model_override: str | None = None,
    ) -> tuple[str, list[str]]:
        # Read-only targeted file retrieval: match any indexed file mentioned in the question
        referenced_files: list[str] = []
        snippets: list[str] = []
        q_low = question.lower()
        candidates = [f["path"] for f in (dossier_dict.get("ast_files") or [])]
        candidates += [t["source_file"] for t in (dossier_dict.get("sql_map", {}).get("tables") or [])]

        for rel in dict.fromkeys(candidates):
            fname = Path(rel).name.lower()
            stem = Path(rel).stem.lower()
            if rel.lower() in q_low or fname in q_low or (len(stem) > 3 and re.search(rf"\b{re.escape(stem)}\b", q_low)):
                fp = repo_root / rel
                if fp.is_file() and len(referenced_files) < 3:
                    referenced_files.append(rel)
                    snippets.append(f"--- {rel} ---\n{fp.read_text(encoding='utf-8', errors='ignore')[:4000]}")

        context = (
            f"REPO MAP:\n{dossier_dict.get('repo_map_text', '')[:4000]}\n\n"
            f"SQL TABLES:\n{json.dumps(dossier_dict.get('sql_map', {}), indent=1)[:3000]}\n\n"
            f"SECURITY REPORT EXCERPT:\n{reports.get('SECURITY.md', '')[:2500]}\n\n"
            f"TARGETED FILE SNIPPETS:\n" + ("\n\n".join(snippets) if snippets else "(none matched directly)")
        )
        answer = await self.llm.chat(
            model=model_override or self.model_id,
            system=(
                "You are a read-only senior engineer answering follow-up questions about an audited codebase. "
                "Cite exact file paths, tables, and routes from the provided context. If something is not in context, say so."
            ),
            user=f"Context:\n{context}\n\nQuestion: {question}",
            max_tokens=1536,
            temperature=0.2,
        )
        return answer, referenced_files