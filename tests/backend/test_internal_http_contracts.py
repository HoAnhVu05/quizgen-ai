import importlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient


REPO_ROOT = Path(__file__).resolve().parents[2]
SERVICES_DIR = REPO_ROOT / "services"


def _has_pkg(mod_name: str) -> bool:
    try:
        mod = importlib.import_module(mod_name)
        top = sys.modules.get(mod_name.split(".")[0])
        return bool(getattr(mod, "__file__", None) and getattr(top, "__file__", None))
    except Exception:
        return False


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


class TestInternalHttpContracts(unittest.TestCase):
    def test_admin_internal_token_overrides_and_system_config(self):
        tmp_dir = Path(tempfile.mkdtemp())
        prev_env = {k: os.environ.get(k) for k in ("DATABASE_URL", "INTERNAL_GATEWAY_SECRET", "ENVIRONMENT")}
        pkg_name = "adm_http_test"
        try:
            db_path = Path(tmp_dir) / "admin.db"
            os.environ["DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
            os.environ["INTERNAL_GATEWAY_SECRET"] = "sec-admin-123"
            os.environ["ENVIRONMENT"] = "production"

            adm_main = _load_service_module(pkg_name, SERVICES_DIR / "admin-service", "main")
            adm_db = sys.modules[f"{pkg_name}.database"]
            adm_tok = sys.modules[f"{pkg_name}.routers.token_management"]
            adm_db.Base.metadata.create_all(bind=adm_db.engine)

            with mock.patch.object(adm_tok, "ADMIN_DB_PATH", str(db_path)):
                setup_conn = adm_tok._get_admin_sqlite()
                try:
                    setup_conn.execute(
                        "INSERT INTO user_token_overrides (user_id, custom_limit, bonus_tokens, reset_offset_tokens, note) "
                        "VALUES (?, ?, ?, ?, ?)",
                        ("usr-lec-001", 4500000, 250000, 1000, "test override"),
                    )
                    setup_conn.commit()
                finally:
                    setup_conn.close()

                client = TestClient(adm_main.app)
                # Public pre-login GET /system-config remains readable
                r_cfg = client.get("/system-config")
                self.assertEqual(r_cfg.status_code, 200)
                self.assertEqual(r_cfg.json()["status"], "success")

                # Missing or wrong gateway secret -> 403
                self.assertEqual(
                    client.get("/internal/tokens/overrides", params={"user_ids": "usr-lec-001"}).status_code,
                    403,
                )
                # External X-Forwarded-Host non-admin -> 403 even with gateway secret
                self.assertEqual(
                    client.get(
                        "/internal/tokens/overrides",
                        params={"user_ids": "usr-lec-001"},
                        headers={
                            "X-Internal-Gateway-Secret": "sec-admin-123",
                            "X-Forwarded-Host": "evil.example",
                            "X-User-Role": "lecturer",
                        },
                    ).status_code,
                    403,
                )
                # Valid internal call without admin role spoofing -> 200
                r_ok = client.get(
                    "/internal/tokens/overrides",
                    params={"user_ids": "lec-001,usr-lec-001"},
                    headers={"X-Internal-Gateway-Secret": "sec-admin-123"},
                )
                self.assertEqual(r_ok.status_code, 200)
                body = r_ok.json()
                self.assertTrue(body["found"])
                self.assertEqual(body["userId"], "usr-lec-001")
                self.assertEqual(body["customLimit"], 4500000)
                self.assertEqual(body["bonusTokens"], 250000)
                self.assertEqual(body["resetOffsetTokens"], 1000)

                r_miss = client.get(
                    "/internal/tokens/overrides",
                    params={"user_ids": "usr-missing"},
                    headers={"X-Internal-Gateway-Secret": "sec-admin-123"},
                )
                self.assertEqual(r_miss.status_code, 200)
                self.assertFalse(r_miss.json()["found"])
                client.close()
                adm_db.engine.dispose()
        finally:
            _cleanup_pkg(pkg_name)
            for k, v in prev_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
            shutil.rmtree(tmp_dir, ignore_errors=True)

    def test_auth_internal_resolve_directory_and_me_secret_guard(self):
        tmp_dir = Path(tempfile.mkdtemp())
        prev_env = {k: os.environ.get(k) for k in ("DATABASE_URL", "INTERNAL_GATEWAY_SECRET", "ENVIRONMENT")}
        pkg_name = "auth_http_test"
        try:
            db_path = Path(tmp_dir) / "auth.db"
            os.environ["DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
            os.environ["INTERNAL_GATEWAY_SECRET"] = "sec-auth-123"
            os.environ["ENVIRONMENT"] = "production"

            auth_main = _load_service_module(pkg_name, SERVICES_DIR / "auth-service", "main")
            auth_db = sys.modules[f"{pkg_name}.database"]
            auth_models = sys.modules[f"{pkg_name}.models"]
            auth_db.Base.metadata.create_all(bind=auth_db.engine)

            with auth_db.SessionLocal() as db:
                db.add(
                    auth_models.UserDB(
                        id="usr-lec-001",
                        email="gv1@uth.edu.vn",
                        password_hash="hashed",
                        full_name="Nguyễn Văn A",
                        academic_title="TS.",
                        university="UTH",
                        faculty="Khoa CNTT",
                        department="Bộ môn KTPM",
                        role="lecturer",
                        plan_tier="PRO_MONTH",
                    )
                )
                db.add(
                    auth_models.UserRoleProfileDB(
                        id="prof-lec-1",
                        user_id="usr-lec-001",
                        portal_scope="staff",
                        scoped_user_id="usr-lec-001__staff",
                        full_name="Nguyễn Văn A",
                        academic_title="TS.",
                        university="UTH",
                        faculty="Khoa CNTT",
                        department="Bộ môn KTPM",
                    )
                )
                db.commit()

            client = TestClient(auth_main.app)
            # GET /me rejects spoofed X-User-Email without valid gateway secret
            self.assertEqual(client.get("/me", headers={"X-User-Email": "gv1@uth.edu.vn"}).status_code, 401)
            r_me = client.get(
                "/me",
                headers={"X-User-Id": "usr-lec-001__staff", "X-Internal-Gateway-Secret": "sec-auth-123"},
            )
            self.assertEqual(r_me.status_code, 200)
            self.assertEqual(r_me.json()["email"], "gv1@uth.edu.vn")

            # /internal/users/resolve rejects bad secret
            self.assertEqual(client.get("/internal/users/resolve", params={"email": "gv1@uth.edu.vn"}).status_code, 403)
            r_res = client.get(
                "/internal/users/resolve",
                params={"user_id": "usr-lec-001__staff"},
                headers={"X-Internal-Gateway-Secret": "sec-auth-123"},
            )
            self.assertEqual(r_res.status_code, 200)
            u_data = r_res.json()
            self.assertTrue(u_data["exists"])
            self.assertEqual(u_data["user"]["faculty"], "Khoa CNTT")
            self.assertIn("usr-lec-001", u_data["user"]["owner_ids"])
            self.assertIn("gv1@uth.edu.vn", u_data["user"]["owner_ids"])

            # Unknown email does NOT create is_invited ghost user
            r_ghost = client.get(
                "/internal/users/resolve",
                params={"email": "unknown@uth.edu.vn"},
                headers={"X-Internal-Gateway-Secret": "sec-auth-123"},
            )
            self.assertEqual(r_ghost.status_code, 200)
            self.assertFalse(r_ghost.json()["exists"])
            self.assertIsNone(r_ghost.json()["user"])

            # /users/search requires authentication (Zero-Trust) and enforces exact email privacy lock for non-admin callers
            r_search_unauth = client.get("/users/search", params={"q": "gv1"})
            self.assertEqual(r_search_unauth.status_code, 401)

            gw_auth = {
                "X-Internal-Gateway-Secret": "sec-auth-123",
                "X-User-Email": "viewer@uth.edu.vn",
                "X-User-Role": "lecturer",
            }
            r_search_partial = client.get("/users/search", params={"q": "gv1"}, headers=gw_auth)
            self.assertEqual(r_search_partial.status_code, 200)
            self.assertEqual(r_search_partial.json(), [])

            r_search = client.get("/users/search", params={"q": "gv1@uth.edu.vn"}, headers=gw_auth)
            self.assertEqual(r_search.status_code, 200)
            self.assertEqual(r_search.json()[0]["faculty"], "Khoa CNTT")

            r_dir = client.get(
                "/internal/users/directory",
                headers={"X-Internal-Gateway-Secret": "sec-auth-123"},
            )
            self.assertEqual(r_dir.status_code, 200)
            self.assertEqual(r_dir.json()["users"][0]["faculty"], "Khoa CNTT")
            client.close()
            auth_db.engine.dispose()
        finally:
            _cleanup_pkg(pkg_name)
            for k, v in prev_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
            shutil.rmtree(tmp_dir, ignore_errors=True)

    def test_document_internal_chapters_batch_meta_and_search_topic(self):
        tmp_dir = Path(tempfile.mkdtemp())
        prev_env = {k: os.environ.get(k) for k in ("DATABASE_URL", "INTERNAL_GATEWAY_SECRET", "ENVIRONMENT")}
        pkg_name = "doc_http_test"
        injected_stubs = []
        try:
            if not _has_pkg("fitz"):
                m = types.ModuleType("fitz")
                sys.modules["fitz"] = m
                injected_stubs.append("fitz")
            if not _has_pkg("docx"):
                m = types.ModuleType("docx")
                m.Document = lambda *a, **k: None
                sys.modules["docx"] = m
                injected_stubs.append("docx")

            db_path = Path(tmp_dir) / "docs.db"
            os.environ["DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
            os.environ["INTERNAL_GATEWAY_SECRET"] = "sec-doc-123"
            os.environ["ENVIRONMENT"] = "production"

            doc_main = _load_service_module(pkg_name, SERVICES_DIR / "document-service", "main")
            doc_db = sys.modules[f"{pkg_name}.database"]
            doc_models = sys.modules[f"{pkg_name}.models"]
            doc_db.Base.metadata.create_all(bind=doc_db.engine)

            with doc_db.SessionLocal() as db:
                db.add_all([
                    doc_models.DocumentDB(
                        id="doc-1", user_id="usr-lec-001", name="Giải tích 1.pdf",
                        file_path="/app/data/1.pdf", file_size="1MB", total_pages=100,
                        chapters_count=1, status="ready", progress=100, is_shared=0,
                    ),
                    doc_models.DocumentDB(
                        id="doc-2", user_id="usr-other", name="Tài liệu mật.pdf",
                        file_path="/app/data/2.pdf", file_size="1MB", total_pages=50,
                        chapters_count=1, status="ready", progress=100, is_shared=0,
                    ),
                    doc_models.DocumentChapterDB(
                        id="ch-1", document_id="doc-1", chapter_index=1,
                        title="Chương 1: Đạo hàm và Tích phân", page_start=1, page_end=30,
                    ),
                    doc_models.DocumentChapterDB(
                        id="ch-2", document_id="doc-2", chapter_index=1,
                        title="Chương bí mật đạo hàm", page_start=1, page_end=20,
                    ),
                    doc_models.DocumentChunkDB(
                        id="chk-1", document_id="doc-1", page_number=5,
                        chapter="Chương 1: Đạo hàm và Tích phân", char_count=40,
                        text_snippet="Định nghĩa đạo hàm và tích phân Riemann cơ bản.",
                    ),
                    doc_models.DocumentChunkDB(
                        id="chk-2", document_id="doc-2", page_number=2,
                        chapter="Chương bí mật đạo hàm", char_count=30,
                        text_snippet="Nội dung đạo hàm riêng tư của người khác.",
                    ),
                ])
                db.commit()

            client = TestClient(doc_main.app)
            hdr = {
                "X-Internal-Gateway-Secret": "sec-doc-123",
                "X-User-Id": "usr-lec-001__staff",
                "X-User-Role": "lecturer",
            }
            r_ch = client.get("/documents/doc-1/chapters", headers=hdr)
            self.assertEqual(r_ch.status_code, 200)
            self.assertEqual(r_ch.json()["chapters"][0]["page_end"], 30)

            r_bm = client.post("/documents/internal/batch-meta", headers=hdr, json={"documentIds": ["doc-1", "doc-2"]})
            self.assertEqual(r_bm.status_code, 200)
            self.assertIn("doc-1", r_bm.json()["documents"])
            self.assertNotIn("doc-2", r_bm.json()["documents"])

            r_st = client.post(
                "/documents/internal/search-topic",
                headers=hdr,
                json={"query": "đạo hàm", "documentIds": ["doc-1", "doc-2"]},
            )
            self.assertEqual(r_st.status_code, 200)
            st_body = r_st.json()
            self.assertEqual(len(st_body["chapterMatches"]), 1)
            self.assertEqual(st_body["chapterMatches"][0]["documentId"], "doc-1")
            self.assertEqual(len(st_body["chunkMatches"]), 1)
            self.assertEqual(st_body["chunkHitCounts"].get("doc-1"), 1)
            client.close()
            doc_db.engine.dispose()
        finally:
            _cleanup_pkg(pkg_name)
            for m in injected_stubs:
                sys.modules.pop(m, None)
            for k, v in prev_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
            shutil.rmtree(tmp_dir, ignore_errors=True)

    def test_exam_internal_inspect_and_rbac(self):
        tmp_dir = Path(tempfile.mkdtemp())
        prev_env = {k: os.environ.get(k) for k in ("DATABASE_URL", "INTERNAL_GATEWAY_SECRET", "ENVIRONMENT")}
        pkg_name = "exam_http_test"
        injected_stubs = []
        try:
            if not _has_pkg("PIL"):
                img_mod = types.ModuleType("PIL.Image")
                img_mod.Image = object
                pil_pkg = types.ModuleType("PIL")
                pil_pkg.__path__ = []
                pil_pkg.Image = img_mod
                sys.modules["PIL.Image"] = img_mod
                sys.modules["PIL"] = pil_pkg
                injected_stubs.extend(["PIL.Image", "PIL"])
            if not _has_pkg("fpdf"):
                m = types.ModuleType("fpdf")
                m.FPDF = type("FPDF", (), {})
                sys.modules["fpdf"] = m
                injected_stubs.append("fpdf")
            if not _has_pkg("docx"):
                shared_mod = types.ModuleType("docx.shared")
                shared_mod.Inches = shared_mod.Pt = shared_mod.RGBColor = lambda *a: a
                enum_text = types.ModuleType("docx.enum.text")
                enum_text.WD_ALIGN_PARAGRAPH = types.SimpleNamespace(CENTER=1, LEFT=0, RIGHT=2)
                enum_text.WD_TAB_ALIGNMENT = types.SimpleNamespace(LEFT=0, CENTER=1, RIGHT=2)
                enum_text.WD_TAB_LEADER = types.SimpleNamespace(SPACES=0, DOTS=1, DASHES=2, LINES=3)
                enum_tbl = types.ModuleType("docx.enum.table")
                enum_tbl.WD_TABLE_ALIGNMENT = types.SimpleNamespace(CENTER=1, LEFT=0, RIGHT=2)
                enum_mod = types.ModuleType("docx.enum")
                enum_mod.__path__ = []
                enum_mod.text = enum_text
                enum_mod.table = enum_tbl
                oxml_ns = types.ModuleType("docx.oxml.ns")
                oxml_ns.qn = lambda x: x
                oxml_ns.nsdecls = lambda *a: ""
                oxml_mod = types.ModuleType("docx.oxml")
                oxml_mod.__path__ = []
                oxml_mod.OxmlElement = oxml_mod.parse_xml = lambda *a, **k: None
                oxml_mod.ns = oxml_ns
                docx_pkg = types.ModuleType("docx")
                docx_pkg.__path__ = []
                docx_pkg.Document = lambda *a, **k: None
                docx_pkg.shared = shared_mod
                docx_pkg.enum = enum_mod
                docx_pkg.oxml = oxml_mod
                for n, mod in [
                    ("docx.shared", shared_mod), ("docx.enum.text", enum_text),
                    ("docx.enum.table", enum_tbl), ("docx.enum", enum_mod),
                    ("docx.oxml.ns", oxml_ns), ("docx.oxml", oxml_mod), ("docx", docx_pkg),
                ]:
                    sys.modules[n] = mod
                    injected_stubs.append(n)

            db_path = Path(tmp_dir) / "exam.db"
            os.environ["DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
            os.environ["INTERNAL_GATEWAY_SECRET"] = "sec-exam-123"
            os.environ["ENVIRONMENT"] = "production"

            exam_main = _load_service_module(pkg_name, SERVICES_DIR / "exam-service", "main")
            exam_db = sys.modules[f"{pkg_name}.database"]
            exam_models = sys.modules[f"{pkg_name}.models"]
            exam_db.Base.metadata.create_all(bind=exam_db.engine)

            with exam_db.SessionLocal() as db:
                db.add(
                    exam_models.ExamDB(
                        id="ex-1",
                        user_id="usr-lec-001",
                        title="Đề thi Giải tích giữa kỳ",
                        subject="Giải tích 1",
                        exam_codes=["101"],
                        selected_question_ids=["q-1"],
                        questions_snapshot=[{
                            "id": "q-1", "question": "Đạo hàm của x^2 là?",
                            "options": [{"id": "A", "label": "A", "text": "2x"}],
                            "correctAnswerId": "A", "explanation": "Quy tắc lũy thừa", "bloomLevel": "Nhận biết",
                        }],
                        format="docx",
                    )
                )
                db.add(
                    exam_models.ExamVariantDB(
                        id="var-1", exam_id="ex-1", exam_code="101",
                        question_sequence=["q-1"], answer_keys=[{"question": 1, "answer": "A"}],
                    )
                )
                db.add(
                    exam_models.UserWorkspaceSyncDB(
                        user_id="usr-lec-001",
                        questions_json=[{"id": "wq-1", "question": "Câu workspace"}],
                        exam_meta_json={"examTitle": "WS"},
                        updated_at_ms=1700000000000,
                    )
                )
                db.commit()

            client = TestClient(exam_main.app)
            lec_hdr = {"X-Internal-Gateway-Secret": "sec-exam-123", "X-User-Id": "usr-lec-001__staff", "X-User-Role": "lecturer"}
            stu_hdr = {"X-Internal-Gateway-Secret": "sec-exam-123", "X-User-Id": "usr-stu-001", "X-User-Role": "student"}
            other_hdr = {"X-Internal-Gateway-Secret": "sec-exam-123", "X-User-Id": "usr-other", "X-User-Role": "lecturer"}

            self.assertEqual(client.get("/exams/ex-1", headers=lec_hdr).status_code, 200)
            self.assertEqual(client.get("/exams/ex-1", headers=other_hdr).status_code, 403)
            self.assertEqual(client.get("/exams/ex-1", headers=stu_hdr).status_code, 403)

            self.assertEqual(client.get("/exams/internal/inspect", params={"keyword": "giai tich"}, headers=stu_hdr).status_code, 403)
            self.assertEqual(client.get("/exams/internal/inspect", params={"keyword": "giai tich"}, headers=other_hdr).status_code, 404)
            r_ins = client.get("/exams/internal/inspect", params={"keyword": "giai tich"}, headers=lec_hdr)
            self.assertEqual(r_ins.status_code, 200)
            ins_body = r_ins.json()
            self.assertEqual(ins_body["exam"]["id"], "ex-1")
            self.assertEqual(ins_body["questions"][0]["question_text"], "Đạo hàm của x^2 là?")
            self.assertEqual(ins_body["answerKeys"][0]["answer"], "A")

            r_ws = client.get("/exams/workspace/sync", headers=lec_hdr)
            self.assertEqual(r_ws.status_code, 200)
            self.assertEqual(r_ws.json()["source"], "workspace")
            self.assertEqual(len(r_ws.json()["questions"]), 1)
            client.close()
            exam_db.engine.dispose()
        finally:
            _cleanup_pkg(pkg_name)
            for m in injected_stubs:
                sys.modules.pop(m, None)
            for k, v in prev_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
            shutil.rmtree(tmp_dir, ignore_errors=True)

    def test_payment_subscription_token_limit_and_rag_quotas_user_ids(self):
        tmp_dir = Path(tempfile.mkdtemp())
        prev_env = {k: os.environ.get(k) for k in ("DATABASE_URL", "INTERNAL_GATEWAY_SECRET", "ENVIRONMENT", "CHROMA_PERSIST_DIR")}
        pay_pkg = "pay_http_test"
        rag_pkg = "rag_http_test"
        injected_stubs = []
        try:
            pay_db_path = Path(tmp_dir) / "payment.db"
            rag_db_path = Path(tmp_dir) / "rag.db"

            # 1. payment-service /subscription/my returns token_limit
            os.environ["DATABASE_URL"] = f"sqlite:///{pay_db_path.as_posix()}"
            os.environ["INTERNAL_GATEWAY_SECRET"] = "sec-pay-123"
            os.environ["ENVIRONMENT"] = "production"
            pay_main = _load_service_module(pay_pkg, SERVICES_DIR / "payment-service", "main")
            with mock.patch.object(pay_main, "PAYMENT_DB_PATH", str(pay_db_path)):
                pay_main.init_db()
                pclient = TestClient(pay_main.app)
                r_free = pclient.get(
                    "/subscription/my",
                    params={"user_id": "usr-free-1"},
                    headers={
                        "X-Internal-Gateway-Secret": "sec-pay-123",
                        "X-User-Id": "usr-free-1",
                        "X-Service-Caller": "ai-service",
                    },
                )
                self.assertEqual(r_free.status_code, 200)
                fb = r_free.json()
                self.assertEqual(fb["token_limit"], 200000)
                self.assertEqual(fb["quotas"]["token_limit"], 200000)
                self.assertEqual(fb["effective_token_limit"], 200000)
                pclient.close()
            sys.modules[f"{pay_pkg}.database"].engine.dispose()

            # 2. rag-service /quotas?user_ids=... sums across aliases
            if not _has_pkg("chromadb"):
                chroma_mod = types.ModuleType("chromadb")
                chroma_mod.__path__ = []

                class _StubCollection:
                    def count(self):
                        return 0

                    def get(self, *args, **kwargs):
                        return {"ids": [], "documents": [], "metadatas": []}

                    def query(self, *args, **kwargs):
                        return {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}

                    def upsert(self, *args, **kwargs):
                        return None

                    def delete(self, *args, **kwargs):
                        return None

                class _StubPersistentClient:
                    def __init__(self, *args, **kwargs):
                        pass

                    def get_or_create_collection(self, *args, **kwargs):
                        return _StubCollection()

                chroma_mod.PersistentClient = _StubPersistentClient
                chroma_utils = types.ModuleType("chromadb.utils")
                chroma_utils.__path__ = []
                chroma_ef = types.ModuleType("chromadb.utils.embedding_functions")
                chroma_ef.__path__ = []
                chroma_minilm = types.ModuleType("chromadb.utils.embedding_functions.onnx_mini_lm_l6_v2")
                chroma_minilm.ONNXMiniLM_L6_V2 = type("ONNXMiniLM_L6_V2", (), {})
                chroma_api = types.ModuleType("chromadb.api")
                chroma_api.__path__ = []
                chroma_api_types = types.ModuleType("chromadb.api.types")

                class _StubDefaultEmbeddingFunction:
                    def __call__(self, texts):
                        return [[0.0] * 8 for _ in texts]

                chroma_api_types.DefaultEmbeddingFunction = _StubDefaultEmbeddingFunction
                for _sub_name, _sub_mod in (
                    ("chromadb", chroma_mod),
                    ("chromadb.utils", chroma_utils),
                    ("chromadb.utils.embedding_functions", chroma_ef),
                    ("chromadb.utils.embedding_functions.onnx_mini_lm_l6_v2", chroma_minilm),
                    ("chromadb.api", chroma_api),
                    ("chromadb.api.types", chroma_api_types),
                ):
                    sys.modules[_sub_name] = _sub_mod
                    injected_stubs.append(_sub_name)
            for stub_name in ("onnxruntime", "sentence_transformers"):
                if not _has_pkg(stub_name):
                    sys.modules[stub_name] = types.ModuleType(stub_name)
                    injected_stubs.append(stub_name)
            os.environ["DATABASE_URL"] = f"sqlite:///{rag_db_path.as_posix()}"
            os.environ["INTERNAL_GATEWAY_SECRET"] = "sec-rag-123"
            os.environ["CHROMA_PERSIST_DIR"] = str(Path(tmp_dir) / "chroma")

            rag_main = _load_service_module(rag_pkg, SERVICES_DIR / "rag-service", "main")
            rag_db = sys.modules[f"{rag_pkg}.database"]
            rag_models = sys.modules[f"{rag_pkg}.models"]
            rag_db.Base.metadata.create_all(bind=rag_db.engine)
            with rag_db.SessionLocal() as db:
                db.add_all([
                    rag_models.UsageQuotaDB(id="uq-1", user_id="usr-lec-001", max_tokens=1000000, used_tokens=1200, total_embeddings_count=10),
                    rag_models.UsageQuotaDB(id="uq-2", user_id="lec-001", max_tokens=1000000, used_tokens=800, total_embeddings_count=5),
                ])
                db.commit()

            rclient = TestClient(rag_main.app)
            r_q = rclient.get(
                "/quotas",
                params={"user_ids": "usr-lec-001,lec-001"},
                headers={"X-Internal-Gateway-Secret": "sec-rag-123"},
            )
            self.assertEqual(r_q.status_code, 200)
            self.assertEqual(r_q.json()["usedTokens"], 2000)
            self.assertEqual(r_q.json()["totalChunks"], 15)
            rclient.close()
            rag_db.engine.dispose()
        finally:
            _cleanup_pkg(pay_pkg)
            _cleanup_pkg(rag_pkg)
            for m in injected_stubs:
                sys.modules.pop(m, None)
            for k, v in prev_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
            shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
