# -*- coding: utf-8 -*-
"""
Đợt 6B — Cô lập dữ liệu DB & tài khoản theo từng Shard để chạy Đa Trình Duyệt Song Song.

QUY TẮC SỐNG CÒN:
- Mỗi shard chỉ tạo & xóa đúng tag / user_id của chính nó (`cleanup_shard_only`).
- TUYỆT ĐỐI KHÔNG gọi `cleanup_all_cap_data()` khi các shard khác đang chạy!
- `cleanup_all_cap_data()` chỉ được gọi DUY NHẤT 1 lần sau khi toàn bộ shard đã `join()`.
- Tài khoản test copy trực tiếp `password_hash` từ `lecturer@vnu.edu.vn` trong SQL (0 hardcode hash).
"""

from __future__ import annotations

import subprocess
from typing import Dict, List

from quanta_dot5b_seed import pg_exec
from quanta_shard_cleanup import (
    build_extra_global_cleanup_stmts,
    build_extra_scoped_cleanup_stmts,
    verify_extra_global_cleanup_zero,
)

SOURCE_HASH_EMAIL = "lecturer@vnu.edu.vn"

SHARD_USERS: Dict[str, Dict[str, str]] = {
    "s2": {
        "id": "usr-cap-s2-lec",
        "email": "__cap_s2_lec@cap-pw.vnu.edu.vn",
        "name": "__CAP_S2_LEC__",
        "role": "lecturer",
        "prefix": "__CAP_S2_",
        "tag": "s2",
    },
    "s3": {
        "id": "usr-cap-s3-lec",
        "email": "__cap_s3_lec@cap-pw.vnu.edu.vn",
        "name": "__CAP_S3_LEC__",
        "role": "lecturer",
        "prefix": "__CAP_S3_",
        "tag": "s3",
    },
    "s4": {
        "id": "usr-cap-s4-lec",
        "email": "__cap_s4_lec@cap-pw.vnu.edu.vn",
        "name": "__CAP_S4_LEC__",
        "role": "lecturer",
        "prefix": "__CAP_S4_",
        "tag": "s4",
    },
    "s5": {
        "id": "usr-cap-s5-lec",
        "email": "__cap_s5_lec@cap-pw.vnu.edu.vn",
        "name": "__CAP_S5_LEC__",
        "role": "lecturer",
        "prefix": "__CAP_S5_",
        "tag": "s5",
    },
    "empty": {
        "id": "usr-cap-empty-lec",
        "email": "__cap_empty_lec@cap-pw.vnu.edu.vn",
        "name": "__CAP_EMPTY_LEC__",
        "role": "lecturer",
        "prefix": "__CAP_EMPTY_",
        "tag": "empty",
    },
    "pro": {
        "id": "usr-cap-pro-lec",
        "email": "__cap_pro_lec@cap-pw.vnu.edu.vn",
        "name": "__CAP_PRO_LEC__",
        "role": "lecturer",
        "prefix": "__CAP_PRO_",
        "tag": "pro",
    },
    "hod": {
        "id": "usr-cap-hod-lec",
        "email": "__cap_hod_lec@cap-pw.vnu.edu.vn",
        "name": "__CAP_HOD_LEC__",
        "role": "head_of_department",
        "prefix": "__CAP_HOD_",
        "tag": "hod",
    },
    "s7": {
        "id": "usr-cap-s7-lec",
        "email": "__cap_s7_lec@cap-pw.vnu.edu.vn",
        "name": "__CAP_S7_LEC__",
        "role": "lecturer",
        "prefix": "__CAP_S7_",
        "tag": "s7",
    },
    "s8": {
        "id": "usr-cap-s8-lec",
        "email": "__cap_s8_lec@cap-pw.vnu.edu.vn",
        "name": "__CAP_S8_LEC__",
        "role": "lecturer",
        "prefix": "__CAP_S8_",
        "tag": "s8",
    },
    "s9": {
        "id": "usr-cap-s9-lec",
        "email": "__cap_s9_lec@cap-pw.vnu.edu.vn",
        "name": "__CAP_S9_LEC__",
        "role": "lecturer",
        "prefix": "__CAP_S9_",
        "tag": "s9",
    },
    "s10": {
        "id": "usr-cap-s10-lec",
        "email": "__cap_s10_lec@cap-pw.vnu.edu.vn",
        "name": "__CAP_S10_LEC__",
        "role": "lecturer",
        "prefix": "__CAP_S10_",
        "tag": "s10",
    },
    "s11_locked": {
        "id": "usr-cap-s11-locked",
        "email": "__cap_s11_locked@cap-pw.vnu.edu.vn",
        "name": "__CAP_S11_LOCKED__",
        "role": "lecturer",
        "prefix": "__CAP_S11_",
        "tag": "s11",
    },
}

SHARD_KEY_TO_ACCOUNT_KEYS: Dict[str, List[str]] = {
    "exam_p1": ["s2"],
    "exam_6b_bank": ["s3"],
    "exam_6b_steps123": ["s4"],
    "exam_6b_special": ["s5", "empty", "pro"],
    "community_forum": ["s7"],
    "community_study_support": ["s8"],
    "shared_shell_profile_billing": ["s9"],
    "shared_preview_copilot": ["s10"],
    "auth_login_register": ["s11_locked"],
}


def _sql_esc(s: str) -> str:
    return s.replace("'", "''")


def provision_user_by_key(account_key: str) -> Dict[str, str]:
    info = SHARD_USERS[account_key]
    uid = info["id"]
    email = info["email"]
    name = _sql_esc(info["name"])
    role = info["role"]
    sql = f"""
    INSERT INTO auth.users (
      id, email, password_hash, full_name, academic_title, university, department,
      role, is_active, status, verification_status
    )
    SELECT
      '{uid}', '{email}', src.password_hash, '{name}', 'TS.', 'ĐH Kiểm Thử', 'CNTT',
      '{role}', true, 'active', 'approved'
    FROM auth.users src
    WHERE src.email = '{SOURCE_HASH_EMAIL}'
    ON CONFLICT (id) DO UPDATE SET
      email = EXCLUDED.email,
      password_hash = EXCLUDED.password_hash,
      role = EXCLUDED.role,
      is_active = true,
      status = 'active',
      locked_until = NULL,
      locked_at = NULL,
      lock_type = NULL,
      lock_reason = NULL,
      verification_status = 'approved';
    """
    r = pg_exec(sql)
    if r.returncode != 0:
        raise RuntimeError(f"provision_user_by_key({account_key}) failed: {r.stderr.strip()}")
    if account_key == "pro":
        sub_sql = f"""
        INSERT INTO payments.subscriptions (
          id, user_id, plan_id, plan_code, status, starts_at, expires_at, auto_renew
        ) VALUES (
          'sub-cap-pro-lec', '{uid}', 'plan_enterprise', 'ENTERPRISE', 'active',
          NOW() - INTERVAL '1 day', NOW() + INTERVAL '30 days', false
        ) ON CONFLICT (id) DO UPDATE SET
          status = 'active',
          plan_id = 'plan_enterprise',
          plan_code = 'ENTERPRISE',
          expires_at = NOW() + INTERVAL '30 days';
        """
        r2 = pg_exec(sub_sql)
        if r2.returncode != 0:
            raise RuntimeError(f"provision PRO subscription failed: {r2.stderr.strip()}")
    elif account_key == "s11_locked":
        lock_sql = (
            f"UPDATE auth.users SET status = 'locked', lock_type = 'temporary', "
            f"lock_reason = '__CAP_S11_ Kiểm thử khóa tài khoản Đợt 8', "
            f"locked_at = NOW(), locked_until = NOW() + INTERVAL '2 days' "
            f"WHERE id = '{uid}';"
        )
        r3 = pg_exec(lock_sql)
        if r3.returncode != 0:
            raise RuntimeError(f"provision s11_locked status failed: {r3.stderr.strip()}")
    return info


def provision_shard_accounts(shard_key: str) -> Dict[str, Dict[str, str]]:
    keys = SHARD_KEY_TO_ACCOUNT_KEYS.get(shard_key, [])
    return {k: provision_user_by_key(k) for k in keys}


def cleanup_exam_tag_only(tag: str, user_ids: List[str]) -> bool:
    """Chỉ dọn bảng exam/document/ai của `tag` (KHÔNG đụng social/student của shard qgroup!)."""
    t = str(tag).strip().lower()
    if not t or t in ("*", "%"):
        raise ValueError(f"Unsafe tag: {tag!r}")
    pfx = f"__CAP_{t.upper()}_"
    uid_in = ", ".join(f"'{_sql_esc(u)}'" for u in user_ids) if user_ids else "'__none__'"
    stmts = [
        f"DELETE FROM social.qgroups WHERE id LIKE 'qg-cap-s2-%' OR (id LIKE 'qg-cap-{t}-%' AND '{t}' <> 'pw');",
        f"DELETE FROM documents.document_abuse_logs WHERE user_id IN ({uid_in}) OR document_id LIKE 'doc-cap-{t}-%';",
        f"DELETE FROM documents.document_reports WHERE document_id LIKE 'doc-cap-{t}-%' OR reporter_user_id IN ({uid_in}) OR document_name LIKE '{pfx}%';",
        f"DELETE FROM documents.document_chunks WHERE document_id LIKE 'doc-cap-{t}-%' OR id LIKE 'chk-cap-{t}-%' OR text_snippet LIKE '{pfx}%';",
        f"DELETE FROM documents.document_chapters WHERE document_id LIKE 'doc-cap-{t}-%' OR id LIKE 'ch-cap-{t}-%';",
        f"DELETE FROM documents.documents WHERE id LIKE 'doc-cap-{t}-%' OR user_id IN ({uid_in}) OR name LIKE '{pfx}%' OR lineage_id LIKE 'lin-cap-{t}-%';",
        f"DELETE FROM exams.question_audit_logs WHERE question_id LIKE 'q-cap-{t}-%';",
        f"DELETE FROM exams.exam_audit_logs WHERE exam_id LIKE 'exam-cap-{t}-%';",
        f"DELETE FROM exams.exam_variants WHERE exam_id LIKE 'exam-cap-{t}-%';",
        f"DELETE FROM exams.exams WHERE id LIKE 'exam-cap-{t}-%' OR user_id IN ({uid_in}) OR title LIKE '{pfx}%';",
        f"DELETE FROM exams.questions WHERE id LIKE 'q-cap-{t}-%' OR created_by IN ({uid_in}) OR question_text LIKE '{pfx}%';",
        f"DELETE FROM exams.user_workspace_syncs WHERE user_id IN ({uid_in});",
        f"DELETE FROM ai.job_questions WHERE job_id LIKE 'job-cap-{t}-%' OR question_id LIKE 'q-cap-{t}-%';",
        f"DELETE FROM ai.generation_jobs WHERE id LIKE 'job-cap-{t}-%' OR user_id IN ({uid_in}) OR document_id LIKE 'doc-cap-{t}-%';",
    ]
    ok = True
    for sql in stmts:
        res = pg_exec(sql)
        if res.returncode != 0:
            print(f"[EXAM_TAG_CLEANUP_ERR:{t}] {sql[:80]} -> {res.stderr.strip()}")
            ok = False
    subprocess.run(
        ["docker", "exec", "quizgen-document-service", "sh", "-c", f"rm -f /app/data/uploads/__cap_{t}_*"],
        capture_output=True, check=False,
    )
    for uid in user_ids:
        subprocess.run(
            ["docker", "exec", "quizgen-redis", "sh", "-c", f"redis-cli --scan --pattern '*{uid}*' | xargs -r redis-cli del"],
            capture_output=True, check=False,
        )
    return ok


def cleanup_shard_only(tag: str, user_ids: List[str], *, remove_users: bool = False) -> bool:
    """Chỉ dọn bản ghi thuộc đúng `tag` & `user_ids` của shard này — 0 ảnh hưởng shard khác."""
    t = str(tag).strip().lower()
    if not t or t in ("*", "%"):
        raise ValueError(f"Unsafe shard tag for scoped cleanup: {tag!r}")
    pfx = f"__CAP_{t.upper()}_"
    uid_in = ", ".join(f"'{_sql_esc(u)}'" for u in user_ids) if user_ids else "'__none__'"
    stmts = [
        f"DELETE FROM student.student_attempts WHERE assignment_id IN (SELECT id FROM student.study_assignments WHERE id LIKE 'asg-cap-{t}-%' OR title LIKE '{pfx}%' OR group_id LIKE 'sgrp-cap-{t}-%');",
        f"DELETE FROM student.study_assignments WHERE id LIKE 'asg-cap-{t}-%' OR title LIKE '{pfx}%' OR group_id LIKE 'sgrp-cap-{t}-%';",
        f"DELETE FROM student.study_group_announcements WHERE group_id LIKE 'sgrp-cap-{t}-%' OR title LIKE '{pfx}%';",
        f"DELETE FROM student.study_group_messages WHERE group_id LIKE 'sgrp-cap-{t}-%' OR text LIKE '{pfx}%';",
        f"DELETE FROM student.study_group_members WHERE group_id LIKE 'sgrp-cap-{t}-%';",
        f"DELETE FROM student.study_groups WHERE id LIKE 'sgrp-cap-{t}-%' OR name LIKE '{pfx}%';",
        f"DELETE FROM social.qgroups WHERE id LIKE 'qg-cap-{t}-%' OR id LIKE 'dm-cap-{t}-%' OR payload::text LIKE '%{pfx}%';",
        f"DELETE FROM documents.document_abuse_logs WHERE user_id IN ({uid_in}) OR document_id LIKE 'doc-cap-{t}-%';",
        f"DELETE FROM documents.document_reports WHERE document_id LIKE 'doc-cap-{t}-%' OR reporter_user_id IN ({uid_in}) OR document_name LIKE '{pfx}%';",
        f"DELETE FROM documents.document_chunks WHERE document_id LIKE 'doc-cap-{t}-%' OR id LIKE 'chk-cap-{t}-%' OR text_snippet LIKE '{pfx}%';",
        f"DELETE FROM documents.document_chapters WHERE document_id LIKE 'doc-cap-{t}-%' OR id LIKE 'ch-cap-{t}-%';",
        f"DELETE FROM documents.documents WHERE id LIKE 'doc-cap-{t}-%' OR user_id IN ({uid_in}) OR name LIKE '{pfx}%' OR lineage_id LIKE 'lin-cap-{t}-%';",
        f"DELETE FROM exams.question_audit_logs WHERE question_id LIKE 'q-cap-{t}-%';",
        f"DELETE FROM exams.exam_audit_logs WHERE exam_id LIKE 'exam-cap-{t}-%';",
        f"DELETE FROM exams.exam_variants WHERE exam_id LIKE 'exam-cap-{t}-%';",
        f"DELETE FROM exams.exams WHERE id LIKE 'exam-cap-{t}-%' OR user_id IN ({uid_in}) OR title LIKE '{pfx}%';",
        f"DELETE FROM exams.questions WHERE id LIKE 'q-cap-{t}-%' OR created_by IN ({uid_in}) OR question_text LIKE '{pfx}%';",
        f"DELETE FROM exams.user_workspace_syncs WHERE user_id IN ({uid_in});",
        f"DELETE FROM ai.job_questions WHERE job_id LIKE 'job-cap-{t}-%' OR question_id LIKE 'q-cap-{t}-%';",
        f"DELETE FROM ai.generation_jobs WHERE id LIKE 'job-cap-{t}-%' OR user_id IN ({uid_in}) OR document_id LIKE 'doc-cap-{t}-%';",
    ]
    stmts.extend(build_extra_scoped_cleanup_stmts(t, user_ids))
    if remove_users and user_ids:
        stmts.append(f"DELETE FROM payments.subscriptions WHERE user_id IN ({uid_in});")
        stmts.append(f"DELETE FROM auth.users WHERE id IN ({uid_in});")
    ok = True
    for sql in stmts:
        res = pg_exec(sql)
        if res.returncode != 0:
            print(f"[SHARD_CLEANUP_ERR:{t}] {sql[:80]} -> {res.stderr.strip()}")
            ok = False
    subprocess.run(
        ["docker", "exec", "quizgen-document-service", "sh", "-c", f"rm -f /app/data/uploads/__cap_{t}_*"],
        capture_output=True, check=False,
    )
    for uid in user_ids:
        subprocess.run(
            ["docker", "exec", "quizgen-redis", "sh", "-c", f"redis-cli --scan --pattern '*{uid}*' | xargs -r redis-cli del"],
            capture_output=True, check=False,
        )
    return ok


def cleanup_all_cap_data() -> bool:
    """Dọn TỔNG THỂ toàn bộ dữ liệu test `__CAP_*` / `*-cap-*` / `@cap-pw.local` & xác nhận COUNT(*) == 0."""
    from quanta_dot5b_seed import cleanup_all_isolated_data
    from quanta_dot6_seed import cleanup_dot6_isolated_data

    # 1. Thu thập file_path của mọi document test trước khi xóa DB
    fp_res = pg_exec("SELECT file_path FROM documents.documents WHERE user_id LIKE 'usr-cap-%' OR id LIKE 'doc-cap-%' OR name LIKE '__CAP_%';")
    if fp_res.returncode == 0 and fp_res.stdout.strip():
        for line in fp_res.stdout.splitlines():
            p = line.strip()
            if p.startswith("/app/data/uploads/") and ("__cap_" in p or "cap_" in p or "cap-" in p):
                subprocess.run(["docker", "exec", "quizgen-document-service", "rm", "-f", p], capture_output=True, check=False)

    stmts = [
        "DELETE FROM student.student_attempts WHERE student_email LIKE '%@cap-pw.local' OR id LIKE 'att-cap-%' OR assignment_id IN (SELECT id FROM student.study_assignments WHERE id LIKE 'asg-cap-%' OR title LIKE '__CAP_%' OR group_id LIKE 'sgrp-cap-%');",
        "DELETE FROM student.study_assignments WHERE id LIKE 'asg-cap-%' OR title LIKE '__CAP_%' OR group_id LIKE 'sgrp-cap-%';",
        "DELETE FROM student.study_group_announcements WHERE group_id LIKE 'sgrp-cap-%' OR title LIKE '__CAP_%';",
        "DELETE FROM student.study_group_messages WHERE group_id LIKE 'sgrp-cap-%' OR text LIKE '__CAP_%';",
        "DELETE FROM student.study_group_members WHERE student_email LIKE '%@cap-pw.local' OR id LIKE 'sgm-cap-%' OR group_id LIKE 'sgrp-cap-%';",
        "DELETE FROM student.study_groups WHERE id LIKE 'sgrp-cap-%' OR name LIKE '__CAP_%' OR lecturer_id LIKE 'usr-cap-%';",
        "DELETE FROM social.qgroup_invitations WHERE payload::text LIKE '%cap-pw.local%' OR payload::text LIKE '%__CAP_%';",
        "DELETE FROM social.friend_requests WHERE payload::text LIKE '%cap-pw.local%' OR payload::text LIKE '%__CAP_%';",
        "DELETE FROM social.qgroups WHERE id LIKE 'qg-cap-%' OR id LIKE 'dm-cap-%' OR payload::text LIKE '%cap-pw.local%' OR payload::text LIKE '%__CAP_%';",
        "DELETE FROM documents.document_abuse_logs WHERE user_id LIKE 'usr-cap-%' OR user_email LIKE '%@cap-pw.local' OR user_email LIKE '%@cap-pw.vnu.edu.vn' OR document_id LIKE 'doc-cap-%';",
        "DELETE FROM documents.document_reports WHERE document_id LIKE 'doc-cap-%' OR reporter_user_id LIKE 'usr-cap-%' OR document_name LIKE '__CAP_%' OR reason LIKE '%__CAP_%';",
        "DELETE FROM documents.document_chunks WHERE document_id LIKE 'doc-cap-%' OR id LIKE 'chk-cap-%' OR text_snippet LIKE '__CAP_%';",
        "DELETE FROM documents.document_chapters WHERE document_id LIKE 'doc-cap-%' OR id LIKE 'ch-cap-%';",
        "DELETE FROM documents.documents WHERE id LIKE 'doc-cap-%' OR user_id LIKE 'usr-cap-%' OR name LIKE '__CAP_%' OR lineage_id LIKE 'lin-cap-%';",
        "DELETE FROM exams.question_audit_logs WHERE question_id LIKE 'q-cap-%';",
        "DELETE FROM exams.exam_audit_logs WHERE exam_id LIKE 'exam-cap-%';",
        "DELETE FROM exams.exam_variants WHERE exam_id LIKE 'exam-cap-%';",
        "DELETE FROM exams.exams WHERE id LIKE 'exam-cap-%' OR user_id LIKE 'usr-cap-%' OR title LIKE '__CAP_%';",
        "DELETE FROM exams.questions WHERE id LIKE 'q-cap-%' OR created_by LIKE 'usr-cap-%' OR question_text LIKE '__CAP_%';",
        "DELETE FROM exams.user_workspace_syncs WHERE user_id LIKE 'usr-cap-%';",
        "DELETE FROM ai.job_questions WHERE job_id LIKE 'job-cap-%' OR question_id LIKE 'q-cap-%';",
        "DELETE FROM ai.generation_jobs WHERE id LIKE 'job-cap-%' OR user_id LIKE 'usr-cap-%' OR document_id LIKE 'doc-cap-%';",
    ] + build_extra_global_cleanup_stmts() + [
        "DELETE FROM payments.subscriptions WHERE id LIKE 'sub-cap-%' OR user_id LIKE 'usr-cap-%';",
        "DELETE FROM auth.users WHERE email LIKE '%@cap-pw.local' OR email LIKE '%@cap-pw.vnu.edu.vn' OR id LIKE 'usr-cap-%';",
    ]
    ok = True
    for sql in stmts:
        res = pg_exec(sql)
        if res.returncode != 0:
            print(f"[ALL_CLEANUP_ERR] {sql[:80]} -> {res.stderr.strip()}")
            ok = False

    ok = cleanup_all_isolated_data() and ok
    ok = cleanup_dot6_isolated_data() and ok

    checks = [
        "SELECT COUNT(*) FROM auth.users WHERE email LIKE '%@cap-pw.local' OR email LIKE '%@cap-pw.vnu.edu.vn' OR id LIKE 'usr-cap-%';",
        "SELECT COUNT(*) FROM payments.subscriptions WHERE id LIKE 'sub-cap-%' OR user_id LIKE 'usr-cap-%';",
        "SELECT COUNT(*) FROM documents.documents WHERE id LIKE 'doc-cap-%' OR user_id LIKE 'usr-cap-%' OR name LIKE '__CAP_%';",
        "SELECT COUNT(*) FROM documents.document_reports WHERE document_id LIKE 'doc-cap-%' OR reporter_user_id LIKE 'usr-cap-%' OR document_name LIKE '__CAP_%';",
        "SELECT COUNT(*) FROM exams.exams WHERE id LIKE 'exam-cap-%' OR user_id LIKE 'usr-cap-%' OR title LIKE '__CAP_%';",
        "SELECT COUNT(*) FROM exams.questions WHERE id LIKE 'q-cap-%' OR created_by LIKE 'usr-cap-%' OR question_text LIKE '__CAP_%';",
        "SELECT COUNT(*) FROM ai.generation_jobs WHERE id LIKE 'job-cap-%' OR user_id LIKE 'usr-cap-%' OR document_id LIKE 'doc-cap-%';",
        "SELECT COUNT(*) FROM student.study_groups WHERE id LIKE 'sgrp-cap-%' OR name LIKE '__CAP_%' OR lecturer_id LIKE 'usr-cap-%';",
        "SELECT COUNT(*) FROM student.study_assignments WHERE id LIKE 'asg-cap-%' OR title LIKE '__CAP_%' OR group_id LIKE 'sgrp-cap-%';",
        "SELECT COUNT(*) FROM social.qgroups WHERE id LIKE 'qg-cap-%' OR id LIKE 'dm-cap-%' OR payload::text LIKE '%cap-pw.local%' OR payload::text LIKE '%__CAP_%';",
    ]
    for sql in checks:
        chk = pg_exec(sql)
        if chk.returncode != 0 or chk.stdout.strip() != "0":
            print(f"[ALL_CLEANUP_VERIFY_FAIL] {sql[:80]} -> {chk.stdout.strip()} {chk.stderr.strip()}")
            ok = False
    ok = verify_extra_global_cleanup_zero() and ok

    subprocess.run(
        ["docker", "exec", "quizgen-document-service", "sh", "-c", "rm -f /app/data/uploads/__cap_*"],
        capture_output=True, check=False,
    )
    subprocess.run(
        ["docker", "exec", "quizgen-redis", "sh", "-c", "redis-cli --scan --pattern '*usr-cap-*' | xargs -r redis-cli del"],
        capture_output=True, check=False,
    )
    return ok
