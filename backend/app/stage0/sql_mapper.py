from __future__ import annotations
import re
from pathlib import Path
import sqlglot
from sqlglot import exp
from app.schemas.dossier import SqlMap, SqlTableInfo, SqlQueryInfo

NON_ORDERABLE_TYPES = ("UUID", "JSON", "JSONB", "VECTOR")

def map_sql_files(root: Path, files: list[Path]) -> SqlMap:
    sql_map = SqlMap()
    table_col_types: dict[str, dict[str, str]] = {}

    for f in files:
        if f.suffix.lower() != ".sql":
            continue
        rel = f.relative_to(root).as_posix()
        text = f.read_text(encoding="utf-8", errors="ignore")
        try:
            statements = sqlglot.parse(text, error_level=sqlglot.ErrorLevel.IGNORE)
        except Exception:
            continue

        for stmt in statements:
            if stmt is None:
                continue
            if isinstance(stmt, exp.Create) and str(stmt.args.get("kind") or "").upper() == "TABLE":
                schema = stmt.this
                tbl_node = schema.this if isinstance(schema, exp.Schema) else schema
                tbl_name = tbl_node.name if tbl_node else "unknown"
                cols, col_types, pks, fks = [], {}, [], []
                for col in stmt.find_all(exp.ColumnDef):
                    cname = col.name
                    cols.append(cname)
                    ctype = col.args.get("kind")
                    col_types[cname] = ctype.sql().upper() if ctype else "UNKNOWN"
                    if col.find(exp.PrimaryKeyColumnConstraint):
                        pks.append(cname)
                for pk in stmt.find_all(exp.PrimaryKey):
                    pks.extend(c.name for c in pk.find_all(exp.Identifier) if c.name)
                for ref in stmt.find_all(exp.Reference):
                    ref_tbl = ref.find(exp.Table)
                    if ref_tbl:
                        fks.append(ref_tbl.name)
                sql_map.tables.append(SqlTableInfo(
                    name=tbl_name, source_file=rel,
                    columns=cols, column_types=col_types,
                    primary_keys=sorted(set(pks)), foreign_keys=sorted(set(fks)),
                ))
                table_col_types[tbl_name.lower()] = {k.lower(): v for k, v in col_types.items()}
                if not pks:
                    sql_map.anti_patterns.append(f"{rel}: Table '{tbl_name}' has no explicit PRIMARY KEY.")
            elif isinstance(stmt, (exp.Select, exp.Insert, exp.Update, exp.Delete)):
                tables = sorted({t.name for t in stmt.find_all(exp.Table) if t.name})
                has_star = bool(list(stmt.find_all(exp.Star)))
                sql_map.queries.append(SqlQueryInfo(
                    source_file=rel, operation=stmt.key.upper(), tables=tables, uses_select_star=has_star
                ))
                if has_star and isinstance(stmt, exp.Select):
                    sql_map.anti_patterns.append(f"{rel}: Uses SELECT * on {', '.join(tables) or 'query'}.")

    # Cross-file check: detect MIN()/MAX() on UUID/JSONB/VECTOR columns inside JS/TS SQL queries
    if table_col_types:
        agg_rx = re.compile(r"\b(MIN|MAX)\s*\(\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\)", re.I)
        from_rx = re.compile(r"\bFROM\s+([a-zA-Z_][a-zA-Z0-9_]*)", re.I)
        for f in files:
            if f.suffix.lower() not in {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}:
                continue
            rel = f.relative_to(root).as_posix()
            text = f.read_text(encoding="utf-8", errors="ignore")
            referenced_tables = [m.group(1).lower() for m in from_rx.finditer(text)]
            for m in agg_rx.finditer(text):
                fn_name, col_name = m.group(1).upper(), m.group(2).lower()
                for tbl in set(referenced_tables):
                    ctype = table_col_types.get(tbl, {}).get(col_name)
                    if ctype and any(bad in ctype for bad in NON_ORDERABLE_TYPES):
                        sql_map.anti_patterns.append(
                            f"{rel}: {fn_name}({col_name}) called on {ctype} column of table '{tbl}' (PostgreSQL runtime error: function {fn_name.lower()}({ctype.lower()}) does not exist)."
                        )

    return sql_map