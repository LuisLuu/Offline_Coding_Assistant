from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

APP_ROOT = Path(__file__).resolve().parents[3]
DB_PATH = APP_ROOT / "data" / "ai_office.db"

DEFAULT_PREFERENCES: dict[str, Any] = {
    "include_tldr": True,
    "include_code_fixes": True,
    "tone": "balanced",
    "custom_instructions": "",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class AuditStore:
    def __init__(self, db_path: Path = DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def _init_db(self) -> None:
        with self._conn() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS audits (
                    id TEXT PRIMARY KEY,
                    project_name TEXT,
                    repo_path TEXT NOT NULL,
                    status TEXT NOT NULL,
                    stage TEXT NOT NULL,
                    dossier_json TEXT,
                    scout_json TEXT,
                    error TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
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
                    reasoning TEXT DEFAULT '',
                    referenced_files TEXT DEFAULT '[]',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS qa_compactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    audit_id TEXT NOT NULL,
                    episode_num INTEGER NOT NULL,
                    from_msg_id INTEGER NOT NULL,
                    to_msg_id INTEGER NOT NULL,
                    summary_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS app_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS attachments (
                    id TEXT PRIMARY KEY,
                    audit_id TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    mime_type TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    extracted_text TEXT DEFAULT '',
                    created_at TEXT NOT NULL
                );
                """
            )
            for alter in (
                "ALTER TABLE qa_messages ADD COLUMN reasoning TEXT DEFAULT ''",
                "ALTER TABLE qa_messages ADD COLUMN referenced_files TEXT DEFAULT '[]'",
            ):
                try:
                    conn.execute(alter)
                except sqlite3.OperationalError:
                    pass

    def create_audit(self, audit_id: str, repo_path: str, project_name: str | None = None) -> None:
        now = _now()
        name = project_name or Path(repo_path).name or audit_id
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO audits (id, project_name, repo_path, status, stage, created_at, updated_at)
                VALUES (?, ?, ?, 'queued', 'Stage 0', ?, ?)
                """,
                (audit_id, name, str(repo_path), now, now),
            )

    def update_audit(self, audit_id: str, **fields: Any) -> None:
        if not fields:
            return
        clean: dict[str, Any] = {}
        for k, v in fields.items():
            if k in ("dossier_json", "scout_json") and not isinstance(v, (str, type(None))):
                if hasattr(v, "model_dump_json"):
                    v = v.model_dump_json()
                else:
                    v = json.dumps(v)
            clean[k] = v
        clean["updated_at"] = _now()
        cols = ", ".join(f"{k} = ?" for k in clean)
        vals = list(clean.values()) + [audit_id]
        with self._conn() as conn:
            conn.execute(f"UPDATE audits SET {cols} WHERE id = ?", vals)

    def rename_audit(self, audit_id: str, project_name: str) -> None:
        self.update_audit(audit_id, project_name=project_name.strip())

    def delete_audit(self, audit_id: str) -> None:
        with self._conn() as conn:
            conn.execute("DELETE FROM reports WHERE audit_id = ?", (audit_id,))
            conn.execute("DELETE FROM qa_messages WHERE audit_id = ?", (audit_id,))
            conn.execute("DELETE FROM qa_compactions WHERE audit_id = ?", (audit_id,))
            conn.execute("DELETE FROM attachments WHERE audit_id = ?", (audit_id,))
            conn.execute("DELETE FROM audits WHERE id = ?", (audit_id,))

    def reset_audit_for_rerun(self, audit_id: str) -> None:
        with self._conn() as conn:
            conn.execute("DELETE FROM reports WHERE audit_id = ?", (audit_id,))
            conn.execute(
                """
                UPDATE audits
                SET status = 'queued', stage = 'Stage 0', error = NULL, updated_at = ?
                WHERE id = ?
                """,
                (_now(), audit_id),
            )

    def save_report(self, audit_id: str, name: str, content: str) -> None:
        now = _now()
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO reports (audit_id, name, content, updated_at) VALUES (?, ?, ?, ?)
                ON CONFLICT(audit_id, name) DO UPDATE SET content = excluded.content, updated_at = excluded.updated_at
                """,
                (audit_id, name, content, now),
            )

    def add_qa_message(
        self,
        audit_id: str,
        role: str,
        content: str,
        reasoning: str = "",
        referenced_files: list[str] | None = None,
    ) -> None:
        refs = json.dumps(referenced_files or [])
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO qa_messages (audit_id, role, content, reasoning, referenced_files, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (audit_id, role, content, reasoning or "", refs, _now()),
            )

    def list_qa_compactions(self, audit_id: str) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                """
                SELECT episode_num, from_msg_id, to_msg_id, summary_json, created_at
                FROM qa_compactions WHERE audit_id = ? ORDER BY episode_num ASC
                """,
                (audit_id,),
            ).fetchall()
        out = []
        for r in rows:
            try:
                summary = json.loads(r["summary_json"])
            except Exception:
                summary = {}
            out.append({
                "episode_num": r["episode_num"],
                "from_msg_id": r["from_msg_id"],
                "to_msg_id": r["to_msg_id"],
                "summary": summary,
                "created_at": r["created_at"],
            })
        return out

    def save_qa_compaction(
        self, audit_id: str, episode_num: int, from_msg_id: int, to_msg_id: int, summary: dict[str, Any]
    ) -> None:
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO qa_compactions (audit_id, episode_num, from_msg_id, to_msg_id, summary_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (audit_id, episode_num, from_msg_id, to_msg_id, json.dumps(summary), _now()),
            )

    def list_uncompacted_qa(self, audit_id: str) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                """
                SELECT id, role, content, created_at
                FROM qa_messages
                WHERE audit_id = ?
                  AND id > COALESCE((SELECT MAX(to_msg_id) FROM qa_compactions WHERE audit_id = ?), 0)
                ORDER BY id ASC
                """,
                (audit_id, audit_id),
            ).fetchall()
        return [dict(r) for r in rows]

    def list_audits(self) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                """
                SELECT id, project_name, repo_path, status, stage, created_at, error
                FROM audits ORDER BY created_at DESC
                """
            ).fetchall()
        return [dict(r) for r in rows]

    def get_audit(self, audit_id: str) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM audits WHERE id = ?", (audit_id,)).fetchone()
            if not row:
                return None
            rep_rows = conn.execute(
                "SELECT name, content FROM reports WHERE audit_id = ?", (audit_id,)
            ).fetchall()
            qa_rows = conn.execute(
                """
                SELECT role, content, reasoning, referenced_files, created_at
                FROM qa_messages WHERE audit_id = ? ORDER BY id ASC
                """,
                (audit_id,),
            ).fetchall()

        dossier = json.loads(row["dossier_json"]) if row["dossier_json"] else None
        scout = json.loads(row["scout_json"]) if row["scout_json"] else None
        qa_history = []
        for q in qa_rows:
            try:
                refs = json.loads(q["referenced_files"] or "[]")
            except Exception:
                refs = []
            qa_history.append(
                {
                    "role": q["role"],
                    "content": q["content"],
                    "reasoning": q["reasoning"] or "",
                    "referenced_files": refs,
                    "created_at": q["created_at"],
                }
            )
        return {
            "id": row["id"],
            "project_name": row["project_name"],
            "repo_path": row["repo_path"],
            "status": row["status"],
            "stage": row["stage"],
            "created_at": row["created_at"],
            "error": row["error"],
            "dossier": dossier,
            "scout": scout,
            "reports": {r["name"]: r["content"] for r in rep_rows},
            "qa_history": qa_history,
        }

    def get_preferences(self) -> dict[str, Any]:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT value FROM app_settings WHERE key = 'agent_preferences'"
            ).fetchone()
        if not row:
            return dict(DEFAULT_PREFERENCES)
        try:
            saved = json.loads(row["value"])
            return {**DEFAULT_PREFERENCES, **saved}
        except Exception:
            return dict(DEFAULT_PREFERENCES)

    def save_preferences(self, prefs: dict[str, Any]) -> dict[str, Any]:
        merged = {**DEFAULT_PREFERENCES, **prefs}
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO app_settings (key, value) VALUES ('agent_preferences', ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (json.dumps(merged),),
            )
        return merged

    def add_attachment(
        self,
        att_id: str,
        audit_id: str,
        filename: str,
        kind: str,
        mime_type: str,
        file_path: str,
        extracted_text: str = "",
    ) -> dict[str, Any]:
        now = _now()
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO attachments (id, audit_id, filename, kind, mime_type, file_path, extracted_text, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (att_id, audit_id, filename, kind, mime_type, file_path, extracted_text, now),
            )
        return {
            "id": att_id,
            "audit_id": audit_id,
            "filename": filename,
            "kind": kind,
            "mime_type": mime_type,
            "created_at": now,
        }

    def list_attachments(self, audit_id: str) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                """
                SELECT id, audit_id, filename, kind, mime_type, file_path, extracted_text, created_at
                FROM attachments WHERE audit_id = ? ORDER BY created_at DESC
                """,
                (audit_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def delete_attachment(self, audit_id: str, att_id: str) -> None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT file_path FROM attachments WHERE id = ? AND audit_id = ?",
                (att_id, audit_id),
            ).fetchone()
            if row:
                try:
                    Path(row["file_path"]).unlink(missing_ok=True)
                except Exception:
                    pass
            conn.execute(
                "DELETE FROM attachments WHERE id = ? AND audit_id = ?", (att_id, audit_id)
            )

    def get_llm_config(self) -> dict[str, Any]:
        defaults = {
            "mode": "local",
            "provider_preset": "ollama",
            "base_url": "http://127.0.0.1:11434/v1",
            "api_key": "",
            "provider_keys": {},
            "scout_model": "qwen2.5-coder:7b",
            "architect_model": "qwen2.5-coder:7b",
        }
        with self._conn() as conn:
            row = conn.execute("SELECT value FROM app_settings WHERE key = 'llm_config'").fetchone()
        if not row:
            return defaults
        try:
            data = {**defaults, **json.loads(row["value"])}
            pkeys = dict(data.get("provider_keys") or {})
            preset = data.get("provider_preset", "ollama")
            if data.get("api_key") and preset not in pkeys:
                pkeys[preset] = data["api_key"]
            data["provider_keys"] = pkeys
            data["api_key"] = pkeys.get(preset, "")
            return data
        except Exception:
            return defaults

    def save_llm_config(self, cfg: dict[str, Any]) -> dict[str, Any]:
        merged = {**self.get_llm_config(), **cfg}
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO app_settings (key, value) VALUES ('llm_config', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (json.dumps(merged),),
            )
        return merged
