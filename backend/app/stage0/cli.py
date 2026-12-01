from __future__ import annotations
import argparse
from collections import Counter
from pathlib import Path
from app.stage0.runner import Stage0ReconRunner

def main() -> None:
    ap = argparse.ArgumentParser(description="Stage 0 Deterministic Recon Engine")
    ap.add_argument("repo_path", type=Path, help="Path to target repository")
    ap.add_argument("--out", type=Path, default=None, help="Output project_dossier.json path")
    args = ap.parse_args()

    out = args.out or (args.repo_path.resolve() / "project_dossier.json")
    dossier = Stage0ReconRunner().run(args.repo_path, out_path=out)
    sevs = Counter(f.severity for f in dossier.security_findings)

    print(f"Stage 0 complete in {dossier.duration_seconds}s -> {out}")
    print(f"Files indexed : {dossier.total_files_indexed}")
    print(f"Tech stack    : {', '.join(dossier.manifest.tech_stack) or 'None'}")
    print(f"ORMs          : {', '.join(dossier.manifest.orms) or 'None'}")
    print(f"AST JS/TS     : {len(dossier.ast_files)} files | SQL tables: {len(dossier.sql_map.tables)} | SQL anti-patterns: {len(dossier.sql_map.anti_patterns)}")
    print(f"Security      : {len(dossier.security_findings)} findings {dict(sevs)}")
    if dossier.warnings:
        print(f"Warnings      : {dossier.warnings}")

if __name__ == "__main__":
    main()