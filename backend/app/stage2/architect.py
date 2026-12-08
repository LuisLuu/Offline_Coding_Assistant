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
     "exact resolved API endpoint table (with mount prefixes, middlewares, and auth_status from resolved_endpoints), "
     "and typed SQL schema overview (tables, column_types, keys, relationships)."),
    ("SECURITY.md",
     "Audit security risks: triaged CVEs, routes with auth_status='mounted_no_auth', misconfigured defenses in "
     "DETECTED_DEFENSES_SNIPPETS (e.g. unguarded DISABLE_RATE_LIMIT or permissive CORS), secrets, SQL injection, "
     "SQL type crashes, and auth/input validation gaps. "
     "MANDATORY BLAST-RADIUS RULE: Before recommending any change to auth transport (cookies/JWT), CORS, "
     "or middleware, list coupled dependencies (middlewares, cors credentials, package.json, http://localhost dev, client/test impact)."),
    ("IMPROVEMENTS.md",
     "Audit code quality and maintainability: structural lint defects from CONFIRMED_STATIC_LINT_DEFECTS, "
     "SQL anti-patterns/type mismatches from sql_map.anti_patterns, cross-file contract gaps, and concrete refactoring opportunities. "
     "Do not repeat generic SRE/DevOps wishlists in code_defects; keep ops gaps concise inside ops_maturity (max 3)."),
]

EVIDENCE_GATED_REPORTS = {
    "SECURITY.md": "Security Audit (SECURITY.md)",
    "IMPROVEMENTS.md": "Improvements & Refactor Roadmap (IMPROVEMENTS.md)",
}


def _norm_ws(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def _parse_line_no(val: object) -> int:
    if isinstance(val, int):
        return max(1, val)
    m = re.search(r"\d+", str(val or "1"))
    return max(1, int(m.group(0))) if m else 1


def _verify_quote_in_file(repo_root: Path, rel_path: str, line_start: int, quote: str) -> tuple[bool, int]:
    if not rel_path:
        return False, line_start
    fp = (repo_root / rel_path).resolve()
    try:
        fp.relative_to(repo_root.resolve())
    except ValueError:
        return False, line_start
    if not fp.is_file():
        return False, line_start

    needle = _norm_ws(quote)
    if len(needle) < 8:
        return False, line_start

    lines = fp.read_text(encoding="utf-8", errors="ignore").splitlines()
    n = len(lines)
    start_idx = max(0, (line_start or 1) - 16)
    end_idx = min(n, (line_start or 1) + 16)

    for window_start, window_end in ((start_idx, end_idx), (0, n)):
        for i in range(window_start, window_end):
            block = _norm_ws(" ".join(lines[i : min(n, i + 4)]))
            if needle in block:
                return True, i + 1
    return False, line_start


def _render_tiered_report(
    filename: str,
    title: str,
    dossier: ProjectDossier,
    llm_payload: dict,
) -> str:
    repo_root = Path(dossier.repo_root)
    verified_defects: list[dict] = []
    dropped_count = 0

    for item in llm_payload.get("code_defects") or []:
        if not isinstance(item, dict):
            continue
        fpath = str(item.get("file") or "").strip().replace("\\", "/")
        quote = str(item.get("verbatim_quote") or "").strip()
        line_no = _parse_line_no(item.get("line_start"))
        ok, real_line = _verify_quote_in_file(repo_root, fpath, line_no, quote)
        if ok:
            item["file"] = fpath
            item["line_start"] = real_line
            verified_defects.append(item)
        else:
            dropped_count += 1

    ops_items = [str(x).strip() for x in (llm_payload.get("ops_maturity") or []) if str(x).strip()][:3]

    out = [f"# {title}\n"]

    # Tier 1: Deterministic Static & Compiler Findings
    out.append("## Tier 1 — Confirmed Static & Compiler Findings\n")
    t1_lines: list[str] = []
    if filename == "SECURITY.md":
        for b in dossier.runtime_blockers:
            if b.get("kind") != "structural_lint":
                t1_lines.append(f"- **[{b.get('kind', 'blocker').upper()}]** `{b.get('file')}:{b.get('line', 1)}` — {b.get('message')}")
        for f in dossier.security_findings[:20]:
            loc = f"`{f.file_path}:{f.line}`" if f.line else f"`{f.file_path}`"
            t1_lines.append(f"- **[{f.severity}]** ({f.tool}/{f.rule_id}) {loc} — {f.title}")
        for ap in dossier.sql_map.anti_patterns[:10]:
            t1_lines.append(f"- **[SQL]** {ap}")
    else:
        for b in dossier.runtime_blockers:
            if b.get("kind") == "structural_lint":
                t1_lines.append(f"- **[LINT]** `{b.get('file')}:{b.get('line', 1)}` — {b.get('message')}")
        for ap in dossier.sql_map.anti_patterns[:15]:
            t1_lines.append(f"- **[SQL]** {ap}")
    out.append("\n".join(t1_lines) if t1_lines else "_No deterministic findings in this category._")

    # Tier 2: Evidence-Verified Code & Config Defects
    out.append("\n\n## Tier 2 — Verified Code, Auth & Config Defects\n")
    if verified_defects:
        for d in verified_defects:
            sev = str(d.get("severity") or "MEDIUM").upper()
            out.append(
                f"### [{sev}] {d.get('title', 'Defect')} (`{d['file']}:{d['line_start']}`)\n"
                f"- **Mechanism:** {d.get('mechanism', '')}\n"
                f"- **Verified Evidence:** `{d['verbatim_quote'][:140]}`\n"
                f"- **Recommended Fix:** {d.get('fix', '')}\n"
            )
    else:
        out.append("_No additional LLM-identified defects passed evidence verification._")

    # Tier 3: Ops & Production Readiness (capped at 3)
    out.append("\n\n## Tier 3 — Ops & Production Readiness (Optional, Max 3)\n")
    if ops_items:
        out.append("\n".join(f"- {item}" for item in ops_items))
    else:
        out.append("_No high-priority ops maturity gaps flagged._")

    if dropped_count:
        out.append(
            f"\n\n---\n_Evidence Gate: dropped {dropped_count} unverified LLM claim(s) whose file path or code quote could not be confirmed on disk._"
        )
    return "\n".join(out)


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
        runtime_blockers = [b for b in dossier.runtime_blockers if b.get("kind") != "structural_lint"][:20]
        structural_lint = [b for b in dossier.runtime_blockers if b.get("kind") == "structural_lint"][:20]
        compact = {
            "VERIFIED_RUNTIME_BLOCKERS": runtime_blockers,
            "CONFIRMED_STATIC_LINT_DEFECTS": structural_lint,
            "DETECTED_DEFENSES_SNIPPETS": (dossier.fact_sheet or {}).get("detected_defenses", [])[:25],
            "REPO_FACT_SHEET": {k: v for k, v in (dossier.fact_sheet or {}).items() if k != "detected_defenses"},
            "file_inventory": dossier.file_inventory[:150],
            "manifest": {
                "project_name": dossier.manifest.project_name,
                "tech_stack": dossier.manifest.tech_stack,
                "orms": dossier.manifest.orms,
                "scripts": dossier.manifest.scripts,
                "ports": dossier.manifest.ports,
                "env_vars": dossier.manifest.env_vars[:35],
            },
            "resolved_endpoints": [e.model_dump() for e in dossier.resolved_endpoints[:60]],
            "sql_map": {
                "tables": [t.model_dump() for t in dossier.sql_map.tables[:25]],
                "anti_patterns": dossier.sql_map.anti_patterns[:25],
            },
            "security_findings": [f.model_dump() for f in dossier.security_findings[:25]],
            "scout_summaries": [m.model_dump() for m in scout.module_summaries[:12]],
            "scout_triage": scout.scanner_triage[:20],
            "repo_map": dossier.repo_map_text[:3000],
        }
        return json.dumps(compact, separators=(",", ":"))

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

        grounding_rules = (
            "STRICT GROUNDING RULES:\n"
            "1. Use ONLY exact endpoint URLs from `resolved_endpoints` (never drop mount prefixes).\n"
            "2. NEVER claim a file, frontend, route, or defense is missing if it appears in `file_inventory`, `resolved_endpoints`, `DETECTED_DEFENSES_SNIPPETS`, or `repo_map`.\n"
            "3. Check `sql_map.tables[].column_types` and `sql_map.anti_patterns` for runtime SQL type bugs.\n"
            "4. For any auth/CORS/cookie security recommendation, perform a full blast-radius check across middlewares, package.json, and localhost HTTP dev.\n"
            "5. AUTH STATUS INVARIANT: NEVER flag endpoints with auth_status `verified_protected`, `known_public_route`, or `unresolved_mount` as unauthenticated; for `unresolved_mount`, note that parent mount verification is required.\n"
            "6. TEMPLATE FILE INVARIANT: Empty/placeholder values in *.example/*.sample files are proper security hygiene — only flag keys in REPO_FACT_SHEET.undocumented_env_vars.\n"
            "7. GUARD-FIRST SEVERITY: Always inspect surrounding NODE_ENV, feature flags, or upstream middleware before assigning Critical/High severity.\n"
        )

        specs = [s for s in REPORT_SPECS if selected_reports is None or s[0] in selected_reports]
        for idx, (filename, instruction) in enumerate(specs, 1):
            if on_progress:
                await on_progress(f"Architect generating {filename} ({idx}/{len(specs)})...")

            if filename in EVIDENCE_GATED_REPORTS:
                raw = await self.llm.chat(
                    model=self.model_id,
                    system=(
                        "You are a principal software architect performing a read-only engineering audit.\n"
                        + grounding_rules
                        + "8. EVIDENCE-OR-DROP JSON SCHEMA: Return ONLY valid JSON with keys:\n"
                        '   {"code_defects": [{"severity": "CRITICAL|HIGH|MEDIUM|LOW", "title": "...", "file": "relative/path.js", "line_start": 42, "verbatim_quote": "exact snippet from that file", "mechanism": "...", "fix": "..."}], "ops_maturity": ["max 3 concise bullets NOT already covered in DETECTED_DEFENSES_SNIPPETS"]}\n'
                        "   Every `code_defects` item MUST cite a real file from `file_inventory` and a `verbatim_quote` copied from the code/snippets (for missing-guard issues, quote the exact anchor line where the guard belongs). Items that fail disk verification will be discarded."
                    ),
                    user=f"=== PROJECT DOSSIER & SCOUT SUMMARIES ===\n{context_pack}\n\n=== YOUR TASK ===\n{instruction}",
                    max_tokens=2048,
                    temperature=0.2,
                )
                parsed = self.llm.extract_json(raw)
                if isinstance(parsed, dict) and ("code_defects" in parsed or "ops_maturity" in parsed):
                    md = _render_tiered_report(filename, EVIDENCE_GATED_REPORTS[filename], dossier, parsed)
                else:
                    md = raw
            else:
                md = await self.llm.chat(
                    model=self.model_id,
                    system=(
                        "You are a principal software architect performing a read-only engineering audit.\n"
                        + grounding_rules
                        + "8. SPLIT SCHEMA: Strictly separate Verified Runtime/Build Blockers (ONLY items from VERIFIED_RUNTIME_BLOCKERS) from Production Hardening.\n"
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
            "Never claim code/migrations/scripts/defenses are missing if they appear in REPO FACT SHEET (including detected_defenses), FILE INVENTORY, or RESOLVED ENDPOINTS. "
            "Strictly separate (a) Verified Runtime Blockers (only deterministic syntax/merge/broken-import issues) from (b) Production Hardening. "
            "Never flag /login, /register, /health or endpoints with auth_status verified_protected/unresolved_mount as unauthenticated. "
            "If a route delegates to an uninspected service file, mark it Unverified / Needs Callee Inspection."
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