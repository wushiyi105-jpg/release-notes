import json
import sqlite3
from pathlib import Path

from alembic import command
from alembic.config import Config

ROOT = Path(__file__).resolve().parents[1]


def test_upgrade_0001_to_0002_keeps_old_records(tmp_path, monkeypatch):
    db = tmp_path / "old.db"
    monkeypatch.setenv("RELEASE_NOTES_DB", str(db))
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "migrations"))
    command.upgrade(config, "0001")
    now = "2026-11-30 10:00:00"
    with sqlite3.connect(db) as conn:
        conn.execute(
            "INSERT INTO records (id, kind, status, fields, result, created_at, updated_at) VALUES (?,?,?,?,?,?,?)",
            ("old-1", "release-notes", "ok", json.dumps({"version": "v0.1.1"}), json.dumps({"summary": "旧记录"}), now, now),
        )
        conn.commit()
    command.upgrade(config, "head")
    with sqlite3.connect(db) as conn:
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        row = conn.execute("SELECT result FROM records WHERE id='old-1'").fetchone()
        version = conn.execute("SELECT version_num FROM alembic_version").fetchone()[0]
    assert {"records", "releases", "changes", "source_refs", "release_exports", "activity_log", "assistant_drafts"} <= tables
    assert row is not None
    assert json.loads(row[0])["summary"] == "旧记录"
    assert version == "0002"
