from __future__ import annotations

import ast
import json
import re
from pathlib import Path
from typing import Any

from tree_sitter import Language, Parser
import tree_sitter_javascript as tsjs
import tree_sitter_typescript as tsts

_MERGE_RE = re.compile(r"^(<{7}\s|={7}$|>{7}\s)", re.M)
_JS_LANG = Language(tsjs.language())
_TS_LANG = Language(tsts.language_typescript())
_TSX_LANG = Language(tsts.language_tsx())


def _ts_errors(src_bytes: bytes, lang: Language, max_hits: int = 3) -> list[tuple[int, str]]:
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
                seen_lines.add(ln)
                snippet = lines[ln - 1].strip()[:120] if 0 < ln <= len(lines) else ""
                kind = f"missing token near '{node.type}'" if node.is_missing else "syntax error"
                hits.append((ln, f"{kind}: {snippet}"))
        elif node.has_error:
            for ch in reversed(node.children):
                if ch.has_error or ch.type == "ERROR" or ch.is_missing:
                    stack.append(ch)
    return hits


def check_syntax_and_blockers(root: Path, files: list[Path]) -> list[dict[str, Any]]:
    blockers: list[dict[str, Any]] = []
    for fp in files:
        if len(blockers) >= 40:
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
                "file": rel, "line": ln, "kind": "merge_conflict",
                "message": "Unresolved Git merge conflict marker detected",
            })

        if ext in (".js", ".mjs", ".cjs", ".jsx"):
            for ln, msg in _ts_errors(raw, _JS_LANG):
                blockers.append({"file": rel, "line": ln, "kind": "syntax_error", "message": msg})
        elif ext == ".ts":
            for ln, msg in _ts_errors(raw, _TS_LANG):
                blockers.append({"file": rel, "line": ln, "kind": "syntax_error", "message": msg})
        elif ext == ".tsx":
            for ln, msg in _ts_errors(raw, _TSX_LANG):
                blockers.append({"file": rel, "line": ln, "kind": "syntax_error", "message": msg})
        elif ext == ".py":
            try:
                ast.parse(text, filename=rel)
            except SyntaxError as exc:
                blockers.append({
                    "file": rel, "line": exc.lineno or 1, "kind": "syntax_error",
                    "message": f"Python SyntaxError: {exc.msg}",
                })
        elif fp.name.lower() == "package.json":
            try:
                json.loads(text)
            except Exception as exc:
                blockers.append({
                    "file": rel, "line": getattr(exc, "lineno", 1), "kind": "invalid_json",
                    "message": f"Invalid package.json: {exc}",
                })
    return blockers