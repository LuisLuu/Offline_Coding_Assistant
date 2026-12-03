from __future__ import annotations
import time
from collections import Counter
from pathlib import Path
from app.schemas.dossier import ProjectDossier
from app.stage0.filters import iter_project_files
from app.stage0.manifest import parse_manifests
from app.stage0.ast_mapper import map_js_ts_files
from app.stage0.route_resolver import resolve_express_routes
from app.stage0.syntax_checker import check_syntax_and_blockers
from app.stage0.fact_sheet import build_repo_fact_sheet
from app.stage0.sql_mapper import map_sql_files
from app.stage0.scanners import run_security_scanners

class Stage0ReconRunner:
    def run(self, repo_path: Path, out_path: Path | None = None) -> ProjectDossier:
        t0 = time.perf_counter()
        root = repo_path.resolve()
        if not root.is_dir():
            raise FileNotFoundError(f"Repository path not found: {root}")

        files = iter_project_files(root)
        file_inventory = [f.relative_to(root).as_posix() for f in files]
        ext_counts = Counter((f.suffix.lower() or "<no-ext>") for f in files)
        manifest = parse_manifests(root)
        ast_files, repo_map_text = map_js_ts_files(root, files)
        resolved_endpoints = resolve_express_routes(root, ast_files)
        sql_map = map_sql_files(root, files)
        findings, warnings = run_security_scanners(root, files)

        dossier = ProjectDossier(
            repo_root=str(root),
            duration_seconds=round(time.perf_counter() - t0, 2),
            total_files_indexed=len(files),
            files_by_extension=dict(ext_counts.most_common(20)),
            file_inventory=file_inventory,
            manifest=manifest,
            ast_files=ast_files,
            resolved_endpoints=resolved_endpoints,
            runtime_blockers=check_syntax_and_blockers(root, files),
            fact_sheet=build_repo_fact_sheet(root, files),
            repo_map_text=repo_map_text,
            sql_map=sql_map,
            security_findings=findings,
            warnings=warnings,
        )
        if out_path is not None:
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(dossier.model_dump_json(indent=2), encoding="utf-8")
        return dossier