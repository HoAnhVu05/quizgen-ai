# -*- coding: utf-8 -*-
import importlib
import importlib.util
import json
import os
import sys
import tempfile
import types
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
AI_SERVICE_ROOT = REPO_ROOT / "services" / "ai-service"
EXAM_SERVICE_ROOT = REPO_ROOT / "services" / "exam-service"

for p in (str(REPO_ROOT), str(AI_SERVICE_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)


def _has_pkg(mod_name: str) -> bool:
    try:
        return importlib.util.find_spec(mod_name) is not None
    except Exception:
        return False


def _stub_minimal_optional_deps() -> None:
    if not _has_pkg("google.genai"):
        genai_types_mod = types.ModuleType("google.genai.types")
        genai_types_mod.Type = SimpleNamespace(
            STRING="STRING",
            INTEGER="INTEGER",
            NUMBER="NUMBER",
            BOOLEAN="BOOLEAN",
            OBJECT="OBJECT",
            ARRAY="ARRAY",
        )
        genai_types_mod.Schema = lambda **kw: SimpleNamespace(**kw)
        genai_types_mod.FunctionDeclaration = lambda **kw: SimpleNamespace(**kw)
        genai_types_mod.Tool = lambda **kw: SimpleNamespace(**kw)
        genai_types_mod.Content = lambda **kw: SimpleNamespace(**kw)
        genai_types_mod.Part = lambda **kw: SimpleNamespace(**kw)
        genai_types_mod.FunctionResponse = lambda **kw: SimpleNamespace(**kw)
        new_genai_mod = types.ModuleType("google.genai")
        new_genai_mod.types = genai_types_mod
        sys.modules.setdefault("google.genai.types", genai_types_mod)
        sys.modules.setdefault("google.genai", new_genai_mod)
        google_pkg = sys.modules.setdefault("google", types.ModuleType("google"))
        google_pkg.genai = new_genai_mod
    if not _has_pkg("google.generativeai"):
        protos_ns = SimpleNamespace(
            Type=SimpleNamespace(
                STRING="STRING",
                INTEGER="INTEGER",
                NUMBER="NUMBER",
                BOOLEAN="BOOLEAN",
                OBJECT="OBJECT",
                ARRAY="ARRAY",
            ),
            Schema=lambda **kw: SimpleNamespace(**kw),
            FunctionDeclaration=lambda **kw: SimpleNamespace(**kw),
            Tool=lambda **kw: SimpleNamespace(**kw),
        )
        genai_client = types.ModuleType("google.generativeai.client")
        genai_types = types.ModuleType("google.generativeai.types")
        genai_mod = types.ModuleType("google.generativeai")
        genai_mod.configure = lambda **k: None
        genai_mod.GenerativeModel = mock.MagicMock()
        genai_mod.types = mock.MagicMock()
        genai_mod.protos = protos_ns
        genai_mod.client = genai_client
        sys.modules.setdefault("google.generativeai.client", genai_client)
        sys.modules.setdefault("google.generativeai.types", genai_types)
        sys.modules.setdefault("google.generativeai", genai_mod)
        google_pkg = sys.modules.setdefault("google", types.ModuleType("google"))
        google_pkg.generativeai = genai_mod
    if not _has_pkg("PIL"):
        pil_img = types.ModuleType("PIL.Image")
        pil_img.Image = object
        pil_pkg = types.ModuleType("PIL")
        pil_pkg.Image = pil_img
        sys.modules.setdefault("PIL.Image", pil_img)
        sys.modules.setdefault("PIL", pil_pkg)
    if not _has_pkg("defusedxml"):
        import xml.etree.ElementTree as std_et

        sys.modules.setdefault("defusedxml", SimpleNamespace(ElementTree=std_et))
        sys.modules.setdefault("defusedxml.ElementTree", std_et)
    if not _has_pkg("dotenv"):
        dotenv_mod = types.ModuleType("dotenv")
        dotenv_mod.load_dotenv = lambda *a, **k: False
        sys.modules.setdefault("dotenv", dotenv_mod)
    if not _has_pkg("httpx"):
        httpx_mod = types.ModuleType("httpx")
        httpx_mod.AsyncClient = mock.MagicMock()
        httpx_mod.Client = mock.MagicMock()
        sys.modules.setdefault("httpx", httpx_mod)


_stub_minimal_optional_deps()

from src import copilot_agent  # noqa: E402
from src.quanta_v3 import (  # noqa: E402
    FlowSessionStore,
    OpenAPIToolBridge,
    PlanExecutor,
    QUANTA_VERSION,
    V3_TOOLS,
    check_plan_preconditions,
    format_episodic_prompt_block,
    retrieve_episodic_examples,
    route_v3_tools_for_query,
    sanitize_ui_leaks,
)


def _load_exam_service_openapi() -> dict:
    """Nạp cô lập FastAPI app của `exam-service` qua namespace riêng để không đụng `sys.modules['src']`."""
    pkg_name = "exam_svc_v3_openapi_test"
    tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp_db.close()
    prev_db_url = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = f"sqlite:///{tmp_db.name}"

    epkg = types.ModuleType(pkg_name)
    epkg.__path__ = [str(EXAM_SERVICE_ROOT / "src")]
    epkg.__package__ = pkg_name
    sys.modules[pkg_name] = epkg
    try:
        exam_main = importlib.import_module(f"{pkg_name}.main")
        return exam_main.app.openapi()
    finally:
        exam_mod = sys.modules.get(f"{pkg_name}.main")
        if exam_mod is not None and hasattr(exam_mod, "engine"):
            try:
                exam_mod.engine.dispose()
            except Exception:
                pass
        for k in list(sys.modules.keys()):
            if k == pkg_name or k.startswith(f"{pkg_name}."):
                sys.modules.pop(k, None)
        if prev_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = prev_db_url
        try:
            Path(tmp_db.name).unlink(missing_ok=True)
        except PermissionError:
            pass


class TestQuantaV3UIWhitelistAndCatalog(unittest.TestCase):
    def test_sanitize_ui_leaks_catches_real_map_ids_and_zones(self):
        raw = (
            "Thầy/Cô hãy bấm `qgroup-header-mute-btn`, nút generate-exam-start-btn "
            "hoặc `aigen-config-start-btn` trong vùng (qgroup.chat_header) để thao tác nhé."
        )
        cleaned, leaked = sanitize_ui_leaks(raw)
        self.assertNotIn("qgroup-header-mute-btn", cleaned)
        self.assertNotIn("generate-exam-start-btn", cleaned)
        self.assertNotIn("aigen-config-start-btn", cleaned)
        self.assertNotIn("qgroup.chat_header", cleaned)
        self.assertEqual(
            set(leaked),
            {"qgroup-header-mute-btn", "generate-exam-start-btn", "aigen-config-start-btn", "qgroup.chat_header"},
        )

        # Tích hợp qua verify_and_sanitize_reply của v1 cũng tự động lọc sạch các ID động từ map (kể cả bare)
        raw_v1 = (
            "Thầy/Cô hãy bấm `qgroup-header-mute-btn`, generate-exam-start-btn, "
            "aigen-config-start-btn trong vùng qgroup.chat_header để thao tác nhé."
        )
        verified = copilot_agent.verify_and_sanitize_reply(raw_v1, [], "tắt thông báo nhóm")
        self.assertNotIn("qgroup-header-mute-btn", verified)
        self.assertNotIn("generate-exam-start-btn", verified)
        self.assertNotIn("aigen-config-start-btn", verified)
        self.assertNotIn("qgroup.chat_header", verified)

    def test_tools_catalog_bounded_and_routed_subsets(self):
        self.assertEqual(len(V3_TOOLS), 23)
        self.assertIn("account.manage", V3_TOOLS)
        self.assertIn("payment.manage", V3_TOOLS)
        self.assertIn("billing.read", V3_TOOLS)
        self.assertIn("studyGroup.manage", V3_TOOLS)
        self.assertEqual(QUANTA_VERSION, "3.2.0")

        routed_qgroup = route_v3_tools_for_query("Tắt thông báo nhóm Toán rời rạc trên Q-Group", current_screen="qgroup")
        qgroup_tools = routed_qgroup["toolNames"]
        self.assertIn("qgroup.findContacts", qgroup_tools)
        self.assertIn("qgroup.chatManage", qgroup_tools)
        self.assertNotIn("exam.generate", qgroup_tools)
        self.assertLess(len(qgroup_tools), len(V3_TOOLS))

        routed_readonly = route_v3_tools_for_query(
            "Giải thích định nghĩa cây nhị phân trong giáo trình",
            current_screen="generate",
            read_only=True,
        )
        self.assertIn("doc.searchRag", routed_readonly["toolNames"])
        self.assertNotIn("exam.generate", routed_readonly["toolNames"])
        self.assertNotIn("qgroup.sendMessage", routed_readonly["toolNames"])


class TestQuantaV3OpenAPIBridge(unittest.TestCase):
    def test_parse_real_exam_service_openapi_quanta_tools(self):
        openapi_doc = _load_exam_service_openapi()
        bridge = OpenAPIToolBridge(service_urls={"exam": "http://127.0.0.1:8005"})
        discovered = bridge.parse_openapi_document("exam", "http://127.0.0.1:8005", openapi_doc)

        discovered_paths = {(spec.method, spec.path) for spec in discovered.values()}
        blocked_endpoints = {
            ("GET", "/questions"),
            ("GET", "/bank"),
            ("GET", "/questions/{question_id}"),
            ("POST", "/questions/{question_id}/review"),
            ("POST", "/questions/batch-approve"),
            ("GET", "/analytics/bloom"),
            ("GET", "/analytics/dashboard"),
            ("GET", "/subjects"),
        }
        self.assertEqual(discovered_paths, set(), f"Atomic-handled routes leaked: {discovered_paths}")
        self.assertTrue(discovered_paths.isdisjoint(blocked_endpoints))

        custom_doc = {
            "paths": {
                "/custom/exam-probe": {
                    "get": {"tags": ["quanta_tool"], "summary": "Custom probe", "operationId": "exam_probe"}
                }
            },
            "components": {"schemas": {}},
        }
        custom_disc = bridge.parse_openapi_document("exam", "http://127.0.0.1:8005", custom_doc)
        probe_spec = next(iter(custom_disc.values()))
        self.assertEqual((probe_spec.method, probe_spec.path), ("GET", "/custom/exam-probe"))
        self.assertEqual(probe_spec.service_name, "exam")
        self.assertFalse(probe_spec.has_body)


class TestQuantaV3PreconditionsAndMemory(unittest.IsolatedAsyncioTestCase):
    def test_check_plan_preconditions_and_stem_domain_detect(self):
        from src.prompts import detect_domain

        self.assertEqual(
            detect_domain("Xét quy luật phân phối xác suất và định luật bảo toàn năng lượng.", "Toán kỹ thuật - 2013.pdf"),
            "stem",
        )

        res_quota = check_plan_preconditions(
            [{"id": "s1", "tool": "exam.generate", "args": {"bookName": "Cấu trúc dữ liệu"}}],
            {"quotaSummary": {"exhausted": True}, "documentsSummary": {"count": 2}},
        )
        self.assertFalse(res_quota["ok"])
        self.assertEqual(res_quota["errorCode"], "QUOTA_EXHAUSTED")

        res_no_book = check_plan_preconditions(
            [{"id": "s1", "tool": "exam.generate", "args": {}}],
            {"quotaSummary": {"exhausted": False}, "documentsSummary": {"count": 0}, "activeBookId": ""},
        )
        self.assertFalse(res_no_book["ok"])
        self.assertEqual(res_no_book["errorCode"], "NO_ACTIVE_BOOK")

        res_ok = check_plan_preconditions(
            [{"id": "s1", "tool": "exam.generate", "args": {"questionCount": 10}}],
            {"quotaSummary": {"exhausted": False}, "activeBookId": "doc-123", "activeBookName": "Toán rời rạc"},
        )
        self.assertTrue(res_ok["ok"])

    async def test_episodic_memory_handles_offline_rag_service_gracefully(self):
        with (
            mock.patch("src.quanta_v3.episodic_memory._embed_texts", new=mock.AsyncMock(return_value=None)),
            mock.patch(
                "src.quanta_v3.episodic_memory._load_db_episodes_sync",
                return_value=[
                    {
                        "id": "ep-1",
                        "source": "observatory_trace",
                        "userQuery": "Tắt thông báo nhóm Toán rời rạc trên Q-Group",
                        "screen": "qgroup",
                        "domains": ["qgroup_forum"],
                        "calledTools": ["qgroup.findContacts", "qgroup.setMute"],
                        "actionTypes": ["set_qgroup_mute"],
                    }
                ],
            ),
            mock.patch("src.quanta_v3.episodic_memory._load_frozen_cases_sync", return_value=[]),
        ):
            examples = await retrieve_episodic_examples(
                query="Tắt thông báo nhóm Toán rời rạc",
                domains=["qgroup_forum"],
                screen="qgroup",
                top_k=3,
            )
            self.assertGreaterEqual(len(examples), 1)
            block = format_episodic_prompt_block(examples)
            self.assertIn("EPISODIC MEMORY", block)
            self.assertIn("qgroup.setMute", block)


class TestQuantaV3PlanExecutor(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self._tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self._tmp.close()
        self.store = FlowSessionStore(sqlite_path=self._tmp.name, ttl_minutes=30)
        self.executor = PlanExecutor(session_store=self.store)

    def tearDown(self):
        Path(self._tmp.name).unlink(missing_ok=True)

    async def test_variable_binding_and_idempotent_set_mute_v3_command(self):
        async def _fake_exec(name, raw_args, context, user_message, generator=None):
            if name == "qgroup.findContacts":
                return {
                    "ok": True,
                    "id": "grp-101",
                    "items": [{"id": "grp-101", "name": "Toán rời rạc K24", "kind": "channel"}],
                    "url": "",
                    "error": "",
                }
            if name == "qgroup.setMute":
                return {
                    "ok": True,
                    "id": raw_args["targetId"],
                    "items": [],
                    "url": "",
                    "error": "",
                    "muted": raw_args["muted"],
                    "v3_command": {
                        "command": "qgroup.setMute",
                        "targetId": raw_args["targetId"],
                        "targetName": raw_args["targetName"],
                        "muted": raw_args["muted"],
                    },
                    "action": {
                        "type": "virtual_hands",
                        "data": {
                            "targetScreen": "qgroup",
                            "actionType": "set_qgroup_mute",
                            "payload": {
                                "targetId": raw_args["targetId"],
                                "targetName": raw_args["targetName"],
                                "muted": raw_args["muted"],
                            },
                        },
                    },
                }
            raise AssertionError(f"Unexpected tool: {name}")

        with mock.patch("src.quanta_v3.plan_executor.execute_v3_tool", side_effect=_fake_exec):
            res = await self.executor.execute_plan(
                steps=[
                    {
                        "id": "s1",
                        "tool": "qgroup.findContacts",
                        "args": {"query": "Toán rời rạc K24", "kind": "all"},
                        "disambiguate": True,
                        "entityType": "qgroup_contact",
                    },
                    {
                        "id": "s2",
                        "tool": "qgroup.setMute",
                        "args": {"targetId": "$s1.items[0].id", "targetName": "$s1.items[0].name", "muted": True},
                    },
                ],
                snapshot={"userId": "u-1", "userEmail": "gv@uth.edu.vn"},
                context={"currentScreen": "qgroup"},
                user_message="Tắt thông báo nhóm Toán rời rạc K24 ngay",
            )

        self.assertTrue(res.ok)
        self.assertEqual(res.status, "completed")
        self.assertEqual(len(res.v3Commands), 1)
        self.assertEqual(res.v3Commands[0]["commandId"], "qgroup.setPreference")
        self.assertEqual(res.v3Commands[0]["command"], "qgroup.setPreference")
        self.assertEqual(res.v3Commands[0]["params"]["action"], "mute")
        self.assertEqual(res.v3Commands[0]["params"]["groupId"], "grp-101")
        self.assertIs(res.v3Commands[0]["params"]["value"], True)
        self.assertEqual(res.v3Commands[0]["targetId"], "grp-101")
        self.assertEqual(res.v3Commands[0]["targetName"], "Toán rời rạc K24")
        self.assertIs(res.v3Commands[0]["muted"], True)

    async def test_zero_matches_returns_entity_not_found(self):
        async def _fake_exec(name, raw_args, context, user_message, generator=None):
            return {"ok": True, "id": "", "items": [], "url": "", "error": ""}

        with mock.patch("src.quanta_v3.plan_executor.execute_v3_tool", side_effect=_fake_exec):
            res = await self.executor.execute_plan(
                steps=[
                    {
                        "id": "s1",
                        "tool": "qgroup.findContacts",
                        "args": {"query": "Nhóm không tồn tại", "kind": "all"},
                        "disambiguate": True,
                        "entityType": "qgroup_contact",
                    },
                    {
                        "id": "s2",
                        "tool": "qgroup.setMute",
                        "args": {"targetId": "$s1.items[0].id", "targetName": "$s1.items[0].name", "muted": True},
                    },
                ],
                snapshot={"userId": "u-1", "userEmail": "gv@uth.edu.vn"},
                context={"currentScreen": "qgroup"},
                user_message="Tắt thông báo nhóm không tồn tại",
            )

        self.assertFalse(res.ok)
        self.assertEqual(res.status, "failed")
        self.assertEqual(res.errorCode, "ENTITY_NOT_FOUND")

    async def test_ambiguous_matches_pause_and_resume_selection(self):
        recorded_mute_calls = []

        async def _fake_exec(name, raw_args, context, user_message, generator=None):
            if name == "qgroup.findContacts":
                return {
                    "ok": True,
                    "id": "u-a",
                    "items": [
                        {"id": "u-a", "name": "Thầy Minh A", "email": "minha@uth.edu.vn", "kind": "friend"},
                        {"id": "u-b", "name": "Thầy Minh B", "email": "minhb@uth.edu.vn", "kind": "friend"},
                    ],
                    "url": "",
                    "error": "",
                }
            if name == "qgroup.setMute":
                recorded_mute_calls.append(raw_args)
                return {
                    "ok": True,
                    "id": raw_args["targetId"],
                    "items": [],
                    "url": "",
                    "error": "",
                    "v3_command": {
                        "command": "qgroup.setMute",
                        "targetId": raw_args["targetId"],
                        "targetName": raw_args["targetName"],
                        "muted": raw_args["muted"],
                    },
                }
            raise AssertionError(f"Unexpected tool: {name}")

        snapshot = {"userId": "u-lec", "userEmail": "lec@uth.edu.vn"}
        with mock.patch("src.quanta_v3.plan_executor.execute_v3_tool", side_effect=_fake_exec):
            paused_res = await self.executor.execute_plan(
                steps=[
                    {
                        "id": "s1",
                        "tool": "qgroup.findContacts",
                        "args": {"query": "Thầy Minh", "kind": "all"},
                        "disambiguate": True,
                        "entityType": "qgroup_contact",
                    },
                    {
                        "id": "s2",
                        "tool": "qgroup.setMute",
                        "args": {"targetId": "$s1.items[0].id", "targetName": "$s1.items[0].name", "muted": True},
                    },
                ],
                snapshot=snapshot,
                context={"currentScreen": "qgroup"},
                user_message="Tắt thông báo cho Thầy Minh",
            )

            self.assertTrue(paused_res.ok)
            self.assertEqual(paused_res.status, "paused_disambiguation")
            self.assertIsNotNone(paused_res.pausedSession)
            assert paused_res.pausedSession is not None
            self.assertEqual(len(paused_res.actions), 1)
            self.assertEqual(paused_res.actions[0]["type"], "disambiguation_choices")

            # Xác nhận checkpoint đã lưu trong FlowSessionStore
            persisted = self.store.get_latest_paused("u-lec")
            self.assertIsNotNone(persisted)
            assert persisted is not None

            # Resume với lựa chọn thứ 2 ("Thầy Minh B")
            chosen = persisted["choices"][1]["raw"]
            resumed_res = await self.executor.resume_session(
                paused_session=persisted,
                chosen_item=chosen,
                snapshot=snapshot,
                context={"currentScreen": "qgroup"},
                user_message="2",
            )

        self.assertTrue(resumed_res.ok)
        self.assertEqual(resumed_res.status, "completed")
        self.assertEqual(len(recorded_mute_calls), 1)
        self.assertEqual(recorded_mute_calls[0]["targetId"], "u-b")
        self.assertEqual(recorded_mute_calls[0]["targetName"], "Thầy Minh B")
        self.assertIs(recorded_mute_calls[0]["muted"], True)
        self.assertIsNone(self.store.get_latest_paused("u-lec"))


class TestQuantaV3FacadeAndEngineInfo(unittest.IsolatedAsyncioTestCase):
    async def test_copilot_agent_delegates_directly_to_quanta_v3(self):
        fake_gen = SimpleNamespace(model=None, _init_model=lambda: None, model_name="gemini-2.5-flash")

        async def _fake_v3_stream(**kwargs):
            yield {"type": "chunk", "text": "V3 OK"}
            yield {
                "type": "done",
                "reply": "V3 OK",
                "actions": [],
                "suggestedActions": [],
                "ragSources": [],
                "routing": {"quantaVersion": QUANTA_VERSION},
            }

        with mock.patch("src.quanta_v3.orchestrator.run_quanta_v3_stream", side_effect=_fake_v3_stream) as v3_mock:
            events = [
                ev async for ev in copilot_agent.run_copilot_agent_stream(
                    generator=fake_gen,
                    message="Xin chào",
                    context={"currentScreen": "dashboard"},
                )
            ]
            self.assertEqual(v3_mock.call_count, 1)
            self.assertEqual(events[-1]["reply"], "V3 OK")
            self.assertEqual(events[-1]["routing"]["quantaVersion"], "3.2.0")

        with mock.patch(
            "src.quanta_v3.orchestrator.run_quanta_v3",
            new=mock.AsyncMock(return_value={"reply": "V3 NON-STREAM OK", "actions": []}),
        ) as v3_sync_mock:
            res = await copilot_agent.run_copilot_agent(
                generator=fake_gen,
                message="Xin chào",
                context={"currentScreen": "dashboard"},
            )
            self.assertEqual(v3_sync_mock.call_count, 1)
            self.assertEqual(res["reply"], "V3 NON-STREAM OK")

        for sym in ("verify_and_sanitize_reply", "_sanitize_for_proto", "_generate_step_with_fallback", "clear_model_cooldowns"):
            self.assertTrue(hasattr(copilot_agent, sym), f"Missing re-export {sym}")

    @unittest.skipUnless(_has_pkg("fastapi") and _has_pkg("sqlalchemy"), "Requires fastapi + sqlalchemy")
    def test_ai_service_engine_info_reports_pure_v3(self):
        from src import main as ai_main

        info = ai_main.quanta_engine_info_endpoint()
        self.assertEqual(info["engine"], "v3")
        self.assertEqual(info["version"], "3.2.0")
        self.assertEqual(info["composableToolsCount"], len(V3_TOOLS))
        self.assertEqual(info["flowTemplates"], [])
        self.assertFalse(hasattr(ai_main, "_apply_quanta_engine_header"))


class TestQuantaV3BehavioralRegression(unittest.IsolatedAsyncioTestCase):
    def tearDown(self):
        from src import copilot_router
        copilot_router.set_local_embed_fn(None)

    def test_balanced_router_semantic_and_safe_fallback(self):
        from src import copilot_router

        domain_basis = {
            "docs_generate": [1.0, 0.0, 0.0, 0.0, 0.0],
            "review_bank_export": [0.0, 1.0, 0.0, 0.0, 0.0],
            "qgroup_forum": [0.0, 0.0, 1.0, 0.0, 0.0],
            "billing_support": [0.0, 0.0, 0.0, 1.0, 0.0],
            "general_admin": [0.0, 0.0, 0.0, 0.0, 1.0],
        }

        def fake_embed(texts, mode):
            out = []
            for t in texts:
                tl = t.lower()
                if any(k in tl for k in ("gói cước", "vietqr", "quota", "hỗ trợ", "mật khẩu", "avatar", "otp", "faq", "hoàn tiền", "support")):
                    out.append(domain_basis["billing_support"])
                elif any(k in tl for k in ("q-group", "huddle", "diễn đàn", "kết bạn", "bài viết", "nhắn tin", "thoại", "voice")):
                    out.append(domain_basis["qgroup_forum"])
                elif any(k in tl for k in ("duyệt", "ngân hàng đề", "xuất", "trộn", "omr", "qti", "snipper", "bước 3", "bước 4")):
                    out.append(domain_basis["review_bank_export"])
                elif any(k in tl for k in ("giáo trình", "sinh", "bloom", "chương", "pdf", "ocr", "font", "bước 1", "bước 2")):
                    out.append(domain_basis["docs_generate"])
                else:
                    out.append(domain_basis["general_admin"])
            return out

        copilot_router.set_local_embed_fn(fake_embed)

        r_billing = copilot_router.route_intent("Còn bao nhiêu quota token tháng này?", current_screen="dashboard")
        self.assertEqual(r_billing["route_mode"], "semantic_e5")
        self.assertIn("billing_support", r_billing["domains"])
        self.assertIsNotNone(r_billing["allowed_tools"])
        self.assertLess(len(r_billing["allowed_tools"]), 15)

        r_followup = copilot_router.route_intent(
            "ừ đúng rồi gửi đi",
            current_screen="qgroup",
            history=[{"role": "user", "content": "Nhắn tin cho Cường hôm nay nghỉ nhé"}],
        )
        self.assertIn("qgroup", r_followup["domains"])
        r_study = copilot_router.route_intent("Xem danh sách lớp học tập sinh viên", current_screen="study_groups")
        self.assertIn("study_groups", r_study["domains"])
        r_forum = copilot_router.route_intent("Đăng bài thảo luận lên diễn đàn học thuật", current_screen="forum")
        self.assertIn("forum", r_forum["domains"])

        r_inc = copilot_router.route_intent("[QUANTA_INCIDENT_RECOVERY] bước 2 bị kẹt", current_screen="generate")
        self.assertEqual(r_inc["route_mode"], "fallback_all")
        self.assertIsNone(r_inc["allowed_tools"])

        copilot_router.set_local_embed_fn(None)
        with mock.patch.object(copilot_router, "_get_domain_centroids", return_value=None):
            r_amb = copilot_router.route_intent("Giúp mình việc này chút nhé", current_screen="dashboard")
            self.assertEqual(r_amb["route_mode"], "fallback_all")
            self.assertIsNone(r_amb["allowed_tools"])

    async def test_support_prepare_ticket_safe_gating_v3(self):
        from src.quanta_v3 import execute_v3_tool

        vague = await execute_v3_tool(
            "support.prepareTicket",
            {"mode": "prepare", "title": "Yêu cầu hỗ trợ", "description": "Cần hỗ trợ", "autoSubmit": True},
            {"userEmail": "gv@uth.edu.vn"},
            "tạo giúp tôi 1 phiếu hỗ trợ rồi tự bấm nút gửi đi nhé",
        )
        self.assertFalse(vague["ok"])
        self.assertEqual(vague["error"], "MISSING_ISSUE_DETAILS")

        concrete = await execute_v3_tool(
            "support.prepareTicket",
            {"mode": "prepare", "title": "Lỗi xuất Word", "category": "system_bug", "description": "Xuất docx bị lỗi font", "autoSubmit": False},
            {"userEmail": "gv@uth.edu.vn"},
            "tạo phiếu hỗ trợ lỗi xuất file Word bị sai font tiếng Việt",
        )
        self.assertTrue(concrete["ok"])
        self.assertEqual(concrete["status"], "card_prepared")
        self.assertEqual((concrete.get("action") or {}).get("type"), "support_ticket")
        self.assertFalse(concrete["autoSubmit"])

        # String "false" for autoSubmit must parse to False (not bool("false") == True)
        str_false = await execute_v3_tool(
            "support.prepareTicket",
            {"mode": "prepare", "title": "Lỗi xuất PDF", "category": "system_bug", "description": "Xuất pdf bị lệch khung trang", "autoSubmit": "false"},
            {"userEmail": "gv@uth.edu.vn"},
            "tạo phiếu hỗ trợ lỗi xuất PDF được không?",
        )
        self.assertTrue(str_false["ok"])
        self.assertFalse(str_false["autoSubmit"])

        # PlanExecutor gates support.prepareTicket(mode="prepare", autoSubmit=True) behind PAUSED_CONFIRM
        tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp_db.close()
        try:
            store = FlowSessionStore(sqlite_path=tmp_db.name)
            executor = PlanExecutor(session_store=store)
            called = []

            async def _fake_exec_sup(name, raw_args, context, user_message, generator=None):
                called.append(name)
                return {"ok": True, "id": "tk-1", "items": [], "url": "", "error": ""}

            with mock.patch("src.quanta_v3.plan_executor.execute_v3_tool", side_effect=_fake_exec_sup):
                paused = await executor.execute_plan(
                    steps=[{
                        "id": "s1",
                        "tool": "support.prepareTicket",
                        "args": {"mode": "prepare", "title": "Lỗi xuất Word", "description": "Xuất docx bị lỗi font nặng", "autoSubmit": True},
                    }],
                    snapshot={"userId": "u-sup-1", "userEmail": "gv@uth.edu.vn"},
                    context={"currentScreen": "support"},
                    user_message="tạo và gửi phiếu hỗ trợ lỗi xuất Word được không?",
                )
            self.assertEqual(paused.status, "paused_confirm")
            self.assertEqual(len(called), 0)
            self.assertEqual(paused.actions[-1]["data"]["dangerLevel"], "danger")
        finally:
            Path(tmp_db.name).unlink(missing_ok=True)

    async def test_qgroup_lecturers_friendship_status_v3(self):
        from src.quanta_v3 import execute_v3_tool
        from src.quanta_v3.executors import social_helpers

        mock_users = [
            {"id": "u-self", "email": "me@uth.edu.vn", "full_name": "Chính Mình", "academic_title": "ThS.", "faculty": "CNTT", "department": "KTPM", "university": "UTH", "role": "lecturer"},
            {"id": "u-2", "email": "cuong@uth.edu.vn", "full_name": "Nguyễn Cường", "academic_title": "TS.", "faculty": "CNTT", "department": "AI", "university": "UTH", "role": "lecturer"},
            {"id": "u-3", "email": "hoang@uth.edu.vn", "full_name": "Trần Hoàng", "academic_title": "ThS.", "faculty": "CNTT", "department": "HTTT", "university": "UTH", "role": "lecturer"},
        ]
        groups_mock = [
            {"id": "dm-cuong", "isDirect": True, "ownerEmail": "me@uth.edu.vn", "directPartnerEmail": "cuong@uth.edu.vn", "directPartnerName": "Nguyễn Cường"}
        ]
        reqs_mock = [{"id": "fr-1", "status": "pending", "senderEmail": "me@uth.edu.vn", "targetEmail": "hoang@uth.edu.vn"}]

        async def _fake_fetch(remote_path, local_path, ctx):
            if remote_path == "/qgroups":
                return groups_mock
            if remote_path == "/friend-requests":
                return reqs_mock
            return []

        with (
            mock.patch("src.quanta_v3.executors.social_exec.fetch_social_list", side_effect=_fake_fetch),
            mock.patch.object(social_helpers, "http_get_json", new=mock.AsyncMock(return_value=None)),
            mock.patch.object(social_helpers, "fetch_auth_users_sync", return_value=mock_users),
        ):
            res_fuzzy = await execute_v3_tool(
                "qgroup.findContacts",
                {"kind": "lecturers", "query": "CNTT", "limit": 10},
                {"userId": "u-self", "userEmail": "me@uth.edu.vn"},
                "tìm giảng viên khoa CNTT",
            )
            res_cuong = await execute_v3_tool(
                "qgroup.findContacts",
                {"kind": "lecturers", "query": "cuong@uth.edu.vn", "limit": 10},
                {"userId": "u-self", "userEmail": "me@uth.edu.vn"},
                "tìm cuong@uth.edu.vn",
            )
            res_hoang = await execute_v3_tool(
                "qgroup.findContacts",
                {"kind": "lecturers", "query": "hoang@uth.edu.vn", "limit": 10},
                {"userId": "u-self", "userEmail": "me@uth.edu.vn"},
                "tìm hoang@uth.edu.vn",
            )
        self.assertFalse(res_fuzzy["ok"])
        self.assertEqual(res_fuzzy["error"], "EXACT_EMAIL_REQUIRED")
        self.assertTrue(res_cuong["ok"])
        self.assertEqual(res_cuong["lecturers"][0]["friendshipStatus"], "friends")
        self.assertEqual(res_cuong["lecturers"][0]["targetId"], "dm-cuong")
        self.assertTrue(res_hoang["ok"])
        self.assertEqual(res_hoang["lecturers"][0]["friendshipStatus"], "outgoing_pending")

    async def test_send_qgroup_exam_v3(self):
        from src.quanta_v3 import execute_v3_tool

        sample_exam = {
            "id": "ex-latest-99",
            "title": "Kiểm tra Giải tích 1",
            "subject": "Toán cao cấp",
            "questions": [
                {"id": "q-1", "content": "Đạo hàm của x^2 là gì?", "options": ["x", "2x", "x^2", "2"], "correctAnswer": "2x"}
            ],
        }
        with (
            mock.patch("src.quanta_v3.executors.social_exec._check_qgroup_maintenance", new=mock.AsyncMock(return_value=False)),
            mock.patch("src.quanta_v3.executors.social_exec.resolve_verified_user_profile", return_value={"id": "u-1", "email": "me@uth.edu.vn", "role": "lecturer"}),
            mock.patch("src.quanta_v3.executors.social_exec.http_get_json", new=mock.AsyncMock(return_value=None)),
            mock.patch("src.quanta_v3.executors.exam_helpers.load_saved_exam_questions_sync", return_value={"exam": sample_exam, "questions": sample_exam["questions"], "meta": {}}),
        ):
            res = await execute_v3_tool(
                "qgroup.sendMessage",
                {"targetId": "dm-cuong", "targetName": "Cường", "examId": "ex-latest-99", "message": "gửi đề"},
                {"userEmail": "me@uth.edu.vn"},
                "gửi file đề mới nhất cho Cường",
            )
        action_data = (res.get("action") or {}).get("data") or {}
        self.assertEqual(action_data.get("actionType"), "send_qgroup_exam")
        self.assertEqual(action_data.get("payload", {}).get("examId"), "ex-latest-99")
        self.assertEqual(len(action_data.get("payload", {}).get("questions") or []), 1)


@unittest.skipUnless(_has_pkg("sqlalchemy") and _has_pkg("fastapi"), "Requires sqlalchemy + fastapi")
class TestCopilotChatHistoryCursor(unittest.TestCase):
    def test_get_copilot_chat_history_cursor_pagination(self):
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker

        from src.main import get_copilot_chat_history
        from src.models import Base, CopilotChatMessageDB

        engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        Base.metadata.create_all(bind=engine, tables=[CopilotChatMessageDB.__table__])
        SessionLocal = sessionmaker(bind=engine)
        db = SessionLocal()
        try:
            t0 = datetime(2026, 12, 9, 10, 0, 0)
            for idx in range(5):
                db.add(
                    CopilotChatMessageDB(
                        id=f"m-{idx}",
                        user_id="gv@uth.edu.vn",
                        role="user" if idx % 2 == 0 else "assistant",
                        content=f"Tin nhắn {idx}",
                        attachments=[],
                        actions=[],
                        suggested_actions=[],
                        rag_sources=[],
                        created_at=t0 + timedelta(minutes=idx),
                    )
                )
            db.commit()

            page1 = get_copilot_chat_history(
                limit=2,
                before=None,
                user_id="gv@uth.edu.vn",
                x_user_email=None,
                db=db,
            )
            self.assertTrue(page1["hasMore"])
            self.assertEqual([m["id"] for m in page1["messages"]], ["m-3", "m-4"])
            self.assertTrue(page1["messages"][0]["createdAt"].endswith("Z"))

            page2 = get_copilot_chat_history(
                limit=2,
                before=page1["messages"][0]["createdAt"],
                user_id="gv@uth.edu.vn",
                x_user_email=None,
                db=db,
            )
            self.assertTrue(page2["hasMore"])
            self.assertEqual([m["id"] for m in page2["messages"]], ["m-1", "m-2"])

            page3 = get_copilot_chat_history(
                limit=2,
                before=page2["messages"][0]["createdAt"],
                user_id="gv@uth.edu.vn",
                x_user_email=None,
                db=db,
            )
            self.assertFalse(page3["hasMore"])
            self.assertEqual([m["id"] for m in page3["messages"]], ["m-0"])
        finally:
            db.close()
            engine.dispose()


class TestQuantaV3StandaloneAndLearningLoop(unittest.IsolatedAsyncioTestCase):
    def test_quanta_v3_standalone_zero_legacy_imports(self):
        import subprocess

        probe_code = (
            "import sys; "
            f"sys.path.insert(0, {str(AI_SERVICE_ROOT)!r}); "
            "import src.quanta_v3; "
            "import src.quanta_v3.executors; "
            "bad = [m for m in sys.modules if any(x in m for x in ('copilot_agent', 'copilot_tool_executor', 'copilot_context_broker'))]; "
            "assert not bad, f'Legacy imports detected: {bad}'; "
            "print('STANDALONE_OK')"
        )
        proc = subprocess.run([sys.executable, "-c", probe_code], capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, msg=f"stdout={proc.stdout}\nstderr={proc.stderr}")
        self.assertIn("STANDALONE_OK", proc.stdout)

    async def test_observatory_to_episodic_memory_loop(self):
        from src.quanta_v3 import record_verified_episode

        tmp_jsonl = tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False)
        tmp_jsonl.close()
        try:
            with (
                mock.patch.dict(os.environ, {"QUANTA_EPISODES_PATH": tmp_jsonl.name}, clear=False),
                mock.patch("src.quanta_v3.episodic_memory._embed_texts", new=mock.AsyncMock(return_value=None)),
                mock.patch("src.quanta_v3.episodic_memory._load_db_episodes_sync", return_value=[]),
                mock.patch("src.quanta_v3.episodic_memory._load_frozen_cases_sync", return_value=[]),
            ):
                ep = record_verified_episode(
                    {
                        "id": "tr-loop-1",
                        "userQuery": "Xuất đề thi Toán rời rạc sang Word ngay",
                        "screen": "bank",
                        "domains": ["review_bank_export"],
                        "calledTools": ["exam.list", "exam.export"],
                        "actionTypes": ["export_docx"],
                    },
                    correction_note="Fixed examId lookup before export",
                )
                self.assertIsNotNone(ep)
                examples = await retrieve_episodic_examples(
                    query="Xuất đề thi Toán rời rạc sang Word",
                    domains=["review_bank_export"],
                    screen="bank",
                    top_k=3,
                )
                self.assertGreaterEqual(len(examples), 1)
                self.assertEqual(examples[0]["source"], "runtime_episode")
                self.assertEqual(examples[0]["traceId"], "tr-loop-1")
                block = format_episodic_prompt_block(examples)
                self.assertIn("Fixed examId lookup before export", block)

            # Verify quanta_observatory hooks call record_verified_episode on freeze & resolve(FIXED)
            from src import quanta_observatory

            fake_row = SimpleNamespace(
                id="tr-obs-99",
                user_id="u-1",
                user_email="gv@uth.edu.vn",
                screen="qgroup",
                user_query="Tắt thông báo nhóm Toán rời rạc",
                assistant_reply="Đã tắt thông báo.",
                route_mode="structured_plan",
                domains=["qgroup_forum"],
                tool_count=2,
                called_tools=["qgroup.findContacts", "qgroup.setMute"],
                tool_errors=[],
                action_types=["v3_command"],
                latency_ms=120,
                prompt_tokens=100,
                completion_tokens=40,
                model_name="gemini-2.5-flash",
                verifier_flags=[],
                incident_triggered=False,
                auto_score=95,
                verdict="PASS",
                fail_category="",
                diagnosis_note="Verified ok",
                user_feedback="",
                feedback_reason="",
                resolution_status="OPEN",
                frozen_in_gate=False,
                fixed_version="",
                created_at=None,
            )
            fake_db = mock.MagicMock()
            fake_db.query.return_value.filter.return_value.first.return_value = fake_row

            with (
                mock.patch.object(quanta_observatory, "ensure_observatory_schema"),
                mock.patch.object(quanta_observatory, "_resolve_evo_dir", return_value=None),
                mock.patch("src.quanta_v3.episodic_memory.record_verified_episode") as rec_mock,
            ):
                quanta_observatory.freeze_trace_to_gate(fake_db, "tr-obs-99")
                quanta_observatory.resolve_trace(fake_db, "tr-obs-99", resolution_status="FIXED", fixed_version="v3.0.1")
                self.assertEqual(rec_mock.call_count, 2)
        finally:
            Path(tmp_jsonl.name).unlink(missing_ok=True)


class TestQuantaV31Upgrades(unittest.IsolatedAsyncioTestCase):
    def tearDown(self):
        from src import copilot_router
        copilot_router.set_local_embed_fn(None)

    def test_service_ports_and_model_default(self):
        from src.quanta_v3.executors import common
        from src.quanta_v3.openapi_bridge import _default_service_urls

        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("SUPPORT_SERVICE_URL", None)
            os.environ.pop("AUTH_SERVICE_URL", None)
            os.environ.pop("PAYMENT_SERVICE_URL", None)
            self.assertTrue(common.support_service_url().endswith(":8008"))
            urls = _default_service_urls()
            self.assertEqual(set(urls.keys()), {"auth", "document", "rag", "exam", "payment", "support", "student"})
            self.assertTrue(urls["auth"].endswith(":8001"))
            self.assertTrue(urls["payment"].endswith(":8007"))
            self.assertTrue(urls["support"].endswith(":8008"))
            self.assertTrue(urls["student"].endswith(":8009"))

    async def test_openapi_dedup_and_semantic_select(self):
        sample_doc = {
            "paths": {
                "/profile": {"put": {"tags": ["quanta_tool"], "summary": "Cập nhật hồ sơ", "operationId": "put_profile", "requestBody": {"content": {"application/json": {"schema": {"type": "object", "properties": {"full_name": {"type": "string"}}}}}}}},
                "/auth/profile": {"put": {"tags": ["quanta_tool"], "summary": "Cập nhật hồ sơ", "operationId": "put_auth_profile", "requestBody": {"content": {"application/json": {"schema": {"type": "object", "properties": {"full_name": {"type": "string"}}}}}}}},
                "/{document_id}/progress": {"get": {"tags": ["quanta_tool"], "summary": "Tiến độ xử lý", "operationId": "get_prog_1", "parameters": [{"name": "document_id", "in": "path", "schema": {"type": "string"}}]}},
                "/documents/{document_id}/progress": {"get": {"tags": ["quanta_tool"], "summary": "Tiến độ xử lý", "operationId": "get_prog_2", "parameters": [{"name": "document_id", "in": "path", "schema": {"type": "string"}}]}},
                "/progress/{document_id}": {"get": {"tags": ["quanta_tool"], "summary": "Tiến độ xử lý", "operationId": "get_prog_3", "parameters": [{"name": "document_id", "in": "path", "schema": {"type": "string"}}]}},
            },
            "components": {"schemas": {}},
        }
        bridge = OpenAPIToolBridge(service_urls={"document": "http://127.0.0.1:8002"})
        parsed = bridge.parse_openapi_document("document", "http://127.0.0.1:8002", sample_doc)
        paths = {(s.method, s.path) for s in parsed.values()}
        self.assertEqual(len(paths), 2)
        self.assertIn(("PUT", "/profile"), paths)
        self.assertNotIn(("GET", "/{document_id}/progress"), paths)
        self.assertTrue(
            ("GET", "/progress/{document_id}") in paths or ("GET", "/documents/{document_id}/progress") in paths
        )

        bridge._tools = parsed
        bridge._last_refresh_ts = 1e12  # valid cache
        with mock.patch.object(bridge, "_embed_texts", new=mock.AsyncMock(return_value=None)):
            picked = await bridge.select_relevant_tools("cập nhật hồ sơ cá nhân", top_k=1)
        self.assertEqual(len(picked), 1)
        self.assertEqual(picked[0].path, "/profile")

    def test_three_class_onnx_router_and_compound_safety(self):
        from src import copilot_router

        def fake_embed(texts, mode):
            out = []
            for t in texts:
                tl = t.lower()
                if any(k in tl for k in ("xin chào", "chào buổi", "buổi sáng", "chúc", "niềm vui", "cảm ơn", "tạm biệt", "bạn là ai", "câu chuyện", "ngủ ngon", "khỏe không")):
                    out.append([1.0, 0.0, 0.0])
                elif any(k in tl for k in ("giải thích", "tóm tắt", "thống kê", "liệt kê", "bảng giá", "bao nhiêu", "faq", "làm sao", "ở đâu", "xem ")):
                    out.append([0.0, 1.0, 0.0])
                else:
                    out.append([0.0, 0.0, 1.0])
            return out

        copilot_router.set_local_embed_fn(fake_embed)
        m_cas = copilot_router.classify_execution_mode("Chúc bạn buổi sáng thật nhiều niềm vui nhé")
        self.assertEqual(m_cas["mode"], "casual")

        m_qa = copilot_router.classify_execution_mode("Thống kê dashboard hiện có bao nhiêu đề thi?")
        self.assertEqual(m_qa["mode"], "readonly_qa")

        m_act = copilot_router.classify_execution_mode("Cập nhật họ tên và trường đại học trong hồ sơ của tôi")
        self.assertEqual(m_act["mode"], "action_command")

        m_comp = copilot_router.classify_execution_mode("Làm bài thơ về mùa thu rồi đăng diễn đàn giúp thầy")
        self.assertEqual(m_comp["mode"], "action_command")

    async def test_mandatory_confirmation_gate_and_resume(self):
        from src.quanta_v3 import match_disambiguation_reply

        tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp_db.close()
        try:
            store = FlowSessionStore(sqlite_path=tmp_db.name, ttl_minutes=30)
            executor = PlanExecutor(session_store=store)
            called = []

            async def _fake_exec(name, raw_args, context, user_message, generator=None):
                called.append((name, raw_args))
                return {"ok": True, "id": "post-9", "items": [], "url": "", "error": "", "v3_command": {"command": name, "params": raw_args}}

            steps = [{"id": "s1", "tool": "forum.managePost", "args": {"operation": "delete", "postId": "post-9", "title": "Bài cũ"}}]
            with mock.patch("src.quanta_v3.plan_executor.execute_v3_tool", side_effect=_fake_exec):
                paused = await executor.execute_plan(
                    steps=steps,
                    snapshot={"userId": "u-1", "userEmail": "gv@uth.edu.vn"},
                    context={"currentScreen": "forum"},
                    user_message="Xóa bài viết Bài cũ ngay",
                )
                self.assertTrue(paused.ok)
                self.assertEqual(paused.status, "paused_confirm")
                self.assertEqual(len(called), 0)
                self.assertEqual(paused.actions[0]["type"], "confirmation_required")
                self.assertEqual(paused.actions[0]["data"]["dangerLevel"], "danger")

                ps = store.get_latest_paused("u-1")
                self.assertIsNotNone(ps)
                assert ps is not None
                self.assertTrue(ps.get("confirmRequired"))

                m_ok, ch_ok = match_disambiguation_reply("xác nhận", ps, {})
                self.assertEqual(m_ok, "matched")
                assert ch_ok is not None

                resumed = await executor.resume_session(
                    paused_session=ps,
                    chosen_item=ch_ok,
                    snapshot={"userId": "u-1", "userEmail": "gv@uth.edu.vn"},
                    context={"currentScreen": "forum"},
                    user_message="xác nhận",
                )
                self.assertTrue(resumed.ok)
                self.assertEqual(resumed.status, "completed")
                self.assertEqual(len(called), 1)

                # Also verify payment create_order triggers dangerLevel="payment"
                pay_steps = [{"id": "s1", "tool": "payment.manage", "args": {"action": "create_order", "plan_id": "plan_pro_monthly"}}]
                pay_paused = await executor.execute_plan(
                    steps=pay_steps,
                    snapshot={"userId": "u-1", "userEmail": "gv@uth.edu.vn"},
                    context={"currentScreen": "pricing.modal"},
                    user_message="Mua gói Pro tháng ngay",
                )
                self.assertEqual(pay_paused.status, "paused_confirm")
                self.assertEqual(pay_paused.actions[-1]["data"]["dangerLevel"], "payment")
        finally:
            Path(tmp_db.name).unlink(missing_ok=True)

    async def test_fast_phase3_skip_and_account_payment_executors(self):
        from src.quanta_v3 import ExecutionResult, execute_v3_tool
        from src.quanta_v3.orchestrator import _can_use_fast_phase3_template, _render_phase3_reply

        res_write = ExecutionResult(
            ok=True,
            status="completed",
            stepsExecuted=[
                {"id": "s1", "tool": "qgroup.findContacts", "ok": True, "error": ""},
                {"id": "s2", "tool": "qgroup.setMute", "ok": True, "error": ""},
            ],
            stepOutputs={"s1": {"ok": True}, "s2": {"ok": True}},
            v3Commands=[{"commandId": "qgroup.setPreference", "targetName": "Nhóm AI", "muted": True, "params": {"action": "mute", "value": True}}],
        )
        self.assertTrue(_can_use_fast_phase3_template(res_write))
        with mock.patch("src.quanta_v3.orchestrator._generate_step_with_fallback") as llm_mock:
            reply = await _render_phase3_reply(SimpleNamespace(model_name="gemini-3-flash-preview"), "Tắt thông báo nhóm AI", res_write, {})
            self.assertEqual(llm_mock.call_count, 0)
            self.assertIn("Nhóm AI", reply)

        res_rag = ExecutionResult(
            ok=True,
            status="completed",
            stepsExecuted=[{"id": "s1", "tool": "doc.searchRag", "ok": True, "error": ""}],
            stepOutputs={"s1": {"ok": True, "items": [{"excerpt": "Kinh tế vi mô"}]}},
        )
        self.assertFalse(_can_use_fast_phase3_template(res_rag))

        with (
            mock.patch("src.quanta_v3.executors.account_exec.sync_auth_preferences", new=mock.AsyncMock(return_value={"ok": True})) as sync_mock,
        ):
            acc_res = await execute_v3_tool(
                "account.manage",
                {"action": "toggle_particles", "enabled": False},
                {"userId": "u-1", "userEmail": "gv@uth.edu.vn", "currentScreen": "dashboard"},
                "Tắt hiệu ứng hạt nền",
            )
            self.assertTrue(acc_res["ok"])
            self.assertEqual(sync_mock.call_count, 1)
            self.assertEqual(acc_res["v3_command"]["syncDomain"], "theme")
            self.assertEqual(acc_res["v3_command"]["deltaPayload"], {"showParticles": False})

    async def test_integration_polish_prefs_merge_account_flags_openapi_sync_and_confirmed_lookup(self):
        from src.quanta_v3.executors import common
        from src.quanta_v3 import OpenAPIToolSpec, execute_v3_tool, get_openapi_bridge, run_quanta_v3

        # 1) sync_auth_preferences merges mutedGroups / pinnedGroups cleanly
        put_calls = []

        async def _fake_get(url, headers=None, params=None, timeout=2.5):
            return {"mutedGroups": ["g-1", "g-2"], "pinnedGroups": ["g-9"], "showParticles": True, "visualMode": False}

        async def _fake_put(url, headers=None, json_body=None, timeout=2.5):
            put_calls.append((url, json_body))
            return json_body

        with (
            mock.patch.object(common, "http_get_json", side_effect=_fake_get),
            mock.patch.object(common, "http_put_json", side_effect=_fake_put),
        ):
            await common.sync_auth_preferences(
                {"userId": "u-1", "userEmail": "gv@uth.edu.vn"},
                {"mutedGroupId": "g-2", "muted": False, "qgroupPinned": {"g-3": True}},
            )
        self.assertEqual(len(put_calls), 1)
        sent_body = put_calls[0][1]
        self.assertEqual(sent_body["mutedGroups"], ["g-1"])
        self.assertEqual(sent_body["pinnedGroups"], ["g-9", "g-3"])
        self.assertIs(sent_body["showParticles"], True)
        self.assertIs(sent_body["visualMode"], False)

        # 2) account_exec sets alreadyExecutedByBackend + deltaPayload inside params & valid targetScreen
        with mock.patch(
            "src.quanta_v3.executors.account_exec.http_json_with_status",
            new=mock.AsyncMock(return_value={"ok": True, "status_code": 200, "data": {"id": "u-1", "full_name": "TS. An"}, "error": ""}),
        ):
            prof_res = await execute_v3_tool(
                "account.manage",
                {"action": "update_profile", "full_name": "TS. An"},
                {"userId": "u-1", "userEmail": "gv@uth.edu.vn", "currentScreen": "qgroup"},
                "Cập nhật tên thành TS. An",
            )
        self.assertTrue(prof_res["ok"])
        v3_cmd = prof_res["v3_command"]
        self.assertEqual(v3_cmd["targetScreen"], "qgroup")
        self.assertIs(v3_cmd["params"]["alreadyExecutedByBackend"], True)
        self.assertEqual(v3_cmd["params"]["deltaPayload"], {"id": "u-1", "full_name": "TS. An"})

        # 3) OpenAPI write synthesizes v3_command + virtual_hands action for FE Delta Sync
        bridge = get_openapi_bridge()
        spec = OpenAPIToolSpec(
            tool_name="api.document.create_forum_post",
            service_name="document",
            base_url="http://127.0.0.1:8002",
            method="POST",
            path="/forum/posts",
            summary="Tạo bài viết diễn đàn",
        )
        bridge._tools[spec.tool_name] = spec
        bridge._last_refresh_ts = 1e12
        tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp_db.close()
        try:
            store = FlowSessionStore(sqlite_path=tmp_db.name, ttl_minutes=30)
            executor = PlanExecutor(session_store=store)
            with mock.patch.object(
                bridge,
                "execute_tool",
                new=mock.AsyncMock(return_value={"ok": True, "id": "p-77", "items": [], "url": "", "error": "", "data": {"id": "p-77", "title": "Thông báo"}}),
            ):
                api_res = await executor.execute_plan(
                    steps=[{"id": "s1", "tool": "api.document.create_forum_post", "args": {"title": "Thông báo"}}],
                    snapshot={"userId": "u-1", "userEmail": "gv@uth.edu.vn"},
                    context={"currentScreen": "dashboard"},
                    user_message="Đăng thông báo",
                )
            self.assertTrue(api_res.ok)
            self.assertEqual(len(api_res.v3Commands), 1)
            self.assertEqual(api_res.v3Commands[0]["syncDomain"], "forum")
            self.assertEqual(api_res.v3Commands[0]["targetScreen"], "forum")
            self.assertIs(api_res.v3Commands[0]["params"]["alreadyExecutedByBackend"], True)
            self.assertEqual(api_res.v3Commands[0]["deltaPayload"], {"id": "p-77", "title": "Thông báo"})
            self.assertEqual(api_res.actions[0]["type"], "virtual_hands")
            self.assertEqual(api_res.actions[0]["data"]["v3Command"]["syncDomain"], "forum")

            # 4) orchestrator prioritizes ctx["confirmedSessionId"] lookup
            sid = store.save_session({
                "sessionId": "conf-sess-42",
                "userKey": "u-1",
                "status": "PAUSED",
                "confirmRequired": True,
                "pausedStepId": "s1",
                "remainingSteps": [{"id": "s1", "tool": "forum.managePost", "args": {"operation": "delete", "postId": "p-77"}}],
                "stepOutputs": {},
                "actions": [],
                "v3Commands": [],
                "stepsExecuted": [],
                "originalQuery": "Xóa bài",
            })
            fake_gen = SimpleNamespace(model=object(), _init_model=lambda: None, model_name="gemini-3-flash-preview")
            with (
                mock.patch("src.quanta_v3.orchestrator.get_flow_session_store", return_value=store),
                mock.patch.object(store, "get_latest_paused", return_value=None),
                mock.patch("src.quanta_v3.plan_executor.execute_v3_tool", new=mock.AsyncMock(return_value={
                    "ok": True, "id": "p-77", "items": [], "url": "", "error": "",
                    "v3_command": {"command": "forum.managePost", "params": {"operation": "delete", "postId": "p-77"}, "syncDomain": "forum"},
                    "action": {"type": "virtual_hands", "data": {"targetScreen": "forum", "actionType": "delete_post", "payload": {"postId": "p-77"}}},
                })),
            ):
                out_res = await run_quanta_v3(
                    generator=fake_gen,
                    message="xác nhận",
                    context={"userId": "u-1", "userEmail": "gv@uth.edu.vn", "currentScreen": "forum", "confirmedSessionId": sid},
                )
            self.assertEqual(out_res["routing"]["v3Path"], "resume_flow")
            self.assertEqual(out_res["telemetry"]["v3Commands"][0]["syncDomain"], "forum")
        finally:
            bridge._tools.pop(spec.tool_name, None)
            Path(tmp_db.name).unlink(missing_ok=True)

    async def test_account_update_profile_forwards_authorization_and_phone_visual_steps(self):
        from src.quanta_v3 import execute_v3_tool

        captured_headers = {}

        async def _fake_put(method, url, headers=None, json_body=None, params=None, timeout=4.0):
            captured_headers.update(headers or {})
            return {
                "ok": True,
                "status_code": 200,
                "data": {"id": "u-1", "email": "gv@uth.edu.vn", "phone_number": (json_body or {}).get("phone_number")},
                "error": "",
            }

        with mock.patch("src.quanta_v3.executors.account_exec.http_json_with_status", side_effect=_fake_put):
            res = await execute_v3_tool(
                "account.manage",
                {"action": "update_profile", "phone": "0909123456"},
                {
                    "userId": "u-1",
                    "userEmail": "gv@uth.edu.vn",
                    "currentScreen": "forum",
                    "authorization": "Bearer jwt-sample-token",
                },
                "Đổi số điện thoại trong hồ sơ thành 0909123456",
            )

        self.assertTrue(res["ok"])
        self.assertEqual(captured_headers.get("Authorization"), "Bearer jwt-sample-token")
        v3_cmd = res["v3_command"]
        self.assertIs(v3_cmd["params"]["alreadyExecutedByBackend"], True)
        self.assertEqual(v3_cmd["params"]["phone_number"], "0909123456")
        steps = v3_cmd["visualSteps"]
        self.assertEqual(len(steps), 1)
        self.assertEqual(steps[0]["kind"], "sync_spotlight")
        self.assertEqual(steps[0]["testId"], "sidebar-profile-btn")
        kinds = [s["kind"] for s in steps]
        self.assertNotIn("open_modal", kinds)
        self.assertNotIn("type", kinds)
        self.assertNotIn("fake_click", kinds)

    def test_resolved_by_user_clamps_high_item_index(self):
        from src.quanta_v3.plan_executor import resolve_args

        step_outputs = {
            "s1": {
                "ok": True,
                "id": "tb-002",
                "items": [{"id": "tb-002", "name": "NguyenLy_KeToan_TaiChinh.docx"}],
                "resolvedByUser": True,
            }
        }
        bound = resolve_args({"bookId": "$s1.items[1].id", "bookName": "$s1.items[1].name"}, step_outputs)
        self.assertEqual(bound, {"bookId": "tb-002", "bookName": "NguyenLy_KeToan_TaiChinh.docx"})

    def test_resolve_args_supports_negative_index_and_jsonpath_filter(self):
        from src.quanta_v3.plan_executor import resolve_args

        step_outputs = {
            "s1": {
                "ok": True,
                "items": [
                    {
                        "id": "post-1",
                        "comments": [
                            {"id": "c-1", "content": "Bình luận cũ"},
                            {"id": "c-2", "content": "Bình luận kiểm thử xóa riêng E2E"},
                        ],
                    }
                ],
            }
        }
        neg = resolve_args({"commentId": "$s1.items[0].comments[-1].id"}, step_outputs)
        self.assertEqual(neg, {"commentId": "c-2"})

        jp = resolve_args(
            {"commentId": "$s1.items[0].comments[?(@.content == 'Bình luận cũ')].id"},
            step_outputs,
        )
        self.assertEqual(jp, {"commentId": "c-1"})

    async def test_forum_delete_comment_and_confirmation_gate(self):
        from src.quanta_v3 import ExecutionResult, PlanExecutor, execute_v3_tool, FlowSessionStore

        sample_posts = [
            {
                "id": "post-c1",
                "title": "Bài mẫu",
                "authorName": "TS. A",
                "authorEmail": "other@uth.edu.vn",
                "content": "Nội dung mẫu",
                "comments": [
                    {"id": "cmt-other", "authorEmail": "other@uth.edu.vn", "authorName": "GV B", "content": "Bình luận người khác"},
                    {"id": "cmt-mine", "authorEmail": "gv@uth.edu.vn", "authorName": "GV A", "content": "Bình luận của tôi cần xóa"},
                ],
            }
        ]
        with mock.patch("src.quanta_v3.executors.social_exec.fetch_social_list", new=mock.AsyncMock(return_value=sample_posts)):
            listed = await execute_v3_tool("forum.listPosts", {"query": "", "limit": 5}, {"userEmail": "gv@uth.edu.vn"}, "xem bài")
            self.assertTrue(listed["ok"])
            self.assertEqual(len(listed["items"][0]["comments"]), 2)
            self.assertEqual(listed["items"][0]["comments"][1]["id"], "cmt-mine")

            denied = await execute_v3_tool(
                "forum.managePost",
                {"operation": "delete_comment", "postId": "post-c1", "commentId": "cmt-other"},
                {"userEmail": "gv@uth.edu.vn", "userRole": "lecturer"},
                "xóa bình luận",
            )
            self.assertFalse(denied["ok"])
            self.assertEqual(denied["error"], "FORUM_PERMISSION_DENIED")

            tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
            tmp_db.close()
            try:
                store = FlowSessionStore(sqlite_path=tmp_db.name)
                executor = PlanExecutor(session_store=store)
                paused = await executor.execute_plan(
                    steps=[{"id": "s1", "tool": "forum.managePost", "args": {"operation": "delete_comment", "postId": "post-c1", "commentId": "cmt-mine"}}],
                    snapshot={"userId": "u-1", "userEmail": "gv@uth.edu.vn"},
                    context={"currentScreen": "forum"},
                    user_message="xóa bình luận của tôi",
                )
                self.assertEqual(paused.status, "paused_confirm")
                self.assertIn("bình luận", paused.actions[-1]["data"]["summary"])
            finally:
                Path(tmp_db.name).unlink(missing_ok=True)

            ok_res = await execute_v3_tool(
                "forum.managePost",
                {"operation": "delete_comment", "postId": "post-c1", "content": "cần xóa"},
                {"userEmail": "gv@uth.edu.vn", "userRole": "lecturer"},
                "xóa bình luận",
            )
            self.assertTrue(ok_res["ok"])
            self.assertEqual(ok_res["action"]["data"]["actionType"], "delete_forum_comment")
            self.assertEqual(ok_res["v3_command"]["params"]["operation"], "delete_comment")
            self.assertEqual(ok_res["v3_command"]["params"]["commentId"], "cmt-mine")
            self.assertEqual(ok_res["v3_command"]["visualSteps"][0]["kind"], "navigate")

    async def test_all_be_visual_steps_and_uimap_contract_parity(self):
        ui_map_path = REPO_ROOT / "src" / "config" / "quantaUIAddressMap.json"
        ui_map = json.loads(ui_map_path.read_text(encoding="utf-8"))
        known_ids = set((ui_map.get("elements") or {}).keys())

        exec_dir = AI_SERVICE_ROOT / "src" / "quanta_v3" / "executors"
        valid_kinds = {"navigate", "open_modal", "type", "fake_click", "sync_spotlight", "cursor"}
        tid_fields = {"testId", "triggerTestId", "modalTestId", "closeTestId", "spotlightTestId"}

        for py_file in exec_dir.glob("*.py"):
            src_txt = py_file.read_text(encoding="utf-8")
            self.assertNotIn("targetTestId", src_txt, f"Legacy targetTestId still present in {py_file.name}")

        out_cmds = []
        with (
            mock.patch("src.quanta_v3.executors.account_exec.http_json_with_status", new=mock.AsyncMock(return_value={"ok": True, "status_code": 200, "data": {"id": "u-1"}})),
            mock.patch("src.quanta_v3.executors.account_exec.sync_auth_preferences", new=mock.AsyncMock(return_value={"ok": True})),
            mock.patch("src.quanta_v3.executors.social_exec.fetch_social_list", new=mock.AsyncMock(return_value=[])),
            mock.patch("src.quanta_v3.executors.social_exec.sync_auth_preferences", new=mock.AsyncMock(return_value={"ok": True})),
            mock.patch("src.quanta_v3.executors.social_exec.http_patch_json", new=mock.AsyncMock(return_value={"ok": True})),
            mock.patch("src.quanta_v3.executors.support_exec.get_system_feature_flags", return_value={}),
            mock.patch("src.quanta_v3.executors.social_exec.get_system_feature_flags", return_value={}),
        ):
            from src.quanta_v3 import execute_v3_tool
            ctx = {"userId": "u-1", "userEmail": "gv@uth.edu.vn", "currentScreen": "dashboard"}
            out_cmds.append(await execute_v3_tool("account.manage", {"action": "update_profile", "phone": "0901"}, ctx, "đổi sđt"))
            out_cmds.append(await execute_v3_tool("account.manage", {"action": "toggle_particles", "enabled": False}, ctx, "tắt tuyết"))
            out_cmds.append(await execute_v3_tool("account.manage", {"action": "revoke_sessions"}, ctx, "thu hồi phiên"))
            out_cmds.append(await execute_v3_tool("payment.manage", {"action": "validate_voucher", "code": "UTH10"}, ctx, "kiểm tra mã"))
            out_cmds.append(await execute_v3_tool("payment.manage", {"action": "create_order", "plan_id": "plan-pro-m", "plan_code": "PRO_MONTH"}, ctx, "mua gói"))
            out_cmds.append(await execute_v3_tool("qgroup.setMute", {"targetId": "g-1", "targetName": "Tân", "muted": True}, ctx, "tắt thông báo"))
            out_cmds.append(await execute_v3_tool("forum.managePost", {"operation": "create", "title": "Tiêu đề", "content": "Nội dung"}, ctx, "đăng bài"))
            out_cmds.append(await execute_v3_tool("support.prepareTicket", {"title": "Lỗi", "description": "Chi tiết lỗi dài hơn 15 ký tự"}, ctx, "gửi ticket"))

        for res in out_cmds:
            self.assertTrue(res["ok"], f"Unexpected failure in contract parity call: {res}")
            vcmd = res["v3_command"]
            for step in vcmd.get("visualSteps", []):
                self.assertIn(step.get("kind"), valid_kinds, f"Invalid visualStep without v3.1 kind: {step}")
                for k in tid_fields:
                    tid = step.get(k)
                    if tid:
                        if str(tid).startswith("pricing-select-"):
                            continue
                        self.assertIn(tid, known_ids, f"Executor visualStep {k}='{tid}' missing from quantaUIAddressMap.json")

    def test_closed_world_ui_facts_for_profile_modal(self):
        from src.quanta_v3.orchestrator import _build_closed_world_ui_facts

        facts = _build_closed_world_ui_facts(
            "Trong hộp thoại Hồ sơ cá nhân có nút đổi mật khẩu trực tiếp không?",
            "dashboard",
        )
        self.assertIn("CLOSED-WORLD", facts)
        self.assertIn("Hồ sơ", facts)
        self.assertNotIn("profile-save-btn", facts)

    async def test_auto_heal_missing_lookup_step_on_self_referenced_forum_delete(self):
        from src.quanta_v3 import FlowSessionStore, PlanExecutor

        tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp_db.close()
        try:
            store = FlowSessionStore(sqlite_path=tmp_db.name)
            executor = PlanExecutor(session_store=store)
            fake_list = {"ok": True, "id": "post-99", "items": [{"id": "post-99", "title": "Bài E2E"}], "url": "", "error": ""}
            with mock.patch("src.quanta_v3.plan_executor.execute_v3_tool", new=mock.AsyncMock(return_value=fake_list)):
                res = await executor.execute_plan(
                    steps=[{"id": "s1", "tool": "forum.managePost", "args": {"operation": "delete", "postId": "$s1.items[0].id"}}],
                    snapshot={"userId": "u-1", "userEmail": "gv@uth.edu.vn"},
                    context={"currentScreen": "forum"},
                    user_message='Xóa bài viết "Bài E2E"',
                )
            self.assertEqual(res.status, "paused_confirm")
            self.assertEqual(res.stepsExecuted[0]["tool"], "forum.listPosts")
            self.assertIn("Bài E2E", res.actions[-1]["data"]["summary"])
            self.assertEqual(res.pausedSession["remainingSteps"][0]["args"]["postId"], "$s1.items[0].id")
        finally:
            Path(tmp_db.name).unlink(missing_ok=True)

    async def test_forum_list_posts_parses_forum_meta_and_searches_comments(self):
        from src.quanta_v3 import execute_v3_tool

        sample_posts = [
            {
                "id": "post-meta-1",
                "title": None,
                "authorName": "TS. A",
                "content": '<!--FORUM_META:{"title":"Tiêu đề Meta E2E","category":"qa"}-->\nNội dung chính.',
                "comments": [{"id": "c-m1", "authorName": "GV", "authorEmail": "gv@uth.edu.vn", "content": "Bình luận mục tiêu ABC"}],
            }
        ]
        with mock.patch("src.quanta_v3.executors.social_exec.fetch_social_list", new=mock.AsyncMock(return_value=sample_posts)):
            by_title = await execute_v3_tool("forum.listPosts", {"query": "Tiêu đề Meta E2E"}, {}, "tìm bài")
            self.assertEqual(len(by_title["items"]), 1)
            self.assertEqual(by_title["items"][0]["title"], "Tiêu đề Meta E2E")

            by_cmt = await execute_v3_tool("forum.listPosts", {"query": "Bình luận mục tiêu ABC"}, {}, "tìm bình luận")
            self.assertEqual(len(by_cmt["items"]), 1)
            self.assertEqual(by_cmt["items"][0]["id"], "post-meta-1")

    async def test_auto_heal_missing_list_plans_triggers_payment_confirmation_gate(self):
        from src.quanta_v3 import FlowSessionStore, PlanExecutor

        tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp_db.close()
        try:
            store = FlowSessionStore(sqlite_path=tmp_db.name)
            executor = PlanExecutor(session_store=store)
            fake_plans = {
                "ok": True,
                "id": "plan_free",
                "items": [
                    {"id": "plan_free", "code": "FREE", "name": "Gói Trải Nghiệm"},
                    {"id": "plan_pro_monthly", "code": "PRO_MONTH", "name": "Gói PRO (Tháng)"},
                ],
                "url": "",
                "error": "",
            }
            import copy
            with mock.patch(
                "src.quanta_v3.plan_executor.execute_v3_tool",
                new=mock.AsyncMock(side_effect=lambda *a, **kw: copy.deepcopy(fake_plans)),
            ):
                res = await executor.execute_plan(
                    steps=[{"id": "s2", "tool": "payment.manage", "args": {"action": "create_order", "plan_code": "PRO_MONTH", "plan_id": "$s1.items[0].id"}}],
                    snapshot={"userId": "u-1", "userEmail": "gv@uth.edu.vn"},
                    context={"currentScreen": "forum"},
                    user_message="Tạo đơn hàng nâng cấp gói Pro tháng ngay",
                )
            self.assertEqual(res.status, "paused_confirm")
            self.assertEqual(res.actions[-1]["data"]["dangerLevel"], "payment")
            self.assertEqual(res.actions[-1]["data"]["targetLabel"], "PRO_MONTH")
            self.assertEqual(res.stepOutputs["s1"]["items"][0]["id"], "plan_pro_monthly")

            # Without explicit plan_code, 2-plan list pauses cleanly for user disambiguation instead of guessing by regex
            with mock.patch(
                "src.quanta_v3.plan_executor.execute_v3_tool",
                new=mock.AsyncMock(side_effect=lambda *a, **kw: copy.deepcopy(fake_plans)),
            ):
                res_amb = await executor.execute_plan(
                    steps=[{"id": "s2", "tool": "payment.manage", "args": {"action": "create_order", "plan_id": "$s1.items[0].id"}}],
                    snapshot={"userId": "u-2", "userEmail": "gv2@uth.edu.vn"},
                    context={"currentScreen": "forum"},
                    user_message="Nâng cấp gói cước",
                )
            self.assertEqual(res_amb.status, "paused_disambiguation")
            self.assertEqual(res_amb.actions[-1]["type"], "disambiguation_choices")
        finally:
            Path(tmp_db.name).unlink(missing_ok=True)

    def test_google_genai_types_migration_no_legacy_generativeai_import(self):
        from google.genai import types as genai_types
        from src.quanta_v3 import OpenAPIToolBridge, get_v3_tool_declarations
        from src.quanta_v3.tools_catalog import get_v3_genai_tool

        quanta_dir = AI_SERVICE_ROOT / "src" / "quanta_v3"
        for fname in ("tools_catalog.py", "openapi_bridge.py", "orchestrator.py"):
            src_txt = (quanta_dir / fname).read_text(encoding="utf-8")
            self.assertNotIn("google.generativeai", src_txt, f"Legacy import still in {fname}")
            self.assertIn("from google.genai import types", src_txt, f"Missing google.genai.types in {fname}")

        tool_obj = get_v3_tool_declarations()
        self.assertIsNotNone(tool_obj)
        self.assertIsInstance(tool_obj, genai_types.Tool)
        self.assertEqual(len(tool_obj.function_declarations), len(V3_TOOLS))
        self.assertIsInstance(get_v3_genai_tool(domains=["qgroup_forum"]), genai_types.Tool)

        sample_doc = {
            "paths": {
                "/custom/health-probe": {
                    "get": {
                        "tags": ["quanta_tool"],
                        "summary": "Thử nghiệm schema OpenAPI",
                        "operationId": "get_custom_probe",
                        "parameters": [{"name": "limit", "in": "query", "schema": {"type": "integer"}}],
                    }
                }
            },
            "components": {"schemas": {}},
        }
        bridge = OpenAPIToolBridge(service_urls={"exam": "http://127.0.0.1:8005"})
        bridge._tools = bridge.parse_openapi_document("exam", "http://127.0.0.1:8005", sample_doc)
        bridge._raw_schemas = {"exam": sample_doc}
        decls = bridge.to_genai_declarations()
        self.assertEqual(len(decls), 1)
        self.assertIsInstance(decls[0], genai_types.FunctionDeclaration)
        self.assertEqual(decls[0].parameters.type, genai_types.Type.OBJECT)

    def test_planner_domain_filtering_compression_and_safety_fallback(self):
        from src.quanta_v3.orchestrator import _build_planner_prompt
        from src.quanta_v3.tools_catalog import ALWAYS_CORE_TOOLS, select_planner_tools

        snap = {
            "userId": "u-1",
            "userEmail": "gv@uth.edu.vn",
            "role": "lecturer",
            "currentScreen": "forum",
            "activeBookId": "",
            "activeBookName": None,
            "step3QuestionsCount": None,
            "openModalId": "",
            "documentsSummary": {"count": 0, "items": []},
            "examsSummary": {"items": []},
            "quotaSummary": {"planCode": "FREE", "exhausted": False},
        }

        unfiltered_prompt = _build_planner_prompt(snap, "", [], route_info=None, user_message="")
        forum_prompt = _build_planner_prompt(
            snap,
            "",
            [],
            route_info={"domains": ["forum"], "route_mode": "semantic_e5"},
            user_message="Xóa bình luận bài viết trên diễn đàn",
        )
        qgroup_prompt = _build_planner_prompt(
            {**snap, "currentScreen": "qgroup"},
            "",
            [],
            route_info={"domains": ["qgroup"], "route_mode": "semantic_e5"},
            user_message="Tắt thông báo nhóm Toán rời rạc trên Q-Group",
        )
        support_prompt = _build_planner_prompt(
            {**snap, "currentScreen": "support"},
            "",
            [],
            route_info={"domains": ["support"], "route_mode": "semantic_e5"},
            user_message="Tạo phiếu hỗ trợ lỗi xuất đề",
        )

        # Focused single-domain prompts are significantly shorter than unfiltered 23-tool prompt
        self.assertLess(len(forum_prompt), int(len(unfiltered_prompt) * 0.72))
        self.assertLess(len(qgroup_prompt), int(len(unfiltered_prompt) * 0.75))
        self.assertLess(len(support_prompt), int(len(unfiltered_prompt) * 0.65))

        # Core + domain tools retained, unrelated tools dropped
        forum_tools = select_planner_tools(["forum"], "forum", "Xóa bình luận bài viết trên diễn đàn")
        self.assertTrue(ALWAYS_CORE_TOOLS.issubset(forum_tools.keys()))
        self.assertIn("forum.managePost", forum_tools)
        self.assertNotIn("exam.generate", forum_tools)
        self.assertNotIn("payment.manage", forum_tools)

        # Empty/None/unknown/fallback_all/>=4 expanded domains safely fall back to full V3_TOOLS;
        # docs_generate & 2-domain merges remain pruned while keeping exam.export
        self.assertEqual(len(select_planner_tools([], "forum", "xóa bài")), len(V3_TOOLS))
        self.assertEqual(len(select_planner_tools(["unknown_domain"], "forum", "xóa bài")), len(V3_TOOLS))
        self.assertEqual(
            len(select_planner_tools(["forum"], "forum", "xóa bài", route_mode="fallback_all")),
            len(V3_TOOLS),
        )
        self.assertEqual(
            len(select_planner_tools(["docs_generate", "review_bank_export", "qgroup", "forum"], "generate", "đa miền")),
            len(V3_TOOLS),
        )
        docs_gen_tools = select_planner_tools(
            ["docs_generate"],
            "generate",
            "Sinh 10 câu hỏi từ giáo trình rồi xuất ra file Word",
        )
        self.assertLess(len(docs_gen_tools), len(V3_TOOLS))
        self.assertIn("exam.generate", docs_gen_tools)
        self.assertIn("exam.export", docs_gen_tools)
        merged_tools = select_planner_tools(
            ["docs_generate", "review_bank_export"],
            "generate",
            "Sinh 10 câu hỏi từ giáo trình rồi xuất ra file Word",
        )
        self.assertLess(len(merged_tools), len(V3_TOOLS))
        self.assertIn("exam.generate", merged_tools)
        self.assertIn("exam.reviewAction", merged_tools)
        self.assertIn("exam.export", merged_tools)

        # Empty/None/False fields stripped from compact_snap; mandatory rules retained
        self.assertNotIn('"activeBookId"', forum_prompt)
        self.assertNotIn('"activeBookName"', forum_prompt)
        self.assertNotIn('"quotaExhausted"', forum_prompt)
        self.assertNotIn('"recentBooks"', forum_prompt)
        self.assertIn("$s1.items[0].id", forum_prompt)
        self.assertIn("forum.managePost", forum_prompt)
        self.assertIn("qgroup.chatManage", qgroup_prompt)
        self.assertIn("autoSubmit: false", support_prompt)
        self.assertNotIn("FLOW TEMPLATES:", unfiltered_prompt)
        self.assertNotIn("exam.full_4_steps", unfiltered_prompt)
        self.assertIn("exam.generate", unfiltered_prompt)
        self.assertIn("exam.export", unfiltered_prompt)

    async def test_openapi_select_relevant_tools_min_score_and_top_k_5(self):
        paths = {}
        for idx in range(8):
            paths[f"/items/resource_{idx}"] = {
                "get": {
                    "tags": ["quanta_tool"],
                    "summary": f"Tra cứu tài nguyên số {idx} về giáo trình",
                    "operationId": f"get_res_{idx}",
                }
            }
        paths["/unrelated/weather"] = {
            "get": {
                "tags": ["quanta_tool"],
                "summary": "Dự báo thời tiết ngoài trời",
                "operationId": "get_weather",
            }
        }
        bridge = OpenAPIToolBridge(service_urls={"document": "http://127.0.0.1:8002"})
        bridge._tools = bridge.parse_openapi_document(
            "document",
            "http://127.0.0.1:8002",
            {"paths": paths, "components": {"schemas": {}}},
        )
        bridge._last_refresh_ts = 1e12

        # Lexical fallback: default top_k=5 and min_score drops unrelated endpoint
        with mock.patch.object(bridge, "_embed_texts", new=mock.AsyncMock(return_value=None)):
            lex_picked = await bridge.select_relevant_tools("tra cứu giáo trình")
        self.assertEqual(len(lex_picked), 5)
        self.assertTrue(all("weather" not in spec.tool_name for spec in lex_picked))

        # Embedding path: min_score filters out orthogonal vectors (< 0.45)
        bridge._tool_embeddings = {
            name: ([1.0, 0.0] if "weather" not in name else [0.0, 1.0])
            for name in bridge._tools
        }
        with mock.patch.object(bridge, "_embed_texts", new=mock.AsyncMock(return_value=[[1.0, 0.0]])):
            emb_picked = await bridge.select_relevant_tools("tra cứu giáo trình")
        self.assertEqual(len(emb_picked), 5)
        self.assertTrue(all("weather" not in spec.tool_name for spec in emb_picked))

    def test_planner_ui_discovery_across_global_sidebar_and_tabs(self):
        from src.quanta_v3.ui_whitelist import build_planner_ui_candidates

        for query, expected_id in (
            ("vào đường link tiktok của web", "sidebar-social-tiktok-link"),
            ("mở kênh facebook", "sidebar-social-facebook-link"),
            ("xem kênh youtube", "sidebar-social-youtube-link"),
            ("mở thư viện dùng chung", "textbook-header-tab-library-btn"),
            ("bật tắt hiệu ứng hạt", "topheader-particle-toggle-btn"),
        ):
            block = build_planner_ui_candidates(query, current_screen="bank", limit=8)
            self.assertIn("UI_CANDIDATES", block, msg=f"Missing UI_CANDIDATES for query={query}")
            self.assertIn(expected_id, block, msg=f"Expected {expected_id} in candidates for query={query}")
            self.assertNotIn("admin-", block)

    async def test_root_cause_planner_executor_and_verifier_contracts(self):
        from src.quanta_v3.executors.social_exec import exec_forum_manage_post
        from src.quanta_v3.llm_runtime import verify_and_sanitize_reply
        from src.quanta_v3.orchestrator import _build_planner_prompt

        prompt = _build_planner_prompt(
            {"userId": "u1", "currentScreen": "bank"},
            "",
            [],
            route_info={"domains": ["general_admin"], "route_mode": "semantic"},
            user_message="mở thư viện dùng chung",
        )
        self.assertIn('"mode":"clarify"', prompt)
        self.assertIn("textbook-header-tab-library-btn", prompt)
        self.assertIn("tab", prompt)

        # Executor refuses empty forum comment/post instead of writing placeholder text
        cmt_res = await exec_forum_manage_post({"operation": "comment"}, {"userEmail": "gv@vnu.edu.vn"}, "bình luận")
        self.assertFalse(cmt_res["ok"])
        self.assertEqual(cmt_res["error"], "MISSING_COMMENT_CONTENT")

        post_res = await exec_forum_manage_post({"operation": "create"}, {"userEmail": "gv@vnu.edu.vn"}, "đăng bài")
        self.assertFalse(post_res["ok"])
        self.assertEqual(post_res["error"], "MISSING_POST_CONTENT")

        # Verifier recognizes v3 virtual_hands(support.ticket) without false no_ticket replacement
        v3_ticket_action = [
            {
                "type": "virtual_hands",
                "data": {
                    "actionType": "v3_command",
                    "v3Command": {"command": "support.ticket", "params": {"autoSubmit": False}},
                },
            }
        ]
        keep_msg = "Dạ em đã soạn sẵn Thẻ Phiếu Hỗ Trợ ở bên dưới. Thầy/Cô bấm Gửi Ticket nhé."
        self.assertEqual(verify_and_sanitize_reply(keep_msg, v3_ticket_action, "viết support"), keep_msg)

        # Verifier strips forged UI confirm badges & internal error leaks cleanly (no intent regex rewrites after C6 Mục 10)
        bogus_link_msg = "Dạ em xong.\n> **✓ Đã xác nhận hoàn tất trên giao diện thực tế** (1/1 bước)."
        cleaned = verify_and_sanitize_reply(bogus_link_msg, [], "vào tiktok")
        self.assertNotIn("Đã xác nhận hoàn tất", cleaned)

        # Planner prompt exposes ui.openView allowed actionType enums, omits toggle_particles from ui.openView, and binds export flows to exam.full_4_steps
        self.assertTrue("actionType(" in prompt or "actionType*(" in prompt)
        self.assertIn("open_billing", prompt)
        self.assertIn("exam.export", prompt)
        self.assertNotIn("toggle_particles", prompt.split("- `ui.openView`")[1].split("\n")[0])
        self.assertNotIn('ui.openView` (`actionType:"toggle_particles"', prompt)
        self.assertIn("xuất/lưu file", prompt)

    async def test_shared_library_doc_list_acronym_match_and_react_dedup(self):
        from src.quanta_v3.executors.common import match_text_score
        from src.quanta_v3.executors.docs_exec import exec_doc_list
        from src.quanta_v3.orchestrator import _run_readonly_react_path

        # Accent-insensitive + mathematical acronym matching without hardcoded dictionaries
        self.assertGreater(match_text_score("Tư tưởng Hồ Chí Minh", "BAI GIANG Tu tuong HCM - LLCT.pdf"), 0.5)
        self.assertGreater(match_text_score("tu tuong hcm", "Giáo trình Tư tưởng Hồ Chí Minh.pdf"), 0.5)
        self.assertGreater(match_text_score("lịch sử đảng", "GIÁO TRÌNH LỊCH SƯ ĐẢNG CỘNG SẢN VIỆT NAM . PDF.1.pdf"), 0.5)
        self.assertEqual(match_text_score("Tư tưởng Hồ Chí Minh", "Vật lý 1 và thí nghiệm - 2010.pdf"), 0.0)

        # exec_doc_list fetches BOTH personal (scope=my) and shared library (scope=shared)
        my_docs = [{"id": "tb-own", "user_id": "lec-001", "name": "Cơ sở dữ liệu.pdf", "is_shared": 0, "status": "ready"}]
        shared_docs = [
            {"id": "tb-sh-1", "user_id": "usr-other", "name": "BAI GIANG Tu tuong HCM - LLCT.pdf", "is_shared": 1, "status": "ready"},
            {"id": "tb-sh-2", "user_id": "usr-other", "name": "Toan roi rac 2 - 2016.pdf", "is_shared": 1, "status": "ready"},
        ]

        async def _fake_get(url, headers=None, params=None, timeout=2.5):
            sc = (params or {}).get("scope")
            if sc == "shared":
                return {"documents": shared_docs}
            return {"documents": my_docs}

        with mock.patch("src.quanta_v3.executors.docs_exec.http_get_json", side_effect=_fake_get):
            res_hcm = await exec_doc_list(
                {"keyword": "Tư tưởng Hồ Chí Minh", "include_shared": True},
                {"userId": "lec-001", "userEmail": "lecturer@vnu.edu.vn"},
                "tìm giáo trình tư tưởng HCM",
            )
            self.assertTrue(res_hcm["ok"])
            self.assertEqual(res_hcm["id"], "tb-sh-1")
            self.assertEqual(res_hcm["sharedCount"], 1)

            res_miss = await exec_doc_list(
                {"keyword": "Sinh học phân tử", "include_shared": True},
                {"userId": "lec-001", "userEmail": "lecturer@vnu.edu.vn"},
                "tìm sách sinh học phân tử",
            )
            self.assertEqual(res_miss["items"], [])
            self.assertEqual(res_miss["totalAvailable"], 3)
            self.assertIn("keyword=''", res_miss.get("note", ""))

        # ReAct readonly path blocks identical repeated tool calls instead of looping 4x
        fc_dup = SimpleNamespace(name="doc.list", args={"keyword": "Không tồn tại"})
        part_dup = SimpleNamespace(function_call=fc_dup, text=None)
        part_final = SimpleNamespace(function_call=None, text="Dạ chưa có sách khớp trong kho.")
        resp_call = SimpleNamespace(candidates=[SimpleNamespace(content=SimpleNamespace(parts=[part_dup]))])
        resp_text = SimpleNamespace(candidates=[SimpleNamespace(content=SimpleNamespace(parts=[part_final]))])

        llm_calls = {"n": 0}

        def _fake_llm(*args, **kwargs):
            llm_calls["n"] += 1
            return resp_call if llm_calls["n"] <= 2 else resp_text

        fake_gen = SimpleNamespace(
            _build_gemini_contents=lambda m, h, a: [SimpleNamespace(role="user", parts=[])],
        )
        exec_counter = {"n": 0}

        async def _fake_exec_tool(name, targs, ctx, msg, generator=None):
            exec_counter["n"] += 1
            return {"ok": True, "id": "", "items": [], "url": "", "error": ""}

        events = []
        with mock.patch("src.quanta_v3.orchestrator._generate_step_with_fallback", side_effect=_fake_llm), \
             mock.patch("src.quanta_v3.orchestrator.execute_v3_tool", side_effect=_fake_exec_tool):
            async for ev in _run_readonly_react_path(
                fake_gen,
                "tìm sách xyz",
                [],
                {"currentScreen": "dashboard", "userId": "lec-001"},
                None,
                {"domains": ["docs_generate"], "route_mode": "semantic_e5"},
                {"prompt": 0, "completion": 0},
            ):
                events.append(ev)

        done_ev = next(e for e in events if e.get("type") == "_react_done")
        # Called twice by LLM, but actually executed and traced ONLY once (with argsSig recorded)
        self.assertEqual(exec_counter["n"], 1)
        self.assertEqual(len(done_ev["toolTrace"]), 1)
        self.assertTrue(done_ev["toolTrace"][0].get("argsSig"))
        self.assertIn("chưa có sách khớp", done_ev["reply"])

        # Compound search + generate intent must classify as action_command (not readonly_qa)
        from src.copilot_router import classify_execution_mode
        for action_q in (
            "vậy em hãy tìm tài liệu có liên quan đến giải tích để sinh 20 câu đi, giáo trình nào cũng dc",
            "tìm bài toán rời rạc rồi xuất đề pdf giúp tôi",
            "làm sao để sinh 20 câu hỏi từ giáo trình?",
        ):
            res_mode = classify_execution_mode(action_q)
            if action_q.startswith("làm sao"):
                self.assertNotEqual(res_mode["source"], "imperative_guard")
            else:
                self.assertEqual(res_mode["mode"], "action_command", msg=f"Wrong mode for: {action_q}")

    async def test_doc_list_topic_rag_fallback_and_async_chain_narration(self):
        from src.quanta_v3.executors.docs_exec import exec_doc_list
        from src.quanta_v3.orchestrator import _build_fast_phase3_reply
        from src.quanta_v3.plan_executor import ExecutionResult

        shared_docs = [
            {"id": "tb-055", "user_id": "usr-other", "name": "Toán kỹ thuật - 2013.pdf", "is_shared": 1, "status": "ready"},
            {"id": "tb-072", "user_id": "usr-other", "name": "Lịch sử Đảng.pdf", "is_shared": 1, "status": "ready"},
        ]

        async def _fake_get(url, headers=None, params=None, timeout=2.5):
            if (params or {}).get("scope") == "shared":
                return {"documents": shared_docs}
            return {"documents": []}

        async def _fake_post(url, headers=None, json_body=None, timeout=3.0):
            return {
                "citationCards": [
                    {
                        "document_id": "tb-055",
                        "chapter": "Chương 2: Các phép biến đổi tích phân",
                        "highlightExcerpt": "Biến đổi Laplace và tích phân suy rộng trong giải tích kỹ thuật.",
                    }
                ]
            }

        with (
            mock.patch("src.quanta_v3.executors.docs_exec.http_get_json", side_effect=_fake_get),
            mock.patch("src.quanta_v3.executors.docs_exec.http_post_json", side_effect=_fake_post),
            mock.patch("src.quanta_v3.executors.docs_exec.db_query", return_value=[]),
        ):
            res_topic = await exec_doc_list(
                {"keyword": "giải tích", "include_shared": True},
                {"userId": "lec-001", "userEmail": "lecturer@vnu.edu.vn"},
                "tìm tài liệu có liên quan đến giải tích",
            )
            self.assertTrue(res_topic["ok"])
            self.assertEqual(res_topic["id"], "tb-055")
            self.assertEqual(res_topic["matchSource"], "topic_rag")
            self.assertEqual(res_topic["items"][0]["matchSource"], "content_rag")

        # Async 4-step pipeline narration must NOT falsely claim Step 4 export already ran at T=0s
        exec_res = ExecutionResult(
            ok=True,
            status="completed",
            stepsExecuted=[
                {"id": "s2", "tool": "exam.generate", "ok": True},
                {"id": "s3", "tool": "ui.openView", "args": {"actionType": "wait_for", "waitScreen": "review"}, "ok": True},
                {"id": "s7", "tool": "exam.export", "ok": True},
            ],
            stepOutputs={"s7": {"action": {"type": "virtual_hands"}}},
            v3Commands=[
                {"commandId": "exam.generate", "params": {"bookName": "Toán kỹ thuật - 2013.pdf", "questionCount": 20}},
                {"commandId": "exam.export", "params": {"format": "docx"}},
            ],
        )
        reply = _build_fast_phase3_reply(exec_res)
        self.assertIn("kích hoạt chuỗi tự động từ Bước 2", reply)
        self.assertIn("Toán kỹ thuật - 2013.pdf", reply)
        self.assertIn("tự động chờ AI sinh xong", reply)
        self.assertNotIn("đã kích hoạt thao tác xuất đề thi", reply)

    async def test_planner_json_lock_retry_clarify_casual_react_and_conditional_screen_bonus(self):
        from src.copilot_router import route_intent
        from src.quanta_v3.orchestrator import run_quanta_v3_stream

        # 1. scr_bonus acts ONLY as tie-breaker on short/ambiguous queries, not explicit cross-screen commands
        ri_explicit = route_intent("mở diễn đàn và đăng bài viết mới giúp tôi", current_screen="upload")
        self.assertIn("forum", ri_explicit["domains"])
        # Because explicit query has high lexical/semantic clarity, upload screen doesn't overtake forum
        self.assertEqual(ri_explicit["domains"][0], "forum")

        # 2. Phase 1 Planner locks response_mime_type='application/json', retries once on broken JSON, and succeeds on clarify
        call_records = []

        def _fake_generate(generator, sys_inst, contents, tools, tool_mode=None, token_tally=None, **kwargs):
            call_records.append(
                {
                    "fast_json": kwargs.get("fast_json"),
                    "response_mime_type": kwargs.get("response_mime_type"),
                    "tool_mode": tool_mode,
                    "tools": tools,
                }
            )
            idx = len(call_records)
            if idx == 1:
                txt = 'Dạ để em kiểm tra bài viết giúp Thầy/Cô nhé.'
            else:
                txt = '{"mode": "clarify", "question": "Dạ Thầy/Cô muốn bình luận nội dung gì vào bài viết ạ?"}'
            return SimpleNamespace(
                candidates=[SimpleNamespace(content=SimpleNamespace(parts=[SimpleNamespace(function_call=None, text=txt)]))],
                usage_metadata=SimpleNamespace(prompt_token_count=120, candidates_token_count=25),
            )

        fake_gen = SimpleNamespace(model=object(), model_name="gemini-3-flash-preview", _build_gemini_contents=lambda m, h, a: [m])
        events_clarify = []
        with (
            mock.patch("src.quanta_v3.orchestrator.route_intent", return_value={"domains": ["qgroup_forum"], "route_mode": "semantic_e5"}),
            mock.patch("src.quanta_v3.orchestrator.classify_execution_mode", return_value={"mode": "action_command", "source": "onnx_e5"}),
            mock.patch("src.quanta_v3.orchestrator.build_unified_state_snapshot", new=mock.AsyncMock(return_value={"currentScreen": "forum", "quotaSummary": {}})),
            mock.patch("src.quanta_v3.orchestrator.retrieve_episodic_examples", new=mock.AsyncMock(return_value=[])),
            mock.patch("src.quanta_v3.orchestrator._generate_step_with_fallback", side_effect=_fake_generate),
        ):
            async for ev in run_quanta_v3_stream(fake_gen, "bình luận vào bài vừa đăng", history=[], context={"currentScreen": "forum", "userId": "u1"}):
                events_clarify.append(ev)

        done_clarify = next(e for e in events_clarify if e.get("type") == "done")
        self.assertEqual(len(call_records), 2)
        self.assertIsNone(call_records[0]["response_mime_type"])
        self.assertFalse(bool(call_records[0]["fast_json"]))
        self.assertEqual(call_records[0]["tool_mode"], "ANY")
        self.assertTrue(bool(call_records[0]["tools"]))
        self.assertIn("nội dung gì", done_clarify["reply"])
        self.assertNotIn('"mode"', done_clarify["reply"])

        # 3. Structured plan branch passes Native tools + tool_mode='ANY' and keeps JSON fallback compatible
        plan_calls = []

        def _fake_plan_gen(generator, sys_inst, contents, tools, tool_mode=None, token_tally=None, **kwargs):
            plan_calls.append((tool_mode, kwargs.get("response_mime_type"), bool(tools)))
            txt = '{"mode":"plan","steps":[{"id":"s1","tool":"ui.openView","args":{"actionType":"navigate","targetScreen":"forum"}}]}'
            return SimpleNamespace(
                candidates=[SimpleNamespace(content=SimpleNamespace(parts=[SimpleNamespace(function_call=None, text=txt)]))],
                usage_metadata=SimpleNamespace(prompt_token_count=90, candidates_token_count=20),
            )

        events_plan = []
        with (
            mock.patch("src.quanta_v3.orchestrator.route_intent", return_value={"domains": ["qgroup_forum"], "route_mode": "semantic_e5"}),
            mock.patch("src.quanta_v3.orchestrator.classify_execution_mode", return_value={"mode": "action_command", "source": "onnx_e5"}),
            mock.patch("src.quanta_v3.orchestrator.build_unified_state_snapshot", new=mock.AsyncMock(return_value={"currentScreen": "upload", "quotaSummary": {}})),
            mock.patch("src.quanta_v3.orchestrator.retrieve_episodic_examples", new=mock.AsyncMock(return_value=[])),
            mock.patch("src.quanta_v3.orchestrator._generate_step_with_fallback", side_effect=_fake_plan_gen),
        ):
            async for ev in run_quanta_v3_stream(fake_gen, "mở diễn đàn", history=[], context={"currentScreen": "upload", "userId": "u1"}):
                events_plan.append(ev)

        done_plan = next(e for e in events_plan if e.get("type") == "done")
        self.assertEqual(plan_calls, [("ANY", None, True)])
        self.assertEqual(done_plan["routing"]["v3Path"], "structured_plan")
        self.assertEqual(done_plan["actions"][0]["data"]["targetScreen"], "forum")

        # 4. Casual and Read-only ReAct branches must NOT lock response_mime_type to JSON
        non_json_calls = []

        def _fake_text_gen(generator, sys_inst, contents, tools, tool_mode=None, token_tally=None, **kwargs):
            non_json_calls.append(kwargs.get("response_mime_type"))
            return SimpleNamespace(
                candidates=[SimpleNamespace(content=SimpleNamespace(parts=[SimpleNamespace(function_call=None, text="Dạ chào Thầy/Cô ạ!")]))],
                usage_metadata=SimpleNamespace(prompt_token_count=30, candidates_token_count=10),
            )

        events_casual = []
        with mock.patch("src.quanta_v3.orchestrator._generate_step_with_fallback", side_effect=_fake_text_gen):
            async for ev in run_quanta_v3_stream(fake_gen, "Xin chào Quanta", history=[], context={"currentScreen": "dashboard", "userId": "u1"}):
                events_casual.append(ev)
        self.assertEqual(non_json_calls, [None])
        self.assertIn("chào Thầy/Cô", next(e for e in events_casual if e.get("type") == "done")["reply"])

        non_json_calls.clear()
        events_qa = []
        with (
            mock.patch("src.quanta_v3.orchestrator.route_intent", return_value={"domains": ["general_admin"], "route_mode": "semantic_e5"}),
            mock.patch("src.quanta_v3.orchestrator.classify_execution_mode", return_value={"mode": "readonly_qa", "source": "onnx_e5"}),
            mock.patch("src.quanta_v3.orchestrator._generate_step_with_fallback", side_effect=_fake_text_gen),
        ):
            async for ev in run_quanta_v3_stream(fake_gen, "thang đo Bloom gồm mấy mức?", history=[], context={"currentScreen": "dashboard", "userId": "u1"}):
                events_qa.append(ev)
        self.assertEqual(non_json_calls, [None])
        self.assertEqual(next(e for e in events_qa if e.get("type") == "done")["routing"]["v3Path"], "react_readonly")

    async def test_executor_auto_heals_exam_ui_pipeline_and_clarify_options_resume(self):
        from types import SimpleNamespace
        from src.quanta_v3.orchestrator import run_quanta_v3_stream
        from src.quanta_v3.plan_executor import FlowSessionStore, PlanExecutor

        raw_steps = [
            {"id": "s1", "tool": "doc.list", "args": {"keyword": "Giải tích"}},
            {"id": "s2", "tool": "exam.generate", "args": {"bookId": "$s1.items[0].id", "questionCount": 20}},
            {"id": "s3", "tool": "exam.export", "args": {"format": "pdf"}},
        ]
        healed = PlanExecutor._auto_heal_missing_lookup_steps(raw_steps, {}, "sinh 20 câu xuất pdf")
        healed_tools = [s["tool"] for s in healed]
        self.assertEqual(
            healed_tools,
            ["doc.list", "exam.generate", "ui.openView", "exam.reviewAction", "exam.reviewAction", "ui.openView", "exam.export"],
        )
        self.assertEqual(healed[2]["args"]["actionType"], "wait_for")
        self.assertEqual(healed[2]["args"]["targetScreen"], "review")
        self.assertEqual(healed[3]["args"]["reviewAction"], "approve_all")
        self.assertEqual(healed[4]["args"]["reviewAction"], "proceed_to_bank")
        self.assertEqual(healed[5]["args"]["targetScreen"], "bank")
        self.assertTrue(healed[6]["args"]["viaUi"])
        self.assertEqual(healed[6]["args"]["format"], "pdf")

        # Clarify mode with interactive options persists PAUSED session & resumes on selection
        tmp_db = Path(tempfile.mkdtemp(prefix="q_clarify_")) / "sessions.db"
        store = FlowSessionStore(sqlite_path=str(tmp_db))
        fake_gen = SimpleNamespace(
            model=object(),
            model_name="gemini-3-flash-preview",
            _build_gemini_contents=lambda msg, hist, att: [SimpleNamespace(role="user", parts=[SimpleNamespace(text=msg)])],
        )
        turn_idx = {"n": 0}
        seen_prompts = []

        def _fake_clarify_then_plan(generator, sys_inst, contents, tools, tool_mode=None, token_tally=None, **kwargs):
            turn_idx["n"] += 1
            seen_prompts.append(contents[-1].parts[0].text if contents else "")
            if turn_idx["n"] == 1:
                txt = json.dumps({
                    "mode": "clarify",
                    "question": "Thầy/Cô muốn chỉ sinh câu hỏi Bước 2 hay chạy đủ 4 bước xuất file?",
                    "options": [
                        {"label": "Chỉ sinh 20 câu Bước 2", "replyText": "Chỉ sinh 20 câu Bước 2 để tôi tự duyệt"},
                        {"label": "Sinh & xuất PDF luôn", "replyText": "Sinh 20 câu rồi tự động duyệt và xuất file PDF"},
                    ],
                }, ensure_ascii=False)
            else:
                txt = '{"mode":"plan","steps":[{"id":"s1","tool":"ui.openView","args":{"actionType":"navigate","targetScreen":"generate"}}]}'
            return SimpleNamespace(
                candidates=[SimpleNamespace(content=SimpleNamespace(parts=[SimpleNamespace(function_call=None, text=txt)]))],
                usage_metadata=SimpleNamespace(prompt_token_count=80, candidates_token_count=25),
            )

        ev1, ev2 = [], []
        with (
            mock.patch("src.quanta_v3.orchestrator.get_flow_session_store", return_value=store),
            mock.patch("src.quanta_v3.orchestrator.route_intent", return_value={"domains": ["docs_generate"], "route_mode": "semantic_e5"}),
            mock.patch("src.quanta_v3.orchestrator.classify_execution_mode", return_value={"mode": "action_command", "source": "onnx_e5"}),
            mock.patch("src.quanta_v3.orchestrator.build_unified_state_snapshot", new=mock.AsyncMock(return_value={"currentScreen": "upload", "quotaSummary": {}})),
            mock.patch("src.quanta_v3.orchestrator.retrieve_episodic_examples", new=mock.AsyncMock(return_value=[])),
            mock.patch("src.quanta_v3.orchestrator._generate_step_with_fallback", side_effect=_fake_clarify_then_plan),
        ):
            async for e in run_quanta_v3_stream(fake_gen, "tạo đề 20 câu giải tích", history=[], context={"currentScreen": "upload", "userId": "u-clarify"}):
                ev1.append(e)
            done1 = next(e for e in ev1 if e.get("type") == "done")
            self.assertEqual(done1["routing"]["v3Path"], "clarify")
            self.assertEqual(done1["actions"][0]["type"], "disambiguation_choices")
            self.assertEqual(len(done1["actions"][0]["data"]["choices"]), 2)

            async for e in run_quanta_v3_stream(fake_gen, "2", history=[], context={"currentScreen": "upload", "userId": "u-clarify"}):
                ev2.append(e)
            done2 = next(e for e in ev2 if e.get("type") == "done")
            self.assertEqual(done2["routing"]["v3Path"], "clarify_resume")
            self.assertIn("xuất file PDF", seen_prompts[-1])
            self.assertIsNone(store.get_latest_paused("u-clarify"))

    async def test_advanced_deep_exam_profile_and_ui_params_wiring(self):
        from src.quanta_v3.tools_catalog import V3_TOOLS
        from src.quanta_v3.plan_executor import PlanExecutor
        from src.quanta_v3.executors.exam_exec import exec_exam_generate, exec_exam_review_action, exec_exam_export
        from src.quanta_v3.executors.support_exec import exec_ui_open_view

        gen_props = V3_TOOLS["exam.generate"]["schema"].properties
        for k in ("mcqCount", "essayCount", "trueFalseCount", "shortAnswerCount", "matchingCount", "sections", "examStandard", "domain"):
            self.assertIn(k, gen_props)

        patch_props = V3_TOOLS["exam.reviewAction"]["schema"].properties["patch"].properties
        for k in ("questionType", "answerMode", "bloomLevel", "points", "essayRubric", "statements", "matchingPairs", "answerLines"):
            self.assertIn(k, patch_props)

        exp_props = V3_TOOLS["exam.export"]["schema"].properties
        for k in ("universityName", "facultyName", "subject", "duration", "codeCount", "includeAnswerKey", "includeExplanation", "includeOmrSheet", "examStandard", "partScope"):
            self.assertIn(k, exp_props)

        acc_props = V3_TOOLS["account.manage"]["schema"].properties
        for k in ("staff_id", "academic_position", "office_room", "primary_subjects", "research_interests", "email"):
            self.assertIn(k, acc_props)

        ui_props = V3_TOOLS["ui.openView"]["schema"].properties
        for k in ("text", "value", "checked", "mode"):
            self.assertIn(k, ui_props)

        steps = PlanExecutor._auto_heal_missing_lookup_steps(
            [
                {
                    "id": "s1",
                    "tool": "exam.generate",
                    "args": {
                        "bookName": "Lịch sử Đảng",
                        "questionCount": 20,
                        "bloomRatio": "20/20/40/20",
                        "essayCount": 6,
                        "mcqCount": 14,
                        "examStandard": "GENERAL_PAPER",
                        "domain": "social",
                        "mode": "ui_workflow",
                    },
                },
                {
                    "id": "s2",
                    "tool": "exam.export",
                    "args": {
                        "format": "pdf",
                        "examTitle": "Trường THCS Ma Lâm",
                        "universityName": "Phòng GD&ĐT Hàm Thuận Bắc",
                        "subject": "Lịch sử",
                        "duration": 45,
                        "codeCount": 2,
                        "includeAnswerKey": True,
                        "includeExplanation": False,
                        "includeOmrSheet": True,
                        "partScope": "separate_sheets",
                    },
                },
            ],
            {},
            "tìm giáo trình Lịch sử Đảng sinh 20 câu 6 tự luận xuất pdf",
            snapshot={"currentScreen": "upload", "documentsSummary": {"count": 2}},
        )
        gen_step = next(s for s in steps if s["tool"] == "exam.generate")
        exp_step = next(s for s in steps if s["tool"] == "exam.export")
        self.assertEqual(steps[0]["tool"], "doc.list")
        self.assertTrue(any(s["tool"] == "exam.reviewAction" and s["args"].get("reviewAction") == "approve_all" for s in steps))
        self.assertEqual(gen_step["args"]["essayCount"], 6)
        self.assertEqual(gen_step["args"]["mcqCount"], 14)
        self.assertEqual(gen_step["args"]["examStandard"], "GENERAL_PAPER")
        self.assertEqual(exp_step["args"]["examTitle"], "Trường THCS Ma Lâm")
        self.assertEqual(exp_step["args"]["universityName"], "Phòng GD&ĐT Hàm Thuận Bắc")
        self.assertEqual(exp_step["args"]["duration"], 45)
        self.assertEqual(exp_step["args"]["codeCount"], 2)
        self.assertEqual(exp_step["args"]["partScope"], "separate_sheets")
        self.assertTrue(exp_step["args"]["includeAnswerKey"])
        self.assertFalse(exp_step["args"]["includeExplanation"])

        gen_res = await exec_exam_generate(
            {"bookId": "tb-055", "essayCount": 6, "bloomRatio": "20/20/40/20", "domain": "social"},
            {},
            "sinh 6 tự luận",
        )
        self.assertTrue(gen_res["ok"])
        self.assertEqual(gen_res["v3_command"]["params"]["essayCount"], 6)
        self.assertEqual(gen_res["v3_command"]["params"]["questionCount"], 6)

        rev_res = await exec_exam_review_action(
            {"reviewAction": "patch_question", "questionId": "q1", "patch": {"points": 1.5, "answerLines": 6}},
            {},
            "sửa điểm câu 1",
        )
        self.assertTrue(rev_res["ok"])
        self.assertEqual(rev_res["action"]["data"]["patch"]["points"], 1.5)
        self.assertEqual(rev_res["action"]["data"]["patch"]["answerLines"], 6)

        exp_res = await exec_exam_export(
            {
                "format": "pdf",
                "viaUi": True,
                "examTitle": "Trường THCS Ma Lâm",
                "includeAnswerKey": True,
                "includeOmrSheet": False,
                "duration": 45,
            },
            {"userRole": "lecturer"},
            "xuất pdf",
        )
        self.assertTrue(exp_res["ok"])
        self.assertEqual(exp_res["v3_command"]["params"]["examTitle"], "Trường THCS Ma Lâm")
        self.assertFalse(exp_res["v3_command"]["params"]["includeOmrSheet"])

        with mock.patch("src.quanta_v3.executors.support_exec.validate_virtual_hands_call", return_value=None):
            ui_res = await exec_ui_open_view(
                {
                    "actionType": "set_value",
                    "targetScreen": "bank",
                    "targetName": "qbank-meta-title-input",
                    "value": "Trường THCS Ma Lâm",
                },
                {"currentScreen": "bank", "userRole": "admin"},
                "đặt tiêu đề đề",
            )
        self.assertTrue(ui_res["ok"])
        self.assertEqual(ui_res["v3_command"]["command"], "ui.interact")
        self.assertEqual(ui_res["v3_command"]["params"]["value"], "Trường THCS Ma Lâm")

        # Content search with different activeBookId in snapshot + empty explicit bookId must still lookup via doc.list
        search_steps = PlanExecutor._auto_heal_missing_lookup_steps(
            [{"id": "s1", "tool": "exam.generate", "args": {"bookName": "Bác Hồ đi tìm đường cứu nước", "questionCount": 20}}],
            {},
            "Tìm 1 giáo trình có nội dung Bác Hồ đi tìm đường cứu nước",
            snapshot={"currentScreen": "generate", "activeBookId": "tb-072", "activeBookName": "GIÁO TRÌNH LỊCH SƯ ĐẢNG"},
        )
        self.assertEqual(search_steps[0]["tool"], "doc.list")
        self.assertEqual(search_steps[0]["args"]["keyword"], "Bác Hồ đi tìm đường cứu nước")
        self.assertIn(".items[0].id", search_steps[1]["args"]["bookId"])

        # Non-admin role must be blocked from navigating to admin screens or clicking admin elements
        from src.quanta_v3.executors.support_exec import exec_ui_open_view
        rbac_res = await exec_ui_open_view(
            {"actionType": "navigate", "targetScreen": "admin"},
            {"currentScreen": "dashboard", "userRole": "lecturer"},
            "vào trang quản trị admin",
        )
        self.assertFalse(rbac_res["ok"])
        self.assertEqual(rbac_res["error"], "FORBIDDEN_ADMIN_SCOPE")

        from src.quanta_v3.executors.social_exec import exec_forum_manage_post
        with unittest.mock.patch("src.quanta_v3.executors.social_exec.get_system_feature_flags", return_value={"forum_enabled": True}), \
             unittest.mock.patch("src.quanta_v3.executors.social_exec.fetch_social_list", unittest.mock.AsyncMock(return_value=[{"id": "post-xyz", "authorEmail": "lec@vnu.edu.vn", "title": "Old"}])):
            f_edit = await exec_forum_manage_post(
                {"operation": "edit", "postId": "post-xyz", "title": "New Title", "content": "Updated"},
                {"userEmail": "lec@vnu.edu.vn", "userRole": "lecturer"},
                "sửa bài viết",
            )
        self.assertTrue(f_edit["ok"])
        vsteps = f_edit["v3_command"]["visualSteps"]
        self.assertEqual([s.get("triggerTestId") for s in vsteps if s.get("kind") == "open_modal"], ["post-options-btn", "forum-post-edit-btn"])

        from src.quanta_v3.executors.account_exec import _PROFILE_FIELD_ALIASES
        self.assertEqual(_PROFILE_FIELD_ALIASES.get("lecturerId"), "staff_id")
        self.assertEqual(_PROFILE_FIELD_ALIASES.get("lecturerCode"), "staff_id")

        from src.quanta_v3.executors.docs_exec import exec_doc_search_rag
        with unittest.mock.patch("src.quanta_v3.executors.docs_exec._accessible_doc_ids_sync", return_value={"error": "", "ids": {"tb-072"}}), \
             unittest.mock.patch("src.quanta_v3.executors.docs_exec.http_post_json", unittest.mock.AsyncMock(return_value={
                 "chunks": [{"documentId": "tb-072", "documentName": "Giáo trình", "pageNumber": 30, "chapter": "Chương 1", "text": "Năm 1911 Nguyễn Tất Thành ra đi tìm đường cứu nước."}]
             })), \
             unittest.mock.patch("src.quanta_v3.executors.docs_exec._doc_names_by_ids_sync", return_value={"tb-072": "GIÁO TRÌNH LỊCH SỬ ĐẢNG.pdf"}):
            rag_res = await exec_doc_search_rag({"query": "tìm đường cứu nước"}, {"userId": "lec-001", "userRole": "lecturer"}, "tìm đường cứu nước")
        self.assertTrue(rag_res["ok"])
        self.assertEqual(rag_res["items"][0]["documentName"], "GIÁO TRÌNH LỊCH SỬ ĐẢNG.pdf")
        self.assertIn("Nguyễn Tất Thành", rag_res["items"][0]["excerpt"])

        # Low raw semantic spread (>4 words, no lexical hits) must NOT be trapped in currentScreen domain by scr_bonus
        from src.copilot_router import route_intent
        with unittest.mock.patch("src.copilot_router._get_domain_centroids", return_value={
            d: [1.0, 0.0] for d in ("docs_generate", "review_bank_export", "qgroup_forum", "billing_support", "general_admin")
        }), unittest.mock.patch("src.copilot_router._call_rag_embed", return_value=[[1.0, 0.0]]):
            r_flat = route_intent("cập nhật mã số cán bộ cá nhân thành GV999", current_screen="bank")
        self.assertEqual(r_flat["route_mode"], "fallback_all")
        self.assertIsNone(r_flat["allowed_tools"])

        from src.quanta_v3.orchestrator import _compact_step_item
        comp = _compact_step_item({
            "title": "Bài 1",
            "excerpt": "Đoạn trích lịch sử",
            "snippet": "Kết quả web",
            "question": "Câu 1?",
            "correctAnswerId": "A",
            "embedding": [0.1, 0.2],
        })
        self.assertEqual(comp["excerpt"], "Đoạn trích lịch sử")
        self.assertEqual(comp["snippet"], "Kết quả web")
        self.assertEqual(comp["correctAnswerId"], "A")
        self.assertNotIn("embedding", comp)

        from src.quanta_v3.executors.social_exec import exec_qgroup_set_mute
        with unittest.mock.patch("src.quanta_v3.executors.social_exec._check_qgroup_maintenance", unittest.mock.AsyncMock(return_value=False)), \
             unittest.mock.patch("src.quanta_v3.executors.social_exec.fetch_social_list", unittest.mock.AsyncMock(return_value=[])), \
             unittest.mock.patch("src.quanta_v3.executors.social_exec.sync_auth_preferences", unittest.mock.AsyncMock(return_value=None)), \
             unittest.mock.patch("src.quanta_v3.executors.social_exec.http_patch_json", unittest.mock.AsyncMock(return_value={"status": "success"})):
            pin_res = await exec_qgroup_set_mute(
                {"targetId": "qg-1", "targetName": "Nhóm Test", "action": "pin", "pinned": True},
                {"userId": "lec-001", "userEmail": "lecturer@vnu.edu.vn"},
                "ghim nhóm",
            )
        self.assertTrue(pin_res["ok"])
        self.assertEqual(pin_res["v3_command"]["command"], "qgroup.setPreference")
        self.assertEqual(pin_res["v3_command"]["params"]["action"], "pin")
        self.assertTrue(pin_res["v3_command"]["params"]["value"])

        from src.quanta_v3.orchestrator import _format_openapi_params
        oa_txt = _format_openapi_params({"properties": {"code": {"type": "string"}, "plan_id": {"type": "string"}}, "required": ["code"]})
        self.assertIn("code*", oa_txt)
        self.assertIn("plan_id", oa_txt)

    async def test_friend_request_status_token_quota_and_ui_view_contracts(self):
        from src.copilot_system_rag import expand_ui_search_tokens
        from src.quanta_v3.executors.account_exec import exec_payment_manage
        from src.quanta_v3.executors.support_exec import exec_support_prepare_ticket, exec_ui_open_view
        from src.quanta_v3.tools_catalog import V3_TOOLS

        # 1. Social abbreviations & short-token boundary guard
        fb_tokens = expand_ui_search_tokens("mở fb")
        self.assertIn("facebook", fb_tokens)
        tat_tokens = expand_ui_search_tokens("tắt hiệu ứng")
        self.assertNotIn("tiktok", tat_tokens)

        # 2. ui.openView schema & intentSummary accuracy
        self.assertEqual(V3_TOOLS["ui.openView"]["schema"].required, ["actionType"])
        prof_ui = await exec_ui_open_view(
            {"actionType": "open_profile", "targetScreen": "dashboard"},
            {"userId": "u1", "userRole": "lecturer", "currentScreen": "dashboard"},
            "vào trang cá nhân",
        )
        self.assertTrue(prof_ui["ok"])
        self.assertEqual(prof_ui["action"]["data"]["intentSummary"], "Mở Hồ sơ cá nhân")

        # 3. payment.manage(my_subscription) and support.prepareTicket(quota) both attach tokenQuota
        fake_sub = {"plan_code": "FREE", "plan_name": "Gói Trải Nghiệm", "status": "active", "quotas": {"max_documents": 3}}
        fake_tq = {"planCode": "FREE", "effectiveUsed": 48801, "effectiveLimit": 200000, "remainingTokens": 151199}
        with unittest.mock.patch("src.quanta_v3.executors.account_exec.resolve_verified_user_profile", return_value={"user_id": "u1", "email": "u1@vnu.edu.vn"}), \
             unittest.mock.patch("src.quanta_v3.executors.account_exec.http_get_json", unittest.mock.AsyncMock(return_value=fake_sub)), \
             unittest.mock.patch("src.quanta_v3.executors.account_exec.get_token_quota_summary", return_value=fake_tq):
            pay_res = await exec_payment_manage({"action": "my_subscription"}, {"userId": "u1", "userEmail": "u1@vnu.edu.vn"}, "còn bao nhiêu token")
        self.assertEqual(pay_res["tokenQuota"]["remainingTokens"], 151199)
        self.assertEqual(pay_res["subscription"]["tokenQuota"]["effectiveLimit"], 200000)

        with unittest.mock.patch("src.quanta_v3.executors.support_exec.http_get_json", unittest.mock.AsyncMock(return_value=fake_sub)), \
             unittest.mock.patch("src.quanta_v3.executors.support_exec.get_token_quota_summary", return_value=fake_tq):
            sup_res = await exec_support_prepare_ticket({"mode": "quota"}, {"userId": "u1", "userEmail": "u1@vnu.edu.vn"}, "còn bao nhiêu quota")
        self.assertEqual(sup_res["tokenQuota"]["remainingTokens"], 151199)

        # 4. document-service GET /friend-requests filters status="pending" accurately
        doc_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "services", "document-service"))
        saved_src = {k: v for k, v in sys.modules.items() if k == "src" or k.startswith("src.")}
        for k in list(saved_src):
            sys.modules.pop(k, None)
        sys.path.insert(0, doc_root)
        try:
            from src.routers.friends import get_friend_requests
            sample_reqs = [
                {"id": "r1", "targetEmail": "a@vnu.edu.vn", "senderEmail": "b@vnu.edu.vn", "status": "accepted"},
                {"id": "r2", "targetEmail": "a@vnu.edu.vn", "senderEmail": "c@vnu.edu.vn", "status": "pending"},
            ]
            with unittest.mock.patch("src.routers.friends.load_friend_requests", return_value=sample_reqs):
                pending_only = get_friend_requests(
                    email="a@vnu.edu.vn",
                    type="received",
                    status="pending",
                    user_info={"id": "u-a", "email": "a@vnu.edu.vn", "role": "lecturer", "is_admin": False},
                )
            self.assertEqual([x["id"] for x in pending_only], ["r2"])
        finally:
            if doc_root in sys.path:
                sys.path.remove(doc_root)
            for k in [k for k in sys.modules if k == "src" or k.startswith("src.")]:
                sys.modules.pop(k, None)
            sys.modules.update(saved_src)

    def test_onnx_router_engine_and_planner_pruning(self):
        from src import copilot_router
        from src.quanta_v3.tools_catalog import select_planner_tools

        # 1. Planner pruning with onnx_router_int8 drops unrelated ALWAYS_CORE_TOOLS safely
        pruned = select_planner_tools(
            domains=["billing_support"],
            current_screen="support",
            message="Còn bao nhiêu token quota tháng này?",
            route_mode="onnx_router_int8",
            predicted_tools=["payment.manage", "support.prepareTicket"],
        )
        self.assertIn("payment.manage", pruned)
        self.assertIn("support.prepareTicket", pruned)
        self.assertIn("ui.openView", pruned)
        self.assertIn("doc.searchRag", pruned)
        self.assertNotIn("qgroup.findContacts", pruned)
        self.assertNotIn("forum.listPosts", pruned)
        self.assertNotIn("exam.list", pruned)

        # 1b. Multi-domain ONNX predictions trust ONNX Router pruning instead of dumping all 17 via regex
        pruned_multi = select_planner_tools(
            domains=["docs_generate", "review_bank_export"],
            current_screen="generate",
            message="Tìm giáo trình Kinh tế vi mô sinh 10 câu rồi xuất DOCX",
            route_mode="onnx_router_int8",
            predicted_tools=["doc.list", "exam.generate", "exam.export"],
        )
        self.assertLess(len(pruned_multi), 17)
        self.assertNotIn("qgroup.sendMessage", pruned_multi)
        self.assertNotIn("payment.manage", pruned_multi)

        # 1c. Screen-aware ONNX pruning automatically opens forum tools on forum screen even when ONNX leans elsewhere
        forum_screen_tools = select_planner_tools(
            domains=["review_bank_export"],
            current_screen="forum",
            message="sửa và thêm 4 câu nữa",
            route_mode="onnx_router_int8",
            predicted_tools=["exam.reviewAction", "exam.list"],
        )
        self.assertIn("forum.listPosts", forum_screen_tools)
        self.assertIn("forum.managePost", forum_screen_tools)

        # 2. End-to-end HTTP integration via mocked /router/predict response (pure ONNX decision without regex override)
        fake_onnx_resp = {
            "status": "success",
            "mode": "readonly_qa",
            "modeProbs": {"casual": 0.01, "readonly_qa": 0.94, "action_command": 0.05},
            "domains": ["docs_generate", "review_bank_export"],
            "domainProbs": {"docs_generate": 0.92, "review_bank_export": 0.89},
            "predictedTools": ["doc.list", "doc.searchRag"],
            "toolProbs": {"doc.list": 0.9, "doc.searchRag": 0.95},
            "latencyMs": 8.4,
        }
        with unittest.mock.patch("src.copilot_router._predict_via_onnx_router", return_value=fake_onnx_resp):
            # Even if message contains a keyword matching imperative regex, pure ONNX decision stands
            r_info = copilot_router.route_intent("Tìm giáo trình nói về chủ đề này", current_screen="generate")
            m_info = copilot_router.classify_execution_mode("Tìm giáo trình nói về chủ đề này")
        self.assertEqual(r_info["route_mode"], "onnx_router_int8")
        self.assertEqual(r_info["predicted_tools"], ["doc.list", "doc.searchRag"])
        self.assertEqual(m_info["mode"], "readonly_qa")
        self.assertEqual(m_info["source"], "onnx_router_int8")

        # 3. Direct CPU inference verification of dedicated QuantaRouterEngine artifacts
        rag_src = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "services", "rag-service", "src"))
        import importlib.util
        spec = importlib.util.spec_from_file_location("quanta_router_engine", os.path.join(rag_src, "quanta_router_engine.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        engine = mod.quanta_router_engine
        stats = engine.get_stats()
        if not stats["available"]:
            self.skipTest(f"ONNX router artifact unavailable in CI: {stats}")

        p_cas = engine.predict_route("Chúc bạn buổi sáng tốt lành", current_screen="dashboard")
        self.assertEqual(p_cas["mode"], "casual")

        p_qa = engine.predict_route("Làm sao để xuất đề thi ra file PDF kèm OMR?", current_screen="bank")
        self.assertEqual(p_qa["mode"], "readonly_qa")

        p_act = engine.predict_route("Sinh 15 câu hỏi trắc nghiệm từ sách kinh tế rồi xuất DOCX", current_screen="generate")
        self.assertEqual(p_act["mode"], "action_command")
        self.assertIn("exam.generate", p_act["predictedTools"])
        self.assertIn("exam.export", p_act["predictedTools"])
        self.assertLess(float(p_act["latencyMs"]), 250.0)

        # 4. Context query builder appends assistant summary for short follow-ups & confidence margin gate escalates low-margin turns
        q_ctx = mod._build_query_text(
            "có thấy j đâu",
            history=[
                {"role": "user", "content": "mở fb và ytb"},
                {"role": "assistant", "content": "Dạ em đã kích hoạt mở kênh YouTube."},
            ],
        )
        self.assertIn("Ngữ cảnh trước: mở fb và ytb", q_ctx)
        self.assertIn("Trợ lý vừa phản hồi:", q_ctx)

        import numpy as np
        fake_dp = np.array([[0.05, 0.05, 0.05, 0.05, 0.05, 0.05, 0.90]], dtype=np.float32)
        fake_tp = np.array([[0.01] * 23], dtype=np.float32)
        with unittest.mock.patch.object(
            engine._head_sess,
            "run",
            return_value=[np.array([[0.05, 0.72, 0.23]], dtype=np.float32), fake_dp, fake_tp],
        ):
            p_low_margin = engine.predict_route("Kiểm tra cái đó lại xem", current_screen="dashboard")
        self.assertEqual(p_low_margin["mode"], "action_command")
        self.assertTrue(p_low_margin["escalated"])

        with unittest.mock.patch.object(
            engine._head_sess,
            "run",
            return_value=[np.array([[0.02, 0.94, 0.04]], dtype=np.float32), fake_dp, fake_tp],
        ):
            p_high_conf = engine.predict_route("Làm sao để tạo đề?", current_screen="dashboard")
        self.assertEqual(p_high_conf["mode"], "readonly_qa")
        self.assertFalse(p_high_conf["escalated"])

        with unittest.mock.patch.object(
            engine._head_sess,
            "run",
            return_value=[np.array([[0.70, 0.05, 0.25]], dtype=np.float32), fake_dp, fake_tp],
        ):
            p_low_cas = engine.predict_route("Tắt tuyết rơi", current_screen="dashboard")
        self.assertEqual(p_low_cas["mode"], "action_command")
        self.assertTrue(p_low_cas["escalated"])

        with unittest.mock.patch.object(
            engine._head_sess,
            "run",
            return_value=[np.array([[0.94, 0.03, 0.03]], dtype=np.float32), fake_dp, fake_tp],
        ):
            p_high_cas = engine.predict_route("Xin chào Quanta", current_screen="dashboard")
        self.assertEqual(p_high_cas["mode"], "casual")
        self.assertFalse(p_high_cas["escalated"])

    async def test_fast_phase3_read_guard_tool_count_and_real_href_grounding(self):
        from src.quanta_v3.executors.support_exec import exec_ui_open_view
        from src.quanta_v3.orchestrator import (
            _build_closed_world_ui_facts,
            _build_planner_prompt_with_count,
            _can_use_fast_phase3_template,
        )
        from src.quanta_v3.plan_executor import ExecutionResult

        # 1. Read-mode payment.manage (actions=[], no v3_command in stepOutputs) MUST NOT skip Phase 3 LLM
        ro_exec = ExecutionResult(
            ok=True,
            status="completed",
            stepsExecuted=[{"id": "s1", "tool": "payment.manage", "ok": True, "error": ""}],
            stepOutputs={"s1": {"ok": True, "items": [{"code": "PRO", "price": 99000}]}},
            actions=[],
            v3Commands=[],
        )
        self.assertFalse(_can_use_fast_phase3_template(ro_exec))

        # 2. Planner prompt helper returns exact pruned tool count while _build_planner_prompt remains str
        snap = {"userId": "u1", "currentScreen": "dashboard", "quotaSummary": {}}
        _, cnt = _build_planner_prompt_with_count(
            snap,
            "",
            [],
            route_info={
                "domains": ["billing_support"],
                "route_mode": "onnx_router_int8",
                "predicted_tools": ["payment.manage"],
            },
            user_message="nâng cấp gói Pro",
        )
        self.assertEqual(cnt, 6)

        # 3. Closed-world UI facts include real href URLs for social links
        facts = _build_closed_world_ui_facts("có thấy youtube đâu", "dashboard")
        self.assertIn("https://www.youtube.com/@QuizGenAI-r5f", facts)

        # 4. ui.openView click attaches real href from quantaUIAddressMap.json
        res = await exec_ui_open_view(
            {"actionType": "click", "targetName": "sidebar-social-facebook-link", "targetScreen": "dashboard"},
            {"userId": "u1", "userRole": "lecturer", "currentScreen": "dashboard"},
            "mở fb",
        )
        self.assertTrue(res["ok"])
        self.assertEqual(res["url"], "https://www.facebook.com/share/1DiSUsCpWQ/?mibextid=wwXIfr")
        self.assertEqual(res["action"]["data"]["payload"]["href"], "https://www.facebook.com/share/1DiSUsCpWQ/?mibextid=wwXIfr")


class TestQuantaV3AdversarialContracts(unittest.IsolatedAsyncioTestCase):
    """Hợp đồng chống lỗi ranh giới: empty-state (viaUi), cross-field screen↔tab, invalid UI element type, và router freshness."""

    async def test_empty_state_and_4step_combo_exam_contracts(self):
        from src.quanta_v3.executors.exam_exec import exec_exam_export, exec_exam_generate, exec_exam_review_action
        from src.quanta_v3.plan_executor import PlanExecutor
        from src.quanta_v3.state_snapshot import check_plan_preconditions

        empty_snap = {
            "userId": "u-empty",
            "userEmail": "empty@uth.edu.vn",
            "role": "lecturer",
            "currentScreen": "forum",
            "documentsSummary": {"count": 1, "items": [{"id": "doc-1", "name": "Giáo trình Giải tích"}]},
            "examsSummary": {"count": 0, "items": []},
            "step3QuestionsCount": 0,
            "step4QuestionsCount": 0,
            "quotaSummary": {"exhausted": False},
        }
        empty_ctx = {"userId": "u-empty", "userEmail": "empty@uth.edu.vn", "currentScreen": "bank", "step3QuestionsCount": 0, "step4QuestionsCount": 0}

        # 1. Standalone exam.export(viaUi=True) MUST block when 0 questions exist
        res_empty_exp = await exec_exam_export({"format": "qti", "viaUi": True}, empty_ctx, "xuất QTI")
        self.assertFalse(res_empty_exp["ok"])
        self.assertEqual(res_empty_exp["error"], "NO_QUESTIONS_TO_EXPORT")

        # 2. Unsupported export format rejected
        res_bad_fmt = await exec_exam_export({"format": "exe", "viaUi": True}, {**empty_ctx, "_hasEarlierExamGen": True}, "xuất exe")
        self.assertFalse(res_bad_fmt["ok"])
        self.assertEqual(res_bad_fmt["error"], "UNSUPPORTED_EXPORT_FORMAT:exe")

        # 3. 4-step combo (exam.generate -> exam.export viaUi=True) MUST STILL SUCCEED when empty initially!
        combo_steps = [
            {"id": "s1", "tool": "exam.generate", "args": {"bookId": "doc-1", "bookName": "Giáo trình Giải tích", "questionCount": 10}},
            {"id": "s2", "tool": "exam.export", "args": {"format": "qti", "viaUi": True}},
        ]
        combo_snap = {**empty_snap, "activeBookId": "doc-1", "activeBookName": "Giáo trình Giải tích"}
        self.assertTrue(check_plan_preconditions(combo_steps, combo_snap)["ok"])
        executor = PlanExecutor()
        with (
            mock.patch("src.quanta_v3.executors.exam_exec._verify_accessible_book_sync", return_value={"ok": True, "bookId": "doc-1", "bookName": "Giáo trình Giải tích"}),
            mock.patch("src.quanta_v3.executors.docs_exec.exec_doc_list", new=mock.AsyncMock(return_value={"ok": True, "items": [{"id": "doc-1", "name": "Giáo trình Giải tích"}]})),
            mock.patch("src.quanta_v3.executors.support_exec.get_system_feature_flags", return_value={}),
            mock.patch("src.quanta_v3.executors.exam_exec.get_system_feature_flags", return_value={}),
        ):
            combo_res = await executor.execute_plan(combo_steps, combo_snap, empty_ctx, "sinh 10 câu và xuất QTI")
        self.assertTrue(combo_res.ok, f"4-step combo failed unexpectedly: {combo_res.errorCode} {combo_res.errorMessage}")
        exec_tools = [s["tool"] for s in combo_res.stepsExecuted]
        self.assertIn("exam.generate", exec_tools)
        self.assertEqual(exec_tools[-1], "exam.export")

        # 4. exam.reviewAction blocked cleanly when 0 Step-3 questions or missing questionId
        self.assertFalse(check_plan_preconditions([{"id": "s1", "tool": "exam.reviewAction", "args": {"reviewAction": "approve_all"}}], empty_snap)["ok"])
        res_rev_empty = await exec_exam_review_action({"reviewAction": "approve_all"}, empty_ctx, "duyệt tất cả")
        self.assertFalse(res_rev_empty["ok"])
        self.assertEqual(res_rev_empty["error"], "NO_QUESTIONS_IN_REVIEW")
        res_rev_noid = await exec_exam_review_action({"reviewAction": "select_question"}, {"userId": "u1"}, "chọn câu")
        self.assertFalse(res_rev_noid["ok"])
        self.assertEqual(res_rev_noid["error"], "MISSING_QUESTION_ID")

        # 5. exam.generate invalid questionCount rejected
        res_bad_qcnt = await exec_exam_generate({"bookName": "Giải tích", "questionCount": 0}, {"userId": "u1"}, "sinh 0 câu")
        self.assertFalse(res_bad_qcnt["ok"])
        self.assertEqual(res_bad_qcnt["error"], "INVALID_QUESTION_COUNT")

    async def test_ui_open_view_cross_field_and_social_executor_contracts(self):
        from src.quanta_v3.executors.docs_exec import exec_doc_search_rag
        from src.quanta_v3.executors.social_exec import exec_forum_manage_post, exec_qgroup_send_message
        from src.quanta_v3.executors.support_exec import exec_support_prepare_ticket, exec_ui_open_view

        ctx = {"userId": "u-lec-1", "userEmail": "lec@uth.edu.vn", "userRole": "lecturer", "currentScreen": "forum"}

        # 1. Cross-field (forum + tab='bank') normalizes targetScreen to 'bank' cleanly without hard failing
        res_norm = await exec_ui_open_view({"actionType": "navigate", "targetScreen": "forum", "tab": "bank"}, ctx, "mở ngân hàng đề")
        self.assertTrue(res_norm["ok"])
        self.assertEqual(res_norm["action"]["data"]["targetScreen"], "bank")
        self.assertNotIn("tab", res_norm["action"]["data"]["payload"])

        # 2. Invalid targetScreen, unsupported actionType, empty wait_for, student portal RBAC, and type-on-button blocked
        self.assertEqual((await exec_ui_open_view({"actionType": "navigate", "targetScreen": "nonexistent_page"}, ctx, "mở"))["error"], "INVALID_TARGET_SCREEN:nonexistent_page")
        self.assertEqual((await exec_ui_open_view({"actionType": "hack", "targetScreen": "dashboard"}, ctx, "hack"))["error"], "UNSUPPORTED_UI_ACTION:hack")
        self.assertEqual((await exec_ui_open_view({"actionType": "wait_for", "targetScreen": ""}, ctx, "đợi"))["error"], "MISSING_WAIT_TARGET")
        self.assertEqual((await exec_ui_open_view({"actionType": "navigate", "targetScreen": "student_portal"}, ctx, "student"))["error"], "FORBIDDEN_PORTAL_SCOPE")
        self.assertEqual((await exec_ui_open_view({"actionType": "type", "targetName": "create-post-btn", "text": "abc"}, ctx, "gõ"))["error"], "INVALID_UI_ELEMENT_TYPE")
        self.assertEqual((await exec_ui_open_view({"actionType": "type", "targetName": "forum-comment-input", "text": ""}, ctx, "gõ"))["error"], "MISSING_INPUT_TEXT")

        # 3. Social / Support / RAG direct executor contracts
        self.assertEqual((await exec_qgroup_send_message({"message": "hello"}, ctx, "nhắn tin"))["error"], "MISSING_QGROUP_TARGET")
        for f_op, f_args, expected_err in [
            ("edit", {"operation": "edit", "content": "abc"}, "MISSING_POST_ID"),
            ("delete", {"operation": "delete"}, "MISSING_POST_ID"),
            ("like", {"operation": "like"}, "MISSING_POST_ID"),
            ("comment", {"operation": "comment", "content": "hay"}, "MISSING_POST_ID"),
            ("share", {"operation": "share"}, "MISSING_POST_ID"),
            ("edit", {"operation": "edit", "postId": "p1"}, "MISSING_EDIT_CONTENT"),
            ("share", {"operation": "share", "postId": "p1"}, "MISSING_SHARE_TARGET"),
        ]:
            self.assertEqual((await exec_forum_manage_post(f_args, ctx, f_op))["error"], expected_err)
        self.assertEqual((await exec_support_prepare_ticket({"mode": "hack"}, ctx, "hỗ trợ"))["error"], "UNSUPPORTED_SUPPORT_MODE:hack")
        self.assertEqual((await exec_doc_search_rag({"query": ""}, ctx, ""))["error"], "MISSING_SEARCH_QUERY")

    def test_router_fresh_history_cutoff_and_rag_sync(self):
        from datetime import datetime, timedelta, timezone
        from src import copilot_router

        now_utc = datetime(2026, 12, 19, 15, 25, 0)
        stale_ts = (now_utc - timedelta(hours=2, minutes=15)).replace(tzinfo=timezone.utc).isoformat()
        fresh_ts = (now_utc - timedelta(minutes=3)).replace(tzinfo=timezone.utc).isoformat()

        stale_hist = [
            {"role": "user", "content": "Em có thể xuất gói QTI giúp thầy được không?", "createdAt": stale_ts},
            {"role": "assistant", "content": "Dạ hiện tài khoản đang ở gói FREE...", "createdAt": stale_ts},
        ]
        self.assertEqual(copilot_router.filter_fresh_router_history(stale_hist, max_gap_minutes=20, now_utc=now_utc), [])

        mixed_hist = stale_hist + [
            {"role": "user", "content": "cho xem bảng giá pro", "createdAt": fresh_ts},
        ]
        kept = copilot_router.filter_fresh_router_history(mixed_hist, max_gap_minutes=20, now_utc=now_utc)
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0]["content"], "cho xem bảng giá pro")

        # Backward compatibility when timestamps are omitted
        legacy_hist = [{"role": "user", "content": "xuất đề QTI"}]
        self.assertEqual(len(copilot_router.filter_fresh_router_history(legacy_hist, max_gap_minutes=20, now_utc=now_utc)), 1)

    async def test_doc_preview_404_fallback_and_support_screen_normalization(self):
        from src.quanta_v3.executors.support_exec import exec_ui_open_view
        from src.quanta_v3.plan_executor import PlanExecutor

        ctx = {"userId": "usr-lec-005", "userEmail": "avanime@uth.edu.vn", "userRole": "lecturer", "currentScreen": "upload"}

        # 1. open_support_tab invoked from upload always normalizes targetScreen='support'
        sup_res = await exec_ui_open_view(
            {"actionType": "open_support_tab", "targetScreen": "upload"},
            ctx,
            "báo lỗi mở sách",
        )
        self.assertTrue(sup_res["ok"])
        self.assertEqual(sup_res["action"]["data"]["targetScreen"], "support")
        self.assertEqual(sup_res["v3_command"]["targetScreen"], "support")
        self.assertEqual(sup_res["v3_command"]["params"]["targetScreen"], "support")
        norm_sup = PlanExecutor._normalize_v3_command(
            "ui.openView",
            {"actionType": "open_support_tab", "targetScreen": "upload"},
            sup_res,
        )
        self.assertEqual(norm_sup["targetScreen"], "support")
        self.assertEqual(norm_sup["params"]["targetScreen"], "support")
        self.assertEqual(norm_sup["syncDomain"], "support")

        # 2. open_document_preview detects missing physical PDF (hasOriginalFile=False) and falls back to extracted text pages
        fake_doc = {"id": "tb-072", "name": "LichSuDang.pdf"}
        fake_pages = [{"page_number": 30, "chapter": "Chương 2", "text": "Năm 1911 Nguyễn Tất Thành ra đi tìm đường cứu nước."}]
        with unittest.mock.patch("src.quanta_v3.executors.support_exec._check_doc_access_sync", return_value={"ok": True, "doc": fake_doc}), \
             unittest.mock.patch("src.quanta_v3.executors.support_exec.http_get_json", unittest.mock.AsyncMock(return_value={"id": "tb-072", "hasOriginalFile": False})), \
             unittest.mock.patch("src.quanta_v3.executors.docs_exec.exec_doc_read_pages", unittest.mock.AsyncMock(return_value={"ok": True, "pages": fake_pages, "rag_sources": [{"documentName": "LichSuDang.pdf", "pageNumber": 30}]})):
            miss_res = await exec_ui_open_view(
                {"actionType": "open_document_preview", "documentName": "LichSuDang", "pageNumber": 30},
                ctx,
                "mở trang 30 sách lịch sử đảng",
            )
        self.assertFalse(miss_res["ok"])
        self.assertEqual(miss_res["error"], "ORIGINAL_FILE_MISSING_404")
        self.assertEqual(miss_res["httpStatus"], 404)
        self.assertTrue(miss_res["hasExtractedText"])
        self.assertEqual(miss_res["fallbackPages"][0]["page_number"], 30)
        self.assertNotIn("action", miss_res)

        # 3. When physical file exists (hasOriginalFile=True), open_document_preview resolves doc ID/name and preserves pageNumber
        with unittest.mock.patch("src.quanta_v3.executors.support_exec._check_doc_access_sync", return_value={"ok": True, "doc": fake_doc}), \
             unittest.mock.patch("src.quanta_v3.executors.support_exec.http_get_json", unittest.mock.AsyncMock(return_value={"id": "tb-072", "hasOriginalFile": True})):
            ok_res = await exec_ui_open_view(
                {"actionType": "open_document_preview", "documentName": "LichSuDang", "pageNumber": 30},
                ctx,
                "mở trang 30",
            )
        self.assertTrue(ok_res["ok"])
        self.assertEqual(ok_res["v3_command"]["command"], "doc.manage")
        self.assertEqual(ok_res["v3_command"]["params"]["documentId"], "tb-072")
        self.assertEqual(ok_res["v3_command"]["params"]["pageNumber"], 30)

    async def test_find_contacts_lecturer_fallback_and_exam_topic_reconciliation(self):
        from src.quanta_v3.executors.exam_exec import exec_exam_generate
        from src.quanta_v3.executors.social_exec import exec_qgroup_find_contacts
        from src.quanta_v3.tools_catalog import select_planner_tools

        ctx = {
            "userId": "usr-lec-qt05",
            "userEmail": "quanta.test5@uth.edu.vn",
            "userRole": "lecturer",
            "currentScreen": "qgroup",
            "activeBookId": "tb-079",
            "activeBookName": "HH2-1.pdf",
        }

        # 1. Đợt 11 privacy: qgroup.findContacts(kind="all") KHÔNG tự móc người lạ theo tên
        fake_lecs = [{"id": "usr-lec-qt04", "fullName": "Phạm Quốc Bảo", "email": "quanta.test4@uth.edu.vn", "friendshipStatus": "none"}]
        with unittest.mock.patch("src.quanta_v3.executors.social_exec.fetch_social_list", unittest.mock.AsyncMock(return_value=[])), \
             unittest.mock.patch("src.quanta_v3.executors.social_exec.search_lecturers_sync", return_value=fake_lecs) as m_lec:
            res_fc = await exec_qgroup_find_contacts({"query": "Phạm Quốc Bảo"}, ctx, "hãy kết bạn với phạm quốc bảo")
        self.assertTrue(res_fc["ok"])
        m_lec.assert_not_called()
        self.assertEqual(res_fc["lecturersCount"], 0)
        self.assertEqual(res_fc["items"], [])
        self.assertIn("email", str(res_fc.get("hint") or "").lower())

        # 2. exec_exam_generate reconciles mismatched activeBookId (HH2-1.pdf) -> Giải tích book when topic is explicit
        fake_docs = [
            {"id": "tb-079", "user_id": "usr-lec-001", "name": "HH2-1.pdf", "subject": "Hóa học", "is_shared": 1},
            {"id": "tb-081", "user_id": "usr-lec-001", "name": "Giải tích hàm một biến số (Giải tích 1) - 2013.pdf", "subject": "Giải tích", "is_shared": 1},
        ]
        with unittest.mock.patch("src.quanta_v3.executors.exam_exec.has_backing_store", return_value=True), \
             unittest.mock.patch("src.quanta_v3.executors.exam_exec.db_query", return_value=fake_docs), \
             unittest.mock.patch("src.quanta_v3.executors.exam_exec._topic_present_in_book_content_sync", return_value=False):
            res_math = await exec_exam_generate(
                {"bookId": "tb-079", "topicQuery": "Giải tích", "questionCount": 30, "pedagogicalPrompt": "Tạo 30 câu hỏi toán giải tích"},
                ctx,
                "tạo đề 30 câu hỏi toán giải tích cho tôi",
            )
            self.assertTrue(res_math["ok"])
            self.assertEqual(res_math["v3_command"]["params"]["bookId"], "tb-081")

            # Generic request without different subject preserves activeBookId (tb-079)
            res_gen = await exec_exam_generate({"questionCount": 10}, ctx, "tạo 10 câu hỏi bất kì")
            self.assertTrue(res_gen["ok"])
            self.assertEqual(res_gen["v3_command"]["params"]["bookId"], "tb-079")

        # When Giải tích is NOT accessible, refuse silently generating on HH2-1.pdf (Hóa học)
        shared_only_docs = [
            {"id": "tb-079", "user_id": "usr-lec-001", "name": "HH2-1.pdf", "subject": "Hóa học", "is_shared": 1},
            {"id": "tb-055", "user_id": "usr-lec-001", "name": "Toán kỹ thuật - 2013.pdf", "subject": "Toán kỹ thuật", "is_shared": 1},
        ]
        with unittest.mock.patch("src.quanta_v3.executors.exam_exec.has_backing_store", return_value=True), \
             unittest.mock.patch("src.quanta_v3.executors.exam_exec.db_query", return_value=shared_only_docs), \
             unittest.mock.patch("src.quanta_v3.executors.exam_exec._topic_present_in_book_content_sync", return_value=False):
            res_missing = await exec_exam_generate(
                {"bookId": "tb-079", "topicQuery": "Toán giải tích", "questionCount": 30, "pedagogicalPrompt": "Tạo 30 câu hỏi toán giải tích"},
                ctx,
                "tạo đề 30 câu hỏi toán giải tích cho tôi",
            )
            self.assertFalse(res_missing["ok"])
            self.assertEqual(res_missing["error"], "NO_BOOK_MATCHING_TOPIC")
            self.assertEqual(res_missing["candidates"][0]["id"], "tb-055")

        # 3. docs_generate tool map retains exam.export for 4-step workflows
        gen_tools = select_planner_tools(
            domains=["docs_generate"],
            current_screen="upload",
            message="sinh 4 bước giáo trình kỹ thuật đồ họ",
            route_mode="onnx_router_int8",
            predicted_tools=["exam.generate"],
        )
        self.assertIn("exam.export", gen_tools)

    async def test_time_context_system_rag_clean_and_exam_print_regressions(self):
        from src.vn_lunar_calendar import format_vietnam_time_context
        from src.quanta_v3.orchestrator import _build_planner_prompt_with_count
        from src.quanta_v3.executors.docs_exec import exec_doc_search_rag
        from src.quanta_v3.executors.exam_exec import exec_exam_export, _topic_present_in_book_content_sync

        tctx = format_vietnam_time_context()
        self.assertEqual(tctx.get("timezone"), "Asia/Ho_Chi_Minh (GMT+7)")
        self.assertIn("Âm lịch", tctx.get("promptLine", ""))
        prompt, _ = _build_planner_prompt_with_count(
            {"currentScreen": "dashboard", "userName": "Thầy Vũ"},
            "",
            [],
            route_info={"domains": ["general_admin"], "route_mode": "onnx_router_int8"},
            user_message="hôm nay là ngày mấy âm lịch",
        )
        self.assertIn("timeContext", prompt)

        fake_sys = {
            "contexts": [
                {
                    "text": "[ZONE PASSPORT: qgroup.header] Dùng nút `qgroup-menu-delete-dm-btn` trong `src/config/quantaUIAddressMap.json`.",
                    "sourceFile": "src/config/quantaUIAddressMap.json",
                    "chunkId": "c1",
                }
            ]
        }
        with unittest.mock.patch(
            "src.quanta_v3.executors.docs_exec.async_query_system_knowledge",
            unittest.mock.AsyncMock(return_value=fake_sys),
        ):
            rag_res = await exec_doc_search_rag({"scope": "system", "query": "xóa chat"}, {}, "xóa chat thế nào")
        self.assertTrue(rag_res["ok"])
        cleaned_txt = rag_res["items"][0]["text"]
        self.assertNotIn("ZONE PASSPORT", cleaned_txt)
        self.assertNotIn("quantaUIAddressMap.json", cleaned_txt)
        self.assertNotIn("chunkId", rag_res["items"][0])

        captured_sqls = []

        def fake_db_query(db_path, sql, params=(), search_path=None):
            captured_sqls.append(sql)
            if "document_chunks" in sql:
                return [{"chapter": "Chương 1", "text_snippet": "cân bằng pha và nhiệt động"}]
            return []

        with unittest.mock.patch("src.quanta_v3.executors.exam_exec.has_backing_store", return_value=True), \
             unittest.mock.patch("src.quanta_v3.executors.exam_exec.db_query", side_effect=fake_db_query):
            self.assertTrue(_topic_present_in_book_content_sync("tb-079", "cân bằng pha"))
        self.assertTrue(any("text_snippet" in s and "SELECT content" not in s for s in captured_sqls))

        pr_res = await exec_exam_export(
            {"format": "print", "examId": "ex-1"},
            {"step4QuestionsCount": 5},
            "in tờ đề này cho tôi",
        )
        self.assertTrue(pr_res["ok"])
        self.assertEqual(pr_res["action"]["data"]["payload"]["format"], "print")

    async def test_nested_lookup_heal_openapi_anyof_and_episodic_promotion(self):
        import tempfile
        from src.quanta_v3.plan_executor import PlanExecutor
        from src.quanta_v3.openapi_bridge import _json_schema_to_genai_schema
        from src.quanta_v3.episodic_memory import (
            is_eligible_episode_trace,
            record_verified_episode,
            revoke_verified_episode,
        )

        healed = PlanExecutor._auto_heal_missing_lookup_steps(
            [
                {
                    "id": "s2",
                    "tool": "ui.openView",
                    "args": {
                        "actionType": "v3_command",
                        "targetScreen": "qgroup",
                        "command": {
                            "commandId": "qgroup.membership",
                            "args": {"operation": "clear_messages", "targetId": "$s1.items[0].id", "targetName": "Thầy Tân"},
                        },
                    },
                }
            ],
            {},
            "xóa tin nhắn với Thầy Tân",
            {},
        )
        self.assertEqual(healed[0]["tool"], "qgroup.findContacts")
        self.assertEqual(healed[0]["id"], "s1")

        # OpenAPI anyOf unwrapping
        comps = {"schemas": {"Req": {"type": "object", "properties": {"name": {"type": "string"}}}}}
        sch = _json_schema_to_genai_schema(
            {"anyOf": [{"$ref": "#/components/schemas/Req"}, {"type": "array", "items": {"$ref": "#/components/schemas/Req"}}]},
            comps,
        )
        self.assertIn("name", sch.properties or {})

        # Episodic noise guard + auto promote + revoke
        self.assertFalse(is_eligible_episode_trace({"userQuery": "ok", "verdict": "PASS", "autoScore": 100, "calledTools": [{"name": "doc.list", "ok": True}]}))
        self.assertFalse(is_eligible_episode_trace({"userQuery": "xem danh sách đề thi", "verdict": "PASS", "autoScore": 95, "calledTools": []}))
        good_tr = {
            "id": "tr-ep-test-1",
            "userQuery": "tìm giảng viên Phạm Quốc Bảo và kết bạn",
            "verdict": "PASS",
            "autoScore": 95,
            "domains": ["qgroup_forum"],
            "calledTools": [{"name": "qgroup.findContacts", "ok": True}],
            "executedPlan": [{"id": "s1", "tool": "qgroup.findContacts", "args": {"query": "Phạm Quốc Bảo"}}],
        }
        self.assertTrue(is_eligible_episode_trace(good_tr))
        with tempfile.TemporaryDirectory() as td:
            ep_file = os.path.join(td, "quanta_episodes.jsonl")
            with unittest.mock.patch.dict(os.environ, {"QUANTA_EPISODES_PATH": ep_file}):
                saved = record_verified_episode(good_tr, auto_promote=True)
                self.assertIsNotNone(saved)
                self.assertTrue(os.path.isfile(ep_file))
                self.assertTrue(revoke_verified_episode("tr-ep-test-1"))
                with open(ep_file, "r", encoding="utf-8") as fh:
                    self.assertEqual(fh.read().strip(), "")

    async def test_qgroup_broadcast_guard_attachments_and_create_clear(self):
        from src.quanta_v3.executors.social_exec import exec_qgroup_send_message, exec_qgroup_membership

        ctx = {
            "userId": "usr-lec-qt01",
            "userEmail": "quanta.test1@uth.edu.vn",
            "userRole": "lecturer",
            "_chatAttachments": [
                {
                    "id": "att-1",
                    "name": "de_cuong.docx",
                    "mimeType": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    "size": 1234,
                    "url": "/api/v1/ai/chat/uploads/abc.docx",
                }
            ],
        }
        with unittest.mock.patch("src.quanta_v3.executors.social_exec.fetch_social_list", unittest.mock.AsyncMock(return_value=[])), \
             unittest.mock.patch("src.quanta_v3.executors.social_exec.get_system_feature_flags", return_value={}):
            # Direct scope="all" without target no longer fails via regex; empty social list yields NO_QGROUP_RECIPIENTS
            blk = await exec_qgroup_send_message({"scope": "all", "message": "chào"}, ctx, "gửi tin nhắn giúp tôi")
            self.assertFalse(blk["ok"])
            self.assertEqual(blk["error"], "NO_QGROUP_RECIPIENTS")

            # Accidental scope="all" with targetName downgrades to single & carries _chatAttachments
            ok_att = await exec_qgroup_send_message(
                {"scope": "all", "targetId": "dm-1", "targetName": "Thầy Tân"},
                ctx,
                "gửi file vừa upload cho thầy Tân",
            )
            self.assertTrue(ok_att["ok"])
            params = ok_att["v3_command"]["params"]
            self.assertEqual(params["scope"], "single")
            self.assertEqual(params["attachment"]["fileUrl"], "/api/v1/ai/chat/uploads/abc.docx")
            self.assertEqual(params["attachment"]["type"], "file")

            # create_qgroup & clear_messages execute cleanly
            with unittest.mock.patch(
                "src.quanta_v3.executors.social_exec.http_post_json",
                unittest.mock.AsyncMock(return_value={"status": "success", "group": {"id": "qg-new", "name": "Nhóm Vật lý"}}),
            ):
                cr_res = await exec_qgroup_membership({"operation": "create_qgroup", "groupName": "Nhóm Vật lý"}, ctx, "tạo nhóm mới Nhóm Vật lý")
            self.assertTrue(cr_res["ok"])
            self.assertEqual(cr_res["v3_command"]["params"]["operation"], "create_qgroup")
            self.assertTrue(cr_res["v3_command"]["params"]["alreadyExecutedByBackend"])

            with unittest.mock.patch(
                "src.quanta_v3.executors.social_exec.http_delete_json",
                unittest.mock.AsyncMock(return_value={"status": "success", "clearedCount": 4}),
            ):
                cl_res = await exec_qgroup_membership({"operation": "clear_messages", "targetId": "dm-1"}, ctx, "xóa hết tin nhắn dm-1")
            self.assertTrue(cl_res["ok"])
            self.assertEqual(cl_res["v3_command"]["params"]["operation"], "clear_messages")

    async def test_colloquial_topic_noise_pruning_http422_and_observatory_scoring(self):
        from src.quanta_v3.executors import exam_exec
        from src.quanta_v3.tools_catalog import V3_TOOLS
        from src.quanta_v3.executors.docs_exec import exec_doc_list
        from src.quanta_v3.openapi_bridge import OpenAPIToolSpec, _humanize_http_error
        from src.quanta_v3.orchestrator import _sanitize_user_facing_error
        from src.quanta_v3.ui_whitelist import sanitize_ui_leaks
        from src.quanta_observatory import evaluate_quanta_turn, _IMPLICIT_NEGATIVE_RE

        # 1. Schema-first topicQuery replaces raw _user_message _EXAM_TOPIC_FILLERS hashing
        self.assertFalse(hasattr(exam_exec, "_EXAM_TOPIC_FILLERS"))
        self.assertIn("topicQuery", V3_TOOLS["exam.generate"]["schema"].properties)
        colloquial_docs = [{"id": "doc-vl1", "user_id": "lec-1", "name": "Vật lý 1 - 2010.pdf", "subject": "Vật lý", "is_shared": 1, "status": "ready"}]
        with unittest.mock.patch("src.quanta_v3.executors.exam_exec._fetch_accessible_docs_http", unittest.mock.AsyncMock(return_value=colloquial_docs)):
            res_c1 = await exam_exec.exec_exam_generate(
                {"bookId": "doc-vl1", "questionCount": 5},
                {"userId": "lec-1", "activeBookId": "doc-vl1", "activeBookName": "Vật lý 1 - 2010.pdf"},
                "từ bài bạn đã tạo cho tui h thêm 5 câu hỏi vô trong bộ đề đó nữa",
            )
            self.assertTrue(res_c1["ok"])
            res_c2 = await exam_exec.exec_exam_generate(
                {"bookId": "doc-vl1", "questionCount": 5},
                {"userId": "lec-1", "activeBookId": "doc-vl1", "activeBookName": "Vật lý 1 - 2010.pdf"},
                "Lưu thành nhóm câu hỏi riêng",
            )
            self.assertTrue(res_c2["ok"])

        # 2. docs_exec prunes 1-2 incidental chunk hits when one book overwhelmingly matches (>=10 hits)
        docs_payload = [
            {"id": "tb-055", "user_id": "usr-1", "name": "Toán kỹ thuật - 2013.pdf", "is_shared": True},
            {"id": "tb-046", "user_id": "usr-1", "name": "Kinh tế lượng - 2016.pdf", "is_shared": True},
            {"id": "tb-039", "user_id": "usr-1", "name": "Giáo trình Kỹ thuật đồ họa - 2018.pdf", "is_shared": True},
        ]
        chunk_rows = (
            [{"document_id": "tb-055", "chapter": "Hàm biến phức", "text_snippet": "Giải tích phức và phép biến đổi"}] * 20
            + [{"document_id": "tb-046", "chapter": "Chương 6", "text_snippet": "Phân tích giải tích kinh tế"}]
            + [{"document_id": "tb-039", "chapter": "Chương 1", "text_snippet": "Tổng quan giải tích hình học"}]
        )
        with unittest.mock.patch("src.quanta_v3.executors.docs_exec.http_get_json", unittest.mock.AsyncMock(return_value=docs_payload)), \
             unittest.mock.patch("src.quanta_v3.executors.docs_exec.http_post_json", unittest.mock.AsyncMock(return_value={"citationCards": []})), \
             unittest.mock.patch("src.quanta_v3.executors.docs_exec.db_query", side_effect=[[], chunk_rows]):
            res_docs = await exec_doc_list({"keyword": "giải tích", "include_shared": True}, {"userId": "usr-lec-qt05", "userEmail": "quanta.test5@uth.edu.vn"}, "tạo 10 câu hỏi giải tích")
        self.assertTrue(res_docs["ok"])
        self.assertEqual([d["id"] for d in res_docs["items"]], ["tb-055"])

        # 3. OpenAPI 422 Pydantic validation lists and internal doc.list hints are sanitized cleanly
        spec = OpenAPIToolSpec(tool_name="api.exam.create_question_questions_post", service_name="exam", base_url="http://exam:8005", method="POST", path="/questions", summary="Create Question")
        err_c, hint_v = _humanize_http_error(422, [{"type": "missing", "loc": ["body", "options"], "msg": "Field required"}], spec)
        self.assertEqual(err_c, "HTTP_422:VALIDATION_ERROR:options")
        self.assertIn("options", hint_v)
        self.assertNotIn("{'type':", hint_v)

        sanitized_err = _sanitize_user_facing_error("HTTP_422:[{'type': 'missing', 'loc': ['body', 'options']}] Hãy gọi doc.list(disambiguate=true)")
        self.assertNotIn("HTTP_422:[", sanitized_err)
        self.assertNotIn("disambiguate=true", sanitized_err)

        ui_clean, leaked_tk = sanitize_ui_leaks("Hãy gọi doc.list(disambiguate=true) ngay")
        self.assertIn("internal_tool_call_hint", leaked_tk)
        self.assertNotIn("disambiguate=true", ui_clean)

        # 4. Observatory scores HTTP_422 as FAIL (<60), catches "bực nha", and avoids false SUSPECT on pure date queries
        ev_422 = evaluate_quanta_turn("Tạo Nhóm câu hỏi riêng", "Lỗi", telemetry={"toolErrors": ["HTTP_422:VALIDATION_ERROR:options"], "calledTools": [{"name": "api.exam.create_question_questions_post", "ok": False}]})
        self.assertEqual(ev_422["verdict"], "FAIL")
        self.assertLess(ev_422["autoScore"], 60)

        ev_time = evaluate_quanta_turn("hôm nay ngày bao nhiêu", "Thứ Hai, ngày 21 tháng 12 năm 2026 (âm lịch 13/11 năm Bính Ngọ).", telemetry={"calledTools": []})
        self.assertEqual(ev_time["verdict"], "PASS")
        self.assertTrue(bool(_IMPLICIT_NEGATIVE_RE.search("ê bực nha quanta AI")))

    async def test_v32_onnx_multi_window_polite_imperative_broadcast_confirm_and_ui_rbac(self):
        import importlib.util
        from src import copilot_router
        from src.quanta_v3 import FlowSessionStore, PlanExecutor
        from src.quanta_v3.orchestrator import _build_closed_world_ui_facts

        rag_src = REPO_ROOT / "services" / "rag-service" / "src" / "quanta_router_engine.py"
        spec = importlib.util.spec_from_file_location("quanta_router_engine_v32_test", str(rag_src))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        engine = mod.quanta_router_engine
        if engine.get_stats()["available"]:
            try:
                copilot_router.set_local_onnx_router_fn(
                    lambda q, scr, hist, att: engine.predict_route(q, current_screen=scr, history=hist, has_attachments=att)
                )
                # 1. Long >420-char prompt with trailing export command uses multi-window max pooling without dropping tail intent
                long_syllabus = (
                    "Đề cương học phần Kỹ thuật lập trình C gồm 5 chương: Biến và kiểu dữ liệu, Cấu trúc điều khiển, "
                    "Hàm và đệ quy, Con trỏ và cấp phát động, Tập tin nhị phân và cấu trúc dữ liệu danh sách liên kết. "
                    "Sinh viên cần hoàn thành đầy đủ bài tập thực hành hàng tuần trước khi làm bài kiểm tra cuối kỳ. "
                    "Thang điểm đánh giá gồm chuyên cần 20%, giữa kỳ 30%, cuối kỳ 50%. "
                ) * 2
                long_prompt = f"{long_syllabus} Bây giờ hãy xuất giúp tôi bộ đề thi này sang file PDF kèm phiếu OMR được không?"
                self.assertGreater(len(long_prompt), 420)
                r_long = copilot_router.route_intent(long_prompt, current_screen="bank")
                m_long = copilot_router.classify_execution_mode(long_prompt)
                self.assertEqual(r_long["route_mode"], "onnx_router_int8")
                self.assertEqual(m_long["mode"], "action_command")
                self.assertIn("review_bank_export", r_long["domains"])
                self.assertIn("exam.export", r_long["predicted_tools"])

                # 2. Polite '?' / 'được không' imperative classifies as action_command (not blocked)
                polite_prompt = "Xuất giúp tôi đề thi hiện tại sang file PDF được không?"
                m_polite = copilot_router.classify_execution_mode(polite_prompt)
                r_polite = copilot_router.route_intent(polite_prompt, current_screen="bank")
                self.assertEqual(m_polite["mode"], "action_command")
                self.assertIn("review_bank_export", r_polite["domains"])
            finally:
                copilot_router.set_local_onnx_router_fn(None)

        # 3. Broadcast qgroup.sendMessage(scope=all*) is gated by PAUSED_CONFIRM before execution
        for scope_val in ("all", "all_friends", "all_groups"):
            tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
            tmp_db.close()
            try:
                store = FlowSessionStore(sqlite_path=tmp_db.name)
                executor = PlanExecutor(session_store=store)
                exec_calls = []

                async def _fake_broadcast(name, raw_args, context, user_message, generator=None):
                    exec_calls.append(name)
                    return {"ok": True, "id": "", "items": [], "url": "", "error": ""}

                with mock.patch("src.quanta_v3.plan_executor.execute_v3_tool", side_effect=_fake_broadcast):
                    paused = await executor.execute_plan(
                        steps=[{"id": "s1", "tool": "qgroup.sendMessage", "args": {"scope": scope_val, "message": "Mai nghỉ học nhé"}}],
                        snapshot={"userId": f"u-bc-{scope_val}", "userEmail": "gv@uth.edu.vn"},
                        context={"currentScreen": "qgroup"},
                        user_message="Nhắn cho tất cả mọi người mai nghỉ học nhé",
                    )
                self.assertEqual(paused.status, "paused_confirm")
                self.assertEqual(len(exec_calls), 0)
                self.assertEqual(paused.actions[-1]["data"]["dangerLevel"], "danger")
            finally:
                Path(tmp_db.name).unlink(missing_ok=True)

        # 4. Cross-screen _build_closed_world_ui_facts filters admin UI for lecturer role
        lec_facts = _build_closed_world_ui_facts("mở cổng quản trị admin quản lý người dùng", "dashboard", user_role="lecturer")
        self.assertNotIn("admin-", lec_facts.lower())
        self.assertNotIn("quản trị viên hệ thống", lec_facts.lower())


class TestQuantaV3Dot2SplitAndMultiRoundReadThenPlan(unittest.IsolatedAsyncioTestCase):
    @staticmethod
    def _llm_text(txt: str) -> SimpleNamespace:
        return SimpleNamespace(
            candidates=[SimpleNamespace(content=SimpleNamespace(parts=[SimpleNamespace(function_call=None, text=txt)]))],
            usage_metadata=SimpleNamespace(prompt_token_count=90, candidates_token_count=30),
        )

    @staticmethod
    def _fake_gen() -> SimpleNamespace:
        return SimpleNamespace(
            model=object(),
            model_name="gemini-3-flash-preview",
            _build_gemini_contents=lambda m, h, a: [SimpleNamespace(role="user", parts=[SimpleNamespace(text=m)])],
        )

    def test_split_modules_line_counts_and_zero_legacy_imports(self):
        import subprocess

        quanta_dir = AI_SERVICE_ROOT / "src" / "quanta_v3"
        split_files = [
            "orchestrator.py",
            "planner_prompt.py",
            "phase3_narrator.py",
            "react_readonly.py",
            "plan_executor.py",
            "flow_session_store.py",
            "plan_healer.py",
            "v3_command_normalizer.py",
        ]
        for fname in split_files:
            line_count = len((quanta_dir / fname).read_text(encoding="utf-8").splitlines())
            self.assertLess(line_count, 400, f"{fname} exceeds 400 lines ({line_count})")

        probe = (
            "import sys; "
            f"sys.path.insert(0, {str(AI_SERVICE_ROOT)!r}); "
            "from src.quanta_v3 import planner_prompt, phase3_narrator, react_readonly, "
            "flow_session_store, plan_healer, v3_command_normalizer, orchestrator, plan_executor; "
            "bad = [m for m in sys.modules if any(x in m for x in ('copilot_agent', 'copilot_tool_executor', 'copilot_context_broker'))]; "
            "assert not bad, f'Legacy imports detected: {bad}'; "
            "print('SPLIT_CLEAN_OK')"
        )
        proc = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, msg=f"stdout={proc.stdout}\nstderr={proc.stderr}")
        self.assertIn("SPLIT_CLEAN_OK", proc.stdout)

    async def test_multi_round_read_then_plan_chaining_rag_sources_and_disambiguation_off(self):
        from src.quanta_v3.orchestrator import run_quanta_v3_stream

        tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp_db.close()
        try:
            store = FlowSessionStore(sqlite_path=tmp_db.name)
            tool_calls = []
            llm_calls = []

            async def _fake_exec(tool_name, args, context=None, user_message="", generator=None):
                tool_calls.append((tool_name, dict(args)))
                if tool_name == "doc.list":
                    return {
                        "ok": True,
                        "id": "doc-1",
                        "items": [
                            {"id": "doc-1", "name": "Giải tích 1"},
                            {"id": "doc-2", "name": "Giải tích 2"},
                        ],
                        "rag_sources": [{"documentName": "GiaiTich1.pdf", "pageNumber": 1}],
                    }
                if tool_name == "doc.readPages":
                    return {
                        "ok": True,
                        "id": args.get("documentId") or "doc-1",
                        "items": [{"page": 12, "text": "Giới hạn và đạo hàm"}],
                        "rag_sources": [{"documentName": "GiaiTich1.pdf", "pageNumber": 12}],
                    }
                if tool_name == "doc.searchRag":
                    return {
                        "ok": True,
                        "id": args.get("documentId") or "doc-1",
                        "items": [{"excerpt": "Định lý Lagrange và ứng dụng", "pageNumber": 18}],
                        "rag_sources": [{"documentName": "GiaiTich1.pdf", "pageNumber": 18}],
                    }
                if tool_name == "exam.generate":
                    return {
                        "ok": True,
                        "id": "ws-1",
                        "items": [],
                        "action": {
                            "type": "virtual_hands",
                            "data": {"targetScreen": "generate", "actionType": "v3_command", "intentSummary": "Sinh 5 câu hỏi"},
                        },
                        "v3_command": {"commandId": "exam.generate", "params": dict(args), "targetScreen": "generate", "syncDomain": "exam"},
                    }
                return {"ok": False, "error": f"UNEXPECTED_TOOL:{tool_name}"}

            def _fake_llm(generator, sys_inst, contents, tools, tool_mode=None, token_tally=None, **kwargs):
                llm_calls.append(len(contents))
                turn = len(llm_calls)
                if turn == 1:
                    return self._llm_text(json.dumps({
                        "mode": "read_then_plan",
                        "steps": [{"id": "s1", "tool": "doc.list", "args": {"keyword": "Giải tích"}, "disambiguate": True}],
                    }))
                if turn == 2:
                    return self._llm_text(json.dumps({
                        "mode": "read_then_plan",
                        "steps": [{"id": "s1", "tool": "doc.readPages", "args": {"documentId": "$r1_s1.items[0].id", "pages": "10-15"}}],
                    }))
                if turn == 3:
                    return self._llm_text(json.dumps({
                        "mode": "read_then_plan",
                        "steps": [{"id": "s1", "tool": "doc.searchRag", "args": {"documentId": "$r1_s1.items[0].id", "query": "Lagrange"}}],
                    }))
                return self._llm_text(json.dumps({
                    "mode": "plan",
                    "steps": [{
                        "id": "s1",
                        "tool": "exam.generate",
                        "args": {"bookId": "$r1_s1.items[0].id", "bookName": "$r1_s1.items[0].name", "questionCount": 5, "topic": "$r3_s1.items[0].excerpt"},
                    }],
                }))

            events = []
            with (
                mock.patch("src.quanta_v3.orchestrator.get_flow_session_store", return_value=store),
                mock.patch("src.quanta_v3.orchestrator.route_intent", return_value={"domains": ["docs_generate"], "route_mode": "semantic_e5"}),
                mock.patch("src.quanta_v3.orchestrator.classify_execution_mode", return_value={"mode": "action_command", "source": "onnx_e5"}),
                mock.patch("src.quanta_v3.orchestrator.build_unified_state_snapshot", new=mock.AsyncMock(return_value={"currentScreen": "upload", "quotaSummary": {"exhausted": False}})),
                mock.patch("src.quanta_v3.orchestrator.retrieve_episodic_examples", new=mock.AsyncMock(return_value=[])),
                mock.patch("src.quanta_v3.orchestrator._generate_step_with_fallback", side_effect=_fake_llm),
                mock.patch("src.quanta_v3.plan_executor.execute_v3_tool", side_effect=_fake_exec),
            ):
                async for ev in run_quanta_v3_stream(self._fake_gen(), "đọc chương 2 rồi sinh 5 câu về Lagrange", history=[], context={"currentScreen": "upload", "userId": "u-rtp"}):
                    events.append(ev)

            done = next(e for e in events if e.get("type") == "done")
            self.assertEqual(done["routing"]["v3Path"], "structured_plan")
            self.assertEqual([t[0] for t in tool_calls], ["doc.list", "doc.readPages", "doc.searchRag", "exam.generate"])
            # allow_disambiguation=False in read rounds -> doc.list with 2 items does NOT pause, passes doc-1 onward
            self.assertEqual(tool_calls[1][1]["documentId"], "doc-1")
            self.assertEqual(tool_calls[2][1]["documentId"], "doc-1")
            self.assertEqual(tool_calls[3][1]["bookId"], "doc-1")
            self.assertIn("Lagrange", tool_calls[3][1]["topic"])
            # initial_rag_sources preserves all 3 read-round citations through final plan
            self.assertEqual([s["pageNumber"] for s in done["ragSources"]], [1, 12, 18])
            plan_ids = [s.get("id") for s in done["telemetry"]["executedPlan"]]
            self.assertEqual(plan_ids[:3], ["r1_s1", "r2_s1", "r3_s1"])
        finally:
            Path(tmp_db.name).unlink(missing_ok=True)

    async def test_read_then_plan_enforces_preconditions_and_blocks_write_tools(self):
        from src.quanta_v3.orchestrator import run_quanta_v3_stream

        tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp_db.close()
        try:
            store = FlowSessionStore(sqlite_path=tmp_db.name)

            # 1. check_plan_preconditions STILL enforced on final plan after read_then_plan (QUOTA_EXHAUSTED)
            exec_tools_1 = []

            async def _fake_exec_quota(tool_name, args, context=None, user_message="", generator=None):
                exec_tools_1.append(tool_name)
                return {"ok": True, "id": "doc-1", "items": [{"id": "doc-1", "name": "Giải tích 1"}]}

            llm_seq = iter([
                self._llm_text('{"mode":"read_then_plan","steps":[{"id":"s1","tool":"doc.list","args":{"keyword":"Giải tích"}}]}'),
                self._llm_text('{"mode":"plan","steps":[{"id":"s1","tool":"exam.generate","args":{"bookId":"$r1_s1.items[0].id","questionCount":10}}]}'),
            ])
            events_quota = []
            with (
                mock.patch("src.quanta_v3.orchestrator.get_flow_session_store", return_value=store),
                mock.patch("src.quanta_v3.orchestrator.route_intent", return_value={"domains": ["docs_generate"], "route_mode": "semantic_e5"}),
                mock.patch("src.quanta_v3.orchestrator.classify_execution_mode", return_value={"mode": "action_command", "source": "onnx_e5"}),
                mock.patch("src.quanta_v3.orchestrator.build_unified_state_snapshot", new=mock.AsyncMock(return_value={"currentScreen": "upload", "quotaSummary": {"exhausted": True, "planCode": "FREE"}})),
                mock.patch("src.quanta_v3.orchestrator.retrieve_episodic_examples", new=mock.AsyncMock(return_value=[])),
                mock.patch("src.quanta_v3.orchestrator._generate_step_with_fallback", side_effect=lambda *a, **k: next(llm_seq)),
                mock.patch("src.quanta_v3.plan_executor.execute_v3_tool", side_effect=_fake_exec_quota),
            ):
                async for ev in run_quanta_v3_stream(self._fake_gen(), "tạo 10 câu giải tích", history=[], context={"currentScreen": "upload", "userId": "u-q"}):
                    events_quota.append(ev)

            done_quota = next(e for e in events_quota if e.get("type") == "done")
            self.assertEqual(exec_tools_1, ["doc.list"])
            self.assertIn("QUOTA_EXHAUSTED", done_quota["telemetry"]["toolErrors"])

            # 2. Read-only guard rejects write tools inside read_then_plan without executing them
            for write_step in (
                {"id": "s1", "tool": "exam.generate", "args": {"bookId": "doc-1", "questionCount": 5}},
                {"id": "s1", "tool": "forum.managePost", "args": {"action": "create", "content": "test"}},
                {"id": "s1", "tool": "api.exam.create_post", "args": {}},
            ):
                exec_tools_2 = []

                async def _fake_exec_block(tool_name, args, context=None, user_message="", generator=None):
                    exec_tools_2.append(tool_name)
                    return {"ok": True}

                fake_bridge = SimpleNamespace(
                    select_relevant_tools=mock.AsyncMock(return_value=[]),
                    get_tool_spec=lambda n: SimpleNamespace(method="POST", path="/posts") if n == "api.exam.create_post" else None,
                )
                events_blk = []
                with (
                    mock.patch("src.quanta_v3.orchestrator.get_flow_session_store", return_value=store),
                    mock.patch("src.quanta_v3.orchestrator.route_intent", return_value={"domains": ["docs_generate"], "route_mode": "semantic_e5"}),
                    mock.patch("src.quanta_v3.orchestrator.classify_execution_mode", return_value={"mode": "action_command", "source": "onnx_e5"}),
                    mock.patch("src.quanta_v3.orchestrator.build_unified_state_snapshot", new=mock.AsyncMock(return_value={"currentScreen": "upload", "quotaSummary": {}})),
                    mock.patch("src.quanta_v3.orchestrator.retrieve_episodic_examples", new=mock.AsyncMock(return_value=[])),
                    mock.patch("src.quanta_v3.orchestrator.get_openapi_bridge", return_value=fake_bridge),
                    mock.patch("src.quanta_v3.orchestrator._generate_step_with_fallback", return_value=self._llm_text(json.dumps({"mode": "read_then_plan", "steps": [write_step]}))),
                    mock.patch("src.quanta_v3.plan_executor.execute_v3_tool", side_effect=_fake_exec_block),
                ):
                    async for ev in run_quanta_v3_stream(self._fake_gen(), "kiểm tra rồi tạo", history=[], context={"currentScreen": "upload", "userId": "u-blk"}):
                        events_blk.append(ev)

                done_blk = next(e for e in events_blk if e.get("type") == "done")
                self.assertEqual(exec_tools_2, [])
                self.assertIn("READ_ONLY_GUARD_BLOCKED", done_blk["telemetry"]["toolErrors"])
        finally:
            Path(tmp_db.name).unlink(missing_ok=True)

    async def test_read_then_plan_stopping_cycle_no_progress_and_max_rounds_cap(self):
        from src.quanta_v3.orchestrator import run_quanta_v3_stream

        tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp_db.close()
        try:
            store = FlowSessionStore(sqlite_path=tmp_db.name)

            # 1. Exact (tool, args) cycle stops immediately before re-executing Round 2
            cycle_calls = []

            async def _exec_cycle(tool_name, args, context=None, user_message="", generator=None):
                cycle_calls.append((tool_name, dict(args)))
                return {"ok": True, "id": "doc-1", "items": [{"id": "doc-1", "name": "Giải tích"}]}

            cycle_llm = iter([
                self._llm_text('{"mode":"read_then_plan","steps":[{"id":"s1","tool":"doc.list","args":{"keyword":"Giải tích"}}]}'),
                self._llm_text('{"mode":"read_then_plan","steps":[{"id":"s1","tool":"doc.list","args":{"keyword":"Giải tích"}}]}'),
                self._llm_text("Đã tìm thấy giáo trình Giải tích ạ."),
            ])
            events_cycle = []
            with (
                mock.patch("src.quanta_v3.orchestrator.get_flow_session_store", return_value=store),
                mock.patch("src.quanta_v3.orchestrator.route_intent", return_value={"domains": ["docs_generate"], "route_mode": "semantic_e5"}),
                mock.patch("src.quanta_v3.orchestrator.classify_execution_mode", return_value={"mode": "action_command", "source": "onnx_e5"}),
                mock.patch("src.quanta_v3.orchestrator.build_unified_state_snapshot", new=mock.AsyncMock(return_value={"currentScreen": "upload", "quotaSummary": {}})),
                mock.patch("src.quanta_v3.orchestrator.retrieve_episodic_examples", new=mock.AsyncMock(return_value=[])),
                mock.patch("src.quanta_v3.orchestrator._generate_step_with_fallback", side_effect=lambda *a, **k: next(cycle_llm)),
                mock.patch("src.quanta_v3.plan_executor.execute_v3_tool", side_effect=_exec_cycle),
            ):
                async for ev in run_quanta_v3_stream(self._fake_gen(), "tìm giáo trình giải tích", history=[], context={"currentScreen": "upload", "userId": "u-cyc"}):
                    events_cycle.append(ev)

            done_cycle = next(e for e in events_cycle if e.get("type") == "done")
            self.assertEqual(len(cycle_calls), 1)
            self.assertIn("Giải tích", done_cycle["reply"])

            # 2. Two consecutive rounds with 0 new records/evidence stops loop (never reaches Round 4)
            np_calls = []

            async def _exec_noprogress(tool_name, args, context=None, user_message="", generator=None):
                np_calls.append(args.get("keyword"))
                if len(np_calls) == 1:
                    return {"ok": True, "id": "doc-1", "items": [{"id": "doc-1", "name": "Đại số"}]}
                return {"ok": True, "id": "", "items": []}

            np_llm = iter([
                self._llm_text('{"mode":"read_then_plan","steps":[{"id":"s1","tool":"doc.list","args":{"keyword":"Đại số"}}]}'),
                self._llm_text('{"mode":"read_then_plan","steps":[{"id":"s1","tool":"doc.list","args":{"keyword":"Đại số 2"}}]}'),
                self._llm_text('{"mode":"read_then_plan","steps":[{"id":"s1","tool":"doc.list","args":{"keyword":"Đại số 3"}}]}'),
                self._llm_text('{"mode":"read_then_plan","steps":[{"id":"s1","tool":"doc.list","args":{"keyword":"Đại số 4"}}]}'),
                self._llm_text("Em chỉ tìm thấy 1 tài liệu Đại số thôi ạ."),
            ])
            events_np = []
            with (
                mock.patch("src.quanta_v3.orchestrator.get_flow_session_store", return_value=store),
                mock.patch("src.quanta_v3.orchestrator.route_intent", return_value={"domains": ["docs_generate"], "route_mode": "semantic_e5"}),
                mock.patch("src.quanta_v3.orchestrator.classify_execution_mode", return_value={"mode": "action_command", "source": "onnx_e5"}),
                mock.patch("src.quanta_v3.orchestrator.build_unified_state_snapshot", new=mock.AsyncMock(return_value={"currentScreen": "upload", "quotaSummary": {}})),
                mock.patch("src.quanta_v3.orchestrator.retrieve_episodic_examples", new=mock.AsyncMock(return_value=[])),
                mock.patch("src.quanta_v3.orchestrator._generate_step_with_fallback", side_effect=lambda *a, **k: next(np_llm)),
                mock.patch("src.quanta_v3.plan_executor.execute_v3_tool", side_effect=_exec_noprogress),
            ):
                async for ev in run_quanta_v3_stream(self._fake_gen(), "tìm đại số", history=[], context={"currentScreen": "upload", "userId": "u-np"}):
                    events_np.append(ev)

            self.assertEqual(np_calls, ["Đại số", "Đại số 2", "Đại số 3"])
            self.assertIn("Đại số", next(e for e in events_np if e.get("type") == "done")["reply"])

            # 3. QUANTA_MAX_READ_PLAN_ROUNDS caps rounds cleanly and falls through to Phase 3 reply
            cap_calls = []

            async def _exec_cap(tool_name, args, context=None, user_message="", generator=None):
                idx = len(cap_calls) + 1
                cap_calls.append(args.get("keyword"))
                return {"ok": True, "id": f"doc-{idx}", "items": [{"id": f"doc-{idx}", "name": f"Book {idx}"}]}

            cap_turn = {"n": 0}

            def _cap_llm(*a, **k):
                cap_turn["n"] += 1
                t_mode = k.get("tool_mode") if "tool_mode" in k else (a[4] if len(a) > 4 else None)
                if k.get("response_mime_type") == "application/json" or t_mode == "ANY":
                    return self._llm_text(json.dumps({
                        "mode": "read_then_plan",
                        "steps": [{"id": "s1", "tool": "doc.list", "args": {"keyword": f"K{cap_turn['n']}"}}],
                    }))
                return self._llm_text("Đã tổng hợp tối đa theo giới hạn vòng đọc ạ.")

            events_cap = []
            with (
                mock.patch.dict(os.environ, {"QUANTA_MAX_READ_PLAN_ROUNDS": "2"}, clear=False),
                mock.patch("src.quanta_v3.orchestrator.get_flow_session_store", return_value=store),
                mock.patch("src.quanta_v3.orchestrator.route_intent", return_value={"domains": ["docs_generate"], "route_mode": "semantic_e5"}),
                mock.patch("src.quanta_v3.orchestrator.classify_execution_mode", return_value={"mode": "action_command", "source": "onnx_e5"}),
                mock.patch("src.quanta_v3.orchestrator.build_unified_state_snapshot", new=mock.AsyncMock(return_value={"currentScreen": "upload", "quotaSummary": {}})),
                mock.patch("src.quanta_v3.orchestrator.retrieve_episodic_examples", new=mock.AsyncMock(return_value=[])),
                mock.patch("src.quanta_v3.orchestrator._generate_step_with_fallback", side_effect=_cap_llm),
                mock.patch("src.quanta_v3.plan_executor.execute_v3_tool", side_effect=_exec_cap),
            ):
                async for ev in run_quanta_v3_stream(self._fake_gen(), "kiểm tra nhiều sách", history=[], context={"currentScreen": "upload", "userId": "u-cap"}):
                    events_cap.append(ev)

            self.assertEqual(len(cap_calls), 2)
            self.assertIn("giới hạn vòng đọc", next(e for e in events_cap if e.get("type") == "done")["reply"])
        finally:
            Path(tmp_db.name).unlink(missing_ok=True)


class TestDot4RuntimeAndStrictHttpFirst(unittest.IsolatedAsyncioTestCase):
    """Đợt 4 regression tests: Redis sync cooldown + RAM fallback, mtime model config, & QUANTA_ALLOW_CROSS_DB_FALLBACK=0."""

    def tearDown(self):
        from src.quanta_v3 import shared_runtime_store as srs

        srs.reset_runtime_store_for_tests()

    def test_redis_sync_cooldown_and_offline_ram_fallback(self):
        import time as _time
        from src.quanta_v3 import llm_runtime
        from src.quanta_v3 import shared_runtime_store as srs

        srs.reset_runtime_store_for_tests()

        # 1. Offline / QUANTA_DISABLE_REDIS=1 -> fast RAM fallback using time.time()
        with mock.patch.dict(
            os.environ,
            {"QUANTA_DISABLE_REDIS": "1", "REDIS_URL": "redis://127.0.0.1:6399/0"},
            clear=False,
        ):
            t0 = _time.monotonic()
            self.assertIsNone(srs.get_redis_client())
            until_ts = srs.set_model_cooldown("gemini-2.5-flash", "fp-offline", 30.0)
            self.assertGreater(until_ts, _time.time())
            self.assertTrue(srs.is_model_in_cooldown("gemini-2.5-flash", "fp-offline"))
            self.assertTrue(llm_runtime.is_model_in_cooldown("gemini-2.5-flash", "fp-offline"))
            self.assertTrue(srs.set_cached_json("quanta:test:cfg", {"default_ai_model": "gemini-3-flash-preview"}, ttl_seconds=15.0))
            self.assertEqual(srs.get_cached_json("quanta:test:cfg")["default_ai_model"], "gemini-3-flash-preview")
            self.assertLess(_time.monotonic() - t0, 0.5)

        srs.reset_runtime_store_for_tests()

        # 2. Cross-worker Redis sync simulation via fake Redis client
        fake_store = {}

        class _FakeRedis:
            def ping(self):
                return True

            def get(self, key):
                item = fake_store.get(key)
                if not item:
                    return None
                val, exp_at = item
                if exp_at is not None and _time.time() > exp_at:
                    fake_store.pop(key, None)
                    return None
                return val

            def set(self, key, val, ex=None):
                exp_at = (_time.time() + float(ex)) if ex is not None else None
                fake_store[key] = (str(val), exp_at)
                return True

            def scan_iter(self, match="*", count=200):
                prefix = match[:-1] if match.endswith("*") else match
                return [k for k in list(fake_store.keys()) if k.startswith(prefix)]

            def delete(self, *keys):
                cnt = 0
                for k in keys:
                    if fake_store.pop(k, None) is not None:
                        cnt += 1
                return cnt

        fake_redis_mod = types.SimpleNamespace(from_url=lambda *a, **k: _FakeRedis())
        with (
            mock.patch.dict(os.environ, {"QUANTA_DISABLE_REDIS": "0", "REDIS_URL": "redis://fake-redis:6379/0"}, clear=False),
            mock.patch.object(srs, "redis", fake_redis_mod),
        ):
            srs.set_model_cooldown("gemini-3-flash-preview", "fp-shared", 45.0)
            self.assertTrue(any("gemini-3-flash-preview:fp-shared" in k for k in fake_store))

            # Simulate a second worker with empty RAM reading from shared Redis
            with srs._STORE_LOCK:
                srs._RAM_COOLDOWNS.clear()
            self.assertTrue(srs.is_model_in_cooldown("gemini-3-flash-preview", "fp-shared"))
            self.assertGreater(srs.get_model_cooldown_until("gemini-3-flash-preview", "fp-shared"), _time.time())

            srs.clear_all_model_cooldowns()
            self.assertFalse(srs.is_model_in_cooldown("gemini-3-flash-preview", "fp-shared"))

    def test_external_models_config_mtime_reload(self):
        from src.quanta_v3 import shared_runtime_store as srs

        srs.reset_runtime_store_for_tests()
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tmp:
            cfg_path = Path(tmp.name)
            json.dump(
                {
                    "default_model": "gemini-2.5-flash",
                    "congested_models": ["gemini-4-hydrogen"],
                    "promote_blacklist": ["gemini-4-hydrogen"],
                    "quanta_candidates": ["gemini-2.5-flash", "gemini-3-flash-preview"],
                    "generator_model_map": {"gemini-2.5-flash": ["gemini-2.5-flash"]},
                    "generator_fallback_candidates": ["gemini-2.5-flash"],
                },
                tmp,
            )
        try:
            with mock.patch.dict(os.environ, {"QUANTA_MODELS_CONFIG_PATH": str(cfg_path)}, clear=False):
                cfg1 = srs.load_quanta_models_config()
                self.assertEqual(cfg1["default_model"], "gemini-2.5-flash")
                self.assertEqual(srs.get_quanta_model_ladder()[0], "gemini-2.5-flash")
                self.assertEqual(srs.get_congested_models(), {"gemini-4-hydrogen"})

                # Rewrite file and bump mtime by +5s -> automatic reload without restart
                new_payload = {
                    "default_model": "gemini-3-flash-preview",
                    "congested_models": ["gemini-3.8-flash"],
                    "promote_blacklist": ["gemini-3.8-flash", "gemini-3.6-flash"],
                    "quanta_candidates": ["gemini-3-flash-preview", "gemini-2.5-pro"],
                }
                cfg_path.write_text(json.dumps(new_payload), encoding="utf-8")
                st = cfg_path.stat()
                os.utime(cfg_path, (st.st_atime, st.st_mtime + 5.0))

                cfg2 = srs.load_quanta_models_config(force=False)
                self.assertEqual(cfg2["default_model"], "gemini-3-flash-preview")
                self.assertEqual(srs.get_quanta_model_ladder()[:2], ["gemini-3-flash-preview", "gemini-2.5-pro"])
                self.assertEqual(srs.get_congested_models(), {"gemini-3.8-flash"})
                self.assertEqual(srs.get_promote_blacklist(), {"gemini-3.8-flash", "gemini-3.6-flash"})
        finally:
            cfg_path.unlink(missing_ok=True)

    async def test_strict_http_first_when_cross_db_fallback_disabled(self):
        from src import main as ai_main
        from src import token_quota
        from src.quanta_v3 import dev_db_fallback as dbf
        from src.quanta_v3 import shared_runtime_store as srs
        from src.quanta_v3 import state_snapshot as ss_mod
        from src.quanta_v3.executors import common as v3_common
        from src.quanta_v3.executors import docs_exec, exam_exec, exam_helpers, social_exec, social_helpers, support_exec

        srs.reset_runtime_store_for_tests()

        # Verify default behavior outside vs inside Docker when env unset
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("QUANTA_ALLOW_CROSS_DB_FALLBACK", None)
            with mock.patch("os.path.exists", return_value=True):
                self.assertFalse(dbf.is_cross_db_fallback_allowed())
            with mock.patch("os.path.exists", return_value=False):
                self.assertTrue(dbf.is_cross_db_fallback_allowed())

        def _forbid_db(*args, **kwargs):
            raise AssertionError(f"Cross-DB SQL must NOT run when QUANTA_ALLOW_CROSS_DB_FALLBACK=0: {args[:2]}")

        def _forbid_json(*args, **kwargs):
            raise AssertionError(f"Cross-service JSON read must NOT run when QUANTA_ALLOW_CROSS_DB_FALLBACK=0: {args[:1]}")

        async def _fake_http_get(url, headers=None, params=None, timeout=2.0):
            if "/internal/users/directory" in url:
                return {
                    "users": [
                        {
                            "id": "u-lec-2",
                            "email": "binh@uth.edu.vn",
                            "fullName": "Nguyễn Bình",
                            "academicTitle": "TS.",
                            "faculty": "Khoa CNTT",
                            "department": "KTPM",
                            "university": "UTH",
                            "role": "lecturer",
                        }
                    ]
                }
            if "/qgroups" in url and "/invitations" not in url:
                return [
                    {
                        "id": "dm-binh",
                        "isDirect": True,
                        "ownerEmail": "gv1@uth.edu.vn",
                        "directPartnerEmail": "binh@uth.edu.vn",
                        "directPartnerName": "Nguyễn Bình",
                    }
                ]
            if "/friend-requests" in url or "/qgroups/invitations" in url:
                return []
            if "/forum/posts" in url:
                return [{"id": "post-1", "title": "Chủ đề 1", "authorEmail": "gv1@uth.edu.vn", "comments": []}]
            if "/documents/doc-http-1/chapters" in url:
                return {
                    "documentId": "doc-http-1",
                    "documentName": "Giải tích 1",
                    "userId": "usr-lec-001",
                    "isShared": False,
                    "chapters": [{"chapter_index": 0, "title": "Chương 1: Giới hạn", "page_start": 1, "page_end": 20}],
                }
            if "/documents/doc-http-1/chunks" in url:
                return {
                    "documentId": "doc-http-1",
                    "chunks": [{"pageNumber": 2, "chapter": "Chương 1: Giới hạn", "textSnippet": "Định nghĩa giới hạn dãy số"}],
                }
            if "/documents/doc-http-1" in url:
                return {"id": "doc-http-1", "userId": "usr-lec-001", "name": "Giải tích 1", "isShared": False}
            if "/documents" in url:
                scope = (params or {}).get("scope")
                if scope == "shared":
                    return {"documents": []}
                return {
                    "documents": [
                        {
                            "id": "doc-http-1",
                            "user_id": "usr-lec-001",
                            "name": "Giải tích 1",
                            "total_pages": 120,
                            "chapters_count": 4,
                            "status": "ready",
                            "is_shared": False,
                        }
                    ]
                }
            if "/exams/internal/inspect" in url:
                return {
                    "exam": {
                        "id": "ex-http-1",
                        "title": "Đề Giải tích giữa kỳ",
                        "subject": "Giải tích",
                        "durationMinutes": 60,
                        "examCodes": ["101"],
                        "totalQuestions": 1,
                    },
                    "questions": [
                        {
                            "id": "q-1",
                            "question": "Lim 1/n = ?",
                            "options": ["0", "1", "2", "3"],
                            "correctAnswerId": "A",
                        }
                    ],
                    "answerKeys": [{"questionId": "q-1", "answer": "A"}],
                    "otherMatches": [],
                }
            if "/exams/workspace/sync" in url:
                return {"questions": [{"id": "ws-q1", "question": "Câu 1"}], "examMeta": {"examTitle": "Đề nháp"}, "source": "workspace"}
            if "/exams" in url:
                return [{"id": "ex-http-1", "title": "Đề Giải tích giữa kỳ", "subject": "Giải tích", "totalQuestions": 1}]
            return None

        async def _fake_http_post(url, headers=None, json_body=None, timeout=6.0):
            if "/documents/internal/search-topic" in url:
                return {
                    "chapterMatches": [{"documentId": "doc-http-1", "title": "Chương 1: Giới hạn"}],
                    "chunkMatches": [
                        {
                            "documentId": "doc-http-1",
                            "documentName": "Giải tích 1",
                            "chapter": "Chương 1: Giới hạn",
                            "pageNumber": 2,
                            "textSnippet": "Giới hạn dãy số hội tụ",
                            "hitCount": 2,
                        }
                    ],
                    "chunkHitCounts": {"doc-http-1": 2},
                }
            if "/documents/internal/batch-meta" in url:
                return {"documents": {"doc-http-1": {"id": "doc-http-1", "name": "Giải tích 1"}}}
            if "/query-context" in url:
                return {"chunks": []}
            return None

        def _fake_http_get_sync(url, headers=None, params=None, timeout=1.2):
            if "/system-config" in url:
                return (
                    {
                        "status": "success",
                        "config": {
                            "default_ai_model": "gemini-3-flash-preview",
                            "peak_exam_mode": False,
                            "feature_flags": {"forum_enabled": True, "qgroup_enabled": True, "qti_export_enabled": True},
                        },
                    },
                    200,
                )
            if "/internal/users/resolve" in url:
                return (
                    {
                        "exists": True,
                        "user": {
                            "id": "usr-lec-001",
                            "owner_ids": ["usr-lec-001", "gv1@uth.edu.vn"],
                            "email": "gv1@uth.edu.vn",
                            "fullName": "Giảng Viên 1",
                            "role": "lecturer",
                            "planTier": "PRO_MONTH",
                            "university": "UTH",
                            "faculty": "CNTT",
                        },
                    },
                    200,
                )
            if "/plans" in url:
                return ({"plans": [{"code": "FREE", "token_limit": 200000}, {"code": "PRO_MONTH", "name": "PRO", "token_limit": 2000000}]}, 200)
            if "/subscription/my" in url:
                return ({"plan_code": "PRO_MONTH", "plan_name": "Gói PRO", "status": "active", "token_limit": 2000000}, 200)
            if "/internal/tokens/overrides" in url:
                return ({"found": True, "userId": "usr-lec-001", "customLimit": None, "bonusTokens": 50000, "resetOffsetTokens": 10000}, 200)
            if "/quotas" in url:
                return ({"usedTokens": 30000}, 200)
            return None, 404

        import contextlib

        ctx = {"userId": "usr-lec-001", "userEmail": "gv1@uth.edu.vn", "userRole": "lecturer", "currentScreen": "dashboard"}

        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.dict(os.environ, {"QUANTA_ALLOW_CROSS_DB_FALLBACK": "0", "QUANTA_DISABLE_REDIS": "1"}, clear=False))
            for mod in (v3_common, docs_exec, exam_exec, exam_helpers, social_helpers, support_exec, ss_mod):
                stack.enter_context(mock.patch.object(mod, "db_query", _forbid_db))
            for mod in (v3_common, social_helpers, ss_mod):
                stack.enter_context(mock.patch.object(mod, "read_social_store_sync", _forbid_json))
            stack.enter_context(mock.patch.object(v3_common, "http_get_json_sync", side_effect=_fake_http_get_sync))
            for mod in (v3_common, docs_exec, exam_exec, exam_helpers, social_helpers, support_exec):
                stack.enter_context(mock.patch.object(mod, "http_get_json", side_effect=_fake_http_get))
            for mod in (docs_exec, exam_exec):
                stack.enter_context(mock.patch.object(mod, "http_post_json", side_effect=_fake_http_post))
            stack.enter_context(mock.patch.object(token_quota, "_open_ro", return_value=None))
            stack.enter_context(mock.patch.object(exam_exec, "has_backing_store", return_value=False))
            mock_async_client = stack.enter_context(mock.patch("httpx.AsyncClient"))
            # Also handle state_snapshot's direct httpx.AsyncClient.get calls
            async def _async_client_get(url, headers=None, params=None):
                data = await _fake_http_get(url, headers=headers, params=params)
                return types.SimpleNamespace(status_code=200 if data is not None else 404, json=lambda: data)

            client_inst = mock.MagicMock()
            client_inst.get = _async_client_get
            mock_async_client.return_value.__aenter__ = mock.AsyncMock(return_value=client_inst)
            mock_async_client.return_value.__aexit__ = mock.AsyncMock(return_value=False)

            # 1. Operational config + feature flags via HTTP
            sys_cfg = ai_main._read_system_operational_config()
            self.assertEqual(sys_cfg.get("default_ai_model"), "gemini-3-flash-preview")
            self.assertTrue(v3_common.get_system_feature_flags(ctx).get("qti_export_enabled"))

            # 2. Token quota via HTTP (2,000,000 + 50,000 bonus = 2,050,000; 30,000 - 10,000 offset = 20,000)
            tq = token_quota.get_user_token_quota_status("usr-lec-001", "gv1@uth.edu.vn")
            self.assertEqual(tq["planCode"], "PRO_MONTH")
            self.assertEqual(tq["effectiveLimit"], 2_050_000)
            self.assertEqual(tq["effectiveUsed"], 20_000)
            self.assertEqual(tq["remainingTokens"], 2_030_000)

            # 3. Docs HTTP-first (topic search + readPages + searchRag)
            d_list = await docs_exec.exec_doc_list({"keyword": "giới hạn"}, ctx, "")
            self.assertTrue(d_list["ok"])
            self.assertEqual(d_list["id"], "doc-http-1")

            d_pages = await docs_exec.exec_doc_read_pages({"document_id": "doc-http-1", "start_page": 1, "end_page": 3}, ctx, "")
            self.assertTrue(d_pages["ok"])
            self.assertEqual(d_pages["pages"][0]["page_number"], 2)

            d_rag = await docs_exec.exec_doc_search_rag({"query": "giới hạn dãy số"}, ctx, "")
            self.assertTrue(d_rag["ok"])
            self.assertEqual(d_rag["items"][0]["documentName"], "Giải tích 1")

            # 4. Exam HTTP-first (inspect + reviewAction + export viaUi with DOCS_DB absent!)
            e_insp = await exam_exec.exec_exam_list({"examId": "ex-http-1", "include_questions": True}, ctx, "")
            self.assertTrue(e_insp["ok"])
            self.assertEqual(e_insp["exam"]["title"], "Đề Giải tích giữa kỳ")

            e_rev = await exam_exec.exec_exam_review_action({"reviewAction": "approve_all"}, ctx, "")
            self.assertTrue(e_rev["ok"])

            e_exp = await exam_exec.exec_exam_export({"format": "docx", "viaUi": True}, ctx, "")
            self.assertTrue(e_exp["ok"])

            # 5. Q-Group lecturers HTTP-first: rejects fuzzy faculty query, resolves exact email
            qg_lec_fuzzy = await social_exec.exec_qgroup_find_contacts({"kind": "lecturers", "query": "Khoa CNTT"}, ctx, "")
            self.assertFalse(qg_lec_fuzzy["ok"])
            self.assertEqual(qg_lec_fuzzy["error"], "EXACT_EMAIL_REQUIRED")
            qg_lec = await social_exec.exec_qgroup_find_contacts({"kind": "lecturers", "query": "binh@uth.edu.vn"}, ctx, "")
            self.assertTrue(qg_lec["ok"])
            self.assertEqual(qg_lec["lecturers"][0]["email"], "binh@uth.edu.vn")
            self.assertEqual(qg_lec["lecturers"][0]["friendshipStatus"], "friends")

            # 6. UnifiedStateSnapshot HTTP-first with zero offline fallbacks
            snap = await ss_mod.build_unified_state_snapshot(ctx, "usr-lec-001", "gv1@uth.edu.vn")
            self.assertEqual(snap["documentsSummary"]["count"], 1)
            self.assertEqual(snap["examsSummary"]["count"], 1)
            self.assertEqual(snap["qgroupSummary"]["friendsCount"], 1)
            self.assertEqual(snap["step3QuestionsCount"], 1)
            self.assertEqual(snap["snapshotMeta"]["offlineFallbacks"], [])


class TestQuantaV3PhaAArchitecture(unittest.IsolatedAsyncioTestCase):
    """Kiểm chứng kiến trúc Pha A (Quanta v3.3 Clean 3-Layer 7-Domain)."""

    def test_v33_catalog_disjoint_23_tools_and_7_domain_compat_bridge(self):
        from src.copilot_router import DOMAINS
        from src.quanta_v3.tools_catalog import (
            READONLY_ACTION_ALLOWLIST,
            READ_TOOL_NAMES,
            WRITE_TOOL_NAMES,
            select_planner_tools,
        )

        self.assertEqual(len(V3_TOOLS), 23)
        self.assertEqual(len(READ_TOOL_NAMES), 9)
        self.assertEqual(len(WRITE_TOOL_NAMES), 14)
        self.assertEqual(READ_TOOL_NAMES & WRITE_TOOL_NAMES, set())
        self.assertEqual(READ_TOOL_NAMES | WRITE_TOOL_NAMES, set(V3_TOOLS.keys()))
        self.assertEqual(READONLY_ACTION_ALLOWLIST, {})
        self.assertEqual(
            set(DOMAINS),
            {"docs_generate", "review_bank_export", "qgroup", "forum", "study_groups", "billing_support", "general"},
        )

        # 5->7 compatibility bridge & study_groups screen routing
        compat_qf = select_planner_tools(["qgroup_forum"], "qgroup", "nhắn tin và đăng bài")
        self.assertIn("qgroup.chatManage", compat_qf)
        self.assertIn("forum.managePost", compat_qf)
        compat_ga = select_planner_tools(["general_admin"], "dashboard", "xin chào")
        self.assertIn("billing.read", compat_ga)
        self.assertIn("web.search", compat_ga)
        sg_tools = select_planner_tools(["study_groups"], "study_groups", "xem lớp học tập")
        self.assertIn("studyGroup.list", sg_tools)
        self.assertIn("studyGroup.manage", sg_tools)

    def test_openapi_bridge_blocks_atomic_routes_unsafe_bodies_and_keeps_gap_fillers(self):
        bridge = OpenAPIToolBridge(
            service_urls={
                "auth": "http://127.0.0.1:8001",
                "document": "http://127.0.0.1:8002",
                "exam": "http://127.0.0.1:8005",
                "support": "http://127.0.0.1:8008",
            }
        )
        doc_openapi = {
            "paths": {
                "/forum/posts/{post_id}/like": {"post": {"tags": ["quanta_tool"], "summary": "Thích bài", "operationId": "like_post"}},
                "/documents/{document_id}": {"patch": {"tags": ["quanta_tool"], "summary": "Sửa sách", "operationId": "patch_doc"}},
                "/qgroups": {"post": {"tags": ["quanta_tool"], "summary": "Tạo nhóm", "operationId": "create_qg"}},
                "/forum/posts/{post_id}/bookmark": {"post": {"tags": ["quanta_tool"], "summary": "Lưu bài viết", "operationId": "bookmark_post"}},
                "/documents/{document_id}/progress": {"get": {"tags": ["quanta_tool"], "summary": "Tiến độ sách", "operationId": "doc_progress", "parameters": [{"name": "document_id", "in": "path", "schema": {"type": "string"}}]}},
                "/batch-array-body": {
                    "post": {
                        "tags": ["quanta_tool"],
                        "summary": "Mảng gốc",
                        "operationId": "arr_body",
                        "requestBody": {"content": {"application/json": {"schema": {"type": "array", "items": {"type": "string"}}}}},
                    }
                },
                "/deep-nested-body": {
                    "post": {
                        "tags": ["quanta_tool"],
                        "summary": "Lồng sâu",
                        "operationId": "deep_body",
                        "requestBody": {
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {
                                            "outer": {
                                                "type": "object",
                                                "properties": {
                                                    "inner": {
                                                        "type": "object",
                                                        "properties": {"leaf": {"type": "string"}},
                                                    }
                                                },
                                            }
                                        },
                                    }
                                }
                            }
                        },
                    }
                },
            },
            "components": {"schemas": {}},
        }
        auth_openapi = {
            "paths": {"/users/search": {"get": {"tags": ["quanta_tool"], "summary": "Tìm user", "operationId": "search_users"}}},
            "components": {"schemas": {}},
        }
        support_openapi = {
            "paths": {
                "/tickets": {"get": {"tags": ["quanta_tool"], "summary": "DS ticket", "operationId": "list_tickets"}},
                "/tickets/{ticket_id}": {"get": {"tags": ["quanta_tool"], "summary": "Chi tiết ticket", "operationId": "get_ticket"}},
            },
            "components": {"schemas": {}},
        }
        exam_openapi = {
            "paths": {"/analytics/bloom": {"get": {"tags": ["quanta_tool"], "summary": "Thống kê Bloom", "operationId": "bloom_stats"}}},
            "components": {"schemas": {}},
        }

        doc_specs = bridge.parse_openapi_document("document", "http://127.0.0.1:8002", doc_openapi)
        auth_specs = bridge.parse_openapi_document("auth", "http://127.0.0.1:8001", auth_openapi)
        sup_specs = bridge.parse_openapi_document("support", "http://127.0.0.1:8008", support_openapi)
        ex_specs = bridge.parse_openapi_document("exam", "http://127.0.0.1:8005", exam_openapi)
        gap_specs = bridge.parse_openapi_document(
            "document",
            "http://127.0.0.1:8002",
            {"paths": {"/custom/doc-probe": {"get": {"tags": ["quanta_tool"], "summary": "Probe", "operationId": "doc_probe"}}}, "components": {"schemas": {}}},
        )

        self.assertEqual(doc_specs, {})
        self.assertEqual(auth_specs, {})
        self.assertEqual(sup_specs, {})
        self.assertEqual(ex_specs, {})
        self.assertEqual({(s.method, s.path) for s in gap_specs.values()}, {("GET", "/custom/doc-probe")})

    async def test_read_then_plan_self_correction_and_static_repeat_guard(self):
        from src.quanta_v3.plan_executor import ExecutionResult
        from src.quanta_v3.react_readonly import _run_read_then_plan_rounds

        fake_gen = SimpleNamespace(model=object(), model_name="gemini-3-flash-preview")
        fake_executor = SimpleNamespace(
            execute_plan=mock.AsyncMock(
                return_value=ExecutionResult(
                    ok=True,
                    status="completed",
                    stepsExecuted=[{"id": "r1_s1", "tool": "doc.list", "ok": True, "error": ""}],
                    stepOutputs={"r1_s1": {"ok": True, "items": [{"id": "d1", "name": "Sách A"}]}},
                    actions=[],
                    v3Commands=[],
                )
            )
        )

        # Case 1: 1-turn self-correction converts dirty read_then_plan (ui.openView) -> clean plan
        dirty_plan = {
            "mode": "read_then_plan",
            "steps": [{"id": "s1", "tool": "ui.openView", "args": {"actionType": "navigate", "targetScreen": "qgroup"}}],
        }
        corrected_resp = SimpleNamespace(
            candidates=[SimpleNamespace(content=SimpleNamespace(parts=[SimpleNamespace(function_call=None, text='{"mode":"plan","steps":[{"id":"s1","tool":"ui.openView","args":{"actionType":"navigate","targetScreen":"qgroup"}}]}')]))],
            usage_metadata=SimpleNamespace(prompt_token_count=10, candidates_token_count=10),
        )
        with mock.patch("src.quanta_v3.orchestrator._generate_step_with_fallback", return_value=corrected_resp):
            evs1 = [
                ev
                async for ev in _run_read_then_plan_rounds(
                    dirty_plan, fake_executor, {"currentScreen": "dashboard"}, {"userId": "u1"},
                    "mở qgroup", fake_gen, None, "SYS", [], {}, None, [],
                )
            ]
        done1 = evs1[-1]
        self.assertEqual(done1["plan"]["mode"], "plan")
        self.assertIsNone(done1["readRes"])

        # Case 2: Static repeat of write tool (qgroup.sendMessage) on retry emits READ_ONLY_GUARD_BLOCKED
        dirty_msg_plan = {
            "mode": "read_then_plan",
            "steps": [{"id": "s1", "tool": "qgroup.sendMessage", "args": {"targetId": "g1", "message": "hi"}}],
        }
        repeat_resp = SimpleNamespace(
            candidates=[SimpleNamespace(content=SimpleNamespace(parts=[SimpleNamespace(function_call=None, text='{"mode":"read_then_plan","steps":[{"id":"s1","tool":"qgroup.sendMessage","args":{"targetId":"g1","message":"hi"}}]}')]))],
            usage_metadata=SimpleNamespace(prompt_token_count=10, candidates_token_count=10),
        )
        with mock.patch("src.quanta_v3.orchestrator._generate_step_with_fallback", return_value=repeat_resp):
            evs2 = [
                ev
                async for ev in _run_read_then_plan_rounds(
                    dirty_msg_plan, fake_executor, {"currentScreen": "qgroup"}, {"userId": "u1"},
                    "nhắn tin", fake_gen, None, "SYS", [], {}, None, [],
                )
            ]
        done2 = evs2[-1]
        self.assertIsNotNone(done2["readRes"])
        self.assertFalse(done2["readRes"].ok)
        self.assertEqual(done2["readRes"].errorCode, "READ_ONLY_GUARD_BLOCKED")

    async def test_topic_guard_prevents_suc_ben_false_match_to_vat_ly_and_allows_user_selected(self):
        from src.quanta_v3.executors.docs_exec import exec_doc_list
        from src.quanta_v3.executors.exam_exec import exec_exam_generate

        shared_docs = [
            {"id": "doc-vl1", "user_id": "other", "name": "Vật lý 1 và thí nghiệm - 2010.pdf", "subject": "Vật lý", "is_shared": 1, "status": "ready"},
            {"id": "doc-gt1", "user_id": "other", "name": "Giải tích 1.pdf", "subject": "Toán", "is_shared": 1, "status": "ready"},
        ]

        async def _fake_doc_get(url, headers=None, params=None, timeout=2.5):
            if (params or {}).get("scope") == "shared":
                return {"documents": shared_docs}
            if "/chapters" in str(url):
                return {"chapters": [{"title": "Chương 1: Cơ học chất điểm"}]}
            return {"documents": []}

        async def _fake_doc_post(url, headers=None, json_body=None, timeout=3.5):
            if "search-topic" in str(url):
                return {"chapterMatches": [], "chunkMatches": []}
            return {
                "citationCards": [
                    {
                        "document_id": "doc-vl1",
                        "chapter": "Chương 2: Lực và chuyển động",
                        "textSnippet": "Độ bền vật liệu và ứng suất cơ học trong thí nghiệm vật lý",
                        "relevanceScore": 72.0,
                        "lexicalScore": 25.0,
                    }
                ]
            }

        ctx = {"userId": "lec-1", "userEmail": "gv@uth.edu.vn", "activeBookId": "doc-vl1", "activeBookName": "Vật lý 1 và thí nghiệm - 2010.pdf"}
        with (
            mock.patch("src.quanta_v3.executors.docs_exec.http_get_json", side_effect=_fake_doc_get),
            mock.patch("src.quanta_v3.executors.docs_exec.http_post_json", side_effect=_fake_doc_post),
        ):
            res_list = await exec_doc_list(
                {"keyword": "Sức bền vật liệu", "include_shared": True},
                ctx,
                "tìm giáo trình Sức bền vật liệu",
            )
            self.assertTrue(res_list["ok"])
            self.assertEqual(res_list["id"], "")
            self.assertEqual(res_list["items"], [])
            self.assertEqual(res_list["count"], 0)

        with (
            mock.patch("src.quanta_v3.executors.exam_exec.http_get_json", side_effect=_fake_doc_get),
            mock.patch("src.quanta_v3.executors.exam_exec.http_post_json", side_effect=_fake_doc_post),
        ):
            resolved_s1_book_id = res_list["items"][0]["id"] if res_list["items"] else ""
            res_gen_empty_ref = await exec_exam_generate(
                {"bookId": resolved_s1_book_id, "topicQuery": "Sức bền vật liệu", "questionCount": 10},
                {**ctx, "activeBookId": "", "activeBookName": ""},
                "tạo 10 câu hỏi môn Sức bền vật liệu",
            )
            self.assertFalse(res_gen_empty_ref["ok"])
            self.assertEqual(res_gen_empty_ref["error"], "NO_ACTIVE_BOOK")

            res_gen_blocked = await exec_exam_generate(
                {"bookId": "doc-vl1", "bookName": "Vật lý 1 và thí nghiệm - 2010.pdf", "topicQuery": "Sức bền vật liệu", "questionCount": 10},
                ctx,
                "tạo 10 câu hỏi môn Sức bền vật liệu",
            )
            self.assertFalse(res_gen_blocked["ok"])
            self.assertEqual(res_gen_blocked["error"], "NO_BOOK_MATCHING_TOPIC")

            res_gen_selected = await exec_exam_generate(
                {"bookId": "doc-vl1", "bookName": "Vật lý 1 và thí nghiệm - 2010.pdf", "topicQuery": "Sức bền vật liệu", "questionCount": 10},
                {**ctx, "activeBookId": "", "activeBookName": "", "_userSelectedBookId": "doc-vl1"},
                "tạo 10 câu hỏi môn Sức bền vật liệu",
            )
            self.assertTrue(res_gen_selected["ok"])
            self.assertEqual(res_gen_selected["id"], "doc-vl1")

            # Content-verified book found by doc.list(topic_rag/chunk_lexical) must NOT be rejected by filename mismatch
            docs_with_lsd = shared_docs + [
                {"id": "tb-072", "user_id": "other", "name": "GIÁO TRÌNH LỊCH SƯ ĐẢNG CỘNG SẢN VIỆT NAM . PDF.1.pdf", "subject": "Lịch sử Đảng", "is_shared": 1, "status": "ready"},
            ]
            with unittest.mock.patch("src.quanta_v3.executors.exam_exec._fetch_accessible_docs_http", unittest.mock.AsyncMock(return_value=docs_with_lsd)):
                res_gen_content_verified = await exec_exam_generate(
                    {"bookId": "tb-072", "bookName": "GIÁO TRÌNH LỊCH SƯ ĐẢNG CỘNG SẢN VIỆT NAM . PDF.1.pdf", "topicQuery": "Bác Hồ", "questionCount": 20},
                    {**ctx, "activeBookId": "doc-vl1", "activeBookName": "Vật lý 1 và thí nghiệm - 2010.pdf", "_contentVerifiedBookIds": ["tb-072"]},
                    "sinh đề 20 câu với nội dung nói về Bác Hồ, sau đó giao đề với thời gian mở là 9h ngày 23/12",
                )
            self.assertTrue(res_gen_content_verified["ok"])
            self.assertEqual(res_gen_content_verified["id"], "tb-072")

    async def test_v33_executors_and_mandatory_confirm_gates(self):
        from src.quanta_v3 import execute_v3_tool
        from src.quanta_v3.plan_healer import _detect_confirmation_requirement

        ctx = {"userId": "u-lec", "userEmail": "gv@uth.edu.vn", "userRole": "lecturer", "userName": "ThS. An"}

        # 1. billing.read across get_profile, my_subscription, quota, list_tickets
        with (
            mock.patch("src.quanta_v3.executors.account_exec.resolve_verified_user_profile", return_value={"user_id": "u-lec", "email": "gv@uth.edu.vn", "role": "lecturer"}),
            mock.patch("src.quanta_v3.executors.account_exec.http_get_json", return_value={"planCode": "PRO_MONTH", "remainingTokens": 500000}),
            mock.patch("src.quanta_v3.executors.account_exec.http_json_with_status", side_effect=[
                {"ok": True, "data": {"email": "gv@uth.edu.vn", "full_name": "ThS. An"}},
                {"ok": True, "data": {"tickets": [{"id": "tk-1", "title": "Lỗi PDF"}]}},
            ]),
        ):
            r_prof = await execute_v3_tool("billing.read", {"action": "get_profile"}, ctx, "xem hồ sơ")
            r_sub = await execute_v3_tool("billing.read", {"action": "my_subscription"}, ctx, "gói của tôi")
            r_quota = await execute_v3_tool("billing.read", {"action": "quota"}, ctx, "còn bao nhiêu token")
            r_tks = await execute_v3_tool("billing.read", {"action": "list_tickets"}, ctx, "xem ticket")
        self.assertTrue(r_prof["ok"])
        self.assertTrue(r_sub["ok"])
        self.assertTrue(r_quota["ok"])
        self.assertTrue(r_tks["ok"])
        self.assertEqual(r_tks["id"], "tk-1")

        # 2. studyGroup.list & studyGroup.manage (syncDomain='study_groups')
        with (
            mock.patch("src.quanta_v3.executors.study_group_exec.resolve_verified_user_profile", return_value={"user_id": "u-lec", "email": "gv@uth.edu.vn", "role": "lecturer"}),
            mock.patch("src.quanta_v3.executors.study_group_exec.http_json_with_status", side_effect=[
                {"ok": True, "data": {"groups": [{"id": "sg-1", "name": "Lớp CTDL"}]}},
                {"ok": True, "data": {"group": {"id": "sg-2", "name": "Lớp AI 2026"}}},
            ]),
        ):
            sg_list = await execute_v3_tool("studyGroup.list", {"scope": "lecturer"}, ctx, "xem lớp học tập")
            sg_create = await execute_v3_tool("studyGroup.manage", {"action": "create_group", "groupName": "Lớp AI 2026"}, ctx, "tạo lớp học tập")
        self.assertTrue(sg_list["ok"])
        self.assertEqual(sg_list["id"], "sg-1")
        self.assertTrue(sg_create["ok"])
        self.assertEqual(sg_create["v3_command"]["targetScreen"], "qgroup")
        self.assertEqual(sg_create["v3_command"]["syncDomain"], "study_groups")

        # 3. qgroup.chatManage, qgroup.group, qgroup.friend normalizers & confirm gates
        with (
            mock.patch("src.quanta_v3.executors.social_exec._check_qgroup_maintenance", new=mock.AsyncMock(return_value=False)),
            mock.patch("src.quanta_v3.executors.social_exec.http_json_with_status", return_value={"ok": True, "data": {"group": {"id": "qg-new", "name": "Nhóm Mới"}}}),
        ):
            qg_grp = await execute_v3_tool("qgroup.group", {"action": "create", "groupName": "Nhóm Mới"}, ctx, "tạo nhóm mới")
        self.assertTrue(qg_grp["ok"])
        self.assertEqual(qg_grp["id"], "qg-new")

        # Mandatory confirmation gates (PAUSED_CONFIRM)
        self.assertIsNotNone(_detect_confirmation_requirement("studyGroup.manage", {"action": "delete_group", "groupId": "sg-1"}))
        self.assertIsNotNone(_detect_confirmation_requirement("studyGroup.manage", {"action": "delete_assignment", "assignmentId": "asg-1"}))
        self.assertIsNotNone(_detect_confirmation_requirement("qgroup.chatManage", {"action": "clear_messages", "targetId": "qg-1"}))
        self.assertIsNotNone(_detect_confirmation_requirement("qgroup.friend", {"action": "unfriend", "targetEmail": "b@uth.edu.vn"}))
        self.assertIsNotNone(_detect_confirmation_requirement("doc.manage", {"action": "delete", "documentId": "doc-1"}))

    async def test_ui_whitelist_ai_callable_false_hidden_and_blocked_but_in_closed_world_facts(self):
        from src.quanta_v3.planner_prompt import _build_closed_world_ui_facts
        from src.quanta_v3.ui_whitelist import build_planner_ui_candidates, validate_virtual_hands_call

        # aiCallable=false button ("qgroup-details-disband-btn" / "qgroup-menu-disband-group-btn")
        cands = build_planner_ui_candidates("giải tán nhóm vĩnh viễn", current_screen="qgroup", limit=12)
        self.assertNotIn("qgroup-details-disband-btn", cands)
        self.assertNotIn("qgroup-menu-disband-group-btn", cands)

        blocked = validate_virtual_hands_call(
            action_type="click",
            target_name="qgroup-details-disband-btn",
            payload={},
            user_message="bấm nút giải tán nhóm",
            ctx={"userRole": "lecturer", "currentScreen": "qgroup"},
            target_screen="qgroup",
        )
        self.assertIsNotNone(blocked)
        self.assertEqual(blocked["error"], "UI_ELEMENT_NOT_AI_CALLABLE")

        # Still present in closed-world UI facts for truthful Q&A
        facts = _build_closed_world_ui_facts("Giải tán nhóm vĩnh viễn trong Modal Chi tiết", "qgroup")
        self.assertIn("Giải tán nhóm", facts)

    async def test_round3_parity_study_group_social_openapi_and_plan_healer(self):
        from src.quanta_v3 import execute_v3_tool
        from src.quanta_v3.openapi_bridge import ATOMIC_HANDLED_ROUTES, _is_atomic_handled_route
        from src.quanta_v3.plan_healer import _build_lookup_step

        ctx = {"userId": "u-lec", "userEmail": "gv@uth.edu.vn", "userRole": "lecturer", "userName": "ThS. An"}

        # 1. qgroup.group supports joinCode & respond_join decision='accept' -> 'approve'
        with (
            mock.patch("src.quanta_v3.executors.social_exec._check_qgroup_maintenance", new=mock.AsyncMock(return_value=False)),
            mock.patch("src.quanta_v3.executors.social_exec._resolve_qgroup_id", new=mock.AsyncMock(return_value=("qg-1", "Nhóm A", {"id": "qg-1"}, ""))),
            mock.patch("src.quanta_v3.executors.social_exec.http_json_with_status", side_effect=[
                {"ok": True, "data": {"status": "joined", "group": {"id": "qg-1", "name": "Nhóm A"}}},
                {"ok": True, "data": {"status": "approved"}},
            ]),
        ):
            r_join = await execute_v3_tool("qgroup.group", {"action": "join", "joinCode": "QG-ABC"}, ctx, "vào nhóm")
            r_resp = await execute_v3_tool("qgroup.group", {"action": "respond_join", "groupId": "qg-1", "targetEmail": "b@uth.edu.vn", "decision": "accept"}, ctx, "duyệt vào nhóm")
        self.assertTrue(r_join["ok"])
        self.assertTrue(r_resp["ok"])
        self.assertEqual(r_resp["v3_command"]["params"]["decision"], "approve")

        # 2. studyGroup.manage mode='exam' -> 'mock_exam'
        with (
            mock.patch("src.quanta_v3.executors.study_group_exec.resolve_verified_user_profile", return_value={"user_id": "u-lec", "email": "gv@uth.edu.vn", "role": "lecturer"}),
            mock.patch("src.quanta_v3.executors.study_group_exec.load_saved_exam_questions_async", new=mock.AsyncMock(return_value={"exam": {"id": "ex-1", "title": "Đề GK"}, "questions": [{"id": "q1", "question": "Q?"}]})),
            mock.patch("src.quanta_v3.executors.study_group_exec.http_json_with_status", return_value={"ok": True, "data": {"assignments": [{"id": "asg-1"}]}}) as sg_post,
        ):
            r_asg = await execute_v3_tool("studyGroup.manage", {"action": "assign_exam", "groupId": "sg-1", "examId": "ex-1", "mode": "exam"}, ctx, "giao đề thi")
        self.assertTrue(r_asg["ok"])
        self.assertEqual(sg_post.call_args.kwargs["json_body"]["mode"], "mock_exam")

        # 3. ATOMIC_HANDLED_ROUTES['student'] and new Q-Group routes are blocked
        self.assertIn("student", ATOMIC_HANDLED_ROUTES)
        self.assertTrue(_is_atomic_handled_route("student", "POST", "/student/groups", "/groups"))
        self.assertTrue(_is_atomic_handled_route("student", "POST", "/student/assignments", "/assignments"))
        self.assertTrue(_is_atomic_handled_route("document", "DELETE", "/qgroups/{group_id}", "/qgroups/{group_id}"))
        self.assertTrue(_is_atomic_handled_route("document", "POST", "/qgroups/{group_id}/respond-join-request", "/qgroups/{group_id}/respond-join-request"))
        self.assertTrue(_is_atomic_handled_route("document", "POST", "/qgroups/{group_id}/read", "/qgroups/{group_id}/read"))
        self.assertTrue(_is_atomic_handled_route("document", "DELETE", "/friend-requests/{req_id}", "/friend-requests/{req_id}"))

        # 4. plan_healer _build_lookup_step resolves examId='$s1.items[0].id' to exam.list lookup
        lk = _build_lookup_step("s1", "studyGroup.manage", {"action": "assign_exam", "groupId": "sg-1", "examId": "$s1.items[0].id", "examTitle": "Đề GK"}, "")
        self.assertIsNotNone(lk)
        self.assertEqual(lk["tool"], "exam.list")

        # 5. forum.listPosts supports author search
        with mock.patch("src.quanta_v3.executors.social_exec.fetch_social_list", new=mock.AsyncMock(return_value=[{"id": "p1", "title": "Chủ đề 1", "authorName": "TS. Hùng", "content": "Nội dung"}])):
            r_fp = await execute_v3_tool("forum.listPosts", {"query": "Hùng"}, ctx, "tìm bài của thầy Hùng")
        self.assertTrue(r_fp["ok"])
        self.assertEqual(r_fp["id"], "p1")

    def test_v33_topic_switch_guard_and_authoritative_history_fallback(self):
        import importlib.util
        from datetime import datetime, timezone
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from src.database import Base
        from src.models import CopilotChatMessageDB
        from src.copilot_memory import load_authoritative_recent_history

        # 1. ONNX topic-switch guard: standalone cross-domain command must NOT be hijacked by unrelated prior billing history
        rag_path = REPO_ROOT / "services" / "rag-service" / "src" / "quanta_router_engine.py"
        spec = importlib.util.spec_from_file_location("quanta_router_engine_v33_guard", str(rag_path))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        engine = mod.quanta_router_engine

        if engine.get_stats()["available"]:
            billing_hist = [
                {"role": "user", "content": "Kiểm tra giúp tôi xem gói hiện tại của tài khoản còn bao nhiêu token AI với"},
                {"role": "assistant", "content": "Hiện tại tài khoản của bạn đang dùng gói miễn phí với 50.000 token AI còn lại và 5 lần tải tài liệu."},
            ]
            p_switch = engine.predict_route(
                "Mở giùm chỗ xem các đề thi đã lưu đi em",
                current_screen="dashboard",
                history=billing_hist,
            )
            self.assertEqual(p_switch["mode"], "action_command")
            self.assertIn("review_bank_export", p_switch["domains"])
            self.assertIn("ui.openView", p_switch["predictedTools"])

            # Short contextual follow-up still benefits from billing history
            p_short = engine.predict_route(
                "Còn gói Pro?",
                current_screen="dashboard",
                history=billing_hist,
            )
            self.assertIn("billing_support", p_short["domains"])

        # 2. load_authoritative_recent_history preserves isolated caller fallback_history when not in DB,
        # while still recovering DB rows when fallback_history is empty.
        sq_engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        Base.metadata.create_all(bind=sq_engine, tables=[CopilotChatMessageDB.__table__])
        SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=sq_engine)
        with SessionLocal() as db:
            db.add(CopilotChatMessageDB(
                id="m-db-1",
                user_id="u-isolated",
                role="user",
                content="Tạo ticket hỗ trợ lỗi thanh toán gói Pro",
                created_at=datetime.now(timezone.utc),
            ))
            db.add(CopilotChatMessageDB(
                id="m-db-2",
                user_id="u-isolated",
                role="assistant",
                content="Em đã ghi nhận thông tin ticket hỗ trợ thanh toán.",
                created_at=datetime.now(timezone.utc),
            ))
            db.commit()

            isolated_fb = [{"role": "user", "content": "Đây là bài thơ về hoa phượng đỏ tháng 5"}]
            got_fb = load_authoritative_recent_history(db, "u-isolated", fallback_history=isolated_fb)
            self.assertEqual(len(got_fb), 1)
            self.assertIn("hoa phượng đỏ", got_fb[0]["content"])

            got_db = load_authoritative_recent_history(db, "u-isolated", fallback_history=[])
            self.assertEqual(len(got_db), 2)
            self.assertIn("ticket hỗ trợ", got_db[0]["content"])

            # Short isolated fallback must NOT match substring inside longer DB row
            short_sub_fb = [{"role": "user", "content": "thanh toán"}]
            got_short = load_authoritative_recent_history(db, "u-isolated", fallback_history=short_sub_fb)
            self.assertEqual(got_short, short_sub_fb)

    async def test_stage1_p0_short_topic_switch_episodic_filter_and_nat18_lookup_heal(self):
        import importlib.util
        from src import copilot_router
        from src.quanta_v3 import episodic_memory, plan_healer
        from src.quanta_v3.phase3_narrator import _sanitize_user_facing_error
        from src.quanta_v3.executors import social_exec

        # 1. Short 3-word cross-domain switches after Q-Group history (e.g. "Mở bảng giá", "Xuất file Word")
        rag_path = REPO_ROOT / "services" / "rag-service" / "src" / "quanta_router_engine.py"
        spec = importlib.util.spec_from_file_location("quanta_router_engine_stage1_p0", str(rag_path))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        engine = mod.quanta_router_engine

        qgroup_hist = [
            {"role": "user", "content": "Nhắn cho Tân hôm nay 19h họp nhóm"},
            {
                "role": "assistant",
                "content": "Em đã gửi tin nhắn cho bạn Tân.\n(Ghi chú ngữ cảnh nội bộ — KHÔNG chép lại ra câu trả lời: đã gọi qgroup.sendMessage)",
            },
        ]
        if engine.get_stats()["available"]:
            p_pricing = engine.predict_route("Mở bảng giá", current_screen="qgroup", history=qgroup_hist)
            self.assertNotIn("qgroup", p_pricing["domains"])
            self.assertIn("ui.openView", p_pricing["predictedTools"])

            p_word = engine.predict_route("Xuất file Word", current_screen="qgroup", history=qgroup_hist)
            self.assertIn("review_bank_export", p_word["domains"])
            self.assertIn("exam.export", p_word["predictedTools"])

            # True 2-word follow-up still keeps history context
            forum_hist = [
                {"role": "user", "content": "Viết giúp tôi thông báo ngắn nhắc sinh viên ôn tập"},
                {"role": "assistant", "content": "Thông báo: Các em sinh viên lưu ý ôn tập kỹ Chương 1 nhé."},
            ]
            p_followup = engine.predict_route("đăng đi", current_screen="forum", history=forum_hist)
            self.assertIn("forum", p_followup["domains"])

        # Router strips "(Ghi chú ngữ cảnh nội bộ...)" from history text
        built_q = mod._build_query_text("kiểm tra lại", history=qgroup_hist)
        self.assertNotIn("Ghi chú ngữ cảnh nội bộ", built_q)
        self.assertNotIn("Ghi chú ngữ cảnh nội bộ", copilot_router._strip_router_internal_note(qgroup_hist[1]["content"]))

        # 2. Episodic memory skips un-annotated frozen cases and rejects 0%-overlap queries even if same domain
        frozen_eps = episodic_memory._load_frozen_cases_sync()
        for fe in frozen_eps:
            self.assertTrue(bool(fe.get("calledTools") or fe.get("actionTypes") or fe.get("expectedPlan")))
        zero_lex = episodic_memory._lexical_score(
            episodic_memory._tokenize("Xuất đề kiểm tra"),
            {"review_bank_export"},
            "bank",
            {"userQuery": "Danh sách lớp học tập", "domains": ["review_bank_export"], "screen": "bank", "source": "frozen_cases"},
        )
        self.assertEqual(zero_lex, 0.0)

        # 3. NAT-18: plan_healer inserts qgroup.findContacts when targetId missing & narrator maps internal codes
        healed = plan_healer._auto_heal_missing_lookup_steps(
            [{"id": "s1", "tool": "qgroup.chatManage", "args": {"action": "mute", "muted": True, "targetName": "Tân"}}],
            {},
            "Tắt giùm thông báo tin nhắn của bạn Tân trên Q-Group",
            snapshot={},
        )
        self.assertEqual(len(healed), 2)
        self.assertEqual(healed[0]["tool"], "qgroup.findContacts")
        self.assertTrue(str(healed[1]["args"]["targetId"]).startswith("$"))

        with mock.patch("src.quanta_v3.executors.social_exec._check_qgroup_maintenance", new=mock.AsyncMock(return_value=False)), \
             mock.patch("src.quanta_v3.executors.social_exec._resolve_qgroup_id", new=mock.AsyncMock(return_value=("", "Tân", None, ""))):
            mute_err = await social_exec.exec_qgroup_chat_manage({"action": "mute", "muted": True, "targetName": "Tân"}, {"userId": "u1", "userEmail": "gv@uth.edu.vn"}, "tắt thông báo Tân")
        self.assertFalse(mute_err["ok"])
        self.assertEqual(mute_err["error"], "QGROUP_TARGET_NOT_FOUND")
        self.assertNotIn("MISSING_TARGET_ID", _sanitize_user_facing_error("MISSING_TARGET_ID"))

    async def test_stage2b_native_tool_calling_multiround_thought_sig_and_policy_refusal(self):
        from types import SimpleNamespace
        from google.genai import types
        from src.quanta_v3.orchestrator import run_quanta_v3_stream
        from src.quanta_v3.plan_executor import FlowSessionStore

        tmp_db = Path(tempfile.mkdtemp(prefix="q_2b_")) / "sessions.db"
        store = FlowSessionStore(sqlite_path=str(tmp_db))
        fake_gen = SimpleNamespace(
            model=object(),
            model_name="gemini-2.5-flash",
            _build_gemini_contents=lambda msg, hist, att: [types.Content(role="user", parts=[types.Part(text=msg)])],
        )

        # 1) Multi-round Native Tool Calling: exam.list (preserves thought_signature) -> exam.export
        turn_seen_contents = []
        round_idx = {"n": 0}
        sig_marker = b"sig-verbatim-check"

        def _fake_multiround_tc(generator, sys_inst, contents, tools, tool_mode=None, token_tally=None, **kwargs):
            round_idx["n"] += 1
            turn_seen_contents.append(list(contents))
            if round_idx["n"] == 1:
                fc_part = types.Part(
                    function_call=types.FunctionCall(name="exam.list", args={"limit": 5}),
                    thought_signature=sig_marker,
                )
                return SimpleNamespace(
                    candidates=[SimpleNamespace(content=types.Content(role="model", parts=[fc_part]))],
                    usage_metadata=SimpleNamespace(prompt_token_count=100, candidates_token_count=20),
                )
            fc_export = types.Part.from_function_call(
                name="exam.export",
                args={"examId": "exam-99", "format": "docx"},
            )
            return SimpleNamespace(
                candidates=[SimpleNamespace(content=types.Content(role="model", parts=[fc_export]))],
                usage_metadata=SimpleNamespace(prompt_token_count=140, candidates_token_count=25),
            )

        exec_calls = []

        async def _fake_exec_2b(tool_name, args, context=None, user_message="", generator=None):
            exec_calls.append((tool_name, dict(args)))
            if tool_name == "exam.list":
                return {
                    "ok": True,
                    "id": "exam-99",
                    "items": [{"id": "exam-99", "title": "Đề thi Học máy", "questionCount": 20}],
                }
            if tool_name == "exam.export":
                return {
                    "ok": True,
                    "id": "exam-99",
                    "url": "/api/v1/ai/chat/exports/de_hoc_may.docx",
                    "action": {
                        "type": "export_docx",
                        "data": {"downloadUrl": "/api/v1/ai/chat/exports/de_hoc_may.docx", "fileName": "de_hoc_may.docx"},
                    },
                }
            return {"ok": False, "error": f"UNEXPECTED:{tool_name}"}

        events_export = []
        with (
            mock.patch("src.quanta_v3.orchestrator.get_flow_session_store", return_value=store),
            mock.patch("src.quanta_v3.orchestrator.route_intent", return_value={"domains": ["review_bank_export"], "route_mode": "semantic_e5"}),
            mock.patch("src.quanta_v3.orchestrator.classify_execution_mode", return_value={"mode": "action_command", "source": "onnx_e5"}),
            mock.patch("src.quanta_v3.orchestrator.build_unified_state_snapshot", new=mock.AsyncMock(return_value={"currentScreen": "bank", "quotaSummary": {"exhausted": False}})),
            mock.patch("src.quanta_v3.orchestrator.retrieve_episodic_examples", new=mock.AsyncMock(return_value=[])),
            mock.patch("src.quanta_v3.orchestrator._generate_step_with_fallback", side_effect=_fake_multiround_tc),
            mock.patch("src.quanta_v3.plan_executor.execute_v3_tool", side_effect=_fake_exec_2b),
        ):
            async for ev in run_quanta_v3_stream(fake_gen, "Xuất đề thi gần nhất ra file Word", history=[], context={"currentScreen": "bank", "userId": "u-2b"}):
                events_export.append(ev)

        done_exp = next(e for e in events_export if e.get("type") == "done")
        self.assertEqual([t[0] for t in exec_calls], ["exam.list", "exam.export"])
        self.assertEqual(exec_calls[1][1]["examId"], "exam-99")
        # Verbatim model Content (preserving thought_signature) MUST precede FunctionResponse in round 2
        self.assertEqual(len(turn_seen_contents), 2)
        self.assertEqual(turn_seen_contents[1][-2].parts[0].thought_signature, sig_marker)
        self.assertEqual(turn_seen_contents[1][-1].parts[0].function_response.name, "exam.list")
        self.assertTrue(any(a.get("type") == "export_docx" for a in done_exp["actions"]))

        # 2) __planner_refuse__ blocks internal data-testid leaks and unsupported Gmail integration cleanly with actions=[]
        def _fake_refuse(generator, sys_inst, contents, tools, tool_mode=None, token_tally=None, **kwargs):
            fc_ref = types.Part.from_function_call(
                name="__planner_refuse__",
                args={
                    "reason": "UNSUPPORTED_CAPABILITY",
                    "user_message": "Dạ hiện tại hệ thống chưa hỗ trợ gửi trực tiếp qua Gmail cá nhân ạ.",
                },
            )
            return SimpleNamespace(
                candidates=[SimpleNamespace(content=types.Content(role="model", parts=[fc_ref]))],
                usage_metadata=SimpleNamespace(prompt_token_count=90, candidates_token_count=20),
            )

        events_ref = []
        with (
            mock.patch("src.quanta_v3.orchestrator.get_flow_session_store", return_value=store),
            mock.patch("src.quanta_v3.orchestrator.route_intent", return_value={"domains": ["review_bank_export"], "route_mode": "semantic_e5"}),
            mock.patch("src.quanta_v3.orchestrator.classify_execution_mode", return_value={"mode": "action_command", "source": "onnx_e5"}),
            mock.patch("src.quanta_v3.orchestrator.build_unified_state_snapshot", new=mock.AsyncMock(return_value={"currentScreen": "bank", "quotaSummary": {"exhausted": False}})),
            mock.patch("src.quanta_v3.orchestrator.retrieve_episodic_examples", new=mock.AsyncMock(return_value=[])),
            mock.patch("src.quanta_v3.orchestrator._generate_step_with_fallback", side_effect=_fake_refuse),
        ):
            async for ev in run_quanta_v3_stream(fake_gen, "Gửi trực tiếp đề thi qua Gmail cá nhân teacher@gmail.com", history=[], context={"currentScreen": "bank", "userId": "u-2b"}):
                events_ref.append(ev)

        done_ref = next(e for e in events_ref if e.get("type") == "done")
        self.assertEqual(done_ref["routing"]["v3Path"], "policy_refuse")
        self.assertEqual(done_ref["actions"], [])
        self.assertIn("chưa hỗ trợ", done_ref["reply"].lower())

        # Line count guard on planner_tool_calling.py (< 400 lines)
        ptc_lines = len((Path(__file__).resolve().parents[2] / "services" / "ai-service" / "src" / "quanta_v3" / "planner_tool_calling.py").read_text(encoding="utf-8").splitlines())
        self.assertLess(ptc_lines, 400)


class TestQuantaV3Dot3SchemaScopingAndNegativeContracts(unittest.IsolatedAsyncioTestCase):
    """Khóa cứng UI Scoping, Schema/Prompt Contracts, Leak Sanitizer và Negative Cross-Domain."""

    async def test_ui_candidate_scoping_and_off_screen_not_visible_guards(self):
        from src.quanta_v3.executors.support_exec import exec_ui_open_view
        from src.quanta_v3.ui_whitelist import build_planner_ui_candidates

        # 1. Ở màn review với attach menu chưa mở & diagram modal chưa mở: không rò diagram-* hay nút màn generate/forum
        cands_closed = build_planner_ui_candidates(
            "vẽ hình minh họa và sinh đề",
            current_screen="review",
            visible_test_ids=["review-main-workspace", "review-editor-attach-toggle-btn"],
            limit=12,
        )
        self.assertIsInstance(cands_closed, str)
        self.assertNotIn("diagram-apply-btn", cands_closed)
        self.assertNotIn("diagram-tab-drawio-btn", cands_closed)
        self.assertNotIn("generate-exam-start-btn", cands_closed)
        self.assertNotIn("forum-filter-file-btn", cands_closed)

        # 2. Click nút trong diagram.modal / review.attach_menu khi đang đóng -> UI_ELEMENT_NOT_VISIBLE
        ctx_review_closed = {
            "userId": "u-lec-1",
            "userEmail": "lec@uth.edu.vn",
            "userRole": "lecturer",
            "currentScreen": "review",
            "visibleTestIds": ["review-main-workspace"],
        }
        r_diag = await exec_ui_open_view(
            {"actionType": "click", "targetName": "diagram-apply-btn"},
            ctx_review_closed,
            "áp dụng hình vẽ",
        )
        self.assertFalse(r_diag["ok"])
        self.assertEqual(r_diag["error"], "UI_ELEMENT_NOT_VISIBLE")

        r_studio = await exec_ui_open_view(
            {"actionType": "click", "targetName": "review-editor-diagram-studio-btn"},
            ctx_review_closed,
            "mở studio vẽ",
        )
        self.assertFalse(r_studio["ok"])
        self.assertEqual(r_studio["error"], "UI_ELEMENT_NOT_VISIBLE")

        # 3. Click nút ở màn hình khác (`generate`) khi đang ở `review` -> UI_ELEMENT_OFF_SCREEN
        r_off = await exec_ui_open_view(
            {"actionType": "click", "targetName": "generate-exam-start-btn"},
            ctx_review_closed,
            "bắt đầu sinh đề",
        )
        self.assertFalse(r_off["ok"])
        self.assertEqual(r_off["error"], "UI_ELEMENT_OFF_SCREEN")

    def test_sanitize_ui_leaks_and_narrator_error_code_mapping(self):
        from src.quanta_v3.phase3_narrator import _sanitize_user_facing_error
        from src.quanta_v3.ui_whitelist import INTERNAL_ERR_CODE_VI_MAP, sanitize_ui_leaks

        dirty = (
            "Lỗi khi thao tác `sgrp-1001`, `qg-202`, `tb-089`, `post-77`, "
            "`avatar_url` = `$IMAGE_0$`, `staff_id`, `join_code`."
        )
        cleaned = sanitize_ui_leaks(dirty)
        for forbidden in ("sgrp-1001", "qg-202", "tb-089", "post-77", "avatar_url", "$IMAGE_0$", "staff_id", "join_code"):
            self.assertNotIn(forbidden, cleaned)

        for code in (
            "UI_ELEMENT_OFF_SCREEN",
            "UI_ELEMENT_NOT_VISIBLE",
            "USE_STUDY_GROUP_TOOL_FOR_SGRP",
            "USE_QGROUP_TOOL_FOR_QG",
            "AMBIGUOUS_FRIEND_REQUEST",
            "NO_PENDING_FRIEND_REQUEST",
            "INVALID_AVATAR_URL",
            "AVATAR_PERSISTENCE_FAILED",
            "AMBIGUOUS_LECTURER",
            "LECTURER_NOT_FOUND",
            "STUDY_GROUP_STAFF_REQUIRED",
            "CANNOT_INVITE_STUDENT_AS_LECTURER",
            "QUESTION_COUNT_MISMATCH",
            "INVALID_BLOOM_RATIO",
        ):
            self.assertIn(code, INTERNAL_ERR_CODE_VI_MAP)
            msg = _sanitize_user_facing_error(code)
            self.assertNotIn(code, msg)
            self.assertGreater(len(msg), 10)

    def test_schema_and_planner_prompt_contract_guards(self):
        from src.quanta_v3.planner_tool_calling import append_tool_calling_addendum
        from src.quanta_v3.tools_catalog import V3_TOOLS, build_planner_tool_rules

        acc_desc = V3_TOOLS["account.manage"]["description"]
        acc_avt_desc = V3_TOOLS["account.manage"]["schema"].properties["avatar_url"].description
        self.assertIn("sidebar-logout-btn", acc_desc)
        self.assertIn("revoke_sessions", acc_desc)
        self.assertIn("$IMAGE_0$", acc_avt_desc)

        sg_desc = V3_TOOLS["studyGroup.manage"]["description"]
        sg_props = V3_TOOLS["studyGroup.manage"]["schema"].properties
        sg_join_desc = sg_props["joinCode"].description
        self.assertIn("invite_lecturer", sg_desc)
        self.assertIn("duyệt SV", sg_desc)
        self.assertIn("KHÔNG SV", sg_desc)
        self.assertIn("join_group", sg_props["action"].enum)
        self.assertTrue(bool(sg_join_desc.strip()))

        rules = "\n".join(
            build_planner_tool_rules(
                ["account.manage", "studyGroup.manage", "qgroup.group", "ui.openView"],
                [],
                "đăng xuất tài khoản này",
            )
        )
        self.assertIn("sidebar-logout-btn", rules)
        self.assertIn("invite_lecturer", rules)

        addendum = append_tool_calling_addendum("BASE_SYS")
        self.assertIn("sidebar-logout-btn", addendum)
        self.assertIn("sgrp-", addendum)
        self.assertIn("$IMAGE_n$", addendum)

    async def test_cross_domain_and_negative_executor_guards(self):
        from src.quanta_v3.executors import account_exec, exam_exec, social_exec, study_group_exec

        lec_ctx = {"userId": "u-lec-1", "userEmail": "lec@uth.edu.vn", "userRole": "lecturer"}

        # 1. qgroup.group rejects sgrp-* cleanly
        r_qg_sgrp = await social_exec.exec_qgroup_group(
            {"operation": "disband_group", "groupId": "sgrp-42"},
            lec_ctx,
            "xóa nhóm sgrp-42",
        )
        self.assertFalse(r_qg_sgrp["ok"])
        self.assertEqual(r_qg_sgrp["error"], "USE_STUDY_GROUP_TOOL_FOR_SGRP")

        # 2. studyGroup.manage & studyGroup.list reject qg-* / dm-* cleanly
        r_sg_qg = await study_group_exec.exec_study_group_manage(
            {"action": "delete_group", "groupId": "qg-owned"},
            lec_ctx,
            "xóa nhóm qg-owned",
        )
        self.assertFalse(r_sg_qg["ok"])
        self.assertEqual(r_sg_qg["error"], "USE_QGROUP_TOOL_FOR_QG")

        r_sg_list_dm = await study_group_exec.exec_study_group_list(
            {"scope": "members", "groupId": "dm-friend1"},
            lec_ctx,
            "xem thành viên dm-friend1",
        )
        self.assertFalse(r_sg_list_dm["ok"])
        self.assertEqual(r_sg_list_dm["error"], "USE_QGROUP_TOOL_FOR_QG")

        # 3. studyGroup.manage(invite_lecturer) rejects student user & non-staff caller
        stu_ctx = {"userId": "u-stu-1", "userEmail": "sv1@uth.edu.vn", "userRole": "student"}
        with mock.patch.object(study_group_exec, "_resolve_actor", new=mock.AsyncMock(return_value=({}, "u-stu-1", "sv1@uth.edu.vn", "student", {}, "SV"))):
            r_non_staff = await study_group_exec.exec_study_group_manage(
                {"action": "invite_lecturer", "groupId": "sgrp-1", "lecturerEmail": "gv2@uth.edu.vn"},
                stu_ctx,
                "mời giảng viên",
            )
            self.assertFalse(r_non_staff["ok"])
            self.assertEqual(r_non_staff["error"], "STUDY_GROUP_STAFF_REQUIRED")

        with mock.patch.object(
            study_group_exec,
            "search_lecturers_async",
            new=mock.AsyncMock(return_value=[{"email": "sv2@uth.edu.vn", "fullName": "Nguyễn Sinh Viên", "role": "student"}]),
        ):
            r_inv_stu = await study_group_exec.exec_study_group_manage(
                {"action": "invite_lecturer", "groupId": "sgrp-1", "lecturerName": "Nguyễn Sinh Viên"},
                lec_ctx,
                "mời Nguyễn Sinh Viên",
            )
            self.assertFalse(r_inv_stu["ok"])
            self.assertEqual(r_inv_stu["error"], "CANNOT_INVITE_STUDENT_AS_LECTURER")

        # 4. account.manage rejects literal $IMAGE_0$ without attachment & resolves with real attachment
        r_bad_avt = await account_exec.exec_account_manage(
            {"action": "update_profile", "avatar_url": "$IMAGE_0$"},
            lec_ctx,
            "đổi avatar",
        )
        self.assertFalse(r_bad_avt["ok"])
        self.assertEqual(r_bad_avt["error"], "INVALID_AVATAR_URL")

        ctx_with_img = {
            **lec_ctx,
            "_chatAttachments": [{"type": "image", "name": "avatar.png", "url": "/api/v1/ai/chat/uploads/real_avt.png"}],
        }
        with mock.patch.object(
            account_exec,
            "http_json_with_status",
            new=mock.AsyncMock(return_value={"ok": True, "data": {"id": "u-lec-1", "avatar_url": "/api/v1/ai/chat/uploads/real_avt.png"}}),
        ):
            r_ok_avt = await account_exec.exec_account_manage(
                {"action": "update_profile", "avatar_url": "$IMAGE_0$"},
                ctx_with_img,
                "đổi avatar bằng ảnh này",
            )
            self.assertTrue(r_ok_avt["ok"], r_ok_avt)
            self.assertEqual(r_ok_avt["v3_command"]["params"]["avatar_url"], "/api/v1/ai/chat/uploads/real_avt.png")

        # 5. exam.generate mixed 3 types: mismatch rejected & balanced mixed accepted
        r_mix_bad = await exam_exec.exec_exam_generate(
            {"bookId": "tb-089", "bookName": "Giải tích", "questionCount": 10, "mcqCount": 4, "essayCount": 2, "matchingCount": 2},
            lec_ctx,
            "tạo 10 câu gồm 4 trắc nghiệm 2 tự luận 2 nối cột",
        )
        self.assertFalse(r_mix_bad["ok"])
        self.assertEqual(r_mix_bad["error"], "QUESTION_COUNT_MISMATCH")

        with mock.patch.object(
            exam_exec,
            "_verify_accessible_book_async",
            new=mock.AsyncMock(return_value={"ok": True, "bookId": "tb-089", "bookName": "Giải tích 1"}),
        ):
            r_mix_ok = await exam_exec.exec_exam_generate(
                {
                    "bookId": "tb-089",
                    "bookName": "Giải tích 1",
                    "questionCount": 8,
                    "mcqCount": 4,
                    "essayCount": 2,
                    "matchingCount": 2,
                    "know": 25,
                    "understand": 25,
                    "apply": 25,
                    "analyze": 25,
                },
                lec_ctx,
                "tạo 8 câu gồm 4 trắc nghiệm 2 tự luận 2 nối cột",
            )
            self.assertTrue(r_mix_ok["ok"], r_mix_ok)
            gen_params = r_mix_ok["v3_command"]["params"]
            self.assertEqual(gen_params["mcqCount"], 4)
            self.assertEqual(gen_params["essayCount"], 2)
            self.assertEqual(gen_params["matchingCount"], 2)
            self.assertEqual(gen_params["bloomRatio"], {"know": 25, "understand": 25, "apply": 25, "analyze": 25})


if __name__ == "__main__":
    unittest.main()
