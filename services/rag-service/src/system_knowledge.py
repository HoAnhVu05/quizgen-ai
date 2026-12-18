# -*- coding: utf-8 -*-
"""
QuizGen AI — Full-System Closed-World Knowledge RAG (`system_knowledge_chunks`).

Tự động lập chỉ mục 2 nguồn tri thức chính chủ của toàn hệ thống trên ChromaDB (`rag-service`),
tách biệt hoàn toàn khỏi collection giáo trình (`textbook_chunks`):
1. Zone Passports: Sinh tự động từ `quantaUIAddressMap.json`, kê khai ĐẦY ĐỦ 100% các
   nút, ô nhập, tab, dropdown, modal thực sự đã được xây dựng trong từng zone/màn hình
   theo nguyên tắc Closed-World Whitelist.
2. Product & Engineering Docs: Chunks từ `docs/**/*.md` và `README.md` (User Manual,
   Admin Guide, PRD gói cước, SOP CSKH/VietQR, Chính sách Bảo mật Luật 91/2025, Kiến trúc).
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import threading
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger("quizgen.rag.system_knowledge")

SYSTEM_COLLECTION_NAME = os.getenv("RAG_SYSTEM_COLLECTION", "system_knowledge_chunks")
_STATE_FILE_DEFAULT = os.getenv("SYSTEM_KNOWLEDGE_STATE_FILE", "./data/system_knowledge_state.json")

_VIET_SYNONYM_MAP: Dict[str, List[str]] = {
    "mic": ["ghi am", "tin nhan thoai", "voice", "record"],
    "thu am": ["ghi am", "tin nhan thoai", "voice", "qgroup-composer-record-btn"],
    "voice": ["tin nhan thoai", "ghi am", "qgroup-composer-record-btn", "huddle"],
    "goi": ["huddle", "dam thoai", "goi thoai"],
    "doi mat khau": ["bao mat", "mat khau", "quen mat khau", "otp", "dang nhap", "phien"],
    "mat khau": ["bao mat", "quen mat khau", "otp", "dang nhap", "thu hoi phien"],
    "avatar": ["anh dai dien", "anh chan dung", "ho so", "upload anh"],
    "goi cuoc": ["bang gia", "pro", "free", "enterprise", "vietqr", "nang cap", "token"],
    "hoan tien": ["hoan huy", "thanh toan", "vietqr", "chinh sach"],
    "xuat de": ["docx", "pdf", "omr", "bundle", "ngan hang de", "xuat file"],
}


def _strip_accents(text: str) -> str:
    nfd = unicodedata.normalize("NFD", (text or "").lower())
    return "".join(c for c in nfd if unicodedata.category(c) != "Mn").replace("đ", "d").strip()


def _expand_query_terms(query: str) -> List[str]:
    norm = _strip_accents(query)
    raw_tokens = [t for t in re.sub(r"[^a-z0-9_.\-]+", " ", norm).split() if len(t) >= 2]
    expanded = list(raw_tokens)
    for key, syns in _VIET_SYNONYM_MAP.items():
        if key in norm:
            for s in syns:
                expanded.extend(s.split())
    seen = set()
    out: List[str] = []
    for tok in expanded:
        if tok not in seen:
            seen.add(tok)
            out.append(tok)
    return out


def _resolve_repo_paths() -> Dict[str, Optional[Path]]:
    """Tìm đường dẫn chuẩn của quantaUIAddressMap.json, docs/ và README.md (cả Docker lẫn Local)."""
    here = Path(__file__).resolve()
    candidates_root = [
        here.parent.parent,             # /app trong Docker hoặc services/rag-service local
        here.parent.parent.parent.parent,  # root repo local
        Path.cwd(),
    ]

    ui_map_env = os.getenv("UI_ADDRESS_MAP_PATH", "").strip()
    ui_map_path: Optional[Path] = Path(ui_map_env) if ui_map_env and Path(ui_map_env).exists() else None
    if ui_map_path is None:
        for base in candidates_root:
            for rel in ("config/quantaUIAddressMap.json", "src/config/quantaUIAddressMap.json"):
                cand = base / rel
                if cand.is_file():
                    ui_map_path = cand
                    break
            if ui_map_path:
                break

    docs_env = os.getenv("SYSTEM_DOCS_DIR", "").strip()
    docs_dir: Optional[Path] = Path(docs_env) if docs_env and Path(docs_env).is_dir() else None
    if docs_dir is None:
        for base in candidates_root:
            cand = base / "docs"
            if cand.is_dir():
                docs_dir = cand
                break

    readme_path: Optional[Path] = None
    for base in candidates_root:
        cand = base / "README.md"
        if cand.is_file():
            readme_path = cand
            break

    return {"ui_map": ui_map_path, "docs_dir": docs_dir, "readme": readme_path}


def _infer_doc_screen(rel_path: str, title: str = "") -> str:
    txt = _strip_accents(f"{rel_path} {title}")
    if "admin" in txt:
        return "admin"
    if "vietqr" in txt or "thanh toan" in txt or "goi cuoc" in txt or "pricing" in txt:
        return "billing"
    if "q-group" in txt or "qgroup" in txt or "huddle" in txt:
        return "qgroup"
    if "quanta" in txt:
        return "copilot"
    if "support" in txt or "cskh" in txt:
        return "support"
    return "system"


def build_zone_passports(ui_map_path: Path) -> List[Dict[str, Any]]:
    """
    Sinh tập tài liệu Closed-World Zone Passport từ `quantaUIAddressMap.json`.
    Mỗi zone (hoặc part của zone lớn) kê khai đầy đủ 100% thành phần tương tác thực sự tồn tại.
    """
    data = json.loads(ui_map_path.read_text(encoding="utf-8"))
    zones: Dict[str, Any] = data.get("zones") or {}
    elements: Dict[str, Any] = data.get("elements") or {}

    by_zone: Dict[str, List[Dict[str, str]]] = {}
    for eid, edef in elements.items():
        if not isinstance(edef, dict):
            continue
        ezone = str(edef.get("zone") or "").strip()
        if not ezone or ezone.startswith("copilot.") or ezone == "lightbox.modal":
            continue
        by_zone.setdefault(ezone, []).append({
            "id": str(eid),
            "type": str(edef.get("type") or "button"),
            "label": str(edef.get("label") or "").strip(),
            "inputMode": str(edef.get("inputMode") or "").strip(),
            "file": str(edef.get("file") or "").strip(),
        })

    chunks: List[Dict[str, Any]] = []
    for zid, zdef in zones.items():
        if zid.startswith("copilot.") or zid == "lightbox.modal":
            continue
        zscreen = str((zdef or {}).get("screen") or "*")
        parent_zone = str((zdef or {}).get("parentZone") or "")
        trigger_id = str((zdef or {}).get("openTriggerId") or "")
        zlabel = str((zdef or {}).get("label") or zid).strip()
        elems = by_zone.get(zid) or []

        header_lines = [
            f"[ZONE PASSPORT: {zid}]",
            f"Màn hình: {zscreen} | Tên khu vực: {zlabel}",
            f"Mở từ zone cha: {parent_zone or 'gốc màn hình'} | Nút kích hoạt (openTriggerId): {trigger_id or 'trực tiếp'}",
            f"Tổng số thành phần tương tác thực tế trong zone: {len(elems)}",
        ]

        # Chia nhóm tối đa 22 phần tử / chunk để giữ ngữ nghĩa gọn & không cắt sót nút nào
        batch_size = 22
        total_parts = max(1, (len(elems) + batch_size - 1) // batch_size)
        for part_idx in range(total_parts):
            slice_elems = elems[part_idx * batch_size: (part_idx + 1) * batch_size]
            body_lines = list(header_lines)
            if total_parts > 1:
                body_lines.append(f"(Phần {part_idx + 1}/{total_parts} danh sách phần tử thực tế)")
            if not slice_elems:
                body_lines.append("- Không có nút/ô nhập riêng ngoài khung chứa.")
            else:
                body_lines.append("Danh sách ĐẦY ĐỦ nút/ô nhập/tab thực sự đã cài đặt:")
                for el in slice_elems:
                    mode = f"|{el['inputMode']}" if el["inputMode"] else ""
                    body_lines.append(f"- `{el['id']}` [{el['type']}{mode}]: {el['label']}")
            body_lines.append(
                f"Quy tắc Tập Đóng (Closed-World): Chỉ các chức năng/thành phần nêu trong `{zid}` mới tồn tại trên giao diện này; "
                "mọi chức năng khác không có trong danh sách đều chưa được hỗ trợ."
            )

            chunks.append({
                "id": f"zone::{zid}::p{part_idx + 1}",
                "text": "\n".join(body_lines),
                "metadata": {
                    "doc_type": "zone_passport",
                    "screen": zscreen,
                    "zone": zid,
                    "source_file": "src/config/quantaUIAddressMap.json",
                    "heading": f"Zone {zid} ({zscreen})",
                    "element_count": len(elems),
                },
            })

    return chunks


def build_element_chunks(ui_map_path: Path) -> List[Dict[str, Any]]:
    """
    Lập chỉ mục vector riêng cho từng phần tử tương tác (`1 nút / ô nhập = 1 chunk`)
    từ `quantaUIAddressMap.json` để phục vụ Hybrid UI Address Lookup chính xác.
    """
    data = json.loads(ui_map_path.read_text(encoding="utf-8"))
    zones: Dict[str, Any] = data.get("zones") or {}
    elements: Dict[str, Any] = data.get("elements") or {}

    chunks: List[Dict[str, Any]] = []
    for eid, edef in elements.items():
        if not isinstance(edef, dict):
            continue
        ezone = str(edef.get("zone") or "").strip()
        etype = str(edef.get("type") or "button").strip()
        if not ezone or ezone.startswith("copilot.") or etype == "heading":
            continue

        zmeta = zones.get(ezone) or {}
        zscreen = str(zmeta.get("screen") or ezone.split(".")[0] or "system").strip()
        zlabel = str(zmeta.get("label") or ezone).strip()
        parent_zone = str(zmeta.get("parentZone") or "").strip()
        trigger_id = str(zmeta.get("openTriggerId") or "").strip()
        label = str(edef.get("label") or eid).strip()
        input_mode = str(edef.get("inputMode") or "").strip()

        aliases = edef.get("aliases") or []
        alias_line = f" | Từ khóa khác: {', '.join(str(a) for a in aliases)}" if isinstance(aliases, list) and aliases else ""
        doc_text = (
            f"{label}{alias_line}\n"
            f"Màn hình: {zscreen} | Khu vực: {zlabel} ({ezone}) | Loại: {etype} | ID: {eid}"
        )

        chunks.append({
            "id": f"elem::{eid}",
            "text": doc_text,
            "metadata": {
                "doc_type": "ui_element",
                "screen": zscreen,
                "zone": ezone,
                "source_file": "src/config/quantaUIAddressMap.json",
                "heading": label[:120],
                "element_id": str(eid),
                "element_type": etype,
                "parent_zone": parent_zone,
                "open_trigger_id": trigger_id,
                "input_mode": input_mode,
                "element_count": 1,
            },
        })

    return chunks


def _split_markdown_sections(raw_text: str, source_name: str, screen: str) -> List[Dict[str, Any]]:
    """Tách file Markdown thành các chunk sạch theo tiêu đề ## / ###, giới hạn ~1100 ký tự/chunk."""
    lines = raw_text.splitlines()
    sections: List[Dict[str, str]] = []
    cur_heading = source_name
    cur_buf: List[str] = []

    for line in lines:
        if re.match(r"^#{1,3}\s+", line):
            body = "\n".join(cur_buf).strip()
            if body:
                sections.append({"heading": cur_heading, "body": body})
            cur_heading = re.sub(r"^#{1,3}\s+", "", line).strip()
            cur_buf = []
        else:
            cur_buf.append(line)

    tail = "\n".join(cur_buf).strip()
    if tail:
        sections.append({"heading": cur_heading, "body": tail})

    chunks: List[Dict[str, Any]] = []
    max_len = 1100
    chunk_seq = 0

    for sec in sections:
        heading = sec["heading"]
        body = sec["body"]
        paragraphs = [p.strip() for p in re.split(r"\n{2,}", body) if p.strip()]
        buf = ""
        for para in paragraphs:
            if len(para) > max_len:
                if buf:
                    chunk_seq += 1
                    chunks.append({
                        "id": f"doc::{source_name}::c{chunk_seq}",
                        "text": f"[Tài liệu: {source_name} | Mục: {heading}]\n{buf}",
                        "metadata": {
                            "doc_type": "product_doc",
                            "screen": screen,
                            "zone": "",
                            "source_file": source_name,
                            "heading": heading[:120],
                            "element_count": 0,
                        },
                    })
                    buf = ""
                for start in range(0, len(para), max_len - 120):
                    part = para[start: start + max_len - 120]
                    chunk_seq += 1
                    chunks.append({
                        "id": f"doc::{source_name}::c{chunk_seq}",
                        "text": f"[Tài liệu: {source_name} | Mục: {heading}]\n{part}",
                        "metadata": {
                            "doc_type": "product_doc",
                            "screen": screen,
                            "zone": "",
                            "source_file": source_name,
                            "heading": heading[:120],
                            "element_count": 0,
                        },
                    })
            elif len(buf) + len(para) + 2 > max_len:
                if buf:
                    chunk_seq += 1
                    chunks.append({
                        "id": f"doc::{source_name}::c{chunk_seq}",
                        "text": f"[Tài liệu: {source_name} | Mục: {heading}]\n{buf}",
                        "metadata": {
                            "doc_type": "product_doc",
                            "screen": screen,
                            "zone": "",
                            "source_file": source_name,
                            "heading": heading[:120],
                            "element_count": 0,
                        },
                    })
                buf = para
            else:
                buf = f"{buf}\n\n{para}" if buf else para
        if buf:
            chunk_seq += 1
            chunks.append({
                "id": f"doc::{source_name}::c{chunk_seq}",
                "text": f"[Tài liệu: {source_name} | Mục: {heading}]\n{buf}",
                "metadata": {
                    "doc_type": "product_doc",
                    "screen": screen,
                    "zone": "",
                    "source_file": source_name,
                    "heading": heading[:120],
                    "element_count": 0,
                },
            })

    return chunks


def build_docs_chunks(docs_dir: Optional[Path], readme_path: Optional[Path]) -> List[Dict[str, Any]]:
    """Đọc toàn bộ hồ sơ Markdown chính thức trong `docs/` + `README.md` (bỏ CSV checklist thô)."""
    chunks: List[Dict[str, Any]] = []
    if readme_path and readme_path.is_file():
        txt = readme_path.read_text(encoding="utf-8", errors="ignore")
        chunks.extend(_split_markdown_sections(txt, "README.md", "system"))

    if docs_dir and docs_dir.is_dir():
        for md_file in sorted(docs_dir.rglob("*.md")):
            rel = f"docs/{md_file.relative_to(docs_dir).as_posix()}"
            txt = md_file.read_text(encoding="utf-8", errors="ignore")
            chunks.extend(_split_markdown_sections(txt, rel, _infer_doc_screen(rel)))

        econ_csv = docs_dir / "01_CHIEN_LUOC_VA_KINH_DOANH/02_Mo_Hinh_Tai_Chinh_Unit_Economics.csv"
        if econ_csv.is_file():
            csv_txt = econ_csv.read_text(encoding="utf-8", errors="ignore").strip()
            if csv_txt:
                chunks.append({
                    "id": "doc::02_Mo_Hinh_Tai_Chinh_Unit_Economics.csv::c1",
                    "text": f"[Tài liệu: docs/01_CHIEN_LUOC_VA_KINH_DOANH/02_Mo_Hinh_Tai_Chinh_Unit_Economics.csv]\n{csv_txt[:1800]}",
                    "metadata": {
                        "doc_type": "product_doc",
                        "screen": "billing",
                        "zone": "",
                        "source_file": "docs/01_CHIEN_LUOC_VA_KINH_DOANH/02_Mo_Hinh_Tai_Chinh_Unit_Economics.csv",
                        "heading": "Unit Economics & Gói cước",
                        "element_count": 0,
                    },
                })
    return chunks


def compute_sources_fingerprint(paths: Dict[str, Optional[Path]], embedding_model: str = "") -> str:
    h = hashlib.sha256()
    if embedding_model:
        h.update(f"model:{embedding_model}".encode("utf-8"))
    if paths.get("ui_map") and paths["ui_map"].is_file():
        st = paths["ui_map"].stat()
        h.update(f"ui_map:{st.st_size}:{int(st.st_mtime)}".encode("utf-8"))
    if paths.get("readme") and paths["readme"].is_file():
        st = paths["readme"].stat()
        h.update(f"readme:{st.st_size}:{int(st.st_mtime)}".encode("utf-8"))
    if paths.get("docs_dir") and paths["docs_dir"].is_dir():
        for f in sorted(paths["docs_dir"].rglob("*.md")):
            st = f.stat()
            h.update(f"{f.name}:{st.st_size}:{int(st.st_mtime)}".encode("utf-8"))
    return h.hexdigest()[:16]


class SystemKnowledgeStore:
    """Kho vector tri thức toàn hệ thống dùng chung ONNX Embedding với `RAGVectorStore`."""

    def __init__(self, rag_store: Any, collection_name: str = SYSTEM_COLLECTION_NAME):
        self.rag_store = rag_store
        self.collection_name = collection_name
        self._sync_lock = threading.Lock()
        chroma_lock = getattr(rag_store, "_chroma_lock", None)
        if chroma_lock is None:
            try:
                from .vector_store import CHROMA_IO_LOCK
                chroma_lock = CHROMA_IO_LOCK
            except ImportError:
                chroma_lock = threading.RLock()
        self._chroma_lock = chroma_lock

        with self._chroma_lock:
            self.collection = self.rag_store.client.get_or_create_collection(
                name=collection_name,
                metadata={"hnsw:space": "cosine"},
            )
        self._last_state: Dict[str, Any] = self._load_state()

    def _load_state(self) -> Dict[str, Any]:
        try:
            p = Path(_STATE_FILE_DEFAULT)
            if p.is_file():
                return json.loads(p.read_text(encoding="utf-8")) or {}
        except Exception:
            pass
        return {}

    def _save_state(self, state: Dict[str, Any]) -> None:
        self._last_state = state
        try:
            p = Path(_STATE_FILE_DEFAULT)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    def sync_from_sources(
        self,
        force: bool = False,
        ui_map_path: Optional[Path] = None,
        docs_dir: Optional[Path] = None,
        readme_path: Optional[Path] = None,
    ) -> Dict[str, Any]:
        """Đồng bộ toàn bộ Zone Passports + `docs/` vào `system_knowledge_chunks`."""
        with self._sync_lock:
            resolved = _resolve_repo_paths()
            ui_map = ui_map_path or resolved["ui_map"]
            d_dir = docs_dir or resolved["docs_dir"]
            r_file = readme_path or resolved["readme"]

            embedding_model = str(getattr(self.rag_store, "embedding_model_name", "unknown"))
            fp = compute_sources_fingerprint(
                {"ui_map": ui_map, "docs_dir": d_dir, "readme": r_file},
                embedding_model=embedding_model,
            )
            try:
                with self._chroma_lock:
                    existing_count = self.collection.count()
            except Exception:
                existing_count = 0

            if (not force) and existing_count > 0 and self._last_state.get("fingerprint") == fp:
                return {
                    "status": "up_to_date",
                    "collection": self.collection_name,
                    "totalChunks": existing_count,
                    "fingerprint": fp,
                    **self._last_state,
                }

            chunks: List[Dict[str, Any]] = []
            zone_count = 0
            elem_count = 0
            doc_count = 0

            if ui_map and ui_map.is_file():
                z_chunks = build_zone_passports(ui_map)
                chunks.extend(z_chunks)
                zone_count = len(z_chunks)
                e_chunks = build_element_chunks(ui_map)
                chunks.extend(e_chunks)
                elem_count = len(e_chunks)

            doc_chunks = build_docs_chunks(d_dir, r_file)
            chunks.extend(doc_chunks)
            doc_count = len(doc_chunks)

            if not chunks:
                return {
                    "status": "no_sources_found",
                    "collection": self.collection_name,
                    "totalChunks": existing_count,
                }

            # Upsert toàn bộ bản mới trước (embeddings tính ngoài _chroma_lock), rồi mới xóa ID dư thừa
            batch_size = 64
            for i in range(0, len(chunks), batch_size):
                sl = chunks[i:i + batch_size]
                ids = [c["id"] for c in sl]
                docs = [c["text"] for c in sl]
                metas = [c["metadata"] for c in sl]
                if hasattr(self.rag_store, "embed_texts") and getattr(self.rag_store, "_embedding_model", None) is not None:
                    with self.rag_store._embedding_lock:
                        embs = self.rag_store.embed_texts(docs, mode="passage")
                    with self._chroma_lock:
                        self.collection.upsert(ids=ids, documents=docs, embeddings=embs, metadatas=metas)
                elif getattr(self.rag_store, "_embedding_model", None) is not None:
                    with self.rag_store._embedding_lock:
                        embs = self.rag_store._embedding_model(docs)
                    with self._chroma_lock:
                        self.collection.upsert(ids=ids, documents=docs, embeddings=embs, metadatas=metas)
                else:
                    with self._chroma_lock:
                        self.collection.upsert(ids=ids, documents=docs, metadatas=metas)

            # Bảo đảm Closed-World: xóa các ID cũ không còn nằm trong phiên bản hiện tại
            new_id_set = {c["id"] for c in chunks}
            try:
                with self._chroma_lock:
                    old = self.collection.get(include=[])
                    old_ids = old.get("ids") or []
                    stale_ids = [oid for oid in old_ids if oid not in new_id_set]
                    if stale_ids:
                        for i in range(0, len(stale_ids), 256):
                            self.collection.delete(ids=stale_ids[i:i + 256])
            except Exception as del_err:
                logger.warning("[SystemKnowledgeStore] Prune stale IDs warning: %s", del_err)

            source_files = sorted({str(c["metadata"].get("source_file") or "") for c in chunks if c["metadata"].get("source_file")})
            state = {
                "status": "synced",
                "collection": self.collection_name,
                "totalChunks": len(chunks),
                "zonePassportChunks": zone_count,
                "uiElementChunks": elem_count,
                "productDocChunks": doc_count,
                "sourceFilesCount": len(source_files),
                "embeddingModel": embedding_model,
                "fingerprint": fp,
                "lastSyncAt": datetime.now(timezone.utc).replace(tzinfo=None).isoformat(),
            }
            self._save_state(state)
            logger.info(
                "[SystemKnowledgeStore] Synced %s chunks (%s zone passports, %s UI elements, %s doc chunks, model=%s).",
                len(chunks),
                zone_count,
                elem_count,
                doc_count,
                embedding_model,
            )
            return state

    def query_knowledge(
        self,
        query_text: str,
        top_k: int = 5,
        screen: Optional[str] = None,
        doc_type: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Hybrid Search trên `system_knowledge_chunks` (Dense Cosine + Accent-Free Lexical + Synonym Boost)."""
        clean_q = (query_text or "").strip()
        if not clean_q or top_k < 1:
            return []

        try:
            with self._chroma_lock:
                total = self.collection.count()
        except Exception:
            total = 0
        if total == 0:
            self.sync_from_sources(force=False)
            try:
                with self._chroma_lock:
                    total = self.collection.count()
            except Exception:
                total = 0
        if total <= 0:
            return []

        req_doc_type = (doc_type or "").strip()
        if req_doc_type:
            where_filter: Optional[Dict[str, Any]] = {"doc_type": req_doc_type}
        else:
            where_filter = {"doc_type": {"$in": ["zone_passport", "product_doc"]}}

        desired_k = max(top_k * 5, 45) if req_doc_type == "ui_element" else max(top_k * 4, 24)
        q_embs = self.rag_store.embed_query(clean_q)
        raw: Dict[str, Any] = {}
        try:
            with self._chroma_lock:
                cur_total = int(self.collection.count() or 0)
                if cur_total <= 0:
                    return []
                fetch_k = max(1, min(cur_total, desired_k))
                try:
                    raw = self.collection.query(
                        query_embeddings=q_embs,
                        n_results=fetch_k,
                        where=where_filter,
                        include=["documents", "metadatas", "distances"],
                    )
                except Exception:
                    matched = self.collection.get(where=where_filter, include=[])
                    matched_count = len((matched or {}).get("ids") or [])
                    if matched_count <= 0:
                        return []
                    raw = self.collection.query(
                        query_embeddings=q_embs,
                        n_results=max(1, min(fetch_k, matched_count)),
                        where=where_filter,
                        include=["documents", "metadatas", "distances"],
                    )
        except Exception as q_err:
            logger.warning("[SystemKnowledgeStore] Query warning: %s", q_err)
            return []

        ids = (raw.get("ids") or [[]])[0] or []
        docs = (raw.get("documents") or [[]])[0] or []
        metas = (raw.get("metadatas") or [[]])[0] or []
        dists = (raw.get("distances") or [[]])[0] or []

        q_terms = _expand_query_terms(clean_q)
        q_norm = _strip_accents(clean_q)
        scr_filter = (screen or "").strip().lower()

        scored: List[Dict[str, Any]] = []
        for idx, cid in enumerate(ids):
            text = (docs[idx] or "") if idx < len(docs) else ""
            meta = (metas[idx] or {}) if idx < len(metas) else {}
            raw_dist = dists[idx] if idx < len(dists) else None
            dist = float(raw_dist) if raw_dist is not None else 0.35
            dense_sim = max(0.0, 1.0 - dist)

            text_norm = _strip_accents(f"{meta.get('zone', '')} {meta.get('element_id', '')} {meta.get('heading', '')} {text}")
            if q_terms:
                hit_count = sum(1 for t in q_terms if t in text_norm)
                lex_score = min(1.0, (hit_count / len(q_terms)) + (0.25 if q_norm and q_norm in text_norm else 0.0))
            else:
                lex_score = 0.0

            screen_bonus = 0.08 if scr_filter and str(meta.get("screen") or "").lower() == scr_filter else 0.0
            if meta.get("doc_type") == "ui_element":
                hybrid = min(1.0, (0.65 * dense_sim) + (0.35 * lex_score) + screen_bonus)
            else:
                zone_bonus = 0.04 if meta.get("doc_type") == "zone_passport" and hit_count_gt0(q_terms, text_norm) else 0.0
                hybrid = min(1.0, (0.62 * dense_sim) + (0.38 * lex_score) + screen_bonus + zone_bonus)

            item: Dict[str, Any] = {
                "chunkId": cid,
                "docType": meta.get("doc_type", "product_doc"),
                "screen": meta.get("screen", ""),
                "zone": meta.get("zone", ""),
                "sourceFile": meta.get("source_file", ""),
                "heading": meta.get("heading", ""),
                "relevanceScore": round(hybrid * 100, 2),
                "denseScore": round(dense_sim * 100, 2),
                "lexicalScore": round(lex_score * 100, 2),
                "text": text,
            }
            if meta.get("element_id"):
                item["elementId"] = meta.get("element_id", "")
                item["elementType"] = meta.get("element_type", "")
                item["parentZone"] = meta.get("parent_zone", "")
                item["openTriggerId"] = meta.get("open_trigger_id", "")
                item["inputMode"] = meta.get("input_mode", "")
            scored.append(item)

        scored.sort(key=lambda x: x["relevanceScore"], reverse=True)
        return scored[:top_k]

    def get_stats(self) -> Dict[str, Any]:
        try:
            with self._chroma_lock:
                count = self.collection.count()
        except Exception:
            count = 0
        return {
            "collection": self.collection_name,
            "totalChunks": count,
            "zonePassportChunks": self._last_state.get("zonePassportChunks", 0),
            "uiElementChunks": self._last_state.get("uiElementChunks", 0),
            "productDocChunks": self._last_state.get("productDocChunks", 0),
            "sourceFilesCount": self._last_state.get("sourceFilesCount", 0),
            "embeddingModel": self._last_state.get("embeddingModel", getattr(self.rag_store, "embedding_model_name", "unknown")),
            "fingerprint": self._last_state.get("fingerprint", ""),
            "lastSyncAt": self._last_state.get("lastSyncAt"),
        }


def hit_count_gt0(terms: List[str], haystack: str) -> bool:
    return any(t in haystack for t in terms)
