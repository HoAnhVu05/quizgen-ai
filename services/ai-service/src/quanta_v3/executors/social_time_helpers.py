# -*- coding: utf-8 -*-
"""Vietnam timezone (UTC+7) timestamp and clean sender-name helpers for Quanta social executors."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

_VN_TZ = timezone(timedelta(hours=7))


def vn_hhmm_now(dt: Optional[datetime] = None) -> str:
    """Return HH:MM formatted in Asia/Ho_Chi_Minh (UTC+7)."""
    if dt is None:
        return datetime.now(_VN_TZ).strftime("%H:%M")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(_VN_TZ).strftime("%H:%M")


def utc_iso_now(dt: Optional[datetime] = None) -> str:
    """Return UTC ISO-8601 timestamp ending with Z."""
    cur = dt if dt is not None else datetime.now(timezone.utc)
    if cur.tzinfo is None:
        cur = cur.replace(tzinfo=timezone.utc)
    return cur.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def resolve_clean_sender_name(
    prof: Dict[str, Any],
    ctx: Dict[str, Any],
    v_email: str,
    v_title: str,
) -> str:
    """Resolve display name without duplicating the academic title badge (e.g. 'TS.')."""
    raw_name = str(
        prof.get("name")
        or prof.get("full_name")
        or ctx.get("userName")
        or (v_email.split("@")[0] if v_email else "Giảng viên")
    ).strip()
    clean_title = str(v_title or "").strip()
    if clean_title and raw_name:
        title_core = clean_title.rstrip(".").strip()
        if title_core:
            pattern = rf"^{re.escape(title_core)}\.?\s+"
            stripped = re.sub(pattern, "", raw_name, count=1, flags=re.IGNORECASE).strip()
            if stripped:
                return stripped
    return raw_name
