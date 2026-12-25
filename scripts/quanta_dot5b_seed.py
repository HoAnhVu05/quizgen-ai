# -*- coding: utf-8 -*-
"""
Đợt 5B — Helper seed dữ liệu test cô lập trong PostgreSQL (0 đụng user thật!).
Mọi tài khoản giả dùng domain `@cap-pw.local` và ID `usr-cap-pw-*`, mọi bản ghi dùng
tiền tố `__CAP_PW_` / `cap-pw` và được xóa sạch + kiểm chứng COUNT(*) == 0 khi teardown.
"""

from __future__ import annotations

import json
import subprocess
from typing import Dict

PREFIX = "__CAP_PW_"
PEER_LEC_ID = "usr-cap-pw-peer-1"
PEER_LEC_EMAIL = "__cap_pw_peer@cap-pw.local"
PEER_LEC_NAME = "__CAP_PW_PEER_LEC__"
PEER_LEC2_ID = "usr-cap-pw-peer-2"
PEER_LEC2_EMAIL = "__cap_pw_peer2@cap-pw.local"
PEER_LEC2_NAME = "__CAP_PW_PEER_LEC2__"
PEER_LEC3_ID = "usr-cap-pw-peer-3"
PEER_LEC3_EMAIL = "__cap_pw_peer3@cap-pw.local"
PEER_LEC3_NAME = "__CAP_PW_PEER_LEC3__"
PEER_LEC4_ID = "usr-cap-pw-peer-4"
PEER_LEC4_EMAIL = "__cap_pw_peer4@cap-pw.local"
PEER_LEC4_NAME = "__CAP_PW_PEER_LEC4__"
PEER_LEC5_ID = "usr-cap-pw-peer-5"
PEER_LEC5_EMAIL = "__cap_pw_peer5@cap-pw.local"
PEER_LEC5_NAME = "__CAP_PW_PEER_LEC5__"
STU_ID = "usr-cap-pw-stu-1"
STU_EMAIL = "__cap_pw_student@cap-pw.local"
STU_NAME = "__CAP_PW_STUDENT__"
STU2_ID = "usr-cap-pw-stu-2"
STU2_EMAIL = "__cap_pw_student2@cap-pw.local"
STU2_NAME = "__CAP_PW_STUDENT2__"
PEER_OWNED_QG_ID = "qg-cap-peer-owned"
PEER_OWNED_QG_CODE = "CAPOWN1"
JOINABLE_QG_ID = "qg-cap-joinable"
JOINABLE_QG_CODE = "CAPJOIN1"
INVLINK_QG_ID = "qg-cap-invlink"
INVLINK_QG_CODE = "CAPINV1"
DEL_DM_ID = "dm-cap-del"
TRANSFER_QG_ID = "qg-cap-transfer"
CO_SG_ID = "sgrp-cap-co"
CO_JOIN_SG_ID = "sgrp-cap-cojoin"
CO_JOIN_SG_CODE = "COJOIN1"
ASG_ID = "asg-cap-pw-1"
ATT_ID = "att-cap-pw-1"


def _sql_esc(s: str) -> str:
    return s.replace("'", "''")


def pg_exec(sql: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", "exec", "quizgen-postgres", "psql", "-U", "quizgen", "-d", "quizgen_db", "-t", "-A", "-c", sql],
        capture_output=True, text=True, check=False,
    )


def seed_isolated_users() -> None:
    sql = f"""
    INSERT INTO auth.users (id, email, password_hash, full_name, academic_title, university, department, role, is_active, status, verification_status)
    VALUES
      ('{PEER_LEC_ID}', '{PEER_LEC_EMAIL}', '!disabled-cap-pw-test!', '{PEER_LEC_NAME}', 'TS.', 'ĐH Kiểm Thử', 'CNTT', 'lecturer', true, 'active', 'approved'),
      ('{PEER_LEC2_ID}', '{PEER_LEC2_EMAIL}', '!disabled-cap-pw-test!', '{PEER_LEC2_NAME}', 'ThS.', 'ĐH Kiểm Thử', 'CNTT', 'lecturer', true, 'active', 'approved'),
      ('{PEER_LEC3_ID}', '{PEER_LEC3_EMAIL}', '!disabled-cap-pw-test!', '{PEER_LEC3_NAME}', 'TS.', 'ĐH Kiểm Thử', 'CNTT', 'lecturer', true, 'active', 'approved'),
      ('{PEER_LEC4_ID}', '{PEER_LEC4_EMAIL}', '!disabled-cap-pw-test!', '{PEER_LEC4_NAME}', 'ThS.', 'ĐH Kiểm Thử', 'CNTT', 'lecturer', true, 'active', 'approved'),
      ('{PEER_LEC5_ID}', '{PEER_LEC5_EMAIL}', '!disabled-cap-pw-test!', '{PEER_LEC5_NAME}', 'TS.', 'ĐH Kiểm Thử', 'CNTT', 'lecturer', true, 'active', 'approved'),
      ('{STU_ID}', '{STU_EMAIL}', '!disabled-cap-pw-test!', '{STU_NAME}', '', 'ĐH Kiểm Thử', 'CNTT', 'student', true, 'active', 'approved'),
      ('{STU2_ID}', '{STU2_EMAIL}', '!disabled-cap-pw-test!', '{STU2_NAME}', '', 'ĐH Kiểm Thử', 'CNTT', 'student', true, 'active', 'approved')
    ON CONFLICT (id) DO NOTHING;
    """
    r = pg_exec(sql)
    if r.returncode != 0:
        raise RuntimeError(f"seed_isolated_users failed: {r.stderr.strip()}")


def seed_peer_social_fixtures(lecturer_email: str) -> Dict[str, str]:
    le = lecturer_email.strip().lower()
    # 1. Pending incoming friend request from PEER_LEC2 -> lecturer (exact document-service keys: senderEmail/receiverEmail)
    fr_payload = json.dumps({
        "id": "fr-cap-pw-2",
        "senderEmail": PEER_LEC2_EMAIL,
        "senderName": PEER_LEC2_NAME,
        "senderTitle": "ThS.",
        "senderDepartment": "CNTT",
        "fromEmail": PEER_LEC2_EMAIL,
        "fromName": PEER_LEC2_NAME,
        "receiverEmail": le,
        "toEmail": le,
        "targetEmail": le,
        "status": "pending",
        "createdAt": "2026-12-25T03:00:00Z",
    }, ensure_ascii=False)
    # 1b. Extra synthetic peer3 (NOT yet friend -> FriendModal shows add/queue/deselect/batch/clear!)
    peer3_sql = """
    INSERT INTO auth.users (id, email, password_hash, full_name, academic_title, university, department, role, is_active, status, verification_status)
    VALUES ('usr-cap-pw-peer-3', '__cap_pw_peer3@cap-pw.local', '!disabled-cap-pw-test!', '__CAP_PW_PEER_LEC3__', 'TS.', 'ĐH Kiểm Thử', 'CNTT', 'lecturer', true, 'active', 'approved')
    ON CONFLICT (id) DO NOTHING;
    """
    pg_exec(peer3_sql)
    # 2. Peer-owned Q-Group channel (lecturer is member, NOT owner -> Leave buttons visible)
    own_payload = json.dumps({
        "id": PEER_OWNED_QG_ID,
        "code": PEER_OWNED_QG_CODE,
        "name": f"{PREFIX}PEER_OWNED__",
        "description": "Kênh do peer giả sở hữu",
        "department": "CNTT",
        "ownerEmail": PEER_LEC_EMAIL,
        "ownerName": PEER_LEC_NAME,
        "joinPolicy": "open",
        "isDirect": False,
        "isStudyChannel": False,
        "members": [PEER_LEC_EMAIL, le],
        "memberCount": 2,
        "messages": [],
    }, ensure_ascii=False)
    # 3. Transfer-owner channel (lecturer is owner, peer is 2nd member -> TransferOwnerModal opens!)
    tr_payload = json.dumps({
        "id": TRANSFER_QG_ID,
        "code": "CAPTR01",
        "name": f"{PREFIX}TRANSFER__",
        "description": "Kênh 2 thành viên để kiểm TransferOwnerModal",
        "department": "CNTT",
        "ownerEmail": le,
        "ownerName": "Giảng viên E2E",
        "joinPolicy": "open",
        "isDirect": False,
        "isStudyChannel": False,
        "members": [le, PEER_LEC_EMAIL],
        "memberCount": 2,
        "messages": [],
    }, ensure_ascii=False)
    # 4. Co-lecturer study group (peer is owner, lecturer is approved co_lecturer -> settings leave visible!)
    co_qg_payload = json.dumps({
        "id": CO_SG_ID,
        "code": "CAPCO1",
        "name": f"{PREFIX}CO_SG__",
        "description": "Lớp học tập đồng giảng viên test",
        "department": "CNTT",
        "ownerEmail": PEER_LEC_EMAIL,
        "ownerName": PEER_LEC_NAME,
        "joinPolicy": "auto",
        "isDirect": False,
        "isStudyChannel": True,
        "members": [PEER_LEC_EMAIL, le],
        "memberCount": 2,
        "messages": [],
    }, ensure_ascii=False)
    # 5. Disposable peer-owned joinable channels (CAPJOIN1 for CreateOrJoinGroupModal, CAPINV1 for GroupInviteLinkModal)
    join_payload = json.dumps({
        "id": JOINABLE_QG_ID, "code": JOINABLE_QG_CODE, "name": f"{PREFIX}JOINABLE__",
        "description": "Kênh để kiểm thử tham gia bằng mã", "department": "CNTT",
        "ownerEmail": PEER_LEC_EMAIL, "ownerName": PEER_LEC_NAME, "joinPolicy": "open",
        "isDirect": False, "isStudyChannel": False, "members": [PEER_LEC_EMAIL], "memberCount": 1, "messages": [],
    }, ensure_ascii=False)
    invlink_payload = json.dumps({
        "id": INVLINK_QG_ID, "code": INVLINK_QG_CODE, "name": f"{PREFIX}INVLINK__",
        "description": "Kênh để kiểm thử tham gia qua liên kết mời", "department": "CNTT",
        "ownerEmail": PEER_LEC_EMAIL, "ownerName": PEER_LEC_NAME, "joinPolicy": "open",
        "isDirect": False, "isStudyChannel": False, "members": [PEER_LEC_EMAIL], "memberCount": 1, "messages": [],
    }, ensure_ascii=False)
    # 6. Disposable DM room with peer4 (so delete-dm / unfriend confirm tests don't break dm-capmain-*)
    del_dm_payload = json.dumps({
        "id": DEL_DM_ID, "name": f"{PREFIX}DEL_DM__", "type": "direct", "isDirect": True,
        "ownerEmail": le, "ownerName": "Giảng viên E2E",
        "directPartnerEmail": PEER_LEC4_EMAIL, "directPartnerName": PEER_LEC4_NAME,
        "members": [le, PEER_LEC4_EMAIL], "pinnedBy": [], "messages": [],
    }, ensure_ascii=False)
    # 7. Co-joinable study group (for real qgroup-study-join-co-submit-btn!)
    cojoin_qg_payload = json.dumps({
        "id": CO_JOIN_SG_ID, "code": CO_JOIN_SG_CODE, "name": f"{PREFIX}CO_JOIN_SG__",
        "description": "Lớp kiểm thử đồng giảng viên tham gia bằng mã", "department": "CNTT",
        "ownerEmail": PEER_LEC_EMAIL, "ownerName": PEER_LEC_NAME, "joinPolicy": "auto",
        "isDirect": False, "isStudyChannel": True, "members": [PEER_LEC_EMAIL], "memberCount": 1, "messages": [],
    }, ensure_ascii=False)

    sql = f"""
    DELETE FROM social.friend_requests WHERE id = 'fr-cap-pw-2';
    INSERT INTO social.friend_requests (id, payload) VALUES ('fr-cap-pw-2', '{_sql_esc(fr_payload)}'::jsonb);
    DELETE FROM social.qgroups WHERE id IN ('{PEER_OWNED_QG_ID}', '{TRANSFER_QG_ID}', '{CO_SG_ID}', '{JOINABLE_QG_ID}', '{INVLINK_QG_ID}', '{DEL_DM_ID}', '{CO_JOIN_SG_ID}');
    INSERT INTO social.qgroups (id, payload) VALUES
      ('{PEER_OWNED_QG_ID}', '{_sql_esc(own_payload)}'::jsonb),
      ('{TRANSFER_QG_ID}', '{_sql_esc(tr_payload)}'::jsonb),
      ('{CO_SG_ID}', '{_sql_esc(co_qg_payload)}'::jsonb),
      ('{JOINABLE_QG_ID}', '{_sql_esc(join_payload)}'::jsonb),
      ('{INVLINK_QG_ID}', '{_sql_esc(invlink_payload)}'::jsonb),
      ('{DEL_DM_ID}', '{_sql_esc(del_dm_payload)}'::jsonb),
      ('{CO_JOIN_SG_ID}', '{_sql_esc(cojoin_qg_payload)}'::jsonb);
    INSERT INTO student.study_groups (id, lecturer_id, lecturer_email, lecturer_name, name, subject, semester, description, join_code, join_policy, is_public, is_pinned, is_archived, created_at, updated_at)
    VALUES
      ('{CO_SG_ID}', '{PEER_LEC_ID}', '{PEER_LEC_EMAIL}', '{PEER_LEC_NAME}', '{PREFIX}CO_SG__', 'CNPM', 'HK1-2026', 'Lớp đồng giảng viên test', 'CAPCO1', 'auto', false, false, false, NOW(), NOW()),
      ('{CO_JOIN_SG_ID}', '{PEER_LEC_ID}', '{PEER_LEC_EMAIL}', '{PEER_LEC_NAME}', '{PREFIX}CO_JOIN_SG__', 'CNPM', 'HK1-2026', 'Lớp kiểm thử join co-lecturer', '{CO_JOIN_SG_CODE}', 'auto', false, false, false, NOW(), NOW())
    ON CONFLICT (id) DO NOTHING;
    INSERT INTO student.study_group_members (id, group_id, student_id, student_email, student_name, student_code, member_role, status, joined_at)
    VALUES ('sgm-cap-co-lec', '{CO_SG_ID}', 'usr-cap-co-lec', '{le}', 'Giảng viên E2E', 'GV', 'co_lecturer', 'approved', NOW())
    ON CONFLICT (id) DO NOTHING;
    """
    r = pg_exec(sql)
    if r.returncode != 0:
        raise RuntimeError(f"seed_peer_social_fixtures failed: {r.stderr.strip()}")
    return {
        "peerOwnedQgId": PEER_OWNED_QG_ID,
        "peerOwnedCode": PEER_OWNED_QG_CODE,
        "joinableQgId": JOINABLE_QG_ID,
        "joinableCode": JOINABLE_QG_CODE,
        "invlinkQgId": INVLINK_QG_ID,
        "invlinkCode": INVLINK_QG_CODE,
        "delDmId": DEL_DM_ID,
        "transferQgId": TRANSFER_QG_ID,
        "coSgId": CO_SG_ID,
        "coJoinSgId": CO_JOIN_SG_ID,
        "coJoinCode": CO_JOIN_SG_CODE,
    }


def seed_study_assignment_and_attempt(group_id: str, lecturer_email: str) -> Dict[str, str]:
    # Add peer3 email lookup in constants too? Already cleaned up by %@cap-pw.local
    questions = [
        {
            "id": "q-cap-mcq-1",
            "questionType": "MCQ",
            "type": "MCQ",
            "sectionTitle": "Phần I: Trắc nghiệm",
            "points": 5,
            "question": "Thủ đô của Việt Nam là gì?",
            "options": ["A. Hà Nội", "B. Đà Nẵng", "C. TP.HCM", "D. Huế"],
            "correctAnswer": "A",
            "explanation": "Hà Nội là thủ đô của Việt Nam.",
        },
        {
            "id": "q-cap-essay-1",
            "questionType": "ESSAY",
            "type": "ESSAY",
            "sectionTitle": "Phần II: Tự luận",
            "points": 5,
            "question": "Trình bày ngắn gọn quy trình kiểm thử phần mềm.",
            "options": [],
            "correctAnswer": "Lập kế hoạch, thiết kế ca kiểm thử, thực thi và báo cáo lỗi.",
            "explanation": "Câu tự luận để giảng viên chấm tay.",
            "manualPending": True,
        },
    ]
    answers = {"q-cap-mcq-1": "A", "q-cap-essay-1": "Thiết kế test case và kiểm thử hồi quy."}
    order = ["q-cap-mcq-1", "q-cap-essay-1"]
    violations = [{"type": "tab_switch", "at": "2026-12-25T10:05:00Z", "detail": "Rời tab kiểm thử"}]
    q_json = _sql_esc(json.dumps(questions, ensure_ascii=False))
    a_json = _sql_esc(json.dumps(answers, ensure_ascii=False))
    o_json = _sql_esc(json.dumps(order))
    v_json = _sql_esc(json.dumps(violations, ensure_ascii=False))
    le = lecturer_email.strip().lower()

    sql = f"""
    INSERT INTO student.study_group_members (id, group_id, student_id, student_email, student_name, student_code, member_role, status, joined_at)
    VALUES
      ('sgm-cap-pend-1', '{group_id}', '{STU_ID}', '{STU_EMAIL}', '{STU_NAME}', 'SVCAP01', 'student', 'pending', NOW())
    ON CONFLICT (id) DO NOTHING;
    INSERT INTO student.study_assignments (
      id, group_id, lecturer_email, exam_id, title, mode, questions_snapshot_json,
      duration_minutes, max_attempts, shuffle_questions, shuffle_options,
      result_policy, essay_grading_mode, allow_ai_hint, is_pinned, reminder_30m_sent, created_at
    ) VALUES (
      '{ASG_ID}', '{group_id}', '{le}', 'exam-cap-pw-1', '{PREFIX}ASSIGN__', 'mock_exam', '{q_json}',
      30, 1, false, false, 'immediate', 'manual', false, true, false, NOW()
    ) ON CONFLICT (id) DO NOTHING;
    INSERT INTO student.student_attempts (
      id, assignment_id, group_id, student_id, student_email, student_name,
      attempt_number, status, answers_json, question_order_json, score, correct_count,
      total_questions, started_at, submitted_at, duration_seconds, current_question_index,
      flagged_json, out_count, violation_logs_json, updated_at
    ) VALUES (
      '{ATT_ID}', '{ASG_ID}', '{group_id}', '{STU_ID}', '{STU_EMAIL}', '{STU_NAME}',
      1, 'submitted', '{a_json}', '{o_json}', 5.0, 1,
      2, NOW() - INTERVAL '10 minutes', NOW() - INTERVAL '2 minutes', 480, 1,
      '[]', 3, '{v_json}', NOW()
    ) ON CONFLICT (id) DO NOTHING;
    """
    r = pg_exec(sql)
    if r.returncode != 0:
        raise RuntimeError(f"seed_study_assignment_and_attempt failed: {r.stderr.strip()}")

    # Attach studyAssignment card message into social.qgroups chat stream so chat card buttons render!
    card_msg = {
        "id": "qgmsg-cap-asg-1",
        "groupId": group_id,
        "senderEmail": le,
        "senderName": "Giảng viên E2E",
        "text": f"{PREFIX}ASSIGN_CARD__",
        "timestamp": "10:10",
        "studyAssignment": {
            "assignmentId": ASG_ID,
            "groupId": group_id,
            "title": f"{PREFIX}ASSIGN__",
            "mode": "mock_exam",
            "questionCount": 2,
            "durationMinutes": 30,
            "windowStatus": "open",
        },
    }
    msg_esc = _sql_esc(json.dumps(card_msg, ensure_ascii=False))
    upd_sql = f"""
    UPDATE social.qgroups
    SET payload = jsonb_set(
      payload,
      '{{messages}}',
      COALESCE(payload->'messages', '[]'::jsonb) || '{msg_esc}'::jsonb
    )
    WHERE id = '{group_id}';
    """
    pg_exec(upd_sql)
    return {"assignmentId": ASG_ID, "attemptId": ATT_ID}


def cleanup_all_isolated_data() -> bool:
    stmts = [
        f"DELETE FROM student.student_attempts WHERE student_email LIKE '%@cap-pw.local' OR id LIKE 'att-cap-pw-%' OR assignment_id IN (SELECT id FROM student.study_assignments WHERE title LIKE '{PREFIX}%' OR group_id IN (SELECT id FROM student.study_groups WHERE name LIKE '{PREFIX}%' OR id LIKE 'sgrp-cap-%'));",
        f"DELETE FROM student.study_assignments WHERE id LIKE 'asg-cap-pw-%' OR title LIKE '{PREFIX}%' OR group_id IN (SELECT id FROM student.study_groups WHERE name LIKE '{PREFIX}%' OR id LIKE 'sgrp-cap-%');",
        f"DELETE FROM student.study_group_announcements WHERE title LIKE '{PREFIX}%' OR group_id IN (SELECT id FROM student.study_groups WHERE name LIKE '{PREFIX}%' OR id LIKE 'sgrp-cap-%');",
        f"DELETE FROM student.study_group_messages WHERE text LIKE '{PREFIX}%' OR group_id IN (SELECT id FROM student.study_groups WHERE name LIKE '{PREFIX}%' OR id LIKE 'sgrp-cap-%');",
        f"DELETE FROM student.study_group_members WHERE student_email LIKE '%@cap-pw.local' OR id LIKE 'sgm-cap-%' OR group_id IN (SELECT id FROM student.study_groups WHERE name LIKE '{PREFIX}%' OR id LIKE 'sgrp-cap-%');",
        f"DELETE FROM student.study_groups WHERE name LIKE '{PREFIX}%' OR id LIKE 'sgrp-cap-%';",
        f"DELETE FROM social.qgroup_invitations WHERE payload::text LIKE '%cap-pw.local%' OR payload::text LIKE '%{PREFIX}%';",
        f"DELETE FROM social.friend_requests WHERE payload::text LIKE '%cap-pw.local%' OR payload::text LIKE '%{PREFIX}%' OR id = 'fr-cap-pw-2';",
        f"DELETE FROM social.qgroups WHERE payload::text LIKE '%cap-pw.local%' OR payload::text LIKE '%{PREFIX}%' OR id IN ('{PEER_OWNED_QG_ID}', '{TRANSFER_QG_ID}', '{CO_SG_ID}', '{JOINABLE_QG_ID}', '{INVLINK_QG_ID}', '{DEL_DM_ID}', '{CO_JOIN_SG_ID}');",
        "DELETE FROM auth.users WHERE email LIKE '%@cap-pw.local' OR id LIKE 'usr-cap-pw-%';",
    ]
    for sql in stmts:
        res = pg_exec(sql)
        if res.returncode != 0:
            print(f"[CLEANUP_ERR] {sql[:70]} -> {res.stderr.strip()}")
            return False
    checks = [
        f"SELECT COUNT(*) FROM social.qgroups WHERE payload::text LIKE '%cap-pw.local%' OR payload::text LIKE '%{PREFIX}%' OR id LIKE 'qg-cap-%' OR id LIKE 'dm-cap-%';",
        "SELECT COUNT(*) FROM social.friend_requests WHERE payload::text LIKE '%cap-pw.local%';",
        f"SELECT COUNT(*) FROM student.study_groups WHERE name LIKE '{PREFIX}%' OR id LIKE 'sgrp-cap-%' OR join_code IN ('{CO_JOIN_SG_CODE}', 'CAPCO1');",
        f"SELECT COUNT(*) FROM student.study_assignments WHERE id LIKE 'asg-cap-pw-%' OR title LIKE '{PREFIX}%';",
        "SELECT COUNT(*) FROM student.student_attempts WHERE id LIKE 'att-cap-pw-%' OR student_email LIKE '%@cap-pw.local';",
        "SELECT COUNT(*) FROM auth.users WHERE email LIKE '%@cap-pw.local' OR id LIKE 'usr-cap-pw-%';",
    ]
    for sql in checks:
        chk = pg_exec(sql)
        if chk.returncode != 0 or chk.stdout.strip() != "0":
            print(f"[CLEANUP_VERIFY_FAIL] {sql[:70]} -> {chk.stdout.strip()} {chk.stderr.strip()}")
            return False
    return True
