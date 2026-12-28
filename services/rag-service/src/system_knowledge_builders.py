# -*- coding: utf-8 -*-
"""Chunk builders & text helpers for Full-System Closed-World Knowledge RAG."""

from __future__ import annotations

import hashlib
import json
import os
import re
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Optional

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
        here.parent.parent,
        here.parent.parent.parent.parent,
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
    """Sinh tập tài liệu Closed-World Zone Passport từ `quantaUIAddressMap.json`."""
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
    """Lập chỉ mục vector riêng cho từng phần tử tương tác từ `quantaUIAddressMap.json`."""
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

    def _append_chunk(heading: str, content: str) -> None:
        nonlocal chunk_seq
        chunk_seq += 1
        chunks.append({
            "id": f"doc::{source_name}::c{chunk_seq}",
            "text": f"[Tài liệu: {source_name} | Mục: {heading}]\n{content}",
            "metadata": {
                "doc_type": "product_doc",
                "screen": screen,
                "zone": "",
                "source_file": source_name,
                "heading": heading[:120],
                "element_count": 0,
            },
        })

    for sec in sections:
        heading = sec["heading"]
        paragraphs = [p.strip() for p in re.split(r"\n{2,}", sec["body"]) if p.strip()]
        buf = ""
        for para in paragraphs:
            if len(para) > max_len:
                if buf:
                    _append_chunk(heading, buf)
                    buf = ""
                for start in range(0, len(para), max_len - 120):
                    _append_chunk(heading, para[start: start + max_len - 120])
            elif len(buf) + len(para) + 2 > max_len:
                if buf:
                    _append_chunk(heading, buf)
                buf = para
            else:
                buf = f"{buf}\n\n{para}" if buf else para
        if buf:
            _append_chunk(heading, buf)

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
