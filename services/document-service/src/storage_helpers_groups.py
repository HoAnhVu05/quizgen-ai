# -*- coding: utf-8 -*-
"""Q-Group invariants, dedup, realtime events & study-group merge helpers."""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger("document-service")
_VN_TZ = timezone(timedelta(hours=7))


def vn_hhmm_now(dt: Optional[datetime] = None) -> str:
    """Trả về giờ:phút theo múi giờ Việt Nam (UTC+7)."""
    if dt is None:
        return datetime.now(_VN_TZ).strftime("%H:%M")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(_VN_TZ).strftime("%H:%M")


def vn_hhmm_ddmm_now(dt: Optional[datetime] = None) -> str:
    """Trả về 'HH:MM DD/MM' theo múi giờ Việt Nam (UTC+7)."""
    cur = dt if dt is not None else datetime.now(_VN_TZ)
    if cur.tzinfo is None:
        cur = cur.replace(tzinfo=timezone.utc)
    return cur.astimezone(_VN_TZ).strftime("%H:%M %d/%m")


def utc_iso_now(dt: Optional[datetime] = None) -> str:
    """Trả về chuỗi thời gian ISO-8601 chuẩn UTC kết thúc bằng 'Z'."""
    cur = dt if dt is not None else datetime.now(timezone.utc)
    if cur.tzinfo is None:
        cur = cur.replace(tzinfo=timezone.utc)
    return cur.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")



from .qgroup_cleanup_helper import (
    clean_email_list as _clean_email_list,
    scrub_cross_room_duplicates as _scrub_cross_room_duplicates,
    scrub_group_messages_in_place as _scrub_group_messages_in_place,
)


def _scrub_leaked_channel_messages(group: dict) -> None:
    """Loại bỏ tin nhắn hệ thống sai kênh hoặc tin nhóm/người thứ 3 lọt nhầm vào DM 1-1."""
    _scrub_group_messages_in_place(group)


def enforce_group_kind_invariants(group: Any) -> Any:
    """Bảo vệ bất biến phân loại phòng: qg-* luôn là Kênh học thuật, sgrp-* luôn là Kênh học tập, dm-* mới là chat 1-1."""
    if not isinstance(group, dict):
        return group
    gid = str(group.get("id") or "").strip().lower()
    gcode = str(group.get("code") or "").strip().upper()
    is_study_id = gid.startswith("sgrp-")
    is_academic_channel = gid.startswith("qg-") or gcode.startswith("QGRP-")

    if is_academic_channel:
        group["isDirect"] = False
        if group.get("type") == "direct":
            group["type"] = "group"
        for k in (
            "directPartnerEmail",
            "directPartnerName",
            "directPartnerAvatarUrl",
            "isStudyChannel",
            "isUnfriended",
            "unfriendedAt",
            "unfriendedBy",
        ):
            group.pop(k, None)
        norm_mems = _clean_email_list(group.get("members"), group.get("ownerEmail"))
        group["members"] = norm_mems
        group["memberCount"] = len(norm_mems)
        _scrub_leaked_channel_messages(group)
    elif is_study_id or group.get("isStudyChannel"):
        group["isDirect"] = False
        group["isStudyChannel"] = True
        if group.get("type") == "direct":
            group["type"] = "group"
        for k in (
            "directPartnerEmail",
            "directPartnerName",
            "directPartnerAvatarUrl",
            "isUnfriended",
            "unfriendedAt",
            "unfriendedBy",
        ):
            group.pop(k, None)
        norm_mems = _clean_email_list(group.get("members"), group.get("ownerEmail"))
        group["members"] = norm_mems
        group["memberCount"] = len(norm_mems)
        _scrub_leaked_channel_messages(group)
    elif gid.startswith("dm-") or group.get("isDirect") or group.get("type") == "direct":
        group["isDirect"] = True
        owner = str(group.get("ownerEmail") or "").strip().lower()
        partner = str(group.get("directPartnerEmail") or "").strip().lower()
        dm_mems = _clean_email_list([], owner, partner)
        if not dm_mems:
            dm_mems = _clean_email_list(group.get("members"))[:2]
        group["members"] = dm_mems
        group["memberCount"] = len(dm_mems)
        _scrub_leaked_channel_messages(group)
    return group


def deduplicate_qgroups(groups: list) -> list:
    unique = []
    seen_channel_keys = set()
    dm_map = {}

    for g in groups:
        if not isinstance(g, dict):
            continue
        enforce_group_kind_invariants(g)
        gid = str(g.get("id") or "").strip().lower()
        gcode = str(g.get("code") or "").strip().upper()
        is_explicit_channel = gid.startswith("qg-") or gid.startswith("sgrp-") or gcode.startswith("QGRP-") or bool(g.get("isStudyChannel"))

        # Xử lý gộp Tin nhắn trực tiếp 1-1: Mỗi cặp người dùng chỉ có duy nhất 1 phòng DM
        if not is_explicit_channel and (bool(g.get("isDirect")) or gid.startswith("dm-")):
            raw_members = [g.get("ownerEmail"), g.get("directPartnerEmail")]
            clean_members = sorted(list(set(str(m).strip().lower() for m in raw_members if m and str(m).strip().lower() != "system")))
            if len(clean_members) < 2:
                clean_members = sorted(list(set(str(m).strip().lower() for m in (g.get("members") or []) if m and str(m).strip().lower() != "system")))[:2]
            if not clean_members:
                continue
            pair_key = "dm::" + "::".join(clean_members)
            if pair_key in dm_map:
                # Merge messages và cập nhật timestamp mới nhất
                target = dm_map[pair_key]
                existing_msgs = {str(m.get("id")): m for m in target.get("messages", []) if m.get("id")}
                for m in g.get("messages", []):
                    mid = str(m.get("id", ""))
                    if mid and mid not in existing_msgs:
                        target.setdefault("messages", []).append(m)
                        existing_msgs[mid] = m
                target["updatedAt"] = max(target.get("updatedAt", 0) or 0, g.get("updatedAt", 0) or 0)
                continue
            else:
                dm_map[pair_key] = g
                unique.append(g)
        else:
            # Deduplicate kênh chuyên môn theo id trước, fallback code
            key = str(g.get("id") or g.get("code") or "").strip()
            if not key or key in seen_channel_keys:
                continue
            seen_channel_keys.add(key)
            unique.append(g)

    _scrub_cross_room_duplicates(unique)
    return unique

def _ensure_social_helpers():
    import sys as _sys
    _repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
    if _repo_root not in _sys.path:
        _sys.path.insert(0, _repo_root)
    from shared.db_compat import is_postgres_active, read_social_store, write_social_store
    return is_postgres_active, read_social_store, write_social_store


def collect_group_target_emails(group: dict) -> list[str]:
    """Collect normalized emails of everyone participating in a Q-Group or DM."""
    if not isinstance(group, dict):
        return []
    raw = [group.get("ownerEmail"), group.get("directPartnerEmail"), *(group.get("members") or [])]
    return sorted({str(m).strip().lower() for m in raw if m and str(m).strip()})


def emit_realtime_social_event(
    event_type: str,
    payload: dict | None = None,
    target_emails: list[str] | None = None,
    actor_email: str | None = None,
) -> None:
    """Emit a social/Q-Group realtime event to API Gateway via Redis Pub/Sub."""
    try:
        import sys as _sys
        _repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
        if _repo_root not in _sys.path:
            _sys.path.insert(0, _repo_root)
        from shared.realtime_events import publish_realtime_event

        publish_realtime_event(
            event_type=event_type,
            payload=payload,
            target_emails=target_emails,
            actor_email=actor_email,
        )
    except Exception:
        pass


def _augment_qgroups_with_study_groups(groups: list) -> list:
    """
    Đồng bộ 2 chiều an toàn từ `student.study_groups` + `student.study_group_members` vào danh sách kênh Q-Group:
    - Bảo đảm mọi lớp học tập (# Kênh học tập) đều tồn tại trong social.qgroups với đủ GV + toàn bộ SV đã approved.
    - Không bao giờ ghi đè mất `messages` đang có; nếu kênh bị mất sạch tin nhắn trước đó nhưng còn `study_assignments`, tự khôi phục thẻ giao bài.
    """
    try:
        import sys as _sys
        _repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
        if _repo_root not in _sys.path:
            _sys.path.insert(0, _repo_root)
        from shared.db_compat import is_postgres_active, open_db_connection

        if not is_postgres_active():
            return groups

        conn = open_db_connection(search_path="student,public", readonly=True, timeout=2.5)
        if not conn:
            return groups

        try:
            all_sg_id_rows = conn.execute("SELECT id FROM student.study_groups").fetchall()
            all_sg_ids = {str(r[0] or "").strip() for r in all_sg_id_rows if r and r[0]}
            sg_rows = conn.execute(
                "SELECT id, lecturer_email, lecturer_name, name, subject, description, join_code, join_policy, updated_at "
                "FROM student.study_groups WHERE COALESCE(is_archived, false) = false"
            ).fetchall()
            if not sg_rows:
                return [
                    g for g in groups
                    if not (isinstance(g, dict) and str(g.get("id") or "").strip().lower().startswith("sgrp-") and str(g.get("id") or "").strip() not in all_sg_ids)
                ]

            mem_rows = conn.execute(
                "SELECT group_id, LOWER(TRIM(student_email)), status "
                "FROM student.study_group_members WHERE student_email IS NOT NULL"
            ).fetchall()
            user_roles: dict[str, str] = {}
            try:
                role_rows = conn.execute(
                    "SELECT LOWER(TRIM(email)), LOWER(TRIM(COALESCE(role, 'lecturer'))) "
                    "FROM auth.users WHERE email IS NOT NULL"
                ).fetchall()
                user_roles = {str(r[0]): str(r[1]) for r in role_rows if r and r[0]}
            except Exception:
                user_roles = {}
            approved_by_sg: dict[str, set[str]] = {}
            removed_by_sg: dict[str, set[str]] = {}
            for row in mem_rows:
                gid_m = str(row[0] or "").strip()
                em = str(row[1] or "").strip().lower()
                st = str(row[2] or "").strip().lower()
                if not gid_m or not em:
                    continue
                role_em = user_roles.get(em, "student")
                if role_em in ("lecturer", "head_of_department", "admin", "super_admin"):
                    removed_by_sg.setdefault(gid_m, set()).add(em)
                    continue
                if st == "approved":
                    approved_by_sg.setdefault(gid_m, set()).add(em)
                elif st in ("removed", "rejected"):
                    removed_by_sg.setdefault(gid_m, set()).add(em)

            asg_rows = conn.execute(
                "SELECT id, group_id, lecturer_email, title, mode, duration_minutes, open_at, close_at, questions_snapshot_json, created_at "
                "FROM student.study_assignments ORDER BY created_at ASC"
            ).fetchall()
            asg_by_sg: dict[str, list] = {}
            for arow in asg_rows:
                agid = str(arow[1] or "").strip()
                if agid:
                    asg_by_sg.setdefault(agid, []).append(arow)
        finally:
            conn.close()

        out = [
            g for g in groups
            if not (
                isinstance(g, dict)
                and str(g.get("id") or "").strip().lower().startswith("sgrp-")
                and str(g.get("id") or "").strip() not in all_sg_ids
            )
        ]
        by_id = {str(g.get("id") or ""): g for g in out if isinstance(g, dict) and g.get("id")}
        policy_map = {"auto": "open", "approval": "approval_required", "closed": "invite_only"}

        for sg in sg_rows:
            sg_id = str(sg[0] or "").strip()
            if not sg_id:
                continue
            lec_email = str(sg[1] or "").strip().lower()
            lec_name = str(sg[2] or "Giảng viên").strip()
            sg_name = str(sg[3] or "Kênh học tập").strip()
            sg_subject = str(sg[4] or "Kênh học tập").strip()
            sg_desc = str(sg[5] or sg_subject or "Kênh thảo luận lớp học tập HS/SV").strip()
            sg_code = str(sg[6] or sg_id).strip()
            sg_policy = policy_map.get(str(sg[7] or "auto").strip().lower(), "open")
            approved_set = set(approved_by_sg.get(sg_id, set()))
            removed_set = set(removed_by_sg.get(sg_id, set()))
            if lec_email:
                approved_set.add(lec_email)

            existing = by_id.get(sg_id)
            if existing is not None:
                cur_members = [
                    str(m).strip().lower()
                    for m in (existing.get("members") or [])
                    if str(m).strip() and str(m).strip().lower() not in removed_set
                ]
                merged_members = sorted(set(cur_members) | approved_set)
                existing["members"] = merged_members
                existing["memberCount"] = len(merged_members)
                existing["isStudyChannel"] = True
                existing["code"] = sg_code or existing.get("code") or sg_id
                existing["name"] = sg_name or existing.get("name")
                if lec_email and not existing.get("ownerEmail"):
                    existing["ownerEmail"] = lec_email
                msgs = existing.get("messages")
                if not isinstance(msgs, list):
                    msgs = []
                    existing["messages"] = msgs
            else:
                merged_members = sorted(approved_set)
                existing = {
                    "id": sg_id,
                    "code": sg_code,
                    "name": sg_name,
                    "department": sg_subject,
                    "description": sg_desc,
                    "joinPolicy": sg_policy,
                    "memberCount": len(merged_members),
                    "pendingRequests": [],
                    "isDirect": False,
                    "isStudyChannel": True,
                    "ownerEmail": lec_email,
                    "ownerName": lec_name,
                    "members": merged_members,
                    "messages": [],
                    "updatedAt": int(time.time() * 1000),
                }
                out.insert(0, existing)
                by_id[sg_id] = existing

            # Nếu kênh học tập bị trống tin nhắn nhưng có bài kiểm tra đã giao, tự tái tạo thẻ bài thi vào kênh
            if len(existing.get("messages") or []) == 0 and sg_id in asg_by_sg:
                rebuilt_msgs = []
                for arow in asg_by_sg[sg_id]:
                    aid = str(arow[0])
                    alec = str(arow[2] or lec_email).strip().lower()
                    atitle = str(arow[3] or "Bài kiểm tra").strip()
                    amode = str(arow[4] or "practice")
                    adur = int(arow[5] or 30)
                    aopen = arow[6].isoformat() + "Z" if arow[6] else None
                    aclose = arow[7].isoformat() + "Z" if arow[7] else None
                    try:
                        qlist = json.loads(arow[8] or "[]")
                        qcnt = len(qlist) if isinstance(qlist, list) else 0
                    except Exception:
                        qcnt = 0
                    ts_str = vn_hhmm_now(arow[9])
                    created_iso = utc_iso_now(arow[9])
                    msg_ms = int(arow[9].timestamp() * 1000) if arow[9] else int(time.time() * 1000)
                    rebuilt_msgs.append({
                        "id": f"msg-asg-{aid}",
                        "senderEmail": alec,
                        "senderName": lec_name,
                        "text": f"Đã giao bài {'Thi thử' if amode == 'mock_exam' else 'Ôn tập'}: {atitle} ({qcnt} câu · {adur} phút).",
                        "timestamp": ts_str,
                        "createdAt": created_iso,
                        "readBy": [alec] if alec else [],
                        "studyAssignment": {
                            "assignmentId": aid,
                            "groupId": sg_id,
                            "title": atitle,
                            "mode": amode,
                            "questionCount": qcnt,
                            "durationMinutes": adur,
                            "openAt": aopen,
                            "closeAt": aclose,
                        },
                        "_sortTs": msg_ms,
                    })
                rebuilt_msgs.sort(key=lambda x: x.get("_sortTs", 0))
                for rm in rebuilt_msgs:
                    rm.pop("_sortTs", None)
                existing["messages"] = rebuilt_msgs

        return out
    except Exception as exc:
        logger.debug(f"Study group -> QGroup sync skipped: {exc}")
        return groups

