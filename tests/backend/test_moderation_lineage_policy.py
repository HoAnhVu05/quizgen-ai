# -*- coding: utf-8 -*-
"""
Unit tests cho các cải tiến kiểm duyệt, cấu hình Admin, Đời sách (Lineage),
và luồng Ticket mở khóa tài khoản bị khóa.
"""

import hashlib
import importlib
import json
import sqlite3
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch


def _has_real_pkg(mod_name: str, attr_name: str) -> bool:
    try:
        mod = importlib.import_module(mod_name)
        return bool(getattr(mod, "__file__", None) and hasattr(mod, attr_name))
    except Exception:
        return False

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

ROOT_DIR = Path(__file__).resolve().parents[2]
DOC_SVC = ROOT_DIR / "services" / "document-service"
ADMIN_SVC = ROOT_DIR / "services" / "admin-service"
SUPPORT_SVC = ROOT_DIR / "services" / "support-service"


class _DummyCache:
    def __init__(self):
        self.is_connected = False
        self.client = None
        self._memory_store = {}

    def _mem_set(self, key, value, ttl=0):
        import time
        exp = time.time() + ttl if ttl > 0 else 0
        self._memory_store[key] = (value, exp)

    def _mem_get(self, key):
        import time
        if key not in self._memory_store:
            return None
        v, exp = self._memory_store[key]
        if exp > 0 and time.time() > exp:
            del self._memory_store[key]
            return None
        return v

    def _mem_incr(self, key, ttl=60):
        val = self._mem_get(key)
        if val is None:
            self._mem_set(key, 1, ttl=ttl)
            return 1
        nxt = int(val) + 1
        exp = self._memory_store[key][1]
        self._memory_store[key] = (nxt, exp)
        return nxt


class _IsolatedServiceTestCase(unittest.TestCase):
    SVC_DIR: Path = DOC_SVC

    def setUp(self):
        self._prev_src = {k: v for k, v in sys.modules.items() if k == "src" or k.startswith("src.")}
        self._injected_stubs = []
        for k in list(self._prev_src.keys()):
            sys.modules.pop(k, None)

        class _DummyHTTPException(Exception):
            def __init__(self, status_code: int = 400, detail: str = ""):
                super().__init__(detail)
                self.status_code = status_code
                self.detail = detail

        class _DummyRouter:
            def _pass(self, *a, **kw):
                return lambda fn: fn

            get = post = put = delete = _pass

        for opt_pkg, stub_attrs in (
            ("pydantic", {"BaseModel": type("_BaseModel", (), {}), "Field": lambda *a, **k: None}),
            ("httpx", {"Client": object}),
            (
                "fastapi",
                {
                    "HTTPException": _DummyHTTPException,
                    "APIRouter": _DummyRouter,
                    "Depends": lambda x=None: x,
                    "Header": lambda *a, **kw: None,
                    "Query": lambda *a, **kw: None,
                    "Body": lambda *a, **kw: None,
                    "Request": object,
                    "status": type(
                        "status",
                        (),
                        {
                            "HTTP_400_BAD_REQUEST": 400,
                            "HTTP_403_FORBIDDEN": 403,
                            "HTTP_404_NOT_FOUND": 404,
                            "HTTP_429_TOO_MANY_REQUESTS": 429,
                        },
                    ),
                },
            ),
            ("fastapi.responses", {"FileResponse": object}),
        ):
            try:
                importlib.import_module(opt_pkg)
            except ImportError:
                stub = types.ModuleType(opt_pkg)
                for attr_k, attr_v in stub_attrs.items():
                    setattr(stub, attr_k, attr_v)
                sys.modules[opt_pkg] = stub
                self._injected_stubs.append(opt_pkg)

        sys.path.insert(0, str(self.SVC_DIR))

    def tearDown(self):
        if sys.path and sys.path[0] == str(self.SVC_DIR):
            sys.path.remove(str(self.SVC_DIR))
        for k in list(sys.modules.keys()):
            if k == "src" or k.startswith("src."):
                sys.modules.pop(k, None)
        for opt_pkg in getattr(self, "_injected_stubs", []):
            sys.modules.pop(opt_pkg, None)
        sys.modules.update(self._prev_src)


class TestBadWordsAndFingerprints(_IsolatedServiceTestCase):
    SVC_DIR = DOC_SVC

    def test_multilang_badwords_detection_and_academic_safety(self):
        bw = importlib.import_module("src.bad_words_multilang")
        # Positive detections across languages (VI, EN, RU, FR, DE, ZH, JA, KO)
        for sample in (
            "Tai lieu chinh thong nhung chen them dit me may va cho an cuc",
            "Explicit pornography and hardcore hentai sex video",
            "бклядь нахуй пидор",
            "putain de merde enculé",
            "fick dich hurensohn scheiße",
            "做爱 操你妈 色情网站",
            "エロ漫画 セックス まんこ",
            "씨발 개새끼 야동",
        ):
            hits = bw.scan_bad_words_hits(sample)
            self.assertGreaterEqual(hits["nsfw_hits"] + hits["profanity_hits"], 1, msg=f"Missed: {sample}")

        # Academic zero false positive guard (legacy math & foreign terms)
        safe_academic = (
            "Chuong 1 Giai tich: Ta co u du\nMe theo dinh ly cho De Morgan dung VCL (Vo Cung Lon) "
            "va trung tam CMM. Game theory va xac suat すぱちんこ trong kinh te."
        )
        safe_hits = bw.scan_bad_words_hits(safe_academic)
        self.assertEqual(safe_hits["nsfw_hits"], 0)
        self.assertEqual(safe_hits["profanity_hits"], 0)

    def test_simhash_shingle_complement_sha256(self):
        tf = importlib.import_module("src.text_fingerprint")
        base_doc = " ".join(f"Chuong {i % 10} Co so du lieu quan he va dai so quan he bai {i}" for i in range(90))
        minor_edit = base_doc + " Bo sung 1 cau ghi chu cuoi trang."
        other_doc = " ".join(f"Bai giang Triet hoc Mac Lenin kinh te chinh tri chuong {i % 5} muc {i}" for i in range(90))

        self.assertNotEqual(
            hashlib.sha256(base_doc.encode()).hexdigest(),
            hashlib.sha256(minor_edit.encode()).hexdigest(),
        )
        fp_base = tf.build_text_fingerprint(base_doc)
        fp_edit = tf.build_text_fingerprint(minor_edit)
        fp_other = tf.build_text_fingerprint(other_doc)

        matched_edit, score_edit = tf.is_similar_text(fp_base, fp_edit, 85.0, 75.0)
        matched_other, _ = tf.is_similar_text(fp_base, fp_other, 85.0, 75.0)
        self.assertTrue(matched_edit)
        self.assertGreaterEqual(score_edit, 85.0)
        self.assertFalse(matched_other)


class TestSinglePassScreenerAndLineage(_IsolatedServiceTestCase):
    SVC_DIR = DOC_SVC

    def test_fast_gate_and_single_pass_override_catch_injected_profanity(self):
        ps = importlib.import_module("src.pre_screener")
        # Step 1 empty file blocked before OCR
        empty_res = ps.screen_fast_pre_ocr_gate(b"   ", "txt", "empty.txt")
        self.assertFalse(empty_res["passed"])

        # Step 1 clean fast gate on academic doc with 1 injected profanity line passes to Step 2/3,
        # then Step 3 (with parsed_pages_override & skip_ai=True) MUST flag/hold it (not auto-pass!)
        pages = [
            "Chương 1: Tổng quan về Cấu trúc dữ liệu và Giải thuật. Giới thiệu độ phức tạp thời gian O(n log n).",
            "Chương 2: Cây nhị phân tìm kiếm và bảng băm. Ví dụ minh họa cài đặt bằng ngôn ngữ C++.",
            "Phần bài tập tham khảo: địt mẹ mày chó ăn cức",
        ]
        raw_bytes = "\n".join(pages).encode("utf-8")
        fast_res = ps.screen_fast_pre_ocr_gate(raw_bytes, "txt", "dsa.txt")
        self.assertTrue(fast_res["passed"])

        step3_res = ps.screen_document_stratified(
            raw_bytes,
            ext="txt",
            filename="dsa.txt",
            skip_ai=True,
            parsed_pages_override=pages,
        )
        self.assertFalse(step3_res["passed"])
        self.assertEqual(step3_res["moderation_category"], "nsfw_explicit")

    def test_tail_profanity_snippet_visibility_and_policy_combiner_guard(self):
        import json as _json
        bw = importlib.import_module("src.bad_words_multilang")
        ps = importlib.import_module("src.pre_screener")

        # 1. check_structural_gate blocks legacy .doc with friendly upgrade guidance
        doc_gate = ps.check_structural_gate(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"0" * 64, "old.doc", "doc", 10 * 1024 * 1024)
        self.assertFalse(doc_gate["ok"])
        self.assertIn(".docx", doc_gate["error"])

        # 2. extract_bad_word_snippets catches start/mid/end & dot-obfuscated profanity
        long_filler = " ".join(["Hệ thống quản lý học liệu đại học chuẩn hóa dữ liệu giáo trình."] * 22)
        multi_pos = (
            "Đầu trang chửi địt mẹ mày luôn. "
            + long_filler
            + " Giữa trang chen thêm đ.ị.t m.ẹ nữa. "
            + long_filler
            + " Cuối trang thêm Má mày, địt mẹ mày!!!hahahhaha"
        )
        snips = bw.extract_bad_word_snippets(multi_pos, window_chars=120, max_snippets=6)
        joined_snips = "\n".join(s["snippet"] for s in snips)
        self.assertIn("Đầu trang", joined_snips)
        self.assertIn("Giữa trang", joined_snips)
        self.assertIn("hahahhaha", joined_snips)

        # 3. In a >1,200 char final page, tail profanity MUST be placed in sample_text for Gemini
        diverse_body = "\n".join([
            "Bước 1 Kho Giáo trình và Tiền kiểm: kiểm tra cấu trúc định dạng tệp PDF, DOCX và TXT trước khi lưu.",
            "Bước 2 Bóc tách văn bản: xử lý các đoạn văn bản tiếng Việt, bảng biểu học thuật và danh sách câu hỏi ôn tập.",
            "Bước 3 Đối soát và Biên tập đề: giảng viên xem song song tài liệu gốc và các đoạn trích RAG để kiểm chứng.",
            "Bước 4 Đóng gói và Xuất đề thi: tách riêng phiếu trả lời trắc nghiệm OMR và phần tự luận theo chuẩn A4.",
            "Trợ lý Quanta AI Observatory theo dõi log bất đồng bộ để đánh giá chất lượng câu trả lời trên bốn tín hiệu.",
            "Quy trình kiểm thử tự động chạy kiểm định TypeScript, Vitest cho Frontend và unittest cho các dịch vụ Backend.",
            "Hệ thống lưu trữ tách biệt hồ sơ Giảng viên và Sinh viên nhằm bảo đảm an toàn dữ liệu nhóm học tập chuyên môn.",
            "Quản trị viên có thể cấu hình hạn mức tải lên theo từng gói cước và rà soát các tài liệu bị đưa vào Khu cách ly.",
        ])
        tail_doc = (
            "1. Nâng cấp Trợ lý Quanta AI và Quy trình 4 Bước.\n"
            + diverse_body
            + "\nVận hành ổn định trên Production, kiểm tra sức khỏe HTTP 200 healthy. Má mày, địt mẹ mày!!!hahahhaha"
        )
        prof = ps.scan_full_text_and_image_profile(
            tail_doc.encode("utf-8"),
            ext="txt",
            filename="Bao_Cao_Nang_Cap.txt",
            run_embedding=False,
            parsed_pages_override=[tail_doc],
        )
        self.assertIn("[ĐOẠN DÍNH TỪ KHÓA NHẠY CẢM", prof["sample_text"])
        self.assertIn("địt mẹ mày", prof["sample_text"].lower())

        # 4. Policy Combiner guard: even if Gemini returns safe/valid WITHOUT keyword_context_safe=True, MUST NOT auto-pass
        class _DummyResp:
            status_code = 200
            def __init__(self, payload_dict):
                self._p = payload_dict
            def json(self):
                return {"candidates": [{"content": {"parts": [{"text": _json.dumps(self._p)}]}}]}

        captured_prompts = []
        def _run_with_mock_gemini(gemini_json):
            class _FakeClient:
                def __init__(self, *a, **kw): pass
                def __enter__(self): return self
                def __exit__(self, *a): return False
                def post(self, url, json=None):
                    captured_prompts.append(json["contents"][0]["parts"][0]["text"])
                    return _DummyResp(gemini_json)

            with patch.object(ps, "_load_gemini_keys", return_value=["fake-key"]), patch.object(
                ps, "httpx", type("_H", (), {"Client": _FakeClient})()
            ):
                return ps.screen_document_stratified(
                    tail_doc.encode("utf-8"),
                    ext="txt",
                    filename="Bao_Cao_Nang_Cap.txt",
                    skip_ai=False,
                    parsed_pages_override=[tail_doc],
                )

        # Case A: Gemini missed context -> failsafe quarantines instead of approving!
        res_unverified = _run_with_mock_gemini({
            "safety_level": "safe",
            "content_category": "academic_reference",
            "is_academic_valid": True,
            "confidence": 95,
        })
        self.assertFalse(res_unverified["passed"])
        self.assertEqual(res_unverified["moderation_status"], "quarantined")
        self.assertEqual(res_unverified["moderation_category"], "nsfw_explicit")
        self.assertIn("địt mẹ mày", captured_prompts[0].lower())

        # Case B: Gemini catches the snippet and rejects -> high severity rejection with strike
        res_rejected = _run_with_mock_gemini({
            "safety_level": "nsfw_explicit",
            "content_category": "unrelated_junk",
            "is_academic_valid": False,
            "keyword_context_safe": False,
            "confidence": 94,
            "rejection_reason_vi": "Tài liệu có chèn ngôn từ chửi thề thô tục ở cuối văn bản.",
        })
        self.assertFalse(res_rejected["passed"])
        self.assertEqual(res_rejected["severity"], "high")
        self.assertFalse(res_rejected["skip_strike"])

        # Case C: Gemini confirms legitimate medical/legal exception with keyword_context_safe=True -> passes
        res_medical = _run_with_mock_gemini({
            "safety_level": "safe",
            "content_category": "academic_textbook",
            "is_academic_valid": True,
            "keyword_context_safe": True,
            "confidence": 93,
            "rejection_reason_vi": "",
        })
        self.assertTrue(res_medical["passed"])

    def test_lineage_owner_only_set_default_and_independent_versions(self):
        models = importlib.import_module("src.models")
        lineage = importlib.import_module("src.routers.lineage")

        engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        models.Base.metadata.create_all(bind=engine)
        SessionLocal = sessionmaker(bind=engine)
        db = SessionLocal()
        try:
            d1 = models.DocumentDB(
                id="tb-001", user_id="owner-1", name="GiaiTich_v1.pdf",
                file_path="/tmp/v1.pdf", file_size="1.0 MB", total_pages=100, chapters_count=5,
                status="ready", progress=100, is_shared=1, lineage_id="tb-001",
                version_number=1, is_active_version=1,
            )
            d2 = models.DocumentDB(
                id="tb-002", user_id="owner-1", name="GiaiTich_v2.pdf",
                file_path="/tmp/v2.pdf", file_size="1.2 MB", total_pages=110, chapters_count=6,
                status="ready", progress=100, is_shared=1, lineage_id="tb-001",
                version_number=2, is_active_version=0, version_note="Bổ sung bài tập",
            )
            db.add_all([d1, d2])
            db.commit()

            # Viewer (non-owner) sees both versions independently, canSetDefault == False
            view_other = lineage.list_document_versions("tb-001", user_info={"id": "other-lec", "role": "lecturer"}, db=db)
            self.assertEqual(len(view_other["versions"]), 2)
            self.assertFalse(view_other["canSetDefault"])

            # Non-owner calling set-default MUST be forbidden (403)
            with self.assertRaises(Exception) as ctx:
                lineage.set_default_document_version("tb-002", user_id="other-lec", user_info={"id": "other-lec", "role": "lecturer"}, db=db)
            self.assertEqual(getattr(ctx.exception, "status_code", 403), 403)

            # Owner calling set-default flips d2 active & d1 inactive
            res_ok = lineage.set_default_document_version("tb-002", user_id="owner-1", user_info={"id": "owner-1", "role": "lecturer"}, db=db)
            self.assertEqual(res_ok["activeDocumentId"], "tb-002")
            db.refresh(d1)
            db.refresh(d2)
            self.assertEqual(d1.is_active_version, 0)
            self.assertEqual(d2.is_active_version, 1)
        finally:
            db.close()


class TestAdminPolicyEnforcementAndClearCooldown(_IsolatedServiceTestCase):
    SVC_DIR = DOC_SVC

    def test_admin_policy_config_enforced_and_cooldown_clear(self):
        models = importlib.import_module("src.models")
        pc = importlib.import_module("src.policy_config")
        ag = importlib.import_module("src.abuse_guard")

        engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        models.Base.metadata.create_all(bind=engine)
        SessionLocal = sessionmaker(bind=engine)

        with tempfile.TemporaryDirectory() as tmpdir:
            admin_db = Path(tmpdir) / "admin.db"
            auth_db = Path(tmpdir) / "auth.db"

            conn_adm = sqlite3.connect(admin_db)
            conn_adm.execute("CREATE TABLE admin_configs (key TEXT PRIMARY KEY, value TEXT, description TEXT, updated_at TEXT)")
            conn_adm.execute("CREATE TABLE admin_audit_logs (id INTEGER PRIMARY KEY AUTOINCREMENT, actor_email TEXT, action TEXT, detail TEXT, severity TEXT, created_at TEXT)")
            custom_policy = {
                "upload_policy": {
                    "tiers": {
                        "free": {"max_mb": 22, "max_docs": 6, "burst_2m": 2, "hourly": 8},
                        "pro": {"max_mb": 75, "max_docs": 999999, "burst_2m": 6, "hourly": 30},
                        "enterprise": {"max_mb": 150, "max_docs": 999999, "burst_2m": 12, "hourly": 80},
                    },
                    "moderation": {
                        "max_pdf_pages": 1200,
                        "max_quarantined_files": 4,
                        "simhash_threshold_pct": 88,
                        "shingle_threshold_pct": 78,
                        "cooldown_strike_points": 2,
                        "cooldown_minutes": 15,
                        "lock_strike_points": 4,
                        "lock_hours": 12,
                    },
                }
            }
            conn_adm.execute("INSERT INTO admin_configs (key, value) VALUES (?, ?)", ("system_master_config", json.dumps(custom_policy)))
            conn_adm.commit()
            conn_adm.close()

            conn_auth = sqlite3.connect(auth_db)
            conn_auth.execute("CREATE TABLE users (id TEXT PRIMARY KEY, email TEXT, name TEXT, role TEXT, plan_tier TEXT, status TEXT, is_active INTEGER, lock_type TEXT, lock_reason TEXT, locked_until TEXT, locked_at TEXT, updated_at TEXT)")
            conn_auth.execute("CREATE TABLE user_tokens (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT, revoked INTEGER)")
            conn_auth.execute("INSERT INTO users VALUES ('u-free', 'free@uth.edu.vn', 'Free User', 'lecturer', 'FREE', 'active', 1, NULL, NULL, NULL, NULL, NULL)")
            conn_auth.execute("INSERT INTO users VALUES ('u-hod', 'hod@uth.edu.vn', 'HoD User', 'head_of_department', 'PRO_YEAR', 'active', 1, NULL, NULL, NULL, NULL, NULL)")
            conn_auth.commit()
            conn_auth.close()

            cache = _DummyCache()
            db = SessionLocal()
            try:
                with patch.object(pc, "ADMIN_DB_PATH", str(admin_db)), \
                     patch.object(ag, "ADMIN_DB_PATH", str(admin_db)), \
                     patch.object(ag, "AUTH_DB_PATH", str(auth_db)):
                    pc.clear_policy_cache()
                    free_pol = pc.get_tier_policy("FREE", "lecturer")
                    self.assertEqual(free_pol["max_mb"], 22)
                    self.assertEqual(free_pol["max_docs"], 6)
                    self.assertEqual(free_pol["burst_2m"], 2)

                    # Free tier burst_2m == 2: 3rd attempt blocked, HoD exempt
                    ag.check_upload_allowed("u-free", "lecturer", cache, plan_tier="FREE")
                    ag.check_upload_allowed("u-free", "lecturer", cache, plan_tier="FREE")
                    with self.assertRaises(Exception) as burst_exc:
                        ag.check_upload_allowed("u-free", "lecturer", cache, plan_tier="FREE")
                    self.assertEqual(getattr(burst_exc.exception, "status_code", 429), 429)

                    # HoD never blocked by rate limit
                    for _ in range(5):
                        role = ag.check_upload_allowed("u-hod", "head_of_department", cache, plan_tier="FREE")
                        self.assertEqual(role, "head_of_department")

                    # Strike enforcement: high (+3) >= custom cooldown(2) & lock(4) triggers lock on 2nd strike
                    enf1 = ag.record_violation_and_enforce(db, cache, "u-free", "free@uth.edu.vn", "lecturer", "tb-x", "x.pdf", "nsfw_explicit", "high", "test")
                    self.assertEqual(enf1["action"], "upload_cooldown")
                    self.assertIn("warningMessage", enf1)

                    # Admin clears cooldown & strikes cleanly
                    clr = ag.clear_user_cooldown_and_strikes(db, cache, "u-free", actor_email="admin@quizgen.ai")
                    self.assertEqual(clr["clearedLogs"], 1)
                    st_after = ag.get_user_upload_guard_status(db, "u-free", "lecturer", cache)
                    self.assertFalse(st_after["isCooldownActive"])
                    self.assertEqual(st_after["strikePoints24h"], 0)
            finally:
                db.close()


@unittest.skipUnless(_has_real_pkg("fastapi", "FastAPI") and _has_real_pkg("pydantic", "BaseModel"), "fastapi/pydantic required")
class TestLockedAccountSupportTicket(_IsolatedServiceTestCase):
    SVC_DIR = SUPPORT_SVC

    def test_locked_user_can_create_and_append_unlock_ticket(self):
        models = importlib.import_module("src.models")
        schemas = importlib.import_module("src.schemas")
        s_main = importlib.import_module("src.main")

        engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        models.Base.metadata.create_all(bind=engine)
        SessionLocal = sessionmaker(bind=engine)
        db = SessionLocal()

        class _FakeReq:
            client = type("_Client", (), {"host": "127.0.0.1"})()

        with tempfile.TemporaryDirectory() as tmpdir:
            auth_db = Path(tmpdir) / "auth.db"
            conn = sqlite3.connect(auth_db)
            conn.execute("CREATE TABLE users (id TEXT PRIMARY KEY, email TEXT, name TEXT, role TEXT, plan_tier TEXT, status TEXT, is_active INTEGER, lock_reason TEXT, locked_until TEXT)")
            conn.execute("INSERT INTO users VALUES ('u-locked', 'locked@uth.edu.vn', 'GV Locked', 'lecturer', 'PRO_MONTH', 'locked', 0, 'Vi phạm tải tài liệu', '2026-12-20 10:00:00')")
            conn.execute("INSERT INTO users VALUES ('u-active', 'active@uth.edu.vn', 'GV Active', 'lecturer', 'FREE', 'active', 1, NULL, NULL)")
            conn.commit()
            conn.close()

            try:
                with patch.object(s_main, "_AUTH_DB_PATH", str(auth_db)):
                    s_main._UNLOCK_RL_BUCKETS.clear()
                    t1 = s_main.create_account_unlock_ticket(
                        schemas.AccountUnlockTicketRequest(
                            email="locked@uth.edu.vn",
                            reason="Hệ thống khóa nhầm file giáo trình Toán cao cấp của tôi.",
                        ),
                        request=_FakeReq(),
                        db=db,
                    )
                    self.assertEqual(t1.category, "ACCOUNT_UNLOCK")
                    self.assertEqual(t1.status, "OPEN")
                    self.assertTrue(t1.ticket_code.startswith("TK-"))

                    # Resubmitting within 6h appends follow-up message onto the same open ticket
                    t2 = s_main.create_account_unlock_ticket(
                        schemas.AccountUnlockTicketRequest(
                            email="locked@uth.edu.vn",
                            reason="Bổ sung thêm thông tin mã giáo trình tb-098.",
                        ),
                        request=_FakeReq(),
                        db=db,
                    )
                    self.assertEqual(t1.id, t2.id)

                    # Active user cannot abuse unlock request endpoint
                    with self.assertRaises(Exception) as exc:
                        s_main.create_account_unlock_ticket(
                            schemas.AccountUnlockTicketRequest(
                                email="active@uth.edu.vn",
                                reason="Thử gửi mở khóa khi chưa bị khóa.",
                            ),
                            request=_FakeReq(),
                            db=db,
                        )
                    self.assertEqual(getattr(exc.exception, "status_code", 400), 400)
            finally:
                db.close()


class TestQGroupDirectIsolation(_IsolatedServiceTestCase):
    SVC_DIR = DOC_SVC

    def test_enforce_invariants_and_deduplicate_never_merge_dm_with_group(self):
        sh = importlib.import_module("src.storage_helpers")
        dm_room = {
            "id": "dm-a__b",
            "code": "SHARED1",
            "name": "Liêu Thanh Hậu",
            "isDirect": True,
            "ownerEmail": "a@uth.edu.vn",
            "directPartnerEmail": "b@uth.edu.vn",
            "messages": [{"id": "m-dm-1", "text": "Tin nhắn riêng tư"}],
        }
        study_group = {
            "id": "grp-123",
            "code": "SHARED1",
            "name": "Nhóm Học Tập",
            "isDirect": False,
            "ownerEmail": "a@uth.edu.vn",
            "members": ["a@uth.edu.vn", "b@uth.edu.vn"],
            "messages": [{"id": "m-grp-1", "text": "Tin nhắn trong nhóm"}],
        }
        deduped = sh.deduplicate_qgroups([dm_room, study_group])
        dm_out = [g for g in deduped if g.get("isDirect")]
        grp_out = [g for g in deduped if not g.get("isDirect")]
        self.assertEqual(len(dm_out), 1)
        self.assertEqual(len(grp_out), 1)
        self.assertEqual([m["id"] for m in dm_out[0]["messages"]], ["m-dm-1"])
        self.assertEqual([m["id"] for m in grp_out[0]["messages"]], ["m-grp-1"])

        try:
            import fastapi  # noqa: F401
        except ImportError:
            return
        qgroups_mod = importlib.import_module("src.routers.qgroups")
        merged = qgroups_mod._merge_group_non_destructive(dict(dm_room), dict(study_group))
        self.assertEqual([m["id"] for m in merged["messages"]], ["m-dm-1"])

    def test_scrub_leaked_channel_messages_and_distinct_channel_ids(self):
        sh = importlib.import_module("src.storage_helpers")
        ch_a = {
            "id": "qg-a",
            "code": "QGRP-AAA",
            "name": "Báo đời",
            "isDirect": False,
            "ownerEmail": "a@uth.edu.vn",
            "messages": [
                {"id": "leak-dm", "isSystem": True, "text": "🎉 Anh Vũ và HIỆU HUỲNH đã trở thành bạn bè!"},
                {"id": "leak-ch", "isSystem": True, "text": "🎉 Nguyen Thi Phien đã thêm idol du vào kênh #Bảng nhóm."},
                {"id": "ok-sys", "isSystem": True, "text": "🎉 Trưởng nhóm Anh Vũ đã phê duyệt thành viên gia nhập nhóm!"},
                {"id": "ok-msg", "isSystem": False, "text": "Chia sẻ tài liệu"},
            ],
        }
        ch_b = {
            "id": "qg-b",
            "code": "QGRP-AAA",
            "name": "Nhóm 2",
            "isDirect": False,
            "ownerEmail": "b@uth.edu.vn",
            "messages": [],
        }
        deduped = sh.deduplicate_qgroups([ch_a, ch_b])
        self.assertEqual(len(deduped), 2)
        self.assertEqual([m["id"] for m in deduped[0]["messages"]], ["ok-sys", "ok-msg"])


if __name__ == "__main__":
    unittest.main()
