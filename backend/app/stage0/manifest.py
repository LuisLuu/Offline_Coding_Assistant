from __future__ import annotations
import json, re
from pathlib import Path
import yaml
from app.schemas.dossier import ManifestInfo

FRAMEWORK_HINTS = {
    "next": "Next.js", "react": "React", "vite": "Vite", "express": "Express",
    "fastify": "Fastify", "hono": "Hono", "@nestjs/core": "NestJS",
    "tailwindcss": "Tailwind CSS", "typescript": "TypeScript",
    "pg": "PostgreSQL (pg)", "mysql2": "MySQL (mysql2)", "sqlite3": "SQLite",
    "better-sqlite3": "SQLite", "ioredis": "Redis", "redis": "Redis",
}
ORM_HINTS = {
    "prisma": "Prisma", "@prisma/client": "Prisma", "drizzle-orm": "Drizzle",
    "sequelize": "Sequelize", "knex": "Knex", "typeorm": "TypeORM", "mongoose": "Mongoose",
}

def parse_manifests(root: Path) -> ManifestInfo:
    info = ManifestInfo()
    tech: set[str] = set()
    orms: set[str] = set()
    ports: set[str] = set()
    env_vars: set[str] = set()

    pkg = root / "package.json"
    if pkg.is_file():
        try:
            data = json.loads(pkg.read_text(encoding="utf-8", errors="ignore"))
            info.project_name = data.get("name")
            info.scripts = {k: str(v) for k, v in (data.get("scripts") or {}).items()}
            deps = list((data.get("dependencies") or {}).keys())
            dev_deps = list((data.get("devDependencies") or {}).keys())
            info.dependencies = deps
            info.dev_dependencies = dev_deps
            for dep in deps + dev_deps:
                if dep in FRAMEWORK_HINTS:
                    tech.add(FRAMEWORK_HINTS[dep])
                if dep in ORM_HINTS:
                    orms.add(ORM_HINTS[dep])
        except Exception:
            pass

    if (root / "tsconfig.json").is_file():
        info.has_tsconfig = True
        tech.add("TypeScript")

    # Never read .env secret values — only inspect .env.example / .env.sample keys
    for name in (".env.example", ".env.sample", ".env.template"):
        env_file = root / name
        if env_file.is_file():
            for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
                m = re.match(r"^\s*([A-Z][A-Z0-9_]+)\s*=", line)
                if m:
                    env_vars.add(m.group(1))

    dockerfile = root / "Dockerfile"
    if dockerfile.is_file():
        tech.add("Docker")
        for line in dockerfile.read_text(encoding="utf-8", errors="ignore").splitlines():
            m = re.match(r"^\s*EXPOSE\s+(.+)", line, re.I)
            if m:
                for p in m.group(1).split():
                    ports.add(p.strip())

    for cname in ("docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"):
        cfile = root / cname
        if cfile.is_file():
            tech.add("Docker Compose")
            try:
                cdata = yaml.safe_load(cfile.read_text(encoding="utf-8", errors="ignore")) or {}
                for svc_name, svc in (cdata.get("services") or {}).items():
                    info.docker_services.append(str(svc_name))
                    for p in (svc or {}).get("ports") or []:
                        ports.add(str(p))
                    env = (svc or {}).get("environment") or {}
                    if isinstance(env, dict):
                        env_vars.update(str(k) for k in env.keys())
                    elif isinstance(env, list):
                        for item in env:
                            env_vars.add(str(item).split("=", 1)[0])
            except Exception:
                pass

    if (root / "prisma" / "schema.prisma").is_file():
        orms.add("Prisma")

    readme = root / "README.md"
    if readme.is_file():
        info.readme_excerpt = readme.read_text(encoding="utf-8", errors="ignore")[:2500]

    info.tech_stack = sorted(tech)
    info.orms = sorted(orms)
    info.ports = sorted(ports)
    info.env_vars = sorted(env_vars)
    return info