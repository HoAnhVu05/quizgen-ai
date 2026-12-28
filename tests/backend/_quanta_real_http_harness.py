# -*- coding: utf-8 -*-
"""
Real FastAPI + Real SQLite/JSON Multi-Service ASGI Harness for Quanta v3 Integration Tests.
Tạo đầy đủ 6 FastAPI app thật (auth, document, exam, payment, support, student) trên DB tạm,
chuyển hướng mọi `httpx.AsyncClient` qua `httpx.ASGITransport(app=...)` (0% mocked HTTP responses).
"""

from __future__ import annotations

import importlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import types
from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from unittest import mock

import fitz
import httpx

REPO_ROOT = Path(__file__).resolve().parents[2]
SERVICES_DIR = REPO_ROOT / "services"


def _load_service_module(pkg_name: str, service_dir: Path, entry_submod: str = "main"):
    pkg = types.ModuleType(pkg_name)
    pkg.__path__ = [str(service_dir / "src")]
    pkg.__package__ = pkg_name
    sys.modules[pkg_name] = pkg
    return importlib.import_module(f"{pkg_name}.{entry_submod}")


def _cleanup_pkg(pkg_name: str) -> None:
    for k in list(sys.modules.keys()):
        if k == pkg_name or k.startswith(f"{pkg_name}."):
            sys.modules.pop(k, None)


class MultiServiceASGITransport(httpx.AsyncBaseTransport):
    """Định tuyến HTTP async theo port (8001/8002/8005/8007/8008/8009) vào thẳng FastAPI app thật."""

    def __init__(self, app_by_port: Dict[int, Any]) -> None:
        self._transports = {
            port: httpx.ASGITransport(app=app) for port, app in app_by_port.items()
        }
        self.recorded_requests: List[Dict[str, Any]] = []

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        port = request.url.port
        if port not in self._transports:
            raise httpx.ConnectError(f"No real ASGI app registered for port {port}", request=request)
        resp = await self._transports[port].handle_async_request(request)
        self.recorded_requests.append(
            {
                "port": port,
                "method": request.method,
                "path": request.url.path,
                "body": bytes(request.content or b""),
                "status_code": resp.status_code,
            }
        )
        return resp

    async def aclose(self) -> None:
        for tr in self._transports.values():
            await tr.aclose()


class QuantaRealServicesHarness:
    """Nạp 6 microservice FastAPI thật + seed dữ liệu SQLite/JSON cô lập trong thư mục tạm."""

    ENV_KEYS = (
        "DATABASE_URL", "STUDENT_DATABASE_URL", "SUPPORT_DATABASE_URL",
        "INTERNAL_GATEWAY_SECRET", "ENVIRONMENT", "DOCUMENT_STORAGE_DIR",
        "AUTH_SERVICE_URL", "DOCUMENT_SERVICE_URL", "EXAM_SERVICE_URL",
        "PAYMENT_SERVICE_URL", "SUPPORT_SERVICE_URL", "STUDENT_SERVICE_URL",
        "QUANTA_ALLOW_CROSS_DB_FALLBACK", "CHAT_EXPORTS_DIR",
    )

    def __init__(self) -> None:
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="quanta_real_http_"))
        self.prev_env = {k: os.environ.get(k) for k in self.ENV_KEYS}
        self.pkgs: List[str] = []
        self.engines: List[Any] = []
        self.apps: Dict[int, Any] = {}
        self.modules: Dict[str, Any] = {}
        self.transport: Any = None
        self.stack = ExitStack()
        self.secret = "sec-real-http-2026"

    def _make_sample_pdf(self, path: Path, text: str = "Chuong 1 Suc ben vat lieu va ung suat keo nen.") -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        doc = fitz.open()
        for idx in range(2):
            page = doc.new_page()
            page.insert_text((72, 72), f"Trang {idx + 1}: {text}")
        doc.save(str(path))
        doc.close()

    def start(self) -> "QuantaRealServicesHarness":
        os.environ["INTERNAL_GATEWAY_SECRET"] = self.secret
        os.environ["ENVIRONMENT"] = "production"
        os.environ["QUANTA_ALLOW_CROSS_DB_FALLBACK"] = "0"
        doc_store = self.tmp_dir / "doc_data" / "uploads"
        doc_store.mkdir(parents=True, exist_ok=True)
        os.environ["DOCUMENT_STORAGE_DIR"] = str(doc_store)
        os.environ["AUTH_SERVICE_URL"] = "http://127.0.0.1:8001"
        os.environ["DOCUMENT_SERVICE_URL"] = "http://127.0.0.1:8002"
        os.environ["EXAM_SERVICE_URL"] = "http://127.0.0.1:8005"
        os.environ["PAYMENT_SERVICE_URL"] = "http://127.0.0.1:8007"
        os.environ["SUPPORT_SERVICE_URL"] = "http://127.0.0.1:8008"
        os.environ["STUDENT_SERVICE_URL"] = "http://127.0.0.1:8009"

        self._boot_auth()
        self._boot_document(doc_store)
        self._boot_exam()
        self._boot_payment()
        self._boot_support()
        self._boot_student()

        transport = MultiServiceASGITransport(self.apps)
        self.transport = transport
        orig_async_client = httpx.AsyncClient

        class _RoutedAsyncClient(orig_async_client):
            def __init__(self, *args, **kwargs):
                if "transport" not in kwargs or kwargs["transport"] is None:
                    kwargs["transport"] = transport
                super().__init__(*args, **kwargs)

        self.stack.enter_context(mock.patch("httpx.AsyncClient", _RoutedAsyncClient))
        exports_dir = self.tmp_dir / "chat_exports"
        exports_dir.mkdir(parents=True, exist_ok=True)
        try:
            import src.quanta_v3.executors.exam_exec as exam_exec_mod
            self.stack.enter_context(mock.patch.object(exam_exec_mod, "CHAT_EXPORTS_DIR", str(exports_dir)))
        except Exception:
            pass
        return self

    def _boot_auth(self) -> None:
        db_path = self.tmp_dir / "auth.db"
        os.environ["DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
        pkg = "real_auth_svc"
        self.pkgs.append(pkg)
        m = _load_service_module(pkg, SERVICES_DIR / "auth-service", "main")
        db_mod = sys.modules[f"{pkg}.database"]
        models = sys.modules[f"{pkg}.models"]
        db_mod.Base.metadata.create_all(bind=db_mod.engine)
        self.engines.append(db_mod.engine)
        with db_mod.SessionLocal() as db:
            db.add(models.UserDB(id="usr-lec-001", email="gv1@uth.edu.vn", password_hash="h", full_name="TS. Hồ Anh Vũ", role="head_of_department", university="UTH", faculty="CNTT", plan_tier="PRO_MONTH"))
            db.add(models.UserDB(id="usr-adm-001", email="admin@uth.edu.vn", password_hash="h", full_name="Admin UTH", role="admin", plan_tier="ENTERPRISE"))
            db.commit()
        self.apps[8001] = m.app
        self.modules["auth"] = m
        self.auth_db_path = db_path

    def _boot_document(self, doc_store: Path) -> None:
        db_path = self.tmp_dir / "docs.db"
        os.environ["DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
        pkg = "real_doc_svc"
        self.pkgs.append(pkg)
        m = _load_service_module(pkg, SERVICES_DIR / "document-service", "main")
        db_mod = sys.modules[f"{pkg}.database"]
        models = sys.modules[f"{pkg}.models"]
        sh = sys.modules[f"{pkg}.storage_helpers"]
        db_mod.Base.metadata.create_all(bind=db_mod.engine)
        self.engines.append(db_mod.engine)

        pdf_ready = doc_store / "doc-ready_sucben.pdf"
        pdf_ocr = doc_store / "doc-ocr_scan.pdf"
        pdf_canc = doc_store / "doc-cancelled_scan.pdf"
        pdf_quar = doc_store / "quarantine" / "doc-quar_bad.pdf"
        for p in (pdf_ready, pdf_ocr, pdf_canc, pdf_quar):
            self._make_sample_pdf(p)

        with db_mod.SessionLocal() as db:
            db.add_all([
                models.DocumentDB(id="doc-ready", user_id="usr-lec-001", name="Giáo trình Sức bền vật liệu.pdf", file_path=str(pdf_ready), file_size="120 KB", total_pages=12, chapters_count=2, status="ready", progress=100, is_shared=0, sharing_scope="private", lineage_id="doc-ready", version_number=1, is_active_version=0),
                models.DocumentDB(id="doc-v2", user_id="usr-lec-001", name="Giáo trình Sức bền vật liệu v2.pdf", file_path=str(pdf_ready), file_size="125 KB", total_pages=14, chapters_count=2, status="ready", progress=100, is_shared=1, sharing_scope="public", lineage_id="doc-ready", version_number=2, is_active_version=1),
                models.DocumentDB(id="doc-ocr", user_id="usr-lec-001", name="Sách Scan Chờ OCR.pdf", file_path=str(pdf_ocr), file_size="150 KB", total_pages=20, chapters_count=0, status="awaiting_ocr_confirm", progress=10),
                models.DocumentDB(id="doc-extract", user_id="usr-lec-001", name="Tài liệu Đang Quét.pdf", file_path=str(pdf_ocr), file_size="110 KB", total_pages=10, chapters_count=0, status="extracting", progress=30),
                models.DocumentDB(id="doc-cancelled", user_id="usr-lec-001", name="Tài liệu Đã Hủy.pdf", file_path=str(pdf_canc), file_size="90 KB", total_pages=8, chapters_count=0, status="cancelled", progress=0),
                models.DocumentDB(id="doc-quar", user_id="usr-lec-001", name="Tài liệu Cách Ly.pdf", file_path=str(pdf_quar), quarantine_path=str(pdf_quar), file_size="95 KB", total_pages=5, chapters_count=0, status="quarantined", progress=0),
                models.DocumentChapterDB(id="ch-r1", document_id="doc-ready", chapter_index=1, title="Chương 1: Kéo nén đúng tâm", page_start=1, page_end=6),
                models.DocumentChunkDB(id="chk-r1", document_id="doc-ready", page_number=1, chapter="Chương 1: Kéo nén đúng tâm", char_count=60, text_snippet="Ứng suất pháp sigma = N/A trong thanh chịu kéo nén đúng tâm."),
            ])
            db.commit()

        sh.QGROUPS_FILE.write_text(json.dumps([
            {"id": "qg-owned", "code": "QGRP-OWN1", "name": "Nhóm Sức Bền UTH", "department": "Cơ khí", "ownerEmail": "gv1@uth.edu.vn", "ownerName": "TS. Hồ Anh Vũ", "joinPolicy": "approval_required", "members": ["gv1@uth.edu.vn", "colleague1@uth.edu.vn"], "pendingRequests": [{"id": "req-join-1", "email": "pending_gv@uth.edu.vn", "name": "ThS. Chờ Duyệt"}], "messages": [{"id": "qgmsg-1", "senderEmail": "gv1@uth.edu.vn", "text": "Thông báo họp bộ môn", "isPinned": False, "reactions": {}}], "isDirect": False},
            {"id": "qg-invite", "code": "INVITE1", "name": "Nhóm Riêng Tư", "ownerEmail": "other@uth.edu.vn", "joinPolicy": "invite_only", "members": ["other@uth.edu.vn"], "messages": [], "isDirect": False},
            {"id": "dm-friend1", "name": "TS. Bạn Bè", "ownerEmail": "gv1@uth.edu.vn", "directPartnerEmail": "friend1@uth.edu.vn", "directPartnerName": "TS. Bạn Bè", "members": ["gv1@uth.edu.vn", "friend1@uth.edu.vn"], "messages": [], "isDirect": True, "isUnfriended": False},
        ], ensure_ascii=False), encoding="utf-8")
        sh.QGROUP_INVITATIONS_FILE.write_text(json.dumps([
            {"id": "inv-1", "groupId": "qg-invite", "groupCode": "INVITE1", "groupName": "Nhóm Riêng Tư", "inviterEmail": "other@uth.edu.vn", "inviterName": "TS. Khác", "targetEmail": "gv1@uth.edu.vn", "status": "pending"},
        ], ensure_ascii=False), encoding="utf-8")
        sh.FRIEND_REQUESTS_FILE.write_text(json.dumps([
            {"id": "fr-in-1", "senderEmail": "newcol@uth.edu.vn", "senderName": "ThS. Đồng Nghiệp Mới", "targetEmail": "gv1@uth.edu.vn", "status": "pending"},
        ], ensure_ascii=False), encoding="utf-8")
        sh.FORUM_POSTS_FILE.write_text(json.dumps([
            {"id": "fp-1", "title": "Chia sẻ đề cương Cơ học", "content": "Nội dung mẫu", "authorEmail": "gv1@uth.edu.vn", "authorName": "TS. Hồ Anh Vũ", "likes": 0, "likedByEmails": [], "bookmarkedByEmails": [], "comments": [{"id": "cmt-1", "authorEmail": "gv1@uth.edu.vn", "authorName": "TS. Hồ Anh Vũ", "content": "Bình luận ban đầu"}]},
        ], ensure_ascii=False), encoding="utf-8")

        self.apps[8002] = m.app
        self.modules["document"] = m
        self.modules["doc_db"] = db_mod
        self.modules["doc_models"] = models
        self.modules["doc_sh"] = sh

    def _boot_exam(self) -> None:
        db_path = self.tmp_dir / "exam.db"
        os.environ["DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
        pkg = "real_exam_svc"
        self.pkgs.append(pkg)
        m = _load_service_module(pkg, SERVICES_DIR / "exam-service", "main")
        db_mod = sys.modules[f"{pkg}.database"]
        models = sys.modules[f"{pkg}.models"]
        db_mod.Base.metadata.create_all(bind=db_mod.engine)
        self.engines.append(db_mod.engine)
        with db_mod.SessionLocal() as db:
            q1 = models.QuestionDB(id="q-1", document_id="doc-ready", source_chunk_id="chk-r1", textbook_name="Sức bền vật liệu", chapter="Chương 1", bloom_level="Nhận biết", question_text="Công thức ứng suất pháp?", options=[{"id": "A", "label": "A", "text": "N/A"}, {"id": "B", "label": "B", "text": "N*A"}], correct_answer_id="A", explanation="sigma = N/A", status="approved", created_by="usr-lec-001")
            ex1 = models.ExamDB(id="ex-1", user_id="usr-lec-001", title="Đề Sức bền giữa kỳ", subject="Sức bền vật liệu", exam_codes=["101"], selected_question_ids=["q-1"], questions_snapshot=[{"id": "q-1", "question": "Công thức ứng suất pháp?", "options": [{"id": "A", "label": "A", "text": "N/A"}, {"id": "B", "label": "B", "text": "N*A"}], "correctAnswerId": "A", "explanation": "sigma = N/A", "bloomLevel": "Nhận biết"}], format="docx")
            act1 = models.SystemActivityDB(id="act-1", user_id="usr-lec-001", action_type="export_exam", title="Xuất đề mẫu", detail="Sức bền - 1 câu")
            db.add_all([q1, ex1, act1])
            db.commit()
        self.apps[8005] = m.app
        self.modules["exam"] = m
        self.modules["exam_db"] = db_mod
        self.modules["exam_models"] = models

    def _boot_payment(self) -> None:
        pay_db = self.tmp_dir / "payment.db"
        os.environ["DATABASE_URL"] = f"sqlite:///{pay_db.as_posix()}"
        pkg = "real_pay_svc"
        self.pkgs.append(pkg)
        m = _load_service_module(pkg, SERVICES_DIR / "payment-service", "main")
        m.PAYMENT_DB_PATH = str(pay_db)
        m.AUTH_DB_PATH = str(self.auth_db_path)
        m.init_db()
        conn = sqlite3.connect(str(pay_db))
        conn.execute("INSERT OR REPLACE INTO vouchers (id, code, discount_percent, max_uses, used_count, is_active, description) VALUES (?, ?, ?, ?, ?, ?, ?)", ("v-sale20", "SALE20", 20, 50, 0, 1, "Giảm 20%"))
        exp = (datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(minutes=15)).strftime("%Y-%m-%d %H:%M:%S")
        conn.execute("INSERT OR REPLACE INTO orders (id, order_code, user_id, user_email, user_name, plan_id, plan_code, plan_name, amount_vnd, payment_method, status, transfer_content, bank_name, bank_account, bank_account_name, expires_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", ("ord-1", "QZ123456", "usr-lec-001", "gv1@uth.edu.vn", "TS. Hồ Anh Vũ", "plan_pro_month", "PRO_MONTH", "Pro Hàng Tháng", 99000, "VIETQR", "PENDING", "QUIZGEN QZ123456", "MB", "0001", "QUIZGEN", exp))
        conn.commit()
        conn.close()
        self.engines.append(sys.modules[f"{pkg}.database"].engine)
        self.apps[8007] = m.app
        self.modules["payment"] = m

    def _boot_support(self) -> None:
        sup_db = self.tmp_dir / "support.db"
        os.environ["SUPPORT_DATABASE_URL"] = f"sqlite:///{sup_db.as_posix()}"
        os.environ["DATABASE_URL"] = f"sqlite:///{sup_db.as_posix()}"
        pkg = "real_sup_svc"
        self.pkgs.append(pkg)
        m = _load_service_module(pkg, SERVICES_DIR / "support-service", "main")
        db_mod = sys.modules[f"{pkg}.database"]
        models = sys.modules[f"{pkg}.models"]
        db_mod.Base.metadata.create_all(bind=db_mod.engine)
        self.engines.append(db_mod.engine)
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        with db_mod.SessionLocal() as db:
            db.add(models.SupportTicket(id="tk-1", ticket_code="TK-2026-10001", user_id="usr-lec-001", user_email="gv1@uth.edu.vn", user_role="LECTURER", user_tier="PRO", category="EXAM_EXPORT_ERROR", priority="HIGH", status="OPEN", subject="Lỗi xuất đề thử nghiệm", description="Mô tả lỗi xuất đề thử nghiệm chi tiết", sla_first_response_due=now + timedelta(hours=4), sla_resolution_due=now + timedelta(hours=12)))
            db.add(models.SupportTicket(id="tk-2", ticket_code="TK-2026-10002", user_id="usr-lec-001", user_email="gv1@uth.edu.vn", user_role="LECTURER", user_tier="PRO", category="GENERAL_INQUIRY", priority="LOW", status="CLOSED", subject="Phiếu đã đóng", description="Phiếu cũ đã xử lý xong", sla_first_response_due=now + timedelta(hours=4), sla_resolution_due=now + timedelta(hours=12)))
            cat = models.SupportFAQCategory(id="faq-cat-1", name="Hướng dẫn chung", slug="general", description="FAQ", display_order=1, is_active=True)
            art = models.SupportFAQArticle(id="faq-art-1", category_id="faq-cat-1", title="Cách xuất đề chuẩn 2025", slug="xuat-de-2025", content_markdown="Chi tiết", tags="export", is_published=True)
            db.add_all([cat, art])
            db.commit()
        self.apps[8008] = m.app
        self.modules["support"] = m

    def _boot_student(self) -> None:
        stu_db = self.tmp_dir / "student.db"
        os.environ["STUDENT_DATABASE_URL"] = f"sqlite:///{stu_db.as_posix()}"
        os.environ["DATABASE_URL"] = f"sqlite:///{stu_db.as_posix()}"
        pkg = "real_stu_svc"
        self.pkgs.append(pkg)
        m = _load_service_module(pkg, SERVICES_DIR / "student-service", "main")
        db_mod = sys.modules[f"{pkg}.database"]
        models = sys.modules[f"{pkg}.models"]
        db_mod.Base.metadata.create_all(bind=db_mod.engine)
        self.engines.append(db_mod.engine)
        with db_mod.SessionLocal() as db:
            db.add_all([
                models.StudyGroupDB(id="sg-1", lecturer_id="usr-lec-001", lecturer_email="gv1@uth.edu.vn", lecturer_name="TS. Hồ Anh Vũ", name="Lớp Sức Bền K24", subject="Sức bền vật liệu", join_code="SB2026", join_policy="approval", is_public=True),
                models.StudyGroupDB(id="sg-other", lecturer_id="usr-other", lecturer_email="other@uth.edu.vn", lecturer_name="TS. Khác", name="Lớp Cơ Lý Thuyết", subject="Cơ học", join_code="CL2026", join_policy="auto", is_public=True),
                models.StudyGroupMemberDB(id="sgm-sv1", group_id="sg-1", student_id="usr-sv1", student_email="sv1@uth.edu.vn", student_name="Nguyễn Văn Sinh Viên", student_code="SV001", member_role="student", status="pending"),
                models.StudyAssignmentDB(id="asg-1", group_id="sg-1", lecturer_email="gv1@uth.edu.vn", exam_id="ex-1", title="Bài kiểm tra 1", mode="practice", questions_snapshot_json=json.dumps([{"id": "q-1", "question": "Tính ứng suất?", "questionType": "ESSAY", "options": [], "correctAnswerId": ""}]), duration_minutes=45, essay_grading_mode="manual"),
                models.StudentAttemptDB(id="att-1", assignment_id="asg-1", group_id="sg-1", student_id="usr-sv1", student_email="sv1@uth.edu.vn", student_name="Nguyễn Văn Sinh Viên", attempt_number=1, status="in_progress", answers_json=json.dumps({"q-1": "sigma = N/A"}), total_questions=1, out_count=1),
                models.StudyGroupMessageDB(id="sgmsg-1", group_id="sg-1", sender_id="usr-lec-001", sender_email="gv1@uth.edu.vn", sender_name="TS. Hồ Anh Vũ", sender_role="owner_lecturer", text="Chào cả lớp K24"),
            ])
            db.commit()
        self.apps[8009] = m.app
        self.modules["student"] = m
        self.modules["stu_db"] = db_mod
        self.modules["stu_models"] = models

    def stop(self) -> None:
        self.stack.close()
        for eng in self.engines:
            try:
                eng.dispose()
            except Exception:
                pass
        for pkg in self.pkgs:
            _cleanup_pkg(pkg)
        for k, v in self.prev_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.tmp_dir, ignore_errors=True)
