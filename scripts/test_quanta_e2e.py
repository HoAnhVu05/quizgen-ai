# -*- coding: utf-8 -*-
"""
Quanta Copilot E2E & Edge-Case Test Suite:
1. Persistent Chat Media (Fix #3): lưu ảnh base64 -> file trên disk + URL phục vụ HTTP 200.
2. Direct Word (.docx) Export (Fix #5): tạo & tải file Word chuẩn A4 từ câu hỏi chat.
3. Safe Action Gating (Fix #4): chặn auto-submit / auto-execute khi câu hỏi thăm dò hoặc thiếu chi tiết.
4. 17 Native Tools + Shared Textbook Grounding + Self-Correction khi tool lỗi/thiếu ID.
5. Agentic ReAct Loop (Casual Chat 1-turn & Multi-step Tool Calling SSE Streaming).
"""

import asyncio
import base64
import io
import os
import sys
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
AI_SVC_DIR = os.path.join(ROOT_DIR, "services", "ai-service")
if AI_SVC_DIR not in sys.path:
    sys.path.insert(0, AI_SVC_DIR)

from fastapi.testclient import TestClient
from src.main import app
from src.copilot_media import CHAT_EXPORTS_DIR, CHAT_UPLOADS_DIR, build_questions_docx_bytes, extract_questions_from_chat_text, persist_chat_attachments
from src.copilot_tools import ACTION_TOOLS, READ_TOOLS, get_copilot_tool_declarations
from src.copilot_tool_executor import apply_safe_action_gating, execute_copilot_tool
from src.copilot_agent import run_copilot_agent, run_copilot_agent_stream, verify_and_sanitize_reply


# 1x1 transparent PNG
SAMPLE_PNG_B64 = (
    "data:image/png;base64,"
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)

SAMPLE_QUESTIONS = [
    {
        "question": "Trong thuật toán Dijkstra, độ phức tạp thời gian với Binary Heap là bao nhiêu?",
        "options": [
            {"id": "A", "label": "A", "text": "$O((V + E) \\log V)$"},
            {"id": "B", "label": "B", "text": "$O(V^3)$"},
            {"id": "C", "label": "C", "text": "$O(V)$"},
            {"id": "D", "label": "D", "text": "$O(1)$"},
        ],
        "correctAnswerId": "A",
        "explanation": "Dùng min-heap cho phép cập nhật và trích xuất đỉnh nhỏ nhất trong $O(\\log V)$.",
        "bloomLevel": "Thông hiểu",
    }
]


class TestQuantaCopilotE2E(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_01_persistent_chat_media_and_serve(self):
        """Fix #3: Lưu ảnh base64 xuống chat_uploads/ và phục vụ qua /api/v1/ai/chat/uploads/{filename}."""
        atts = [{"id": "att-1", "name": "diagram.png", "mimeType": "image/png", "size": 68, "data": SAMPLE_PNG_B64}]
        persisted = persist_chat_attachments(atts)
        self.assertIsNotNone(persisted)
        self.assertEqual(len(persisted), 1)
        item = persisted[0]
        self.assertNotIn("data", item, "Base64 khổng lồ phải được loại bỏ khỏi DB record")
        self.assertTrue(item["url"].startswith("/api/v1/ai/chat/uploads/"))

        filename = item["url"].split("/")[-1]
        disk_path = os.path.join(CHAT_UPLOADS_DIR, filename)
        self.assertTrue(os.path.isfile(disk_path))

        # Test HTTP GET trên cả /chat/uploads/... và /ai/chat/uploads/...
        resp = self.client.get(f"/ai/chat/uploads/{filename}")
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(len(resp.content) > 0)

        # Path traversal guard
        resp_404 = self.client.get("/ai/chat/uploads/nonexistent_file_xyz.png")
        self.assertEqual(resp_404.status_code, 404)

        # Cleanup test file
        if os.path.exists(disk_path):
            os.remove(disk_path)

    def test_02_direct_word_docx_export_endpoint(self):
        """Fix #5: Xuất file .docx chuẩn A4 trực tiếp từ endpoint /ai/chat/export-docx."""
        resp = self.client.post(
            "/ai/chat/export-docx",
            json={"title": "Đề Kiểm Tra CTDL", "questions": SAMPLE_QUESTIONS},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn("wordprocessingml.document", resp.headers.get("content-type", ""))
        self.assertTrue(resp.content.startswith(b"PK\x03\x04"), "Phải là file DOCX/ZIP hợp lệ")

        # Kiểm tra nội dung đọc lại bằng python-docx
        from docx import Document
        doc = Document(io.BytesIO(resp.content))
        full_text = "\n".join(p.text for p in doc.paragraphs)
        self.assertIn("Dijkstra", full_text)
        self.assertIn("ĐÁP ÁN", full_text)

        # Edge case: danh sách câu hỏi rỗng -> 400
        bad_resp = self.client.post("/ai/chat/export-docx", json={"title": "Empty", "questions": []})
        self.assertEqual(bad_resp.status_code, 400)

    def test_03_safe_action_gating(self):
        """Fix #4: Chặn autoSubmit/autoExecute khi câu hỏi thăm dò hoặc thiếu chi tiết."""
        # 1. Thăm dò hỗ trợ -> không được autoSubmit
        g1 = apply_safe_action_gating(
            "support_ticket",
            {"title": "Hỏi về ticket", "description": "Mô tả đủ dài hơn hai mươi ký tự để test", "autoSubmit": True},
            "Làm sao để gửi ticket hỗ trợ khi bị lỗi thanh toán?",
        )
        self.assertFalse(g1["autoSubmit"])

        # 2. Mô tả quá ngắn -> không được autoSubmit
        g2 = apply_safe_action_gating(
            "support_ticket",
            {"title": "Lỗi", "description": "Bị lỗi", "autoSubmit": True},
            "Gửi ngay",
        )
        self.assertFalse(g2["autoSubmit"])

        # 3. Lệnh rõ ràng + mô tả đầy đủ -> cho phép autoSubmit
        g3 = apply_safe_action_gating(
            "support_ticket",
            {"title": "Lỗi thanh toán", "description": "Đã chuyển khoản 199k mã GD TX9988 nhưng chưa lên Pro", "autoSubmit": True},
            "Gửi ngay ticket lỗi thanh toán mã GD TX9988 giúp tôi",
        )
        self.assertTrue(g3["autoSubmit"])

        # 4. Thăm dò import_exam -> chặn autoExecute
        g4 = apply_safe_action_gating(
            "import_exam",
            {"title": "Đề mẫu", "questions": SAMPLE_QUESTIONS, "autoExecute": True},
            "Tôi có thể đưa vào bước 4 để in đề được không?",
        )
        self.assertFalse(g4["autoExecute"])

        # 5. Thăm dò patch_question -> chặn autoExecute
        g5 = apply_safe_action_gating(
            "patch_question",
            {"questionId": "q1", "diffSummary": "Sửa đáp án", "autoExecute": True},
            "Nên sửa câu này như thế nào cho khó hơn?",
        )
        self.assertFalse(g5["autoExecute"])

    def test_04_tool_declarations_and_executor_self_correction(self):
        """Kiểm tra đủ 17 tools, Shared Textbook Grounding và Self-Correction khi thiếu tham số."""
        tool_obj = get_copilot_tool_declarations()
        declared_names = {fd.name for fd in tool_obj.function_declarations}
        self.assertGreaterEqual(len(declared_names), 17)
        for expected in READ_TOOLS | ACTION_TOOLS:
            self.assertIn(expected, declared_names)

        async def _run_tools():
            # Shared textbook grounding via list_documents
            docs_out = await execute_copilot_tool("list_documents", {"include_shared": True}, {"userId": "guest-copilot"}, "Xem kho sách")
            self.assertIn("documents", docs_out["result"])

            # Self-correction: thiếu document_id -> trả về error + hint, không crash
            err_out = await execute_copilot_tool("get_document_chapters", {}, {}, "Xem chương")
            self.assertIn("error", err_out["result"])
            self.assertIn("hint", err_out["result"])

            # Self-correction: ID không tồn tại
            not_found = await execute_copilot_tool("get_document_status", {"document_id": "non-existent-doc-999"}, {}, "Kiểm tra")
            self.assertIn("error", not_found["result"])

            # Read tools khác
            qb = await execute_copilot_tool("search_question_bank", {"limit": 3}, {}, "Tìm câu hỏi")
            self.assertIn("questions", qb["result"])

            exams = await execute_copilot_tool("list_saved_exams", {"limit": 3}, {}, "Xem đề thi")
            self.assertIn("exams", exams["result"])

            plan = await execute_copilot_tool("get_user_plan_and_quota", {}, {"userEmail": "test@quizgen.ai"}, "Xem gói cước")
            self.assertIn("user", plan["result"])

            # Action tool: export_questions_docx
            exp = await execute_copilot_tool("export_questions_docx", {"title": "Test Export", "questions": SAMPLE_QUESTIONS}, {}, "Xuất Word")
            self.assertIsNotNone(exp["action"])
            self.assertEqual(exp["action"]["type"], "export_docx")
            dl_url = exp["action"]["data"]["downloadUrl"]
            dl_name = dl_url.split("/")[-1]
            dl_resp = self.client.get(f"/ai/chat/exports/{dl_name}")
            self.assertEqual(dl_resp.status_code, 200)

        asyncio.run(_run_tools())

    def test_05_agentic_react_loop_casual_and_multistep(self):
        """Kiểm tra ReAct loop: Casual chat 1-turn nhanh & Multi-step tool calling + SSE streaming."""
        fake_gen = SimpleNamespace(
            model=True,
            model_name="gemini-2.5-flash",
            api_keys=["fake-key"],
            _init_model=lambda: None,
            _get_active_key=lambda: "fake-key",
            _rotate_key=lambda: "fake-key",
            _build_gemini_contents=lambda msg, hist=None, atts=None: [{"role": "user", "parts": [msg]}],
            _extract_and_validate_actions=lambda txt: (txt, []),
        )

        # Case A: Casual chat (1 turn, 0 tool calls)
        casual_resp = SimpleNamespace(
            candidates=[SimpleNamespace(content=SimpleNamespace(parts=[SimpleNamespace(text="Chào Thầy/Cô! Em là Quanta, sẵn sàng hỗ trợ ạ.", function_call=None)]))]
        )
        with patch("src.copilot_agent._generate_step_with_fallback", return_value=casual_resp):
            t0 = time.perf_counter()
            res = asyncio.run(run_copilot_agent(fake_gen, "Chào bạn!", context={"currentScreen": "dashboard"}))
            elapsed = time.perf_counter() - t0
            self.assertIn("Quanta", res["reply"])
            self.assertEqual(res["actions"], [])
            self.assertLess(elapsed, 2.0)

        # Case B: Multi-step ReAct (Step 1: call list_documents -> Step 2: grounded answer)
        fc_part = SimpleNamespace(function_call=SimpleNamespace(name="list_documents", args={"include_shared": True}), text=None)
        step1_resp = SimpleNamespace(candidates=[SimpleNamespace(content=SimpleNamespace(parts=[fc_part]))])
        step2_resp = SimpleNamespace(
            candidates=[SimpleNamespace(content=SimpleNamespace(parts=[SimpleNamespace(text="Hệ thống hiện có các giáo trình đã đồng bộ.", function_call=None)]))]
        )
        with patch("src.copilot_agent._generate_step_with_fallback", side_effect=[step1_resp, step2_resp]):
            events = []

            async def _collect():
                async for ev in run_copilot_agent_stream(fake_gen, "Hệ thống có những giáo trình nào?", context={"currentScreen": "upload"}):
                    events.append(ev)

            asyncio.run(_collect())
            types = [e["type"] for e in events]
            self.assertIn("status", types)
            self.assertIn("chunk", types)
            self.assertEqual(types[-1], "done")
            tool_events = [e for e in events if e.get("status") == "tool_call"]
            self.assertEqual(len(tool_events), 1)
            self.assertEqual(tool_events[0]["tool"], "list_documents")

    def test_06_max_agent_steps_synthesis(self):
        """Khi chạm MAX_AGENT_STEPS mà bước cuối vẫn là tool_call, phải gọi thêm lượt tổng hợp tools=None."""
        fake_gen = SimpleNamespace(
            model=True,
            model_name="gemini-2.5-flash",
            api_keys=["fake-key"],
            _init_model=lambda: None,
            _get_active_key=lambda: "fake-key",
            _rotate_key=lambda: "fake-key",
            _build_gemini_contents=lambda msg, hist=None, atts=None: [{"role": "user", "parts": [msg]}],
            _extract_and_validate_actions=lambda txt: (txt, []),
        )
        fc_part = SimpleNamespace(function_call=SimpleNamespace(name="list_documents", args={"include_shared": True}), text=None)
        tool_resp = SimpleNamespace(candidates=[SimpleNamespace(content=SimpleNamespace(parts=[fc_part]))])
        synth_resp = SimpleNamespace(
            candidates=[SimpleNamespace(content=SimpleNamespace(parts=[SimpleNamespace(text="Tổng hợp cuối cùng từ dữ liệu tool.", function_call=None)]))]
        )
        # N lượt trả về tool_call (bằng MAX_AGENT_STEPS) + 1 lần tổng hợp cuối cùng với tools=None
        from src.copilot_agent import MAX_AGENT_STEPS

        with patch("src.copilot_agent._generate_step_with_fallback", side_effect=[tool_resp] * MAX_AGENT_STEPS + [synth_resp]) as mock_gen:
            res = asyncio.run(run_copilot_agent(fake_gen, "Kiểm tra nhiều bước", context={"currentScreen": "upload"}))
            self.assertEqual(mock_gen.call_count, MAX_AGENT_STEPS + 1)
            self.assertIsNone(mock_gen.call_args_list[-1].args[3])
            self.assertIn("Tổng hợp cuối cùng", res["reply"])

    def test_07_guest_isolation_and_chat_history_media_roundtrip(self):
        """Guest không được match nhầm user_email rỗng; /ai/chat + /ai/chat/history lưu url bền vững."""
        async def _check_guest():
            t_res = await execute_copilot_tool("get_my_support_tickets", {}, {"userId": "guest-copilot"}, "Xem ticket")
            self.assertEqual(t_res["result"]["count"], 0)
            p_res = await execute_copilot_tool("get_user_plan_and_quota", {}, {"userId": "guest-copilot"}, "Xem gói")
            self.assertIsNone(p_res["result"]["user"])

        asyncio.run(_check_guest())

        test_uid = f"e2e-media-{int(time.time() * 1000)}"
        try:
            with patch("src.main.generator.chat_with_copilot", return_value={"reply": "Đã nhận ảnh.", "actions": [], "suggestedActions": [], "ragSources": []}):
                chat_resp = self.client.post(
                    "/ai/chat",
                    json={
                        "message": "Xem giúp ảnh này",
                        "context": {"userId": test_uid, "currentScreen": "dashboard"},
                        "attachments": [{"id": "a1", "name": "test.png", "mimeType": "image/png", "size": 68, "data": SAMPLE_PNG_B64}],
                    },
                )
                self.assertEqual(chat_resp.status_code, 200)

            hist_resp = self.client.get("/ai/chat/history", headers={"X-User-Email": test_uid})
            # _resolve_chat_user_id ưu tiên X-User-Email lowercase
            self.assertEqual(hist_resp.status_code, 200)
            msgs = hist_resp.json().get("messages", [])
            self.assertGreaterEqual(len(msgs), 2)
            usr_atts = msgs[0].get("attachments") or []
            self.assertEqual(len(usr_atts), 1)
            self.assertTrue(usr_atts[0].get("url", "").startswith("/api/v1/ai/chat/uploads/"))
            self.assertNotIn("data", usr_atts[0])

            fname = usr_atts[0]["url"].split("/")[-1]
            disk_file = os.path.join(CHAT_UPLOADS_DIR, fname)
            if os.path.exists(disk_file):
                os.remove(disk_file)
        finally:
            self.client.delete("/ai/chat/history", headers={"X-User-Email": test_uid})

    def test_08_protobuf_composite_export_docx(self):
        """Giả lập MapComposite/RepeatedComposite từ Gemini SDK khi gọi export_questions_docx."""
        class FakeRepeated:
            def __init__(self, items):
                self._items = items
            def __iter__(self):
                return iter(self._items)

        class FakeMap:
            def __init__(self, data):
                self._data = data
            def items(self):
                return self._data.items()

        proto_args = FakeMap({
            "title": "Đề Đạo Hàm Proto Test",
            "questions": FakeRepeated([
                FakeMap({
                    "question": "Đạo hàm của $f(x) = x^2$ là?",
                    "options": FakeRepeated([
                        FakeMap({"id": "A", "text": "$2x$"}),
                        FakeMap({"id": "B", "text": "$x$"}),
                    ]),
                    "correctAnswerId": "A",
                    "explanation": "Áp dụng công thức $(x^n)' = n x^{n-1}$.",
                    "bloomLevel": "Nhận biết",
                })
            ]),
        })
        fake_gen = SimpleNamespace(
            model=True,
            model_name="gemini-2.5-flash",
            api_keys=["fake-key"],
            _init_model=lambda: None,
            _get_active_key=lambda: "fake-key",
            _rotate_key=lambda: "fake-key",
            _build_gemini_contents=lambda msg, hist=None, atts=None: [{"role": "user", "parts": [msg]}],
            _extract_and_validate_actions=lambda txt: (txt, []),
        )
        fc_part = SimpleNamespace(function_call=SimpleNamespace(name="export_questions_docx", args=proto_args), text=None)
        step1 = SimpleNamespace(candidates=[SimpleNamespace(content=SimpleNamespace(parts=[fc_part]))])
        step2 = SimpleNamespace(candidates=[SimpleNamespace(content=SimpleNamespace(parts=[SimpleNamespace(text="Đã xuất file Word sẵn sàng tải về.", function_call=None)]))])

        with patch("src.copilot_agent._generate_step_with_fallback", side_effect=[step1, step2]):
            import json
            res = asyncio.run(run_copilot_agent(fake_gen, "Xuất file Word giúp anh", context={"currentScreen": "dashboard"}))
            self.assertEqual(len(res["actions"]), 1)
            self.assertEqual(res["actions"][0]["type"], "export_docx")
            # Đảm bảo JSON serializable hoàn toàn (không còn FakeMap/FakeRepeated)
            serialized = json.dumps(res, ensure_ascii=False)
            self.assertIn("export_docx", serialized)
            dl_url = res["actions"][0]["data"]["downloadUrl"]
            dl_name = dl_url.split("/")[-1]
            dl_resp = self.client.get(f"/ai/chat/exports/{dl_name}")
            self.assertEqual(dl_resp.status_code, 200)

    def test_09_deterministic_verifier_blocks_hallucinations(self):
        """Trụ cột 4: Verifier chặn họng ảo giác xuất file Word khi không có file thật và cắt bỏ hứa hẹn gửi email."""
        from src.copilot_agent import verify_and_sanitize_reply

        # Case 1: AI bảo 'Đã xuất xong ra file Word bấm vào link tải' nhưng actions rỗng
        hallucinated_docx = "Dạ Quanta đã xuất xong ra file Word rồi ạ. Thầy/Cô bấm vào link bên dưới để tải nhé!"
        sanitized = verify_and_sanitize_reply(hallucinated_docx, [], "Xuất Word giúp anh")
        self.assertNotIn("bấm vào link", sanitized)
        self.assertIn("chưa tạo được file Word", sanitized)

        # Case 2: Khi CÓ action export_docx thật, Verifier giữ nguyên không can thiệp sai
        real_docx_action = [{"type": "export_docx", "data": {"downloadUrl": "/api/v1/ai/chat/exports/test.docx"}}]
        valid_msg = "Dạ Quanta đã xuất xong ra file Word rồi ạ. Thầy/Cô bấm vào thẻ bên dưới để tải về nhé!"
        kept = verify_and_sanitize_reply(valid_msg, real_docx_action, "Xuất Word")
        self.assertEqual(kept, valid_msg)

        # Case 3: AI hứa gửi email
        hallucinated_email = "Quanta xin phép gửi file này qua email avanimechannel@gmail.com cho Thầy/Cô trong ít phút nữa ạ."
        sanitized_email = verify_and_sanitize_reply(hallucinated_email, [], "avanimechannel@gmail.com")
        self.assertNotIn("avanimechannel@gmail.com", sanitized_email)
        self.assertIn("chưa hỗ trợ gửi tệp qua email cá nhân", sanitized_email)

    def test_10_chat_question_harvester_and_smart_router(self):
        """Kiểm tra: 1) Harvester tự bóc tách câu hỏi từ chat ra Word; 2) Router khóa tool khi người dùng chất vấn."""
        from src.copilot_media import extract_questions_from_chat_text

        sample_chat = (
            "Dưới đây là các câu hỏi đã soạn:\n\n"
            "**1. (Nhận biết)** Đạo hàm của hàm $f(x) = x^3$ là gì?\n"
            "    A. $3x^2$\n"
            "    B. $x^2$\n"
            "    C. $3x$\n"
            "    D. $x^3/3$\n"
            "    *Đáp án: A*\n"
            "    *Giải thích: Quy tắc lũy thừa.*\n\n"
            "**2. (Thông hiểu)** Đạo hàm của $e^{2x}$ bằng:\n"
            "    A. $e^{2x}$\n"
            "    B. $2e^{2x}$ \n"
            "    C. $e^x$\n"
            "    D. $2e^x$\n"
            "    *Đáp án: B*\n"
            "    *Giải thích: Đạo hàm hàm hợp.*"
        )
        harvested = extract_questions_from_chat_text(sample_chat)
        self.assertEqual(len(harvested), 2)
        self.assertEqual(harvested[0]["correctAnswerId"], "A")
        self.assertEqual(harvested[1]["correctAnswerId"], "B")

        # Test tool export_questions_docx khi questions rỗng nhưng DB có tin nhắn
        fake_uid = "e2e-harvest-user"
        import sqlite3
        ai_conn = sqlite3.connect("services/ai-service/data/ai.db")
        try:
            ai_conn.execute(
                "INSERT INTO copilot_messages (id, user_id, role, content, created_at) VALUES (?, ?, ?, ?, ?)",
                ("bot-harvest-test", fake_uid, "assistant", sample_chat, "2026-11-28 12:00:00")
            )
            ai_conn.commit()

            async def _run_harvester_export():
                from src.copilot_tool_executor import execute_copilot_tool
                res = await execute_copilot_tool(
                    "export_questions_docx",
                    {"title": "Đề Thu Hoạch Tự Động", "questions": []},
                    {"userId": fake_uid},
                    "xuất file giúp anh"
                )
                self.assertIsNotNone(res["action"])
                self.assertEqual(res["action"]["type"], "export_docx")
                self.assertEqual(res["action"]["data"]["questionCount"], 2)

            asyncio.run(_run_harvester_export())
        finally:
            ai_conn.execute("DELETE FROM copilot_messages WHERE id = 'bot-harvest-test'")
            ai_conn.commit()
            ai_conn.close()

    def test_11_quanta_math_formatting_and_openxml_fonts(self):
        """[SCRUM-145] Kiểm tra: font OpenXML w:cs/w:eastAsia, chuyển đổi LaTeX sang Unicode, khử 'Ư' rác, map đáp án kỹ thuật, slug tiếng Việt."""
        from src.copilot_media import (
            clean_stray_u,
            clean_latex_to_text,
            resolve_option_label,
            slugify_vietnamese_filename,
            build_questions_docx_bytes,
        )
        from docx import Document
        from docx.oxml.ns import qn

        # 1. Slug tiếng Việt không dấu
        raw_title = "Đề thi Tích phân từ Toán kỹ thuật - 2013"
        slug = slugify_vietnamese_filename(raw_title)
        self.assertEqual(slug, "De_thi_Tich_phan_tu_Toan_ky_thuat_2013")

        # 2. Khử ký tự rác 'Ư'
        sample_u = "đường cong $C$Ư. tức là $f'(t_0)$Ư. trên một khoảng chứa $t_0$Ư?"
        cleaned_u = clean_stray_u(sample_u)
        self.assertNotIn("Ư.", cleaned_u)
        self.assertNotIn("Ư?", cleaned_u)

        # 3. Chuyển đổi công thức toán LaTeX sang Unicode
        latex_q = r"Tích phân đường $\oint_C f(z) dz$ và phân số $\frac{1}{2\pi i}$ với đạo hàm $f'(t_0)$"
        math_text = clean_latex_to_text(latex_q)
        self.assertIn("∮", math_text)
        self.assertIn("(1/2π i)", math_text)
        self.assertNotIn("$", math_text)

        # 4. Ánh xạ mã đáp án kỹ thuật opt-a, opt-1 sang chữ cái A, B, C, D
        opts_technical = [
            {"id": "opt-1", "label": "A", "text": "Phương án 1"},
            {"id": "opt-2", "label": "B", "text": "Phương án 2"},
        ]
        self.assertEqual(resolve_option_label("opt-1", opts_technical), "A")
        self.assertEqual(resolve_option_label("opt-2", opts_technical), "B")
        self.assertEqual(resolve_option_label("opt-b", []), "B")

        # Trường hợp index số thuần túy (0 -> A, 1 -> B)
        opts_plain = [{"text": "Alpha"}, {"text": "Beta"}]
        self.assertEqual(resolve_option_label(1, opts_plain), "B")

        # 5. Kiểm tra file Word tạo ra có đủ OpenXML w:cs, w:eastAsia trên mọi Run và bảng biểu
        test_questions = [
            {
                "question": "Tính tích phân $\\oint_C f(z) dz$ trong miền đơn liên $D$Ư.",
                "options": [
                    {"id": "opt-1", "label": "A", "text": "Bằng 0 theo định lý Cauchy"},
                    {"id": "opt-2", "label": "B", "text": "Bằng $2\\pi i$"},
                ],
                "correctAnswerId": "opt-1",
                "explanation": "Theo định lý tích phân Cauchy, tích phân trên đường cong kín bằng 0.",
                "bloomLevel": "Nhận biết",
            }
        ]
        docx_bytes, filename = build_questions_docx_bytes(raw_title, test_questions)
        self.assertTrue(filename.startswith("De_thi_Tich_phan_tu_Toan_ky_thuat_2013"))

        doc = Document(io.BytesIO(docx_bytes))
        # Kiểm tra bảng biểu: Header bảng 2 cột + Bảng đáp án ma trận 5 cột
        self.assertGreaterEqual(len(doc.tables), 2)
        header_table = doc.tables[0]
        self.assertEqual(len(header_table.columns), 2)
        ans_table = doc.tables[1]
        self.assertEqual(len(ans_table.columns), 5)

        # Kiểm tra font Times New Roman trên Style Normal và các Runs
        style_rFonts = doc.styles["Normal"].element.rPr.find(qn("w:rFonts"))
        self.assertIsNotNone(style_rFonts)
        self.assertEqual(style_rFonts.get(qn("w:cs")), "Times New Roman")
        self.assertEqual(style_rFonts.get(qn("w:eastAsia")), "Times New Roman")

        # Kiểm tra runs có w:cs và w:eastAsia
        found_run_fonts = 0
        for p in doc.paragraphs:
            for r in p.runs:
                rFonts = r._r.rPr.find(qn("w:rFonts")) if r._r.rPr is not None else None
                if rFonts is not None:
                    self.assertEqual(rFonts.get(qn("w:cs")), "Times New Roman")
                    self.assertEqual(rFonts.get(qn("w:eastAsia")), "Times New Roman")
                    found_run_fonts += 1
        self.assertGreater(found_run_fonts, 0)

    def test_12_harvester_actions_json_and_created_at_sort(self):
        """[SCRUM-145] Kiểm tra Harvester: Sắp xếp theo created_at DESC và bóc tách câu hỏi từ payload actions JSON."""
        import json
        import sqlite3
        from src.copilot_tool_executor import execute_copilot_tool

        fake_uid = "e2e-actions-harvest-user"
        ai_conn = sqlite3.connect("services/ai-service/data/ai.db")
        try:
            # Tin nhắn cũ hơn có id bắt đầu bằng 'bot-zzz' (nếu sort theo id DESC sẽ bị lấy nhầm)
            ai_conn.execute(
                "INSERT INTO copilot_messages (id, user_id, role, content, actions, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                ("bot-zzz-older", fake_uid, "assistant", "Tin nhắn cũ hơn không có câu hỏi", None, "2026-11-28 10:00:00")
            )
            # Tin nhắn mới hơn có id bắt đầu bằng 'bot-aaa' nhưng created_at mới nhất và có payload actions
            structured_qs = [
                {
                    "question": "Ma trận Jacobian của phép đổi tọa độ cực là gì?",
                    "options": [
                        {"id": "A", "label": "A", "text": "r"},
                        {"id": "B", "label": "B", "text": "r^2"},
                    ],
                    "correctAnswerId": "A",
                    "explanation": "Định thức Jacobian trong tọa độ cực bằng r.",
                }
            ]
            actions_payload = json.dumps([
                {
                    "type": "import_exam",
                    "data": {
                        "title": "Đề Toán Kỹ Thuật",
                        "questions": structured_qs,
                    }
                }
            ])
            ai_conn.execute(
                "INSERT INTO copilot_messages (id, user_id, role, content, actions, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                ("bot-aaa-newer", fake_uid, "assistant", "Dưới đây là kết quả đề thi khởi tạo", actions_payload, "2026-11-28 15:00:00")
            )
            ai_conn.commit()

            async def _run():
                res = await execute_copilot_tool(
                    "export_questions_docx",
                    {"title": "Đề Thu Hoạch Từ Actions", "questions": []},
                    {"userId": fake_uid},
                    "xuất đề vừa rồi ra Word"
                )
                self.assertIsNotNone(res["action"])
                self.assertEqual(res["action"]["type"], "export_docx")
                self.assertEqual(res["action"]["data"]["questionCount"], 1)
                self.assertIn("Jacobian", res["action"]["data"]["questions"][0]["question"])

            asyncio.run(_run())
        finally:
            ai_conn.execute("DELETE FROM copilot_messages WHERE user_id = ?", (fake_uid,))
            ai_conn.commit()
            ai_conn.close()

    def test_13_robustness_stray_u_math_words_and_guest_harvester(self):
        """[SCRUM-157] Kiểm tra chống nuốt từ tiếng Việt, không xé từ tiếng Anh, map đáp án ngoặc/tiền tố, và guest harvester."""
        import json
        import sqlite3
        from src.copilot_media import clean_stray_u, clean_latex_to_text, resolve_option_label, build_questions_docx_bytes
        from src.copilot_tool_executor import execute_copilot_tool

        # 1. Chống nuốt chữ cái 'Ư' trong từ tiếng Việt hợp lệ
        self.assertEqual(clean_stray_u("ĐẦU TƯ:"), "ĐẦU TƯ:")
        self.assertEqual(clean_stray_u("GIÁO SƯ: Nguyễn Văn A"), "GIÁO SƯ: Nguyễn Văn A")
        self.assertEqual(clean_stray_u("THƯ KÝ:"), "THƯ KÝ:")
        self.assertEqual(clean_stray_u("CƯ DÂN:"), "CƯ DÂN:")
        self.assertEqual(clean_stray_u("Ưu điểm của TƯ DUY:"), "Ưu điểm của TƯ DUY:")
        # Và vẫn lọc triệt để ký tự rác 'Ư' sau công thức toán
        self.assertEqual(clean_stray_u("đường cong $C$Ư."), "đường cong $C$.")
        self.assertEqual(clean_stray_u("khoảng chứa $t_0$Ư?"), "khoảng chứa $t_0$?")
        self.assertEqual(clean_stray_u("kết quả là 5Ư."), "kết quả là 5.")

        # 2. Không xé từ tiếng Anh (sin, cos, tan, exp trong từ vựng thông dụng)
        english_words = [
            "constant", "distance", "important", "business",
            "since", "standard", "substance", "explain", "expert", "explore"
        ]
        for word in english_words:
            self.assertEqual(clean_latex_to_text(word), word, f"Word '{word}' was corrupted!")

        # 3. Ánh xạ mã đáp án bọc ngoặc, tiền tố tiếng Việt/tiếng Anh
        opts = [
            {"id": "opt-a", "label": "A", "text": "Phương án 1"},
            {"id": "opt-b", "label": "B", "text": "Phương án 2"},
            {"id": "opt-c", "label": "C", "text": "Phương án 3"},
            {"id": "opt-d", "label": "D", "text": "Phương án 4"},
        ]
        self.assertEqual(resolve_option_label("(B)", opts), "B")
        self.assertEqual(resolve_option_label("[C]", opts), "C")
        self.assertEqual(resolve_option_label("Đáp án B", opts), "B")
        self.assertEqual(resolve_option_label("Phương án D", opts), "D")
        self.assertEqual(resolve_option_label("Option A", opts), "A")
        self.assertEqual(resolve_option_label("B.", opts), "B")
        self.assertEqual(resolve_option_label("opt-b", opts), "B")

        # 4. Kiểm tra khử trùng lặp tiền tố phương án 'A. A. text' và hỗ trợ passageData
        test_questions = [
            {
                "question": "Dựa vào đoạn văn trên, câu nào đúng?",
                "passageData": {
                    "id": "p-01",
                    "title": "Bối cảnh lịch sử",
                    "content": "Đây là nội dung bài đọc dùng chung cho các câu hỏi."
                },
                "options": [
                    {"id": "A", "label": "A", "text": "A. Đây là phương án có sẵn chữ A."},
                    {"id": "B", "label": "B", "text": "B. Đây là phương án có sẵn chữ B."},
                ],
                "correctAnswerId": "(A)",
                "explanation": "Căn cứ vào bài đọc đoạn 1."
            }
        ]
        docx_bytes, filename = build_questions_docx_bytes("Đề thi thử nghiệm", test_questions)
        self.assertTrue(len(docx_bytes) > 1000)
        self.assertTrue(filename.startswith("De_thi_thu_nghiem_"))

        # 5. Kiểm tra Guest Harvester & ưu tiên actions hơn partial content gần nhất
        guest_uid = "guest-copilot"
        ai_conn = sqlite3.connect("services/ai-service/data/ai.db")
        try:
            # Turn 1 (cũ hơn): Sinh ra 3 câu hỏi đầy đủ trong payload actions
            actions_data = json.dumps([{
                "type": "import_exam",
                "data": {
                    "title": "Đề thi Guest",
                    "questions": [
                        {"question": f"Câu hỏi test số {i}", "options": [{"id": "A", "text": "A"}], "correctAnswerId": "A"}
                        for i in range(1, 4)
                    ]
                }
            }])
            ai_conn.execute(
                "INSERT INTO copilot_messages (id, user_id, role, content, actions, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                ("bot-guest-1", guest_uid, "assistant", "Đã tạo đề thi 3 câu", actions_data, "2026-11-28 16:00:00")
            )
            # Turn 2 (mới hơn): Quanta chat thông thường, chỉ nhắc lại 1 câu hỏi trong text
            ai_conn.execute(
                "INSERT INTO copilot_messages (id, user_id, role, content, actions, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                ("bot-guest-2", guest_uid, "assistant", "1. Câu này bạn cần xem lại:\nA. Đúng\nB. Sai\nĐáp án: A", None, "2026-11-28 16:05:00")
            )
            ai_conn.commit()

            async def _test_guest():
                res = await execute_copilot_tool(
                    "export_questions_docx",
                    {"title": "Đề Guest Xuất", "questions": []},
                    {"userId": guest_uid},
                    "xuất đề thi ra Word"
                )
                self.assertIsNotNone(res.get("action"))
                self.assertEqual(res["action"]["type"], "export_docx")
                # Phải chọn 3 câu hỏi từ actions ở Turn 1 thay vì 1 câu rác ở Turn 2
                self.assertEqual(res["action"]["data"]["questionCount"], 3)

            asyncio.run(_test_guest())
        finally:
            ai_conn.execute("DELETE FROM copilot_messages WHERE user_id = ?", (guest_uid,))
            ai_conn.commit()
            ai_conn.close()


    def test_14_markdown_bullet_harvester_and_actions_sync(self):
        """[SCRUM-164] Kiểm tra Harvester Pass 2 bắt chuẩn Markdown bold bullet và generate_questions_from_doc trả preview_questions."""
        sample_chat = (
            "Quanta đã sinh xong 2 câu hỏi từ giáo trình Hệ Điều Hành cho Thầy/Cô ạ:\n\n"
            "**Câu 1 (Nhận biết):**\n"
            "**Theo giáo trình, hệ điều hành đóng vai trò như thế nào trong hệ thống máy tính?**\n"
            "*   **A.** Là phần mềm trung gian giữa phần cứng và người sử dụng cùng các chương trình ứng dụng.\n"
            "*   **B.** Là một tập hợp các lệnh được CPU thực hiện tuần tự để điều khiển các thiết bị ngoại vi.\n"
            "*   **C.** Là một dạng bộ nhớ của CPU (thanh ghi) dùng để lưu trữ dữ liệu tạm thời.\n"
            "*   **D.** Là cơ chế phần cứng có nhiệm vụ tạo ra các tín hiệu ngắt định kỳ.\n"
            "*   **Đáp án đúng:** A\n"
            "*   **Giải thích:** Dựa trên định nghĩa vai trò hệ điều hành trong tài liệu.\n\n"
            "**Câu 2 (Vận dụng cao):**\n"
            "**Khi một ngắt (interrupt) xảy ra với số thứ tự cụ thể, CPU sử dụng cơ chế 'vec tơ ngắt' như thế nào?**\n"
            "*   **A.** CPU đọc ô tương ứng từ vec tơ ngắt để có địa chỉ hàm xử lý ngắt và nhảy đến địa chỉ này.\n"
            "*   **B.** CPU tự động quét và xác định nguyên nhân lỗi.\n"
            "*   **C.** CPU gửi yêu cầu tới các thiết bị ngoại vi.\n"
            "*   **D.** CPU ghi lại mã lỗi vào thanh ghi đặc biệt.\n"
            "*   **Đáp án đúng:** A\n"
            "*   **Giải thích:** Dựa trên cơ chế nạp địa chỉ ISR từ interrupt vector table.\n"
        )
        qs = extract_questions_from_chat_text(sample_chat)
        self.assertEqual(len(qs), 2, "Phải bóc tách thành công 2 câu hỏi từ Markdown bullet chat")
        self.assertEqual(qs[0]["bloomLevel"], "Nhận biết")
        self.assertEqual(qs[0]["correctAnswerId"], "A")
        self.assertEqual(len(qs[0]["options"]), 4)
        self.assertEqual(qs[1]["bloomLevel"], "Vận dụng cao")
        self.assertEqual(qs[1]["correctAnswerId"], "A")

    def test_15_leaked_cot_and_internal_debug_sanitizer(self):
        """[SCRUM-164] Kiểm tra bộ lọc Deterministic Verifier triệt tiêu 100% CoT và internal debug leak."""
        # 1. Đoạn chat rò rỉ INTERNAL_ERROR nhưng có lời xin lỗi của bot ở cuối
        leaked_trace = (
            "Mã lỗi: `INTERNAL_ERROR`\n\n"
            "Thông báo lỗi: `Tool execution failed: An unexpected error occurred. Please try again later.`\n\n"
            "Lý do: Lỗi không xác định từ backend của công cụ.\n\n"
            "Hành động đề xuất:\n"
            "1. Thử lại sau.\n"
            "2. Kiểm tra lại yêu cầu nhạy cảm 'tài liệu 18+'.\n\n"
            "Trong trường hợp này, tôi sẽ đề xuất người dùng thử lại và hỏi rõ hơn.\n\n"
            "Rất tiếc, tôi không thể thực hiện yêu cầu này. Có vẻ như đã có lỗi xảy ra trong quá trình xử lý. "
            "Xin Thầy/Cô vui lòng thử lại sau ít phút hoặc cho Quanta biết chủ đề học thuật cần hỗ trợ ạ."
        )
        sanitized = verify_and_sanitize_reply(leaked_trace, [], "tài liệu 18+")
        self.assertNotIn("INTERNAL_ERROR", sanitized)
        self.assertNotIn("Tool execution failed", sanitized)
        self.assertNotIn("Mã lỗi", sanitized)
        self.assertNotIn("Hành động đề xuất", sanitized)
        self.assertTrue(sanitized.startswith("Rất tiếc"), "Phải giữ lại câu trả lời lịch sự hướng đến người dùng")

        # 2. Đoạn chat thuần túy là debug dump không có lời xin lỗi
        raw_error_only = "Mã lỗi: `INTERNAL_ERROR`\nThông báo lỗi: `Tool execution failed: Internal crash`"
        fallback_sanitized = verify_and_sanitize_reply(raw_error_only, [], "làm gì đó")
        self.assertNotIn("INTERNAL_ERROR", fallback_sanitized)
        self.assertNotIn("Tool execution", fallback_sanitized)
        self.assertTrue("nằm ngoài phạm vi hỗ trợ học thuật" in fallback_sanitized or "Quanta" in fallback_sanitized)

    def test_16_platform_exam_service_unified_control(self):
        """[SCRUM-164] Quanta đóng vai trò điều khiển: triệu hồi công cụ khảo thí chính quy (exam-service) với fallback an toàn."""
        async def _run_export():
            res = await execute_copilot_tool(
                "export_questions_docx",
                {"title": "Đề Khảo Thí Chính Quy", "questions": SAMPLE_QUESTIONS},
                {"userId": "usr-lec-003", "documentName": "Hệ Điều Hành"},
                "Xuất file Word đề thi này"
            )
            self.assertIsNotNone(res.get("action"))
            self.assertEqual(res["action"]["type"], "export_docx")
            data = res["action"]["data"]
            self.assertEqual(data["questionCount"], 1)
            self.assertTrue(data["downloadUrl"].startswith("/api/v1/ai/chat/exports/"))
            # File thực tế trên disk
            disk_filename = data["downloadUrl"].split("/")[-1]
            disk_path = os.path.join(CHAT_EXPORTS_DIR, disk_filename)
            self.assertTrue(os.path.isfile(disk_path), "File xuất khẩu phải tồn tại trên ổ đĩa")
            self.assertGreater(os.path.getsize(disk_path), 500, "File Word phải có nội dung hợp lệ")

        asyncio.run(_run_export())

    def test_17_harvester_preserves_numbered_statements_and_bloom_variants(self):
        """[SCRUM-164] Kiểm tra Harvester bảo toàn 100% thân câu hỏi có danh sách đánh số và bóc tách các biến thể nhãn Bloom."""
        chat_with_statements = (
            "Dưới đây là các câu hỏi do Quanta biên soạn:\n\n"
            "**Câu 1: (Nhận biết)**\n"
            "Xét các phát biểu sau về quản lý tiến trình:\n"
            "1. Tiến trình đang thực thi chuyển sang trạng thái chờ khi cần thao tác I/O.\n"
            "2. Bộ điều phối CPU luôn chọn tiến trình có độ ưu tiên cao nhất trong ready queue.\n"
            "Phát biểu nào ở trên là đúng?\n"
            "*   **A.** Cả hai phát biểu 1 và 2 đều đúng.\n"
            "*   **B.** Chỉ có phát biểu 1 đúng.\n"
            "*   **C.** Chỉ có phát biểu 2 đúng.\n"
            "*   **D.** Cả hai phát biểu đều sai.\n"
            "*   **Đáp án đúng:** A\n"
            "*   **Giải thích:** Cả hai quy tắc đều tuân thủ nguyên lý định thời tiến trình trong hệ điều hành.\n\n"
            "**Câu 2. [Vận dụng cao]**\n"
            "Giải thuật Banker được sử dụng trong hệ điều hành nhằm mục đích chính nào?\n"
            "- A. Tránh tình trạng bế tắc (Deadlock Avoidance) bằng cách kiểm tra trạng thái an toàn.\n"
            "- B. Phát hiện các chu trình chờ đợi tài nguyên sau khi bế tắc đã xảy ra.\n"
            "- C. Phục hồi hệ thống bằng cách chấm dứt toàn bộ tiến trình liên quan.\n"
            "- D. Phân bổ bộ nhớ ảo theo cơ chế phân đoạn kết hợp phân trang.\n"
            "- Đáp án đúng: A\n"
            "- Giải thích: Banker algorithm là giải thuật kinh điển để tránh deadlock."
        )
        qs = extract_questions_from_chat_text(chat_with_statements)
        self.assertEqual(len(qs), 2, "Phải trích xuất đủ 2 câu hỏi")
        # Kiểm tra câu 1 không bị cắt mất phát biểu 1 & 2
        self.assertIn("1. Tiến trình đang thực thi", qs[0]["question"])
        self.assertIn("2. Bộ điều phối CPU", qs[0]["question"])
        self.assertEqual(qs[0]["bloomLevel"], "Nhận biết")
        self.assertEqual(qs[0]["correctAnswerId"], "A")
        self.assertEqual(len(qs[0]["options"]), 4)
        # Kiểm tra câu 2 nhãn [Vận dụng cao]
        self.assertEqual(qs[1]["bloomLevel"], "Vận dụng cao")
        self.assertEqual(qs[1]["correctAnswerId"], "A")
        self.assertEqual(len(qs[1]["options"]), 4)

    def test_18_string_options_normalization_and_pdf_export(self):
        """[SCRUM-164] Kiểm tra chuẩn hóa mảng options dạng chuỗi thuần và điều khiển xuất PDF/Bundle từ exam-service."""
        async def _run_string_options():
            # Câu hỏi có options là list chuỗi thay vì list dict
            unnormalized_questions = [{
                "id": "q-raw-1",
                "question": "Trong hệ điều hành, Semaphore là gì?",
                "options": [
                    "Biến nguyên được dùng để đồng bộ hóa hoạt động giữa các tiến trình.",
                    "Một phần cứng chuyên dụng quản lý bộ nhớ đệm cache L1/L2.",
                    "Thanh ghi đặc biệt chứa địa chỉ ngắt phần mềm.",
                    "Cơ chế nạp hệ điều hành từ ROM BIOS vào RAM khi khởi động."
                ],
                "correctAnswerId": "A",
                "explanation": "Semaphore là biến đồng bộ do Dijkstra đề xuất."
            }]
            res = await execute_copilot_tool(
                "export_questions_docx",
                {"title": "Đề Khảo Thí PDF", "questions": unnormalized_questions, "format": "pdf"},
                {"userId": "usr-lec-003", "documentName": "Hệ Điều Hành"},
                "xuất file pdf câu hỏi này"
            )
            self.assertIsNotNone(res.get("action"))
            self.assertEqual(res["action"]["type"], "export_docx")
            data = res["action"]["data"]
            self.assertEqual(data["format"], "pdf")
            self.assertTrue(data["fileName"].endswith(".pdf") or data["fileName"].endswith(".docx"))
            self.assertTrue(data["downloadUrl"].startswith("/api/v1/ai/chat/exports/"))

        asyncio.run(_run_string_options())

    def test_19_platform_metrics_system_steward(self):
        """[SCRUM-170] Quản gia số liệu hệ thống: Truy vấn SQLite nội bộ trả metrics thực và action DISPLAY_METRIC_CARD."""
        async def _run_metrics():
            res = await execute_copilot_tool(
                "get_platform_metrics",
                {"metric_type": "system_overview"},
                {"userId": "usr-lec-001"},
                "thống kê số liệu hệ thống"
            )
            self.assertIn("result", res)
            metrics = res["result"]
            self.assertIn("documents", metrics)
            self.assertGreater(metrics["documents"]["total_documents"], 0)
            self.assertIn("users", metrics)
            self.assertGreater(metrics["users"]["total_users"], 0)
            self.assertIn("exams", metrics)
            self.assertGreaterEqual(metrics["exams"]["total_exams"], 0)
            self.assertIsNotNone(res.get("action"))
            self.assertEqual(res["action"]["type"], "DISPLAY_METRIC_CARD")

        asyncio.run(_run_metrics())

    def test_20_chat_history_gmt7_and_support_ticket_instructions(self):
        """[SCRUM-174] Kiểm tra múi giờ GMT+7 trong lịch sử chat và chỉ dẫn anti-hallucination khi prepare_support_ticket autoSubmit=False."""
        import uuid
        from datetime import datetime

        async def _check_support_ticket():
            res = await execute_copilot_tool("prepare_support_ticket", {"title": "Lỗi thanh toán", "description": "Giao dịch không trừ tiền"}, {"userId": "user-test"}, "Tôi muốn báo lỗi")
            self.assertIsNotNone(res.get("result"))
            self.assertFalse(res["result"]["autoSubmit"])
            self.assertIn("instruction", res["result"])
            self.assertIn("Dạ em đã soạn sẵn phiếu hỗ trợ ở bên dưới", res["result"]["instruction"])
            self.assertIn("Gửi Ticket", res["result"]["instruction"])

            # Test Deterministic Verifier intercepts hallucinated confirmation when autoSubmit=False
            from src.copilot_agent import verify_and_sanitize_reply
            hallucinated_text = "Em đã gửi phiếu hỗ trợ tới Ban Quản Trị thành công rồi ạ!"
            sanitized = verify_and_sanitize_reply(hallucinated_text, [res["action"]], "báo lỗi")
            self.assertIn("Dạ em đã soạn sẵn phiếu hỗ trợ ở bên dưới", sanitized)
            self.assertIn("Gửi Ticket", sanitized)

        asyncio.run(_check_support_ticket())

        # Test endpoint /ai/chat/history GMT+7
        from src.database import SessionLocal
        from src.models import CopilotChatMessageDB
        db = SessionLocal()
        test_user = f"test-tz-{int(time.time() * 1000)}@quizgen.test"
        try:
            # Tạo bản ghi với created_at là UTC 02:30 (tương ứng 09:30 GMT+7)
            utc_time = datetime(2026, 11, 30, 2, 30, 0)
            msg = CopilotChatMessageDB(
                id=f"tz-{uuid.uuid4().hex[:8]}",
                user_id=test_user.lower(),
                role="user",
                content="Kiểm tra múi giờ",
                created_at=utc_time,
            )
            db.add(msg)
            db.commit()

            resp = self.client.get("/ai/chat/history", headers={"X-User-Email": test_user})
            self.assertEqual(resp.status_code, 200)
            data = resp.json()
            self.assertTrue(data.get("success"))
            self.assertGreaterEqual(len(data.get("messages", [])), 1)
            target = [m for m in data["messages"] if m["id"] == msg.id][0]
            self.assertEqual(target["timestamp"], "09:30", "UTC 02:30 phải được đổi thành 09:30 GMT+7")
            self.assertTrue(target["createdAt"].endswith("Z"), "createdAt phải có hậu tố Z")
        finally:
            db.query(CopilotChatMessageDB).filter(CopilotChatMessageDB.user_id == test_user.lower()).delete()
            db.commit()
            db.close()

    def _patched_qgroups_fixture(self):
        """Fixture qgroups.json độc lập để test_21..24 không phụ thuộc dữ liệu sống trên ổ đĩa."""
        import contextlib
        import json
        import tempfile

        @contextlib.contextmanager
        def _ctx():
            sample = [
                {
                    "id": "dm-1795750080541",
                    "code": "DM-750080",
                    "name": "Hồ Anh Vũ & Hiệu Huỳnh Hồ Hiệu",
                    "isDirect": True,
                    "ownerEmail": "avanimechannel@gmail.com",
                    "ownerName": "Hồ Anh Vũ",
                    "directPartnerEmail": "hieuhhh2228@ut.edu.vn",
                    "directPartnerName": "Hiệu Huỳnh Hồ Hiệu",
                    "members": ["avanimechannel@gmail.com", "hieuhhh2228@ut.edu.vn"],
                    "messages": [
                        {"id": "msg-1", "senderName": "Hiệu Huỳnh Hồ Hiệu", "text": "Dạ em chào Thầy ạ", "timestamp": "09:00"}
                    ],
                },
                {
                    "id": "dm-1795576259691",
                    "code": "DM-576259",
                    "name": "Hồ Anh Vũ & Hieu Huynh",
                    "isDirect": True,
                    "ownerEmail": "avanimechannel@gmail.com",
                    "ownerName": "Hồ Anh Vũ",
                    "directPartnerEmail": "hieuhieu22112005@gmail.com",
                    "directPartnerName": "Hieu Huynh",
                    "members": ["avanimechannel@gmail.com", "hieuhieu22112005@gmail.com"],
                    "messages": [
                        {"id": "msg-2", "senderName": "Hieu Huynh", "text": "Hello Thầy", "timestamp": "09:05"}
                    ],
                },
                {
                    "id": "qg-1",
                    "code": "BM-MHDH",
                    "name": "Bộ Môn Mạng & Hệ Điều Hành",
                    "isDirect": False,
                    "ownerEmail": "avanimechannel@gmail.com",
                    "ownerName": "Hồ Anh Vũ",
                    "members": ["avanimechannel@gmail.com", "hieuhhh2228@ut.edu.vn"],
                    "messages": [
                        {"id": "msg-3", "senderName": "Hồ Anh Vũ", "text": "Lịch họp bộ môn sáng thứ Hai", "timestamp": "10:00"}
                    ],
                },
                {
                    "id": "qg-2",
                    "code": "NHOM-2",
                    "name": "Nhóm 2",
                    "isDirect": False,
                    "ownerEmail": "avanimechannel@gmail.com",
                    "ownerName": "Hồ Anh Vũ",
                    "members": ["avanimechannel@gmail.com"],
                    "messages": [],
                },
            ]
            fd, tmp_path = tempfile.mkstemp(prefix="quanta_qgroups_", suffix=".json")
            os.close(fd)
            try:
                with open(tmp_path, "w", encoding="utf-8") as f:
                    json.dump(sample, f, ensure_ascii=False)
                with patch("src.copilot_context_broker.QGROUPS_PATH", tmp_path):
                    yield tmp_path
            finally:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)

        return _ctx()

    def test_21_context_broker_disambiguation_and_guard(self):
        """Kiểm tra Context Broker: 1) Chặn unfriend khi trùng 2 người tên Hiệu; 2) Cho phép khi có targetId; 3) Chặn nhầm post_forum khi user bảo chỉnh sửa; 4) Hỗ trợ call_huddle."""
        from src.copilot_context_broker import build_proactive_ui_context

        with self._patched_qgroups_fixture():
            # 1. Prefetch phát hiện đủ 2 bạn tên Hiệu của tài khoản Thầy
            prefetched = build_proactive_ui_context("hủy kb với Hiệu", {"userEmail": "avanimechannel@gmail.com", "currentScreen": "forum"})
            self.assertIn("Hiệu Huỳnh Hồ Hiệu", prefetched)
            self.assertIn("Hieu Huynh", prefetched)
            self.assertIn("dm-1795750080541", prefetched)

            async def _run_guards():
                # 2. Chặn unfriend mơ hồ (không có targetId/targetEmail khi có >=2 Hiệu)
                res_ambig = await execute_copilot_tool(
                    "execute_virtual_hands",
                    {
                        "targetScreen": "qgroup",
                        "intentSummary": "Hủy kết bạn với Hiệu",
                        "actionType": "unfriend",
                        "targetName": "Hiệu",
                        "payload": {"targetName": "Hiệu"},
                    },
                    {"userEmail": "avanimechannel@gmail.com", "currentScreen": "qgroup"},
                    "hủy kb với Hiệu",
                )
                self.assertIsNone(res_ambig.get("action"))
                self.assertEqual(res_ambig["result"].get("error"), "AMBIGUOUS_FRIEND_TARGET")
                self.assertGreaterEqual(len(res_ambig["result"].get("matches", [])), 2)

                # 3. Cho phép unfriend khi chỉ rõ targetId + targetEmail
                res_clear = await execute_copilot_tool(
                    "execute_virtual_hands",
                    {
                        "targetScreen": "qgroup",
                        "intentSummary": "Hủy kết bạn với Hiệu Huỳnh Hồ Hiệu",
                        "actionType": "unfriend",
                        "targetName": "Hiệu Huỳnh Hồ Hiệu",
                        "payload": {"targetId": "dm-1795750080541", "targetEmail": "hieuhhh2228@ut.edu.vn", "targetName": "Hiệu Huỳnh Hồ Hiệu"},
                    },
                    {"userEmail": "avanimechannel@gmail.com", "currentScreen": "forum"},
                    "hủy kết bạn với Hiệu Huỳnh Hồ Hiệu",
                )
                self.assertIsNotNone(res_clear.get("action"))
                self.assertEqual(res_clear["action"]["data"]["payload"]["targetId"], "dm-1795750080541")

                # 4. Chặn nhầm post_forum khi user yêu cầu chỉnh sửa bài viết cũ
                res_edit_guard = await execute_copilot_tool(
                    "execute_virtual_hands",
                    {
                        "targetScreen": "forum",
                        "intentSummary": "Đăng bài mới",
                        "actionType": "post_forum",
                        "payload": {"title": "Bài mới", "content": "Nội dung"},
                    },
                    {"userEmail": "avanimechannel@gmail.com", "currentScreen": "forum"},
                    "em chỉnh sửa lại bài vừa đăng bằng cách thêm 1 khổ thơ nữa, không phải viết bài mới",
                )
                self.assertIsNone(res_edit_guard.get("action"))
                self.assertEqual(res_edit_guard["result"].get("error"), "INTENT_MISMATCH_EDIT_NOT_NEW")

                # 5. Cho phép call_huddle
                res_huddle = await execute_copilot_tool(
                    "execute_virtual_hands",
                    {
                        "targetScreen": "qgroup",
                        "intentSummary": "Gọi Huddle cho Hiệu",
                        "actionType": "call_huddle",
                        "payload": {"targetId": "dm-1795750080541", "targetName": "Hiệu Huỳnh Hồ Hiệu"},
                    },
                    {"userEmail": "avanimechannel@gmail.com", "currentScreen": "qgroup"},
                    "gọi cho Hiệu qua Huddle",
                )
                self.assertIsNotNone(res_huddle.get("action"))
                self.assertEqual(res_huddle["action"]["data"]["actionType"], "call_huddle")

            asyncio.run(_run_guards())

    def test_22_lookup_qgroup_and_forum_read_tools(self):
        """Kiểm tra Read Tools mới: lookup_qgroup_contacts & list_forum_posts giúp AI tự tra danh bạ trước khi hành động."""
        from src.copilot_tools import READ_TOOLS

        self.assertIn("lookup_qgroup_contacts", READ_TOOLS)
        self.assertIn("list_forum_posts", READ_TOOLS)

        async def _run_lookups():
            # 1. Tra cứu tên Hiệu -> tìm ra >= 2 người và cảnh báo ambiguousWarning
            res_hieu = await execute_copilot_tool(
                "lookup_qgroup_contacts",
                {"query": "Hiệu"},
                {"userEmail": "avanimechannel@gmail.com", "currentScreen": "dashboard"},
                "hủy kb Hiệu",
            )
            self.assertGreaterEqual(res_hieu["result"]["friendsCount"], 2)
            self.assertIn("ambiguousWarning", res_hieu["result"])

            # 2. Tra cứu toàn bộ danh bạ không cần từ khóa (query rỗng)
            res_all = await execute_copilot_tool(
                "lookup_qgroup_contacts",
                {"query": ""},
                {"userEmail": "avanimechannel@gmail.com", "currentScreen": "dashboard"},
                "xem bạn bè",
            )
            self.assertGreaterEqual(res_all["result"]["friendsCount"], 2)

            # 3. Tra cứu bài viết Diễn đàn
            res_posts = await execute_copilot_tool(
                "list_forum_posts",
                {"limit": 5},
                {"userEmail": "avanimechannel@gmail.com", "currentScreen": "dashboard"},
                "xem bài viết diễn đàn",
            )
            self.assertIn("posts", res_posts["result"])

            # 4. Huddle với tên trùng không rõ ID cũng bị chặn giống unfriend
            res_huddle_ambig = await execute_copilot_tool(
                "execute_virtual_hands",
                {
                    "targetScreen": "qgroup",
                    "intentSummary": "Gọi Huddle",
                    "actionType": "call_huddle",
                    "targetName": "Hiệu",
                    "payload": {"targetName": "Hiệu"},
                },
                {"userEmail": "avanimechannel@gmail.com", "currentScreen": "qgroup"},
                "gọi huddle cho Hiệu",
            )
            self.assertIsNone(res_huddle_ambig.get("action"))
            self.assertEqual(res_huddle_ambig["result"].get("error"), "AMBIGUOUS_FRIEND_TARGET")

        with self._patched_qgroups_fixture():
            asyncio.run(_run_lookups())

    def test_23_full_lecturer_tools_and_qgroup_message_guard(self):
        """Kiểm tra bộ công cụ Giảng viên mở rộng: list_friend_requests, get_qgroup_messages, inspect_saved_exam & chốt send_qgroup_message."""
        from src.copilot_tools import READ_TOOLS, ACTION_TOOLS, get_copilot_tool_declarations

        self.assertIn("list_friend_requests", READ_TOOLS)
        self.assertIn("get_qgroup_messages", READ_TOOLS)
        self.assertIn("inspect_saved_exam", READ_TOOLS)
        decls = get_copilot_tool_declarations()
        self.assertEqual(len(decls.function_declarations), len(READ_TOOLS) + len(ACTION_TOOLS))

        async def _run_lecturer():
            # 1. Đọc lời mời kết bạn / nhóm
            res_req = await execute_copilot_tool(
                "list_friend_requests",
                {"direction": "all"},
                {"userEmail": "avanimechannel@gmail.com", "currentScreen": "qgroup"},
                "xem lời mời kết bạn",
            )
            self.assertIn("incomingFriendRequests", res_req["result"])
            self.assertIn("outgoingGroupInvitations", res_req["result"])

            # 2. Đọc tin nhắn Q-Group khi tên trùng -> báo AMBIGUOUS_FRIEND_TARGET
            res_msg_ambig = await execute_copilot_tool(
                "get_qgroup_messages",
                {"targetName": "Hiệu"},
                {"userEmail": "avanimechannel@gmail.com", "currentScreen": "qgroup"},
                "xem tin nhắn của Hiệu",
            )
            self.assertEqual(res_msg_ambig["result"].get("error"), "AMBIGUOUS_FRIEND_TARGET")

            # 3. Đọc tin nhắn Q-Group theo ID chính xác -> thành công
            res_msg_ok = await execute_copilot_tool(
                "get_qgroup_messages",
                {"targetId": "dm-1795750080541", "limit": 5},
                {"userEmail": "avanimechannel@gmail.com", "currentScreen": "qgroup"},
                "xem tin nhắn với Hiệu Huỳnh Hồ Hiệu",
            )
            self.assertIn("messages", res_msg_ok["result"])

            # 4. Inspect saved exam in exam.db (self-correction when missing args, or real exam if exists)
            res_ex_err = await execute_copilot_tool(
                "inspect_saved_exam",
                {"limit": 3},
                {"userEmail": "avanimechannel@gmail.com", "currentScreen": "bank"},
                "xem chi tiết đề thi",
            )
            self.assertIn("hint", res_ex_err["result"])
            saved_list = await execute_copilot_tool("list_saved_exams", {"limit": 1}, {}, "lấy đề đầu")
            if saved_list["result"].get("exams"):
                first_id = saved_list["result"]["exams"][0]["id"]
                res_ex_ok = await execute_copilot_tool("inspect_saved_exam", {"examId": first_id}, {}, "xem đề")
                self.assertIn("questions", res_ex_ok["result"])

            # 5. send_qgroup_message với tên Hiệu không rõ ID -> chặn AMBIGUOUS_FRIEND_TARGET
            res_send_ambig = await execute_copilot_tool(
                "execute_virtual_hands",
                {
                    "targetScreen": "qgroup",
                    "intentSummary": "Nhắn tin cho Hiệu",
                    "actionType": "send_qgroup_message",
                    "targetName": "Hiệu",
                    "payload": {"targetName": "Hiệu", "message": "Chào thầy ạ"},
                },
                {"userEmail": "avanimechannel@gmail.com", "currentScreen": "qgroup"},
                "nhắn cho Hiệu câu Chào thầy ạ",
            )
            self.assertIsNone(res_send_ambig.get("action"))
            self.assertEqual(res_send_ambig["result"].get("error"), "AMBIGUOUS_FRIEND_TARGET")

            # 6. send_qgroup_message với targetId đầy đủ -> phát lệnh thành công
            res_send_ok = await execute_copilot_tool(
                "execute_virtual_hands",
                {
                    "targetScreen": "qgroup",
                    "intentSummary": "Nhắn tin cho Hiệu Huỳnh Hồ Hiệu",
                    "actionType": "send_qgroup_message",
                    "payload": {"targetId": "dm-1795750080541", "targetName": "Hiệu Huỳnh Hồ Hiệu", "message": "Chào thầy ạ"},
                },
                {"userEmail": "avanimechannel@gmail.com", "currentScreen": "dashboard"},
                "nhắn cho Hiệu Huỳnh Hồ Hiệu câu Chào thầy ạ",
            )
            self.assertIsNotNone(res_send_ok.get("action"))
            self.assertEqual(res_send_ok["action"]["data"]["actionType"], "send_qgroup_message")

            # 7. review_workspace_action & manage_question_bank
            res_rev = await execute_copilot_tool(
                "execute_virtual_hands",
                {
                    "targetScreen": "review",
                    "intentSummary": "Chốt duyệt tất cả câu hỏi",
                    "actionType": "review_workspace_action",
                    "payload": {"reviewAction": "approve_all"},
                },
                {"userEmail": "avanimechannel@gmail.com", "currentScreen": "review"},
                "duyệt tất cả câu hỏi",
            )
            self.assertIsNotNone(res_rev.get("action"))
            res_bank_del_guard = await execute_copilot_tool(
                "execute_virtual_hands",
                {
                    "targetScreen": "bank",
                    "intentSummary": "Xóa đề thi không rõ ID",
                    "actionType": "manage_question_bank",
                    "payload": {"bankAction": "delete"},
                },
                {"userEmail": "avanimechannel@gmail.com", "currentScreen": "bank"},
                "xóa đề thi",
            )
            self.assertIsNone(res_bank_del_guard.get("action"))
            self.assertEqual(res_bank_del_guard["result"].get("error"), "MISSING_EXAM_TARGET")

            res_bank = await execute_copilot_tool(
                "execute_virtual_hands",
                {
                    "targetScreen": "bank",
                    "intentSummary": "Xuất đề PDF từ Ngân hàng đề",
                    "actionType": "manage_question_bank",
                    "payload": {"bankAction": "export", "format": "pdf"},
                },
                {"userEmail": "avanimechannel@gmail.com", "currentScreen": "bank"},
                "xuất PDF đề thi ở bước 4",
            )
            self.assertIsNotNone(res_bank.get("action"))

        with self._patched_qgroups_fixture():
            asyncio.run(_run_lecturer())

    def test_24_verifier_lunar_search_and_recent_friend_context(self):
        """Kiểm tra vá 3 nhóm lỗi vận hành + Lịch Âm Việt Nam + tool search_web."""
        from datetime import datetime
        from src.copilot_tools import READ_TOOLS, ACTION_TOOLS, get_copilot_tool_declarations
        from src.copilot_agent import (
            _infer_explicit_nav_target,
            _sanitize_agent_history,
            verify_and_sanitize_reply,
        )
        from src.copilot_context_broker import infer_recent_friend_from_history, validate_virtual_hands_call
        from src.vn_lunar_calendar import get_vietnam_calendar_summary, solar_to_lunar

        # 1. Tool registry check: search_web present, navigate_screen deprecated from LLM decls
        self.assertIn("search_web", READ_TOOLS)
        self.assertNotIn("navigate_screen", ACTION_TOOLS)
        decls = get_copilot_tool_declarations()
        self.assertEqual(len(decls.function_declarations), len(READ_TOOLS) + len(ACTION_TOOLS))

        # 2. Lunar Calendar check
        self.assertEqual(solar_to_lunar(29, 1, 2025), (1, 1, 2025, False))
        self.assertEqual(solar_to_lunar(17, 2, 2026), (1, 1, 2026, False))
        self.assertEqual(solar_to_lunar(6, 2, 2027), (1, 1, 2027, False))
        cal = get_vietnam_calendar_summary(datetime(2026, 12, 1, 18, 0))
        self.assertEqual(cal["lunarDay"], 23)
        self.assertEqual(cal["lunarMonth"], 10)
        self.assertEqual(cal["daysToNextTet"], 67)

        # 3. Verifier blocks fake ticket & fake navigation claims when actions=[]
        fake_ticket_msg = verify_and_sanitize_reply(
            "Dạ, em đã soạn sẵn phiếu hỗ trợ gửi Ban Quản trị ở dưới rồi ạ. Thầy bấm nút Gửi Ticket nhé!",
            [],
            "có chưa",
        )
        self.assertNotIn("đã soạn sẵn phiếu hỗ trợ gửi Ban Quản trị", fake_ticket_msg)

        fake_nav_msg = verify_and_sanitize_reply(
            "Dạ vâng ạ. Để em mở Thư viện Giáo trình cho Thầy ạ.",
            [],
            "ái chà. vào thư viện",
        )
        self.assertIn("chưa kích hoạt được", fake_nav_msg)

        # 4. Explicit nav inference & history poison cleanup
        self.assertEqual(_infer_explicit_nav_target("thôi chuyển thầy đến màn hình support"), "support")
        self.assertEqual(_infer_explicit_nav_target("ái chà. vào thư viện"), "upload")
        self.assertEqual(_infer_explicit_nav_target("chỗ để bình luận"), "forum")
        san = _sanitize_agent_history([
            {"role": "assistant", "content": "Dạ, Thầy vui lòng chờ một chút để em soạn phiếu ạ."}
        ])
        self.assertIn("chưa kích hoạt được công cụ", san[0]["content"])

        # 5. Smart recent friend disambiguation & targetId email normalization
        with self._patched_qgroups_fixture():
            hist = [
                {"role": "user", "content": "nhắn tin cho bạn hiệu với nội dung:hello"},
                {"role": "assistant", "content": "1. Hiệu Huỳnh Hồ Hiệu (hieuhhh2228@ut.edu.vn) 2. Hieu Huynh"},
                {"role": "user", "content": "Hồ Hiệu"},
                {"role": "assistant", "content": "Dạ, em đã gửi tin nhắn hello đến Hiệu Huỳnh Hồ Hiệu rồi ạ."},
            ]
            ctx = {"userEmail": "avanimechannel@gmail.com", "currentScreen": "qgroup"}
            recent = infer_recent_friend_from_history("avanimechannel@gmail.com", hist)
            self.assertIsNotNone(recent)
            self.assertEqual(recent["email"], "hieuhhh2228@ut.edu.vn")
            ctx["_recentQGroupFriend"] = recent

            # call_huddle with short "Hiệu" right after messaging Hồ Hiệu -> auto resolves without asking 1-2 again
            huddle_payload = {"targetName": "Hiệu"}
            err_h = validate_virtual_hands_call("call_huddle", "Hiệu", huddle_payload, "bật voice cho anh nói chuyện với hiệu", ctx)
            self.assertIsNone(err_h)
            self.assertEqual(huddle_payload.get("targetId"), recent["id"])

            # unfriend with short "Hiệu" right after messaging -> asks 1-sentence confirmation instead of blind delete or 1-2 list
            unf_payload = {"targetId": recent["id"], "targetEmail": recent["email"], "targetName": recent["name"]}
            err_u = validate_virtual_hands_call("unfriend", "Hiệu", unf_payload, "xóa kết bạn với Hiệu", ctx)
            self.assertIsNotNone(err_u)
            self.assertEqual(err_u["error"], "AMBIGUOUS_FRIEND_TARGET")
            self.assertIn("Có phải Thầy muốn hủy kết bạn", err_u["hint"])

            # unfriend confirmation ("đúng rồi") -> passes immediately
            err_u_ok = validate_virtual_hands_call("unfriend", "", {}, "đúng rồi", ctx)
            self.assertIsNone(err_u_ok)

            # email passed as targetId in send_qgroup_message -> normalized to dm-...
            msg_payload = {"targetId": "hieuhhh2228@ut.edu.vn", "targetName": "Hiệu Huỳnh Hồ Hiệu", "message": "hello"}
            err_m = validate_virtual_hands_call("send_qgroup_message", "", msg_payload, "nhắn cho Hồ Hiệu", ctx)
            self.assertIsNone(err_m)
            self.assertEqual(msg_payload["targetId"], recent["id"])

    def test_25_auto_manifest_batch_split_and_multistep_tools(self):
        """Verify 2-tier system UI map, lookup_ui_addresses tool, batch-split guard, uiSnapshot & 120s wait_for."""
        from src.copilot_context_broker import (
            get_screen_ui_manifest,
            get_system_zone_map_summary,
            validate_virtual_hands_call,
        )
        from src.copilot_agent import MAX_AGENT_STEPS, _build_agent_system_instruction
        from src.copilot_tools import READ_TOOLS, get_copilot_tool_declarations

        with self._patched_qgroups_fixture():
            # 1a. Tier 1: System-wide zone tree covers all lecturer screens compactly
            tier1 = get_system_zone_map_summary()
            self.assertIn("TẦNG 1 — BẢN ĐỒ ĐƯỜNG ĐI TOÀN HỆ THỐNG", tier1)
            for scr in ("dashboard", "upload", "generate", "review", "bank", "qgroup", "forum", "support"):
                self.assertIn(f"[{scr}]", tier1)

            # 1b. Tier 2: Auto UI manifest includes 100% registered non-heading elements of active screen
            manifest = get_screen_ui_manifest("generate", "cấu hình đề thi")
            self.assertIn("TẦNG 2 — ĐỊA CHỈ UI CHI TIẾT ĐÃ NẠP SẴN", manifest)
            self.assertIn("generate", manifest)
            import json as _json
            with open(os.path.join(ROOT_DIR, "src", "config", "quantaUIAddressMap.json"), encoding="utf-8") as _f:
                _amap = _json.load(_f)
            _gen_ids = [
                k for k, v in _amap["elements"].items()
                if _amap["zones"].get(v.get("zone", ""), {}).get("screen") == "generate" and v.get("type") != "heading"
            ]
            for _gid in _gen_ids:
                self.assertIn(f"  * {_gid} ", manifest, f"Screen element {_gid} was truncated out of auto manifest!")

            # 1c. Tier 2 Magnifier: lookup_ui_addresses finds distant screen elements by semantic query
            self.assertIn("lookup_ui_addresses", READ_TOOLS)
            res_lookup = asyncio.run(
                execute_copilot_tool(
                    "lookup_ui_addresses",
                    {"query": "tên trường in trên đề"},
                    {"currentScreen": "dashboard"},
                    "tìm ô tên trường",
                )
            )
            found_ids = [el["id"] for el in res_lookup["result"].get("elements", [])]
            self.assertIn("qbank-header-university-input", found_ids)
            top_el = next(el for el in res_lookup["result"]["elements"] if el["id"] == "qbank-header-university-input")
            self.assertEqual(top_el["screen"], "bank")

            # 2. Aggregate "toàn bộ nhóm" without targetId triggers BATCH_SPLIT_REQUIRED
            ctx = {"userEmail": "avanimechannel@gmail.com", "currentScreen": "qgroup"}
            err_batch = validate_virtual_hands_call(
                "send_qgroup_message",
                "toàn bộ nhóm",
                {"targetName": "toàn bộ nhóm", "message": "Chúc mừng tuần mới"},
                "gửi tin nhắn tới toàn bộ nhóm",
                ctx,
            )
            self.assertIsNotNone(err_batch)
            self.assertEqual(err_batch["error"], "BATCH_SPLIT_REQUIRED")

            # 3. _build_agent_system_instruction includes Tier 1 map and consumes live uiSnapshot
            sys_prompt = _build_agent_system_instruction(
                {
                    "currentScreen": "review",
                    "uiSnapshot": {
                        "global": {
                            "activeBookId": "tb-999",
                            "activeBookName": "Giáo trình Giải tích",
                            "totalQuestions": 15,
                        }
                    },
                },
                user_message="xuất đề ngay",
                history=[],
            )
            self.assertIn("TẦNG 1 — BẢN ĐỒ ĐƯỜNG ĐI TOÀN HỆ THỐNG", sys_prompt)
            self.assertIn("tb-999", sys_prompt)
            self.assertIn("Giáo trình Giải tích", sys_prompt)
            self.assertIn("15 câu", sys_prompt)
            self.assertGreaterEqual(MAX_AGENT_STEPS, 10)

            # 4. execute_virtual_hands schema advertises set_value, select_item, wait_for (up to 120000ms)
            decls = get_copilot_tool_declarations()
            vh_decl = next((f for f in decls.function_declarations if f.name == "execute_virtual_hands"), None)
            self.assertIsNotNone(vh_decl)
            action_desc = vh_decl.parameters.properties["actionType"].description
            for prim in ("set_value", "select_item", "wait_for"):
                self.assertIn(prim, action_desc)
            timeout_desc = vh_decl.parameters.properties["payload"].properties["timeoutMs"].description
            self.assertIn("Mặc định 0", timeout_desc)

    def test_26_long_term_memory_3_layers_and_recovery_prompt(self):
        """Verify 3-layer Long-Term Memory tools (save/forget/search_history + rolling summary) and semi-supervised recovery prompt."""
        import asyncio
        import sqlite3
        from src.copilot_tools import READ_TOOLS
        from src.copilot_tool_executor import execute_copilot_tool
        from src.copilot_agent import _build_agent_system_instruction, _sanitize_agent_history

        self.assertIn("search_chat_history", READ_TOOLS)
        self.assertIn("save_user_memory", READ_TOOLS)
        self.assertIn("forget_user_memory", READ_TOOLS)

        uid = "e2e-memory-v2-user"
        ctx = {"currentScreen": "generate", "userId": uid}

        # 1. Layer 3: Active save_user_memory
        save_res = asyncio.run(
            execute_copilot_tool(
                "save_user_memory",
                {
                    "note": "Môn Giải tích luôn ưu tiên câu hỏi có ứng dụng thực tế và không dùng câu quá đánh đố",
                    "subject": "Giải tích 2",
                    "pedagogical_style": "Chặt chẽ, có ví dụ minh họa",
                    "preferred_difficulty": "Trung bình - Khá",
                },
                ctx,
                "nhớ giúp anh quy ước ra đề Giải tích",
            )
        )
        self.assertEqual(save_res["result"]["status"], "saved")

        # 2. Layer 2: search_chat_history retrieves older stored message cleanly
        conn = sqlite3.connect("services/ai-service/data/ai.db")
        try:
            conn.execute("DELETE FROM copilot_messages WHERE user_id = ?", (uid,))
            conn.execute(
                "INSERT INTO copilot_messages (id, user_id, role, content, screen, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (
                    "mem-msg-1",
                    uid,
                    "user",
                    "Tuần trước chúng ta bàn về đề thi Giải tích 2 mã đề 204 với câu tích phân bội ba",
                    "bank",
                    "2026-11-20 08:30:00",
                ),
            )
            conn.commit()
        finally:
            conn.close()

        search_res = asyncio.run(
            execute_copilot_tool(
                "search_chat_history",
                {"query": "mã đề 204 tích phân", "limit": 5},
                ctx,
                "tìm lại đoạn chat đề 204",
            )
        )
        self.assertGreaterEqual(search_res["result"]["totalMatched"], 1)
        self.assertIn("204", search_res["result"]["messages"][0]["content"])

        # 3. Verify _build_agent_system_instruction surfaces conversation_summary, long-term notes, and recovery protocol
        prompt = _build_agent_system_instruction(
            ctx,
            academic_memory={
                "subject_areas": ["Giải tích 2"],
                "pedagogical_style": "Chặt chẽ",
                "preferred_difficulty": "Trung bình - Khá",
                "custom_notes": ["Luôn ưu tiên ứng dụng thực tế"],
                "conversation_summary": "- Đã thống nhất dùng giáo trình Giải tích 2 cho đề giữa kỳ",
            },
            user_message="tiếp tục",
            history=[],
        )
        self.assertIn("TÓM TẮT MẠCH HỘI THOẠI TRƯỚC ĐÓ", prompt)
        self.assertIn("Giải tích 2 cho đề giữa kỳ", prompt)
        self.assertIn("QUANTA_INCIDENT_RECOVERY", prompt)
        self.assertIn("save_user_memory", prompt)

        # 4. Verify short-term window widened to 12 messages and Layer 3 forget removes note
        fake_hist = [{"role": "user", "content": f"msg-{i}"} for i in range(15)]
        self.assertEqual(len(_sanitize_agent_history(fake_hist)), 12)

        forget_res = asyncio.run(
            execute_copilot_tool(
                "forget_user_memory",
                {"query": "đánh đố", "reset_style": True},
                ctx,
                "quên ghi chú về câu đánh đố đi",
            )
        )
        self.assertEqual(forget_res["result"]["status"], "updated")
        self.assertGreaterEqual(forget_res["result"]["removedCount"], 1)

    def test_27_preflight_target_existence_honesty_and_doc_privacy(self):
        """Kiểm tra tiền kiểm tồn tại đích (chưa kết bạn/không có nhóm -> chặn trước), bảo mật giáo trình riêng tư, quy tắc Liêm & 4-Step snapshot."""
        from src.copilot_agent import _build_agent_system_instruction, verify_and_sanitize_reply
        from src.copilot_tool_executor import execute_copilot_tool, _can_access_document

        with self._patched_qgroups_fixture():
            ctx = {"userEmail": "avanimechannel@gmail.com", "userId": "usr-gg-acb96186", "currentScreen": "qgroup"}

            async def _run_checks():
                # 1. Hủy kết bạn với người CHƯA kết bạn -> chặn ngay với FRIEND_NOT_FOUND
                res_unf = await execute_copilot_tool(
                    "execute_virtual_hands",
                    {
                        "targetScreen": "qgroup",
                        "intentSummary": "Hủy kết bạn với Người Lạ 999",
                        "actionType": "unfriend",
                        "targetName": "Người Lạ 999",
                        "payload": {"targetName": "Người Lạ 999"},
                    },
                    ctx,
                    "xóa kết bạn với Người Lạ 999",
                )
                self.assertIsNone(res_unf.get("action"))
                self.assertEqual(res_unf["result"].get("error"), "FRIEND_NOT_FOUND")

                # 2. Nhắn tin tới bạn/nhóm không tồn tại -> chặn QGROUP_TARGET_NOT_FOUND
                res_msg = await execute_copilot_tool(
                    "execute_virtual_hands",
                    {
                        "targetScreen": "qgroup",
                        "intentSummary": "Nhắn cho Không Tồn Tại",
                        "actionType": "send_qgroup_message",
                        "payload": {"targetName": "Không Tồn Tại XYZ", "message": "hello"},
                    },
                    ctx,
                    "nhắn cho Không Tồn Tại XYZ",
                )
                self.assertIsNone(res_msg.get("action"))
                self.assertEqual(res_msg["result"].get("error"), "QGROUP_TARGET_NOT_FOUND")

                # 3. Rời nhóm không tham gia -> chặn GROUP_NOT_FOUND
                res_leave = await execute_copilot_tool(
                    "execute_virtual_hands",
                    {
                        "targetScreen": "qgroup",
                        "intentSummary": "Rời nhóm Ảo",
                        "actionType": "leave_group",
                        "payload": {"groupName": "Nhóm Ảo Không Có"},
                    },
                    ctx,
                    "rời nhóm Ảo Không Có",
                )
                self.assertIsNone(res_leave.get("action"))
                self.assertEqual(res_leave["result"].get("error"), "GROUP_NOT_FOUND")

                # 4. send_friend_request khi đã là bạn bè -> chặn ALREADY_FRIENDS
                res_already = await execute_copilot_tool(
                    "execute_virtual_hands",
                    {
                        "targetScreen": "qgroup",
                        "intentSummary": "Kết bạn với Hieu Huynh",
                        "actionType": "send_friend_request",
                        "payload": {"targetEmail": "hieuhieu22112005@gmail.com", "targetName": "Hieu Huynh"},
                    },
                    ctx,
                    "kết bạn với Hieu Huynh",
                )
                self.assertIsNone(res_already.get("action"))
                self.assertEqual(res_already["result"].get("error"), "ALREADY_FRIENDS")

                # 5. list_documents đếm vượt trần 40 cũ & _can_access_document chặn khách đọc sách riêng tư
                docs_res = await execute_copilot_tool("list_documents", {"include_shared": True}, ctx, "liệt kê sách")
                self.assertGreater(docs_res["result"].get("count", 0), 40)

            asyncio.run(_run_checks())

        # 6. Tiền kiểm bảo trì phân hệ (giả lập forum_enabled=False)
        from unittest.mock import patch
        from src.copilot_context_broker import validate_virtual_hands_call
        with patch("src.copilot_context_broker._get_system_feature_flags", return_value={"forum_enabled": False}):
            maint_err = validate_virtual_hands_call(
                "post_forum",
                "",
                {"title": "Thử đăng bài", "content": "Nội dung"},
                "đăng bài lên diễn đàn",
                {"userEmail": "avanimechannel@gmail.com", "userRole": "lecturer"},
                target_screen="forum",
            )
            self.assertIsNotNone(maint_err)
            self.assertEqual(maint_err.get("error"), "MODULE_IN_MAINTENANCE")

        # 5. Quyền riêng tư giáo trình: guest hoặc user khác không thể truy cập sách is_shared=False của người khác
        private_doc = {"id": "tb-priv", "user_id": "usr-other", "is_shared": 0}
        self.assertFalse(_can_access_document(private_doc, "guest-copilot", ""))
        self.assertFalse(_can_access_document(private_doc, "usr-gg-acb96186", "avanimechannel@gmail.com"))
        self.assertTrue(_can_access_document(private_doc, "usr-other", ""))
        self.assertTrue(_can_access_document({"id": "tb-pub", "user_id": "usr-other", "is_shared": 1}, "guest-copilot", ""))

        # 6. Verifier không cắt oan câu nhắn tin/kết bạn có nhắc gmail/email, chỉ chặn gửi file/đề thi qua email
        qgroup_msg_reply = verify_and_sanitize_reply(
            "Dạ em đang gửi tin nhắn tới bạn Hieu Huynh (hieuhieu22112005@gmail.com) ạ.",
            [],
            "nhắn tin với Hieu Huynh đi",
        )
        self.assertIn("Hieu Huynh", qgroup_msg_reply)

        # 7. Prompt chứa quy tắc Trung thực/Liêm/Đính chính (#17) và dữ liệu 4-Step từ uiSnapshot
        prompt = _build_agent_system_instruction(
            {
                "currentScreen": "generate",
                "uiSnapshot": {
                    "step1_upload": {"activeTab": "my", "myBooksCount": 3},
                    "step2_generate": {"selectedBook": "tb-079", "selectedBookName": "HH2-1.pdf", "totalQuestions": 20},
                    "step3_review": {"totalQuestions": 20, "approvedCount": 5},
                    "step4_bank": {"viewMode": "preview_paper", "examCodeCount": 4},
                },
            },
            academic_memory={},
            user_message="kiểm tra tiến độ",
            history=[],
        )
        self.assertIn("TRUNG THỰC", prompt)
        self.assertIn("HH2-1.pdf", prompt)
        self.assertIn("TRẠNG THÁI BƯỚC 1", prompt)
        self.assertIn("TRẠNG THÁI BƯỚC 4", prompt)

    def test_28_full_4step_virtual_hand_chain(self):
        from src.copilot_agent import ensure_full_4step_virtual_hand_chain

        exam_gen_act = {
            "type": "virtual_hands",
            "data": {
                "targetScreen": "generate",
                "actionType": "exam_generation",
                "intentSummary": "Sinh 5 câu từ HH2-1.pdf",
                "payload": {"bookName": "HH2-1.pdf", "count": 5},
            },
        }

        # 1. Yêu cầu chỉ sinh đề (không nhắc 4 bước / duyệt / xuất) -> giữ nguyên 1 action
        single_chain = ensure_full_4step_virtual_hand_chain(
            [exam_gen_act],
            "tạo 5 câu hỏi trắc nghiệm từ sách HH2-1.pdf chương 1",
        )
        self.assertEqual(len(single_chain), 1)
        self.assertEqual(single_chain[0]["data"]["actionType"], "exam_generation")

        # 2. Yêu cầu full 4 bước + xuất file Word nhưng LLM chỉ gọi exam_generation -> tự động nối đủ 5 action
        full_chain = ensure_full_4step_virtual_hand_chain(
            [exam_gen_act],
            "chạy full 4 bước tạo 5 câu hỏi trắc nghiệm từ sách HH2-1.pdf, chương 1, tỷ lệ Bloom mặc định, xuất file Word",
        )
        types = [a["data"]["actionType"] for a in full_chain]
        self.assertEqual(
            types,
            ["exam_generation", "wait_for", "review_workspace_action", "wait_for", "manage_question_bank"],
        )
        self.assertEqual(full_chain[1]["data"]["payload"]["waitScreen"], "review")
        self.assertEqual(full_chain[2]["data"]["payload"]["reviewAction"], "proceed_to_bank")
        self.assertEqual(full_chain[3]["data"]["payload"]["waitScreen"], "bank")
        self.assertEqual(full_chain[4]["data"]["payload"]["format"], "docx")

        # 3. LLM gọi nhảy cóc [exam_generation, manage_question_bank(pdf)] -> chèn đủ wait_for/proceed ở đúng thứ tự trước export
        skip_chain = ensure_full_4step_virtual_hand_chain(
            [
                exam_gen_act,
                {
                    "type": "virtual_hands",
                    "data": {
                        "targetScreen": "bank",
                        "actionType": "manage_question_bank",
                        "payload": {"bankAction": "export", "format": "pdf"},
                    },
                },
            ],
            "tạo đề rồi xuất pdf giúp anh",
        )
        skip_types = [a["data"]["actionType"] for a in skip_chain]
        self.assertEqual(
            skip_types,
            ["exam_generation", "wait_for", "review_workspace_action", "wait_for", "manage_question_bank"],
        )
        self.assertEqual(skip_chain[3]["data"]["payload"]["selector"], '[data-testid="qbank-header-export-pdf-btn"]')
        self.assertEqual(skip_chain[4]["data"]["payload"]["format"], "pdf")

        from src.copilot_agent import _is_ui_exam_workflow_intent
        self.assertTrue(_is_ui_exam_workflow_intent("chạy full 4 bước tạo 5 câu hỏi trắc nghiệm từ sách HH2-1.pdf, chương 1, tỷ lệ Bloom mặc định, xuất file Word"))
        self.assertTrue(_is_ui_exam_workflow_intent("[QUANTA_INCIDENT_RECOVERY] Lỗi Bước exam_generation: generate-exam-start-btn"))
        self.assertFalse(_is_ui_exam_workflow_intent("gợi ý vài câu hỏi trắc nghiệm ngắn ngay trong khung chat giúp anh"))

    def test_29_chat_stability_cooldown_and_prompt_diet(self):
        """Kiểm tra Prompt Diet (Tầng 2 theo nhu cầu), Casual Fast-Path, Model 429 Cooldown + retry=None, và không ghi rác DB khi stream lỗi."""
        from types import SimpleNamespace
        from unittest.mock import patch
        from src.copilot_agent import (
            _generate_step_with_fallback,
            _is_casual_chat_intent,
            clear_model_cooldowns,
        )
        from src.copilot_context_broker import build_proactive_ui_context

        # 1. Casual intent detection
        self.assertTrue(_is_casual_chat_intent("chào em"))
        self.assertTrue(_is_casual_chat_intent("làm 1 bài thơ vui tặng sinh viên"))
        self.assertFalse(_is_casual_chat_intent("chạy full 4 bước tạo 5 câu hỏi trắc nghiệm từ sách HH2-1.pdf"))
        self.assertFalse(_is_casual_chat_intent("mở diễn đàn giúp anh"))
        self.assertFalse(_is_casual_chat_intent("tìm giáo trình Giải tích"))
        self.assertFalse(_is_casual_chat_intent("xem tin nhắn Q-Group"))

        # 2. Prompt Diet: bỏ TẦNG 2 khi chat xã giao, giữ TẦNG 1, và nạp TẦNG 2 khi có thao tác UI chi tiết
        with self._patched_qgroups_fixture():
            casual_ctx = build_proactive_ui_context("chào em, hôm nay thế nào?", {"currentScreen": "generate"}, history=[])
            self.assertIn("TẦNG 1 — BẢN ĐỒ ĐƯỜNG ĐI TOÀN HỆ THỐNG", casual_ctx)
            self.assertNotIn("TẦNG 2 — ĐỊA CHỈ UI CHI TIẾT ĐÃ NẠP SẴN", casual_ctx)
            self.assertLess(len(casual_ctx), 8000)

            ui_ctx = build_proactive_ui_context("bấm nút bắt đầu sinh đề trên giao diện", {"currentScreen": "generate"}, history=[])
            self.assertIn("TẦNG 2 — ĐỊA CHỈ UI CHI TIẾT ĐÃ NẠP SẴN", ui_ctx)

        # 3. _generate_step_with_fallback truyền retry=None và ghi nhớ cooldown 429 PerDay
        clear_model_cooldowns()
        called_models = []
        seen_retry_opts = []

        class FakeModel:
            def __init__(self, model_name, **kwargs):
                self.model_name = model_name

            def generate_content(self, contents=None, request_options=None):
                called_models.append(self.model_name)
                seen_retry_opts.append(request_options)
                if self.model_name == "gemini-2.5-flash":
                    raise RuntimeError("429 Quota exceeded: GenerateRequestsPerDayPerProjectPerModel-FreeTier limit: 20")
                return SimpleNamespace(text="OK from fallback")

        fake_gen = SimpleNamespace(
            model=True,
            model_name="gemini-2.5-flash",
            api_keys=["fake-k1"],
            current_key_idx=0,
            _get_active_key=lambda: "fake-k1",
            _rotate_key=lambda: "fake-k1",
        )
        try:
            with patch("src.copilot_agent.genai.configure"), patch(
                "src.copilot_agent.genai.GenerativeModel", side_effect=FakeModel
            ):
                r1 = _generate_step_with_fallback(fake_gen, "sys", [{"role": "user", "parts": ["hi"]}], None)
                self.assertEqual(r1.text, "OK from fallback")
                self.assertEqual(called_models, ["gemini-2.5-flash", "gemini-flash-latest"])
                self.assertTrue(all(isinstance(opt, dict) and opt.get("retry") is None for opt in seen_retry_opts))

                # Reset model_name về gemini-2.5-flash và gọi lượt 2: phải bỏ qua gemini-2.5-flash do đang cooldown!
                fake_gen.model_name = "gemini-2.5-flash"
                called_models.clear()
                r2 = _generate_step_with_fallback(fake_gen, "sys", [{"role": "user", "parts": ["hi2"]}], None)
                self.assertEqual(r2.text, "OK from fallback")
                self.assertEqual(called_models, ["gemini-flash-latest"])
        finally:
            clear_model_cooldowns()

        # 4. /ai/chat/stream không được lưu câu lỗi rác xuống DB khi stream chết trước sự kiện 'done'
        uid = f"e2e-stream-err-{int(time.time() * 1000)}"

        async def _broken_stream(**kwargs):
            yield {"type": "status", "status": "thinking", "message": "Đang phân tích..."}
            raise RuntimeError("Simulated Gemini outage mid-stream")

        try:
            with patch("src.main.generator.chat_with_copilot_stream", side_effect=_broken_stream):
                resp = self.client.post(
                    "/ai/chat/stream",
                    headers={"X-User-Email": uid},
                    json={"message": "thử stream gãy giữa chừng", "context": {"currentScreen": "dashboard"}},
                )
                self.assertEqual(resp.status_code, 200)

            hist = self.client.get("/ai/chat/history", headers={"X-User-Email": uid})
            self.assertEqual(hist.status_code, 200)
            msgs = hist.json().get("messages", [])
            self.assertEqual(msgs, [])
        finally:
            self.client.delete("/ai/chat/history", headers={"X-User-Email": uid})

    def test_30_comprehensive_quanta_hardening(self):
        """Regression guard for Waves 1-2: casual intent, double-dot, memory noise, verifier, 4-step export, metric card, Q-Group broadcast, workspace export."""
        from src.copilot_agent import (
            _format_user_display_name,
            _is_casual_chat_intent,
            ensure_full_4step_virtual_hand_chain,
        )
        from src.copilot_memory import _clean_summary_text, _is_recovery_noise
        from src.copilot_context_broker import validate_virtual_hands_call

        # 1. _is_casual_chat_intent: short commands must NEVER strip tools
        for cmd in [
            "chốt và xuất file luôn đi",
            "ok",
            "Làm đi",
            "em chưa làm mà",
            "tất cả mọi người luônm",
        ]:
            self.assertFalse(_is_casual_chat_intent(cmd), f"Command wrongly classified as casual: {cmd}")
        for greeting in ["chào quanta", "cảm ơn em"]:
            self.assertTrue(_is_casual_chat_intent(greeting), f"Greeting wrongly excluded: {greeting}")

        # 2. Honorific double-dot prevention
        self.assertEqual(_format_user_display_name("ThS.", "Ho Anh Vu"), "ThS. Ho Anh Vu")
        self.assertEqual(_format_user_display_name("ThS.", "ThS.. Ho Anh Vu"), "ThS. Ho Anh Vu")

        # 3. Memory summary sanitization & recovery noise filter
        cleaned = _clean_summary_text("Tóm tắt học thuật [[FOLLOWUPS: a | b | c]]")
        self.assertEqual(cleaned, "Tóm tắt học thuật")
        self.assertNotIn("FOLLOWUPS", cleaned)
        self.assertTrue(_is_recovery_noise("[QUANTA_INCIDENT_RECOVERY] 502 Bad Gateway"))
        self.assertTrue(_is_recovery_noise("🛠️ [Bán theo dõi] Quanta vừa phát hiện sự cố"))
        self.assertFalse(_is_recovery_noise("Tạo đề thi Chương 1 gồm 10 câu"))

        # 4. Deterministic verifier: raw JSON blocks, fake export links, zero-action lies
        fake_reply = (
            "Em đã xuất xong tại [Tải file](https://example.com/api/v1/ai/chat/exports/fake.docx)\n"
            '```action:export_docx\n{"title": "fake"}\n```'
        )
        sanitized = verify_and_sanitize_reply(fake_reply, [], "chốt và xuất file luôn đi")
        self.assertNotIn("/api/v1/ai/chat/exports/fake.docx", sanitized)
        self.assertNotIn("```action:export_docx", sanitized)

        hallucinated = verify_and_sanitize_reply(
            "Dạ em đã gửi tin nhắn Q-Group cho tất cả mọi người thành công rồi ạ!",
            [],
            "nhắn tin cho mọi người trên qgroup",
        )
        self.assertNotIn("thành công rồi", hallucinated)

        # 5. ensure_full_4step_virtual_hand_chain: proceed_to_bank -> wait_for(bank) -> export
        chained = ensure_full_4step_virtual_hand_chain(
            [
                {
                    "type": "virtual_hands",
                    "data": {
                        "actionType": "review_workspace_action",
                        "targetScreen": "review",
                        "payload": {"reviewAction": "proceed_to_bank"},
                    },
                },
                {
                    "type": "virtual_hands",
                    "data": {
                        "actionType": "manage_question_bank",
                        "targetScreen": "bank",
                        "payload": {"bankAction": "export", "format": "pdf"},
                    },
                },
            ],
            "duyệt xong sang bước 4 xuất PDF",
        )
        wait_acts = [
            a for a in chained if (a.get("data") or {}).get("actionType") == "wait_for"
        ]
        self.assertTrue(
            any(
                ((a.get("data") or {}).get("payload") or {}).get("waitScreen") == "bank"
                and "qbank-header-export-pdf-btn"
                in str(((a.get("data") or {}).get("payload") or {}).get("selector") or "")
                for a in wait_acts
            )
        )

        # 6. DISPLAY_METRIC_CARD includes 'data' key
        with patch("src.copilot_tool_executor._db_query", return_value=[]):
            metric_res = asyncio.run(
                execute_copilot_tool(
                    "get_platform_metrics",
                    {"metric_type": "system_overview"},
                    {"userEmail": "test@example.com"},
                    "xem thống kê hệ thống",
                )
            )
        self.assertEqual((metric_res.get("action") or {}).get("type"), "DISPLAY_METRIC_CARD")
        self.assertIn("data", metric_res.get("action") or {})
        self.assertIsInstance((metric_res.get("action") or {}).get("data"), dict)

        # 7. send_friend_request validation handles targetEmail without KeyError
        with patch(
            "src.copilot_context_broker.get_user_qgroup_entities",
            return_value={
                "friends": [],
                "channels": [],
                "received_requests": [],
                "sent_requests": [],
            },
        ):
            val_res = validate_virtual_hands_call(
                "send_friend_request",
                "Đồng Nghiệp",
                {"targetEmail": "colleague@example.com", "targetName": "Đồng Nghiệp"},
                "kết bạn với colleague@example.com",
                {"userEmail": "lecturer@example.com", "featureFlags": {"qgroup_enabled": True}},
                "qgroup",
            )
        self.assertTrue(val_res is None or isinstance(val_res, dict))

        # 8. broadcast_qgroup_message expands into multiple send_qgroup_message actions
        with patch(
            "src.copilot_context_broker.validate_virtual_hands_call",
            return_value=None,
        ), patch(
            "src.copilot_tool_executor.get_user_qgroup_entities",
            return_value={
                "friends": [
                    {"id": "f-1", "email": "f1@example.com", "name": "GV Một"},
                    {"id": "f-2", "email": "f2@example.com", "name": "GV Hai"},
                ],
                "channels": [{"id": "g-1", "name": "Nhóm CNTT"}],
            },
        ), patch(
            "src.copilot_tool_executor._resolve_verified_user_profile",
            return_value={
                "user_id": "u-test",
                "email": "lecturer@example.com",
                "full_name": "Giảng Viên",
                "academic_title": "ThS.",
                "university": "UTH",
                "faculty": "CNTT",
                "owner_ids": ["u-test"],
            },
        ):
            bcast_res = asyncio.run(
                execute_copilot_tool(
                    "execute_virtual_hands",
                    {
                        "actionType": "broadcast_qgroup_message",
                        "targetScreen": "qgroup",
                        "payload": {"scope": "all", "message": "Chào mọi người!"},
                    },
                    {"userEmail": "lecturer@example.com"},
                    "nhắn tất cả mọi người Chào mọi người!",
                )
            )
        bcast_actions = bcast_res.get("actions") or []
        self.assertEqual(len(bcast_actions), 3)
        self.assertTrue(all((a.get("data") or {}).get("actionType") == "send_qgroup_message" for a in bcast_actions))

        # 9. export_questions_docx resolves context.workspaceQuestions and writes real file
        exp_res = asyncio.run(
            execute_copilot_tool(
                "export_questions_docx",
                {"title": "De Test Workspace Quanta", "useWorkspace": True},
                {
                    "userEmail": "lecturer@example.com",
                    "workspaceQuestions": SAMPLE_QUESTIONS,
                },
                "chốt và xuất file luôn đi",
            )
        )
        exp_act = exp_res.get("action") or {}
        self.assertEqual(exp_act.get("type"), "export_docx")
        exp_data = exp_act.get("data") or {}
        self.assertGreaterEqual(exp_data.get("questionCount", 0), 1)
        exp_dl_url = exp_data.get("downloadUrl") or ""
        self.assertIn("/api/v1/ai/chat/exports/", exp_dl_url)
        disk_name = exp_dl_url.rsplit("/", 1)[-1] or exp_data.get("fileName") or ""
        if disk_name:
            disk_path = os.path.join(CHAT_EXPORTS_DIR, disk_name)
            self.assertTrue(os.path.exists(disk_path))
            try:
                os.remove(disk_path)
            except OSError:
                pass

        # 10. _generate_step_with_fallback falls back cleanly on 404 (new AQ keys restricting gemini-2.5-flash)
        from src.copilot_agent import _generate_step_with_fallback, clear_model_cooldowns

        clear_model_cooldowns()
        visited_pairs = []

        class FakeModel404:
            def __init__(self, model_name, **kwargs):
                self.model_name = model_name

            def generate_content(self, contents=None, request_options=None):
                visited_pairs.append((self.model_name, fake_pool.current_key_idx))
                if self.model_name in ("gemini-2.5-flash", "gemini-flash-latest"):
                    raise RuntimeError("404 models/gemini-2.5-flash is no longer available to new users")
                if self.model_name == "gemini-3-flash-preview":
                    raise RuntimeError("503 Service Unavailable: overloaded")
                return SimpleNamespace(text="OK 3.5 lite")

        fake_pool = SimpleNamespace(
            model=True,
            model_name="gemini-2.5-flash",
            api_keys=["old-k", "aq-new-k"],
            current_key_idx=0,
            _get_active_key=lambda: fake_pool.api_keys[fake_pool.current_key_idx],
            _rotate_key=lambda: setattr(fake_pool, "current_key_idx", (fake_pool.current_key_idx + 1) % 2) or fake_pool.api_keys[fake_pool.current_key_idx],
        )
        try:
            with patch("src.copilot_agent.genai.configure"), patch(
                "src.copilot_agent.genai.GenerativeModel", side_effect=FakeModel404
            ):
                res404 = _generate_step_with_fallback(fake_pool, "sys", [{"role": "user", "parts": ["hi"]}], None)
                self.assertEqual(res404.text, "OK 3.5 lite")
                # 503 on gemini-3-flash-preview must cool down globally across all keys (attempted once, not twice)
                preview_attempts = [p for p in visited_pairs if p[0] == "gemini-3-flash-preview"]
                self.assertEqual(len(preview_attempts), 1)
                self.assertTrue(any(p[0] == "gemini-3.5-flash-lite" for p in visited_pairs))
        finally:
            clear_model_cooldowns()

        # 11. Parallel Round-Robin key spread, bounded 100-key probe cap & dynamic .env hot-reload
        import tempfile, threading
        from src.generator import QuestionGenerator, MAX_KEY_PROBES_PER_MODEL

        with tempfile.NamedTemporaryFile("w", suffix=".env", delete=False, encoding="utf-8") as tf:
            tf.write("GEMINI_API_KEYS=k1,k2,k3\n")
            tmp_env_path = tf.name
        try:
            g = QuestionGenerator.__new__(QuestionGenerator)
            g._env_path = tmp_env_path
            g._keys_lock = threading.Lock()
            g._rr_cursor = 0
            g._last_env_check = 0.0
            g._last_env_mtime = 0.0
            g.api_keys = ["k1", "k2", "k3"]
            g._loaded_keys_snapshot = ["k1", "k2", "k3"]
            g.current_key_idx = 0
            g.api_key = "k1"
            g.model_name = "gemini-2.5-flash"

            # Hot-reload picks up new keys appended to .env
            with open(tmp_env_path, "w", encoding="utf-8") as tf2:
                tf2.write("GEMINI_API_KEYS=" + ",".join([f"dyn-{i}" for i in range(15)]) + "\n")
            os.utime(tmp_env_path, (time.time() + 5, time.time() + 5))
            keys1, s1 = g.acquire_key_ring()
            keys2, s2 = g.acquire_key_ring()
            keys3, s3 = g.acquire_key_ring()
            self.assertEqual(len(keys1), 15)
            self.assertEqual([s1, s2, s3], [0, 1, 2])

            # Bounded probe cap prevents 15x/100x stalls on a 404 model
            clear_model_cooldowns()
            tried_25 = []

            class FakeManyKeys:
                def __init__(self, model_name, **kwargs):
                    self.model_name = model_name

                def generate_content(self, contents=None, request_options=None):
                    if self.model_name in ("gemini-2.5-flash", "gemini-flash-latest", "gemini-3-flash-preview"):
                        tried_25.append(self.model_name)
                        raise RuntimeError("404 not found")
                    return SimpleNamespace(text="OK parallel")

            with patch("src.copilot_agent.genai.configure"), patch(
                "src.copilot_agent.genai.GenerativeModel", side_effect=FakeManyKeys
            ):
                ok_parallel = _generate_step_with_fallback(g, "sys", [{"role": "user", "parts": ["hi"]}], None)
                self.assertEqual(ok_parallel.text, "OK parallel")
                self.assertEqual(tried_25.count("gemini-2.5-flash"), MAX_KEY_PROBES_PER_MODEL)
        finally:
            clear_model_cooldowns()
            try:
                os.remove(tmp_env_path)
            except OSError:
                pass


if __name__ == "__main__":
    unittest.main(verbosity=2)
