"""Email & 30-minute reminder dispatcher for Study Assignments in student-service."""

from datetime import datetime, timedelta, timezone
import html
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import List, Optional, Tuple
from urllib.parse import quote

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


def _build_assignment_url(group_id: str, assignment_id: str) -> str:
    base_url = (
        os.getenv("APP_PUBLIC_URL")
        or os.getenv("FRONTEND_URL")
        or "https://quizgenai.hoanhvu.id.vn"
    ).strip().rstrip("/")
    return f"{base_url}/?openStudyGroup={quote(group_id or '')}&openAssignment={quote(assignment_id or '')}"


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
    group_id: str,
    assignment_id: str,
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
    is_mock = mode == "mock_exam"
    type_upper = "ĐỀ THI THỬ" if is_mock else "BÀI ÔN TẬP"
    type_badge = "THI THỬ · GIÁM SÁT TẬP TRUNG" if is_mock else "ÔN TẬP · LUYỆN KIẾN THỨC"
    mode_label = "Thi thử (Tính giờ & Giám sát)" if is_mock else "Ôn tập (Luyện tập củng cố)"
    accent_color = "#7c3aed" if is_mock else "#008689"
    banner_bg = "#b91c1c" if is_urgent_30m else accent_color

    if is_urgent_30m:
        banner_title = f"⏰ NHẮC LỊCH KHẨN (CÒN 30 PHÚT): SẮP MỞ {type_upper}!"
        banner_sub = (
            "Đề Thi Thử sắp mở! Hãy vào nhóm học tập trước 5–10 phút, chuẩn bị kết nối mạng ổn định và không rời khỏi màn hình khi làm bài."
            if is_mock
            else "Bài Ôn Tập sắp mở sau 30 phút nữa! Hãy đăng nhập và vào nhóm học tập để bắt đầu ôn luyện đúng giờ."
        )
    elif open_at is None:
        banner_title = f"{'📝' if is_mock else '📘'} {type_upper} ĐÃ MỞ — VÀO LÀM BÀI NGAY"
        banner_sub = (
            f"Giảng viên vừa mở ngay một {type_upper.lower()} trong nhóm học tập của bạn. Bạn có thể bấm đường dẫn bên dưới để vào làm bài liền."
        )
    else:
        banner_title = f"{'📝' if is_mock else '📘'} THÔNG BÁO LỊCH {type_upper} MỚI"
        banner_sub = (
            f"Giảng viên vừa lên lịch một {type_upper.lower()} trong nhóm học tập của bạn. Hãy ghi nhớ thời gian mở đề bên dưới."
        )

    mode_note_bg = "#f5f3ff" if is_mock else "#f0fdfa"
    mode_note_border = "#ddd6fe" if is_mock else "#99f6e4"
    mode_note_text = (
        "📌 Lưu ý Thi thử: Hệ thống tự động đóng bài khi hết thời gian làm bài và ghi nhận các lượt rời khỏi màn hình thi."
        if is_mock
        else "💡 Lưu ý Ôn tập: Bạn có thể làm bài để củng cố kiến thức theo quy định mở/đóng đề của Giảng viên."
    )

    open_str = f"{_format_vn_dt(open_at)} (UTC+7)" if open_at else "Mở ngay (Có thể vào làm bài liền)"
    close_str = f"{_format_vn_dt(close_at)} (UTC+7)" if close_at else ("Tự động đóng sau khi hết giờ làm bài" if is_mock else "Theo quy định của Giảng viên")
    assignment_url = _build_assignment_url(group_id, assignment_id)
    cta_label = "Vào làm Đề Thi Thử ngay →" if is_mock else "Vào làm Bài Ôn Tập ngay →"

    return f"""
    <div style="font-family:Arial,Helvetica,sans-serif;max-width:620px;margin:0 auto;border:1px solid #e2e8f0;border-radius:16px;overflow:hidden;background:#ffffff;">
      <div style="background:{banner_bg};color:#ffffff;padding:22px 24px;">
        <div style="font-size:11px;font-weight:800;letter-spacing:0.6px;opacity:0.95;text-transform:uppercase;">QUIZGEN AI · {html.escape(type_badge)}</div>
        <h2 style="margin:8px 0 6px;font-size:18px;line-height:1.35;">{html.escape(banner_title)}</h2>
        <p style="margin:0;font-size:13px;line-height:1.5;opacity:0.95;">{html.escape(banner_sub)}</p>
      </div>
      <div style="padding:22px 24px;color:#1e293b;font-size:14px;line-height:1.6;">
        <div style="padding:14px 16px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:12px;margin-bottom:16px;">
          <div style="font-size:11px;color:#64748b;font-weight:700;text-transform:uppercase;">Tên {html.escape(type_upper.lower())}</div>
          <div style="font-size:16px;font-weight:800;color:#0f172a;margin-top:3px;">{html.escape(title)}</div>
        </div>
        <table style="width:100%;border-collapse:collapse;font-size:13px;margin-bottom:16px;">
          <tr><td style="padding:6px 0;color:#64748b;width:155px;">Loại bài:</td><td style="padding:6px 0;font-weight:800;color:{accent_color};">{html.escape(mode_label)}</td></tr>
          <tr><td style="padding:6px 0;color:#64748b;">Nhóm học tập:</td><td style="padding:6px 0;font-weight:700;color:#0f172a;">{html.escape(group_name)}</td></tr>
          <tr><td style="padding:6px 0;color:#64748b;">Môn học:</td><td style="padding:6px 0;font-weight:600;color:#0f172a;">{html.escape(subject_name or 'Chung')}</td></tr>
          <tr><td style="padding:6px 0;color:#64748b;">Giảng viên giao:</td><td style="padding:6px 0;font-weight:600;color:#0f172a;">{html.escape(lecturer_name)} ({html.escape(lecturer_email)})</td></tr>
          <tr><td style="padding:6px 0;color:#64748b;">Số câu &amp; Thời lượng:</td><td style="padding:6px 0;font-weight:700;color:#0f172a;">{question_count} câu · {duration_minutes} phút</td></tr>
          <tr><td style="padding:6px 0;color:#64748b;">Thời gian mở đề:</td><td style="padding:6px 0;font-weight:800;color:{'#b91c1c' if is_urgent_30m else '#0f172a'};">{html.escape(open_str)}</td></tr>
          <tr><td style="padding:6px 0;color:#64748b;">Thời gian đóng đề:</td><td style="padding:6px 0;font-weight:600;color:#0f172a;">{html.escape(close_str)}</td></tr>
        </table>
        <div style="padding:12px 14px;background:{mode_note_bg};border:1px solid {mode_note_border};border-radius:10px;font-size:12.5px;color:#334155;margin-bottom:20px;">
          {html.escape(mode_note_text)}
        </div>
        <div style="text-align:center;margin-bottom:14px;">
          <a href="{html.escape(assignment_url)}" style="display:inline-block;background:{banner_bg};color:#ffffff;text-decoration:none;font-weight:700;font-size:14px;padding:12px 24px;border-radius:10px;">
            {html.escape(cta_label)}
          </a>
        </div>
        <div style="padding-top:12px;border-top:1px dashed #e2e8f0;font-size:12px;color:#475569;word-break:break-all;">
          <strong>Đường dẫn trực tiếp đến bài kiểm tra:</strong><br/>
          <a href="{html.escape(assignment_url)}" style="color:{accent_color};text-decoration:underline;">{html.escape(assignment_url)}</a>
        </div>
      </div>
      <div style="padding:12px 24px;background:#f8fafc;border-top:1px solid #e2e8f0;font-size:12px;color:#64748b;">
        Email thông báo tự động từ hệ thống học tập QuizGen AI.
      </div>
    </div>
    """


def send_assignment_scheduled_emails(
    *,
    student_emails: List[str],
    group_id: str,
    assignment_id: str,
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
    kind_label = "Đề Thi Thử" if mode == "mock_exam" else "Bài Ôn Tập"
    status_label = "đã mở" if open_at is None else "mới"
    subject = f"[QuizGen AI] {kind_label} {status_label}: {title} — Nhóm {group_name}"
    body = _build_assignment_email_html(
        is_urgent_30m=False,
        group_id=group_id,
        assignment_id=assignment_id,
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
                kind_label = "Đề Thi Thử" if asg.mode == "mock_exam" else "Bài Ôn Tập"
                subject = f"[NHẮC LỊCH KHẨN · CÒN 30 PHÚT] Sắp mở {kind_label}: {asg.title} ({grp.name})"
                body = _build_assignment_email_html(
                    is_urgent_30m=True,
                    group_id=grp.id,
                    assignment_id=asg.id,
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
