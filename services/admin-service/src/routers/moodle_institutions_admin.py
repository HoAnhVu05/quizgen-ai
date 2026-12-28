# -*- coding: utf-8 -*-
"""Admin management for linked Moodle/Courses institutions and plugin ZIP download."""

from __future__ import annotations

import io
import ipaddress
import json
import logging
import os
import re
import socket
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..auth import get_current_admin
from ..database import get_db
from ..models import AdminAuditLogDB, AdminConfigDB

logger = logging.getLogger("admin-service.moodle_institutions")
router = APIRouter(tags=["Moodle Institutions Admin"])

CONFIG_KEY = "moodle_linked_institutions"
DEFAULT_SERVICE = "quizgen_bridge"
_DOMAIN_RE = re.compile(r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}$")
_SAFE_SLUG_RE = re.compile(r"[^a-z0-9-]+")
_ALLOWED_PLUGIN_EXTS = {".php", ".xml", ".css", ".js", ".json", ".md", ".txt", ".svg", ".png"}


def _utc_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _is_production() -> bool:
    env = (os.getenv("ENVIRONMENT") or os.getenv("APP_ENV") or "development").strip().lower()
    return env in ("production", "prod")


def _normalize_domain(raw: str) -> str:
    return str(raw or "").strip().lower().lstrip("@").rstrip(".")


def _normalize_moodle_url(raw_url: str) -> str:
    clean = str(raw_url or "").strip().rstrip("/")
    parsed = urlparse(clean)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise HTTPException(status_code=400, detail=f"Địa chỉ Moodle không hợp lệ: '{raw_url}'. Chỉ chấp nhận http:// hoặc https://.")
    return f"{parsed.scheme}://{parsed.netloc}{parsed.path.rstrip('/')}"


def _is_private_or_reserved_ip(raw_ip: str) -> bool:
    try:
        ip_obj = ipaddress.ip_address(raw_ip)
    except ValueError:
        return False
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def _assert_url_allowed_for_env(moodle_url: str, *, resolve_dns: bool = False) -> None:
    if not _is_production():
        return
    parsed = urlparse(moodle_url)
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host or host == "localhost" or host.endswith((".local", ".internal", ".localhost")):
        raise HTTPException(status_code=400, detail="Không cho phép dùng địa chỉ nội bộ hoặc localhost trong môi trường Production.")
    if _is_private_or_reserved_ip(host):
        raise HTTPException(status_code=400, detail="Không cho phép dùng IP nội bộ/loopback trong môi trường Production.")
    if resolve_dns:
        try:
            infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
        except socket.gaierror as exc:
            raise HTTPException(status_code=400, detail=f"Không thể phân giải tên miền '{host}': {exc}")
        for info in infos:
            addr = info[4][0]
            if _is_private_or_reserved_ip(addr):
                raise HTTPException(status_code=400, detail="Tên miền trỏ về địa chỉ IP nội bộ/riêng tư (bị chặn chống SSRF).")


def _make_inst_id(domain: str) -> str:
    slug = _SAFE_SLUG_RE.sub("-", domain.lower()).strip("-") or "inst"
    return f"mdl-{slug[:48]}"


def _seed_institutions_from_env() -> List[Dict[str, Any]]:
    now = _utc_iso()
    seeded: List[Dict[str, Any]] = []
    seen: set[str] = set()
    raw_json = (os.getenv("MOODLE_INSTITUTION_DOMAINS_JSON") or "").strip()
    if raw_json:
        try:
            parsed = json.loads(raw_json)
            raw_items = (
                parsed
                if isinstance(parsed, list)
                else (
                    [{"domain": k, **(v if isinstance(v, dict) else {"moodleUrl": v})} for k, v in parsed.items()]
                    if isinstance(parsed, dict)
                    else []
                )
            )
            for item in raw_items:
                if not isinstance(item, dict):
                    continue
                domain = _normalize_domain(str(item.get("domain") or ""))
                moodle_url = str(item.get("moodleUrl") or item.get("url") or "").strip().rstrip("/")
                if not domain or domain in seen or not moodle_url:
                    continue
                seen.add(domain)
                seeded.append({
                    "id": str(item.get("id") or _make_inst_id(domain)),
                    "domain": domain,
                    "name": str(item.get("name") or domain).strip() or domain,
                    "moodleUrl": moodle_url,
                    "service": str(item.get("service") or DEFAULT_SERVICE).strip() or DEFAULT_SERVICE,
                    "enabled": bool(item.get("enabled", True)),
                    "updatedAt": now,
                })
        except Exception as err:
            logger.warning("Invalid MOODLE_INSTITUTION_DOMAINS_JSON seed: %s", err)

    uth_url = (os.getenv("UTH_MOODLE_BASE_URL") or "").strip().rstrip("/")
    if uth_url and "ut.edu.vn" not in seen:
        seeded.append({
            "id": _make_inst_id("ut.edu.vn"),
            "domain": "ut.edu.vn",
            "name": "UTH Courses",
            "moodleUrl": uth_url,
            "service": DEFAULT_SERVICE,
            "enabled": True,
            "updatedAt": now,
        })
    return seeded


def _load_institutions_from_db(db: Session) -> tuple[List[Dict[str, Any]], bool]:
    row = db.query(AdminConfigDB).filter_by(key=CONFIG_KEY).first()
    if row and row.value:
        try:
            parsed = json.loads(row.value)
            if isinstance(parsed, list):
                return parsed, True
        except Exception as err:
            logger.warning("Failed to parse %s: %s", CONFIG_KEY, err)
    return _seed_institutions_from_env(), False


class MoodleInstitutionItem(BaseModel):
    id: Optional[str] = None
    domain: str
    name: str
    moodleUrl: str
    service: Optional[str] = DEFAULT_SERVICE
    enabled: Optional[bool] = True


class UpdateMoodleInstitutionsRequest(BaseModel):
    institutions: List[MoodleInstitutionItem]


class TestMoodleInstitutionRequest(BaseModel):
    moodleUrl: str


@router.get("/moodle-institutions")
@router.get("/admin/moodle-institutions")
def list_moodle_institutions(db: Session = Depends(get_db)):
    items, from_db = _load_institutions_from_db(db)
    return {"institutions": items, "source": "database" if from_db else "env_seed"}


@router.put("/moodle-institutions")
@router.put("/admin/moodle-institutions")
def update_moodle_institutions(
    payload: UpdateMoodleInstitutionsRequest,
    db: Session = Depends(get_db),
    admin_info: Dict[str, Any] = Depends(get_current_admin),
):
    now = _utc_iso()
    cleaned: List[Dict[str, Any]] = []
    seen_domains: set[str] = set()
    for item in payload.institutions:
        domain = _normalize_domain(item.domain)
        if not _DOMAIN_RE.match(domain):
            raise HTTPException(status_code=400, detail=f"Tên miền không hợp lệ: '{item.domain}'. Ví dụ đúng: ut.edu.vn")
        if domain in seen_domains:
            raise HTTPException(status_code=400, detail=f"Tên miền bị trùng lặp: '{domain}'.")
        seen_domains.add(domain)
        moodle_url = _normalize_moodle_url(item.moodleUrl)
        _assert_url_allowed_for_env(moodle_url, resolve_dns=False)
        name = str(item.name or "").strip()[:120] or domain
        service = str(item.service or DEFAULT_SERVICE).strip()[:64] or DEFAULT_SERVICE
        inst_id = str(item.id or _make_inst_id(domain)).strip()[:64] or _make_inst_id(domain)
        cleaned.append({
            "id": inst_id,
            "domain": domain,
            "name": name,
            "moodleUrl": moodle_url,
            "service": service,
            "enabled": bool(True if item.enabled is None else item.enabled),
            "updatedAt": now,
        })

    serialized = json.dumps(cleaned, ensure_ascii=False)
    row = db.query(AdminConfigDB).filter_by(key=CONFIG_KEY).first()
    if row:
        row.value = serialized
        row.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    else:
        db.add(AdminConfigDB(
            key=CONFIG_KEY,
            value=serialized,
            description="Danh sách trường liên kết Moodle/Courses theo tên miền email",
        ))

    actor = str(admin_info.get("email") or "admin@quizgen.ai").strip().lower()
    db.add(AdminAuditLogDB(
        actor_email=actor,
        action="ADMIN_UPDATE_MOODLE_INSTITUTIONS",
        detail=f"Cập nhật {len(cleaned)} trường liên kết Moodle ({', '.join(i['domain'] for i in cleaned) or 'trống'}).",
        severity="info",
        ip_address="Admin Console",
    ))
    db.commit()
    return {"status": "success", "institutions": cleaned, "count": len(cleaned)}


@router.post("/moodle-institutions/test")
@router.post("/admin/moodle-institutions/test")
def test_moodle_institution(payload: TestMoodleInstitutionRequest):
    base_url = _normalize_moodle_url(payload.moodleUrl)
    _assert_url_allowed_for_env(base_url, resolve_dns=True)
    tested_url = f"{base_url}/login/token.php"
    t0 = time.monotonic()
    try:
        with httpx.Client(follow_redirects=False, timeout=6.0) as client:
            resp = client.get(tested_url)
        latency_ms = int((time.monotonic() - t0) * 1000)
        reachable = resp.status_code in (200, 400, 401, 403, 405)
        if reachable:
            msg = f"Kết nối thành công tới Moodle token endpoint (HTTP {resp.status_code}, {latency_ms}ms)."
        else:
            msg = f"Máy chủ phản hồi mã HTTP {resp.status_code} ({latency_ms}ms). Hãy kiểm tra lại URL Moodle."
        return {"reachable": reachable, "statusCode": resp.status_code, "latencyMs": latency_ms, "testedUrl": tested_url, "message": msg}
    except httpx.TimeoutException:
        return {"reachable": False, "statusCode": None, "latencyMs": int((time.monotonic() - t0) * 1000), "testedUrl": tested_url, "message": "Quá thời gian chờ (6s) khi kết nối tới máy chủ Moodle."}
    except Exception as exc:
        return {"reachable": False, "statusCode": None, "latencyMs": int((time.monotonic() - t0) * 1000), "testedUrl": tested_url, "message": f"Không thể kết nối Moodle: {type(exc).__name__}."}


def _resolve_plugin_dir() -> Optional[Path]:
    candidates: List[Path] = [Path("/app/assets/quizgen_bridge")]
    resolved = Path(__file__).resolve()
    if len(resolved.parents) > 4:
        candidates.append(resolved.parents[4] / "moodle-demo" / "plugin" / "local" / "quizgen_bridge")
    candidates.append(Path.cwd() / "moodle-demo" / "plugin" / "local" / "quizgen_bridge")
    for path in candidates:
        if path.is_dir() and (path / "version.php").is_file():
            return path
    return None


@router.get("/moodle-plugin/download")
@router.get("/admin/moodle-plugin/download")
def download_moodle_plugin_zip():
    plugin_dir = _resolve_plugin_dir()
    if plugin_dir is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy thư mục plugin local_quizgen_bridge trên máy chủ.")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in sorted(plugin_dir.rglob("*")):
            if not file_path.is_file():
                continue
            if file_path.suffix.lower() not in _ALLOWED_PLUGIN_EXTS:
                continue
            rel = file_path.relative_to(plugin_dir).as_posix()
            zf.write(file_path, arcname=f"quizgen_bridge/{rel}")

    return Response(
        content=buf.getvalue(),
        media_type="application/zip",
        headers={
            "Content-Disposition": 'attachment; filename="local_quizgen_bridge.zip"',
            "X-Content-Type-Options": "nosniff",
        },
    )
