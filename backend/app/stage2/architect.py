from __future__ import annotations
import json, re
from pathlib import Path
from typing import Awaitable, Callable
from app.schemas.dossier import ProjectDossier
from app.stage1.scout import ScoutOutput
from app.llm.client import LocalLLMClient

REPORT_SPECS = [
    ("START_HERE.md",
     "Write START_HERE.md: exact local setup steps for BOTH backend and frontend (check file_inventory!), "
     "required .env variables (never invent fake values), database/Docker boot order, exact npm scripts, "
     "and exact curl/API test commands using ONLY paths from resolved_endpoints."),
    ("ARCHITECTURE.md",
     "Write ARCHITECTURE.md: include a clean Mermaid diagram (```mermaid ... ```), full-stack breakdown "
     "(explicitly cover both client/frontend and server/backend files present in file_inventory), "
     "exact resolved API endpoint table (with mount prefixes & middlewares from resolved_endpoints), "
     "and typed SQL schema overview (tables, column_types, keys, relationships)."),
    ("SECURITY.md",
     "Write SECURITY.md: rank all triaged CVEs, unauthenticated/duplicate route mounts, secrets, SQL injection, "
     "SQL type crashes, and auth/input risks by severity (CRITICAL/HIGH/MEDIUM/LOW) with exact file paths. "
     "MANDATORY BLAST-RADIUS RULE: Before recommending ANY change to auth transport (cookies/JWT), CORS, "
     "or middleware, you MUST list every coupled dependency (middlewares/, cors() credentials, package.json "
     "packages like cookie-parser, http://localhost dev compatibility with secure cookies, and client/test impact)."),
    ("IMPROVEMENTS.md",
     "Write IMPROVEMENTS.md: concrete tech debt, SQL anti-patterns/type mismatches from sql_map.anti_patterns, "
     "cross-file contract gaps, and a prioritized refactor roadmap (Quick Wins, Near-Term, Strategic). "
     "NEVER declare an endpoint, file, or frontend missing without verifying it is absent from file_inventory and resolved_endpoints."),
]

class Stage2ArchitectRunner:
    def __init__(self, llm: LocalLLMClient, model_id: str = "architect") -> None:
        self.llm = llm
        self.model_id = model_id

    @staticmethod
    def format_preferences(prefs: dict | None) -> str:
        if not prefs:
            return ""
        rules: list[str] = []
        if prefs.get("include_tldr"):
            rules.append("ALWAYS begin your response with a crisp **TL;DR** section (2-4 bullets) before going into detail.")
        if prefs.get("include_code_fixes"):
            rules.append("Whenever recommending a fix or refactor, include concise before/after code snippets.")
        tone_map = {
            "concise": "Keep explanations ultra-concise, bullet-first, and skip filler.",
            "balanced": "Use a clear, structured senior-engineer tone with balanced depth.",
            "mentor": "Explain the 'why' behind architectural trade-offs and security risks like a senior mentor.",
        }
        if prefs.get("tone") in tone_map:
            rules.append(tone_map[prefs["tone"]])
        custom = (prefs.get("custom_instructions") or "").strip()
        if custom:
            rules.append(f"Additional user instructions: {custom}")
        if not rules:
            return ""
        return "\n\nUSER PERSONALIZATION PREFERENCES (FOLLOW STRICTLY):\n- " + "\n- ".join(rules)

    def _build_context_pack(self, dossier: ProjectDossier, scout: ScoutOutput) -> str:
        compact = {
            "file_inventory": dossier.file_inventory[:200],
            "manifest": dossier.manifest.model_dump(),
            "files_by_extension": dossier.files_by_extension,
            "resolved_endpoints": [e.model_dump() for e in dossier.resolved_endpoints[:80]],
            "sql_map": dossier.sql_map.model_dump(),
            "security_findings": [f.model_dump() for f in dossier.security_findings[:30]],
            "scout_summaries": [m.model_dump() for m in scout.module_summaries],
            "scout_triage": scout.scanner_triage,
            "repo_map": dossier.repo_map_text[:4500],
        }
        return json.dumps(compact, indent=2)[:24000]

    async def run(
        self,
        dossier: ProjectDossier,
        scout: ScoutOutput,
        on_report: Callable[[str, str], Awaitable[None]] | None = None,
        on_progress: Callable[[str], Awaitable[None]] | None = None,
        preferences: dict | None = None,
    ) -> dict[str, str]:
        context_pack = self._build_context_pack(dossier, scout)
        reports: dict[str, str] = {}
        pref_block = self.format_preferences(preferences)

        for idx, (filename, instruction) in enumerate(REPORT_SPECS, 1):
            if on_progress:
                await on_progress(f"Architect generating {filename} ({idx}/{len(REPORT_SPECS)})...")
            md = await self.llm.chat(
                model=self.model_id,
                system=(
                    "You are a principal software architect performing a read-only engineering audit. "
                    "STRICT GROUNDING RULES:\n"
                    "1. Use ONLY exact endpoint URLs from `resolved_endpoints` (never drop mount prefixes).\n"
                    "2. NEVER claim a file, frontend, or route is missing if it appears in `file_inventory`, `resolved_endpoints`, or `repo_map`.\n"
                    "3. Check `sql_map.tables[].column_types` and `sql_map.anti_patterns` for runtime SQL type bugs.\n"
                    "4. For any auth/CORS/cookie security recommendation, perform a full blast-radius check across middlewares, package.json, and localhost HTTP dev.\n"
                    "Output clean Markdown."
                    + pref_block
                ),
                user=f"{instruction}\n\n=== PROJECT DOSSIER & SCOUT SUMMARIES ===\n{context_pack}",
                max_tokens=2048,
                temperature=0.2,
            )
            reports[filename] = md
            if on_report:
                await on_report(filename, md)

        return reports

    def prepare_qa_prompt(
        self,
        repo_root: Path,
        dossier_dict: dict,
        reports: dict[str, str],
        question: str,
        pinned_files: list[str] | None = None,
    ) -> tuple[str, str, list[str]]:
        referenced_files: list[str] = []
        snippets: list[str] = []

        for rel in (pinned_files or [])[:4]:
            fp = repo_root / rel
            if fp.is_file() and rel not in referenced_files:
                referenced_files.append(rel)
                snippets.append(f"--- {rel} (pinned) ---\n{fp.read_text(encoding='utf-8', errors='ignore')[:6000]}")

        q_low = question.lower()
        candidates = [f["path"] for f in (dossier_dict.get("ast_files") or [])]
        candidates += [t["source_file"] for t in (dossier_dict.get("sql_map", {}).get("tables") or [])]

        for rel in dict.fromkeys(candidates):
            if len(referenced_files) >= 4 or rel in referenced_files:
                continue
            fname = Path(rel).name.lower()
            stem = Path(rel).stem.lower()
            if rel.lower() in q_low or fname in q_low or (len(stem) > 3 and re.search(rf"\b{re.escape(stem)}\b", q_low)):
                fp = repo_root / rel
                if fp.is_file():
                    referenced_files.append(rel)
                    snippets.append(f"--- {rel} ---\n{fp.read_text(encoding='utf-8', errors='ignore')[:5000]}")

        context = (
            f"FILE INVENTORY:\n{json.dumps(dossier_dict.get('file_inventory', [])[:150])}\n\n"
            f"RESOLVED ENDPOINTS:\n{json.dumps(dossier_dict.get('resolved_endpoints', [])[:60], indent=1)[:3500]}\n\n"
            f"SQL TABLES (WITH COLUMN TYPES):\n{json.dumps(dossier_dict.get('sql_map', {}), indent=1)[:3500]}\n\n"
            f"SECURITY REPORT EXCERPT:\n{reports.get('SECURITY.md', '')[:2500]}\n\n"
            f"TARGETED FILE SNIPPETS:\n" + ("\n\n".join(snippets) if snippets else "(none matched directly)")
        )
        system = (
            "You are a read-only senior engineer answering follow-up questions about an audited codebase. "
            "Use exact resolved endpoint URLs, exact file paths from FILE INVENTORY, and exact SQL column types. "
            "Never claim code is missing if it appears in FILE INVENTORY or RESOLVED ENDPOINTS."
        )
        user = f"Context:\n{context}\n\nQuestion: {question}"
        return system, user, referenced_files

    async def answer_question(
        self,
        repo_root: Path,
        dossier_dict: dict,
        reports: dict[str, str],
        question: str,
        model_override: str | None = None,
        pinned_files: list[str] | None = None,
    ) -> tuple[str, list[str]]:
        system, user, refs = self.prepare_qa_prompt(repo_root, dossier_dict, reports, question, pinned_files=pinned_files)
        answer = await self.llm.chat(
            model=model_override or self.model_id,
            system=system,
            user=user,
            max_tokens=1536,
            temperature=0.2,
        )
        return answer, refs