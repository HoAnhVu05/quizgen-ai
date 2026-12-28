import io
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "services" / "student-service" / "src"))

from exam_image_extractor import (
    crop_normalized_box,
    extract_docx_text_and_images,
    resolve_media_path,
)


class TestExamImageExtractor(unittest.TestCase):
    def test_extract_docx_text_and_images_preserves_image_ref(self):
        doc_xml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
            'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
            "<w:body><w:p><w:r><w:t>Câu 1: Quan sát sơ đồ:</w:t></w:r>"
            '<w:r><w:drawing><a:blip r:embed="rId5"/></w:drawing></w:r></w:p></w:body></w:document>'
        )
        rels_xml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId5" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" '
            'Target="media/diagram1.png"/>'
            "</Relationships>"
        )
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("word/document.xml", doc_xml.encode("utf-8"))
            zf.writestr("word/_rels/document.xml.rels", rels_xml.encode("utf-8"))
            zf.writestr("word/media/diagram1.png", b"FAKEPNGDATA")

        text, images = extract_docx_text_and_images(buf.getvalue())
        self.assertIn("[IMAGE_REF: img_1]", text)
        self.assertEqual(images.get("img_1"), b"FAKEPNGDATA")

    def test_resolve_media_path_blocks_traversal(self):
        with self.assertRaises(ValueError):
            resolve_media_path("../etc", "passwd")
        with self.assertRaises(ValueError):
            resolve_media_path("udraft-abc123", "../secret.txt")

    def test_crop_normalized_box_invalid_coords_returns_none(self):
        self.assertIsNone(crop_normalized_box(b"not-an-image", [500, 500, 400, 400]))
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict("os.environ", {"ASSIGNMENT_MEDIA_DIR": tmp}):
                with self.assertRaises(FileNotFoundError):
                    resolve_media_path("udraft-abc123", "missing.webp")


if __name__ == "__main__":
    unittest.main()
