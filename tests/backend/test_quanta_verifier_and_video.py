import asyncio
import importlib.util
import io
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

from fastapi import HTTPException, UploadFile

REPO_ROOT = Path(__file__).resolve().parents[2]
AI_SERVICE_ROOT = REPO_ROOT / "services" / "ai-service"
DOC_SERVICE_ROOT = REPO_ROOT / "services" / "document-service"

for p in (str(REPO_ROOT), str(AI_SERVICE_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

os.environ.setdefault("ENVIRONMENT", "development")

from src.copilot_agent import verify_and_sanitize_reply  # noqa: E402


def _load_doc_qgroups_module():
    prev_src_modules = {k: v for k, v in sys.modules.items() if k == "src" or k.startswith("src.")}
    for k in list(prev_src_modules.keys()):
        sys.modules.pop(k, None)
    sys.path.insert(0, str(DOC_SERVICE_ROOT))
    try:
        import importlib
        return importlib.import_module("src.routers.qgroups")
    finally:
        if sys.path and sys.path[0] == str(DOC_SERVICE_ROOT):
            sys.path.pop(0)
        for k in list(sys.modules.keys()):
            if k == "src" or k.startswith("src."):
                sys.modules.pop(k, None)
        sys.modules.update(prev_src_modules)


class TestQuantaVerifierAndQGroupUpload(unittest.TestCase):
    def test_verify_strips_internal_system_tags_and_dev_identifiers(self):
        raw = (
            "Dạ em đã mở Hộp thoại Hồ sơ cá nhân (`profile.modal`) và dùng `search_textbook_rag` "
            "cùng `patch_question` để kiểm tra `correctAnswerId` ạ.\n"
            "[Hệ thống đã phát 1 hành động: call_huddle(abc)]\n"
            "[Lưu ý hệ thống: Lượt trên có 0 lệnh Bàn tay ảo / action được thực thi]"
        )
        cleaned = verify_and_sanitize_reply(
            raw,
            [{"type": "virtual_hands", "data": {"actionType": "open_profile"}}],
            "mở hồ sơ đổi mật khẩu",
        )
        self.assertNotIn("profile.modal", cleaned)
        self.assertNotIn("search_textbook_rag", cleaned)
        self.assertNotIn("patch_question", cleaned)
        self.assertNotIn("correctAnswerId", cleaned)
        self.assertNotIn("[Hệ thống đã phát", cleaned)
        self.assertNotIn("[Lưu ý hệ thống", cleaned)

    def test_verify_prevents_record_voice_from_claiming_already_sent(self):
        cleaned = verify_and_sanitize_reply(
            "Dạ em đã chọn phòng Nhóm 2 và gửi bản ghi tin nhắn thoại lên khung chat thành công rồi ạ!",
            [{"type": "virtual_hands", "data": {"actionType": "record_voice"}}],
            "Gửi tin nhắn voice vào Nhóm 2",
        )
        self.assertIn("mở sẵn nút ghi âm", cleaned)

    def test_upload_qgroup_attachment_returns_413_over_25mb(self):
        qgroups_mod = _load_doc_qgroups_module()
        oversized = b"x" * (qgroups_mod.MAX_CHAT_ATTACHMENT_BYTES + 1024)
        fake_file = UploadFile(
            file=io.BytesIO(oversized),
            filename="huge_video.mp4",
            headers={"content-type": "video/mp4"},
        )

        async def _run():
            return await qgroups_mod.upload_qgroup_attachment(fake_file)

        with self.assertRaises(HTTPException) as ctx:
            asyncio.run(_run())
        self.assertEqual(ctx.exception.status_code, 413)

    def test_maybe_compress_video_skips_cleanly_when_ffmpeg_absent_or_small(self):
        qgroups_mod = _load_doc_qgroups_module()
        dummy_path = Path("dummy_small.mp4")

        async def _run_small():
            return await qgroups_mod._maybe_compress_video(
                dummy_path, "a_dummy.mp4", "clip.mp4", "video/mp4", 1024 * 1024
            )

        out_path, out_name, orig_name, ctype, sz = asyncio.run(_run_small())
        self.assertEqual(out_name, "a_dummy.mp4")
        self.assertEqual(sz, 1024 * 1024)

        with mock.patch.object(qgroups_mod.shutil, "which", return_value=None):
            async def _run_no_ffmpeg():
                return await qgroups_mod._maybe_compress_video(
                    dummy_path, "b_dummy.mp4", "clip.mp4", "video/mp4", 10 * 1024 * 1024
                )

            _, out_name2, _, _, sz2 = asyncio.run(_run_no_ffmpeg())
            self.assertEqual(out_name2, "b_dummy.mp4")
            self.assertEqual(sz2, 10 * 1024 * 1024)
