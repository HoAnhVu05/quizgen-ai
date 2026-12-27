# -*- coding: utf-8 -*-
"""SMTP configuration, OTP issuance/verification, and recovery schemas for auth-service."""

from __future__ import annotations

import hashlib
import hmac
import importlib.util
import json
import logging
import os
import secrets
import smtplib
import sqlite3
import ssl
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
from email.header import Header as EmailHeader
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr, formatdate, make_msgid
from typing import Optional, Tuple

from fastapi import HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import PasswordResetTokenDB

logger = logging.getLogger("auth-service")


def _main():
    return sys.modules[f"{__package__}.main"]


class RegisterSendOtpRequest(BaseModel):
    email: str
    full_name: Optional[str] = ""

class RegisterVerifyOtpRequest(BaseModel):
    email: str
    otp: str

class ForgotPasswordRequest(BaseModel):
    email: str


class ResetPasswordRequest(BaseModel):
    email: str
    otp: str
    new_password: str

def _load_smtp_config():
    smtp_host = (os.getenv("SMTP_HOST") or "smtp.gmail.com").strip()
    smtp_port = int(os.getenv("SMTP_PORT") or "587")
    smtp_user = (os.getenv("SMTP_USER") or "quizgen.ai.team@gmail.com").strip()
    smtp_pass = (os.getenv("SMTP_PASS") or os.getenv("SMTP_PASSWORD") or "").strip()
    smtp_from = (os.getenv("SMTP_FROM_NAME") or "QuizGen AI — Cổng Khảo thí Học thuật").strip()

    if not smtp_pass:
        try:
            root_env = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".env"))
            if os.path.exists(root_env):
                with open(root_env, "r", encoding="utf-8") as f:
                    for raw_line in f:
                        line = raw_line.strip()
                        if line.startswith("SMTP_HOST="):
                            smtp_host = line.split("=", 1)[1].strip()
                        elif line.startswith("SMTP_PORT="):
                            smtp_port = int(line.split("=", 1)[1].strip() or "587")
                        elif line.startswith("SMTP_USER="):
                            smtp_user = line.split("=", 1)[1].strip()
                        elif line.startswith("SMTP_PASS="):
                            smtp_pass = line.split("=", 1)[1].strip()
                        elif line.startswith("SMTP_PASSWORD=") and not smtp_pass:
                            smtp_pass = line.split("=", 1)[1].strip()
                        elif line.startswith("SMTP_FROM_NAME="):
                            smtp_from = line.split("=", 1)[1].strip()
        except Exception:
            pass

    # Kế thừa cấu hình SMTP đã thiết lập sẵn trong payment-service/src/email_sender.py nếu .env chưa ghi đè
    if not smtp_pass:
        try:
            payment_sender_path = os.path.abspath(
                os.path.join(os.path.dirname(__file__), "..", "..", "payment-service", "src", "email_sender.py")
            )
            if os.path.exists(payment_sender_path):
                spec = importlib.util.spec_from_file_location("quizgen_payment_email_sender", payment_sender_path)
                if spec and spec.loader:
                    mod = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(mod)
                    smtp_host = getattr(mod, "SMTP_HOST", smtp_host) or smtp_host
                    smtp_port = int(getattr(mod, "SMTP_PORT", smtp_port) or smtp_port)
                    smtp_user = getattr(mod, "SMTP_USER", smtp_user) or smtp_user
                    smtp_pass = (getattr(mod, "SMTP_PASSWORD", "") or "").strip()
                    smtp_from = getattr(mod, "SENDER_NAME", smtp_from) or smtp_from
        except Exception:
            pass

    return smtp_host, smtp_port, smtp_user, smtp_pass, smtp_from


def _issue_otp_token(db: Session, token_key: str) -> str:
    otp = f"{secrets.randbelow(900000) + 100000}"
    otp_hash = hashlib.sha256(otp.encode()).hexdigest()
    prev_rows = db.execute(
        select(PasswordResetTokenDB).filter(
            PasswordResetTokenDB.email == token_key,
            PasswordResetTokenDB.is_used == False,
        )
    ).scalars().all()
    for pr in prev_rows:
        pr.is_used = True
    db.add(PasswordResetTokenDB(
        id=str(uuid.uuid4()),
        email=token_key,
        otp_code="******",
        otp_hash=otp_hash,
        expires_at=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(minutes=5),
        is_used=False,
        attempts_count=0,
    ))
    db.commit()
    return otp


def _verify_otp_token(db: Session, token_key: str, otp: str, max_attempts: int = 3, consume: bool = True) -> PasswordResetTokenDB:
    clean_otp = (otp or "").strip()
    if len(clean_otp) != 6 or not clean_otp.isdigit():
        raise HTTPException(status_code=400, detail="Vui lòng nhập đủ 6 chữ số mã OTP.")

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    token_row = db.execute(
        select(PasswordResetTokenDB).filter(
            PasswordResetTokenDB.email == token_key,
            PasswordResetTokenDB.is_used == False,
            PasswordResetTokenDB.expires_at > now,
        ).order_by(PasswordResetTokenDB.created_at.desc())
    ).scalar_one_or_none()

    if not token_row:
        raise HTTPException(status_code=400, detail="Mã OTP không tồn tại hoặc đã hết hạn (5 phút). Vui lòng gửi lại mã mới.")

    otp_hash = hashlib.sha256(clean_otp.encode()).hexdigest()
    if token_row.otp_hash != otp_hash:
        token_row.attempts_count = (token_row.attempts_count or 0) + 1
        remaining = max(0, max_attempts - token_row.attempts_count)
        if token_row.attempts_count >= max_attempts:
            token_row.is_used = True
        db.commit()
        raise HTTPException(
            status_code=400,
            detail=f"Mã OTP không chính xác! Còn {remaining} lần thử." if remaining > 0 else "Bạn đã nhập sai OTP quá 3 lần. Vui lòng yêu cầu mã mới."
        )

    if consume:
        token_row.is_used = True
        db.commit()
    return token_row


def _send_otp_email_smtp(to_email: str, otp: str, purpose: str = "reset_password", admin_email: Optional[str] = None) -> tuple[bool, Optional[str]]:
    smtp_host, smtp_port, smtp_user, smtp_pass, smtp_from = _load_smtp_config()
    if not smtp_user or not smtp_pass or "your_" in smtp_pass.lower():
        return False, "Máy chủ chưa cấu hình SMTP_PASS (Gmail App Password) trong .env."

    templates = {
        "admin_2fa": {
            "subject": f"[QuizGen AI] Mã xác thực 2FA Admin: {otp}",
            "heading": "Xác thực Quản trị viên 2 lớp (2FA)",
            "desc": (
                f"Hệ thống ghi nhận yêu cầu đăng nhập Cổng Quản trị viên (<strong>{admin_email or 'Admin'}</strong>). "
                f"Mã xác thực OTP được gửi tới email cá nhân <strong>{to_email}</strong>:"
            ),
        },
        "register": {
            "subject": f"[QuizGen AI] Mã xác nhận đăng ký tài khoản: {otp}",
            "heading": "Xác nhận Email Đăng ký Tài khoản",
            "desc": (
                f"Chào mừng <strong>{admin_email or to_email}</strong> đến với <strong>QuizGen AI</strong>. "
                f"Vui lòng nhập mã OTP 6 chữ số bên dưới để hoàn tất xác minh email <strong>{to_email}</strong>:"
            ),
        },
        "reset_password": {
            "subject": f"[QuizGen AI] Mã xác nhận đặt lại mật khẩu: {otp}",
            "heading": "Xác nhận đặt lại mật khẩu",
            "desc": f"Hệ thống nhận được yêu cầu đặt lại mật khẩu cho tài khoản <strong>{to_email}</strong>:",
        },
    }
    tpl = templates.get(purpose, templates["reset_password"])
    subject = tpl["subject"]
    heading = tpl["heading"]
    desc = tpl["desc"]

    footer_note = (
        "Nếu bạn không yêu cầu đăng ký tài khoản này, vui lòng bỏ qua email này."
        if purpose == "register"
        else "Không chia sẻ mã này cho bất kỳ ai. Nếu không phải bạn thực hiện, hãy đổi mật khẩu ngay lập tức."
    )

    html_body = f"""
    <div style="font-family:Segoe UI,Arial,sans-serif;max-width:520px;margin:0 auto;padding:24px;border:1px solid #e2e8f0;border-radius:16px;background:#ffffff;">
      <div style="background:linear-gradient(135deg,#008689,#004d50);padding:20px;border-radius:12px;text-align:center;color:#fff;">
        <h2 style="margin:0;font-size:20px;">QuizGen AI — Bảo mật Hệ thống</h2>
      </div>
      <div style="padding:20px 8px;">
        <h3 style="margin:0 0 10px 0;color:#0f172a;">{heading}</h3>
        <p style="font-size:14px;color:#475569;line-height:1.6;">{desc}</p>
        <div style="background:#f0fdfa;border:2px dashed #008689;border-radius:12px;padding:18px;text-align:center;margin:20px 0;">
          <div style="font-size:11px;font-weight:700;color:#0f766e;letter-spacing:1.5px;margin-bottom:6px;">MÃ XÁC THỰC OTP (HIỆU LỰC 5 PHÚT)</div>
          <div style="font-family:Consolas,monospace;font-size:34px;font-weight:800;letter-spacing:8px;color:#008689;">{otp}</div>
        </div>
        <p style="font-size:12px;color:#64748b;">{footer_note}</p>
      </div>
    </div>
    """

    plain_text = (
        f"QuizGen AI - {heading}\n\n"
        f"Ma xac thuc OTP cua ban la: {otp}\n"
        f"Ma co hieu luc trong 5 phut. Vui long khong chia se ma nay cho bat ky ai."
    )

    msg = MIMEMultipart("alternative")
    msg["Subject"] = str(EmailHeader(subject, "utf-8"))
    msg["From"] = formataddr((str(EmailHeader(smtp_from or "QuizGen AI", "utf-8")), smtp_user))
    msg["To"] = to_email
    msg["Reply-To"] = smtp_user
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain="gmail.com")
    msg.attach(MIMEText(plain_text, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(smtp_user, smtp_pass)
            refused = server.send_message(msg)
            if refused:
                return False, f"Máy chủ SMTP từ chối gửi tới: {list(refused.keys())}"
        return True, None
    except Exception as exc:
        return False, str(exc)

class Admin2FASendOtpRequest(BaseModel):
    admin_email: str
    personal_email: str


class Admin2FAVerifyOtpRequest(BaseModel):
    admin_email: str
    personal_email: str
    otp: str


def _make_2fa_key(admin_email: str, personal_email: str) -> str:
    digest = hashlib.sha256(f"{admin_email.strip().lower()}|{personal_email.strip().lower()}".encode()).hexdigest()[:48]
    return f"2fa:{digest}"

class AdminDirectResetPasswordRequest(BaseModel):
    new_password: str
    revoke_other_sessions: bool = True
    actor_email: Optional[str] = None
    current_refresh_token: Optional[str] = None
