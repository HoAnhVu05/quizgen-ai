import importlib.util
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
AI_SERVICE_ROOT = REPO_ROOT / "services" / "ai-service"
RAG_SYS_PATH = REPO_ROOT / "services" / "rag-service" / "src" / "system_knowledge.py"

for p in (str(REPO_ROOT), str(AI_SERVICE_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from src import copilot_system_rag as sys_rag  # noqa: E402
from src.copilot_system_rag import (  # noqa: E402
    expand_ui_search_tokens,
    format_current_user_identity_line,
    format_system_knowledge_prefetch,
    query_system_knowledge_sync,
    should_prefetch_system_knowledge,
    validate_low_level_ui_target,
)
from src.quanta_v3 import ui_whitelist  # noqa: E402
from src.quanta_v3.ui_whitelist import (  # noqa: E402
    lookup_ui_addresses,
    validate_virtual_hands_call,
)


def _load_rag_system_knowledge():
    spec = importlib.util.spec_from_file_location("rag_system_knowledge", str(RAG_SYS_PATH))
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


class TestQuantaSystemRagAndClosedWorld(unittest.TestCase):
    def test_zone_passports_capture_profile_modal_truthfully(self):
        rag_sys = _load_rag_system_knowledge()
        ui_map = REPO_ROOT / "src" / "config" / "quantaUIAddressMap.json"
        passports = rag_sys.build_zone_passports(ui_map)
        self.assertGreater(len(passports), 50)

        profile_chunks = [c for c in passports if c["metadata"].get("zone") == "profile.modal"]
        self.assertTrue(profile_chunks)
        combined_text = "\n".join(c["text"] for c in profile_chunks)
        self.assertIn("profile-avatar-upload-btn", combined_text)
        self.assertIn("profile-tab-security-btn", combined_text)
        self.assertIn("profile-revoke-sessions-btn", combined_text)
        # Đợt C1: modal hồ sơ đã có mục Đổi mật khẩu (aiCallable=false để người dùng tự nhập an toàn)
        self.assertIn("profile-security-change-password-btn", combined_text.lower())

    def test_build_docs_chunks_reads_docs_and_skips_raw_qa_csv(self):
        rag_sys = _load_rag_system_knowledge()
        chunks = rag_sys.build_docs_chunks(REPO_ROOT / "docs", REPO_ROOT / "README.md")
        self.assertGreater(len(chunks), 20)
        sources = {c["metadata"]["source_file"] for c in chunks}
        self.assertIn("README.md", sources)
        self.assertFalse(any("01_Checklist_GiangVien" in s for s in sources))

    def test_synonym_expansion_finds_voice_record_button(self):
        tokens = expand_ui_search_tokens("bật nút mic thu âm")
        self.assertIn("ghi", tokens)
        self.assertIn("voice", tokens)
        res = lookup_ui_addresses("mic thu âm", screen="qgroup", limit=10)
        ids = [e["id"] for e in res["elements"]]
        self.assertIn("qgroup-composer-record-btn", ids)

    def test_validator_blocks_zone_name_and_hallucinated_ui_id(self):
        ctx = {"userEmail": "gv@uth.edu.vn", "userRole": "lecturer", "uiSnapshot": {"global": {"featureFlags": {}}}}

        zone_err = validate_virtual_hands_call(
            action_type="click",
            target_name="profile.modal",
            payload={},
            user_message="bấm đổi mật khẩu",
            ctx=ctx,
            target_screen="dashboard",
        )
        self.assertIsNotNone(zone_err)
        self.assertEqual(zone_err["error"], "INVALID_UI_TARGET_IS_ZONE")
        self.assertTrue(len(zone_err["zoneElements"]) > 0)

        fake_err = validate_virtual_hands_call(
            action_type="click",
            target_name="profile-change-password-btn",
            payload={},
            user_message="đổi mật khẩu",
            ctx=ctx,
            target_screen="dashboard",
        )
        self.assertIsNotNone(fake_err)
        self.assertEqual(fake_err["error"], "UI_ELEMENT_NOT_FOUND")

        ok_res = validate_virtual_hands_call(
            action_type="click",
            target_name="profile-avatar-upload-btn",
            payload={},
            user_message="bấm tải ảnh lên",
            ctx=ctx,
            target_screen="dashboard",
        )
        self.assertIsNone(ok_res)

    def test_prefetch_gating_and_local_fallback_system_rag(self):
        self.assertFalse(should_prefetch_system_knowledge("hi"))
        self.assertTrue(should_prefetch_system_knowledge("Làm sao đổi mật khẩu trong hồ sơ?"))

        with mock.patch.dict(os.environ, {"RAG_SERVICE_URL": "http://127.0.0.1:59999"}):
            res = query_system_knowledge_sync("hồ sơ bảo mật đăng xuất thiết bị", top_k=4, screen="dashboard", timeout_sec=0.2)
            self.assertEqual(res["source"], "local_fallback")
            self.assertGreater(len(res["contexts"]), 0)
            block = format_system_knowledge_prefetch("Hồ sơ có nút đổi mật khẩu không?", screen="dashboard", limit=3)
            self.assertIn("TRI THỨC HỆ THỐNG", block)

    def test_identity_line_pins_verified_email(self):
        line = format_current_user_identity_line(
            {"verifiedUserEmail": "avanimechannel@gmail.com", "userEmail": "fallback@example.com"},
            "ThS. Anh Vũ",
            "Bước 1: Kho Giáo Trình",
            "upload",
        )
        self.assertIn("avanimechannel@gmail.com", line)
        self.assertIn("ThS. Anh Vũ", line)
        self.assertNotIn("mr.av1222805@gmail.com", line)

    def test_build_element_chunks_and_fingerprint_include_model(self):
        rag_sys = _load_rag_system_knowledge()
        ui_map = REPO_ROOT / "src" / "config" / "quantaUIAddressMap.json"
        chunks = rag_sys.build_element_chunks(ui_map)
        self.assertGreater(len(chunks), 1200)
        sample = next((c for c in chunks if c["id"] == "elem::qgroup-composer-record-btn"), None)
        self.assertIsNotNone(sample)
        assert sample is not None
        self.assertEqual(sample["metadata"]["doc_type"], "ui_element")
        self.assertEqual(sample["metadata"]["screen"], "qgroup")
        self.assertEqual(sample["metadata"]["element_id"], "qgroup-composer-record-btn")
        self.assertFalse(any(c["metadata"]["zone"].startswith("copilot.") for c in chunks))

        fp_a = rag_sys.compute_sources_fingerprint({"ui_map": ui_map}, embedding_model="all-MiniLM-L6-v2")
        fp_b = rag_sys.compute_sources_fingerprint({"ui_map": ui_map}, embedding_model="intfloat/multilingual-e5-small-onnx-int8")
        self.assertNotEqual(fp_a, fp_b)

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
        with mock.patch("src.quanta_v3.ui_whitelist.query_system_knowledge_sync", return_value=fake_rag_hit):
            res = lookup_ui_addresses("đổi hình chân dung cá nhân của tôi", limit=5)
        self.assertEqual(res["searchMode"], "hybrid_e5_keyword")
        self.assertEqual(res["elements"][0]["id"], "profile-avatar-upload-btn")

    def test_qti_maintenance_and_ui_target_guards(self):
        with mock.patch.object(
            ui_whitelist,
            "_get_system_feature_flags",
            return_value={"qti_export_enabled": False, "qgroup_enabled": True, "payments_enabled": True},
        ):
            qti_err = validate_virtual_hands_call(
                action_type="export_qti_2_1",
                target_name="",
                payload={},
                user_message="xuất gói QTI 2.1",
                ctx={},
            )
        self.assertIsNotNone(qti_err)
        self.assertEqual(qti_err["error"], "MODULE_IN_MAINTENANCE")
        self.assertEqual(qti_err["module"], "qti_export")

        amap = {
            "zones": {"dummy.modal": {"screen": "bank"}},
            "elements": {"dummy-modal-btn": {"zone": "dummy.modal", "label": "Nút trong modal"}},
        }
        sel_err = validate_low_level_ui_target(
            action_type="select_item",
            target_name="Bước 4: Đóng gói & Xuất Đề thi",
            payload={},
            amap=amap,
            lookup_fn=lambda **k: {"elements": []},
        )
        self.assertIsNotNone(sel_err)
        self.assertEqual(sel_err["error"], "INVALID_SELECT_ITEM_TARGET")

        modal_err = validate_low_level_ui_target(
            action_type="click",
            target_name="dummy-modal-btn",
            payload={},
            amap=amap,
            lookup_fn=lambda **k: {"elements": []},
        )
        self.assertIsNotNone(modal_err)
        self.assertEqual(modal_err["error"], "MODAL_NOT_DIRECTLY_CLICKABLE")


if __name__ == "__main__":
    unittest.main()
