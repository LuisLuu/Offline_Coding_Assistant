from __future__ import annotations
from pathlib import Path
import sqlglot
from sqlglot import exp
from app.schemas.dossier import SqlMap, SqlTableInfo, SqlQueryInfo

def map_sql_files(root: Path, files: list[Path]) -> SqlMap:
    sql_map = SqlMap()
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
                cols, pks, fks = [], [], []
                for col in stmt.find_all(exp.ColumnDef):
                    cols.append(col.name)
                    if col.find(exp.PrimaryKeyColumnConstraint):
                        pks.append(col.name)
                for pk in stmt.find_all(exp.PrimaryKey):
                    pks.extend(c.name for c in pk.find_all(exp.Identifier) if c.name)
                for ref in stmt.find_all(exp.Reference):
                    ref_tbl = ref.find(exp.Table)
                    if ref_tbl:
                        fks.append(ref_tbl.name)
                sql_map.tables.append(SqlTableInfo(
                    name=tbl_name, source_file=rel,
                    columns=cols, primary_keys=sorted(set(pks)), foreign_keys=sorted(set(fks)),
                ))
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
    return sql_map