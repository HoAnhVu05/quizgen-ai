#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Idempotent repair script for polluted `social.qgroups` and `student.study_group_members`:
1. Restores `qg-*` / `QGRP-*` academic channels that were wrongly flipped to `isDirect=True` or `isStudyChannel=True`.
2. Restores `sgrp-*` study channels from `isDirect=True` / `isUnfriended=True`.
3. Trims `dm-*` 1-1 rooms to max 2 participants (`ownerEmail`, `directPartnerEmail`).
4. Removes non-student (`lecturer`, `head_of_department`, `admin`) rows from `student.study_group_members`.

Usage:
  python scripts/repair_corrupted_qgroups.py --dry-run
  python scripts/repair_corrupted_qgroups.py --apply
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
DOC_SRC = ROOT / "services" / "document-service" / "src"
if str(DOC_SRC.parent) not in sys.path:
    sys.path.insert(0, str(DOC_SRC.parent))


def main() -> int:
    parser = argparse.ArgumentParser(description="Repair corrupted Q-Group and Study Group records in PostgreSQL.")
    parser.add_argument("--apply", action="store_true", help="Persist repairs to DB (default is dry-run)")
    parser.add_argument("--dry-run", action="store_true", help="Print changes without modifying DB")
    args = parser.parse_args()
    do_apply = bool(args.apply) and not bool(args.dry_run)

    from shared.db_compat import open_db_connection
    from src.storage_helpers import enforce_group_kind_invariants

    conn = open_db_connection(search_path="social,student,auth,public")
    if conn is None:
        print("PostgreSQL connection unavailable.")
        return 1

    try:
        rows = conn.execute("SELECT id, is_direct, payload FROM social.qgroups").fetchall()
        fixed_qgroups = 0
        for r in rows:
            gid = str(r[0])
            old_payload = r[2] if isinstance(r[2], dict) else json.loads(r[2])
            before = json.dumps(old_payload, sort_keys=True, ensure_ascii=False)
            repaired = enforce_group_kind_invariants(dict(old_payload))
            after = json.dumps(repaired, sort_keys=True, ensure_ascii=False)
            if before != after:
                fixed_qgroups += 1
                print(
                    f"[QGROUP] {gid}: isDirect {old_payload.get('isDirect')} -> {repaired.get('isDirect')}, "
                    f"members {len(old_payload.get('members') or [])} -> {len(repaired.get('members') or [])}"
                )
                if do_apply:
                    conn.execute(
                        """
                        UPDATE social.qgroups
                        SET is_direct = ?,
                            direct_partner_email = ?,
                            payload = CAST(? AS jsonb),
                            updated_at = CURRENT_TIMESTAMP
                        WHERE id = ?
                        """,
                        (
                            bool(repaired.get("isDirect")),
                            str(repaired.get("directPartnerEmail") or "").strip().lower(),
                            json.dumps(repaired, ensure_ascii=False),
                            gid,
                        ),
                    )

        non_student_members = conn.execute(
            """
            SELECT m.id, m.group_id, m.student_email, u.role
            FROM student.study_group_members m
            JOIN auth.users u ON LOWER(TRIM(u.email)) = LOWER(TRIM(m.student_email))
            WHERE LOWER(TRIM(COALESCE(u.role, 'lecturer'))) IN ('lecturer', 'head_of_department', 'admin', 'super_admin')
            """
        ).fetchall()
        print(f"[STUDY_MEMBERS] Found {len(non_student_members)} non-student rows in student.study_group_members.")
        for nm in non_student_members:
            print(f"  - id={nm[0]} group={nm[1]} email={nm[2]} role={nm[3]}")
        if do_apply and non_student_members:
            conn.execute(
                """
                DELETE FROM student.study_group_members m
                USING auth.users u
                WHERE LOWER(TRIM(u.email)) = LOWER(TRIM(m.student_email))
                  AND LOWER(TRIM(COALESCE(u.role, 'lecturer'))) IN ('lecturer', 'head_of_department', 'admin', 'super_admin')
                """
            )

        if do_apply:
            conn.commit()
            print(f"[APPLIED] Repaired {fixed_qgroups} qgroups and removed {len(non_student_members)} non-student members.")
        else:
            print(f"[DRY-RUN] Would repair {fixed_qgroups} qgroups and remove {len(non_student_members)} non-student members.")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
