from __future__ import annotations
from pathlib import Path
from tree_sitter import Language, Parser
import tree_sitter_javascript as tsjs
import tree_sitter_typescript as tsts
from app.schemas.dossier import FileAstSummary

LANGS = {
    ".js":  ("javascript", Language(tsjs.language())),
    ".mjs": ("javascript", Language(tsjs.language())),
    ".cjs": ("javascript", Language(tsjs.language())),
    ".jsx": ("jsx",        Language(tsjs.language())),
    ".ts":  ("typescript", Language(tsts.language_typescript())),
    ".tsx": ("tsx",        Language(tsts.language_tsx())),
}
HTTP_METHODS = {"get", "post", "put", "patch", "delete", "all"}

def _text(node, src: bytes) -> str:
    return src[node.start_byte:node.end_byte].decode("utf-8", errors="ignore")

def map_js_ts_files(root: Path, files: list[Path]) -> tuple[list[FileAstSummary], str]:
    summaries: list[FileAstSummary] = []
    map_lines: list[str] = []

    for f in files:
        ext = f.suffix.lower()
        if ext not in LANGS:
            continue
        lang_name, lang = LANGS[ext]
        src = f.read_bytes()
        parser = Parser(lang)
        tree = parser.parse(src)

        imports, exports, functions, classes, routes = [], [], [], [], []

        def walk(node):
            t = node.type
            if t == "import_statement":
                s = node.child_by_field_name("source")
                if s:
                    imports.append(_text(s, src).strip("'\""))
            elif t == "function_declaration":
                n = node.child_by_field_name("name")
                if n:
                    functions.append(_text(n, src))
            elif t == "class_declaration":
                n = node.child_by_field_name("name")
                if n:
                    classes.append(_text(n, src))
            elif t == "variable_declarator":
                n = node.child_by_field_name("name")
                v = node.child_by_field_name("value")
                if n and v and v.type in ("arrow_function", "function_expression"):
                    functions.append(_text(n, src))
            elif t == "export_statement":
                decl = node.child_by_field_name("declaration")
                if decl:
                    n = decl.child_by_field_name("name")
                    if n:
                        exports.append(_text(n, src))
                    elif decl.type in ("lexical_declaration", "variable_declaration"):
                        for c in decl.named_children:
                            if c.type == "variable_declarator":
                                cn = c.child_by_field_name("name")
                                if cn:
                                    exports.append(_text(cn, src))
            elif t == "call_expression":
                fn = node.child_by_field_name("function")
                args = node.child_by_field_name("arguments")
                if fn and fn.type == "member_expression" and args and args.named_children:
                    prop = fn.child_by_field_name("property")
                    first = args.named_children[0]
                    if (
                        prop
                        and _text(prop, src).lower() in HTTP_METHODS
                        and first.type == "string"
                        and len(args.named_children) >= 2
                    ):
                        route_path = _text(first, src).strip("'\"")
                        if route_path.startswith("/") or route_path == "*":
                            routes.append(f"{_text(prop, src).upper()} {route_path}")

            for child in node.children:
                walk(child)

        walk(tree.root_node)
        rel = f.relative_to(root).as_posix()
        summary = FileAstSummary(
            path=rel,
            language=lang_name,
            lines=src.count(b"\n") + 1,
            imports=sorted(set(imports)),
            exports=sorted(set(exports)),
            functions=sorted(set(functions)),
            classes=sorted(set(classes)),
            routes=sorted(set(routes)),
        )
        summaries.append(summary)

        parts = []
        if summary.routes: parts.append("routes=[" + ", ".join(summary.routes) + "]")
        if summary.classes: parts.append("classes=[" + ", ".join(summary.classes) + "]")
        if summary.exports: parts.append("exports=[" + ", ".join(summary.exports) + "]")
        if summary.functions: parts.append("fns=[" + ", ".join(summary.functions[:12]) + "]")
        if parts:
            map_lines.append(f"{rel}: " + " | ".join(parts))

    return summaries, "\n".join(map_lines[:300])