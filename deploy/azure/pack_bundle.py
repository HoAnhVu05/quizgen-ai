# -*- coding: utf-8 -*-
"""
Đóng gói toàn bộ dữ liệu thật trên máy Thầy (PostgreSQL dump + PDF uploads +
ảnh trích xuất + chat uploads/exports + ChromaDB vector store + support attachments)
thành 1 file nén duy nhất: backups/quizgen_azure_bundle.tar.gz
"""

import os
import sys
import tarfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
BACKUPS_DIR = ROOT_DIR / "backups"
DUMP_FILE = BACKUPS_DIR / "quizgen_prod.dump"
OUT_BUNDLE = BACKUPS_DIR / "quizgen_azure_bundle.tar.gz"

INCLUDE_DIRS = [
    ("services/document-service/data/uploads", "doc_data/uploads"),
    ("services/document-service/data/extracted_images", "doc_data/extracted_images"),
    ("services/document-service/data/question_attachments", "doc_data/question_attachments"),
    ("services/document-service/data/forum_attachments", "doc_data/forum_attachments"),
    ("services/ai-service/data/chat_uploads", "ai_data/chat_uploads"),
    ("services/ai-service/data/chat_exports", "ai_data/chat_exports"),
    ("services/rag-service/data/chroma", "rag_data/chroma"),
    ("services/support-service/data/support_attachments", "support_data/support_attachments"),
]


def main():
    if not DUMP_FILE.exists():
        print(f"[ERROR] Chưa thấy {DUMP_FILE}. Hãy chạy pg_dump trước!")
        sys.exit(1)

    BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
    print(f"[PACK] Đang nén dữ liệu Production vào {OUT_BUNDLE} ...")
    total_files = 0
    with tarfile.open(OUT_BUNDLE, "w:gz", compresslevel=6) as tar:
        tar.add(DUMP_FILE, arcname="quizgen_prod.dump")
        total_files += 1
        print(f"  + quizgen_prod.dump ({DUMP_FILE.stat().st_size / (1024*1024):.1f} MB)")

        for rel_src, arc_dst in INCLUDE_DIRS:
            src_path = ROOT_DIR / rel_src
            if not src_path.exists():
                print(f"  - Bỏ qua (không tồn tại): {rel_src}")
                continue
            added = 0
            for fp in src_path.rglob("*"):
                if fp.is_file():
                    rel_child = fp.relative_to(src_path)
                    tar.add(fp, arcname=f"{arc_dst}/{rel_child.as_posix()}")
                    added += 1
            total_files += added
            print(f"  + {rel_src} -> {arc_dst} ({added} files)")

    sz_mb = OUT_BUNDLE.stat().st_size / (1024 * 1024)
    print(f"[DONE] Đóng gói xong {total_files} files -> {OUT_BUNDLE} ({sz_mb:.2f} MB)")


if __name__ == "__main__":
    main()
