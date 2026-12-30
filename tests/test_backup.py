# tests/test_backup.py
# ============================================================
# Usage:
# ============================================================

"""管理者CLIのSQLiteバックアップと復元を検査する。"""
import json
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

from tests.base import ROOT, SeededCase


class BackupCase(SeededCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        result = subprocess.run(
            [sys.executable, str(ROOT / "labgraph.py"), "admin-bootstrap", "--name", "sato", "--db", cls.db],
            input="", capture_output=True, text=True,
        )
        assert result.returncode == 0, result.stderr + result.stdout

    def tables(self, path):
        conn = sqlite3.connect(path)
        try:
            names = [row[0] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
            return {name: conn.execute(f"SELECT * FROM {name}").fetchall() for name in names}
        finally:
            conn.close()

    def test_backup_restore_matches_tables_and_removes_sessions(self):
        with tempfile.TemporaryDirectory() as directory:
            backup = Path(directory) / "backup.db"
            restored = Path(directory) / "restored.db"
            result = subprocess.run(
                [sys.executable, str(ROOT / "labgraph.py"), "backup", "--user", "sato", "--db", self.db,
                 "--out", str(backup)], capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(backup.stat().st_mode & 0o777, 0o600)
            backup_tables = self.tables(backup)
            self.assertEqual(backup_tables["sessions"], [])
            restored_result = subprocess.run(
                [sys.executable, str(ROOT / "labgraph.py"), "restore", "--from", str(backup),
                 "--db", str(restored)], capture_output=True, text=True,
            )
            self.assertEqual(restored_result.returncode, 0, restored_result.stderr)
            self.assertEqual(restored.stat().st_mode & 0o777, 0o600)
            after = self.tables(restored)
            for name in backup_tables:
                if name == "sessions":
                    self.assertEqual(after[name], [])
                else:
                    self.assertEqual(after[name], backup_tables[name], name)

    def test_backup_requires_admin_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "existing.db"
            output.write_text("keep", encoding="utf-8")
            denied = subprocess.run(
                [sys.executable, str(ROOT / "labgraph.py"), "backup", "--user", "suzuki", "--db", self.db,
                 "--out", str(Path(directory) / "denied.db")], capture_output=True, text=True,
            )
            self.assertNotEqual(denied.returncode, 0)
            self.assertEqual(json.loads(denied.stdout)["status"], 403)
            conflict = subprocess.run(
                [sys.executable, str(ROOT / "labgraph.py"), "backup", "--user", "sato", "--db", self.db,
                 "--out", str(output)], capture_output=True, text=True,
            )
            self.assertNotEqual(conflict.returncode, 0)
            self.assertEqual(json.loads(conflict.stdout)["status"], 409)
            self.assertEqual(output.read_text(encoding="utf-8"), "keep")

    def test_restore_rejects_existing_destination_and_invalid_source(self):
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "destination.db"
            destination.write_text("keep", encoding="utf-8")
            conflict = subprocess.run(
                [sys.executable, str(ROOT / "labgraph.py"), "restore", "--from", self.db,
                 "--db", str(destination)], capture_output=True, text=True,
            )
            self.assertNotEqual(conflict.returncode, 0)
            self.assertEqual(json.loads(conflict.stdout)["status"], 409)
            invalid = Path(directory) / "invalid.db"
            invalid.write_text("not sqlite", encoding="utf-8")
            failed = subprocess.run(
                [sys.executable, str(ROOT / "labgraph.py"), "restore", "--from", str(invalid),
                 "--db", str(Path(directory) / "new.db")], capture_output=True, text=True,
            )
            self.assertNotEqual(failed.returncode, 0)
            self.assertFalse((Path(directory) / "new.db").exists())
