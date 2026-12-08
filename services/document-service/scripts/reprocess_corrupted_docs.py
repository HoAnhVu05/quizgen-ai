# -*- coding: utf-8 -*-
"""
Tầng 4 Batch CLI Script: Quét toàn bộ giáo trình hiện có trong CSDL trên VM,
phát hiện cuốn nào có văn bản tiếng Việt bị lỗi font / lệch CMap (như HH2-1.pdf)
bằng VietnameseLexicalScorer, bỏ qua 100% file ngoại ngữ/chuẩn, và tự động
phục hồi + re-index RAG.

Cách chạy trong container `document-service`:
    python -m scripts.reprocess_corrupted_docs --dry-run
    python -m scripts.reprocess_corrupted_docs --limit 20
"""

import argparse
import sys
from pathlib import Path

ROOT_SRC = Path(__file__).resolve().parents[1] / "src"
if str(ROOT_SRC.parent) not in sys.path:
    sys.path.insert(0, str(ROOT_SRC.parent))

from src.database import SessionLocal  # noqa: E402
from src.models import DocumentDB, DocumentChunkDB  # noqa: E402
from src.vietnamese_lexical_scorer import VietnameseLexicalScorer  # noqa: E402
from src.main import _reprocess_single_document_sync  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description="Quét & phục hồi lỗi font các giáo trình cũ")
    parser.add_argument("--dry-run", action="store_true", help="Chỉ liệt kê các tài liệu lỗi, không ghi đè")
    parser.add_argument("--limit", type=int, default=30, help="Số tài liệu tối đa cần phục hồi mỗi lượt")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        docs = db.query(DocumentDB).order_by(DocumentDB.created_at.desc()).all()
        corrupted = []
        for doc in docs:
            chunks = db.query(DocumentChunkDB).filter_by(document_id=doc.id).limit(12).all()
            sample = "\n".join((c.text_snippet or "") for c in chunks)
            ev = VietnameseLexicalScorer.assess_text(sample)
            if ev.get("needs_ocr") or ev.get("broken_tokens", 0) >= 6:
                corrupted.append((doc, ev))

        print(f"Đã quét {len(docs)} tài liệu -> phát hiện {len(corrupted)} tài liệu lỗi font / CMap.")
        for doc, ev in corrupted[: args.limit]:
            print(
                f" - [{doc.id}] {doc.name} | broken={ev.get('broken_tokens')} | "
                f"ratio={ev.get('corrupted_ratio')} | mẫu={ev.get('sample_broken')}"
            )
            if not args.dry_run:
                res = _reprocess_single_document_sync(doc.id, db)
                print(
                    f"   => Đã phục hồi ({res.get('mode')}): ratio {res.get('beforeCorruptedRatio')} "
                    f"-> {res.get('afterCorruptedRatio')} ({res.get('chunksCount')} chunks)"
                )
    finally:
        db.close()


if __name__ == "__main__":
    main()
