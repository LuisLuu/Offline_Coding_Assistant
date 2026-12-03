from __future__ import annotations
import posixpath, re
from pathlib import Path
from app.schemas.dossier import FileAstSummary, ResolvedEndpoint

IMPORT_RE = re.compile(r"""import\s+(\w+)\s+from\s+['"]([^'"]+)['"]""")
REQUIRE_RE = re.compile(r"""(?:const|let|var)\s+(\w+)\s*=\s*require\s*\(\s*['"]([^'"]+)['"]\s*\)""")
USE_RE = re.compile(r"""\b(?:app|router)\.use\s*\(\s*['"]([^'"]+)['"]\s*,\s*([^)]+)\)""")

def _join_route(prefix: str, sub: str) -> str:
    p = "/" + prefix.strip("/")
    s = "/" + sub.strip("/") if sub.strip("/") else ""
    out = (p + s) if p != "/" else (s or "/")
    return re.sub(r"//+", "/", out)

def _resolve_import_path(base_file: str, rel_import: str, ast_by_path: dict[str, FileAstSummary]) -> str | None:
    if not rel_import.startswith("."):
        return None
    base_dir = posixpath.dirname(base_file)
    joined = posixpath.normpath(posixpath.join(base_dir, rel_import))
    candidates = [joined, f"{joined}.js", f"{joined}.ts", f"{joined}.mjs", f"{joined}/index.js", f"{joined}/index.ts"]
    for c in candidates:
        if c in ast_by_path:
            return c
    return None

def resolve_express_routes(root: Path, ast_files: list[FileAstSummary]) -> list[ResolvedEndpoint]:
    ast_by_path = {f.path: f for f in ast_files}
    resolved: list[ResolvedEndpoint] = []
    seen: set[tuple[str, str, str, str]] = set()

    for f in ast_files:
        fp = root / f.path
        if not fp.is_file():
            continue
        text = fp.read_text(encoding="utf-8", errors="ignore")
        if ".use(" not in text:
            continue

        var_to_file: dict[str, str] = {}
        for m in IMPORT_RE.finditer(text):
            target = _resolve_import_path(f.path, m.group(2), ast_by_path)
            if target:
                var_to_file[m.group(1)] = target
        for m in REQUIRE_RE.finditer(text):
            target = _resolve_import_path(f.path, m.group(2), ast_by_path)
            if target:
                var_to_file[m.group(1)] = target

        for m in USE_RE.finditer(text):
            prefix = m.group(1)
            raw_args = [a.strip() for a in m.group(2).split(",") if a.strip()]
            if not raw_args:
                continue
            router_var = raw_args[-1]
            middlewares = raw_args[:-1]
            target_path = var_to_file.get(router_var)
            if not target_path:
                continue
            target_ast = ast_by_path.get(target_path)
            if not target_ast or not target_ast.routes:
                continue
            for r in target_ast.routes:
                parts = r.split(" ", 1)
                if len(parts) != 2:
                    continue
                method, sub_path = parts[0].upper(), parts[1]
                full_path = _join_route(prefix, sub_path)
                key = (method, full_path, target_path, ",".join(middlewares))
                if key in seen:
                    continue
                seen.add(key)
                resolved.append(ResolvedEndpoint(
                    method=method,
                    full_path=full_path,
                    mount_prefix=prefix,
                    route_path=sub_path,
                    mount_file=f.path,
                    route_file=target_path,
                    middlewares=middlewares,
                ))

    return sorted(resolved, key=lambda e: (e.full_path, e.method))