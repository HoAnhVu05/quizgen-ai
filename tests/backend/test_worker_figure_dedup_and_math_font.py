# -*- coding: utf-8 -*-
"""Regression tests for Worker figure deduplication, cross-page chunk assignment & Unicode minus preservation."""

from __future__ import annotations

import importlib
import json
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DOC_SVC_SRC = REPO_ROOT / "services" / "document-service" / "src"


def _load_doc_pkg(pkg_name: str):
    for k in list(sys.modules.keys()):
        if k == pkg_name or k.startswith(f"{pkg_name}."):
            sys.modules.pop(k, None)
    pkg = types.ModuleType(pkg_name)
    pkg.__path__ = [str(DOC_SVC_SRC)]
    pkg.__package__ = pkg_name
    sys.modules[pkg_name] = pkg
    return pkg


class TestWorkerFigureDedupAndMathFont(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pkg = "w_fig_dedup_test_pkg"
        _load_doc_pkg(cls.pkg)
        cls.bundle_mod = importlib.import_module(f"{cls.pkg}.bundle_builder")
        cls.chunker_helpers = importlib.import_module(f"{cls.pkg}.chunker_helpers")
        cls.font_mod = importlib.import_module(f"{cls.pkg}.font_engine")
        cls.tmpdir = Path(tempfile.mkdtemp(prefix="quizgen_fig_dedup_"))
        cls.cache_dir = cls.tmpdir / "parsed_cache"
        cls.img_dir = cls.tmpdir / "extracted_images"
        cls.cache_dir.mkdir(parents=True, exist_ok=True)
        cls.img_dir.mkdir(parents=True, exist_ok=True)
        cls.orig_cache_dir = cls.bundle_mod.PARSED_CACHE_DIR
        cls.orig_img_dir = cls.bundle_mod.EXTRACTED_IMAGES_DIR
        cls.bundle_mod.PARSED_CACHE_DIR = cls.cache_dir
        cls.bundle_mod.EXTRACTED_IMAGES_DIR = cls.img_dir

    @classmethod
    def tearDownClass(cls):
        cls.bundle_mod.PARSED_CACHE_DIR = cls.orig_cache_dir
        cls.bundle_mod.EXTRACTED_IMAGES_DIR = cls.orig_img_dir
        shutil.rmtree(cls.tmpdir, ignore_errors=True)
        for k in list(sys.modules.keys()):
            if k == cls.pkg or k.startswith(f"{cls.pkg}."):
                sys.modules.pop(k, None)

    def test_worker_full_page_figures_replace_fast_pass_images_without_duplicating(self):
        doc_id = "doc-hh2"
        run_id = "run-1"
        payload = {
            "documentId": doc_id,
            "runId": run_id,
            "pages": [
                {
                    "page_number": 16,
                    "text": "[[MEDIA_SLOT:pdf_p_0016]]",
                    "fallbackText": "old text",
                    "slotModes": {"pdf_p_0016": "full_page_replace"},
                    "images": [
                        {
                            "id": "fast-16-1",
                            "url": "/api/v1/documents/images/fast_p16_1.png",
                            "page": 16,
                            "sha256": "aaaa1111bbbb2222",
                            "caption": "Hình sơ đồ / minh họa trang 16 (#1)",
                        }
                    ],
                }
            ],
        }
        (self.cache_dir / f"{doc_id}.raw_pages_slots.json").write_text(
            json.dumps(payload, ensure_ascii=False), encoding="utf-8"
        )
        fake_png = b"\x89PNG\r\n\x1a\n" + (b"x" * 200)
        merged = self.bundle_mod.apply_worker_patch_to_slots(
            document_id=doc_id,
            run_id=run_id,
            slot_results={
                "pdf_p_0016": {
                    "resultType": "mixed",
                    "text": "Nội dung trang 16",
                    "figures": [
                        {
                            "file": "figures/pdf_p_0016_fig1.png",
                            "caption": "Hình minh họa trang 16 (#1)",
                            "width": 300,
                            "height": 200,
                        }
                    ],
                }
            },
            cropped_figures_map={"figures/pdf_p_0016_fig1.png": fake_png},
        )
        self.assertIsNotNone(merged)
        imgs = merged[0]["images"]
        self.assertEqual(len(imgs), 1)
        self.assertEqual(imgs[0]["caption"], "Hình minh họa trang 16 (#1)")
        self.assertIn("_w_pdf_p_0016_fig1.png", imgs[0]["url"])

    def test_assign_images_matches_spanning_chunk_and_caption_globally(self):
        chunks = [
            {
                "page_number": 15,
                "text": "Lý thuyết\n[HÌNH VẼ: Hình minh họa trang 17 (#1) | Từ khóa trên hình: Br]",
            },
            {
                "page_number": 19,
                "text": "Phần bài tập trang 19",
            },
        ]
        page_imgs = {
            17: [{"id": "img-17", "caption": "Hình minh họa trang 17 (#1)", "page": 17}],
        }
        self.chunker_helpers.assign_images_to_chunks(chunks, page_imgs)
        self.assertEqual(len(chunks[0]["images"]), 1)
        self.assertEqual(chunks[0]["images"][0]["id"], "img-17")
        self.assertEqual(len(chunks[1]["images"]), 0)

    def test_font_engine_preserves_unicode_minus_in_formulas(self):
        eng = self.font_mod.UniversalFontEngine
        sample = "A. v = \u2212RT ln K\nB. \u0394G0 = K \u00b7 e\u2212RT"
        out = eng.normalize_vietnamese_text(sample)
        self.assertIn("\u2212RT", out)
        self.assertIn("e\u2212RT", out)
        self.assertNotIn("ưRT", out)

    def test_font_engine_protects_european_names_unicode_vi_and_latex_while_decoding_legacy(self):
        eng = self.font_mod.UniversalFontEngine
        clean_sci = (
            "Phương trình Schrödinger, thuyết acid-base Brønsted, đơn vị Ångström, dải Möbius, "
            "phễu Büchner và Toàn bộ dung dịch hòa tan: $v = -RT \\ln K, \\Delta G^0 = K \\cdot e^{-RT}$."
        )
        out = eng.normalize_vietnamese_text(clean_sci)
        for expected in ("Schrödinger", "Brønsted", "Ångström", "Möbius", "Büchner", "Toàn bộ", "hòa tan", "$v = -RT \\ln K, \\Delta G^0 = K \\cdot e^{-RT}$"):
            self.assertIn(expected, out)

        self.assertEqual(eng.normalize_vietnamese_text("TOAØN BOÄ NOÄI DUNG"), "TOÀN BỘ NỘI DUNG")
        self.assertEqual(eng.normalize_vietnamese_text("CHUYEÅN ÑOÄNG"), "CHUYỂN ĐỘNG")
        self.assertEqual(eng.normalize_vietnamese_text("s¬ ®å tÝn hiÖu"), "sơ đồ tín hiệu")


if __name__ == "__main__":
    unittest.main()
