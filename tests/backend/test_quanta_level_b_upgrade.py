import importlib.util
import sys
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
AI_SERVICE_ROOT = REPO_ROOT / "services" / "ai-service"
RAG_SYS_PATH = REPO_ROOT / "services" / "rag-service" / "src" / "system_knowledge.py"
UI_MAP_PATH = REPO_ROOT / "src" / "config" / "quantaUIAddressMap.json"

for p in (str(REPO_ROOT), str(AI_SERVICE_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)


def _has_pkg(mod_name: str) -> bool:
    try:
        return importlib.util.find_spec(mod_name) is not None
    except Exception:
        return False


def _stub_minimal_optional_deps() -> None:
    if not _has_pkg("google.generativeai"):
        protos_ns = SimpleNamespace(
            Type=SimpleNamespace(STRING="STRING", INTEGER="INTEGER", BOOLEAN="BOOLEAN", OBJECT="OBJECT", ARRAY="ARRAY"),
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

from src import copilot_router  # noqa: E402
from src.copilot_agent import _build_agent_system_instruction  # noqa: E402
from src.copilot_context_broker import (  # noqa: E402
    build_proactive_ui_context,
    lookup_ui_addresses,
    validate_virtual_hands_call,
)
from src.copilot_tools import get_copilot_tool_declarations  # noqa: E402


def _load_rag_system_knowledge():
    spec = importlib.util.spec_from_file_location("rag_system_knowledge_lvlb", str(RAG_SYS_PATH))
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


class TestQuantaLevelBArchitecture(unittest.TestCase):
    def tearDown(self):
        copilot_router.set_local_embed_fn(None)

    def test_build_element_chunks_and_fingerprint_include_model(self):
        rag_sys = _load_rag_system_knowledge()
        chunks = rag_sys.build_element_chunks(UI_MAP_PATH)
        self.assertGreater(len(chunks), 1200)
        sample = next((c for c in chunks if c["id"] == "elem::qgroup-composer-record-btn"), None)
        self.assertIsNotNone(sample)
        assert sample is not None
        self.assertEqual(sample["metadata"]["doc_type"], "ui_element")
        self.assertEqual(sample["metadata"]["screen"], "qgroup")
        self.assertEqual(sample["metadata"]["element_id"], "qgroup-composer-record-btn")
        self.assertFalse(any(c["metadata"]["zone"].startswith("copilot.") for c in chunks))

        fp_a = rag_sys.compute_sources_fingerprint({"ui_map": UI_MAP_PATH}, embedding_model="all-MiniLM-L6-v2")
        fp_b = rag_sys.compute_sources_fingerprint({"ui_map": UI_MAP_PATH}, embedding_model="intfloat/multilingual-e5-small-onnx-int8")
        self.assertNotEqual(fp_a, fp_b)

    def test_tool_declarations_pruning_and_default_full_set(self):
        import src.copilot_tools as ct

        real_tool = get_copilot_tool_declarations()
        if isinstance(real_tool, mock.MagicMock):
            protos_ns = SimpleNamespace(
                Type=SimpleNamespace(STRING="STRING", INTEGER="INTEGER", BOOLEAN="BOOLEAN", OBJECT="OBJECT", ARRAY="ARRAY"),
                Schema=lambda **kw: SimpleNamespace(**kw),
                FunctionDeclaration=lambda **kw: SimpleNamespace(**kw),
                Tool=lambda **kw: SimpleNamespace(**kw),
            )
            with (
                mock.patch.object(ct, "FuncDecl", protos_ns.FunctionDeclaration),
                mock.patch.object(ct, "Schema", protos_ns.Schema),
                mock.patch.object(ct, "T", protos_ns.Type),
                mock.patch.object(ct.genai, "protos", protos_ns),
            ):
                full_tool = get_copilot_tool_declarations()
                pruned = get_copilot_tool_declarations(["list_documents", "execute_virtual_hands"])
        else:
            full_tool = real_tool
            pruned = get_copilot_tool_declarations(["list_documents", "execute_virtual_hands"])

        full_names = [fd.name for fd in full_tool.function_declarations]
        self.assertEqual(len(full_names), 30)
        pruned_names = [fd.name for fd in pruned.function_declarations]
        self.assertEqual(pruned_names, ["list_documents", "execute_virtual_hands"])

    def test_balanced_router_semantic_and_safe_fallback(self):
        # Deterministic orthogonal semantic vectors per domain for offline unit testing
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
        self.assertIn("get_user_plan_and_quota", r_billing["allowed_tools"])
        self.assertIn("execute_virtual_hands", r_billing["allowed_tools"])

        # Short follow-up inherits context from previous turn
        r_followup = copilot_router.route_intent(
            "ừ đúng rồi gửi đi",
            current_screen="qgroup",
            history=[{"role": "user", "content": "Nhắn tin cho Cường hôm nay nghỉ nhé"}],
        )
        self.assertIn("qgroup_forum", r_followup["domains"])

        # Incident recovery forces safe fallback_all
        r_inc = copilot_router.route_intent("[QUANTA_INCIDENT_RECOVERY] bước 2 bị kẹt", current_screen="generate")
        self.assertEqual(r_inc["route_mode"], "fallback_all")
        self.assertIsNone(r_inc["allowed_tools"])

        # Ambiguous query offline (no keywords) -> fallback_all
        copilot_router.set_local_embed_fn(None)
        with mock.patch.object(copilot_router, "_get_domain_centroids", return_value=None):
            r_amb = copilot_router.route_intent("Giúp mình việc này chút nhé", current_screen="dashboard")
            self.assertEqual(r_amb["route_mode"], "fallback_all")
            self.assertIsNone(r_amb["allowed_tools"])

    def test_modular_system_prompt_is_compact(self):
        full_prompt = _build_agent_system_instruction(
            ctx={"currentScreen": "dashboard", "userName": "Giảng viên", "userRole": "lecturer"},
            user_message="Thống kê số liệu hệ thống?",
            route_info={"domains": ["billing_support"], "allowed_tools": None, "allowed_screens": ["support"]},
        )
        self.assertLess(len(full_prompt), 12000)
        self.assertNotIn("[KỸ NĂNG MIỀN: HỘI NHÓM Q-GROUP", full_prompt)
        self.assertIn("[KỸ NĂNG MIỀN: GÓI CƯỚC", full_prompt)

    def test_hybrid_lookup_ui_addresses_lifts_paraphrase_hits(self):
        fake_rag_hit = {
            "source": "rag_service",
            "contexts": [
                {
                    "chunkId": "elem::profile-avatar-upload-btn",
                    "docType": "ui_element",
                    "elementId": "profile-avatar-upload-btn",
                    "relevanceScore": 92.5,
                }
            ],
        }
        with mock.patch("src.copilot_context_broker.query_system_knowledge_sync", return_value=fake_rag_hit):
            res = lookup_ui_addresses("đổi hình chân dung cá nhân của tôi", limit=5)
        self.assertEqual(res["searchMode"], "hybrid_e5_keyword")
        self.assertEqual(res["elements"][0]["id"], "profile-avatar-upload-btn")

    def test_nearest_friend_qgroup_validation_resolves_cleanly(self):
        ctx = {
            "userEmail": "gv@uth.edu.vn",
            "userRole": "lecturer",
            "_recentQGroupFriend": {"id": "dm-999", "email": "cuong@uth.edu.vn", "name": "Nguyễn Cường"},
            "uiSnapshot": {"global": {"featureFlags": {"qgroup_enabled": True}}},
        }
        payload = {"targetName": "bạn bè gần nhất", "message": "Chào thầy ạ"}
        err = validate_virtual_hands_call(
            action_type="send_qgroup_message",
            target_name="bạn bè gần nhất",
            payload=payload,
            user_message="nhắn tin cho bạn bè gần nhất",
            ctx=ctx,
            target_screen="qgroup",
        )
        self.assertIsNone(err)
        self.assertEqual(payload.get("targetId"), "dm-999")
        self.assertEqual(payload.get("targetEmail"), "cuong@uth.edu.vn")


if __name__ == "__main__":
    unittest.main()
