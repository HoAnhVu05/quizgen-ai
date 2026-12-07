# -*- coding: utf-8 -*-
"""
Đồng bộ thủ công hoặc qua CI/CD toàn bộ Zone Passports + `docs/` vào RAG Hệ thống (`system_knowledge_chunks`).
Cách dùng:
  - Gọi trực tiếp rag-service đang chạy: python scripts/sync_system_knowledge_rag.py --url http://127.0.0.1:8003
  - Hoặc chạy nội bộ không cần server (ghi trực tiếp Chroma local): python scripts/sync_system_knowledge_rag.py --local
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path


def sync_via_http(base_url: str, force: bool = True) -> None:
    url = f"{base_url.rstrip('/')}/system-knowledge/sync"
    data = json.dumps({"force": force}).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=60) as resp:
        body = resp.read().decode("utf-8")
    print(body)


def sync_local(force: bool = True) -> None:
    repo_root = Path(__file__).resolve().parent.parent
    rag_root = repo_root / "services" / "rag-service"
    sys.path.insert(0, str(rag_root))
    from src.vector_store import RAGVectorStore  # type: ignore
    from src.system_knowledge import SystemKnowledgeStore  # type: ignore

    persist_dir = str(rag_root / "data" / "chroma")
    rag_store = RAGVectorStore(persist_dir=persist_dir, collection_name="textbook_chunks")
    sys_store = SystemKnowledgeStore(rag_store=rag_store)
    res = sys_store.sync_from_sources(
        force=force,
        ui_map_path=repo_root / "src" / "config" / "quantaUIAddressMap.json",
        docs_dir=repo_root / "docs",
        readme_path=repo_root / "README.md",
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Sync QuizGen AI System Knowledge into ChromaDB RAG")
    parser.add_argument("--url", default="http://127.0.0.1:8003", help="Base URL of running rag-service")
    parser.add_argument("--local", action="store_true", help="Sync directly into local services/rag-service/data/chroma")
    parser.add_argument("--no-force", action="store_true", help="Skip re-index if source fingerprint is unchanged")
    args = parser.parse_args()

    if args.local:
        sync_local(force=not args.no_force)
    else:
        sync_via_http(args.url, force=not args.no_force)
