# -*- coding: utf-8 -*-
"""Spring / Tet Lucky Money gift configuration & idempotent real token reward claims."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import get_current_admin, get_current_user
from ..database import get_db
from ..models import AdminAuditLogDB, AdminConfigDB
from ..shared import AUTH_DB_PATH, clear_analytics_cache
from .token_management_loaders import _get_admin_sqlite
from shared.db_compat import resolve_canonical_account_ids

logger = logging.getLogger("admin-service.spring_gift")
router = APIRouter(tags=["Spring Lucky Money Gift"])

CONFIG_KEY = "spring_lucky_money_config"
DEFAULT_CONFIG: Dict[str, Any] = {
    "enabled": True,
    "campaignId": "tet-2027",
    "title": "Lì Xì Khai Xuân Như Ý",
    "message": "Kính chúc Quý Thầy Cô năm mới Vạn Sự Khởi Sắc - Giảng Đường Hân Hoan - Thi Cử Thắng Lợi!",
    "bonusTokens": 50000,
    "voucherCode": "",
}


def _utc_now_str() -> str:
    return datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")


def _load_gift_config(db: Session) -> Dict[str, Any]:
    row = db.execute(select(AdminConfigDB).filter_by(key=CONFIG_KEY)).scalar_one_or_none()
    if row and row.value:
        try:
            parsed = json.loads(row.value)
            if isinstance(parsed, dict):
                return {
                    "enabled": bool(parsed.get("enabled", True)),
                    "campaignId": str(parsed.get("campaignId") or "tet-2027").strip()[:64] or "tet-2027",
                    "title": str(parsed.get("title") or DEFAULT_CONFIG["title"]).strip()[:120] or DEFAULT_CONFIG["title"],
                    "message": str(parsed.get("message") or DEFAULT_CONFIG["message"]).strip()[:400] or DEFAULT_CONFIG["message"],
                    "bonusTokens": max(0, int(parsed.get("bonusTokens") or 0)),
                    "voucherCode": str(parsed.get("voucherCode") or "").strip()[:64],
                }
        except Exception as err:
            logger.warning("Invalid %s config: %s", CONFIG_KEY, err)
    return dict(DEFAULT_CONFIG)


def _get_active_theme(db: Session) -> str:
    row = db.execute(select(AdminConfigDB).filter_by(key="system_active_theme")).scalar_one_or_none()
    return str(row.value).strip().lower() if row and row.value else "default"


def _ensure_claims_table(conn) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS spring_gift_claims (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            campaign_id TEXT NOT NULL,
            user_email TEXT,
            bonus_tokens BIGINT DEFAULT 0,
            voucher_code TEXT DEFAULT '',
            claimed_at TEXT,
            UNIQUE(user_id, campaign_id)
        )
        """
    )
    conn.commit()


def _resolve_canonical_uid(user_info: Dict[str, Any]) -> tuple[str, str]:
    raw_uid = str(user_info.get("id") or "").strip()
    email = str(user_info.get("email") or "").strip().lower()
    canonical_uid, _, user_row = resolve_canonical_account_ids(
        raw_uid, email or None, auth_db_path=AUTH_DB_PATH
    )
    eff_uid = canonical_uid or raw_uid
    eff_email = str((user_row or {}).get("email") or email or raw_uid).strip().lower()
    return eff_uid, eff_email


class UpdateSpringGiftRequest(BaseModel):
    enabled: bool = True
    campaignId: str = "tet-2027"
    title: str = DEFAULT_CONFIG["title"]
    message: str = DEFAULT_CONFIG["message"]
    bonusTokens: int = 50000
    voucherCode: Optional[str] = ""


@router.get("/theme/spring-gift/status")
def get_spring_gift_status(
    db: Session = Depends(get_db),
    user_info: Dict[str, Any] = Depends(get_current_user),
):
    cfg = _load_gift_config(db)
    active_theme = _get_active_theme(db)
    canonical_uid, _ = _resolve_canonical_uid(user_info)
    already_claimed = False
    conn = _get_admin_sqlite()
    try:
        _ensure_claims_table(conn)
        existing = conn.execute(
            "SELECT id FROM spring_gift_claims WHERE user_id = ? AND campaign_id = ? LIMIT 1",
            (canonical_uid, cfg["campaignId"]),
        ).fetchone()
        already_claimed = existing is not None
    finally:
        conn.close()

    return {
        **cfg,
        "activeTheme": active_theme,
        "alreadyClaimed": already_claimed,
    }


@router.post("/theme/spring-gift/claim")
def claim_spring_gift(
    db: Session = Depends(get_db),
    user_info: Dict[str, Any] = Depends(get_current_user),
):
    active_theme = _get_active_theme(db)
    cfg = _load_gift_config(db)
    if active_theme != "spring":
        raise HTTPException(status_code=400, detail="Chương trình Lì Xì Tết hiện không mở do chủ đề Tết chưa được kích hoạt.")
    if not cfg["enabled"]:
        raise HTTPException(status_code=400, detail="Chương trình Lì Xì Tết hiện đang tạm tắt bởi Quản trị viên.")

    canonical_uid, eff_email = _resolve_canonical_uid(user_info)
    campaign_id = cfg["campaignId"]
    bonus_tokens = max(0, int(cfg["bonusTokens"] or 0))
    voucher_code = cfg["voucherCode"]
    now_iso = _utc_now_str()

    conn = _get_admin_sqlite()
    try:
        _ensure_claims_table(conn)
        # Idempotent atomic claim gate per (user_id, campaign_id)
        cur = conn.execute(
            """
            INSERT INTO spring_gift_claims (user_id, campaign_id, user_email, bonus_tokens, voucher_code, claimed_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id, campaign_id) DO NOTHING
            """,
            (canonical_uid, campaign_id, eff_email, bonus_tokens, voucher_code, now_iso),
        )
        if cur.rowcount == 0:
            conn.commit()
            return {
                "claimed": False,
                "alreadyClaimed": True,
                "campaignId": campaign_id,
                "bonusTokens": 0,
                "voucherCode": voucher_code,
                "message": "Bạn đã nhận Lộc Đầu Xuân của đợt này rồi.",
            }

        if bonus_tokens > 0:
            note = f"Lì Xì Khai Xuân ({campaign_id}): +{bonus_tokens:,} Token AI"
            conn.execute(
                """
                INSERT INTO user_token_overrides (user_id, custom_limit, bonus_tokens, reset_offset_tokens, note, updated_by, updated_at)
                VALUES (?, NULL, ?, 0, ?, 'system:spring_gift', ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    bonus_tokens = COALESCE(user_token_overrides.bonus_tokens, 0) + excluded.bonus_tokens,
                    note = excluded.note,
                    updated_by = excluded.updated_by,
                    updated_at = excluded.updated_at
                """,
                (canonical_uid, bonus_tokens, note, now_iso),
            )
            conn.execute(
                """
                INSERT INTO token_adjustment_logs (user_id, user_email, action, delta_tokens, note, actor_email, created_at)
                VALUES (?, ?, 'spring_gift_bonus', ?, ?, 'system:spring_gift', ?)
                """,
                (canonical_uid, eff_email, bonus_tokens, note, now_iso),
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    clear_analytics_cache()
    parts = []
    if bonus_tokens > 0:
        parts.append(f"+{bonus_tokens:,} Token AI")
    if voucher_code:
        parts.append(f"Mã ưu đãi: {voucher_code}")
    reward_txt = " & ".join(parts) if parts else "Lời chúc Khai Xuân bình an"
    return {
        "claimed": True,
        "alreadyClaimed": False,
        "campaignId": campaign_id,
        "bonusTokens": bonus_tokens,
        "voucherCode": voucher_code,
        "message": f"Chúc mừng! Bạn đã nhận {reward_txt}.",
    }


@router.put("/theme/spring-gift")
@router.put("/admin/theme/spring-gift")
def update_spring_gift_config(
    payload: UpdateSpringGiftRequest,
    db: Session = Depends(get_db),
    admin_info: Dict[str, Any] = Depends(get_current_admin),
):
    if payload.bonusTokens < 0:
        raise HTTPException(status_code=400, detail="Số Token AI tặng không được âm.")
    campaign_id = str(payload.campaignId or "").strip()[:64]
    if not campaign_id:
        raise HTTPException(status_code=400, detail="Mã đợt chiến dịch không được để trống.")

    cfg = {
        "enabled": bool(payload.enabled),
        "campaignId": campaign_id,
        "title": str(payload.title or DEFAULT_CONFIG["title"]).strip()[:120] or DEFAULT_CONFIG["title"],
        "message": str(payload.message or DEFAULT_CONFIG["message"]).strip()[:400] or DEFAULT_CONFIG["message"],
        "bonusTokens": int(payload.bonusTokens),
        "voucherCode": str(payload.voucherCode or "").strip()[:64],
    }
    serialized = json.dumps(cfg, ensure_ascii=False)
    row = db.execute(select(AdminConfigDB).filter_by(key=CONFIG_KEY)).scalar_one_or_none()
    if row:
        row.value = serialized
        row.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    else:
        db.add(AdminConfigDB(
            key=CONFIG_KEY,
            value=serialized,
            description="Cấu hình popup và quà tặng Lì Xì Tết",
        ))

    actor = str(admin_info.get("email") or "admin@quizgen.ai").strip().lower()
    db.add(AdminAuditLogDB(
        actor_email=actor,
        action="ADMIN_UPDATE_SPRING_GIFT",
        detail=f"Cập nhật Lì Xì Tết ({campaign_id}): enabled={cfg['enabled']}, bonusTokens={cfg['bonusTokens']:,}, voucher={cfg['voucherCode'] or '-'}",
        severity="info",
        ip_address="Admin Console",
    ))
    db.commit()
    return {"status": "success", "config": cfg}
