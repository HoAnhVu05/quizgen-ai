"""Email & 30-minute reminder dispatcher for Study Assignments in student-service."""

from datetime import datetime, timedelta, timezone
import html
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select

from .database import SessionLocal
from .models import StudyAssignmentDB, StudyGroupDB, StudyGroupMemberDB


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _format_vn_dt(dt: Optional[datetime]) -> str:
    if not dt:
        return "Mở ngay"
    vn = dt + timedelta(hours=7)
    return vn.strftime("%H:%M · %d/%m/%Y")


def _load_smtp_config() -> Tuple[str, int, str, str, str]:
    smtp_host = (os.getenv("SMTP_HOST") or "smtp.gmail.com").strip()
    smtp_port = int(os.getenv("SMTP_PORT") or "587")
    smtp_user = (os.getenv("SMTP_USER") or "quizgen.ai.team@gmail.com").strip()
    smtp_pass = (os.getenv("SMTP_PASS") or os.getenv("SMTP_PASSWORD") or "").strip()
    smtp_from = (os.getenv("SMTP_FROM_NAME") or "QuizGen AI").strip()
    return smtp_host, smtp_port, smtp_user, smtp_pass, smtp_from


def _send_email_batch(to_emails: List[str], subject: str, html_body: str) -> int:
    clean_targets = sorted({(e or "").strip().lower() for e in to_emails if e and "@" in e})
    if not clean_targets:
        return 0
    smtp_host, smtp_port, smtp_user, smtp_pass, smtp_from = _load_smtp_config()
    if not smtp_user or not smtp_pass or "your_" in smtp_pass.lower():
        return 0

    sent_count = 0
    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(smtp_user, smtp_pass)
            for recipient in clean_targets:
                try:
                    msg = MIMEMultipart("alternative")
                    msg["Subject"] = subject
                    msg["From"] = f"{smtp_from} <{smtp_user}>"
                    msg["To"] = recipient
                    msg.attach(MIMEText(html_body, "html", "utf-8"))
                    server.sendmail(smtp_user, [recipient], msg.as_string())
                    sent_count += 1
                except Exception as inner_err:
                    print(f"[STUDENT EMAIL] Failed sending to {recipient}: {inner_err}")
    except Exception as err:
        print(f"[STUDENT EMAIL] SMTP connection error: {err}")
    return sent_count


def _build_assignment_email_html(
    *,
    is_urgent_30m: bool,
    group_name: str,
    subject_name: str,
    lecturer_name: str,
    lecturer_email: str,
    title: str,
    mode: str,
    question_count: int,
    duration_minutes: int,
    open_at: Optional[datetime],
    close_at: Optional[datetime],
) -> str:
    mode_label = "Thi thử (Giám sát)" if mode == "mock_exam" else "Ôn tập"
    banner_bg = "#b91c1c" if is_urgent_30m else "#008689"
    banner_title = (
        "⏰ NHẮC LỊCH KHẨN: SẮP MỞ ĐỀ TRONG 30 PHÚT NỮA!"
        if is_urgent_30m
        else "📚 THÔNG BÁO BÀI KIỂM TRA / ÔN TẬP MỚI"
    )
    banner_sub = (
        "Hãy đăng nhập vào QuizGen AI và vào đúng nhóm học tập để chuẩn bị làm bài đúng giờ."
        if is_urgent_30m
        else "Giảng viên vừa giao một bài kiểm tra mới trong nhóm học tập của bạn."
    )
    open_str = f"{_format_vn_dt(open_at)} (UTC+7)" if open_at else "Mở ngay (Có thể vào làm bài liền)"
    close_str = f"{_format_vn_dt(close_at)} (UTC+7)" if close_at else "Theo quy định của Giảng viên"

    return f"""
    <div style="font-family:Arial,Helvetica,sans-serif;max-width:600px;margin:0 auto;border:1px solid #e2e8f0;border-radius:16px;overflow:hidden;background:#ffffff;">
      <div style="background:{banner_bg};color:#ffffff;padding:20px 24px;">
        <div style="font-size:12px;font-weight:700;letter-spacing:0.5px;opacity:0.95;">QUIZGEN AI · KÊNH HỌC TẬP</div>
        <h2 style="margin:6px 0 4px;font-size:18px;line-height:1.35;">{html.escape(banner_title)}</h2>
        <p style="margin:0;font-size:13px;opacity:0.95;">{html.escape(banner_sub)}</p>
      </div>
      <div style="padding:20px 24px;color:#1e293b;font-size:14px;line-height:1.6;">
        <div style="padding:14px 16px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:12px;margin-bottom:16px;">
          <div style="font-size:12px;color:#64748b;font-weight:700;text-transform:uppercase;">Tên bài kiểm tra</div>
          <div style="font-size:16px;font-weight:800;color:#0f172a;margin-top:2px;">{html.escape(title)}</div>
        </div>
        <table style="width:100%;border-collapse:collapse;font-size:13px;">
          <tr><td style="padding:6px 0;color:#64748b;width:150px;">Nhóm học tập:</td><td style="padding:6px 0;font-weight:700;color:#0f172a;">{html.escape(group_name)}</td></tr>
          <tr><td style="padding:6px 0;color:#64748b;">Môn học:</td><td style="padding:6px 0;font-weight:600;color:#0f172a;">{html.escape(subject_name or 'Chung')}</td></tr>
          <tr><td style="padding:6px 0;color:#64748b;">Giảng viên giao:</td><td style="padding:6px 0;font-weight:600;color:#0f172a;">{html.escape(lecturer_name)} ({html.escape(lecturer_email)})</td></tr>
          <tr><td style="padding:6px 0;color:#64748b;">Hình thức:</td><td style="padding:6px 0;font-weight:700;color:#008689;">{html.escape(mode_label)}</td></tr>
          <tr><td style="padding:6px 0;color:#64748b;">Số câu &amp; Thời lượng:</td><td style="padding:6px 0;font-weight:700;color:#0f172a;">{question_count} câu · {duration_minutes} phút</td></tr>
          <tr><td style="padding:6px 0;color:#64748b;">Thời gian mở đề:</td><td style="padding:6px 0;font-weight:800;color:{'#b91c1c' if is_urgent_30m else '#0f172a'};">{html.escape(open_str)}</td></tr>
          <tr><td style="padding:6px 0;color:#64748b;">Thời gian đóng đề:</td><td style="padding:6px 0;font-weight:600;color:#0f172a;">{html.escape(close_str)}</td></tr>
        </table>
      </div>
      <div style="padding:14px 24px;background:#f8fafc;border-top:1px solid #e2e8f0;font-size:12px;color:#64748b;">
        Email thông báo tự động từ hệ thống học tập QuizGen AI.
      </div>
    </div>
    """


def send_assignment_scheduled_emails(
    *,
    student_emails: List[str],
    group_name: str,
    subject_name: str,
    lecturer_name: str,
    lecturer_email: str,
    title: str,
    mode: str,
    question_count: int,
    duration_minutes: int,
    open_at: Optional[datetime],
    close_at: Optional[datetime],
) -> int:
    subject = f"[QuizGen AI] Thông báo bài {'thi thử' if mode == 'mock_exam' else 'ôn tập'} mới: {title} ({group_name})"
    body = _build_assignment_email_html(
        is_urgent_30m=False,
        group_name=group_name,
        subject_name=subject_name,
        lecturer_name=lecturer_name,
        lecturer_email=lecturer_email,
        title=title,
        mode=mode,
        question_count=question_count,
        duration_minutes=duration_minutes,
        open_at=open_at,
        close_at=close_at,
    )
    return _send_email_batch(student_emails, subject, body)


def run_30m_reminder_sweep() -> int:
    """Kiểm tra các bài thi sắp mở trong vòng 30 phút tới và gửi email nhắc lịch đúng 1 lần."""
    now = _utc_now()
    horizon = now + timedelta(minutes=30)
    sent_total = 0
    db = SessionLocal()
    try:
        due_rows = db.execute(
            select(StudyAssignmentDB).filter(
                StudyAssignmentDB.open_at.isnot(None),
                StudyAssignmentDB.open_at > now,
                StudyAssignmentDB.open_at <= horizon,
                StudyAssignmentDB.reminder_30m_sent == False,  # noqa: E712
            )
        ).scalars().all()
        for asg in due_rows:
            grp = db.execute(select(StudyGroupDB).filter_by(id=asg.group_id)).scalar_one_or_none()
            if not grp:
                asg.reminder_30m_sent = True
                continue
            members = db.execute(
                select(StudyGroupMemberDB).filter_by(group_id=grp.id, status="approved")
            ).scalars().all()
            stu_emails = [
                (m.student_email or "").strip().lower()
                for m in members
                if (getattr(m, "member_role", "student") or "student") == "student"
                and (m.student_email or "").strip().lower() != (grp.lecturer_email or "").strip().lower()
            ]
            if stu_emails:
                import json
                try:
                    q_count = len(json.loads(asg.questions_snapshot_json or "[]"))
                except Exception:
                    q_count = 0
                subject = f"[NHẮC LỊCH KHẨN · 30 PHÚT] Sắp mở đề: {asg.title} ({grp.name})"
                body = _build_assignment_email_html(
                    is_urgent_30m=True,
                    group_name=grp.name,
                    subject_name=grp.subject or "",
                    lecturer_name=grp.lecturer_name or grp.lecturer_email.split("@")[0],
                    lecturer_email=grp.lecturer_email,
                    title=asg.title,
                    mode=asg.mode,
                    question_count=q_count,
                    duration_minutes=int(asg.duration_minutes or 30),
                    open_at=asg.open_at,
                    close_at=asg.close_at,
                )
                sent_total += _send_email_batch(stu_emails, subject, body)
            asg.reminder_30m_sent = True
        if due_rows:
            db.commit()
    except Exception as err:
        print(f"[STUDENT REMINDER SWEEP] Error: {err}")
    finally:
        db.close()
    return sent_total
