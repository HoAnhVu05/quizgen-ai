#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lightweight versioned SQL migration runner for QuizGen AI multi-schema PostgreSQL.

Tracks applied files and SHA-256 checksums in ``public.schema_migrations``
(or ``schema_migrations`` when executed against SQLite in local tests).

Modes:
  --status             List applied, pending, and checksum-mismatched migrations.
  --dry-run            Show pending migrations that would be applied without writing DB.
  --baseline-existing  Record checksums of current migrations without executing SQL.
  --apply              Execute pending SQL migrations in numeric order inside transactions.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_LEADING_NUM_RE = re.compile(r"^(\d+)")
DEFAULT_MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "database" / "migrations"


class MigrationChecksumError(RuntimeError):
    """Raised when an already-applied migration file was modified on disk."""


@dataclass(frozen=True)
class MigrationFile:
    filename: str
    path: Path
    order_key: Tuple[int, str]
    checksum_sha256: str


def compute_file_checksum(path: Path) -> str:
    """Compute SHA-256 over normalized LF line endings so Windows/Linux match."""
    raw = path.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    return hashlib.sha256(raw).hexdigest()


def parse_order_key(filename: str) -> Tuple[int, str]:
    match = _LEADING_NUM_RE.match(filename)
    if match:
        return (int(match.group(1)), filename)
    return (10**9, filename)


def discover_migrations(migrations_dir: Path) -> List[MigrationFile]:
    if not migrations_dir.is_dir():
        raise FileNotFoundError(f"Migrations directory not found: {migrations_dir}")
    files: List[MigrationFile] = []
    for entry in migrations_dir.iterdir():
        if entry.is_file() and entry.suffix.lower() == ".sql":
            files.append(
                MigrationFile(
                    filename=entry.name,
                    path=entry,
                    order_key=parse_order_key(entry.name),
                    checksum_sha256=compute_file_checksum(entry),
                )
            )
    files.sort(key=lambda item: item.order_key)
    return files


def _table_name(dialect: str) -> str:
    return "public.schema_migrations" if dialect == "postgres" else "schema_migrations"


def _placeholder(dialect: str) -> str:
    return "%s" if dialect == "postgres" else "?"


def ensure_migrations_table(conn: Any, dialect: str = "postgres") -> None:
    tbl = _table_name(dialect)
    if dialect == "postgres":
        ddl = (
            f"CREATE TABLE IF NOT EXISTS {tbl} ("
            "filename TEXT PRIMARY KEY, "
            "checksum_sha256 TEXT NOT NULL, "
            "applied_at TIMESTAMPTZ DEFAULT NOW()"
            ")"
        )
    else:
        ddl = (
            f"CREATE TABLE IF NOT EXISTS {tbl} ("
            "filename TEXT PRIMARY KEY, "
            "checksum_sha256 TEXT NOT NULL, "
            "applied_at TEXT DEFAULT CURRENT_TIMESTAMP"
            ")"
        )
    cur = conn.cursor()
    cur.execute(ddl)
    conn.commit()


def load_applied_migrations(conn: Any, dialect: str = "postgres") -> Dict[str, Tuple[str, str]]:
    tbl = _table_name(dialect)
    cur = conn.cursor()
    cur.execute(f"SELECT filename, checksum_sha256, applied_at FROM {tbl} ORDER BY filename")
    rows = cur.fetchall()
    return {str(row[0]): (str(row[1]), str(row[2] or "")) for row in rows}


def inspect_status(
    conn: Any,
    migrations: List[MigrationFile],
    dialect: str = "postgres",
) -> List[Dict[str, str]]:
    ensure_migrations_table(conn, dialect)
    applied = load_applied_migrations(conn, dialect)
    report: List[Dict[str, str]] = []
    for mig in migrations:
        if mig.filename not in applied:
            report.append(
                {
                    "filename": mig.filename,
                    "status": "pending",
                    "checksum": mig.checksum_sha256,
                    "applied_at": "",
                }
            )
            continue
        recorded_sum, applied_at = applied[mig.filename]
        state = "applied" if recorded_sum == mig.checksum_sha256 else "checksum_mismatch"
        report.append(
            {
                "filename": mig.filename,
                "status": state,
                "checksum": mig.checksum_sha256,
                "recorded_checksum": recorded_sum,
                "applied_at": applied_at,
            }
        )
    return report


def _assert_no_mismatches(status_rows: List[Dict[str, str]]) -> None:
    mismatches = [row for row in status_rows if row["status"] == "checksum_mismatch"]
    if mismatches:
        details = ", ".join(
            f"{row['filename']} (db={row['recorded_checksum'][:12]} != disk={row['checksum'][:12]})"
            for row in mismatches
        )
        raise MigrationChecksumError(f"Checksum mismatch detected for applied migration(s): {details}")


def baseline_existing(
    conn: Any,
    migrations: List[MigrationFile],
    dialect: str = "postgres",
) -> Dict[str, List[str]]:
    status_rows = inspect_status(conn, migrations, dialect)
    _assert_no_mismatches(status_rows)
    tbl = _table_name(dialect)
    ph = _placeholder(dialect)
    pending_names = [row["filename"] for row in status_rows if row["status"] == "pending"]
    mig_map = {m.filename: m for m in migrations}
    cur = conn.cursor()
    for name in pending_names:
        cur.execute(
            f"INSERT INTO {tbl} (filename, checksum_sha256) VALUES ({ph}, {ph})",
            (name, mig_map[name].checksum_sha256),
        )
    conn.commit()
    already = [row["filename"] for row in status_rows if row["status"] == "applied"]
    return {"baselined": pending_names, "already_applied": already}


def _execute_sql_script(conn: Any, sql_text: str, dialect: str) -> None:
    if dialect == "sqlite":
        conn.executescript(sql_text)
        return
    cur = conn.cursor()
    cur.execute(sql_text)


def apply_migrations(
    conn: Any,
    migrations: List[MigrationFile],
    dialect: str = "postgres",
    dry_run: bool = False,
) -> Dict[str, List[str]]:
    status_rows = inspect_status(conn, migrations, dialect)
    _assert_no_mismatches(status_rows)
    pending_names = [row["filename"] for row in status_rows if row["status"] == "pending"]
    already = [row["filename"] for row in status_rows if row["status"] == "applied"]
    if dry_run or not pending_names:
        return {"applied": [], "pending": pending_names, "already_applied": already}

    tbl = _table_name(dialect)
    ph = _placeholder(dialect)
    mig_map = {m.filename: m for m in migrations}
    applied_now: List[str] = []
    for name in pending_names:
        mig = mig_map[name]
        sql_text = mig.path.read_text(encoding="utf-8")
        try:
            _execute_sql_script(conn, sql_text, dialect)
            cur = conn.cursor()
            cur.execute(
                f"INSERT INTO {tbl} (filename, checksum_sha256) VALUES ({ph}, {ph})",
                (mig.filename, mig.checksum_sha256),
            )
            conn.commit()
            applied_now.append(mig.filename)
        except Exception:
            conn.rollback()
            raise
    return {"applied": applied_now, "pending": [], "already_applied": already}


def _open_connection(database_url: str) -> Tuple[Any, str]:
    clean_url = (database_url or "").strip()
    if not clean_url:
        raise ValueError("Missing database URL. Provide --database-url or set DATABASE_URL.")
    if clean_url.startswith("sqlite:///"):
        db_path = clean_url[len("sqlite:///"):]
        return sqlite3.connect(db_path), "sqlite"
    if clean_url.startswith("postgresql://") or clean_url.startswith("postgres://"):
        import psycopg2  # noqa: PLC0415

        conn = psycopg2.connect(clean_url)
        conn.autocommit = False
        return conn, "postgres"
    raise ValueError(f"Unsupported database URL scheme: {clean_url.split(':', 1)[0]}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="QuizGen AI SQL migration runner")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--status", action="store_true", help="Show migration status")
    mode.add_argument("--dry-run", action="store_true", help="Preview pending migrations")
    mode.add_argument("--baseline-existing", action="store_true", help="Record checksums without running SQL")
    mode.add_argument("--apply", action="store_true", help="Apply pending migrations")
    parser.add_argument("--migrations-dir", default=str(DEFAULT_MIGRATIONS_DIR), help="Path to SQL migrations")
    parser.add_argument("--database-url", default=os.getenv("DATABASE_URL", ""), help="PostgreSQL or SQLite URL")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    migrations = discover_migrations(Path(args.migrations_dir))
    conn, dialect = _open_connection(args.database_url)
    try:
        if args.status:
            rows = inspect_status(conn, migrations, dialect)
            for row in rows:
                print(f"[{row['status']:17s}] {row['filename']}  {row['checksum'][:12]}")
            has_mismatch = any(r["status"] == "checksum_mismatch" for r in rows)
            return 2 if has_mismatch else 0
        if args.baseline_existing:
            res = baseline_existing(conn, migrations, dialect)
            print(f"Baselined {len(res['baselined'])} migration(s); {len(res['already_applied'])} already applied.")
            return 0
        res = apply_migrations(conn, migrations, dialect, dry_run=bool(args.dry_run))
        if args.dry_run:
            print(f"[DRY-RUN] {len(res['pending'])} pending migration(s): {', '.join(res['pending']) or 'none'}")
        else:
            print(f"Applied {len(res['applied'])} migration(s): {', '.join(res['applied']) or 'none'}")
        return 0
    except MigrationChecksumError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
