# -*- coding: utf-8 -*-
"""
SMTP Email Share Helper for Document Service.
Gửi email chia sẻ giáo trình thật qua SMTP đã cấu hình trong .env,
áp dụng ranh giới bảo mật cho tài liệu Thư viện dùng chung (chỉ gửi link, không đính kèm file thô).
"""

import os
import re
import html
import smtplib
from pathlib import Path
from typing import Optional, Dict, Any
from email.message import EmailMessage

MAX_SMTP_ATTACHMENT_BYTES = 10 * 1024 * 1024  # 10 MB an toàn cho Gmail SMTP


def is_valid_email(email: str) -> bool:
    if not email or len(email) > 254:
        return False
    return bool(re.match(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$", email.strip()))


def send_textbook_share_email(
    *,
    recipient_email: str,
    doc_id: str,
    doc_name: str,
    total_pages: int,
    chapters_count: int,
    file_size_label: str,
    sender_name: str,
    sender_email: str,
    note_message: str = "",
    is_shared: bool = False,
    attach_file: bool = False,
    file_path: Optional[str] = None,
) -> Dict[str, Any]:
    smtp_host = (os.getenv("SMTP_HOST") or "").strip()
    smtp_port = int(os.getenv("SMTP_PORT") or "587")
    smtp_user = (os.getenv("SMTP_USER") or "").strip()
    smtp_pass = (os.getenv("SMTP_PASS") or "").strip()
    smtp_from_name = (os.getenv("SMTP_FROM_NAME") or "QuizGen AI").strip()
    app_url = (os.getenv("APP_PUBLIC_URL") or "https://quizgenai.hoanhvu.id.vn").rstrip("/")

    if (
        not smtp_host
        or not smtp_user
        or not smtp_pass
        or "your_" in smtp_pass.lower()
    ):
        raise RuntimeError("Máy chủ SMTP chưa được cấu hình đầy đủ thông tin đăng nhập.")

    safe_doc_name = html.escape(doc_name or "Giáo trình học thuật")
    safe_sender = html.escape(sender_name or "Giảng viên")
    safe_sender_email = html.escape(sender_email or "")
    safe_note = html.escape(note_message.strip()) if note_message and note_message.strip() else ""

    access_link = f"{app_url}/"
    scope_note = (
        "Tài liệu thuộc Thư viện Dùng chung của Khoa/Trường — vui lòng đăng nhập QuizGen AI để xem và sinh đề thi (không đính kèm tệp thô ra email ngoài nhằm bảo vệ bản quyền học liệu)."
        if is_shared
        else "Giảng viên chia sẻ giáo trình cá nhân qua hệ thống QuizGen AI."
    )

    msg = EmailMessage()
    msg["Subject"] = f"[QuizGen AI] {sender_name} chia sẻ giáo trình: {doc_name}"
    msg["From"] = f"{smtp_from_name} <{smtp_user}>"
    msg["To"] = recipient_email.strip()
    if sender_email and is_valid_email(sender_email):
        msg["Reply-To"] = sender_email.strip()

    plain_body = (
        f"Xin chào Thầy/Cô,\n\n"
        f"{sender_name} ({sender_email or 'Giảng viên'}) đã chia sẻ giáo trình với bạn qua QuizGen AI:\n"
        f"- Tên tài liệu: {doc_name}\n"
        f"- Quy mô: {total_pages} trang | {chapters_count} chương | {file_size_label}\n"
        + (f"- Lời nhắn gửi kèm: {note_message.strip()}\n" if note_message and note_message.strip() else "")
        + f"\n{scope_note}\n"
        f"Truy cập hệ thống tại: {access_link}\n\n"
        f"Trân trọng,\n{smtp_from_name}"
    )

    note_html = (
        f'<div style="margin:12px 0;padding:12px;border-left:4px solid #008689;background:#f0fdfa;color:#1e293b;font-size:13px;">'
        f"<strong>Lời nhắn từ người gửi:</strong><br/>{safe_note}</div>"
        if safe_note
        else ""
    )
    html_body = f"""
    <div style="font-family:Arial,Helvetica,sans-serif;max-width:600px;margin:0 auto;padding:20px;border:1px solid #e2e8f0;border-radius:12px;color:#0f172a;">
      <h2 style="margin:0 0 12px;color:#008689;font-size:18px;">QuizGen AI — Chia sẻ Giáo trình Học thuật</h2>
      <p style="font-size:14px;line-height:1.5;">
        <strong>{safe_sender}</strong> {f'({safe_sender_email})' if safe_sender_email else ''} đã chia sẻ tài liệu giáo trình cho Thầy/Cô:
      </p>
      <div style="padding:14px;background:#f8fafc;border:1px solid #cbd5e1;border-radius:10px;margin:12px 0;">
        <div style="font-weight:bold;font-size:15px;color:#0f172a;">{safe_doc_name}</div>
        <div style="font-size:12px;color:#475569;margin-top:4px;">
          Quy mô: {total_pages} trang • {chapters_count} chương • {html.escape(file_size_label)} • Mã TL: {html.escape(doc_id)}
        </div>
      </div>
      {note_html}
      <p style="font-size:12px;color:#64748b;line-height:1.5;">{html.escape(scope_note)}</p>
      <div style="margin-top:16px;">
        <a href="{access_link}" style="display:inline-block;padding:10px 18px;background:#008689;color:#ffffff;text-decoration:none;border-radius:8px;font-weight:bold;font-size:13px;">
          Mở QuizGen AI
        </a>
      </div>
      <hr style="border:none;border-top:1px solid #e2e8f0;margin:20px 0;"/>
      <p style="font-size:11px;color:#94a3b8;">Email tự động từ {html.escape(smtp_from_name)}. Vui lòng không chia sẻ trái phép học liệu nội bộ.</p>
    </div>
    """

    msg.set_content(plain_body)
    msg.add_alternative(html_body, subtype="html")

    attached = False
    attach_note = "Chỉ gửi liên kết truy cập bảo mật (Thư viện dùng chung)." if is_shared else "Gửi kèm liên kết truy cập."
    if (not is_shared) and attach_file and file_path and os.path.exists(file_path):
        f_size = Path(file_path).stat().st_size
        if f_size <= MAX_SMTP_ATTACHMENT_BYTES:
            with open(file_path, "rb") as f:
                data = f.read()
            lower = doc_name.lower()
            maintype, subtype = ("application", "pdf") if lower.endswith(".pdf") else ("application", "octet-stream")
            msg.add_attachment(data, maintype=maintype, subtype=subtype, filename=doc_name)
            attached = True
            attach_note = f"Đã đính kèm tệp gốc ({doc_name})."
        else:
            attach_note = "Tệp vượt quá 10 MB nên hệ thống chuyển sang gửi liên kết tải an toàn."

    if smtp_port == 465:
        with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=15) as server:
            server.login(smtp_user, smtp_pass)
            server.send_message(msg)
    else:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(smtp_user, smtp_pass)
            server.send_message(msg)

    return {
        "recipient": recipient_email.strip(),
        "attached": attached,
        "mode": "attachment" if attached else "link_only",
        "note": attach_note,
    }
