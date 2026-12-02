from __future__ import annotations
import json, sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DB_PATH = Path(__file__).resolve().parents[3] / "data" / "ai_office.db"

class AuditStore:
    def __init__(self, db_path: Path = DB_PATH) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def _init_db(self) -> None:
        with self._conn() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS audits (
                    id TEXT PRIMARY KEY,
                    project_name TEXT,
                    repo_path TEXT NOT NULL,
                    status TEXT NOT NULL,
                    stage TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    dossier_json TEXT,
                    scout_json TEXT,
                    error TEXT
                );
                CREATE TABLE IF NOT EXISTS reports (
                    audit_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    content TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (audit_id, name)
                );
                CREATE TABLE IF NOT EXISTS qa_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    audit_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
            """)

    def create_audit(self, audit_id: str, repo_path: str, project_name: str | None = None) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO audits (id, project_name, repo_path, status, stage, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (audit_id, project_name or Path(repo_path).name, repo_path, "running", "stage0", now, now),
            )

    def update_audit(self, audit_id: str, **fields: Any) -> None:
        fields["updated_at"] = datetime.now(timezone.utc).isoformat()
        cols = ", ".join(f"{k} = ?" for k in fields)
        vals = list(fields.values()) + [audit_id]
        with self._conn() as conn:
            conn.execute(f"UPDATE audits SET {cols} WHERE id = ?", vals)

    def save_report(self, audit_id: str, name: str, content: str) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO reports (audit_id, name, content, updated_at) VALUES (?, ?, ?, ?)",
                (audit_id, name, content, now),
            )

    def add_qa_message(self, audit_id: str, role: str, content: str) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO qa_messages (audit_id, role, content, created_at) VALUES (?, ?, ?, ?)",
                (audit_id, role, content, now),
            )

    def list_audits(self) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT id, project_name, repo_path, status, stage, created_at, updated_at, error FROM audits ORDER BY created_at DESC LIMIT 50"
            ).fetchall()
            return [dict(r) for r in rows]

    def get_audit(self, audit_id: str) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM audits WHERE id = ?", (audit_id,)).fetchone()
            if not row:
                return None
            data = dict(row)
            data["dossier"] = json.loads(data.pop("dossier_json")) if data.get("dossier_json") else None
            data["scout"] = json.loads(data.pop("scout_json")) if data.get("scout_json") else None
            reps = conn.execute("SELECT name, content FROM reports WHERE audit_id = ?", (audit_id,)).fetchall()
            data["reports"] = {r["name"]: r["content"] for r in reps}
            msgs = conn.execute(
                "SELECT role, content, created_at FROM qa_messages WHERE audit_id = ? ORDER BY id ASC", (audit_id,)
            ).fetchall()
            data["qa_history"] = [dict(m) for m in msgs]
            return data