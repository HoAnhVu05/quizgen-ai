# -*- coding: utf-8 -*-
"""
Corpus Regression Gate (75+ giáo trình thực tế):
Chạy qua toàn bộ tệp PDF/DOCX trong services/document-service/data/uploads/
và kiểm chứng các bất biến bắt buộc sau khi nâng cấp Font Engine, Symbol Mapping,
Math Minus Guard, DOCX Reader và VietnameseLexicalScorer.

Lưu ý: Khi chạy cục bộ trên Windows không có Tesseract binary, chế độ text-layer
kiểm chứng toàn bộ file có text (sách Việt Unicode, TCVN3, VNI, Toán/Symbol,
Tiếng Anh Cambridge/Stanford, Tiếng Đức, DOCX) mà không phụ thuộc API bên ngoài.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
DOC_SVC = ROOT_DIR / "services" / "document-service"
UPLOADS_DIR = DOC_SVC / "data" / "uploads"

if str(DOC_SVC) not in sys.path:
    sys.path.insert(0, str(DOC_SVC))

from src.parser import DocumentParser  # noqa: E402
from src.vietnamese_lexical_scorer import VietnameseLexicalScorer  # noqa: E402

_CORRUPT_MATH_U_HORN_RE = re.compile(r"(?:eưx|\bưE\b|Nưr|\bưr\b|\bưL\b)")
_MOJIBAKE_WORDS_RE = re.compile(r"\b(?:dịng|phịng|vịng|địi|hịc)\b", re.IGNORECASE)


def main() -> int:
    if not UPLOADS_DIR.exists():
        print(f"[SKIP] Uploads directory not found: {UPLOADS_DIR}")
        return 0

    files = sorted(
        p for p in UPLOADS_DIR.iterdir()
        if p.is_file() and p.suffix.lower() in (".pdf", ".docx")
    )
    print(f"=== CORPUS REGRESSION GATE ({len(files)} files in uploads/) ===", flush=True)

    import time

    failures = []
    scanned_empty = 0
    clean_parsed = 0
    docx_checked = 0
    symbol_heavy_ok = 0

    for idx_f, fp in enumerate(files, 1):
        t0 = time.monotonic()
        ext = fp.suffix.lower()
        raw = fp.read_bytes()
        try:
            if ext == ".pdf":
                pages = DocumentParser.parse_pdf(raw, extract_images_dir=None, document_id=fp.stem)
            else:
                pages = DocumentParser.parse_docx(raw)
                docx_checked += 1
        except ValueError as ve:
            if "scanned PDF" in str(ve) or "ảnh quét" in str(ve):
                scanned_empty += 1
                print(f"  [{idx_f}/{len(files)}] SCAN {fp.name} ({time.monotonic() - t0:.2f}s)", flush=True)
                continue
            failures.append((fp.name, f"ValueError: {ve}"))
            continue
        except Exception as exc:
            failures.append((fp.name, f"Crash {type(exc).__name__}: {exc}"))
            continue

        elapsed = time.monotonic() - t0
        if idx_f % 10 == 0 or elapsed > 5.0:
            print(f"  [{idx_f}/{len(files)}] DONE ({elapsed:.2f}s) {fp.name}", flush=True)

        clean_parsed += 1
        joined = "\n\n".join(str(p.get("text", "")) for p in pages if p.get("text"))
        if _CORRUPT_MATH_U_HORN_RE.search(joined):
            failures.append((fp.name, "Detected corrupted math minus -> 'ư' (eưx/ưE/Nưr)"))
        if _MOJIBAKE_WORDS_RE.search(joined):
            failures.append((fp.name, "Detected broken VNI->TCVN3 distortion (phịng/dịng/vịng)"))

        # Kiểm tra còn sót ký tự Symbol PUA \uf020-\uf0ff chưa được ánh xạ
        if any("\uf020" <= ch <= "\uf0ff" for ch in joined):
            # Liệt kê tối đa 3 ký tự mẫu nếu còn lọt
            leftover = sorted({hex(ord(ch)) for ch in joined if "\uf020" <= ch <= "\uf0ff"})[:4]
            failures.append((fp.name, f"Unmapped Symbol PUA glyphs left: {leftover}"))

        # Kiểm tra DOCX phải giữ được ngắt dòng \n
        if ext == ".docx" and "\n" not in joined:
            failures.append((fp.name, "DOCX output collapsed into single line (missing \\n)"))

        ev = VietnameseLexicalScorer.assess_text(joined[:30000])
        if fp.name.startswith(("tb-055", "tb-056", "tb-057", "tb-058", "tb-059", "tb-060", "tb-061")):
            if not ev.get("needs_ocr"):
                symbol_heavy_ok += 1

    print(
        f"Summary: total={len(files)}, parsed={clean_parsed}, scanned_awaiting_ocr={scanned_empty}, "
        f"docx_verified={docx_checked}, symbol_books_no_false_ocr={symbol_heavy_ok}/7, failures={len(failures)}"
    )
    for name, reason in failures[:20]:
        print(f"  [FAIL] {name}: {reason}")

    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
