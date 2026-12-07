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

from src.copilot_context_broker import (  # noqa: E402
    lookup_ui_addresses,
    validate_virtual_hands_call,
)
from src.copilot_system_rag import (  # noqa: E402
    expand_ui_search_tokens,
    format_current_user_identity_line,
    format_system_knowledge_prefetch,
    query_system_knowledge_sync,
    should_prefetch_system_knowledge,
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
        # Closed-World: modal hồ sơ không có nút đổi mật khẩu
        self.assertNotIn("change-password", combined_text.lower())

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


if __name__ == "__main__":
    unittest.main()
