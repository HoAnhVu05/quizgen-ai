# -*- coding: utf-8 -*-
"""KT-5B backend regression tests: moderation evidence v2, visual ONNX ranking, SMTP env hygiene, coreInfra & AI models."""

from __future__ import annotations

import importlib
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
DOC_SVC_ROOT = REPO_ROOT / "services" / "document-service"
ADMIN_SVC_ROOT = REPO_ROOT / "services" / "admin-service"
PAYMENT_EMAIL_PATH = REPO_ROOT / "services" / "payment-service" / "src" / "email_sender.py"
COMPOSE_PATH = REPO_ROOT / "docker-compose.yml"


class TestKt5bSmtpAndCompose(unittest.TestCase):
    def test_email_sender_has_no_hardcoded_password(self):
        src = PAYMENT_EMAIL_PATH.read_text(encoding="utf-8")
        self.assertNotIn("jlorxxjxdvnynzbq", src)
        self.assertIn('os.getenv("SMTP_PASSWORD") or os.getenv("SMTP_PASS") or ""', src)
        self.assertIn('(os.getenv("SMTP_HOST") or "smtp.gmail.com").strip()', src)

    def test_docker_compose_passes_smtp_and_r2_envs(self):
        compose = COMPOSE_PATH.read_text(encoding="utf-8")
        for key in (
            "SMTP_HOST=${SMTP_HOST:-}",
            "SMTP_PORT=${SMTP_PORT:-587}",
            "SMTP_USER=${SMTP_USER:-}",
            "SMTP_PASS=${SMTP_PASS:-}",
            "SMTP_FROM_NAME=${SMTP_FROM_NAME:-QuizGen AI}",
            "R2_ACCOUNT_ID=${R2_ACCOUNT_ID:-}",
            "R2_BUCKET_NAME=${R2_BUCKET_NAME:-}",
            "R2_ACCESS_KEY_ID=${R2_ACCESS_KEY_ID:-}",
            "R2_SECRET_ACCESS_KEY=${R2_SECRET_ACCESS_KEY:-}",
        ):
            self.assertIn(key, compose, f"Missing {key} in docker-compose.yml")


class TestKt5bModerationEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._prev_path = list(sys.path)
        cls._prev_mods = {k: v for k, v in sys.modules.items() if k == "src" or k.startswith("src.")}
        for k in list(cls._prev_mods):
            sys.modules.pop(k, None)
        sys.path.insert(0, str(DOC_SVC_ROOT))
        cls.ev = importlib.import_module("src.moderation_evidence")
        cls.vis = importlib.import_module("src.moderation_evidence_visual")

    @classmethod
    def tearDownClass(cls):
        for k in list(sys.modules):
            if k == "src" or k.startswith("src."):
                sys.modules.pop(k, None)
        sys.modules.update(cls._prev_mods)
        sys.path[:] = cls._prev_path

    def test_split_reason_and_strike(self):
        raw = "Phát hiện nội dung nhạy cảm tại Ô #10. Cảnh báo mức độ cao (+3 điểm, tổng 24h: 3/10), vui lòng kiểm tra lại."
        summary, strike = self.ev.split_reason_and_strike(raw)
        self.assertIn("Ô #10", summary)
        self.assertNotIn("tổng 24h", summary)
        self.assertIn("+3 điểm", strike)
        self.assertIn("3/10", strike)

    def test_duplicate_hash_not_self_matched_for_normal_violation(self):
        class FakeQuery:
            def filter_by(self, **_kw):
                return self

            def first(self):
                return types.SimpleNamespace(filename="ML2.pdf", file_hash="abc123", reason="blocked")

        class FakeDb:
            def query(self, _model):
                return FakeQuery()

            def commit(self):
                pass

            def rollback(self):
                pass

        doc = types.SimpleNamespace(
            id="doc-ml2",
            name="ML2.pdf",
            file_hash="abc123",
            moderation_category="nsfw_explicit",
            moderation_reason="Phát hiện hình ảnh nhạy cảm ở Ô #8.",
            error_message="",
            moderation_confidence=92,
            total_pages=10,
            moderation_evidence_json='{"summary":"old","items":[{"type":"duplicate_hash","note":"Trùng mã băm"}]}',
        )
        res = self.ev.resolve_fallback_evidence(doc, phys_path=None, db=FakeDb())
        self.assertEqual(res.get("evidenceVersion"), 2)
        item_types = [it.get("type") for it in res.get("items", [])]
        self.assertNotIn("duplicate_hash", item_types)
        self.assertIn("visual_image", item_types)
        self.assertEqual(res["items"][0]["tileIndex"], 8)

    def test_duplicate_hash_matched_for_repeat_evasion(self):
        class FakeQuery:
            def filter_by(self, **_kw):
                return self

            def first(self):
                return types.SimpleNamespace(filename="banned.pdf", file_hash="deadbeef", reason="Tệp cấm gốc")

        class FakeDb:
            def query(self, _model):
                return FakeQuery()

            def commit(self):
                pass

            def rollback(self):
                pass

        doc = types.SimpleNamespace(
            id="doc-evade",
            name="copy.pdf",
            file_hash="deadbeef",
            moderation_category="repeat_evasion_similar",
            moderation_reason="Phát hiện tái tải trùng lặp SHA-256 tệp đã bị cấm trước đó.",
            error_message="",
            moderation_confidence=99,
            total_pages=5,
            moderation_evidence_json=None,
        )
        res = self.ev.resolve_fallback_evidence(doc, phys_path=None, db=FakeDb())
        self.assertEqual(res["items"][0]["type"], "duplicate_hash")
        self.assertEqual(res["items"][0]["matchedTerm"], "banned.pdf")

    def test_inline_preview_pages_empty_without_targets(self):
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as tf:
            tf.write("Trang 1 bia sach".encode("utf-8"))
            tmp_path = Path(tf.name)
        try:
            self.assertEqual(self.ev.extract_inline_preview_pages(tmp_path, "txt", []), [])
        finally:
            tmp_path.unlink(missing_ok=True)

    def test_visual_enrichment_uses_onnx_and_no_duplicate_cards(self):
        with tempfile.NamedTemporaryFile(suffix=".docx", delete=False) as tf:
            tf.write(b"fake")
            tmp_path = Path(tf.name)
        try:
            fake_items = [
                {"id": "img1", "origin": "media/image1.png", "jpeg_bytes": b"a", "skin_score": 0.9, "anime_scene_score": 0.8},
                {"id": "img2", "origin": "media/image2.png", "jpeg_bytes": b"b", "skin_score": 0.1, "anime_scene_score": 0.1},
            ]
            evidence = {
                "evidenceVersion": 2,
                "summary": "Vi phạm tại Ô #10",
                "items": [{"type": "visual_image", "page": None, "tileIndex": 10, "snippet": "Vi phạm tại Ô #10", "score": 88, "note": "Ô #10"}],
            }
            fake_guard = types.ModuleType("src.nsfw_guard")
            fake_guard._score_images_via_rag_onnx = lambda _items: ("nudenet_onnx", {"img1": 0.12, "img2": 0.93}, {})
            fake_vision = types.ModuleType("src.nsfw_guard_vision")
            fake_vision.bind_facade = lambda _m: None
            fake_vision.extract_all_unique_images = lambda **_kw: fake_items

            with mock.patch.dict(sys.modules, {"src.nsfw_guard": fake_guard, "src.nsfw_guard_vision": fake_vision}):
                with mock.patch.object(self.vis, "_encode_jpeg_bytes", return_value="BASE64OK"):
                    changed = self.vis.enrich_evidence_with_visual_thumbnails(evidence, tmp_path, "docx")

            self.assertTrue(changed)
            self.assertEqual(len(evidence["items"]), 1)  # No duplicate fallback cards!
            self.assertEqual(evidence["items"][0]["snippet"], "")
            self.assertEqual(evidence["items"][0]["score"], 93)  # img2 ranked first by ONNX score!

            # When ONNX unavailable -> honest note, no fabricated 88% score
            evidence_off = {
                "evidenceVersion": 2,
                "summary": "Vi phạm tại Ô #10",
                "items": [{"type": "visual_image", "page": None, "tileIndex": 10, "snippet": "Vi phạm tại Ô #10", "score": 88, "note": "Ô #10"}],
            }
            fake_guard._score_images_via_rag_onnx = lambda _items: ("unavailable", {}, {})
            with mock.patch.dict(sys.modules, {"src.nsfw_guard": fake_guard, "src.nsfw_guard_vision": fake_vision}):
                with mock.patch.object(self.vis, "_encode_jpeg_bytes", return_value="BASE64OK"):
                    self.vis.enrich_evidence_with_visual_thumbnails(evidence_off, tmp_path, "docx")

            self.assertIsNone(evidence_off["items"][0]["score"])
            self.assertIn("cần mở tệp gốc", evidence_off["items"][0]["note"])
        finally:
            tmp_path.unlink(missing_ok=True)

    def test_cell_number_parsing_paper_heuristic_and_poisoned_cache(self):
        import io
        from PIL import Image
        src_pkg = sys.modules.get("src")
        prev_guard = sys.modules.get("src.nsfw_guard")
        prev_vision = sys.modules.get("src.nsfw_guard_vision")
        prev_attr_g = getattr(src_pkg, "nsfw_guard", None) if src_pkg else None
        prev_attr_v = getattr(src_pkg, "nsfw_guard_vision", None) if src_pkg else None
        try:
            guard = importlib.import_module("src.nsfw_guard")
            vision = importlib.import_module("src.nsfw_guard_vision")
            vision.bind_facade(guard)

            # 1. Parse "#10", "Ô #10", and empty cells with reason fallback
            self.assertEqual(guard._parse_cell_numbers(["#10"]), [10])
            self.assertEqual(guard._parse_cell_numbers(["Ô #10", "tile 4"]), [10, 4])
            self.assertEqual(guard._parse_cell_numbers([], "Ô #10 chứa hình ảnh nhạy cảm"), [10])
            self.assertEqual(self.ev._parse_page_number("#10"), 10)

            # 2. _build_violating_thumbs does NOT dump 4 unrelated images on unparseable cells
            items = [{"id": f"img_{i}", "jpeg_bytes": b"", "origin": f"page_{i}_xref_{i}"} for i in range(1, 12)]
            scores = {it["id"]: 0.5 for it in items}
            picked_10 = guard._build_violating_thumbs(items, scores, ["#10"])
            self.assertEqual(len(picked_10), 1)
            self.assertEqual(picked_10[0]["tileIndex"], 10)
            self.assertEqual(picked_10[0]["page"], 10)
            picked_fallback = guard._build_violating_thumbs(items, scores, [], "")
            self.assertEqual(len(picked_fallback), 1)
            self.assertEqual(picked_fallback[0]["tileIndex"], 1)

            # 3. Warm indoor-lit notebook paper must NOT score 0.88 as anime skin
            paper_img = Image.new("RGB", (64, 64), (242, 232, 206))
            buf = io.BytesIO()
            paper_img.save(buf, format="PNG")
            skin_sc, anime_sc = vision._compute_visual_skin_and_scene_scores(buf.getvalue())
            self.assertLess(skin_sc, 0.35)
            self.assertLess(anime_sc, 0.35)

            # 4. Poisoned cache (reason mentions Ô #10, visual items all have tileIndex=None) is invalidated
            poisoned = {
                "evidenceVersion": 2,
                "summary": "Ô #10 chứa hình ảnh nhạy cảm",
                "items": [{"type": "visual_image", "page": None, "tileIndex": None, "score": 88, "note": "Ảnh nhúng"}],
            }
            self.assertFalse(self.ev._is_cached_evidence_valid(poisoned, "Ô #10 chứa hình ảnh nhạy cảm", "nsfw_explicit"))
            valid = {
                "evidenceVersion": 2,
                "summary": "Ô #10 chứa hình ảnh nhạy cảm",
                "items": [{"type": "visual_image", "page": None, "tileIndex": 10, "score": 74, "note": "Ô #10"}],
            }
            self.assertTrue(self.ev._is_cached_evidence_valid(valid, "Ô #10 chứa hình ảnh nhạy cảm", "nsfw_explicit"))
        finally:
            if prev_guard is None:
                sys.modules.pop("src.nsfw_guard", None)
                if src_pkg and hasattr(src_pkg, "nsfw_guard"):
                    delattr(src_pkg, "nsfw_guard")
            else:
                sys.modules["src.nsfw_guard"] = prev_guard
                if src_pkg and prev_attr_g is not None:
                    setattr(src_pkg, "nsfw_guard", prev_attr_g)
            if prev_vision is None:
                sys.modules.pop("src.nsfw_guard_vision", None)
                if src_pkg and hasattr(src_pkg, "nsfw_guard_vision"):
                    delattr(src_pkg, "nsfw_guard_vision")
            else:
                sys.modules["src.nsfw_guard_vision"] = prev_vision
                if src_pkg and prev_attr_v is not None:
                    setattr(src_pkg, "nsfw_guard_vision", prev_attr_v)


class TestKt5bAdminCoreInfraAndModels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._prev_path = list(sys.path)
        cls._prev_mods = {k: v for k, v in sys.modules.items() if k == "src" or k.startswith("src.")}
        for k in list(cls._prev_mods):
            sys.modules.pop(k, None)
        sys.path.insert(0, str(ADMIN_SVC_ROOT))
        cls.vm = importlib.import_module("src.vm_metrics")
        cls.sys_cfg = importlib.import_module("src.routers.system_config")
        cls.shared = importlib.import_module("src.shared")

    @classmethod
    def tearDownClass(cls):
        for k in list(sys.modules):
            if k == "src" or k.startswith("src."):
                sys.modules.pop(k, None)
        sys.modules.update(cls._prev_mods)
        sys.path[:] = cls._prev_path

    def test_allowed_ai_models_match_real_gemini_list(self):
        expected = {
            "gemini-3-flash-preview",
            "gemini-2.5-flash",
            "gemini-2.5-pro",
            "gemini-3.1-flash-lite-preview",
        }
        self.assertEqual(self.sys_cfg.ALLOWED_AI_MODELS, expected)
        self.assertNotIn("claude-3-5-sonnet", self.sys_cfg.ALLOWED_AI_MODELS)
        self.assertNotIn("local-ollama", self.sys_cfg.ALLOWED_AI_MODELS)

    def test_services_config_uses_real_rag_tech_label(self):
        rag_svc = next(s for s in self.shared.SERVICES_CONFIG if s["port"] == 8003)
        self.assertIn("E5 Đa ngữ INT8", rag_svc["technology"])
        self.assertNotIn("ChromaDB", rag_svc["technology"])
        self.assertNotIn("MiniLM", rag_svc["technology"])

    def test_r2_storage_check_hides_secrets(self):
        with mock.patch.dict(os.environ, {
            "R2_ACCOUNT_ID": "acct-123",
            "R2_ACCESS_KEY_ID": "super-secret-ak",
            "R2_SECRET_ACCESS_KEY": "super-secret-sk",
            "R2_BUCKET_NAME": "quizgen-uploads",
        }, clear=False):
            info = self.vm._check_r2_storage_infra()
        self.assertEqual(info, {"configured": True, "bucketName": "quizgen-uploads"})
        self.assertNotIn("super-secret-ak", str(info))
        self.assertNotIn("super-secret-sk", str(info))

    def test_latest_backup_check_reports_real_or_false(self):
        with tempfile.TemporaryDirectory() as td:
            with mock.patch.dict(os.environ, {"BACKUP_DIR": os.path.join(td, "missing")}, clear=False):
                miss = self.vm._check_latest_backup_infra()
            self.assertEqual(miss["exists"], False)
            self.assertEqual(miss["sizeMb"], 0)

            bk_file = Path(td) / "quizgen_backup_2026.sql.gz"
            bk_file.write_bytes(b"x" * 2048)
            with mock.patch.dict(os.environ, {"BACKUP_DIR": td}, clear=False):
                found = self.vm._check_latest_backup_infra()
            self.assertTrue(found["exists"])
            self.assertEqual(found["fileName"], "quizgen_backup_2026.sql.gz")
            self.assertTrue(found["updatedAt"])


if __name__ == "__main__":
    unittest.main()
