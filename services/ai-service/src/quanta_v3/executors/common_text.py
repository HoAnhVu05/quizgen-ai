# -*- coding: utf-8 -*-
"""Text matching, argument parsing & SQLite/JSON read helpers for Quanta executors."""

from __future__ import annotations

import json
import math
import os
import re
import unicodedata
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

from .common_http import ensure_shared_on_path

_DEFAULT_SEARCH_PATH = "auth,documents,exams,ai,rag,payments,support,admin,social,public"

def strip_accents(s: str) -> str:
    nfd = unicodedata.normalize("NFD", (s or "").lower())
    return "".join(c for c in nfd if unicodedata.category(c) != "Mn").replace("đ", "d").strip()


def tokenize(s: str) -> List[str]:
    cleaned = re.sub(r"[^a-z0-9@._]+", " ", strip_accents(s))
    return [t for t in cleaned.split() if t]


_GENERIC_TITLE_FILLERS = {
    "giao", "trinh", "bai", "giang", "tai", "lieu", "sach", "mon", "hoc", "phan",
    "de", "thi", "kiem", "tra", "pdf", "docx", "doc", "file", "tap", "chuong", "cua",
}


def _clean_alpha_tokens(s: str) -> List[str]:
    s_split = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", s or "")
    s_split = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", s_split)
    cleaned = re.sub(r"[^a-z0-9]+", " ", strip_accents(s_split))
    return [t for t in cleaned.split() if t]


def _matches_acronym_in(short_tok: str, long_tokens: List[str]) -> bool:
    """Kiểm tra token viết tắt >= 3 ký tự có khớp chữ cái đầu chuỗi từ liên tiếp trong văn bản kia không."""
    n = len(short_tok)
    if n < 3 or len(long_tokens) < n or not short_tok.isalpha():
        return False
    for start in range(0, len(long_tokens) - n + 1):
        initials = "".join(w[0] for w in long_tokens[start : start + n] if w)
        if initials == short_tok:
            return True
    return False


def match_text_score(query: str, candidate: str) -> float:
    """
    So khớp tên thực thể (giáo trình, đề thi, tài liệu) không phân biệt dấu tiếng Việt,
    dấu câu, và tự động nhận diện từ viết tắt theo chữ cái đầu (`HCM` <-> `Hồ Chí Minh`).
    Trả về điểm `[0.0 .. 1.0]` (`0.0` = không khớp).
    """
    if not query or not query.strip():
        return 1.0
    q_clean = " ".join(_clean_alpha_tokens(query))
    c_clean = " ".join(_clean_alpha_tokens(candidate))
    if not q_clean:
        return 0.0
    if not c_clean:
        return 0.0
    if q_clean == c_clean:
        return 1.0
    if re.search(rf"(?:^| ){re.escape(q_clean)}(?:$| )", c_clean):
        return 0.92
    if len(q_clean) >= 4 and " " not in q_clean and q_clean in c_clean:
        return 0.85

    q_all = q_clean.split()
    c_all = c_clean.split()
    q_core = [t for t in q_all if t not in _GENERIC_TITLE_FILLERS] or q_all
    c_core = [t for t in c_all if t not in _GENERIC_TITLE_FILLERS] or c_all
    c_set = set(c_all)

    matched = 0
    for qt in q_core:
        if qt in c_set or any(len(qt) >= 3 and qt in ct for ct in c_core):
            matched += 1
        elif _matches_acronym_in(qt, c_all):
            matched += 1
        else:
            # Kiểm tra chiều ngược: token viết tắt nằm trong tên file (vd `hcm` trong file, `ho chi minh` trong query)
            for ct in c_core:
                if len(ct) >= 3 and _matches_acronym_in(ct, q_all):
                    matched += 1
                    break

    if matched == 0:
        return 0.0
    cov = matched / max(1, len(q_core))
    min_needed = 1 if len(q_core) <= 1 else 2
    if matched < min_needed or cov < 0.55:
        return 0.0
    return round(min(0.89, 0.5 + 0.38 * cov), 3)


def parse_bounded_int(
    val: Any,
    default: Optional[int] = None,
    *,
    min_val: Optional[int] = None,
    max_val: Optional[int] = None,
    clamp: bool = False,
) -> Tuple[Optional[int], bool]:
    """Parse số nguyên an toàn; reject bool/float-lẻ/chuỗi rác, kiểm tra hoặc clamp biên [min_val..max_val]."""
    if val is None or (isinstance(val, str) and not val.strip()):
        return default, True
    if isinstance(val, bool):
        return None, False
    parsed: Optional[int] = None
    if isinstance(val, int):
        parsed = val
    elif isinstance(val, float):
        if math.isnan(val) or math.isinf(val) or not val.is_integer():
            return None, False
        parsed = int(val)
    else:
        s = str(val).strip()
        if not re.fullmatch(r"[+-]?\d+", s):
            return None, False
        parsed = int(s)
    if clamp:
        if min_val is not None and parsed < min_val:
            parsed = min_val
        if max_val is not None and parsed > max_val:
            parsed = max_val
        return parsed, True
    if min_val is not None and parsed < min_val:
        return parsed, False
    if max_val is not None and parsed > max_val:
        return parsed, False
    return parsed, True


def parse_bool_arg(val: Any, default: Optional[bool] = None) -> Optional[bool]:
    """Ép kiểu bool chuẩn xác cho tham số JSON/string (`'false'`/`'0'` -> False, `'true'`/`'1'` -> True)."""
    if val is None:
        return default
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        if val in (0, 1):
            return bool(val)
        return default
    if isinstance(val, str):
        s = val.strip().lower()
        if s in ("true", "1", "yes", "on", "bat", "bật"):
            return True
        if s in ("false", "0", "no", "off", "tat", "tắt"):
            return False
    return default


def extract_search_query(args: Optional[Dict[str, Any]], *extra_keys: str) -> str:
    """Trích xuất chuỗi tìm kiếm chuẩn hóa từ các alias phổ biến (`query | keyword | q | search`)."""
    if not isinstance(args, dict):
        return ""
    for key in ("query", "keyword", "q", "search", *extra_keys):
        val = args.get(key)
        if val is not None:
            txt = str(val).strip()
            if txt:
                return txt
    return ""


def escape_like(s: str, esc: str = "!") -> str:
    """Escape wildcard SQL LIKE (`!`, `%`, `_`) để tìm kiếm chữ nguyên văn an toàn trên SQLite & PostgreSQL."""
    return str(s or "").replace(esc, esc + esc).replace("%", f"{esc}%").replace("_", f"{esc}_")


def match_text_query(query: str, candidate: str) -> bool:
    return match_text_score(query, candidate) > 0.0


def has_backing_store(path: str) -> bool:
    ensure_shared_on_path()
    try:
        from shared.db_compat import is_postgres_active
        return is_postgres_active() or os.path.exists(path)
    except ImportError:
        return os.path.exists(path)


def _serialize_sql_value(val: Any) -> Any:
    if isinstance(val, (datetime, date)):
        return val.isoformat()
    if isinstance(val, Decimal):
        return int(val) if val == val.to_integral_value() else float(val)
    if isinstance(val, UUID):
        return str(val)
    if isinstance(val, (bytes, bytearray)):
        return bytes(val).decode("utf-8", errors="replace")
    return val


def db_query(
    db_path: str,
    sql: str,
    params: tuple = (),
    search_path: str = _DEFAULT_SEARCH_PATH,
) -> List[Dict[str, Any]]:
    ensure_shared_on_path()
    try:
        from shared.db_compat import open_db_connection
    except ImportError:
        return []
    conn = open_db_connection(db_path, search_path=search_path, readonly=True, timeout=5.0)
    if not conn:
        return []
    try:
        rows = conn.execute(sql, params).fetchall()
        return [{str(k): _serialize_sql_value(v) for k, v in dict(r).items()} for r in rows]
    except Exception:
        return []
    finally:
        conn.close()


def read_social_store_sync(path: str) -> List[Dict[str, Any]]:
    ensure_shared_on_path()
    try:
        from shared.db_compat import read_social_store
        return read_social_store(path)
    except Exception:
        return []

