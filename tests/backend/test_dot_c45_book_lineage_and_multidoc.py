# -*- coding: utf-8 -*-
"""
Đợt C4.5 (`[SCRUM-272]`) — Backend integration & unit tests (22 test cases):
1. Cache upload progress lưu/trả `status_detail`.
2. `group_documents_by_lineage` trả `readyVersionCount`, `sharedVersionCount`, `pendingVersions` + live overlay.
3. Email share helper hiển thị phiên bản `v{version_number}`.
4. `POST /documents/{id}/share`: `apply_scope="version"` vs `apply_scope="lineage"`.
5. `_assert_doc_read_permission`: chặn non-owner khi `is_shared=0` dù `sharing_scope='department'` hoặc `status != 'ready'`.
6. `GET /documents/{id}/versions`: non-owner chỉ thấy bản công khai ready; owner thấy pending/awaiting kèm live progress.
7. Quota pre-check: cho phép `v2/v3` vào Đời sách đã có khi chạm `max_docs`, vẫn chặn tạo sách mới độc lập & parent lạ.
8. Forum `create_forum_post` giữ `documentId`, `lineageId`, `versionNumber`.
9. Admin `unapprove` đặt đồng thời `is_approved=0, is_shared=0, sharing_scope='private'`.
10. Admin fallback delete promote healthy sibling (`is_active_version=1`).
11. Admin `moderation/overview` lọc `awaiting_lineage_confirm` & trả `version_number`/`lineage_id`.
12. `ai-service` `generator._normalize_questions` đa giáo trình gắn đúng `documentId`/`textbookName` theo chunk & chống trộn ảnh cùng trang.
13. Quanta `exam.generate` ưu tiên `isActiveVersion`.
14. Quanta `doc.manage(toggle_share, applyScope="version")` gửi đúng `apply_scope="version"`.
15. Hạng mục 7: `copilot_memory._norm_ws` strip FE confirm badge.
16. Hạng mục 7: `load_authoritative_recent_history` giữ `attachments` dù FE có badge xác nhận.
17. Hạng mục 7: `load_recent_chat_attachments` đọc trực tiếp từ `CopilotChatMessageDB`.
18. Hạng mục 7: `media_grounding` chặn URL Unsplash bịa & ground sang URL thật trong `ctx["_chatAttachments"]`.
19. Hạng mục 7: `forum.managePost(create)` chặn đăng bài thiếu ảnh & ảnh Unsplash bịa (`MISSING_MEDIA_ATTACHMENT`).
20. Hạng mục 7: `MISSING_MEDIA_ATTACHMENT` có mặt trong `error_catalog.INTERNAL_ERR_CODE_VI_MAP`.
21. Hạng mục 8: `record_user_feedback(vote="none")` thu hồi `up` và gỡ episode không frozen.
22. Hạng mục 8: `record_user_feedback(vote="none")` thu hồi `down`, khôi phục `verdict="PASS"` và cắt ghi chú `User bấm 👎`.
"""

from __future__ import annotations

import asyncio
import importlib
import sqlite3
import sys
import tempfile
import types
import unittest
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

ROOT = Path(__file__).resolve().parents[2]
DOC_SVC_DIR = ROOT / "services" / "document-service"
AI_SVC_DIR = ROOT / "services" / "ai-service"
ADMIN_SVC_DIR = ROOT / "services" / "admin-service"


@contextmanager
def _service_ctx(service_root: Path):
    """Isolate `src.*` imports for a specific microservice so running all tests together never collides."""
    prev_src = {k: v for k, v in sys.modules.items() if k == "src" or k.startswith("src.")}
    prev_path = list(sys.path)
    for k in list(prev_src):
        sys.modules.pop(k, None)
    root_str = str(service_root)
    src_str = str(service_root / "src")
    sys.path = [p for p in sys.path if p not in (str(DOC_SVC_DIR), str(AI_SVC_DIR), str(ADMIN_SVC_DIR), str(DOC_SVC_DIR / "src"), str(AI_SVC_DIR / "src"), str(ADMIN_SVC_DIR / "src"))]
    sys.path.insert(0, root_str)
    # Stub heavy optional libs if absent in host Python
    injected = []
    for opt in ("fitz", "pdfplumber", "pptx", "chromadb"):
        if opt not in sys.modules:
            sys.modules[opt] = types.ModuleType(opt)
            injected.append(opt)
    try:
        importlib.invalidate_caches()
        yield
    finally:
        for k in list(sys.modules):
            if k == "src" or k.startswith("src."):
                sys.modules.pop(k, None)
        sys.modules.update(prev_src)
        for opt in injected:
            sys.modules.pop(opt, None)
        sys.path = prev_path


def _make_doc_ns(**kw):
    defaults = dict(
        id="doc-1",
        user_id="usr-owner",
        name="GiaoTrinh.pdf",
        file_size="2.0 MB",
        total_pages=20,
        chapters_count=4,
        status="ready",
        progress=100,
        active_run_id="run-1",
        lineage_id="lin-1",
        version_number=1,
        is_active_version=1,
        version_note="",
        is_shared=0,
        sharing_scope="private",
        is_approved=0,
        author_name="TS. A",
        error_message=None,
        similar_meta_json=None,
        ocr_meta_json=None,
        created_at=datetime(2026, 12, 20, 10, 0, 0),
    )
    defaults.update(kw)
    return types.SimpleNamespace(**defaults)


class TestDotC45BackendLineageAndMultiDoc(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmpdir = tempfile.TemporaryDirectory()
        cls.tmp = Path(cls._tmpdir.name)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmpdir.cleanup()

    def test_01_cache_upload_progress_preserves_status_detail(self) -> None:
        with _service_ctx(DOC_SVC_DIR):
            from src.cache import RedisCacheClient
            c = RedisCacheClient()
            c.is_connected = False
            c.client = None
            c.set_upload_progress(
                "doc-live-1", progress=45, status="extracting", stage="OCR trang 9/20",
                status_detail="Đang nhận dạng công thức toán", run_id="run-9",
            )
            got = c.get_upload_progress("doc-live-1")
            self.assertIsNotNone(got)
            self.assertEqual(got["progress"], 45)
            self.assertEqual(got["stage"], "OCR trang 9/20")
            self.assertEqual(got["status_detail"], "Đang nhận dạng công thức toán")

    def test_02_group_documents_by_lineage_counts_and_pending_versions(self) -> None:
        with _service_ctx(DOC_SVC_DIR):
            from src.routers import lineage_helpers as lh
            v1 = _make_doc_ns(id="d-v1", version_number=1, is_active_version=0, status="ready", is_shared=0, sharing_scope="private")
            v2 = _make_doc_ns(id="d-v2", version_number=2, is_active_version=1, status="ready", is_shared=1, sharing_scope="department")
            v3 = _make_doc_ns(id="d-v3", version_number=3, is_active_version=0, status="extracting", progress=30, is_shared=0, sharing_scope="private")
            v4 = _make_doc_ns(id="d-v4", version_number=4, is_active_version=0, status="awaiting_lineage_confirm", progress=10, is_shared=0, sharing_scope="private")

            def ser(d):
                return {"id": d.id, "name": d.name, "status": d.status, "versionNumber": d.version_number, "isShared": bool(d.is_shared)}

            def live_meta(d):
                if d.id == "d-v3":
                    return {"progress": 68, "stage": "Trích xuất chương 3", "statusDetail": "Trang 12/20"}
                return {"progress": d.progress, "stage": "", "statusDetail": ""}

            grouped = lh.group_documents_by_lineage([v1, v2, v3, v4], ser, lambda _x: None, get_live_meta_fn=live_meta)
            self.assertEqual(len(grouped), 1)
            card = grouped[0]
            self.assertEqual(card["id"], "d-v2")
            self.assertEqual(card["readyVersionCount"], 2)
            self.assertEqual(card["sharedVersionCount"], 1)
            self.assertEqual(len(card["pendingVersions"]), 2)
            self.assertEqual(card["pendingVersion"]["id"], "d-v4")
            v3_entry = next(p for p in card["pendingVersions"] if p["id"] == "d-v3")
            self.assertEqual(v3_entry["progress"], 68)
            self.assertEqual(v3_entry["stage"], "Trích xuất chương 3")

    def test_03_share_email_includes_version_tag(self) -> None:
        with _service_ctx(DOC_SVC_DIR):
            from src.share_email_helper import _build_share_email_message
            msg = _build_share_email_message(
                recipient_email="peer@example.edu.vn",
                smtp_from_name="QuizGen AI",
                smtp_user="noreply@example.edu.vn",
                app_url="https://app.example.edu.vn",
                doc_id="doc-v3",
                doc_name="KinhTeViMo.pdf",
                total_pages=120,
                chapters_count=6,
                file_size_label="5.2 MB",
                sender_name="TS. An",
                sender_email="an@example.edu.vn",
                is_shared=True,
                version_number=3,
            )
            self.assertIn("(v3)", msg["Subject"])
            self.assertIn("v3", msg.as_string())

    def test_04_share_apply_scope_version_and_lineage(self) -> None:
        with _service_ctx(DOC_SVC_DIR):
            from sqlalchemy import create_engine
            from sqlalchemy.orm import sessionmaker
            from sqlalchemy.pool import StaticPool
            from src import main as doc_main
            from src.models import Base, DocumentDB

            engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
            Base.metadata.create_all(engine)
            db = sessionmaker(bind=engine)()
            db.add(DocumentDB(id="s-v1", user_id="u-own", name="Book.pdf", file_path="/tmp/s-v1.pdf", file_size="1.0 MB", status="ready", total_pages=20, chapters_count=4, lineage_id="lin-s", version_number=1, is_active_version=0, is_shared=0, sharing_scope="private"))
            db.add(DocumentDB(id="s-v2", user_id="u-own", name="Book.pdf", file_path="/tmp/s-v2.pdf", file_size="1.2 MB", status="ready", total_pages=24, chapters_count=5, lineage_id="lin-s", version_number=2, is_active_version=1, is_shared=0, sharing_scope="private"))
            db.add(DocumentDB(id="s-v3", user_id="u-own", name="Book.pdf", file_path="/tmp/s-v3.pdf", file_size="1.3 MB", status="extracting", total_pages=0, chapters_count=0, lineage_id="lin-s", version_number=3, is_active_version=0, is_shared=0, sharing_scope="private"))
            db.commit()

            res_ver = doc_main.toggle_document_share(
                "s-v2",
                doc_main.DocumentShareRequest(is_shared=True, sharing_scope="department", apply_scope="version"),
                current_user_info={"id": "u-own", "role": "lecturer", "email": "own@test.edu"},
                db=db,
            )
            self.assertEqual(res_ver["applyScope"], "version")
            self.assertTrue(db.query(DocumentDB).filter_by(id="s-v2").first().is_shared)
            self.assertFalse(db.query(DocumentDB).filter_by(id="s-v1").first().is_shared)

            res_lin = doc_main.toggle_document_share(
                "s-v2",
                doc_main.DocumentShareRequest(is_shared=True, sharing_scope="department", apply_scope="lineage"),
                current_user_info={"id": "u-own", "role": "lecturer", "email": "own@test.edu"},
                db=db,
            )
            self.assertEqual(res_lin["updatedCount"], 2)
            self.assertTrue(db.query(DocumentDB).filter_by(id="s-v1").first().is_shared)
            self.assertTrue(db.query(DocumentDB).filter_by(id="s-v2").first().is_shared)
            self.assertFalse(db.query(DocumentDB).filter_by(id="s-v3").first().is_shared)

            doc_main.toggle_document_share(
                "s-v2",
                doc_main.DocumentShareRequest(is_shared=False, apply_scope="lineage"),
                current_user_info={"id": "u-own", "role": "lecturer", "email": "own@test.edu"},
                db=db,
            )
            for sid in ("s-v1", "s-v2", "s-v3"):
                row = db.query(DocumentDB).filter_by(id=sid).first()
                self.assertEqual(int(row.is_shared or 0), 0)
                self.assertEqual(row.sharing_scope, "private")
            db.close()

    def test_05_read_permission_blocks_non_owner_inconsistent_or_unready(self) -> None:
        with _service_ctx(DOC_SVC_DIR):
            from fastapi import HTTPException
            from src import main as doc_main

            bad_doc = _make_doc_ns(id="d-bad", user_id="u-a", is_shared=0, sharing_scope="department", status="ready")
            with self.assertRaises(HTTPException) as ctx:
                doc_main._assert_doc_read_permission(bad_doc, {"id": "u-b", "role": "lecturer"})
            self.assertEqual(ctx.exception.status_code, 403)

            unready = _make_doc_ns(id="d-unr", user_id="u-a", is_shared=1, sharing_scope="department", status="extracting")
            with self.assertRaises(HTTPException) as ctx2:
                doc_main._assert_doc_read_permission(unready, {"id": "u-b", "role": "lecturer"})
            self.assertEqual(ctx2.exception.status_code, 403)

            good = _make_doc_ns(id="d-ok", user_id="u-a", is_shared=1, sharing_scope="department", status="ready")
            doc_main._assert_doc_read_permission(good, {"id": "u-b", "role": "lecturer"})

    def test_06_list_document_versions_privacy_and_owner_live_progress(self) -> None:
        with _service_ctx(DOC_SVC_DIR):
            from fastapi import HTTPException
            from sqlalchemy import create_engine
            from sqlalchemy.orm import sessionmaker
            from sqlalchemy.pool import StaticPool
            from src.models import Base, DocumentDB
            from src.routers import lineage as lineage_router

            engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
            Base.metadata.create_all(engine)
            db = sessionmaker(bind=engine)()
            db.add(DocumentDB(id="lv-1", user_id="u-own", name="Sach.pdf", file_path="/tmp/lv-1.pdf", file_size="1.0 MB", status="ready", total_pages=10, lineage_id="lin-lv", version_number=1, is_active_version=0, is_shared=0, sharing_scope="private"))
            db.add(DocumentDB(id="lv-2", user_id="u-own", name="Sach.pdf", file_path="/tmp/lv-2.pdf", file_size="1.1 MB", status="ready", total_pages=12, lineage_id="lin-lv", version_number=2, is_active_version=1, is_shared=1, sharing_scope="department"))
            db.add(DocumentDB(id="lv-3", user_id="u-own", name="Sach.pdf", file_path="/tmp/lv-3.pdf", file_size="1.2 MB", status="extracting", progress=10, active_run_id="r3", lineage_id="lin-lv", version_number=3, is_active_version=0, is_shared=0, sharing_scope="private"))
            db.add(DocumentDB(id="lv-4", user_id="u-own", name="Sach.pdf", file_path="/tmp/lv-4.pdf", file_size="1.3 MB", status="awaiting_lineage_confirm", lineage_id="lin-lv", version_number=4, is_active_version=0, is_shared=0, sharing_scope="private"))
            db.add(DocumentDB(id="lv-5", user_id="u-own", name="Sach.pdf", file_path="/tmp/lv-5.pdf", file_size="1.4 MB", status="quarantined", lineage_id="lin-lv", version_number=5, is_active_version=0, is_shared=0, sharing_scope="private"))
            db.commit()

            lineage_router.cache.is_connected = False
            lineage_router.cache.client = None
            lineage_router.cache.set_upload_progress("lv-3", progress=77, status="extracting", stage="Nhúng vector", status_detail="7/10 chunk", run_id="r3")

            out_other = lineage_router.list_document_versions("lv-2", {"id": "u-other", "role": "lecturer"}, db=db)
            self.assertEqual([v["id"] for v in out_other["versions"]], ["lv-2"])
            self.assertFalse(out_other["canSetDefault"])

            with self.assertRaises(HTTPException) as exc:
                lineage_router.list_document_versions("lv-1", {"id": "u-other", "role": "lecturer"}, db=db)
            self.assertEqual(exc.exception.status_code, 403)

            out_own = lineage_router.list_document_versions("lv-2", {"id": "u-own", "role": "lecturer"}, db=db)
            self.assertEqual([v["id"] for v in out_own["versions"]], ["lv-1", "lv-2", "lv-3", "lv-4"])
            self.assertTrue(out_own["canSetDefault"])
            v3_item = next(v for v in out_own["versions"] if v["id"] == "lv-3")
            self.assertEqual(v3_item["progress"], 77)
            self.assertEqual(v3_item["stage"], "Nhúng vector")
            db.close()

    def test_07_precheck_quota_allows_new_version_blocks_new_book(self) -> None:
        with _service_ctx(DOC_SVC_DIR):
            from fastapi import HTTPException
            from sqlalchemy import create_engine
            from sqlalchemy.orm import sessionmaker
            from sqlalchemy.pool import StaticPool
            from src import main as doc_main
            from src.models import Base, DocumentDB

            engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
            Base.metadata.create_all(engine)
            SessionT = sessionmaker(bind=engine)
            db = SessionT()
            for i in range(3):
                db.add(DocumentDB(id=f"q-doc-{i}", user_id="u-free", name=f"Book{i}.pdf", file_path=f"/tmp/q-doc-{i}.pdf", file_size="1.0 MB", status="ready", lineage_id=f"q-lin-{i}", version_number=1))
            db.commit()
            db.close()

            with patch.object(doc_main, "SessionLocal", SessionT), \
                 patch.object(doc_main, "get_user_plan_tier", return_value="free"), \
                 patch.object(doc_main, "check_upload_allowed", return_value="lecturer"), \
                 patch.object(doc_main, "get_tier_policy", return_value={"max_docs": 3, "max_mb": 15}), \
                 patch.object(doc_main, "get_moderation_policy", return_value={"max_quarantined_files": 10, "max_pdf_pages": 2000, "pending_ocr_confirm_limit": 3}), \
                 patch.object(doc_main, "_lazy_cleanup_stale_ocr_waits"):
                with self.assertRaises(HTTPException) as ctx:
                    doc_main._precheck_upload_sync("u-free", "lecturer", "free@test.edu", None)
                self.assertEqual(ctx.exception.status_code, 402)

                res = doc_main._precheck_upload_sync("u-free", "lecturer", "free@test.edu", "q-doc-0")
                self.assertEqual(res["plan_tier"], "free")

                with self.assertRaises(HTTPException) as ctx2:
                    doc_main._precheck_upload_sync("u-free", "lecturer", "free@test.edu", "nonexistent-foreign")
                self.assertEqual(ctx2.exception.status_code, 402)

    def test_08_forum_create_and_update_preserve_lineage_fields(self) -> None:
        with _service_ctx(DOC_SVC_DIR):
            from src.routers import forum as forum_router

            req = forum_router.ForumPostCreateRequest(
                title="Chia sẻ sách v2",
                content="Nội dung học thuật",
                documentId="doc-v2",
                lineageId="lin-abc",
                versionNumber=2,
                attachmentFileName="Book.pdf",
                attachmentDownloadUrl="/api/v1/documents/documents/doc-v2/download",
            )
            store = []
            with patch.object(forum_router, "load_server_forum_posts", side_effect=lambda: list(store)), \
                 patch.object(forum_router, "save_server_forum_posts", side_effect=lambda ps: (store.clear(), store.extend(ps))), \
                 patch.object(forum_router, "_broadcast_forum_event"):
                res = asyncio.run(forum_router.create_forum_post(req, user_info={"id": "u-1", "email": "u1@test.edu", "role": "lecturer"}))
            post = res["post"]
            self.assertEqual(post["documentId"], "doc-v2")
            self.assertEqual(post["lineageId"], "lin-abc")
            self.assertEqual(post["versionNumber"], 2)

    def test_09_admin_unapprove_resets_sharing_scope_private(self) -> None:
        with _service_ctx(ADMIN_SVC_DIR):
            from src.routers import power_controls as pc
            db_file = self.tmp / "admin_doc.db"
            conn = sqlite3.connect(str(db_file))
            conn.execute(
                "CREATE TABLE documents (id TEXT PRIMARY KEY, user_id TEXT, name TEXT, total_pages INT, status TEXT, "
                "is_shared INT, sharing_scope TEXT, is_approved INT, approved_by TEXT, lineage_id TEXT, version_number INT, "
                "is_active_version INT, created_at TEXT)"
            )
            conn.execute("CREATE TABLE document_chunks (document_id TEXT)")
            conn.execute("CREATE TABLE document_chapters (document_id TEXT)")
            conn.execute("INSERT INTO documents VALUES ('adm-1','u-1','Sach.pdf',10,'ready',1,'department',1,'admin','lin-a',1,1,'2026-12-01')")
            conn.commit()
            conn.close()

            def _open_conn(*_args, **_kwargs):
                c = sqlite3.connect(str(db_file))
                c.row_factory = sqlite3.Row
                return c

            with patch.object(pc, "open_db_connection", side_effect=_open_conn):
                pc.moderate_document("adm-1", pc.ModerationActionRequest(action="unapprove", actor_email="admin@test.edu"), db=MagicMock())

            check = sqlite3.connect(str(db_file))
            check.row_factory = sqlite3.Row
            row = check.execute("SELECT is_approved, is_shared, sharing_scope FROM documents WHERE id='adm-1'").fetchone()
            check.close()
            self.assertEqual(row["is_approved"], 0)
            self.assertEqual(row["is_shared"], 0)
            self.assertEqual(row["sharing_scope"], "private")

    def test_10_admin_fallback_delete_promotes_healthy_sibling(self) -> None:
        with _service_ctx(ADMIN_SVC_DIR):
            from src.routers import power_controls as pc
            db_file = self.tmp / "admin_del.db"
            conn = sqlite3.connect(str(db_file))
            conn.execute(
                "CREATE TABLE documents (id TEXT PRIMARY KEY, user_id TEXT, name TEXT, total_pages INT, status TEXT, "
                "is_shared INT, sharing_scope TEXT, is_approved INT, approved_by TEXT, lineage_id TEXT, version_number INT, "
                "is_active_version INT, created_at TEXT)"
            )
            conn.execute("CREATE TABLE document_chunks (document_id TEXT)")
            conn.execute("CREATE TABLE document_chapters (document_id TEXT)")
            conn.execute("INSERT INTO documents VALUES ('d-1','u-1','Sach.pdf',10,'ready',0,'private',0,'','lin-d',1,0,'2026-12-01')")
            conn.execute("INSERT INTO documents VALUES ('d-2','u-1','Sach.pdf',12,'ready',0,'private',0,'','lin-d',2,1,'2026-12-02')")
            conn.commit()
            conn.close()

            def _open_conn(*_args, **_kwargs):
                c = sqlite3.connect(str(db_file))
                c.row_factory = sqlite3.Row
                return c

            with patch.object(pc, "open_db_connection", side_effect=_open_conn), \
                 patch("httpx.Client.delete", side_effect=RuntimeError("offline")):
                pc.moderate_document("d-2", pc.ModerationActionRequest(action="delete", actor_email="admin@test.edu"), db=MagicMock())

            check = sqlite3.connect(str(db_file))
            check.row_factory = sqlite3.Row
            rem = check.execute("SELECT id, is_active_version FROM documents").fetchall()
            check.close()
            self.assertEqual(len(rem), 1)
            self.assertEqual(rem[0]["id"], "d-1")
            self.assertEqual(rem[0]["is_active_version"], 1)

    def test_11_admin_moderation_overview_filters_and_version_cols(self) -> None:
        with _service_ctx(ADMIN_SVC_DIR):
            from src.routers import power_controls as pc
            c = sqlite3.connect(":memory:")
            c.row_factory = sqlite3.Row
            c.execute(
                "CREATE TABLE documents (id TEXT PRIMARY KEY, user_id TEXT, name TEXT, total_pages INT, status TEXT, "
                "is_shared INT, sharing_scope TEXT, is_approved INT, lineage_id TEXT, version_number INT, "
                "is_active_version INT, created_at TEXT)"
            )
            c.execute("INSERT INTO documents VALUES ('o-1','u-1','Ready.pdf',10,'ready',1,'department',1,'lin-o',2,1,'2026-12-02')")
            c.execute("INSERT INTO documents VALUES ('o-2','u-1','Dup.pdf',10,'awaiting_lineage_confirm',0,'private',0,'lin-o',3,0,'2026-12-03')")
            with patch.object(pc, "get_doc_connection", return_value=c):
                ov = pc.get_moderation_overview()
            self.assertEqual([d["id"] for d in ov["documents"]], ["o-1"])
            self.assertEqual(ov["documents"][0]["version_number"], 2)
            self.assertEqual(ov["documents"][0]["lineage_id"], "lin-o")
            c.close()

    def test_12_generator_multidoc_provenance_and_image_isolation(self) -> None:
        with _service_ctx(AI_SVC_DIR):
            from src.generator import QuestionGenerator
            gen = QuestionGenerator.__new__(QuestionGenerator)
            chunks = [
                {"id": "c-a1", "document_id": "book-a-v2", "textbook_name": "Sach A.pdf", "page_number": 5, "chapter": "Chương A", "text": "Nội dung sách A trang 5"},
                {"id": "c-b1", "document_id": "book-b-v1", "textbook_name": "Sach B.pdf", "page_number": 5, "chapter": "Chương B", "text": "Nội dung sách B trang 5"},
            ]
            chunk_doc_map = {
                "c-a1": {"documentId": "book-a-v2", "textbookName": "Sach A.pdf", "versionNumber": 2},
                "c-b1": {"documentId": "book-b-v1", "textbookName": "Sach B.pdf", "versionNumber": 1},
            }
            images_meta = [
                {"url": "/api/v1/documents/images/book_a_p5.png", "page_number": 5, "document_id": "book-a-v2", "caption": "Hình A trang 5"},
            ]
            raw_qs = [
                {
                    "question": "Dựa vào hình sách A trang 5?",
                    "source_chunk_id": "c-a1",
                    "page_number": 5,
                    "has_image": True,
                    "image_url": "/api/v1/documents/images/book_a_p5.png",
                    "options": [{"id": "A", "text": "1"}, {"id": "B", "text": "2"}, {"id": "C", "text": "3"}, {"id": "D", "text": "4"}],
                    "correct_answer_id": "A",
                },
                {
                    "question": "Câu hỏi sách B trang 5 (không được gán ảnh sách A!)?",
                    "source_chunk_id": "c-b1",
                    "page_number": 5,
                    "has_image": True,
                    "image_url": "/api/v1/documents/images/book_a_p5.png",
                    "options": [{"id": "A", "text": "x"}, {"id": "B", "text": "y"}, {"id": "C", "text": "z"}, {"id": "D", "text": "w"}],
                    "correct_answer_id": "B",
                },
            ]
            norm = gen._normalize_questions(
                raw_list=raw_qs,
                chunks=chunks,
                document_id="book-a-v2",
                chapter_name="Chương A",
                textbook_name="Sach A.pdf",
                images_meta=images_meta,
                chunk_doc_map=chunk_doc_map,
            )
            self.assertEqual(norm[0]["documentId"], "book-a-v2")
            self.assertEqual(norm[0]["textbookName"], "Sach A.pdf")
            self.assertEqual(norm[1]["documentId"], "book-b-v1")
            self.assertEqual(norm[1]["textbookName"], "Sach B.pdf")
            self.assertEqual(norm[1]["chapter"], "Chương B")
            self.assertTrue(norm[0]["hasImage"])
            self.assertFalse(norm[1]["hasImage"])
            self.assertIsNone(norm[1]["imageUrl"])

    def test_13_exam_generate_prefers_active_version(self) -> None:
        with _service_ctx(AI_SVC_DIR):
            from src.quanta_v3.executors import exam_exec
            fake_docs = [
                {"id": "bk-v1", "name": "Kinh Te.pdf", "isActiveVersion": False, "versionNumber": 1},
                {"id": "bk-v2", "name": "Kinh Te.pdf", "isActiveVersion": True, "versionNumber": 2},
            ]
            with patch.object(exam_exec, "_fetch_accessible_docs_http", new=AsyncMock(return_value=fake_docs)):
                res = asyncio.run(exam_exec._verify_accessible_book_async("", "Kinh Te", "u-1", "u1@test.edu", {}))
            self.assertTrue(res["ok"])
            self.assertEqual(res["bookId"], "bk-v2")

    def test_14_quanta_doc_manage_forwards_apply_scope_version(self) -> None:
        with _service_ctx(AI_SVC_DIR):
            from src.quanta_v3.executors import docs_exec
            captured = {}

            async def _fake_http(method, url, headers=None, json_body=None, timeout=5.0):
                captured["method"] = method
                captured["url"] = url
                captured["body"] = json_body
                return {"ok": True, "data": {"document": {"id": "d-v2", "name": "Sach.pdf"}}}

            with patch.object(docs_exec, "http_get_json", new=AsyncMock(return_value={"id": "d-v2", "name": "Sach.pdf", "userId": "u-1"})), \
                 patch.object(docs_exec, "http_json_with_status", side_effect=_fake_http):
                res = asyncio.run(docs_exec.exec_doc_manage(
                    {"action": "toggle_share", "documentId": "d-v2", "is_shared": False, "applyScope": "version"},
                    {"userId": "u-1", "userEmail": "u1@test.edu", "userRole": "lecturer"},
                    "ẩn riêng bản v2",
                ))
            self.assertTrue(res["ok"])
            self.assertEqual(captured["body"]["apply_scope"], "version")
            self.assertFalse(captured["body"]["is_shared"])

    def test_15_copilot_memory_norm_ws_strips_fe_confirm_badge(self) -> None:
        with _service_ctx(AI_SVC_DIR):
            from src.copilot_memory import _norm_ws
            server_txt = "Đã gửi ảnh cho Tân."
            fe_txt = "Đã gửi ảnh cho Tân.\n\n> **✓ Đã xác nhận hoàn tất trên giao diện thực tế**"
            self.assertEqual(_norm_ws(fe_txt), _norm_ws(server_txt))

    def test_16_load_authoritative_history_preserves_attachments_with_fe_badge(self) -> None:
        with _service_ctx(AI_SVC_DIR):
            from src.copilot_memory import load_authoritative_recent_history
            att_list = [{"id": "a1", "name": "robot.png", "mimeType": "image/png", "url": "/api/v1/ai/chat/uploads/robot.png"}]
            r1 = MagicMock(role="user", content="gửi ảnh cho tân", attachments=att_list, actions=[], created_at=datetime(2026, 12, 26, 12, 44))
            r2 = MagicMock(role="assistant", content="Đã gửi ảnh cho Tân.", attachments=[], actions=[{"type": "virtual_hands"}], created_at=datetime(2026, 12, 26, 12, 44, 1))
            fake_db = MagicMock()
            fake_db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = [r2, r1]
            fb = [
                {"role": "user", "content": "gửi ảnh cho tân"},
                {"role": "assistant", "content": "Đã gửi ảnh cho Tân.\n\n> **✓ Đã xác nhận hoàn tất trên giao diện thực tế**"},
            ]
            hist = load_authoritative_recent_history(fake_db, "u-1", fb, limit=12)
            self.assertEqual(hist[0].get("attachments"), att_list)

    def test_17_load_recent_chat_attachments_from_db(self) -> None:
        with _service_ctx(AI_SVC_DIR):
            from src import main as ai_main
            att_list = [{"id": "a2", "name": "robot.png", "mimeType": "image/png", "url": "/api/v1/ai/chat/uploads/robot2.png"}]
            row = MagicMock(attachments=att_list)
            fake_db = MagicMock()
            fake_db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = [row]
            found = ai_main.load_recent_chat_attachments(fake_db, "u-1")
            self.assertEqual(found, att_list)

    def test_18_media_grounding_replaces_or_blocks_hallucinated_url(self) -> None:
        with _service_ctx(AI_SVC_DIR):
            from src.quanta_v3.executors import media_grounding as mg
            unsplash = "https://images.unsplash.com/photo-1618005182384-a83a8bd57fbe"
            url, err = mg.validate_or_ground_media_url(unsplash, {}, "đăng tấm ảnh robot")
            self.assertIsNone(url)
            self.assertEqual(err, "MISSING_MEDIA_ATTACHMENT")

            real_url = "/api/v1/ai/chat/uploads/real_robot.png"
            ctx = {"_chatAttachments": [{"name": "robot.png", "mimeType": "image/png", "url": real_url}]}
            url2, err2 = mg.validate_or_ground_media_url(unsplash, ctx, "đăng tấm ảnh robot")
            self.assertIsNone(err2)
            self.assertEqual(url2, real_url)

            url3, err3 = mg.validate_or_ground_media_url(unsplash, {}, f"đăng ảnh {unsplash}")
            self.assertIsNone(err3)
            self.assertEqual(url3, unsplash)

    def test_19_forum_manage_post_blocks_missing_media_and_unsplash(self) -> None:
        with _service_ctx(AI_SVC_DIR):
            from src.quanta_v3.executors import social_exec
            res_missing = asyncio.run(social_exec.exec_forum_manage_post(
                {"operation": "create", "title": "Ảnh robot", "content": "Đăng tấm ảnh robot"},
                {"userId": "u-1", "userEmail": "u1@test.edu", "userRole": "lecturer"},
                "đăng tấm ảnh anh mới gửi á",
            ))
            self.assertFalse(res_missing["ok"])
            self.assertEqual(res_missing["error"], "MISSING_MEDIA_ATTACHMENT")

            res_fake_url = asyncio.run(social_exec.exec_forum_manage_post(
                {
                    "operation": "create",
                    "title": "Ảnh robot",
                    "content": "Mô tả",
                    "imageUrl": "https://images.unsplash.com/photo-1618005182384-a83a8bd57fbe",
                },
                {"userId": "u-1", "userEmail": "u1@test.edu", "userRole": "lecturer"},
                "đăng lên diễn đàn",
            ))
            self.assertFalse(res_fake_url["ok"])
            self.assertEqual(res_fake_url["error"], "MISSING_MEDIA_ATTACHMENT")

    def test_20_missing_media_attachment_in_error_catalog(self) -> None:
        with _service_ctx(AI_SVC_DIR):
            from src.quanta_v3.error_catalog import INTERNAL_ERR_CODE_VI_MAP
            self.assertIn("MISSING_MEDIA_ATTACHMENT", INTERNAL_ERR_CODE_VI_MAP)

    def test_21_record_user_feedback_revokes_up_vote(self) -> None:
        with _service_ctx(AI_SVC_DIR):
            from src import quanta_observatory as obs
            row = MagicMock(
                id="tr-up-1", user_id="u-1", user_feedback="up", feedback_reason="",
                verdict="PASS", fail_category="", auto_score=95, tool_errors=[],
                incident_triggered=False, frozen_in_gate=False, diagnosis_note="",
            )
            fake_db = MagicMock()
            fake_db.query.return_value.filter.return_value.first.return_value = row
            with patch.object(obs, "ensure_observatory_schema"), \
                 patch.object(obs, "_revoke_episode_by_trace_id") as mock_revoke:
                res = obs.record_user_feedback(fake_db, "u-1", "tr-up-1", "none")
            self.assertEqual(res["userFeedback"], "")
            self.assertEqual(row.user_feedback, "")
            mock_revoke.assert_called_once_with("tr-up-1")

    def test_22_record_user_feedback_revokes_down_vote_and_restores_verdict(self) -> None:
        with _service_ctx(AI_SVC_DIR):
            from src import quanta_observatory as obs
            row = MagicMock(
                id="tr-dn-1", user_id="u-1", user_feedback="down", feedback_reason="sai ý",
                verdict="FAIL", fail_category="user_rejected", auto_score=20, tool_errors=[],
                incident_triggered=False, frozen_in_gate=False,
                diagnosis_note="OK | User bấm 👎 (sai ý)",
            )
            fake_db = MagicMock()
            fake_db.query.return_value.filter.return_value.first.return_value = row
            with patch.object(obs, "ensure_observatory_schema"):
                res = obs.record_user_feedback(fake_db, "u-1", "tr-dn-1", "none")
            self.assertEqual(res["userFeedback"], "")
            self.assertEqual(row.verdict, "PASS")
            self.assertEqual(row.fail_category, "")
            self.assertNotIn("User bấm 👎", row.diagnosis_note)

    def test_23_forum_and_qgroup_block_and_ground_nested_attachment_urls(self) -> None:
        with _service_ctx(AI_SVC_DIR):
            from src.quanta_v3.executors import social_exec
            unsplash = "https://images.unsplash.com/photo-1618005182384-a83a8bd57fbe"
            real_url = "/api/v1/ai/chat/uploads/real_robot.png"
            ctx_real = {
                "userId": "u-1",
                "userEmail": "u1@test.edu",
                "userRole": "lecturer",
                "_chatAttachments": [{"id": "att-r", "name": "robot.png", "mimeType": "image/png", "url": real_url}],
            }
            ctx_empty = {"userId": "u-1", "userEmail": "u1@test.edu", "userRole": "lecturer"}

            # 1) Forum create blocks nested args.attachment.fileUrl Unsplash when ctx has no real image
            res_f_blk = asyncio.run(social_exec.exec_forum_manage_post(
                {
                    "operation": "create",
                    "title": "Ảnh robot",
                    "content": "Chia sẻ ảnh",
                    "attachment": {"id": "a1", "type": "image", "name": "fake.png", "fileUrl": unsplash},
                },
                ctx_empty,
                "đăng bài",
            ))
            self.assertFalse(res_f_blk["ok"])
            self.assertEqual(res_f_blk["error"], "MISSING_MEDIA_ATTACHMENT")

            # 2) Forum create grounds nested args.attachments[0].fileUrl to real ctx attachment
            forum_posted = {}

            async def _fake_forum_http(method, url, headers=None, json_body=None, timeout=5.0):
                forum_posted["method"] = method
                forum_posted["url"] = url
                forum_posted["body"] = json_body
                return {"ok": True, "data": {"post": {"id": "p-grounded", **(json_body or {})}}}

            with patch.object(social_exec, "http_json_with_status", side_effect=_fake_forum_http):
                res_f_ok = asyncio.run(social_exec.exec_forum_manage_post(
                    {
                        "operation": "create",
                        "title": "Ảnh robot thật",
                        "content": "Chia sẻ ảnh thật",
                        "attachments": [{"id": "a1", "type": "image", "name": "robot.png", "fileUrl": unsplash}],
                    },
                    ctx_real,
                    "đăng ảnh này lên diễn đàn",
                ))
            self.assertTrue(res_f_ok["ok"])
            self.assertEqual(forum_posted["body"].get("imageUrl"), real_url)
            self.assertNotIn("unsplash", str(forum_posted["body"]))

            # 3) Q-Group sendMessage blocks nested args.attachment.fileUrl Unsplash when ctx empty
            fake_groups = [
                {
                    "id": "qg-1",
                    "name": "Nhóm Test",
                    "type": "group",
                    "isDirect": False,
                    "members": ["u1@test.edu", "u2@test.edu"],
                    "ownerEmail": "u1@test.edu",
                }
            ]
            with patch.object(social_exec, "fetch_social_list", new=AsyncMock(return_value=fake_groups)), \
                 patch.object(social_exec, "resolve_verified_user_profile", return_value={"id": "u-1", "email": "u1@test.edu", "name": "GV U1"}):
                res_q_blk = asyncio.run(social_exec.exec_qgroup_send_message(
                    {
                        "targetId": "qg-1",
                        "message": "Xem ảnh",
                        "attachment": {"id": "a1", "type": "image", "name": "fake.png", "fileUrl": unsplash},
                    },
                    ctx_empty,
                    "gửi ảnh cho nhóm test",
                ))
            self.assertFalse(res_q_blk["ok"])
            self.assertEqual(res_q_blk["error"], "MISSING_MEDIA_ATTACHMENT")

            # 4) Q-Group sendMessage grounds nested args.attachments[0].fileUrl to real ctx attachment
            qg_posted = {}

            async def _fake_qg_http(method, url, headers=None, json_body=None, timeout=5.0):
                qg_posted["method"] = method
                qg_posted["url"] = url
                qg_posted["body"] = json_body
                return {"ok": True, "data": {"message": {"id": "m-grounded", **(json_body or {})}}}

            with patch.object(social_exec, "fetch_social_list", new=AsyncMock(return_value=fake_groups)), \
                 patch.object(social_exec, "resolve_verified_user_profile", return_value={"id": "u-1", "email": "u1@test.edu", "name": "GV U1"}), \
                 patch.object(social_exec, "http_json_with_status", side_effect=_fake_qg_http):
                res_q_ok = asyncio.run(social_exec.exec_qgroup_send_message(
                    {
                        "targetId": "qg-1",
                        "message": "Xem ảnh thật",
                        "attachments": [{"id": "a1", "type": "image", "name": "robot.png", "fileUrl": unsplash}],
                    },
                    ctx_real,
                    "gửi ảnh cho nhóm test",
                ))
            self.assertTrue(res_q_ok["ok"])
            self.assertEqual(qg_posted["body"]["attachment"]["fileUrl"], real_url)
            self.assertEqual(qg_posted["body"]["attachments"][0]["fileUrl"], real_url)
            self.assertNotIn("unsplash", str(qg_posted["body"]))


if __name__ == "__main__":
    unittest.main()
