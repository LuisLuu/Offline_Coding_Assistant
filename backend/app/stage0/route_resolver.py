from __future__ import annotations

import posixpath
import re
from pathlib import Path
from typing import Any

from tree_sitter import Language, Parser
import tree_sitter_javascript as tsjs
import tree_sitter_typescript as tsts

from app.schemas.dossier import FileAstSummary, ResolvedEndpoint

_LANGS = {
    ".js": Language(tsjs.language()),
    ".mjs": Language(tsjs.language()),
    ".cjs": Language(tsjs.language()),
    ".jsx": Language(tsjs.language()),
    ".ts": Language(tsts.language_typescript()),
    ".tsx": Language(tsts.language_tsx()),
}
_HTTP_METHODS = {"get", "post", "put", "patch", "delete", "all"}
_AUTH_MW_RE = re.compile(
    r"(?:auth|verify|jwt|token|session|protect|guard|require|rbac|role|admin|passport|clerk|apikey|api_key)",
    re.I,
)
_PUBLIC_PATH_RE = re.compile(
    r"(?:^|/)(?:health|healthz|ready|ping|login|signin|register|signup|logout|refresh|callback|oauth|webhook|public)(?:/|$)",
    re.I,
)
_TEST_FILE_RE = re.compile(
    r"(?:^|/)(?:__tests__|tests|test)/|(?:^|/)test-[^/]+$|\.(?:test|spec)\.[^.]+$",
    re.I,
)


def _txt(node: Any, src: bytes) -> str:
    return src[node.start_byte:node.end_byte].decode("utf-8", errors="ignore").strip()


def _unquote(node: Any, src: bytes) -> str | None:
    if node.type in ("string", "template_string"):
        raw = _txt(node, src)
        if len(raw) >= 2 and raw[0] in ("'", '"', "`") and raw[-1] == raw[0]:
            return raw[1:-1]
    return None


def _summarize_mw(node: Any, src: bytes) -> str:
    t = _txt(node, src)
    if node.type == "call_expression":
        fn = node.child_by_field_name("function")
        if fn:
            return f"{_txt(fn, src)}(...)"[:60]
    if node.type in ("arrow_function", "function_expression"):
        return "<inline_fn>"
    return re.sub(r"\s+", " ", t)[:60]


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
    candidates = [
        joined,
        f"{joined}.js", f"{joined}.ts", f"{joined}.mjs", f"{joined}.cjs",
        f"{joined}/index.js", f"{joined}/index.ts",
    ]
    for c in candidates:
        if c in ast_by_path:
            return c
    return None


def _classify_auth(full_path: str, middlewares: list[str], is_mounted: bool) -> str:
    if any(_AUTH_MW_RE.search(m) for m in middlewares):
        return "verified_protected"
    if _PUBLIC_PATH_RE.search(full_path):
        return "known_public_route"
    if not is_mounted:
        return "unresolved_mount"
    return "mounted_no_auth"


def _parse_express_file(rel_path: str, src: bytes, lang: Language, ast_by_path: dict[str, FileAstSummary]) -> dict[str, Any]:
    parser = Parser(lang)
    tree = parser.parse(src)

    imports: dict[str, str] = {}
    file_level_uses: list[tuple[int, str, list[str]]] = []   # (start_byte, obj_name, mws)
    path_mounts: list[tuple[str, str, list[str], str]] = []   # (obj_name, prefix, mws, target_var)
    route_defs: list[dict[str, Any]] = []

    def walk(node: Any) -> None:
        t = node.type

        # ESM imports: import foo from './routes/foo' and import { foo } from ...
        if t == "import_statement":
            source_node = node.child_by_field_name("source")
            if source_node:
                rel_imp = _unquote(source_node, src)
                target = _resolve_import_path(rel_path, rel_imp, ast_by_path) if rel_imp else None
                if target:
                    for ch in node.named_children:
                        if ch.type == "import_clause":
                            for sub in ch.named_children:
                                if sub.type == "identifier":
                                    imports[_txt(sub, src)] = target
                                elif sub.type == "named_imports":
                                    for spec in sub.named_children:
                                        alias = spec.child_by_field_name("alias") or spec.child_by_field_name("name")
                                        if alias:
                                            imports[_txt(alias, src)] = target

        # CommonJS require: const foo = require('./routes/foo')
        elif t == "variable_declarator":
            name_node = node.child_by_field_name("name")
            val_node = node.child_by_field_name("value")
            if name_node and val_node and val_node.type == "call_expression":
                fn = val_node.child_by_field_name("function")
                args = val_node.child_by_field_name("arguments")
                if fn and _txt(fn, src) == "require" and args and args.named_children:
                    rel_imp = _unquote(args.named_children[0], src)
                    target = _resolve_import_path(rel_path, rel_imp, ast_by_path) if rel_imp else None
                    if target:
                        if name_node.type == "identifier":
                            imports[_txt(name_node, src)] = target
                        elif name_node.type == "object_pattern":
                            for prop in name_node.named_children:
                                imports[_txt(prop, src).split(":")[-1].strip()] = target

        # Call expressions: app.use / router.use / router.get / app.post
        elif t == "call_expression":
            fn = node.child_by_field_name("function")
            args_node = node.child_by_field_name("arguments")
            if fn and fn.type == "member_expression" and args_node and args_node.named_children:
                obj = fn.child_by_field_name("object")
                prop = fn.child_by_field_name("property")
                if obj and prop:
                    obj_name = _txt(obj, src)
                    method = _txt(prop, src).lower()
                    args = list(args_node.named_children)

                    if method == "use":
                        first_str = _unquote(args[0], src)
                        if first_str is not None and len(args) >= 2:
                            # app.use('/api/sessions', mw1, mw2, sessionsRouter)
                            last_arg = args[-1]
                            target_var = _txt(last_arg, src) if last_arg.type == "identifier" else ""
                            mws = [_summarize_mw(a, src) for a in args[1:-1]]
                            if target_var:
                                path_mounts.append((obj_name, first_str, mws, target_var))
                            else:
                                # e.g. app.use('/api', verifyToken) — path-scoped middleware
                                file_level_uses.append((node.start_byte, f"{obj_name}:{first_str}", [_summarize_mw(a, src) for a in args[1:]]))
                        elif first_str is None:
                            # router.use(verifyToken) or app.use(cors(...))
                            mws = [_summarize_mw(a, src) for a in args]
                            file_level_uses.append((node.start_byte, obj_name, mws))

                    elif method in _HTTP_METHODS:
                        route_path = _unquote(args[0], src)
                        # Express routes take (path, ...handlers) and start with '/' or '*'
                        # Filters out headers.get('retry-after'), map.get('key'), map.delete('id')
                        if route_path is not None and len(args) >= 2 and (route_path.startswith("/") or route_path == "*"):
                            per_route_mws = [_summarize_mw(a, src) for a in args[1:-1]] if len(args) >= 3 else []
                            route_defs.append({
                                "obj": obj_name,
                                "method": method.upper(),
                                "path": route_path,
                                "middlewares": per_route_mws,
                                "start_byte": node.start_byte,
                            })

        for ch in node.children:
            walk(ch)

    walk(tree.root_node)
    return {
        "imports": imports,
        "file_level_uses": file_level_uses,
        "path_mounts": path_mounts,
        "route_defs": route_defs,
    }


def resolve_express_routes(root: Path, ast_files: list[FileAstSummary]) -> list[ResolvedEndpoint]:
    ast_by_path = {f.path: f for f in ast_files}
    parsed: dict[str, dict[str, Any]] = {}

    for f in ast_files:
        if _TEST_FILE_RE.search(f.path):
            continue
        ext = Path(f.path).suffix.lower()
        lang = _LANGS.get(ext)
        if not lang:
            continue
        fp = root / f.path
        if not fp.is_file():
            continue
        parsed[f.path] = _parse_express_file(f.path, fp.read_bytes(), lang, ast_by_path)

    resolved: list[ResolvedEndpoint] = []
    seen: set[tuple[str, str, str, str]] = set()
    mounted_files: set[str] = set()

    def _dedup_mws(seq: list[str]) -> list[str]:
        out: list[str] = []
        for item in seq:
            if item and item not in out:
                out.append(item)
        return out

    def _effective_file_mws(file_info: dict[str, Any], obj_name: str, route_byte: int) -> list[str]:
        mws: list[str] = []
        for use_byte, use_obj, use_mws in file_info["file_level_uses"]:
            if use_obj == obj_name and use_byte < route_byte:
                mws.extend(use_mws)
        return mws

    # 1. Resolve mounted sub-routers: app.use('/prefix', ...mw, subRouter)
    for mount_file, minfo in parsed.items():
        # Collect path-scoped middlewares declared on app in mount_file (e.g. app.use('/api', verifyToken))
        scoped_parent_mws: list[tuple[str, list[str]]] = []
        for _, use_obj, use_mws in minfo["file_level_uses"]:
            if ":" in use_obj:
                _, scope_prefix = use_obj.split(":", 1)
                scoped_parent_mws.append((scope_prefix, use_mws))

        for _, prefix, mount_mws, target_var in minfo["path_mounts"]:
            target_path = minfo["imports"].get(target_var)
            if not target_path or target_path not in parsed:
                continue
            mounted_files.add(target_path)
            tinfo = parsed[target_path]

            parent_prefix_mws: list[str] = []
            for scope_prefix, smws in scoped_parent_mws:
                if prefix.startswith(scope_prefix):
                    parent_prefix_mws.extend(smws)

            for r in tinfo["route_defs"]:
                file_mws = _effective_file_mws(tinfo, r["obj"], r["start_byte"])
                all_mws = _dedup_mws(parent_prefix_mws + mount_mws + file_mws + r["middlewares"])
                full_path = _join_route(prefix, r["path"])
                key = (r["method"], full_path, target_path, ",".join(all_mws))
                if key in seen:
                    continue
                seen.add(key)
                resolved.append(ResolvedEndpoint(
                    method=r["method"],
                    full_path=full_path,
                    mount_prefix=prefix,
                    route_path=r["path"],
                    mount_file=mount_file,
                    route_file=target_path,
                    middlewares=all_mws,
                    auth_status=_classify_auth(full_path, all_mws, is_mounted=True),
                ))

    # 2. Direct app.<method>(...) routes AND unmounted router files (flagged explicitly as unresolved_mount)
    for fpath, finfo in parsed.items():
        if fpath in mounted_files:
            continue
        for r in finfo["route_defs"]:
            is_direct_app = r["obj"].lower() == "app"
            file_mws = _effective_file_mws(finfo, r["obj"], r["start_byte"])
            all_mws = _dedup_mws(file_mws + r["middlewares"])
            full_path = _join_route("/", r["path"])
            key = (r["method"], full_path, fpath, ",".join(all_mws))
            if key in seen:
                continue
            seen.add(key)
            resolved.append(ResolvedEndpoint(
                method=r["method"],
                full_path=full_path,
                mount_prefix="/" if is_direct_app else "",
                route_path=r["path"],
                mount_file=fpath if is_direct_app else "",
                route_file=fpath,
                middlewares=all_mws,
                auth_status=_classify_auth(full_path, all_mws, is_mounted=is_direct_app),
            ))

    return sorted(resolved, key=lambda e: (e.full_path, e.method))