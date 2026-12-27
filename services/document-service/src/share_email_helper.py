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
from typing import Optional, Dict, Any, List
from urllib.parse import quote
from email.message import EmailMessage

MAX_SMTP_ATTACHMENT_BYTES = 10 * 1024 * 1024  # 10 MB an toàn cho Gmail SMTP
MAX_EMAIL_RECIPIENTS_BATCH = 15


def is_valid_email(email: str) -> bool:
    if not email or len(email) > 254:
        return False
    return bool(re.match(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$", email.strip()))


def parse_recipient_emails(
    recipient_email: Optional[str] = None,
    recipient_emails: Optional[List[str]] = None,
) -> List[str]:
    """Tách & chuẩn hóa danh sách email người nhận (hỗ trợ ',', ';', khoảng trắng, xuống dòng), loại bỏ trùng lặp."""
    raw_items: List[str] = []
    if recipient_emails:
        for item in recipient_emails:
            if item:
                raw_items.extend(re.split(r"[,;\s]+", str(item).strip()))
    if recipient_email:
        raw_items.extend(re.split(r"[,;\s]+", str(recipient_email).strip()))

    seen = set()
    unique: List[str] = []
    for addr in raw_items:
        clean = addr.strip()
        if not clean:
            continue
        key = clean.lower()
        if key not in seen:
            seen.add(key)
            unique.append(clean)
    return unique


def _build_share_email_message(
    *,
    recipient_email: str,
    smtp_from_name: str,
    smtp_user: str,
    app_url: str,
    doc_id: str,
    doc_name: str,
    total_pages: int,
    chapters_count: int,
    file_size_label: str,
    sender_name: str,
    sender_email: str,
    note_message: str = "",
    is_shared: bool = False,
    version_number: Optional[int] = None,
    attachment_payload: Optional[bytes] = None,
    attachment_filename: Optional[str] = None,
) -> EmailMessage:
    safe_doc_name = html.escape(doc_name or "Giáo trình học thuật")
    safe_sender = html.escape(sender_name or "Giảng viên")
    safe_sender_email = html.escape(sender_email or "")
    safe_note = html.escape(note_message.strip()) if note_message and note_message.strip() else ""
    ver_num = int(version_number or 1)
    ver_tag = f"v{ver_num}"

    access_link = f"{app_url}/?openDoc={quote(str(doc_id or ''), safe='')}"
    scope_note = (
        "Tài liệu thuộc Thư viện Dùng chung của Khoa/Trường — vui lòng đăng nhập QuizGen AI để xem và sinh đề thi (không đính kèm tệp thô ra email ngoài nhằm bảo vệ bản quyền học liệu)."
        if is_shared
        else "Giảng viên chia sẻ giáo trình cá nhân qua hệ thống QuizGen AI. Bấm nút bên dưới để mở thẳng giáo trình sau khi đăng nhập."
    )

    msg = EmailMessage()
    msg["Subject"] = f"[QuizGen AI] {sender_name} chia sẻ giáo trình: {doc_name} ({ver_tag})"
    msg["From"] = f"{smtp_from_name} <{smtp_user}>"
    msg["To"] = recipient_email.strip()
    if sender_email and is_valid_email(sender_email):
        msg["Reply-To"] = sender_email.strip()

    plain_body = (
        f"Xin chào Thầy/Cô,\n\n"
        f"{sender_name} ({sender_email or 'Giảng viên'}) đã chia sẻ giáo trình với bạn qua QuizGen AI:\n"
        f"- Tên tài liệu: {doc_name} ({ver_tag})\n"
        f"- Quy mô: {total_pages} trang | {chapters_count} chương | {file_size_label} | Phiên bản: {ver_tag}\n"
        + (f"- Lời nhắn gửi kèm: {note_message.strip()}\n" if note_message and note_message.strip() else "")
        + f"\n{scope_note}\n"
        f"Mở & xem trực tiếp giáo trình tại: {access_link}\n\n"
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
        <div style="font-weight:bold;font-size:15px;color:#0f172a;">{safe_doc_name} <span style="display:inline-block;padding:1px 6px;border-radius:999px;background:#e0f2f1;color:#00695c;font-size:11px;font-weight:700;margin-left:4px;">{ver_tag}</span></div>
        <div style="font-size:12px;color:#475569;margin-top:4px;">
          Phiên bản: {ver_tag} • Quy mô: {total_pages} trang • {chapters_count} chương • {html.escape(file_size_label)} • Mã TL: {html.escape(doc_id)}
        </div>
      </div>
      {note_html}
      <p style="font-size:12px;color:#64748b;line-height:1.5;">{html.escape(scope_note)}</p>
      <div style="margin-top:16px;">
        <a href="{access_link}" style="display:inline-block;padding:10px 18px;background:#008689;color:#ffffff;text-decoration:none;border-radius:8px;font-weight:bold;font-size:13px;">
          Mở &amp; Xem Giáo Trình Ngay
        </a>
      </div>
      <hr style="border:none;border-top:1px solid #e2e8f0;margin:20px 0;"/>
      <p style="font-size:11px;color:#94a3b8;">Email tự động từ {html.escape(smtp_from_name)}. Vui lòng không chia sẻ trái phép học liệu nội bộ.</p>
    </div>
    """

    msg.set_content(plain_body)
    msg.add_alternative(html_body, subtype="html")

    if attachment_payload and attachment_filename:
        lower = attachment_filename.lower()
        maintype, subtype = ("application", "pdf") if lower.endswith(".pdf") else ("application", "octet-stream")
        msg.add_attachment(attachment_payload, maintype=maintype, subtype=subtype, filename=attachment_filename)

    return msg


def send_textbook_share_emails(
    *,
    recipient_emails: List[str],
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
    version_number: Optional[int] = None,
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

    attached = False
    attachment_payload: Optional[bytes] = None
    attach_note = "Chỉ gửi liên kết mở trực tiếp giáo trình (Thư viện dùng chung)." if is_shared else "Gửi kèm liên kết mở trực tiếp giáo trình."
    if (not is_shared) and attach_file and file_path and os.path.exists(file_path):
        f_size = Path(file_path).stat().st_size
        if f_size <= MAX_SMTP_ATTACHMENT_BYTES:
            with open(file_path, "rb") as f:
                attachment_payload = f.read()
            attached = True
            attach_note = f"Đã đính kèm tệp gốc ({doc_name})."
        else:
            attach_note = "Tệp vượt quá 10 MB nên hệ thống chuyển sang gửi liên kết mở an toàn."

    sent: List[str] = []
    failed: List[Dict[str, str]] = []

    def _dispatch(server: smtplib.SMTP):
        server.login(smtp_user, smtp_pass)
        for target in recipient_emails:
            try:
                msg = _build_share_email_message(
                    recipient_email=target,
                    smtp_from_name=smtp_from_name,
                    smtp_user=smtp_user,
                    app_url=app_url,
                    doc_id=doc_id,
                    doc_name=doc_name,
                    total_pages=total_pages,
                    chapters_count=chapters_count,
                    file_size_label=file_size_label,
                    sender_name=sender_name,
                    sender_email=sender_email,
                    note_message=note_message,
                    is_shared=is_shared,
                    version_number=version_number,
                    attachment_payload=attachment_payload,
                    attachment_filename=doc_name if attached else None,
                )
                server.send_message(msg)
                sent.append(target)
            except Exception as send_exc:
                failed.append({"email": target, "error": str(send_exc)})

    if smtp_port == 465:
        with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=20) as server:
            _dispatch(server)
    else:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=20) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            _dispatch(server)

    return {
        "recipient": sent[0] if sent else (recipient_emails[0] if recipient_emails else ""),
        "sent": sent,
        "failed": failed,
        "attached": attached,
        "mode": "attachment" if attached else "link_only",
        "note": attach_note,
    }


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
    version_number: Optional[int] = None,
) -> Dict[str, Any]:
    return send_textbook_share_emails(
        recipient_emails=[recipient_email.strip()],
        doc_id=doc_id,
        doc_name=doc_name,
        total_pages=total_pages,
        chapters_count=chapters_count,
        file_size_label=file_size_label,
        sender_name=sender_name,
        sender_email=sender_email,
        note_message=note_message,
        is_shared=is_shared,
        attach_file=attach_file,
        file_path=file_path,
    )
