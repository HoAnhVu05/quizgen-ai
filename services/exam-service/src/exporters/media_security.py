# -*- coding: utf-8 -*-
"""Shared SSRF-safe media fetching, allowlisted local lookup, and raster data-URI sanitization."""

from __future__ import annotations

import base64
import io
import ipaddress
import os
import re
import socket
import urllib.request
from typing import Optional
from urllib.parse import urlparse

from PIL import Image as PILImage

_ALLOWED_INTERNAL_PREFIXES = (
    "/api/v1/documents/",
    "/documents/",
    "/static/",
    "/uploads/",
    "/extracted_images/",
    "/question_attachments/",
)
_BLOCKED_HOSTNAMES = ("metadata.google.internal", "metadata")
_SAFE_RASTER_DATA_URI_RE = re.compile(r"^data:image/(png|jpeg|jpg|webp|gif);base64,([A-Za-z0-9+/=\s]+)$", re.IGNORECASE)
_IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp")
_MAX_LOCAL_FILE_BYTES = 15 * 1024 * 1024


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def is_blocked_ip(ip_str: str) -> bool:
    """Return True for private, loopback, link-local, reserved, multicast, or unspecified IPs."""
    try:
        ip_obj = ipaddress.ip_address(str(ip_str or "").split("%")[0].strip())
    except ValueError:
        return True
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped:
        ip_obj = ip_obj.ipv4_mapped
    return bool(
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_reserved
        or ip_obj.is_multicast
        or ip_obj.is_unspecified
    )


def _is_safe_external_url(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc or not parsed.hostname:
        return False
    if parsed.username or parsed.password:
        return False
    host = parsed.hostname.strip().lower()
    if (
        host in _BLOCKED_HOSTNAMES
        or host == "localhost"
        or host.endswith(".localhost")
        or host.endswith(".local")
        or host.endswith(".internal")
        or "." not in host
    ):
        return False
    try:
        ipaddress.ip_address(host.split("%")[0])
        if is_blocked_ip(host):
            return False
        return True
    except ValueError:
        pass
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return False
    if not infos:
        return False
    for info in infos:
        if is_blocked_ip(str(info[4][0])):
            return False
    return True


def _read_bounded(resp, max_bytes: int) -> Optional[bytes]:
    chunks = []
    total = 0
    while True:
        chunk = resp.read(65536)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            return None
        chunks.append(chunk)
    return b"".join(chunks)


def safe_fetch_image_bytes(
    img_source: str,
    *,
    user_agent: str,
    timeout: float = 4.0,
    max_bytes: int = 10 * 1024 * 1024,
) -> Optional[bytes]:
    """Fetch image bytes safely from allowlisted internal paths or non-internal public HTTP(S) URLs."""
    src = str(img_source or "").strip()
    if not src:
        return None
    if src.startswith("/"):
        if src.startswith("//") or ".." in src.split("?")[0].split("/"):
            return None
        if not src.startswith(_ALLOWED_INTERNAL_PREFIXES):
            return None
        gw_base = os.getenv(
            "API_GATEWAY_URL",
            "http://api-gateway:8000" if os.path.exists("/.dockerenv") else "http://127.0.0.1:8000",
        ).rstrip("/")
        target_url = f"{gw_base}{src}"
    elif src.startswith("http://") or src.startswith("https://"):
        if not _is_safe_external_url(src):
            return None
        target_url = src
    else:
        return None

    try:
        opener = urllib.request.build_opener(_NoRedirectHandler())
        req = urllib.request.Request(target_url, headers={"User-Agent": user_agent})
        with opener.open(req, timeout=timeout) as resp:
            return _read_bounded(resp, max_bytes)
    except Exception:
        return None


def _is_within_root(candidate: str, root: str) -> bool:
    try:
        real_root = os.path.realpath(root)
        real_cand = os.path.realpath(candidate)
        return os.path.commonpath([real_cand, real_root]) == real_root
    except (ValueError, OSError):
        return False


def safe_resolve_local_media_file(img_source: str, repo_root: str) -> Optional[bytes]:
    """Resolve and read local media files strictly within allowlisted media directories."""
    raw = str(img_source or "").strip().split("?")[0]
    if not raw or ".." in raw.replace("\\", "/").split("/"):
        return None
    doc_data = os.path.join(repo_root, "services", "document-service", "data")
    allowed_roots = [
        os.path.join(doc_data, "extracted_images"),
        os.path.join(doc_data, "question_attachments"),
        os.path.join(doc_data, "forum_attachments"),
        os.path.join(doc_data, "uploads"),
        os.path.join(repo_root, "services", "exam-service", "src", "static"),
    ]
    clean_fname = os.path.basename(raw.replace("\\", "/"))
    stem = os.path.splitext(clean_fname)[0] if clean_fname else ""
    rel_stripped = raw.replace("\\", "/").lstrip("/")

    pairs = []
    for root in allowed_roots:
        if os.path.isabs(raw):
            pairs.append((raw, root))
        if clean_fname:
            pairs.append((os.path.join(root, clean_fname), root))
        pairs.append((os.path.join(root, rel_stripped), root))
    if stem:
        for ext in _IMAGE_EXTS:
            for sub in (allowed_roots[0], allowed_roots[1]):
                pairs.append((os.path.join(sub, f"{stem}{ext}"), sub))

    for cand, root in pairs:
        if not _is_within_root(cand, root) or not os.path.isfile(cand):
            continue
        try:
            if os.path.getsize(cand) > _MAX_LOCAL_FILE_BYTES:
                continue
            with open(cand, "rb") as fh:
                return fh.read()
        except OSError:
            continue
    return None


def sanitize_raster_data_uri(data_uri: str, max_bytes: int = 10 * 1024 * 1024) -> Optional[str]:
    """Validate and re-encode a raster image data URI via Pillow (blocks SVG/XSS payloads)."""
    src = str(data_uri or "").strip()
    m = _SAFE_RASTER_DATA_URI_RE.match(src)
    if not m:
        return None
    try:
        raw = base64.b64decode(m.group(2), validate=False)
    except Exception:
        return None
    if not raw or len(raw) > max_bytes:
        return None
    head = raw.lstrip()[:16].lower()
    if head.startswith(b"<svg") or head.startswith(b"<?xml") or head.startswith(b"<!doctype"):
        return None
    try:
        with PILImage.open(io.BytesIO(raw)) as pil_img:
            pil_img.load()
            has_alpha = pil_img.mode in ("RGBA", "LA", "P")
            out_fmt = "PNG" if has_alpha or (m.group(1).lower() == "png") else "JPEG"
            clean_img = pil_img.convert("RGBA" if out_fmt == "PNG" and has_alpha else "RGB")
            buf = io.BytesIO()
            clean_img.save(buf, format=out_fmt)
            clean_bytes = buf.getvalue()
        mime = "image/png" if out_fmt == "PNG" else "image/jpeg"
        return f"data:{mime};base64,{base64.b64encode(clean_bytes).decode('ascii')}"
    except Exception:
        return None
