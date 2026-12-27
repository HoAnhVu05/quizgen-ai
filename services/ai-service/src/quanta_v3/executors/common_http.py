# -*- coding: utf-8 -*-
"""Service URL, header, HTTP JSON & preference sync helpers for Quanta executors."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx

_THIS_FILE = Path(__file__).resolve()


def _common():
    return sys.modules.get(f"{__package__}.common") or sys.modules[__name__]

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
        cur = await _common().http_get_json(prefs_url, headers=headers, timeout=timeout)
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
    return await _common().http_put_json(
        prefs_url,
        headers=headers,
        json_body=payload,
        timeout=timeout,
    )

