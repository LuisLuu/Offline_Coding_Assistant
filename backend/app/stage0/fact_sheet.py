from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import yaml

_ENV_USE_RE = re.compile(r"(?:process\.env|import\.meta\.env)\.([A-Z][A-Z0-9_]{1,})")
_ENV_LINE_RE = re.compile(r"^\s*([A-Z][A-Z0-9_]{1,})\s*=", re.M)


def build_repo_fact_sheet(root: Path, files: list[Path]) -> dict[str, Any]:
    package_scripts: dict[str, dict[str, str]] = {}
    docker_services: dict[str, dict[str, Any]] = {}
    migrations: list[str] = []
    tests: list[str] = []
    docs: list[str] = []
    template_files: list[str] = []
    documented_env: set[str] = set()
    used_env: set[str] = set()

    for fp in files:
        rel = fp.relative_to(root).as_posix()
        low = rel.lower()
        name = fp.name.lower()

        if name == "package.json":
            try:
                pkg = json.loads(fp.read_text(encoding="utf-8", errors="ignore"))
                if isinstance(pkg.get("scripts"), dict) and pkg["scripts"]:
                    package_scripts[rel] = {str(k): str(v) for k, v in pkg["scripts"].items()}
            except Exception:
                pass
        elif "docker-compose" in name or name in ("compose.yml", "compose.yaml"):
            try:
                dc = yaml.safe_load(fp.read_text(encoding="utf-8", errors="ignore")) or {}
                for svc, cfg in (dc.get("services") or {}).items():
                    if not isinstance(cfg, dict):
                        continue
                    env_keys: list[str] = []
                    env_block = cfg.get("environment")
                    if isinstance(env_block, dict):
                        env_keys = [str(k) for k in env_block.keys()]
                    elif isinstance(env_block, list):
                        env_keys = [str(x).split("=", 1)[0].strip() for x in env_block if x]
                    documented_env.update(k for k in env_keys if k.isupper())
                    docker_services[str(svc)] = {
                        "ports": cfg.get("ports") or [],
                        "env_keys": env_keys[:20],
                    }
            except Exception:
                pass
        elif ".env.example" in name or ".env.sample" in name or ".env.template" in name:
            template_files.append(rel)
            txt = fp.read_text(encoding="utf-8", errors="ignore")
            documented_env.update(_ENV_LINE_RE.findall(txt))

        if fp.suffix.lower() == ".sql" or any(k in low for k in ("/migrations/", "migrate.", "seed.")):
            migrations.append(rel)
        if any(k in low for k in (".test.", ".spec.", "/tests/", "/__tests__/", "test-")):
            tests.append(rel)
        if fp.suffix.lower() == ".md":
            docs.append(rel)

        if fp.suffix.lower() in (".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx"):
            try:
                txt = fp.read_text(encoding="utf-8", errors="ignore")
                used_env.update(_ENV_USE_RE.findall(txt))
            except Exception:
                pass

    builtin_env = {"NODE_ENV", "PORT", "HOST", "PATH", "HOME", "PWD", "CI", "DEBUG"}
    undocumented = sorted(used_env - documented_env - builtin_env)
    return {
        "package_scripts": package_scripts,
        "docker_services": docker_services,
        "migrations_count": len(migrations),
        "migrations_sample": migrations[:12],
        "tests_count": len(tests),
        "tests_sample": tests[:10],
        "docs_count": len(docs),
        "docs_sample": docs[:10],
        "env_template_files": template_files,
        "documented_env_vars": sorted(documented_env)[:40],
        "used_env_vars": sorted(used_env)[:40],
        "undocumented_env_vars": undocumented[:25],
    }