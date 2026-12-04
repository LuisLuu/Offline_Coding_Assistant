from __future__ import annotations
import json, re
from pathlib import Path
from typing import Awaitable, Callable
from app.schemas.dossier import ProjectDossier
from app.stage1.scout import ScoutOutput
from app.llm.client import LocalLLMClient

REPORT_SPECS = [
    ("START_HERE.md",
     "Write a well-rounded developer onboarding guide named START_HERE.md covering both the big picture and local startup. "
     "Do NOT dump raw file lists or random code snippets with vague titles. "
     "Use these exact sections in order:\n"
     "## 1. Project Overview & MVP (what the product does, core user flows/MVP features, and full tech stack across frontend, backend, database, and external services)\n"
     "## 2. Project Layout & Key Entry Points (concise table of top-level folders and the 4-6 most important files to read first)\n"
     "## 3. Prerequisites & Environment Variables (.env) (required runtimes/services + table of required env var names and where they are read; never invent real secrets)\n"
     "## 4. How to Start Locally (Step-by-Step) (numbered copy-paste commands: DB/Docker boot order, exact `cd` directory + `npm install` + exact `npm run ...` scripts from manifest for BOTH backend and frontend, plus local URLs/ports)\n"
     "## 5. Quick Smoke Tests & Next Steps (2-3 exact `curl` checks using ONLY real paths from `resolved_endpoints`, plus brief pointers to ARCHITECTURE.md, SECURITY.md, and IMPROVEMENTS.md)"),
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
            "VERIFIED_RUNTIME_BLOCKERS": dossier.runtime_blockers[:30],
            "REPO_FACT_SHEET": dossier.fact_sheet,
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
        return json.dumps(compact, separators=(",", ":"))[:18000]

    async def run(
        self,
        dossier: ProjectDossier,
        scout: ScoutOutput,
        on_report: Callable[[str, str], Awaitable[None]] | None = None,
        on_progress: Callable[[str], Awaitable[None]] | None = None,
        preferences: dict | None = None,
        selected_reports: list[str] | None = None,
    ) -> dict[str, str]:
        context_pack = self._build_context_pack(dossier, scout)
        reports: dict[str, str] = {}
        pref_block = self.format_preferences(preferences)

        specs = [s for s in REPORT_SPECS if selected_reports is None or s[0] in selected_reports]
        for idx, (filename, instruction) in enumerate(specs, 1):
            if on_progress:
                await on_progress(f"Architect generating {filename} ({idx}/{len(specs)})...")
            md = await self.llm.chat(
                model=self.model_id,
                system=(
                    "You are a principal software architect performing a read-only engineering audit. "
                    "STRICT GROUNDING RULES:\n"
                    "1. Use ONLY exact endpoint URLs from `resolved_endpoints` (never drop mount prefixes).\n"
                    "2. NEVER claim a file, frontend, or route is missing if it appears in `file_inventory`, `resolved_endpoints`, or `repo_map`.\n"
                    "3. Check `sql_map.tables[].column_types` and `sql_map.anti_patterns` for runtime SQL type bugs.\n"
                    "4. For any auth/CORS/cookie security recommendation, perform a full blast-radius check across middlewares, package.json, and localhost HTTP dev.\n"
                    "5. PUBLIC AUTH INVARIANT: Never flag /login, /register, /logout, /health, or OAuth callbacks for missing auth middleware; audit them for rate limiting, hashing, and input validation instead.\n"
                    "6. TEMPLATE FILE INVARIANT: Empty/placeholder values in *.example/*.sample files are proper security hygiene - only flag keys in REPO_FACT_SHEET.undocumented_env_vars.\n"
                    "7. GUARD-FIRST SEVERITY: Always inspect surrounding NODE_ENV, feature flags, or upstream middleware before assigning Critical/High severity.\n"
                    "8. SPLIT SCHEMA & UNVERIFIED ESCAPE HATCH: Strictly separate (a) Verified Runtime/Build Blockers (ONLY items from VERIFIED_RUNTIME_BLOCKERS or confirmed broken imports/missing required env vars), (b) Production Security & Hardening (does NOT prevent local startup), and (c) Unverified / Needs Callee Inspection (if a route delegates to an uninspected service file, mark it Unverified instead of asserting a High/Critical bug).\n"
                    "Output clean Markdown."
                    + pref_block
                ),
                user=f"=== PROJECT DOSSIER & SCOUT SUMMARIES ===\n{context_pack}\n\n=== YOUR TASK ===\n{instruction}",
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
            f"VERIFIED RUNTIME BLOCKERS (DETERMINISTIC):\n{json.dumps(dossier_dict.get('runtime_blockers', [])[:30])}\n\n"
            f"REPO FACT SHEET (NON-EVICTABLE):\n{json.dumps(dossier_dict.get('fact_sheet', {}))}\n\n"
            f"FILE INVENTORY:\n{json.dumps(dossier_dict.get('file_inventory', [])[:150])}\n\n"
            f"RESOLVED ENDPOINTS:\n{json.dumps(dossier_dict.get('resolved_endpoints', [])[:60], indent=1)[:3500]}\n\n"
            f"SQL TABLES (WITH COLUMN TYPES):\n{json.dumps(dossier_dict.get('sql_map', {}), indent=1)[:3500]}\n\n"
            f"SECURITY REPORT EXCERPT:\n{reports.get('SECURITY.md', '')[:2500]}\n\n"
            f"TARGETED FILE SNIPPETS:\n" + ("\n\n".join(snippets) if snippets else "(none matched directly)")
        )
        system = (
            "You are a read-only senior engineer answering follow-up questions about an audited codebase. "
            "Use exact resolved endpoint URLs, exact file paths from FILE INVENTORY, and exact SQL column types. "
            "Never claim code/migrations/scripts are missing if they appear in REPO FACT SHEET, FILE INVENTORY, or RESOLVED ENDPOINTS. ""Strictly separate (a) Verified Runtime Blockers (only deterministic syntax/merge/broken-import issues) from (b) Production Hardening. ""Never flag /login, /register, /health for missing auth middleware or .env.example for placeholder values. ""If a route delegates to an uninspected service file, mark it Unverified / Needs Callee Inspection."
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