# -*- coding: utf-8 -*-
"""Unit tests for scripts/run_db_migrations.py."""

from __future__ import annotations

import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import run_db_migrations as runner  # noqa: E402


class _FakePgCursor:
    def __init__(self, executed: list[tuple[str, tuple]]):
        self.executed = executed
        self._rows: list[tuple] = []

    def execute(self, sql: str, params=None) -> None:
        self.executed.append((sql, tuple(params or ())))
        if sql.startswith("SELECT filename, checksum_sha256"):
            self._rows = []

    def fetchall(self) -> list[tuple]:
        return list(self._rows)


class _FakePgConn:
    def __init__(self):
        self.executed: list[tuple[str, tuple]] = []
        self.commits = 0
        self.rollbacks = 0

    def cursor(self) -> _FakePgCursor:
        return _FakePgCursor(self.executed)

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1


class TestDbMigrationRunner(unittest.TestCase):
    def _write_sql(self, folder: Path, name: str, content: str, newline: str = "\n") -> Path:
        path = folder / name
        path.write_bytes(content.replace("\n", newline).encode("utf-8"))
        return path

    def test_numeric_ordering_and_tie_break(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            for name in ["20_z.sql", "2_b.sql", "10_c.sql", "12_b.sql", "12_a.sql", "01_a.sql", "notes.txt"]:
                self._write_sql(d, name, "SELECT 1;\n")
            migs = runner.discover_migrations(d)
            self.assertEqual(
                [m.filename for m in migs],
                ["01_a.sql", "2_b.sql", "10_c.sql", "12_a.sql", "12_b.sql", "20_z.sql"],
            )

    def test_checksum_normalizes_line_endings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            lf = self._write_sql(d, "01_lf.sql", "CREATE TABLE t (id INT);\n", newline="\n")
            crlf = self._write_sql(d, "02_crlf.sql", "CREATE TABLE t (id INT);\n", newline="\r\n")
            self.assertEqual(runner.compute_file_checksum(lf), runner.compute_file_checksum(crlf))

    def test_apply_idempotent_and_dry_run_no_write(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            self._write_sql(d, "01_users.sql", "CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT);\n")
            self._write_sql(d, "02_seed.sql", "INSERT INTO users (id, name) VALUES (1, 'Ada');\n")
            conn = sqlite3.connect(":memory:")
            try:
                migs = runner.discover_migrations(d)
                dry = runner.apply_migrations(conn, migs, dialect="sqlite", dry_run=True)
                self.assertEqual(dry["pending"], ["01_users.sql", "02_seed.sql"])
                self.assertEqual(dry["applied"], [])
                self.assertEqual(runner.load_applied_migrations(conn, "sqlite"), {})

                res1 = runner.apply_migrations(conn, migs, dialect="sqlite", dry_run=False)
                self.assertEqual(res1["applied"], ["01_users.sql", "02_seed.sql"])
                row = conn.execute("SELECT name FROM users WHERE id = 1").fetchone()
                self.assertEqual(row[0], "Ada")

                res2 = runner.apply_migrations(conn, migs, dialect="sqlite", dry_run=False)
                self.assertEqual(res2["applied"], [])
                self.assertEqual(res2["already_applied"], ["01_users.sql", "02_seed.sql"])
            finally:
                conn.close()

    def test_baseline_existing_records_without_executing_sql(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            self._write_sql(d, "01_skip.sql", "CREATE TABLE should_not_exist (id INT);\n")
            conn = sqlite3.connect(":memory:")
            try:
                migs = runner.discover_migrations(d)
                base = runner.baseline_existing(conn, migs, dialect="sqlite")
                self.assertEqual(base["baselined"], ["01_skip.sql"])
                tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
                self.assertIn("schema_migrations", tables)
                self.assertNotIn("should_not_exist", tables)

                status = runner.inspect_status(conn, migs, dialect="sqlite")
                self.assertEqual(status[0]["status"], "applied")
                after = runner.apply_migrations(conn, migs, dialect="sqlite")
                self.assertEqual(after["applied"], [])
            finally:
                conn.close()

    def test_checksum_mismatch_detection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            sql_file = self._write_sql(d, "01_init.sql", "CREATE TABLE items (id INT);\n")
            conn = sqlite3.connect(":memory:")
            try:
                runner.apply_migrations(conn, runner.discover_migrations(d), dialect="sqlite")
                self._write_sql(d, sql_file.name, "CREATE TABLE items (id INT, extra TEXT);\n")
                migs_modified = runner.discover_migrations(d)
                status = runner.inspect_status(conn, migs_modified, dialect="sqlite")
                self.assertEqual(status[0]["status"], "checksum_mismatch")
                with self.assertRaises(runner.MigrationChecksumError):
                    runner.apply_migrations(conn, migs_modified, dialect="sqlite")
                with self.assertRaises(runner.MigrationChecksumError):
                    runner.apply_migrations(conn, migs_modified, dialect="sqlite", dry_run=True)
            finally:
                conn.close()

    def test_postgres_dialect_uses_public_schema_and_percent_s(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            self._write_sql(d, "01_pg.sql", "SELECT 1;\n")
            conn = _FakePgConn()
            res = runner.apply_migrations(conn, runner.discover_migrations(d), dialect="postgres")
            self.assertEqual(res["applied"], ["01_pg.sql"])
            sql_texts = [item[0] for item in conn.executed]
            self.assertTrue(any("CREATE TABLE IF NOT EXISTS public.schema_migrations" in s for s in sql_texts))
            self.assertTrue(any("INSERT INTO public.schema_migrations" in s and "%s" in s for s in sql_texts))

    def test_repo_migrations_include_01_through_20(self) -> None:
        migs = runner.discover_migrations(REPO_ROOT / "database" / "migrations")
        names = [m.filename for m in migs]
        self.assertEqual(names[0], "01_auth_service.sql")
        self.assertIn("20_student_uploaded_exam_drafts.sql", names)
        self.assertIn("21_document_moderation_evidence.sql", names)
        self.assertIn("22_spring_gift_claims.sql", names)
        self.assertEqual(names[-1], "23_user_moodle_connections.sql")
        self.assertGreaterEqual(len(names), 23)


if __name__ == "__main__":
    unittest.main()
