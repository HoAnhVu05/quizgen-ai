# -*- coding: utf-8 -*-
"""
Quanta v3 — Fast Phase 3 Narration Templates (`narrator_templates.py`):
- Tách khỏi `phase3_narrator.py` để giữ file core < 400 dòng.
- Phản ánh trung thực trạng thái thực thi thực tế: `draftOnly`, `autoSubmit` + `ticket_id` thật,
  voucher 100% `instantActivated`, `edit_comment`/`delete_comment`, và `studyGroup.manage` không lộ ID nội bộ.
"""

from __future__ import annotations

import re
from typing import Any, Callable, Dict

_RAW_ID_RE = re.compile(r"^(?:sg|sgrp|qg|dm|tb|post|ex|exam|asg|att|usr)-[a-z0-9_-]+$", re.IGNORECASE)

_FORUM_OP_MSGS: Dict[str, str] = {
    "create": "Dạ em đã đăng bài viết{tp} lên Diễn đàn Học thuật ạ.",
    "edit": "Dạ em đã cập nhật nội dung bài viết{tp} trên Diễn đàn Học thuật ạ.",
    "delete": "Dạ em đã xóa bài viết{tp} khỏi Diễn đàn Học thuật ạ.",
    "like": "Dạ em đã thả tim bài viết trên Diễn đàn Học thuật ạ.",
    "comment": "Dạ em đã gửi bình luận vào bài viết trên Diễn đàn Học thuật ạ.",
    "edit_comment": "Dạ em đã cập nhật nội dung bình luận trên Diễn đàn Học thuật ạ.",
    "delete_comment": "Dạ em đã xóa bình luận khỏi bài viết trên Diễn đàn Học thuật ạ.",
    "share": "Dạ em đã chia sẻ bài viết từ Diễn đàn Học thuật ạ.",
    "bookmark": "Dạ em đã cập nhật trạng thái lưu bài viết trên Diễn đàn Học thuật ạ.",
}

_ACCOUNT_STATIC_MSGS: Dict[str, str] = {
    "update_profile": "Dạ em đã cập nhật thông tin hồ sơ giảng viên của Thầy/Cô thành công ạ.",
    "set_prefs": "Dạ em đã lưu cấu hình tùy chọn cá nhân của Thầy/Cô lên hệ thống ạ.",
    "list_prefs": "Dạ em đã tải xong các tùy chọn cá nhân hiện tại của Thầy/Cô ạ.",
    "open_change_password": "Dạ em đã mở mục Đổi mật khẩu trong Bảo mật tài khoản để Thầy/Cô tự nhập mật khẩu an toàn ạ.",
}

_UI_OPEN_MSGS: Dict[str, str] = {
    "open_profile": "Dạ em đã mở hộp thoại Hồ sơ cá nhân cho Thầy/Cô ạ.",
    "open_pricing": "Dạ em đã mở Bảng giá gói cước cho Thầy/Cô ạ.",
    "open_billing": "Dạ em đã mở thông tin Gói cước & Thanh toán cho Thầy/Cô ạ.",
}


def _human_label(raw: Any, fallback: str) -> str:
    txt = str(raw or "").strip()
    if not txt or _RAW_ID_RE.match(txt):
        return fallback
    return txt


def _format_doc_manage_reply(params: Dict[str, Any], delta: Dict[str, Any]) -> str:
    act = str(params.get("action") or delta.get("action") or "").strip().lower()
    dname = _human_label(params.get("documentName") or delta.get("documentName") or params.get("name"), "giáo trình")
    msgs = {
        "preview": f"Dạ em đã mở xem trước giáo trình **{dname}** cho Thầy/Cô ạ.",
        "update": f"Dạ em đã cập nhật thông tin giáo trình **{dname}** thành công ạ.",
        "share": f"Dạ em đã cập nhật quyền chia sẻ cho giáo trình **{dname}** ạ.",
        "share_email": f"Dạ em đã gửi chia sẻ giáo trình **{dname}** qua email theo yêu cầu ạ.",
        "delete": (
            f"Dạ em đã xóa toàn bộ Đời sách **{dname}** khỏi thư viện ạ."
            if str(params.get("deleteScope") or delta.get("deleteScope") or "").lower() == "lineage"
            else f"Dạ em đã xóa giáo trình **{dname}** khỏi thư viện ạ."
        ),
        "resolve_similar": (
            f"Dạ em đã ghép tệp mới vào Đời sách của **{dname}** và đang tiếp tục xử lý ạ."
            if str(params.get("resolveAction") or delta.get("resolveAction") or "").lower() == "attach_lineage"
            else f"Dạ em đã hủy tệp trùng lặp và chuyển sang giáo trình **{dname}** đã có ạ."
            if str(params.get("resolveAction") or delta.get("resolveAction") or "").lower() == "discard_use_existing"
            else f"Dạ em đã lưu **{dname}** thành giáo trình độc lập mới và đang tiếp tục xử lý ạ."
        ),
        "confirm_ocr": f"Dạ em đã xác nhận tiếp tục nhận dạng chữ (OCR) cho giáo trình **{dname}** ạ.",
        "cancel_ocr": f"Dạ em đã hủy tác vụ nhận dạng chữ (OCR) của giáo trình **{dname}** ạ.",
        "retry": f"Dạ em đã kích hoạt xử lý lại giáo trình **{dname}** ạ.",
        "reprocess": f"Dạ em đã đưa giáo trình **{dname}** vào hàng đợi xử lý lại ạ.",
        "analyze_metadata": f"Dạ em đã phân tích lại thông tin mục lục cho giáo trình **{dname}** ạ.",
        "set_default_version": f"Dạ em đã đặt phiên bản mặc định cho giáo trình **{dname}** ạ.",
        "report": f"Dạ em đã ghi nhận báo cáo lỗi cho giáo trình **{dname}** ạ.",
        "appeal": f"Dạ em đã gửi khiếu nại xem xét lại cho giáo trình **{dname}** ạ.",
        "approve_hod": f"Dạ em đã phê duyệt giáo trình **{dname}** cho khoa ạ.",
        "upload_from_chat": f"Dạ em đã gửi tệp **{dname}** từ hội thoại lên kho giáo trình và đang xử lý trích xuất ạ.",
    }
    return msgs.get(act, f"Dạ em đã hoàn tất thao tác trên giáo trình **{dname}** ạ.")


def _format_qgroup_group_reply(params: Dict[str, Any], delta: Dict[str, Any]) -> str:
    act = str(params.get("action") or delta.get("action") or "").strip().lower()
    gname = _human_label(params.get("groupName") or params.get("targetName") or delta.get("groupName") or delta.get("targetName"), "nhóm chuyên môn")
    msgs = {
        "create": f"Dạ em đã tạo nhóm Q-Group **{gname}** thành công ạ.",
        "join": f"Dạ em đã gửi yêu cầu tham gia nhóm Q-Group **{gname}** ạ.",
        "invite_member": f"Dạ em đã gửi lời mời tham gia nhóm Q-Group **{gname}** ạ.",
        "add_member": f"Dạ em đã thêm thành viên vào nhóm Q-Group **{gname}** ạ.",
        "leave": f"Dạ em đã rời khỏi nhóm Q-Group **{gname}** ạ.",
        "disband": f"Dạ em đã giải tán nhóm Q-Group **{gname}** ạ.",
        "update": f"Dạ em đã cập nhật thông tin nhóm Q-Group **{gname}** ạ.",
        "respond_join": f"Dạ em đã xử lý yêu cầu xin vào nhóm Q-Group **{gname}** ạ.",
        "kick_member": f"Dạ em đã mời thành viên ra khỏi nhóm Q-Group **{gname}** ạ.",
        "transfer_owner": f"Dạ em đã chuyển quyền trưởng nhóm Q-Group **{gname}** thành công ạ.",
        "respond_invitation": f"Dạ em đã phản hồi lời mời tham gia nhóm Q-Group **{gname}** ạ.",
    }
    return msgs.get(act, f"Dạ em đã cập nhật thiết lập nhóm Q-Group **{gname}** ạ.")


def _format_qgroup_friend_reply(params: Dict[str, Any], delta: Dict[str, Any]) -> str:
    act = str(params.get("action") or delta.get("action") or "").strip().lower()
    tname = _human_label(params.get("targetName") or delta.get("targetName"), "đồng nghiệp")
    msgs = {
        "send_request": f"Dạ em đã gửi lời mời kết bạn tới **{tname}** trên Q-Group ạ.",
        "respond_request": f"Dạ em đã phản hồi lời mời kết bạn với **{tname}** trên Q-Group ạ.",
        "cancel_request": f"Dạ em đã thu hồi lời mời kết bạn đã gửi tới **{tname}** ạ.",
        "unfriend": f"Dạ em đã hủy kết bạn với **{tname}** trên Q-Group ạ.",
    }
    return msgs.get(act, f"Dạ em đã cập nhật quan hệ kết nối với **{tname}** trên Q-Group ạ.")


def _format_study_group_reply(params: Dict[str, Any], delta: Dict[str, Any], last_out: Dict[str, Any]) -> str:
    act = str(params.get("action") or delta.get("action") or "").strip().lower()
    if str(params.get("scope") or delta.get("scope") or "").strip().lower() == "all_groups" and act in ("post_announcement", "send_message"):
        deliv = params.get("deliveredGroups") or last_out.get("deliveredGroups") or []
        failed = params.get("failedGroups") or last_out.get("failedGroups") or []
        gnames = [str(g.get("name") or "").strip() for g in deliv if isinstance(g, dict) and str(g.get("name") or "").strip()] or [str(x).strip() for x in (delta.get("groupNames") or params.get("groupNames") or last_out.get("groupNames") or []) if str(x).strip()]
        cnt = int(params.get("deliveredCount") or delta.get("deliveredCount") or last_out.get("deliveredCount") or delta.get("sentCount") or delta.get("targetCount") or params.get("sentCount") or last_out.get("sentCount") or last_out.get("targetCount") or len(gnames) or 0)
        n_part = f" ({', '.join(gnames[:5])})" if gnames else ""
        f_part = f" ({len(failed)} lớp chưa gửi được)" if failed else ""
        verb = "đăng thông báo" if act == "post_announcement" else "gửi tin nhắn"
        return f"Dạ em đã {verb} tới **{cnt}** lớp học tập{n_part}{f_part} ạ."
    grp_obj = last_out.get("group") if isinstance(last_out.get("group"), dict) else (delta.get("group") if isinstance(delta.get("group"), dict) else {})
    raw_gname = str(params.get("groupName") or delta.get("groupName") or grp_obj.get("name") or "").strip()
    is_id_like = raw_gname.lower().startswith(("sgrp-", "sg-", "qg-", "dm-")) or raw_gname.lower() == "lớp học tập"
    gname_clean = "" if is_id_like else _human_label(raw_gname, "")
    cls_part = f"lớp học tập **{gname_clean}**" if gname_clean else "lớp học tập"
    gname = gname_clean or "đã chọn"
    title = str(params.get("title") or delta.get("title") or "").strip()
    t_part = f" **{title}**" if title else ""
    msgs = {
        "create_group": f"Dạ em đã tạo {cls_part} thành công ạ.",
        "update_group": f"Dạ em đã cập nhật thông tin {cls_part} ạ.",
        "delete_group": f"Dạ em đã xóa {cls_part} ạ.",
        "join_group": f"Dạ em đã tham gia {cls_part} thành công ạ.",
        "join_as_lecturer": f"Dạ em đã tham gia đồng giảng dạy {cls_part} ạ.",
        "leave_group": f"Dạ em đã rời khỏi {cls_part} ạ.",
        "invite_lecturer": f"Dạ em đã gửi lời mời giảng viên **{_human_label(params.get('lecturerName') or params.get('lecturerEmail'), 'đồng nghiệp')}** tham gia {cls_part} ạ.",
        "member_action": f"Dạ em đã cập nhật trạng thái thành viên trong {cls_part} ạ.",
        "approve_all": f"Dạ em đã duyệt toàn bộ yêu cầu tham gia chờ xử lý trong {cls_part} ạ.",
        "post_announcement": f"Dạ em đã đăng thông báo{t_part} lên {cls_part} ạ.",
        "assign_exam": f"Dạ em đã giao bài thi{t_part} cho {cls_part} ạ.",
        "toggle_close_assignment": (
            f"Dạ em đã mở lại bài giao trong {cls_part} ạ."
            if str(params.get("toggleAction") or "").lower() == "reopen"
            else f"Dạ em đã đóng bài giao trong {cls_part} ạ."
        ),
        "delete_assignment": f"Dạ em đã xóa bài giao khỏi {cls_part} ạ.",
        "send_message": f"Dạ em đã gửi tin nhắn vào {cls_part} ạ.",
        "archive": f"Dạ em đã lưu trữ {cls_part} ạ.",
        "unarchive": f"Dạ em đã bỏ lưu trữ {cls_part} ạ.",
        "pin": f"Dạ em đã ghim {cls_part} ạ.",
        "unpin": f"Dạ em đã bỏ ghim {cls_part} ạ.",
        "regenerate_code": f"Dạ em đã tạo mã tham gia mới cho {cls_part} ạ.",
        "lock_attempt": f"Dạ em đã khóa bài làm sinh viên trong {cls_part} ạ.",
        "grade_manual": f"Dạ em đã lưu điểm chấm thủ công cho bài làm sinh viên ạ.",
        "pin_message": f"Dạ em đã cập nhật trạng thái ghim tin nhắn trong {cls_part} ạ.",
        "delete_message": f"Dạ em đã xóa tin nhắn trong {cls_part} ạ.",
        "edit_message": f"Dạ em đã sửa nội dung tin nhắn trong {cls_part} ạ.",
        "react_message": f"Dạ em đã thả cảm xúc cho tin nhắn trong {cls_part} ạ.",
    }
    return msgs.get(act, f"Dạ em đã thực hiện thao tác trên {cls_part} ạ.")


def fast_account_or_payment_reply(
    cmd_id: str,
    last_tool: str,
    params: Dict[str, Any],
    delta: Dict[str, Any],
    last_out: Dict[str, Any],
) -> str:
    act = str(params.get("action") or "").lower()
    if cmd_id == "account.manage" or last_tool == "account.manage":
        if act in _ACCOUNT_STATIC_MSGS:
            return _ACCOUNT_STATIC_MSGS[act]
        if act == "toggle_particles":
            return f"Dạ em đã {'bật' if bool(params.get('enabled', delta.get('showParticles', True))) else 'tắt'} hiệu ứng hạt nền trên giao diện và đồng bộ tùy chọn tài khoản ạ."
        if act == "revoke_sessions":
            return f"Dạ em đã thu hồi **{int(last_out.get('revokedCount') or delta.get('revokedCount') or 0)}** phiên đăng nhập trên các thiết bị khác; thiết bị hiện tại vẫn duy trì an toàn ạ."
        if act == "get_profile":
            prof = last_out.get("profile") or {}
            uni = f" — {prof['university']}" if prof.get("university") else ""
            return f"Dạ hồ sơ hiện tại của **{prof.get('full_name') or prof.get('email') or 'Thầy/Cô'}**{uni} (Email: `{prof.get('email', '')}`, Gói: **{str(prof.get('plan_tier') or 'free').upper()}**) ạ."
    if cmd_id == "payment.manage" or last_tool == "payment.manage":
        if act == "validate_voucher":
            amt = delta.get("final_amount_vnd")
            amt_txt = f", giá sau giảm **{int(amt):,}đ**" if amt is not None else ""
            return f"Dạ mã giảm giá **{delta.get('code') or params.get('code') or ''}** hợp lệ (giảm **{delta.get('discount_percent') or 0}%**{amt_txt}) ạ."
        if act == "auto_detect":
            odata = last_out.get("order") or delta or {}
            code_or_id = _human_label(odata.get("order_code") or params.get("order_code") or odata.get("order_id"), "gần nhất")
            st_lbl = str(odata.get("status") or delta.get("status") or "").strip().upper()
            if st_lbl == "COMPLETED":
                return f"Dạ giao dịch đơn hàng **{code_or_id}** đã được đối soát hoàn tất và kích hoạt gói cước ạ."
            return f"Dạ em đã kiểm tra đối soát giao dịch cho đơn hàng **{code_or_id}** trên hệ thống ạ."
        if act == "create_order":
            odata = last_out.get("order") or delta or {}
            code_or_id = odata.get("order_code") or odata.get("order_id") or ""
            raw_amt = odata.get("amount_vnd") if odata.get("amount_vnd") is not None else odata.get("final_amount")
            qr_url = str(odata.get("qr_url") or last_out.get("url") or "").strip()
            instant_act = bool(
                params.get("instantActivated")
                or odata.get("instantActivated")
                or odata.get("instant_activated")
                or str(odata.get("status") or "").upper() == "COMPLETED"
                or (raw_amt is not None and int(raw_amt) == 0 and not qr_url)
            )
            if instant_act:
                plan_lbl = str(odata.get("plan_name") or odata.get("plan_code") or params.get("planCode") or "nâng cấp")
                return f"Dạ nhờ mã giảm giá 100%, đơn hàng **{code_or_id}** (**0đ**) đã hoàn tất và gói **{plan_lbl}** đã được kích hoạt ngay lập tức cho tài khoản của Thầy/Cô ạ."
            return f"Dạ em đã khởi tạo đơn hàng thanh toán **{code_or_id}**{f' (**{int(raw_amt):,}đ**)' if raw_amt is not None else ''}. Thầy/Cô vui lòng quét mã VietQR để hoàn tất nâng cấp gói ạ."
        if act == "list_plans":
            plans = last_out.get("plans") or last_out.get("items") or []
            return "Dạ hiện chưa có gói cước nào đang mở bán ạ." if not plans else "Dạ danh sách gói cước hiện có trên QuizGen AI:\n" + "\n".join(
                f"- **{p.get('name') or p.get('code')}** (`{p.get('code')}`): {int(p.get('price_vnd') or 0):,}đ / {int(p.get('duration_days') or 30)} ngày"
                for p in plans[:6] if isinstance(p, dict)
            )
        if act == "my_subscription":
            sub = last_out.get("subscription") or {}
            pcode, pname = sub.get("plan_code") or "FREE", sub.get("plan_name") or sub.get("plan_code") or "FREE"
            tq = last_out.get("tokenQuota") or sub.get("tokenQuota") or {}
            if isinstance(tq, dict) and tq.get("effectiveLimit"):
                return (
                    f"Dạ gói dịch vụ hiện tại của Thầy/Cô là **{pname}** (`{pcode}`, trạng thái: `{sub.get('status', 'active')}`). "
                    f"Lượt Token Cá Nhân: còn lại **{int(tq.get('remainingTokens') or 0):,}** / **{int(tq.get('effectiveLimit') or 0):,}** token (đã dùng **{int(tq.get('effectiveUsed') or 0):,}** token) ạ."
                )
            return f"Dạ gói dịch vụ hiện tại của Thầy/Cô là **{pcode}** (trạng thái: `{sub.get('status', 'active')}`) ạ."
        if act == "order_history":
            orders = last_out.get("orders") or last_out.get("items") or []
            return "Dạ Thầy/Cô chưa có giao dịch thanh toán nào gần đây ạ." if not orders else "Dạ lịch sử đơn hàng gần đây của Thầy/Cô:\n" + "\n".join(
                f"- **{o.get('order_code') or o.get('id')}** ({o.get('plan_name') or o.get('plan_code')}): {int(o.get('amount_vnd') or 0):,}đ — `{o.get('status')}`"
                for o in orders[:5] if isinstance(o, dict)
            )
    return ""


def _format_multi_broadcast_reply(exec_res: Any) -> str:
    """3A.4: Tổng hợp đầy đủ mọi lệnh ghi hàng loạt (Q-Group + Lớp học tập) chạy trong cùng 1 lượt."""
    cmds = [c for c in (getattr(exec_res, "v3Commands", None) or []) if isinstance(c, dict)]
    if len(cmds) < 2:
        return ""
    step_outputs = getattr(exec_res, "stepOutputs", None) or {}
    parts: List[str] = []
    seen_domains = set()
    for c in cmds:
        cid = str(c.get("commandId") or c.get("command") or "")
        p = c.get("params") if isinstance(c.get("params"), dict) else {}
        d = c.get("deltaPayload") if isinstance(c.get("deltaPayload"), dict) else {}
        if cid == "qgroup.sendMessage" and str(p.get("scope") or d.get("scope") or "single") in ("all", "all_friends", "all_groups"):
            q_cnt = int(p.get("recipientCount") or d.get("recipientCount") or 0)
            parts.append(f"**{q_cnt}** hội thoại Q-Group")
            seen_domains.add("qgroup")
        elif cid == "studyGroup.manage" and (str(p.get("scope") or d.get("scope") or "").lower() == "all_groups" or d.get("broadcast")):
            deliv = p.get("deliveredGroups") or d.get("deliveredGroups") or []
            gnames = [str(g.get("name") or "").strip() for g in deliv if isinstance(g, dict) and str(g.get("name") or "").strip()] or [str(x).strip() for x in (d.get("groupNames") or p.get("groupNames") or []) if str(x).strip()]
            s_cnt = int(p.get("deliveredCount") or d.get("deliveredCount") or d.get("sentCount") or d.get("targetCount") or p.get("sentCount") or p.get("targetCount") or len(gnames) or 0)
            if s_cnt == 0:
                for ov in step_outputs.values():
                    if isinstance(ov, dict) and (ov.get("deliveredCount") or ov.get("targetCount") or ov.get("sentCount") or ov.get("groupNames") or ov.get("deliveredGroups")):
                        dv = ov.get("deliveredGroups") or []
                        gnames = gnames or [str(g.get("name") or "").strip() for g in dv if isinstance(g, dict) and str(g.get("name") or "").strip()] or [str(x).strip() for x in (ov.get("groupNames") or []) if str(x).strip()]
                        s_cnt = int(ov.get("deliveredCount") or ov.get("sentCount") or ov.get("targetCount") or len(gnames) or 0)
                        break
            names_part = f" ({', '.join(gnames[:5])})" if gnames else ""
            parts.append(f"**{s_cnt}** lớp học tập{names_part}")
            seen_domains.add("study_groups")
    if len(seen_domains) >= 2 and parts:
        return f"Dạ em đã gửi tin nhắn tới {' và '.join(parts)} ạ."
    return ""


_AUX_UI_ACTIONS = frozenset({"navigate", "wait_for", "select_item"})
_READONLY_TOOLS_PREFIXES = (".list", ".find", ".read", ".inspect", ".search")


def _is_real_target_step(step: Dict[str, Any], step_out: Dict[str, Any]) -> bool:
    if not isinstance(step, dict) or not step.get("ok", True):
        return False
    if isinstance(step_out, dict) and step_out.get("ok") is False:
        return False
    tool = str(step.get("tool") or "").strip()
    args = step.get("args") if isinstance(step.get("args"), dict) else {}
    if not tool:
        return False
    if tool == "web.search" or any(tool.endswith(suf) for suf in _READONLY_TOOLS_PREFIXES) or tool in ("billing.read", "doc.readPages", "doc.list", "doc.search", "exam.list", "forum.listPosts", "qgroup.findContacts", "studyGroup.list"):
        return False
    if tool in ("ui.openView", "ui.interact"):
        act_t = str(args.get("actionType") or "navigate").strip().lower()
        return act_t not in _AUX_UI_ACTIONS
    return True


def _describe_target_step(step: Dict[str, Any], step_out: Dict[str, Any]) -> tuple[str, str, str]:
    """Trả `(dedup_key, domain_tag, phrase_vi)` cho 1 bước hành động đích đã thực thi thành công."""
    tool = str(step.get("tool") or "").strip()
    args = step.get("args") if isinstance(step.get("args"), dict) else {}
    vc = step_out.get("v3_command") if isinstance(step_out.get("v3_command"), dict) else {}
    vc_p = vc.get("params") if isinstance(vc.get("params"), dict) else {}
    delta = vc.get("deltaPayload") if isinstance(vc.get("deltaPayload"), dict) else {}
    merged_p = {**args, **vc_p}

    if tool in ("ui.openView", "ui.interact"):
        act_t = str(merged_p.get("actionType") or "").strip().lower()
        tgt_id = str(merged_p.get("targetName") or merged_p.get("elementId") or "").strip()
        lbl = _human_label(merged_p.get("intentSummary") or tgt_id, "mục đã chọn")
        if act_t == "click":
            return (f"ui:click:{tgt_id or lbl}", "ui", f"bấm **{lbl}**")
        if act_t == "type":
            return (f"ui:type:{tgt_id or lbl}", "ui", f"nhập nội dung vào **{lbl}**")
        if act_t == "set_value":
            return (f"ui:set:{tgt_id or lbl}", "ui", f"cập nhật **{lbl}**")
        if act_t == "toggle_particles":
            return ("ui:particles", "ui", f"{'bật' if bool(merged_p.get('enabled', True)) else 'tắt'} hiệu ứng hạt nền")
        return (f"ui:{act_t}:{tgt_id or lbl}", "ui", f"thao tác trên **{lbl}**")

    if tool == "forum.managePost":
        op = str(merged_p.get("operation") or delta.get("operation") or "").strip().lower()
        pid = str(merged_p.get("postId") or delta.get("postId") or "").strip()
        if op == "create" and (merged_p.get("draftOnly") is True or merged_p.get("autoSubmit") is False):
            return (f"forum:draft:{pid}", "forum", "điền sẵn bản nháp bài viết")
        phrase = {
            "create": "đăng bài viết mới",
            "edit": "cập nhật bài viết",
            "delete": "xóa bài viết",
            "like": "thả tim bài viết",
            "comment": "gửi bình luận",
            "edit_comment": "sửa bình luận",
            "delete_comment": "xóa bình luận",
            "share": "chia sẻ bài viết",
            "bookmark": "lưu bài viết",
        }.get(op, "cập nhật bài viết")
        return (f"forum:{op}:{pid}", "forum", phrase)

    if tool == "exam.export":
        fmt = str(merged_p.get("format") or delta.get("format") or "docx").strip().lower()
        bact = str(merged_p.get("bankAction") or delta.get("bankAction") or "").strip().lower()
        raw_t = str(delta.get("examTitle") or merged_p.get("examTitle") or "").strip()
        t_part = f" **{raw_t}**" if raw_t and raw_t.lower() != "đề thi" else ""
        if fmt == "save" or bact == "save":
            q_cnt = delta.get("questionCount") or step_out.get("questionCount")
            c_part = f" ({q_cnt} câu)" if q_cnt else ""
            return (f"exam:save:{delta.get('examId') or raw_t}", "exam", f"lưu đề thi{t_part}{c_part} vào Kho Đề")
        if fmt == "omr":
            return (f"exam:export:omr:{raw_t}", "exam", f"xuất **Phiếu tô trắc nghiệm OMR** cho đề{t_part}")
        return (f"exam:export:{fmt}:{raw_t}", "exam", f"xuất đề thi{t_part} định dạng **{fmt.upper()}**")

    if tool == "studyGroup.manage":
        act = str(merged_p.get("action") or delta.get("action") or "").strip().lower()
        raw_g = str(merged_p.get("groupName") or delta.get("groupName") or "").strip()
        g_clean = "" if raw_g.lower().startswith(("sgrp-", "sg-", "qg-", "dm-")) else _human_label(raw_g, "")
        cls_part = f" lớp học tập **{g_clean}**" if g_clean else " lớp học tập"
        phrase = {
            "assign_exam": f"giao bài thi cho{cls_part}",
            "post_announcement": f"đăng thông báo lên{cls_part}",
            "send_message": f"gửi tin nhắn tới{cls_part}",
            "create_group": f"tạo{cls_part}",
        }.get(act, f"cập nhật{cls_part}")
        return (f"study:{act}:{g_clean}", "study", phrase)

    if tool == "qgroup.sendMessage":
        t_name = _human_label(merged_p.get("targetName") or delta.get("targetName"), "hội thoại")
        return (f"qgroup:send:{t_name}", "qgroup", f"gửi tin nhắn tới **{t_name}**")

    if tool == "exam.reviewAction":
        r_act = str(merged_p.get("reviewAction") or "").strip().lower()
        r_lbl = {"approve": "duyệt câu hỏi", "approve_all": "duyệt toàn bộ câu hỏi", "proceed_to_bank": "chuyển sang Ngân hàng Đề"}.get(r_act, "duyệt đề thi")
        return (f"exam:review:{r_act}", "exam", r_lbl)

    return ("", "", "")


def _format_multi_step_reply(exec_res: Any) -> str:
    steps = exec_res.stepsExecuted or []
    step_outputs = exec_res.stepOutputs or {}
    collected: list[tuple[str, str, str]] = []
    seen_keys: set[str] = set()
    for st in steps:
        sout = step_outputs.get(str(st.get("id") or "")) or {}
        if not _is_real_target_step(st, sout):
            continue
        key, dom, phrase = _describe_target_step(st, sout)
        if not phrase or key in seen_keys:
            continue
        seen_keys.add(key)
        collected.append((key, dom, phrase))
    if len(collected) < 2:
        return ""
    phrases = [p for _, _, p in collected]
    doms = {d for _, d, _ in collected}
    if len(phrases) == 2:
        joined = f"{phrases[0]} và {phrases[1]}"
    else:
        joined = ", ".join(phrases[:-1]) + f" và {phrases[-1]}"
    if doms == {"forum"}:
        return f"Dạ em đã hoàn tất {len(phrases)} thao tác trên Diễn đàn Học thuật: {joined} ạ."
    if doms == {"ui"}:
        return f"Dạ em đã thực hiện đồng thời {len(phrases)} thao tác: {joined} ạ."
    return f"Dạ em đã {joined} ạ."


def build_fast_phase3_reply(exec_res: Any, fallback_fn: Callable[[Any], str]) -> str:
    """Sinh câu trả lời tiếng Việt trực tiếp từ dữ liệu `ExecutionResult` đã xác thực (0ms, 0 LLM call)."""
    steps = exec_res.stepsExecuted or []
    if not steps:
        return fallback_fn(exec_res)

    multi_bc = _format_multi_broadcast_reply(exec_res)
    if multi_bc:
        return multi_bc

    multi_step = _format_multi_step_reply(exec_res)
    if multi_step:
        return multi_step

    last_step = steps[-1]
    last_tool = str(last_step.get("tool") or "")
    last_out = exec_res.stepOutputs.get(str(last_step.get("id") or "")) or {}
    last_cmd = exec_res.v3Commands[-1] if exec_res.v3Commands else {}
    cmd_id = str(last_cmd.get("commandId") or last_cmd.get("command") or last_tool)
    params = last_cmd.get("params") if isinstance(last_cmd.get("params"), dict) else {}
    delta = last_cmd.get("deltaPayload") if isinstance(last_cmd.get("deltaPayload"), dict) else {}

    if cmd_id in ("qgroup.setPreference", "qgroup.chatManage") or last_tool in ("qgroup.setMute", "qgroup.chatManage"):
        t_name = _human_label(last_cmd.get("targetName") or params.get("targetName") or delta.get("targetName"), "cuộc trò chuyện")
        c_act = str(params.get("action") or "").lower()
        if c_act == "clear_messages":
            return f"Dạ em đã xóa toàn bộ lịch sử tin nhắn trong **{t_name}** trên Q-Group ạ."
        if c_act == "mark_read":
            return f"Dạ em đã đánh dấu đã đọc hội thoại **{t_name}** trên Q-Group ạ."
        if c_act == "pin_message":
            return f"Dạ em đã {'ghim' if bool(params.get('isPinned', params.get('pinned', True))) else 'bỏ ghim'} tin nhắn trong **{t_name}** trên Q-Group ạ."
        if c_act == "pin" or "pinned" in params:
            return f"Dạ em đã {'ghim' if bool(params.get('value', params.get('pinned', True))) else 'bỏ ghim'} hội thoại **{t_name}** trên Q-Group ạ."
        if c_act == "hide_chat":
            return f"Dạ em đã {'ẩn' if bool(params.get('hidden', True)) else 'hiện lại'} cuộc trò chuyện **{t_name}** trên Q-Group ạ."
        if c_act == "recall_message":
            return f"Dạ em đã thu hồi tin nhắn trong **{t_name}** trên Q-Group ạ."
        if c_act == "delete_message":
            return f"Dạ em đã xóa tin nhắn trong **{t_name}** trên Q-Group ạ."
        if c_act == "edit_message":
            return f"Dạ em đã sửa nội dung tin nhắn trong **{t_name}** trên Q-Group ạ."
        if c_act == "start_huddle":
            return f"Dạ em đã mở hội thoại **{t_name}** và bấm khởi động phòng gọi Huddle trên Q-Group ạ."
        if c_act == "react_message":
            return f"Dạ em đã thả cảm xúc cho tin nhắn trong **{t_name}** trên Q-Group ạ."
        return f"Dạ em đã {'tắt' if bool(last_cmd.get('muted', params.get('value', True))) else 'bật'} thông báo cho **{t_name}** trên Q-Group ạ."

    if cmd_id == "qgroup.group" or last_tool == "qgroup.group":
        return _format_qgroup_group_reply(params, delta)

    if cmd_id == "qgroup.friend" or last_tool == "qgroup.friend":
        return _format_qgroup_friend_reply(params, delta)

    if cmd_id == "doc.manage" or last_tool == "doc.manage":
        return _format_doc_manage_reply(params, delta)

    if cmd_id == "qgroup.sendMessage" or last_tool == "qgroup.sendMessage":
        if str(params.get("scope") or "single") in ("all", "all_friends", "all_groups"):
            cnt = int(params.get("recipientCount") or last_out.get("recipientCount") or len(exec_res.actions) or 0)
            return f"Dạ em đã gửi tin nhắn Q-Group tới **{cnt}** hội thoại theo yêu cầu của Thầy/Cô ạ."
        t_name = _human_label(params.get("targetName"), "đồng nghiệp")
        if params.get("examId"):
            fmt = str(params.get("format") or "docx").upper()
            if params.get("alreadyExecutedByBackend"):
                return f"Dạ em đã gửi tệp đề thi (định dạng {fmt}) tới **{t_name}** trên Q-Group ạ."
            return f"Dạ em đã mở Q-Group và chuẩn bị đính kèm tệp đề thi (định dạng {fmt}) để gửi tới **{t_name}** ạ."
        return f"Dạ em đã gửi tin nhắn Q-Group tới **{t_name}** ạ."

    if cmd_id == "studyGroup.manage" or last_tool == "studyGroup.manage":
        return _format_study_group_reply(params, delta, last_out)

    if cmd_id == "forum.managePost" or last_tool == "forum.managePost":
        op = str(params.get("operation") or delta.get("operation") or "").lower()
        tp = f" **{str(params.get('title') or delta.get('title') or '').strip()}**" if (params.get("title") or delta.get("title")) else ""
        if op == "create" and (params.get("draftOnly") is True or params.get("autoSubmit") is False):
            return f"Dạ em đã mở và điền sẵn bản nháp bài viết{tp} trên khung soạn thảo Diễn đàn để Thầy/Cô kiểm tra trước khi đăng ạ."
        return _FORUM_OP_MSGS.get(op, "Dạ em đã thực hiện thao tác trên Diễn đàn Học thuật ạ.").format(tp=tp)

    if cmd_id == "support.ticket" or last_tool == "support.prepareTicket":
        sup_mode = str(params.get("action") or params.get("mode") or delta.get("mode") or "prepare").strip().lower()
        tid_raw = str(params.get("ticketCode") or delta.get("ticketCode") or last_out.get("ticketCode") or params.get("ticketId") or delta.get("ticketId") or last_out.get("ticketId") or "").strip()
        tid_lbl = tid_raw if (tid_raw and not tid_raw.lower().startswith("tk-")) or tid_raw.upper().startswith("TK-20") else ""
        t_part = f" **{tid_lbl}**" if tid_lbl else ""
        if sup_mode == "reply":
            return f"Dạ em đã gửi phản hồi vào phiếu hỗ trợ{t_part} thành công ạ."
        if sup_mode == "update_status":
            st_lbl = str(params.get("status") or delta.get("status") or "").upper() or "mới"
            return f"Dạ em đã cập nhật trạng thái phiếu hỗ trợ{t_part} thành **{st_lbl}** thành công ạ."
        if sup_mode == "feedback":
            return f"Dạ em đã ghi nhận đánh giá **{params.get('rating') or delta.get('rating') or ''} sao** cho phiếu hỗ trợ{t_part} thành công ạ."
        if sup_mode == "faq_vote":
            return "Dạ em đã ghi nhận đánh giá hữu ích của Thầy/Cô cho bài viết hướng dẫn ạ."
        if sup_mode == "auto_suggest":
            return "Dạ em đã tổng hợp gợi ý trả lời tự động cho yêu cầu hỗ trợ của Thầy/Cô ạ."
        if sup_mode == "prepare":
            title = str(params.get("title") or delta.get("title") or "Yêu cầu hỗ trợ").strip()
            real_tid = str(last_out.get("ticketId") or last_out.get("ticketCode") or delta.get("ticketId") or delta.get("ticketCode") or params.get("ticketId") or params.get("ticketCode") or "").strip()
            is_submitted = bool(params.get("autoSubmit")) and bool(real_tid) and str(last_out.get("status") or "") != "card_prepared"
            if is_submitted:
                code_part = f" (`{params.get('ticketCode') or delta.get('ticketCode')}`)" if (params.get("ticketCode") or delta.get("ticketCode")) else ""
                return f"Dạ em đã tạo và gửi phiếu hỗ trợ **{title}**{code_part} tới Ban Quản trị hệ thống ạ."
            return f"Dạ em đã soạn sẵn Thẻ Phiếu Hỗ Trợ **{title}** ở bên dưới để Thầy/Cô kiểm tra. Vui lòng rà lại thông tin và bấm nút **Gửi Ticket** để hoàn tất ạ."

    has_async_gen = any(s.get("tool") == "exam.generate" for s in steps) and (
        any(s.get("tool") == "ui.openView" and isinstance(s.get("args"), dict) and s["args"].get("actionType") == "wait_for" for s in steps)
        or any((c.get("commandId") or c.get("command")) in ("ui.interact", "ui.openView") and isinstance(c.get("params"), dict) and c["params"].get("actionType") == "wait_for" for c in (exec_res.v3Commands or []))
    )
    if has_async_gen:
        gen_p = (next((c for c in (exec_res.v3Commands or []) if (c.get("commandId") or c.get("command")) == "exam.generate"), {})).get("params") or {}
        gen_book = str(gen_p.get("bookName") or gen_p.get("documentName") or "giáo trình đã chọn")
        cnt_part = f" (**{gen_p.get('questionCount')} câu**)" if gen_p.get("questionCount") else ""
        if cmd_id == "exam.export" or last_tool == "exam.export":
            return f"Dạ em đã kích hoạt chuỗi tự động từ Bước 2: đang sinh câu hỏi{cnt_part} từ **{gen_book}**. Bàn tay ảo sẽ tự động chờ AI sinh xong rồi chuyển tiếp qua Bước 3 Duyệt đề và xuất tệp **{str(params.get('format') or delta.get('format') or 'docx').upper()}** tại Bước 4 ạ."
        return f"Dạ em đã kích hoạt chuỗi tự động từ Bước 2: đang sinh câu hỏi{cnt_part} từ **{gen_book}** và sẽ tự động chuyển sang Bước 3 Duyệt đề ngay khi AI hoàn tất ạ."

    if cmd_id == "exam.generate" or last_tool == "exam.generate":
        book_name = str(params.get("bookName") or params.get("documentName") or "giáo trình đã chọn")
        return f"Dạ em đã dựng sẵn ma trận đề thi (**{params.get('questionCount') or 20} câu**) cho **{book_name}** ở bên dưới ạ." if last_out.get("cardType") == "exam_blueprint" else f"Dạ em đã khởi chạy quy trình sinh đề thi từ **{book_name}** tại Bước 2 Exam Studio ạ."

    if cmd_id == "exam.review" or last_tool == "exam.reviewAction":
        r_act = str(params.get("reviewAction") or "")
        return {
            "approve": "Dạ em đã duyệt câu hỏi đã chọn tại Bước 3 ạ.",
            "reject": "Dạ em đã đánh dấu loại bỏ câu hỏi đã chọn tại Bước 3 ạ.",
            "approve_all": "Dạ em đã duyệt toàn bộ câu hỏi đang chờ tại Bước 3 ạ.",
            "select_question": "Dạ em đã mở chọn câu hỏi tương ứng trên màn hình duyệt ạ.",
            "patch_question": "Dạ em đã chuẩn bị đề xuất chỉnh sửa câu hỏi ở bên dưới để Thầy/Cô xem và áp dụng ạ.",
            "proceed_to_bank": "Dạ em đã chuyển bộ câu hỏi đã duyệt sang Bước 4 Ngân hàng Đề thi ạ.",
            "delete_exam": "Dạ em đã xóa đề thi đã chọn khỏi Ngân hàng Đề thi ạ.",
            "delete_question": "Dạ em đã xóa câu hỏi đã chọn khỏi danh sách ạ.",
            "create_question": "Dạ em đã thêm câu hỏi mới vào Ngân hàng Đề thi ạ.",
            "generate_variants": f"Dạ em đã trộn **{params.get('codeCount') or 4}** mã đề thi thành công ạ.",
        }.get(r_act, "Dạ em đã thực hiện thao tác duyệt câu hỏi tại Bước 3 theo yêu cầu của Thầy/Cô ạ.")

    if cmd_id == "exam.export" or last_tool == "exam.export":
        fmt_raw = str(params.get("format") or delta.get("format") or "docx").strip().lower()
        bank_act = str(params.get("bankAction") or delta.get("bankAction") or "").strip().lower()
        fmt = fmt_raw.upper()
        raw_title = str(delta.get("examTitle") or params.get("examTitle") or "").strip()
        is_generic_title = (not raw_title) or (raw_title.lower() == "đề thi")
        q_cnt = delta.get("questionCount") or last_out.get("questionCount")
        if fmt_raw == "save" or bank_act == "save":
            title_seg = "đề thi" if is_generic_title else f"đề thi **{raw_title}**"
            return f"Dạ em đã lưu {title_seg}{f' ({q_cnt} câu)' if q_cnt else ''} vào Kho Đề thi chính thức ạ."
        if fmt_raw == "omr":
            title_seg = "đề thi" if is_generic_title else f"đề **{raw_title}**"
            if str(last_out.get("url") or delta.get("downloadUrl") or "").strip():
                return f"Dạ em đã chuẩn bị **Phiếu tô trắc nghiệm OMR**{f' ({q_cnt} câu)' if q_cnt else ''} cho {title_seg} xong rồi ạ. Thầy/Cô bấm nút tải xuống ngay bên dưới nhé."
            return f"Dạ em đang mở Bước 4 Ngân hàng Đề để chuẩn bị xuất **Phiếu tô trắc nghiệm OMR** cho {title_seg} ạ."
        if str(last_out.get("url") or delta.get("downloadUrl") or "").strip():
            title_seg = "tệp đề thi" if is_generic_title else f"tệp đề thi **{raw_title}**"
            return f"Dạ em đã chuẩn bị {title_seg}{f' ({q_cnt} câu)' if q_cnt else ''} định dạng **{fmt}** xong rồi ạ. Thầy/Cô bấm nút tải xuống ngay bên dưới nhé."
        title_seg = "đề thi" if is_generic_title else f"đề **{raw_title}**"
        return f"Dạ em đang mở Bước 4 Ngân hàng Đề để chuẩn bị xuất {title_seg} (định dạng **{fmt}**) cho Thầy/Cô ạ."

    acc_or_pay = fast_account_or_payment_reply(cmd_id, last_tool, params, delta, last_out)
    if acc_or_pay:
        return acc_or_pay
    if cmd_id == "ui.openView" or last_tool == "ui.openView":
        act_t = str(params.get("actionType") or "").lower()
        if act_t == "toggle_particles":
            return f"Dạ em đã {'bật' if bool(params.get('enabled', True)) else 'tắt'} hiệu ứng hạt nền trên giao diện và đồng bộ cấu hình tài khoản ạ."
        if act_t in _UI_OPEN_MSGS:
            return _UI_OPEN_MSGS[act_t]
        scr_lbl = _human_label(params.get("targetScreen") or delta.get("targetScreen"), "màn hình yêu cầu")
        tgt_lbl = _human_label(params.get("intentSummary") or params.get("targetName"), "mục đã chọn")
        ui_msgs = {
            "navigate": f"Dạ em đã chuyển giao diện sang **{scr_lbl}** ạ.",
            "click": f"Dạ em đã thực hiện thao tác bấm trên **{tgt_lbl}** ạ.",
            "type": f"Dạ em đã điền nội dung vào **{tgt_lbl}** ạ.",
            "set_value": f"Dạ em đã cập nhật giá trị cho **{tgt_lbl}** ạ.",
            "select_item": f"Dạ em đã chọn mục **{tgt_lbl}** trên giao diện ạ.",
            "open_support_tab": "Dạ em đã mở Trung tâm Hỗ trợ tới mục Thầy/Cô yêu cầu ạ.",
            "wait_for": "Dạ em đã chờ giao diện hoàn tất cập nhật theo đúng tiến trình ạ.",
        }
        if act_t in ui_msgs:
            return ui_msgs[act_t]
    return fallback_fn(exec_res)
