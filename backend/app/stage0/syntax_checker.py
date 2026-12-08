from __future__ import annotations

import ast
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from tree_sitter import Language, Parser
import tree_sitter_javascript as tsjs
import tree_sitter_typescript as tsts

from app.stage0.filters import IGNORE_DIRS

APP_ROOT = Path(__file__).resolve().parents[3]
TOOLS_DIR = APP_ROOT / "engine" / "tools"

_MERGE_RE = re.compile(r"^(<{7}\s|={7}$|>{7}\s)", re.M)
_JS_LANG = Language(tsjs.language())
_TS_LANG = Language(tsts.language_typescript())
_TSX_LANG = Language(tsts.language_tsx())
_TEST_FILE_RE = re.compile(
    r"(?:^|/)(?:__tests__|tests|test)/|(?:^|/)test-[^/]+$|\.(?:test|spec)\.[^.]+$",
    re.I,
)
_HIGH_SIGNAL_RULES = (
    "no-shadow",
    "no-dupe-keys",
    "no-unreachable",
    "no-const-assign",
    "no-unused-vars",
    "no-redeclare",
    "no-self-assign",
)


def _find_oxlint() -> str | None:
    local = TOOLS_DIR / "oxlint.exe"
    if local.is_file():
        return str(local)
    if TOOLS_DIR.is_dir():
        hit = next(TOOLS_DIR.glob("oxlint*.exe"), None)
        if hit and hit.is_file():
            return str(hit)
    return shutil.which("oxlint")


def _offset_to_line(file_path: Path, offset: int) -> int:
    try:
        raw = file_path.read_bytes()
        return raw[: max(0, offset)].count(b"\n") + 1
    except Exception:
        return 1


def _run_oxlint(root: Path) -> tuple[bool, list[dict[str, Any]]]:
    oxlint_bin = _find_oxlint()
    if not oxlint_bin:
        return False, []

    cmd = [
        oxlint_bin,
        "--format", "json",
        "-D", "no-shadow",
        "-W", "no-unused-vars",
        ".",
    ]
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except Exception:
        return False, []

    raw_out = (proc.stdout or "").strip()
    if not raw_out.startswith("{"):
        return False, []

    try:
        payload = json.loads(raw_out)
    except Exception:
        return False, []

    parse_errors: list[dict[str, Any]] = []
    lint_defects: list[dict[str, Any]] = []

    for diag in payload.get("diagnostics") or []:
        rel = str(diag.get("filename") or "").replace("\\", "/").lstrip("./")
        if not rel or any(part in IGNORE_DIRS for part in Path(rel).parts):
            continue

        code = str(diag.get("code") or "").strip()
        msg = str(diag.get("message") or "Lint error").strip()
        sev = str(diag.get("severity") or "warning").lower()

        line_no = 1
        labels = diag.get("labels") or []
        if labels and isinstance(labels[0], dict):
            span = labels[0].get("span") or {}
            if isinstance(span.get("line"), int) and span["line"] > 0:
                line_no = span["line"]
            elif isinstance(span.get("offset"), int):
                line_no = _offset_to_line(root / rel, span["offset"])

        # Oxlint emits empty code (or parse-category diagnostics) for real syntax failures
        is_parse_error = (not code) or ("parse" in code.lower()) or ("syntax" in msg.lower())
        if is_parse_error:
            parse_errors.append({
                "file": rel,
                "line": line_no,
                "kind": "syntax_error",
                "tool": "oxlint",
                "rule": code or "parse_error",
                "message": msg[:200],
            })
        elif sev == "error" or any(r in code for r in _HIGH_SIGNAL_RULES):
            # Skip noisy unused function-parameter warnings (Express's `next`, stub overrides) and test scripts
            if "no-unused-vars" in code and (
                msg.startswith("Parameter '") or _TEST_FILE_RE.search(rel)
            ):
                continue
            lint_defects.append({
                "file": rel,
                "line": line_no,
                "kind": "structural_lint",
                "tool": "oxlint",
                "rule": code,
                "severity": sev,
                "message": f"[{code}] {msg}"[:200],
            })

    # Prioritize hard lint errors (e.g. no-shadow) ahead of warnings
    lint_defects.sort(key=lambda d: 0 if d.get("severity") == "error" else 1)
    return True, (parse_errors[:20] + lint_defects[:20])

def _ts_errors(src_bytes: bytes, lang: Language, is_jsx: bool = False, max_hits: int = 3) -> list[tuple[int, str]]:
    parser = Parser(lang)
    tree = parser.parse(src_bytes)
    if not tree.root_node.has_error:
        return []
    lines = src_bytes.decode("utf-8", errors="ignore").splitlines()
    hits: list[tuple[int, str]] = []
    seen_lines: set[int] = set()
    stack = [tree.root_node]
    while stack and len(hits) < max_hits:
        node = stack.pop()
        if node.type == "ERROR" or node.is_missing:
            ln = node.start_point[0] + 1
            if ln not in seen_lines:
                snippet = lines[ln - 1].strip()[:120] if 0 < ln <= len(lines) else ""
                # Suppress tree-sitter-javascript false positive on bare '&' inside JSX text nodes
                if is_jsx and "&" in snippet and "&&" not in snippet:
                    continue
                seen_lines.add(ln)
                kind = f"missing token near '{node.type}'" if node.is_missing else "syntax error"
                hits.append((ln, f"{kind}: {snippet}"))
        elif node.has_error:
            for ch in reversed(node.children):
                if ch.has_error or ch.type == "ERROR" or ch.is_missing:
                    stack.append(ch)
    return hits


def check_syntax_and_blockers(root: Path, files: list[Path]) -> list[dict[str, Any]]:
    blockers: list[dict[str, Any]] = []
    oxlint_ran, oxlint_hits = _run_oxlint(root)
    blockers.extend(oxlint_hits)

    for fp in files:
        if len(blockers) >= 50:
            break
        rel = fp.relative_to(root).as_posix()
        ext = fp.suffix.lower()
        try:
            raw = fp.read_bytes()
        except Exception:
            continue
        if len(raw) > 1_000_000:
            continue
        text = raw.decode("utf-8", errors="ignore")

        m = _MERGE_RE.search(text)
        if m:
            ln = text[: m.start()].count("\n") + 1
            blockers.append({
                "file": rel,
                "line": ln,
                "kind": "merge_conflict",
                "message": "Unresolved Git merge conflict marker detected",
            })

        # Only fall back to Tree-sitter for JS/TS syntax when oxlint.exe is unavailable
        if not oxlint_ran:
            if ext in (".js", ".mjs", ".cjs", ".jsx"):
                for ln, msg in _ts_errors(raw, _JS_LANG, is_jsx=(ext == ".jsx")):
                    blockers.append({"file": rel, "line": ln, "kind": "syntax_error", "message": msg})
            elif ext == ".ts":
                for ln, msg in _ts_errors(raw, _TS_LANG):
                    blockers.append({"file": rel, "line": ln, "kind": "syntax_error", "message": msg})
            elif ext == ".tsx":
                for ln, msg in _ts_errors(raw, _TSX_LANG, is_jsx=True):
                    blockers.append({"file": rel, "line": ln, "kind": "syntax_error", "message": msg})

        if ext == ".py":
            try:
                ast.parse(text, filename=rel)
            except SyntaxError as exc:
                blockers.append({
                    "file": rel,
                    "line": exc.lineno or 1,
                    "kind": "syntax_error",
                    "message": f"Python SyntaxError: {exc.msg}",
                })
        elif fp.name.lower() == "package.json":
            try:
                json.loads(text)
            except Exception as exc:
                blockers.append({
                    "file": rel,
                    "line": getattr(exc, "lineno", 1),
                    "kind": "invalid_json",
                    "message": f"Invalid package.json: {exc}",
                })

    return blockers