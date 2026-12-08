from __future__ import annotations
from datetime import datetime, timezone
from typing import Literal
from pydantic import BaseModel, Field

class ManifestInfo(BaseModel):
    project_name: str | None = None
    tech_stack: list[str] = Field(default_factory=list)
    scripts: dict[str, str] = Field(default_factory=dict)
    dependencies: list[str] = Field(default_factory=list)
    dev_dependencies: list[str] = Field(default_factory=list)
    ports: list[str] = Field(default_factory=list)
    env_vars: list[str] = Field(default_factory=list)
    orms: list[str] = Field(default_factory=list)
    docker_services: list[str] = Field(default_factory=list)
    has_tsconfig: bool = False
    readme_excerpt: str = ""

class FileAstSummary(BaseModel):
    path: str
    language: str
    lines: int
    imports: list[str] = Field(default_factory=list)
    exports: list[str] = Field(default_factory=list)
    functions: list[str] = Field(default_factory=list)
    classes: list[str] = Field(default_factory=list)
    routes: list[str] = Field(default_factory=list)

class ResolvedEndpoint(BaseModel):
    method: str
    full_path: str
    mount_prefix: str
    route_path: str
    mount_file: str
    route_file: str
    middlewares: list[str] = Field(default_factory=list)
    auth_status: str = "unresolved_mount"
    
class SqlTableInfo(BaseModel):
    name: str
    source_file: str
    columns: list[str] = Field(default_factory=list)
    column_types: dict[str, str] = Field(default_factory=dict)
    primary_keys: list[str] = Field(default_factory=list)
    foreign_keys: list[str] = Field(default_factory=list)

class SqlQueryInfo(BaseModel):
    source_file: str
    operation: str
    tables: list[str] = Field(default_factory=list)
    uses_select_star: bool = False

class SqlMap(BaseModel):
    tables: list[SqlTableInfo] = Field(default_factory=list)
    queries: list[SqlQueryInfo] = Field(default_factory=list)
    anti_patterns: list[str] = Field(default_factory=list)

class SecurityFinding(BaseModel):
    tool: Literal["trivy", "gitleaks", "static-js-sql"]
    severity: Literal["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"]
    rule_id: str
    title: str
    file_path: str | None = None
    line: int | None = None
    detail: str = ""

class ProjectDossier(BaseModel):
    schema_version: str = "1.1"
    generated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    repo_root: str
    duration_seconds: float = 0.0
    total_files_indexed: int = 0
    files_by_extension: dict[str, int] = Field(default_factory=dict)
    file_inventory: list[str] = Field(default_factory=list)
    manifest: ManifestInfo = Field(default_factory=ManifestInfo)
    ast_files: list[FileAstSummary] = Field(default_factory=list)
    resolved_endpoints: list[ResolvedEndpoint] = Field(default_factory=list)
    runtime_blockers: list[dict] = Field(default_factory=list)
    fact_sheet: dict = Field(default_factory=dict)
    repo_map_text: str = ""
    sql_map: SqlMap = Field(default_factory=SqlMap)
    security_findings: list[SecurityFinding] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)