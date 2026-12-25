# -*- coding: utf-8 -*-
"""
Quanta v3.0 — Zero-Token LLM Simulator (`llm_sim.py`):
- Chỉ thay thế phần sinh phản hồi của Gemini (LLM), giữ nguyên 100% luồng chạy thật của Quanta v3.0:
  Intent Routing, UnifiedStateSnapshot, PlanExecutor, Variable Binding ($s1.id),
  Pause/Resume Disambiguation (Postgres), Execute V3 Tools, UI Whitelist & Verifier.
- Chỉ kích hoạt khi env `QUANTA_ALLOW_SIM_LLM=true` VÀ request có header `X-Quanta-Sim-LLM: 1`.
"""

from __future__ import annotations

import json
import re
from types import SimpleNamespace
from typing import Any, Dict, List, Optional

from google.genai import types


def _make_text_response(text: str, prompt_tokens: int = 80, completion_tokens: int = 40) -> SimpleNamespace:
    part = SimpleNamespace(text=text, function_call=None)
    content = SimpleNamespace(parts=[part], role="model")
    candidate = SimpleNamespace(content=content)
    usage = SimpleNamespace(prompt_token_count=prompt_tokens, candidates_token_count=completion_tokens)
    return SimpleNamespace(candidates=[candidate], text=text, usage_metadata=usage)


def _make_fn_call_response(name: str, args: Dict[str, Any], prompt_tokens: int = 90) -> SimpleNamespace:
    part = types.Part.from_function_call(name=name, args=args)
    content = types.Content(role="model", parts=[part])
    candidate = SimpleNamespace(content=content)
    usage = SimpleNamespace(prompt_token_count=prompt_tokens, candidates_token_count=25)
    return SimpleNamespace(candidates=[candidate], text="", usage_metadata=usage)


def _extract_latest_fn_responses(contents: List[Any]) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    for c in reversed(contents or []):
        parts = (c.get("parts") if isinstance(c, dict) else getattr(c, "parts", None)) or []
        for p in parts:
            fr = p.get("function_response") if isinstance(p, dict) else getattr(p, "function_response", None)
            fr_name = fr.get("name") if isinstance(fr, dict) else getattr(fr, "name", None)
            if fr and fr_name:
                resp_obj = fr.get("response") if isinstance(fr, dict) else getattr(fr, "response", None)
                results.append({"name": str(fr_name), "response": resp_obj})
        if results:
            break
    return results


def _extract_latest_user_text(contents: List[Any], fallback: str = "") -> str:
    for c in reversed(contents or []):
        raw_role = c.get("role") if isinstance(c, dict) else getattr(c, "role", "")
        role = str(raw_role or "").lower()
        if role == "model":
            continue
        parts = (c.get("parts") if isinstance(c, dict) else getattr(c, "parts", None)) or []
        texts = []
        has_fn_resp = False
        for p in parts:
            if isinstance(p, str) and p:
                texts.append(p)
            elif isinstance(p, dict):
                if p.get("function_response"):
                    has_fn_resp = True
                if p.get("text"):
                    texts.append(str(p["text"]))
            else:
                if getattr(p, "function_response", None):
                    has_fn_resp = True
                if getattr(p, "text", None):
                    texts.append(str(p.text))
        if texts and not has_fn_resp:
            return "\n".join(texts).strip()
    return fallback


def _detect_screen_from_text(msg_l: str) -> Optional[str]:
    screen_rules = [
        ("pricing", r"(?:bảng\s*giá|nâng\s*cấp\s*gói|\bpricing\b|thanh\s*toán\s*gói|gói\s*pro)"),
        ("profile.modal", r"(?:hồ\s*sơ|avatar|ảnh\s*đại\s*diện|đổi\s*mật\s*khẩu|trang\s*cá\s*nhân|profile)"),
        ("analytics", r"(?:thống\s*kê|phân\s*tích|analytics|báo\s*cáo\s*tiến\s*độ)"),
        ("support", r"(?:hỗ\s*trợ|support|ticket|trung\s*tâm\s*hỗ\s*trợ)"),
        ("forum", r"(?:diễn\s*đàn|forum)"),
        ("qgroup", r"(?:q-?group|hội\s*nhóm|tin\s*nhắn|nhắn\s*tin|bạn\s*bè)"),
        ("bank", r"(?:ngân\s*hàng\s*đề|bước\s*4|đề\s*đã\s*lưu)"),
        ("review", r"(?:duyệt\s*đề|duyệt\s*câu|bước\s*3)"),
        ("generate", r"(?:sinh\s*đề|ma\s*trận\s*đề|bước\s*2)"),
        ("upload", r"(?:thư\s*viện|giáo\s*trình|bước\s*1|tài\s*liệu\s*học)"),
        ("dashboard", r"(?:trang\s*chủ|tổng\s*quan|dashboard|bàn\s*làm\s*việc)"),
    ]
    for scr, pat in screen_rules:
        if re.search(pat, msg_l):
            return scr
    return None


def _extract_target_name(message: str, patterns: List[str], default: str = "") -> str:
    for pat in patterns:
        m = re.search(pat, message, re.IGNORECASE)
        if m:
            cand = re.sub(r"[\"'`.,!?]+$", "", m.group(1)).strip()
            if cand:
                return cand[:80]
    return default


def simulate_casual_response(message: str) -> SimpleNamespace:
    msg_l = (message or "").lower()
    if "thơ" in msg_l:
        reply = (
            "Thầy/Cô ơi giữa trang giáo án hiền hòa,\n"
            "Tri thức gieo mầm hóa đóa hoa.\n"
            "Cần soạn đề hay, tra cứu sách,\n"
            "Quanta luôn sẵn sàng kề bên ạ!\n\n"
            '[[FOLLOWUPS: "📚 Xem giáo trình hiện có" | "⚡ Đề xuất ma trận đề thi"]]'
        )
    elif "tên gì" in msg_l or "là ai" in msg_l:
        reply = (
            "Dạ em là **Quanta v3.0** — Trợ lý Khảo thí & Học thuật thông minh của hệ thống QuizGen AI ạ. "
            "Em có thể hỗ trợ Thầy/Cô tra cứu giáo trình, tạo đề thi tự động 4 bước, duyệt đề, quản lý diễn đàn và kết nối Q-Group.\n\n"
            '[[FOLLOWUPS: "📚 Liệt kê giáo trình" | "⚡ Làm quy trình tạo đề 4 bước"]]'
        )
    elif "cảm ơn" in msg_l or "thank" in msg_l:
        reply = (
            "Dạ không có chi ạ! Rất vui được đồng hành cùng Thầy/Cô trên QuizGen AI.\n\n"
            '[[FOLLOWUPS: "📋 Mở Ngân hàng Đề" | "📚 Xem thư viện giáo trình"]]'
        )
    else:
        reply = (
            "Dạ em chào Thầy/Cô ạ! Chúc Thầy/Cô một ngày giảng dạy và nghiên cứu thật hiệu quả. "
            "Hôm nay Thầy/Cô muốn em hỗ trợ soạn đề thi hay tra cứu giáo trình nào không ạ?\n\n"
            '[[FOLLOWUPS: "📚 Liệt kê giáo trình hiện có" | "📋 Mở Ngân hàng Đề"]]'
        )
    return _make_text_response(reply, prompt_tokens=45, completion_tokens=55)


def simulate_react_readonly_step(message: str, contents: List[Any], system_instruction: str = "") -> SimpleNamespace:
    msg = (message or "").strip()
    msg_l = msg.lower()
    fn_resps = _extract_latest_fn_responses(contents)

    if not fn_resps:
        if any(k in msg_l for k in ("gói cước", "hạn mức", "quota", "còn bao nhiêu token", "tài khoản của tôi")):
            reply = (
                "Dạ thông tin hạn mức token hiện tại của Thầy/Cô được đồng bộ trực tiếp từ hệ thống thanh toán & cấu hình gói cước trên thanh trạng thái tài khoản.\n\n"
                '[[FOLLOWUPS: "💳 Mở Bảng giá & Gói cước" | "📊 Mở Thống kê sử dụng"]]'
            )
            return _make_text_response(reply, prompt_tokens=70, completion_tokens=45)

        if any(k in msg_l for k in ("đề thi", "ngân hàng đề", "đã lưu", "bao nhiêu đề")):
            return _make_fn_call_response("exam.list", {"limit": 10})
        if any(k in msg_l for k in ("bài viết", "diễn đàn", "forum", "thảo luận mới")):
            return _make_fn_call_response("forum.listPosts", {"limit": 5})
        if any(k in msg_l for k in ("q-group", "nhóm", "bạn bè", "đồng nghiệp", "liên hệ")):
            q = _extract_target_name(msg, [r"(?:tìm|của|nhóm|bạn)\s+([A-Za-zÀ-ỹ0-9_.\- ]{2,40})"])
            return _make_fn_call_response("qgroup.findContacts", {"query": q})
        if any(k in msg_l for k in ("tin tức", "thông tư", "bộ giáo dục", "web", "ngoài internet")):
            return _make_fn_call_response("web.search", {"query": msg[:120]})
        if any(k in msg_l for k in ("trang ", "nội dung trang", "đọc trang", "tìm trong giáo trình", "rag", "chương")):
            return _make_fn_call_response("doc.searchRag", {"query": msg[:120], "limit": 5})
        return _make_fn_call_response("doc.list", {"limit": 10})

    # Iteration 1+: synthesize grounded text from real tool response
    r0 = fn_resps[0]
    t_name = r0["name"]
    raw_res = r0.get("response") or {}
    payload = raw_res.get("result") if isinstance(raw_res, dict) and "result" in raw_res else raw_res
    ok = bool(payload.get("ok")) if isinstance(payload, dict) else True
    items = (payload.get("items") if isinstance(payload, dict) else None) or []
    err = str(payload.get("error") or "") if isinstance(payload, dict) else ""

    if not ok and err:
        return _make_text_response(
            f"Dạ em đã tra cứu qua `{t_name}` nhưng dữ liệu hiện chưa khả dụng ({err}). "
            "Thầy/Cô có thể kiểm tra lại quyền truy cập hoặc tải lên tài liệu mới trước ạ.\n\n"
            '[[FOLLOWUPS: "📚 Mở Thư viện Giáo trình" | "🎫 Gửi ticket hỗ trợ"]]',
            prompt_tokens=110,
            completion_tokens=45,
        )

    if items:
        preview_lines = []
        for idx, it in enumerate(items[:5], 1):
            if not isinstance(it, dict):
                continue
            label = it.get("title") or it.get("name") or it.get("content", "")[:60] or it.get("email") or it.get("id") or "Mục"
            extra = it.get("totalQuestions") or it.get("pageCount") or it.get("pageNumber") or ""
            suffix = f" ({extra})" if extra else ""
            preview_lines.append(f"{idx}. **{label}**{suffix}")
        listing = "\n".join(preview_lines) if preview_lines else f"Có {len(items)} kết quả phù hợp."
        reply = (
            f"Dạ em đã tra cứu dữ liệu thực tế cho yêu cầu của Thầy/Cô (tổng **{len(items)}** mục):\n{listing}\n\n"
            '[[FOLLOWUPS: "⚡ Sinh đề từ giáo trình này" | "📋 Mở Ngân hàng Đề"]]'
        )
    else:
        reply = (
            f"Dạ em đã kiểm tra dữ liệu thực tế (`{t_name}`), hiện chưa ghi nhận mục nào khớp điều kiện của Thầy/Cô trong tài khoản.\n\n"
            '[[FOLLOWUPS: "📚 Tải giáo trình mới" | "🌐 Tra cứu thêm trên Web"]]'
        )
    return _make_text_response(reply, prompt_tokens=120, completion_tokens=65)


def simulate_planner_response(
    message: str,
    snapshot: Optional[Dict[str, Any]] = None,
    sim_plan: Optional[Dict[str, Any]] = None,
) -> SimpleNamespace:
    """Phase 1 Simulated Gemini JSON Planner: sinh JSON chuẩn cho PlanExecutor / FlowTemplates."""
    if isinstance(sim_plan, dict) and sim_plan.get("mode"):
        return _make_text_response(json.dumps(sim_plan, ensure_ascii=False), prompt_tokens=1, completion_tokens=1)
    msg = (message or "").strip()
    msg_l = msg.lower()
    snap = snapshot if isinstance(snapshot, dict) else {}
    cur_screen = str(snap.get("currentScreen") or "dashboard")
    active_book_id = str(snap.get("activeBookId") or "")
    docs = snap.get("availableDocuments") or []
    first_doc_id = str(active_book_id or (docs[0].get("id") if docs and isinstance(docs[0], dict) else "") or "")
    exams = snap.get("recentExams") or []
    first_exam_id = str((exams[0].get("id") if exams and isinstance(exams[0], dict) else "") or "")

    plan_obj: Dict[str, Any]

    # 1) Full 4-step exam flow
    if any(k in msg_l for k in ("4 bước", "bốn bước", "full 4", "quy trình đầy đủ", "từ đầu đến cuối")):
        count_m = re.search(r"(\d{1,3})\s*câu", msg_l)
        q_count = max(5, min(60, int(count_m.group(1)))) if count_m else 10
        fmt = "pdf" if "pdf" in msg_l else ("qti" if "qti" in msg_l else "docx")
        gen_args: Dict[str, Any] = {
            "questionCount": q_count,
            "mode": "ui_workflow",
        }
        if first_doc_id:
            gen_args["bookId"] = first_doc_id
        plan_obj = {
            "mode": "plan",
            "steps": [
                {"id": "s1", "tool": "exam.generate", "args": gen_args},
                {
                    "id": "s2",
                    "tool": "exam.export",
                    "args": {
                        "format": fmt,
                        "viaUi": True,
                        "useWorkspace": True,
                        "examTitle": _extract_target_name(msg, [r"(?:chủ đề|môn|bài)\s+([A-Za-zÀ-ỹ0-9_.\- ]{3,50})"], "Đề kiểm tra tổng hợp"),
                    },
                },
            ],
        }

    # 2) Toggle UI particles / open profile / pricing / support tab
    elif any(k in msg_l for k in ("hiệu ứng hạt", "hạt nền", "particle", "tuyết rơi", "hiệu ứng nền")):
        want_on = not any(k in msg_l for k in ("tắt", "ẩn", "dừng"))
        plan_obj = {
            "mode": "plan",
            "steps": [{
                "id": "s1",
                "tool": "ui.openView",
                "args": {
                    "targetScreen": cur_screen,
                    "actionType": "toggle_particles",
                    "enabled": want_on,
                },
            }],
        }
    elif any(k in msg_l for k in ("tab bảo mật", "đổi mật khẩu", "bảo mật trong hồ sơ")):
        plan_obj = {
            "mode": "plan",
            "steps": [{
                "id": "s1",
                "tool": "ui.openView",
                "args": {
                    "targetScreen": "profile.modal",
                    "actionType": "open_profile",
                    "tab": "security",
                },
            }],
        }

    # 3) Support ticket preparation (always autoSubmit=false)
    elif any(k in msg_l for k in ("ticket", "báo lỗi", "khiếu nại", "soạn phiếu hỗ trợ", "tạo phiếu hỗ trợ", "liên hệ hỗ trợ")):
        category = "BILLING" if any(k in msg_l for k in ("thanh toán", "nạp", "tiền", "gói", "vietqr")) else "TECHNICAL"
        priority = "HIGH" if any(k in msg_l for k in ("khẩn", "gấp", "nghiêm trọng", "lỗi nặng")) else "MEDIUM"
        plan_obj = {
            "mode": "plan",
            "steps": [{
                "id": "s1",
                "tool": "support.prepareTicket",
                "args": {
                    "title": f"Yêu cầu hỗ trợ: {msg[:60]}",
                    "description": msg[:400],
                    "category": category,
                    "priority": priority,
                },
            }],
        }

    # 4) Q-Group mute/pin preference (with real disambiguation lookup!)
    elif any(k in msg_l for k in ("tắt thông báo", "bật thông báo", "mute", "im lặng", "ghim hội thoại", "ghim nhóm", "bỏ ghim")):
        target = _extract_target_name(
            msg,
            [
                r"(?:của|nhóm|với|trò chuyện với)\s+([A-Za-zÀ-ỹ0-9_.\- ]{2,40})",
                r"thông báo\s+([A-Za-zÀ-ỹ0-9_.\- ]{2,40})",
                r"hội\s*thoại\s+([A-Za-zÀ-ỹ0-9_.\- ]{2,40})",
            ],
            "Tân",
        )
        if any(k in msg_l for k in ("tắt thông báo", "bật thông báo", "mute", "unmute", "im lặng")):
            want_mute = not any(k in msg_l for k in ("bật thông báo", "unmute"))
            plan_obj = {
                "mode": "plan",
                "steps": [
                    {"id": "s1", "tool": "qgroup.findContacts", "args": {"query": target}},
                    {"id": "s2", "tool": "qgroup.setMute", "args": {"targetId": "$s1.id", "targetName": "$s1.name", "muted": want_mute}},
                ],
            }
        else:
            want_pin = not any(k in msg_l for k in ("bỏ ghim", "unpin"))
            plan_obj = {
                "mode": "plan",
                "steps": [
                    {"id": "s1", "tool": "qgroup.findContacts", "args": {"query": target}},
                    {
                        "id": "s2",
                        "tool": "ui.openView",
                        "args": {
                            "targetScreen": "qgroup",
                            "command": {
                                "commandId": "qgroup.setPreference",
                                "args": {"groupId": "$s1.id", "partnerName": "$s1.name", "pinned": want_pin},
                            },
                        },
                    },
                ],
            }

    # 5) Q-Group send message / friend / create group
    elif any(k in msg_l for k in ("nhắn tin", "gửi tin nhắn", "nhắn cho", "nhắn giúp", "chat với")):
        target = _extract_target_name(msg, [r"(?:cho|tới|nhóm|với)\s+([A-Za-zÀ-ỹ0-9_.\-]{2,30})"], "Minh")
        body = _extract_target_name(msg, [r"(?:nội dung|rằng|là|:)\s*(.+)$"], msg[:140])
        plan_obj = {
            "mode": "plan",
            "steps": [
                {"id": "s1", "tool": "qgroup.findContacts", "args": {"query": target}},
                {"id": "s2", "tool": "qgroup.sendMessage", "args": {"groupId": "$s1.id", "content": body}},
            ],
        }
    elif any(k in msg_l for k in ("tạo nhóm", "kết bạn", "gửi lời mời", "chấp nhận kết bạn")):
        action = "create_group" if "tạo nhóm" in msg_l else ("accept_friend" if "chấp nhận" in msg_l else "send_friend_request")
        target = _extract_target_name(msg, [r"(?:tên|với|cho)\s+([A-Za-zÀ-ỹ0-9_.\- ]{2,40})"], "Nhóm Học Tập")
        plan_obj = {
            "mode": "plan",
            "steps": [{
                "id": "s1",
                "tool": "ui.openView",
                "args": {
                    "targetScreen": "qgroup",
                    "command": {
                        "commandId": "qgroup.membership",
                        "args": {"action": action, "targetName": target, "groupName": target},
                    },
                },
            }],
        }

    # 6) Forum actions
    elif any(k in msg_l for k in ("xóa bình luận", "xoá bình luận")):
        plan_obj = {
            "mode": "plan",
            "steps": [
                {"id": "s1", "tool": "forum.listPosts", "args": {"query": "", "limit": 10}, "disambiguate": True, "entityType": "forum_post"},
                {"id": "s2", "tool": "forum.managePost", "args": {"operation": "delete_comment", "postId": "$s1.items[0].id", "content": msg}},
            ],
        }
    elif any(k in msg_l for k in ("đăng bài", "tạo bài viết", "bình luận", "thích bài", "sửa bài", "xóa bài")) and (
        "diễn đàn" in msg_l or "forum" in msg_l or "bài" in msg_l
    ):
        if any(k in msg_l for k in ("đăng bài", "tạo bài")):
            plan_obj = {
                "mode": "plan",
                "steps": [{
                    "id": "s1",
                    "tool": "forum.managePost",
                    "args": {"action": "create", "title": msg[:70], "content": msg},
                }],
            }
        else:
            f_act = "comment" if "bình luận" in msg_l else ("like" if "thích" in msg_l else "delete")
            ref_expr = "$s1.items[0].id" if any(k in msg_l for k in ("đầu tiên", "mới nhất")) else "$s1.id"
            plan_obj = {
                "mode": "plan",
                "steps": [
                    {"id": "s1", "tool": "forum.listPosts", "args": {"limit": 5}},
                    {"id": "s2", "tool": "forum.managePost", "args": {"action": f_act, "postId": ref_expr, "comment": msg[:120]}},
                ],
            }

    # 7) Export Word/PDF/QTI
    elif any(k in msg_l for k in ("xuất word", "xuất docx", "xuất pdf", "xuất qti", "tải đề thi", "export")):
        fmt = "pdf" if "pdf" in msg_l else ("qti" if "qti" in msg_l else "docx")
        if first_exam_id:
            plan_obj = {
                "mode": "plan",
                "steps": [{"id": "s1", "tool": "exam.export", "args": {"examId": first_exam_id, "format": fmt}}],
            }
        else:
            plan_obj = {
                "mode": "plan",
                "steps": [
                    {"id": "s1", "tool": "exam.list", "args": {"limit": 5}},
                    {"id": "s2", "tool": "exam.export", "args": {"examId": "$s1.items[0].id", "format": fmt}},
                ],
            }

    # 8) Pure screen navigation BEFORE exam.generate/review so "Mở màn hình Sinh đề Bước 2" just navigates!
    elif _detect_screen_from_text(msg_l) and re.search(
        r"^(?:hãy\s+|vui\s*lòng\s+)?(?:mở|chuyển\s*(?:sang|tới|đến|qua|vào)|đi\s*(?:tới|đến|vào)|vào)\b",
        msg_l,
    ) and not re.search(r"\d+\s*câu|duyệt\s*(?:hết|tất\s*cả)", msg_l):
        target_screen = _detect_screen_from_text(msg_l)
        extra_act = "open_pricing" if target_screen == "pricing" and any(k in msg_l for k in ("nâng cấp", "pro")) else "navigate"
        plan_obj = {
            "mode": "plan",
            "steps": [{"id": "s1", "tool": "ui.openView", "args": {"targetScreen": target_screen, "actionType": extra_act}}],
        }

    # 9) Generate exam directly
    elif any(k in msg_l for k in ("sinh đề", "tạo đề", "làm đề", "soạn đề")):
        count_m = re.search(r"(\d{1,3})\s*câu", msg_l)
        q_count = max(5, min(60, int(count_m.group(1)))) if count_m else 10
        if first_doc_id:
            plan_obj = {
                "mode": "plan",
                "steps": [{
                    "id": "s1",
                    "tool": "exam.generate",
                    "args": {"documentId": first_doc_id, "questionCount": q_count, "examTitle": msg[:60]},
                }],
            }
        else:
            plan_obj = {
                "mode": "plan",
                "steps": [
                    {"id": "s1", "tool": "doc.list", "args": {"limit": 5}},
                    {"id": "s2", "tool": "exam.generate", "args": {"documentId": "$s1.id", "questionCount": q_count, "examTitle": msg[:60]}},
                ],
            }

    # 10) Review exam
    elif any(k in msg_l for k in ("duyệt đề", "duyệt tất cả", "chốt đề", "kiểm duyệt câu hỏi")):
        plan_obj = {
            "mode": "plan",
            "steps": [{
                "id": "s1",
                "tool": "exam.reviewAction",
                "args": {"action": "approve_all"},
            }],
        }

    # 11) Pure read-only fallback vs general screen fallback
    else:
        if any(k in msg_l for k in ("danh sách bài viết", "những quyển", "những tài liệu nào", "nội dung trang", "bao nhiêu")):
            plan_obj = {"mode": "react_readonly", "reason": "Câu hỏi tra cứu danh sách/nội dung"}
        else:
            target_screen = _detect_screen_from_text(msg_l)
            if target_screen:
                plan_obj = {
                    "mode": "plan",
                    "steps": [{"id": "s1", "tool": "ui.openView", "args": {"targetScreen": target_screen}}],
                }
            else:
                plan_obj = {"mode": "react_readonly", "reason": "Không phải lệnh thao tác UI/DB trực tiếp"}

    return _make_text_response(json.dumps(plan_obj, ensure_ascii=False), prompt_tokens=160, completion_tokens=65)


def simulate_phase3_reply(exec_res: Any) -> str:
    """Phase 3 Grounded Narrator (Zero Gemini Token) bám sát 100% ExecutionResult thật."""
    steps = list(getattr(exec_res, "stepsExecuted", None) or [])
    actions = list(getattr(exec_res, "actions", None) or [])
    step_outputs = getattr(exec_res, "stepOutputs", None) or {}
    flow_id = getattr(exec_res, "flowId", None)

    parts: List[str] = []
    if flow_id == "exam.full_4_steps":
        parts.append("Dạ em đã hoàn tất điều phối quy trình **Tạo đề thi 4 bước** trên dữ liệu thực tế cho Thầy/Cô:")
    else:
        parts.append("Dạ em đã thực hiện xong yêu cầu của Thầy/Cô theo đúng dữ liệu hệ thống:")

    for s in steps:
        sid = str(s.get("id") or "")
        tool = str(s.get("tool") or "")
        out = step_outputs.get(sid) or {}
        if not s.get("ok"):
            continue
        if tool == "ui.openView":
            cmd_id = ""
            for a in actions:
                pl = ((a.get("data") or {}).get("payload") or {}) if isinstance(a, dict) else {}
                if pl.get("commandId"):
                    cmd_id = str(pl["commandId"])
                    break
            target_screen = ""
            for a in actions:
                if isinstance(a, dict) and (a.get("data") or {}).get("targetScreen"):
                    target_screen = str((a.get("data") or {})["targetScreen"])
                    break
            if cmd_id:
                parts.append(f"- Đã kích hoạt thao tác giao diện tại **{target_screen or 'màn hình đích'}**.")
            else:
                parts.append(f"- Đã mở trực tiếp màn hình **{target_screen or 'đích'}** cho Thầy/Cô.")
        elif tool == "support.prepareTicket":
            parts.append("- Đã soạn sẵn nội dung phiếu hỗ trợ trên biểu mẫu; Thầy/Cô vui lòng kiểm tra lại và **bấm Gửi Ticket** để xác nhận.")
        elif tool == "exam.exportDocx":
            d_url = str(out.get("url") or "")
            if d_url:
                parts.append(f"- Đã xuất đề thi thành công ([Tải tệp tại đây]({d_url})).")
            else:
                parts.append("- Đã kích hoạt lệnh xuất đề thi tại Ngân hàng Đề.")
        elif out.get("id"):
            parts.append(f"- Đã xử lý bước `{tool}` với mã bản ghi `{out['id']}`.")
        else:
            cnt = len(out.get("items") or []) if isinstance(out.get("items"), list) else 0
            if cnt:
                parts.append(f"- Đã truy xuất **{cnt}** mục dữ liệu thực tế.")

    if len(parts) == 1:
        parts.append("- Thao tác đã được ghi nhận và cập nhật trạng thái tức thì.")

    return "\n".join(parts) + '\n\n[[FOLLOWUPS: "📋 Mở Ngân hàng Đề" | "📚 Xem giáo trình hiện có"]]'
