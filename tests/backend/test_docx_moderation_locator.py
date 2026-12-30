# -*- coding: utf-8 -*-
"""Regression tests for DOCX media page/path locator & on-demand legacy v2 backfill."""

from __future__ import annotations

import importlib
import io
import shutil
import sys
import tempfile
import types
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from PIL import Image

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


def _make_sample_png_bytes(width: int = 160, height: int = 160) -> bytes:
    im = Image.new("RGB", (width, height), color=(215, 150, 120))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def _build_two_page_docx(dest: Path) -> None:
    rels_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId7" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" '
        'Target="media/image1.png"/>'
        '</Relationships>'
    )
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        '<w:body>'
        '<w:p><w:r><w:t>Trang đầu tiên của giáo trình</w:t></w:r></w:p>'
        '<w:p><w:r><w:br w:type="page"/></w:r></w:p>'
        '<w:p><w:r><w:t>Trang hai có hình ảnh</w:t></w:r>'
        '<w:r><w:drawing><a:blip r:embed="rId7"/></w:drawing></w:r></w:p>'
        '</w:body></w:document>'
    )
    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("word/_rels/document.xml.rels", rels_xml)
        zf.writestr("word/document.xml", doc_xml)
        zf.writestr("word/media/image1.png", _make_sample_png_bytes())


class TestDocxModerationLocator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pkg = "docx_loc_test_pkg"
        _load_doc_pkg(cls.pkg)
        cls.locator = importlib.import_module(f"{cls.pkg}.docx_media_locator")
        cls.nsfw_guard = importlib.import_module(f"{cls.pkg}.nsfw_guard")
        cls.nsfw_vision = importlib.import_module(f"{cls.pkg}.nsfw_guard_vision")
        cls.ev_visual = importlib.import_module(f"{cls.pkg}.moderation_evidence_visual")
        cls.tmpdir = Path(tempfile.mkdtemp(prefix="quizgen_docx_loc_"))
        cls.docx_path = cls.tmpdir / "HH2-10.docx"
        _build_two_page_docx(cls.docx_path)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmpdir, ignore_errors=True)
        for k in list(sys.modules.keys()):
            if k == cls.pkg or k.startswith(f"{cls.pkg}."):
                sys.modules.pop(k, None)

    def test_locate_docx_media_maps_image_to_page_2(self):
        with zipfile.ZipFile(self.docx_path, "r") as zf:
            locs = self.locator.locate_docx_media(zf)
        self.assertIn("word/media/image1.png", locs)
        self.assertEqual(locs["word/media/image1.png"]["page"], 2)
        self.assertEqual(locs["word/media/image1.png"]["mediaPath"], "word/media/image1.png")

    def test_extract_all_unique_images_attaches_docx_page_and_media_path(self):
        self.nsfw_vision.bind_facade(self.nsfw_guard)
        items = self.nsfw_vision.extract_all_unique_images(file_path=str(self.docx_path), ext="docx")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["page"], 2)
        self.assertEqual(items[0]["media_path"], "word/media/image1.png")
        self.assertTrue(items[0]["origin"].startswith("page_2_"))

    def test_enrich_backfills_page_and_media_path_for_existing_cached_docx_evidence(self):
        # Exact scenario of already-quarantined HH2-10 (2).docx: has thumbnailBase64 + tileIndex=1, missing page & mediaPath
        evidence = {
            "evidenceVersion": 2,
            "summary": "Ô #1 chứa hình ảnh vi phạm.",
            "category": "nsfw_explicit",
            "items": [
                {
                    "type": "visual_image",
                    "page": None,
                    "tileIndex": 1,
                    "score": 73,
                    "note": "Ô #1 — phát hiện hình ảnh vi phạm",
                    "thumbnailBase64": "AAAA",
                }
            ],
        }
        with mock.patch.object(self.nsfw_guard, "_score_images_via_rag_onnx", return_value=("unavailable", {}, {})):
            changed = self.ev_visual.enrich_evidence_with_visual_thumbnails(evidence, self.docx_path, "docx")
        self.assertTrue(changed)
        it = evidence["items"][0]
        self.assertEqual(it["page"], 2)
        self.assertEqual(it["mediaPath"], "word/media/image1.png")
        self.assertIn("Trang 2", it["note"])


if __name__ == "__main__":
    unittest.main()
