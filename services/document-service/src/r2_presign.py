# -*- coding: utf-8 -*-
"""Cloudflare R2 AWS Signature V4 presigned URL helper (pure Python stdlib).

Avoids adding ``boto3`` to container images while generating S3-compatible
presigned PUT, GET, and DELETE URLs for Cloudflare R2 (region ``auto``).
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import os
from datetime import datetime, timezone
from typing import Dict, Optional
from urllib.parse import quote, urlencode

import httpx

logger = logging.getLogger("document-service.r2_presign")

_R2_REGION = "auto"
_R2_SERVICE = "s3"
_REQUIRED_ENV_VARS = (
    "R2_ACCOUNT_ID",
    "R2_BUCKET_NAME",
    "R2_ACCESS_KEY_ID",
    "R2_SECRET_ACCESS_KEY",
)


def get_r2_config() -> Optional[Dict[str, str]]:
    """Return R2 config dict when all 4 required environment variables are set."""
    values = {key: (os.getenv(key) or "").strip() for key in _REQUIRED_ENV_VARS}
    if not all(values.values()):
        return None
    account_id = values["R2_ACCOUNT_ID"]
    return {
        "account_id": account_id,
        "bucket": values["R2_BUCKET_NAME"],
        "access_key_id": values["R2_ACCESS_KEY_ID"],
        "secret_access_key": values["R2_SECRET_ACCESS_KEY"],
        "host": f"{account_id}.r2.cloudflarestorage.com",
    }


def is_r2_enabled() -> bool:
    """True only when all 4 required Cloudflare R2 env vars are non-empty."""
    return get_r2_config() is not None


def _hmac_sha256(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def _derive_signing_key(secret_key: str, date_stamp: str, region: str, service: str) -> bytes:
    k_date = _hmac_sha256(("AWS4" + secret_key).encode("utf-8"), date_stamp)
    k_region = _hmac_sha256(k_date, region)
    k_service = _hmac_sha256(k_region, service)
    return _hmac_sha256(k_service, "aws4_request")


def generate_presigned_url(
    method: str,
    object_key: str,
    *,
    expires_in: int = 900,
    now: Optional[datetime] = None,
    config: Optional[Dict[str, str]] = None,
) -> str:
    """Generate an AWS SigV4 presigned URL for Cloudflare R2 (PUT/GET/DELETE)."""
    cfg = config if config is not None else get_r2_config()
    if not cfg:
        raise RuntimeError("Cloudflare R2 is not configured.")
    http_method = method.strip().upper()
    if http_method not in ("PUT", "GET", "DELETE"):
        raise ValueError(f"Unsupported presigned HTTP method: {http_method}")
    clean_key = object_key.lstrip("/")
    if not clean_key:
        raise ValueError("object_key must not be empty.")
    ttl = max(60, min(int(expires_in), 3600))

    ts = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    amz_date = ts.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = ts.strftime("%Y%m%d")
    credential_scope = f"{date_stamp}/{_R2_REGION}/{_R2_SERVICE}/aws4_request"

    host = cfg["host"]
    canonical_uri = f"/{quote(cfg['bucket'], safe='-_.~')}/{quote(clean_key, safe='/-_.~')}"
    query_params = [
        ("X-Amz-Algorithm", "AWS4-HMAC-SHA256"),
        ("X-Amz-Credential", f"{cfg['access_key_id']}/{credential_scope}"),
        ("X-Amz-Date", amz_date),
        ("X-Amz-Expires", str(ttl)),
        ("X-Amz-SignedHeaders", "host"),
    ]
    canonical_querystring = urlencode(sorted(query_params), quote_via=quote, safe="-_.~")
    canonical_headers = f"host:{host}\n"
    canonical_request = "\n".join(
        [
            http_method,
            canonical_uri,
            canonical_querystring,
            canonical_headers,
            "host",
            "UNSIGNED-PAYLOAD",
        ]
    )
    string_to_sign = "\n".join(
        [
            "AWS4-HMAC-SHA256",
            amz_date,
            credential_scope,
            hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
        ]
    )
    signing_key = _derive_signing_key(cfg["secret_access_key"], date_stamp, _R2_REGION, _R2_SERVICE)
    signature = hmac.new(signing_key, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"https://{host}{canonical_uri}?{canonical_querystring}&X-Amz-Signature={signature}"


async def delete_r2_object(object_key: str) -> None:
    """Best-effort async cleanup of a temporary object in Cloudflare R2."""
    cfg = get_r2_config()
    if not cfg or not object_key:
        return
    try:
        delete_url = generate_presigned_url("DELETE", object_key, expires_in=300, config=cfg)
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.delete(delete_url)
            if resp.status_code not in (200, 204, 404):
                logger.warning("R2 delete returned HTTP %s for key=%s", resp.status_code, object_key)
    except Exception as exc:
        logger.warning("Failed to delete temporary R2 object key=%s: %s", object_key, exc)
