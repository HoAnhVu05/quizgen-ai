import os
import sys
import tempfile
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from shared.db_compat import (  # noqa: E402
    CompatRow,
    _adapt_sql_for_postgres,
    _translate_qmark_to_pyformat,
    open_db_connection,
    read_social_store,
    resolve_database_url,
    write_social_store,
)


class TestDbCompat(unittest.TestCase):
    def test_translate_qmark_ignores_string_literals(self):
        sql = "SELECT * FROM users WHERE email = ? AND bio != 'who?'"
        self.assertEqual(
            _translate_qmark_to_pyformat(sql),
            "SELECT * FROM users WHERE email = %s AND bio != 'who?'",
        )

    def test_adapt_sql_for_postgres_handles_pragma_and_autoincrement(self):
        pragma_pg = _adapt_sql_for_postgres("PRAGMA table_info(users)")
        self.assertIn("information_schema.columns", pragma_pg)
        self.assertIn("table_name = 'users'", pragma_pg)

        ddl_pg = _adapt_sql_for_postgres("CREATE TABLE t (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT)")
        self.assertIn("SERIAL PRIMARY KEY", ddl_pg)

    def test_compat_row_supports_name_and_index(self):
        row = CompatRow([("id", "u-1"), ("email", "a@uth.edu.vn")])
        self.assertEqual(row["id"], "u-1")
        self.assertEqual(row[1], "a@uth.edu.vn")

    def test_resolve_database_url_rejects_sqlite_fallback(self):
        self.assertIsNone(resolve_database_url("sqlite:///tmp/test.db"))

    def test_open_db_connection_sqlite_crud(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "sample.db")
            conn = open_db_connection(sqlite_path=db_path)
            self.assertIsNotNone(conn)
            cur = conn.cursor()
            cur.execute("CREATE TABLE items (id TEXT PRIMARY KEY, title TEXT)")
            cur.execute("INSERT INTO items (id, title) VALUES (?, ?)", ("i-1", "QuizGen"))
            conn.commit()
            cur.execute("SELECT id, title FROM items WHERE id = ?", ("i-1",))
            row = cur.fetchone()
            self.assertEqual(row["title"], "QuizGen")
            conn.close()

    def test_social_store_json_fallback_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            json_path = os.path.join(tmpdir, "forum_posts.json")
            payload = [{"id": "post-1", "title": "Ôn tập Chương 1"}]
            write_social_store(json_path, payload)
            loaded = read_social_store(json_path, default_items=[])
            self.assertEqual(loaded, payload)


if __name__ == "__main__":
    unittest.main()
