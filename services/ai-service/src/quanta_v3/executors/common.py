# -*- coding: utf-8 -*-
"""
Quanta v3.0 — Shared Executor Helpers (`executors/common.py`):
- Docker-safe service URLs (`DOCUMENT_SERVICE_URL`, `EXAM_SERVICE_URL`, `RAG_SERVICE_URL`,
  `SUPPORT_SERVICE_URL`, `PAYMENT_SERVICE_URL`, `AUTH_SERVICE_URL`).
- `shared/db_compat.py` query helpers + verified user profile lookup (`AUTH_DB`).
- Feature flags maintenance check, and normalized `{ok, id, items, url, error}` builders.
"""

from __future__ import annotations

import json
import os
import re
import sys
import unicodedata
from datetime import date, datetime
from decimal import Decimal
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

import httpx

_THIS_FILE = Path(__file__).resolve()
AI_SERVICE_DIR = _THIS_FILE.parents[3] if len(_THIS_FILE.parents) > 3 else _THIS_FILE.parent
SERVICES_ROOT = AI_SERVICE_DIR.parent if AI_SERVICE_DIR.parent.exists() else Path("/app")

DOCS_DB = str(SERVICES_ROOT / "document-service" / "data" / "documents.db")
EXAM_DB = str(SERVICES_ROOT / "exam-service" / "data" / "exam.db")
AUTH_DB = str(SERVICES_ROOT / "auth-service" / "data" / "auth.db")
PAYMENT_DB = str(SERVICES_ROOT / "payment-service" / "data" / "payment.db")
SUPPORT_DB = str(SERVICES_ROOT / "support-service" / "data" / "support.db")
ADMIN_DB = str(SERVICES_ROOT / "admin-service" / "data" / "admin.db")
RAG_DB = str(SERVICES_ROOT / "rag-service" / "data" / "rag.db")
AI_DB = str(AI_SERVICE_DIR / "data" / "ai.db")

QGROUPS_PATH = str(SERVICES_ROOT / "document-service" / "data" / "qgroups.json")
FRIEND_REQUESTS_PATH = str(SERVICES_ROOT / "document-service" / "data" / "friend_requests.json")
QGROUP_INVITATIONS_PATH = str(SERVICES_ROOT / "document-service" / "data" / "qgroup_invitations.json")
FORUM_POSTS_PATH = str(SERVICES_ROOT / "document-service" / "data" / "forum_posts.json")

_DEFAULT_SEARCH_PATH = "auth,documents,exams,ai,rag,payments,support,admin,social,public"


def ensure_shared_on_path() -> None:
    for cand in (*_THIS_FILE.parents, Path("/app")):
        if (cand / "shared" / "db_compat.py").exists():
            s = str(cand)
            if s not in sys.path:
                sys.path.insert(0, s)
            return


def service_url(env_name: str, docker_host: str, local_port: int) -> str:
    val = os.getenv(env_name, "").strip()
    if val:
        return val.rstrip("/")
    if os.path.exists("/.dockerenv"):
        return f"http://{docker_host}:{local_port}"
    return f"http://127.0.0.1:{local_port}"


def document_service_url() -> str:
    return service_url("DOCUMENT_SERVICE_URL", "document-service", 8002)


def rag_service_url() -> str:
    return service_url("RAG_SERVICE_URL", "rag-service", 8003)


def exam_service_url() -> str:
    return service_url("EXAM_SERVICE_URL", "exam-service", 8005)


def support_service_url() -> str:
    return service_url("SUPPORT_SERVICE_URL", "support-service", 8008)


def payment_service_url() -> str:
    return service_url("PAYMENT_SERVICE_URL", "payment-service", 8007)


def auth_service_url() -> str:
    return service_url("AUTH_SERVICE_URL", "auth-service", 8001)


def admin_service_url() -> str:
    return service_url("ADMIN_SERVICE_URL", "admin-service", 8006)


def student_service_url() -> str:
    return service_url("STUDENT_SERVICE_URL", "student-service", 8009)


def build_internal_headers(
    user_id: str = "",
    user_email: str = "",
    role: str = "",
    context: Optional[Dict[str, Any]] = None,
) -> Dict[str, str]:
    headers: Dict[str, str] = {}
    gw_secret = os.getenv("INTERNAL_GATEWAY_SECRET", "").strip()
    if gw_secret:
        headers["X-Internal-Gateway-Secret"] = gw_secret
    if user_id:
        headers["X-User-Id"] = user_id
    if user_email:
        headers["X-User-Email"] = user_email
    if role:
        headers["X-User-Role"] = role
    ctx = context or {}
    auth_hdr = str(ctx.get("authorization") or ctx.get("_authHeader") or "").strip()
    if auth_hdr:
        headers["Authorization"] = auth_hdr
    return headers


async def http_get_json(
    url: str,
    headers: Optional[Dict[str, str]] = None,
    params: Optional[Dict[str, Any]] = None,
    timeout: float = 2.0,
) -> Optional[Any]:
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.get(url, headers=headers, params=params)
            if resp.status_code == 200:
                return resp.json()
    except Exception:
        return None
    return None


def http_get_json_sync(
    url: str,
    headers: Optional[Dict[str, str]] = None,
    params: Optional[Dict[str, Any]] = None,
    timeout: float = 1.2,
) -> Tuple[Optional[Any], int]:
    """Sync HTTP GET JSON returning `(data_or_none, status_code)` (`0` when unreachable)."""
    try:
        req_timeout = httpx.Timeout(timeout, connect=min(0.25, timeout))
        with httpx.Client(timeout=req_timeout) as client:
            resp = client.get(url, headers=headers, params=params)
            if resp.status_code == 200:
                return resp.json(), 200
            return None, int(resp.status_code)
    except Exception:
        return None, 0


async def http_post_json(
    url: str,
    headers: Optional[Dict[str, str]] = None,
    json_body: Optional[Dict[str, Any]] = None,
    timeout: float = 6.0,
) -> Optional[Any]:
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(url, headers=headers, json=json_body or {})
            if 200 <= resp.status_code < 300:
                return resp.json() if resp.content else {"ok": True}
    except Exception:
        return None
    return None


async def http_put_json(
    url: str,
    headers: Optional[Dict[str, str]] = None,
    json_body: Optional[Dict[str, Any]] = None,
    timeout: float = 6.0,
) -> Optional[Any]:
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.put(url, headers=headers, json=json_body or {})
            if 200 <= resp.status_code < 300:
                return resp.json() if resp.content else {"ok": True}
    except Exception:
        return None
    return None


async def http_patch_json(
    url: str,
    headers: Optional[Dict[str, str]] = None,
    json_body: Optional[Dict[str, Any]] = None,
    timeout: float = 6.0,
) -> Optional[Any]:
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.patch(url, headers=headers, json=json_body or {})
            if 200 <= resp.status_code < 300:
                return resp.json() if resp.content else {"ok": True}
    except Exception:
        return None
    return None


async def http_delete_json(
    url: str,
    headers: Optional[Dict[str, str]] = None,
    params: Optional[Dict[str, Any]] = None,
    timeout: float = 6.0,
) -> Optional[Any]:
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.delete(url, headers=headers, params=params)
            if 200 <= resp.status_code < 300:
                return resp.json() if resp.content else {"ok": True}
    except Exception:
        return None
    return None


async def http_json_with_status(
    method: str,
    url: str,
    *,
    headers: Optional[Dict[str, str]] = None,
    params: Optional[Dict[str, Any]] = None,
    json_body: Optional[Dict[str, Any]] = None,
    timeout: float = 6.0,
) -> Dict[str, Any]:
    """HTTP JSON helper trả kèm `ok`, `status_code`, `data`, `error` (không ném ngoại lệ)."""
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            kwargs: Dict[str, Any] = {"headers": headers, "params": params}
            if json_body is not None:
                kwargs["json"] = json_body
            resp = await client.request(method.upper(), url, **kwargs)
        try:
            data = resp.json() if resp.content else {}
        except Exception:
            data = {"text": resp.text}
        if 200 <= resp.status_code < 300:
            return {"ok": True, "status_code": resp.status_code, "data": data, "error": ""}
        detail = data.get("detail") if isinstance(data, dict) else str(data)
        return {
            "ok": False,
            "status_code": resp.status_code,
            "data": data,
            "error": f"HTTP_{resp.status_code}:{detail or resp.status_code}",
        }
    except httpx.TimeoutException as exc:
        return {"ok": False, "status_code": 0, "data": None, "error": f"UPSTREAM_TIMEOUT:{type(exc).__name__}"}
    except Exception as exc:
        detail = str(exc).strip() or type(exc).__name__
        return {"ok": False, "status_code": 0, "data": None, "error": f"SERVICE_UNAVAILABLE:{detail}"}


async def sync_auth_preferences(
    ctx: Optional[Dict[str, Any]],
    updates: Dict[str, Any],
    timeout: float = 2.5,
) -> Optional[Any]:
    """Đồng bộ tùy chọn người dùng (best-effort async) sang `PUT {auth_service_url()}/preferences`.

    Khi `updates` chứa thông tin mute/pin Q-Group (`mutedGroupId`, `qgroupMuted`, `pinnedGroupId`, `qgroupPinned`),
    tự động `GET /preferences` trước để gộp/xóa ID vào mảng chuẩn `mutedGroups` / `pinnedGroups`.
    """
    if not isinstance(updates, dict) or not updates:
        return None
    safe_ctx = ctx or {}
    uid = str(safe_ctx.get("userId") or safe_ctx.get("user_id") or "").strip()
    email = str(safe_ctx.get("userEmail") or safe_ctx.get("user_email") or "").strip().lower()
    role = str(safe_ctx.get("userRole") or safe_ctx.get("role") or "lecturer").strip().lower()
    if not email and uid in ("", "guest-copilot"):
        return None

    headers = build_internal_headers(uid, email, role, safe_ctx)
    prefs_url = f"{auth_service_url()}/preferences"
    transient_keys = {"mutedGroupId", "muted", "qgroupMuted", "pinnedGroupId", "pinned", "qgroupPinned"}
    needs_group_merge = any(k in updates for k in transient_keys)

    payload: Dict[str, Any] = {
        k: v for k, v in updates.items() if k not in transient_keys and v is not None
    }

    if needs_group_merge:
        cur = await http_get_json(prefs_url, headers=headers, timeout=timeout)
        cur_dict = cur if isinstance(cur, dict) else {}

        muted_set: List[str] = [
            str(x).strip()
            for x in (updates.get("mutedGroups") if isinstance(updates.get("mutedGroups"), list) else (cur_dict.get("mutedGroups") or []))
            if str(x).strip()
        ]
        pinned_set: List[str] = [
            str(x).strip()
            for x in (updates.get("pinnedGroups") if isinstance(updates.get("pinnedGroups"), list) else (cur_dict.get("pinnedGroups") or []))
            if str(x).strip()
        ]

        def _apply_toggle(lst: List[str], gid: str, flag: bool) -> List[str]:
            clean_gid = str(gid or "").strip()
            if not clean_gid:
                return lst
            if flag:
                return lst if clean_gid in lst else [*lst, clean_gid]
            return [x for x in lst if x != clean_gid]

        has_mute_delta = False
        if isinstance(updates.get("qgroupMuted"), dict):
            has_mute_delta = True
            for gid, flag in updates["qgroupMuted"].items():
                muted_set = _apply_toggle(muted_set, str(gid), bool(flag))
        if updates.get("mutedGroupId") and "muted" in updates:
            has_mute_delta = True
            muted_set = _apply_toggle(muted_set, str(updates["mutedGroupId"]), bool(updates["muted"]))
        if has_mute_delta or "mutedGroups" in updates:
            payload["mutedGroups"] = muted_set

        has_pin_delta = False
        if isinstance(updates.get("qgroupPinned"), dict):
            has_pin_delta = True
            for gid, flag in updates["qgroupPinned"].items():
                pinned_set = _apply_toggle(pinned_set, str(gid), bool(flag))
        if updates.get("pinnedGroupId") and "pinned" in updates:
            has_pin_delta = True
            pinned_set = _apply_toggle(pinned_set, str(updates["pinnedGroupId"]), bool(updates["pinned"]))
        if has_pin_delta or "pinnedGroups" in updates:
            payload["pinnedGroups"] = pinned_set

        if "showParticles" not in payload and "showParticles" in cur_dict:
            payload["showParticles"] = bool(cur_dict["showParticles"])
        if "visualMode" not in payload and "visualMode" in cur_dict:
            payload["visualMode"] = bool(cur_dict["visualMode"])

    if not payload:
        return None
    return await http_put_json(
        prefs_url,
        headers=headers,
        json_body=payload,
        timeout=timeout,
    )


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
    cleaned = re.sub(r"[^a-z0-9]+", " ", strip_accents(s))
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


def _runtime_store_module():
    try:
        from .. import shared_runtime_store as _srs
        return _srs
    except (ImportError, ValueError):
        try:
            from src.quanta_v3 import shared_runtime_store as _srs
            return _srs
        except ImportError:
            try:
                from quanta_v3 import shared_runtime_store as _srs
                return _srs
            except ImportError:
                return None


def _dev_fallback_module():
    try:
        from .. import dev_db_fallback as _dbf
        return _dbf
    except (ImportError, ValueError):
        try:
            from src.quanta_v3 import dev_db_fallback as _dbf
            return _dbf
        except ImportError:
            from quanta_v3 import dev_db_fallback as _dbf
            return _dbf


def fetch_system_master_config_sync(timeout: float = 1.2) -> Dict[str, Any]:
    """Lấy `system_master_config` theo thứ tự: Cache (Redis/RAM) -> HTTP `/system-config` -> Dev DB fallback (nếu bật)."""
    cache_key = "quanta:v3:system_master_config"
    srs = _runtime_store_module()
    if srs is not None:
        try:
            cached = srs.get_cached_json(cache_key)
            if isinstance(cached, dict):
                return cached
        except Exception:
            pass

    data, status_code = http_get_json_sync(
        f"{admin_service_url()}/system-config",
        headers=build_internal_headers(),
        timeout=timeout,
    )
    if status_code == 200 and isinstance(data, dict):
        cfg = data.get("config") if isinstance(data.get("config"), dict) else data
        if isinstance(cfg, dict):
            if srs is not None:
                try:
                    srs.set_cached_json(cache_key, cfg, ttl_seconds=20.0)
                except Exception:
                    pass
            return cfg

    if status_code == 0 or status_code >= 500:
        dbf = _dev_fallback_module()
        if dbf.is_cross_db_fallback_allowed():
            cfg = dbf.fallback_read_system_master_config(db_query_fn=db_query)
            if isinstance(cfg, dict) and cfg:
                if srs is not None:
                    try:
                        srs.set_cached_json(cache_key, cfg, ttl_seconds=10.0)
                    except Exception:
                        pass
                return cfg
    return {}


get_system_operational_config_sync = fetch_system_master_config_sync


def resolve_verified_user_profile(
    effective_user_id: str,
    user_email: str,
    context: Dict[str, Any],
) -> Dict[str, Any]:
    """Lấy thông tin user xác thực HTTP-first (`auth-service /internal/users/resolve`), fallback `AUTH_DB` nếu được phép."""
    profile: Dict[str, Any] = {
        "user_id": effective_user_id or "",
        "owner_ids": [],
        "email": (context.get("verifiedUserEmail") or user_email or "").strip().lower(),
        "role": str(context.get("verifiedUserRole") or context.get("userRole") or context.get("role") or "").strip().lower(),
        "university": str(context.get("universityName") or "").strip(),
        "faculty": str(context.get("facultyName") or "").strip(),
    }
    raw_ids = [
        x for x in (context.get("verifiedUserId"), effective_user_id, profile["email"])
        if x and str(x).strip()
    ]
    seen_ids: List[str] = []
    for x in raw_ids:
        sx = str(x).strip()
        if sx not in seen_ids:
            seen_ids.append(sx)

    non_guest = [c for c in seen_ids if c != "guest-copilot"]
    if non_guest:
        q_uid = str(context.get("verifiedUserId") or effective_user_id or "").strip()
        if q_uid == "guest-copilot":
            q_uid = ""
        q_email = profile["email"]
        params: Dict[str, Any] = {}
        if q_uid:
            params["user_id"] = q_uid
        if q_email:
            params["email"] = q_email
        if not params and non_guest:
            params["identifier"] = non_guest[0]
        headers = build_internal_headers(q_uid, q_email, profile["role"], context)
        remote, status_code = http_get_json_sync(
            f"{auth_service_url()}/internal/users/resolve",
            headers=headers,
            params=params,
            timeout=1.2,
        )
        if status_code == 200 and isinstance(remote, dict):
            if remote.get("exists") and isinstance(remote.get("user"), dict):
                r = remote["user"]
                if r.get("id"):
                    rid = str(r["id"]).strip()
                    profile["user_id"] = rid
                    if rid not in seen_ids:
                        seen_ids.insert(0, rid)
                for oid in (r.get("owner_ids") or []):
                    soid = str(oid or "").strip()
                    if soid and soid not in seen_ids:
                        seen_ids.append(soid)
                if r.get("email"):
                    profile["email"] = str(r["email"]).strip().lower()
                if r.get("role"):
                    profile["role"] = str(r["role"]).strip().lower()
                if r.get("university") and not profile["university"]:
                    profile["university"] = str(r["university"]).strip()
                if (r.get("faculty") or r.get("department")) and not profile["faculty"]:
                    profile["faculty"] = str(r.get("faculty") or r.get("department")).strip()
            profile["owner_ids"] = seen_ids
            return profile
        if status_code == 404:
            profile["owner_ids"] = seen_ids
            return profile

        dbf = _dev_fallback_module()
        if (status_code == 0 or status_code >= 500) and dbf.is_cross_db_fallback_allowed():
            r = dbf.fallback_resolve_auth_user(
                non_guest,
                db_query_fn=db_query,
                has_store_fn=has_backing_store,
            )
            if r:
                if r.get("id"):
                    rid = str(r["id"]).strip()
                    profile["user_id"] = rid
                    if rid not in seen_ids:
                        seen_ids.insert(0, rid)
                if r.get("email"):
                    profile["email"] = str(r["email"]).strip().lower()
                if r.get("role"):
                    profile["role"] = str(r["role"]).strip().lower()
                if r.get("university") and not profile["university"]:
                    profile["university"] = str(r["university"]).strip()
                if (r.get("faculty") or r.get("department")) and not profile["faculty"]:
                    profile["faculty"] = str(r.get("faculty") or r.get("department")).strip()
    if not profile["role"]:
        auth_hdr = str(context.get("authorization") or context.get("_authHeader") or "").strip()
        if auth_hdr:
            raw_tok = auth_hdr[7:].strip() if auth_hdr.lower().startswith("bearer ") else auth_hdr
            try:
                from ...auth import decode_jwt_token
                tok_payload = decode_jwt_token(raw_tok)
                tok_role = str(tok_payload.get("role") or "").strip().lower()
                if tok_role:
                    profile["role"] = tok_role
                if not profile["user_id"]:
                    tok_uid = str(tok_payload.get("id") or tok_payload.get("user_id") or tok_payload.get("sub") or "").strip()
                    if tok_uid:
                        profile["user_id"] = tok_uid
                        if tok_uid not in seen_ids:
                            seen_ids.insert(0, tok_uid)
                if not profile["email"]:
                    tok_em = str(tok_payload.get("email") or "").strip().lower()
                    if tok_em and "@" in tok_em:
                        profile["email"] = tok_em
                        if tok_em not in seen_ids:
                            seen_ids.append(tok_em)
            except Exception as exc:
                logger.debug(f"[QUANTA] JWT fallback decode skipped: {exc}")
    profile["owner_ids"] = seen_ids
    return profile


def _expand_owner_alias_keys(*values: Optional[str]) -> set[str]:
    keys: set[str] = set()
    for raw in values:
        clean = str(raw or "").strip().lower()
        if not clean or clean == "guest-copilot":
            continue
        keys.add(clean)
        if "__" in clean:
            base = clean.split("__", 1)[0].strip()
            if base and base != "guest-copilot":
                keys.add(base)
    return keys


def can_access_document(doc_row: Dict[str, Any], effective_user_id: str, user_email: str) -> bool:
    if bool(doc_row.get("is_shared") if "is_shared" in doc_row else doc_row.get("isShared")):
        return True
    owner_keys = _expand_owner_alias_keys(effective_user_id, user_email)
    row_keys = _expand_owner_alias_keys(str(doc_row.get("user_id") or doc_row.get("userId") or ""))
    return bool(row_keys and (row_keys & owner_keys))


def norm_result(
    ok: bool,
    *,
    item_id: Optional[str] = None,
    items: Optional[List[Any]] = None,
    url: Optional[str] = None,
    error: Optional[str] = None,
    action: Optional[Dict[str, Any]] = None,
    actions: Optional[List[Dict[str, Any]]] = None,
    rag_sources: Optional[List[Dict[str, Any]]] = None,
    extra: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    out: Dict[str, Any] = {
        "ok": bool(ok),
        "id": item_id or "",
        "items": items if isinstance(items, list) else [],
        "url": url or "",
        "error": error or "",
    }
    if action is not None:
        out["action"] = action
    if actions is not None:
        out["actions"] = actions
    if rag_sources:
        out["rag_sources"] = rag_sources
    if extra:
        out.update(extra)
    return out


def get_system_feature_flags(context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    ctx = context or {}
    ui_snap = ctx.get("uiSnapshot") if isinstance(ctx.get("uiSnapshot"), dict) else {}
    snap_global = ui_snap.get("global") if isinstance(ui_snap.get("global"), dict) else {}
    if isinstance(snap_global.get("featureFlags"), dict):
        return snap_global["featureFlags"]
    cfg = fetch_system_master_config_sync(timeout=1.2)
    flags = cfg.get("feature_flags") if isinstance(cfg, dict) else None
    return flags if isinstance(flags, dict) else {}


def get_token_quota_summary(uid: str, email: str) -> Optional[Dict[str, Any]]:
    """Lấy thống kê Lượt Token Cá Nhân thực tế từ `token_quota.py` để đồng bộ với UI Bảng giá / Quota."""
    try:
        try:
            from ...token_quota import get_user_token_quota_status
        except (ImportError, ValueError):
            from src.token_quota import get_user_token_quota_status
        q_raw = get_user_token_quota_status(uid or email, email or None)
        if not isinstance(q_raw, dict):
            return None
        return {
            "planCode": q_raw.get("planCode"),
            "planName": q_raw.get("planName"),
            "effectiveUsed": int(q_raw.get("effectiveUsed") or 0),
            "effectiveLimit": int(q_raw.get("effectiveLimit") or 0),
            "remainingTokens": int(q_raw.get("remainingTokens") or 0),
            "usagePercent": float(q_raw.get("usagePercent") or 0.0),
            "isOverQuota": bool(q_raw.get("isOverQuota")),
            "ragTokensUsed": int(q_raw.get("ragTokensUsed") or 0),
            "llmTokensUsed": int(q_raw.get("llmTokensUsed") or 0),
        }
    except Exception:
        return None
