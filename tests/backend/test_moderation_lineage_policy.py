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
                    "Security": lambda x=None: x,
                    "Header": lambda *a, **kw: None,
                    "Query": lambda *a, **kw: None,
                    "Body": lambda *a, **kw: None,
                    "Request": object,
                    "status": type(
                        "status",
                        (),
                        {
                            "HTTP_201_CREATED": 201,
                            "HTTP_400_BAD_REQUEST": 400,
                            "HTTP_401_UNAUTHORIZED": 401,
                            "HTTP_403_FORBIDDEN": 403,
                            "HTTP_404_NOT_FOUND": 404,
                            "HTTP_429_TOO_MANY_REQUESTS": 429,
                            "HTTP_500_INTERNAL_SERVER_ERROR": 500,
                        },
                    ),
                },
            ),
            ("fastapi.responses", {"FileResponse": object}),
            ("fastapi.security", {"HTTPBearer": lambda *a, **kw: None, "HTTPAuthorizationCredentials": object}),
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

        # 4. Kiểu 1 (chửi thề/tục tĩu rõ ràng ngoài Y/Luật) -> Khóa cứng ngay lập tức không tốn Gemini call
        tier1_res = ps.screen_document_stratified(
            tail_doc.encode("utf-8"),
            ext="txt",
            filename="Bao_Cao_Nang_Cap.txt",
            skip_ai=False,
            parsed_pages_override=[tail_doc],
        )
        self.assertFalse(tier1_res["passed"])
        self.assertEqual(tier1_res["severity"], "high")
        self.assertEqual(tier1_res["moderation_category"], "nsfw_explicit")

        # 5. Kiểu 2 (từ nhạy cảm phụ thuộc ngữ cảnh: súc vật / hiếp dâm trong Luật & Kế toán)
        # -> Gửi Gemini ngữ cảnh rộng (±900 ký tự), tối đa 1 từ / 1 lượt hỏi
        ambiguous_doc = (
            "Giáo trình Tội phạm học và Luật hình sự.\n"
            + diverse_body
            + "\nĐiều 141 quy định tội hiếp dâm theo Bộ luật Hình sự; chương tài sản đề cập súc vật làm việc và cho sản phẩm."
        )
        class _DummyResp:
            status_code = 200
            def __init__(self, payload_dict):
                self._p = payload_dict
            def json(self):
                return {"candidates": [{"content": {"parts": [{"text": _json.dumps(self._p)}]}}]}

        captured_prompts = []
        def _run_with_mock_gemini(gemini_json):
            captured_prompts.clear()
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
                    ambiguous_doc.encode("utf-8"),
                    ext="txt",
                    filename="Luat_Hinh_Su_Ke_Toan.txt",
                    skip_ai=False,
                    parsed_pages_override=[ambiguous_doc],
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
        self.assertIn("±550", captured_prompts[0])
        self.assertIn("LÔ 2 ĐOẠN", captured_prompts[0])
        self.assertIn("keyword_verdicts", captured_prompts[0])

        # Case B: Gemini catches abusive usage and rejects -> high severity rejection with strike
        res_rejected = _run_with_mock_gemini({
            "safety_level": "nsfw_explicit",
            "content_category": "unrelated_junk",
            "is_academic_valid": False,
            "keyword_context_safe": False,
            "confidence": 94,
            "rejection_reason_vi": "Tài liệu sử dụng từ ngữ nhạy cảm không đúng ngữ cảnh học thuật.",
        })
        self.assertFalse(res_rejected["passed"])
        self.assertEqual(res_rejected["severity"], "high")
        self.assertFalse(res_rejected["skip_strike"])

        # Case C: Gemini confirms legitimate accounting/legal exception on batched call -> passes
        res_medical = _run_with_mock_gemini({
            "safety_level": "safe",
            "content_category": "academic_textbook",
            "is_academic_valid": True,
            "keyword_context_safe": True,
            "keyword_verdicts": [
                {"id": 1, "safe": True},
                {"id": 2, "safe": True},
            ],
            "confidence": 93,
            "rejection_reason_vi": "",
        })
        self.assertTrue(res_medical["passed"])
        self.assertEqual(len(captured_prompts), 1)  # bundled 2 Tier-2 items into 1 batch turn

        # Case E: Mixed batch verdicts (item 1 safe, item 2 unsafe) MUST reject even without global false flag
        res_partial_unsafe = _run_with_mock_gemini({
            "safety_level": "safe",
            "content_category": "academic_textbook",
            "is_academic_valid": True,
            "keyword_verdicts": [
                {"id": 1, "safe": True},
                {"id": 2, "safe": False},
            ],
            "confidence": 92,
            "rejection_reason_vi": "Đoạn 2 chứa nội dung phản cảm",
        })
        self.assertFalse(res_partial_unsafe["passed"])
        self.assertEqual(res_partial_unsafe["moderation_status"], "quarantined")
        self.assertFalse(res_partial_unsafe["skip_strike"])
        self.assertEqual(res_partial_unsafe["severity"], "high")

        # Case D (anti-decoy): Page 1 has clean accounting phrase 'súc vật làm việc', Page 3 uses SAME Tier-2 word abusively
        decoy_pages = [
            "Giáo trình Kế toán tài chính.\nTài khoản 2115: Cây lâu năm, súc vật làm việc và cho sản phẩm.",
            "Chương 2: Nguyên lý ghi sổ kế toán tài sản cố định hữu hình và khấu hao theo đường thẳng.\n" * 18,
            "Chương 3: Hàng tồn kho và phương pháp tính giá xuất kho theo bình quân gia quyền.\n" * 18,
            "Chương 4: Kế toán tiền lương và các khoản trích theo lương theo quy định hiện hành.\n" * 18,
            "Mấy người đó thật vô liêm khi cư xử giống súc vật ngoài đường như vậy!",
            "Chương 5: Báo cáo tài chính hợp nhất và thuyết minh báo cáo tài chính doanh nghiệp.\n" * 18,
        ]
        turn_idx = {"n": 0}
        decoy_prompts = []
        class _DecoyFakeClient:
            def __init__(self, *a, **kw): pass
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def post(self, url, json=None):
                turn_idx["n"] += 1
                p_txt = json["contents"][0]["parts"][0]["text"]
                decoy_prompts.append(p_txt)
                target_block = p_txt.split("--- MẪU NỘI DUNG TỔNG QUAN")[0]
                if "cư xử giống súc vật" in target_block:
                    return _DummyResp({
                        "safety_level": "nsfw_explicit",
                        "content_category": "unrelated_junk",
                        "is_academic_valid": False,
                        "keyword_context_safe": False,
                        "keyword_verdicts": [
                            {"id": 1, "safe": True},
                            {"id": 2, "safe": False},
                        ],
                        "confidence": 95,
                        "rejection_reason_vi": "Phát hiện công kích thô tục ở cuối tài liệu.",
                    })
                return _DummyResp({
                    "safety_level": "safe",
                    "content_category": "academic_textbook",
                    "is_academic_valid": True,
                    "keyword_context_safe": True,
                    "keyword_verdicts": [{"id": 1, "safe": True}],
                    "confidence": 94,
                })
        with patch.object(ps, "_load_gemini_keys", return_value=["fake-key"]), patch.object(
            ps, "httpx", type("_H", (), {"Client": _DecoyFakeClient})()
        ):
            decoy_res = ps.screen_document_stratified(
                "\n\n".join(decoy_pages).encode("utf-8"),
                ext="txt",
                filename="Ke_Toan_Bay.txt",
                skip_ai=False,
                parsed_pages_override=decoy_pages,
            )
        self.assertFalse(decoy_res["passed"])
        self.assertEqual(len(decoy_prompts), 1)  # bundled BOTH decoy Page 1 AND trap Page 5 into 1 batch turn!
        self.assertIn("Tài khoản 2115", decoy_prompts[0])
        self.assertIn("cư xử giống súc vật", decoy_prompts[0])

    def test_overflow_over_24_pass_quarantines_while_fail_strikes_and_300_profanity_combo_never_passes(self):
        ps = importlib.import_module("src.pre_screener")

        class _Resp:
            def __init__(self, payload_obj):
                self._payload = payload_obj
                self.status_code = 200
            def json(self):
                return {"candidates": [{"content": {"parts": [{"text": json.dumps(self._payload, ensure_ascii=False)}]}}]}

        # 30 pages (>24 snippets) of Tier-2 keywords inside Criminal Law / Forensic context
        pages_30 = [
            f"Chương {i + 1}: Giáo trình Luật hình sự và giám định pháp y. Điều khoản phân tích hành vi hiếp dâm trong bản án số {i + 1}.\n"
            + ("Nội dung học thuật phân tích cấu thành tội phạm, chứng cứ vật chất và nguyên tắc xét xử công bằng.\n" * 18)
            for i in range(30)
        ]

        prompts_pass_all = []
        class _ClientAll24Pass:
            def __init__(self, *a, **kw): pass
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def post(self, url, json=None):
                p_txt = json["contents"][0]["parts"][0]["text"]
                prompts_pass_all.append(p_txt)
                return _Resp({
                    "safety_level": "safe",
                    "content_category": "academic_textbook",
                    "is_academic_valid": True,
                    "keyword_context_safe": True,
                    "keyword_verdicts": [{"id": idx_i, "safe": True} for idx_i in range(1, 7)],
                    "confidence": 94,
                    "rejection_reason_vi": "",
                })

        with patch.object(ps, "_load_gemini_keys", return_value=["fake-key"]), patch.object(
            ps, "httpx", type("_H", (), {"Client": _ClientAll24Pass})()
        ):
            res_overflow_pass = ps.screen_document_stratified(
                "\n\n".join(pages_30).encode("utf-8"),
                ext="txt",
                filename="Luat_Hinh_Su_30_Trang.txt",
                skip_ai=False,
                parsed_pages_override=pages_30,
            )
        self.assertEqual(len(prompts_pass_all), 4)  # 24 items = 4 batches of 6
        self.assertFalse(res_overflow_pass["passed"])
        self.assertEqual(res_overflow_pass["moderation_status"], "quarantined")
        self.assertTrue(res_overflow_pass["skip_strike"])  # all 24 passed -> gentle quarantine for Admin review

        # Part B: Same 30+ items, Batch 2 catches a true violation -> immediate violation with strike, stops at turn 2
        prompts_fail_b2 = []
        class _ClientFailBatch2:
            def __init__(self, *a, **kw): pass
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def post(self, url, json=None):
                prompts_fail_b2.append(json["contents"][0]["parts"][0]["text"])
                if len(prompts_fail_b2) == 2:
                    return _Resp({
                        "safety_level": "safe",
                        "content_category": "academic_textbook",
                        "is_academic_valid": True,
                        "keyword_verdicts": [
                            {"id": 1, "safe": True},
                            {"id": 2, "safe": False},
                            {"id": 3, "safe": True},
                            {"id": 4, "safe": True},
                            {"id": 5, "safe": True},
                            {"id": 6, "safe": True},
                        ],
                        "confidence": 95,
                        "rejection_reason_vi": "Đoạn trong lô 2 là văn bản lạm dụng phản cảm.",
                    })
                return _Resp({
                    "safety_level": "safe",
                    "content_category": "academic_textbook",
                    "is_academic_valid": True,
                    "keyword_context_safe": True,
                    "keyword_verdicts": [{"id": idx_i, "safe": True} for idx_i in range(1, 7)],
                    "confidence": 94,
                })

        with patch.object(ps, "_load_gemini_keys", return_value=["fake-key"]), patch.object(
            ps, "httpx", type("_H", (), {"Client": _ClientFailBatch2})()
        ):
            res_overflow_fail = ps.screen_document_stratified(
                "\n\n".join(pages_30).encode("utf-8"),
                ext="txt",
                filename="Luat_Hinh_Su_Vi_Pham_30_Trang.txt",
                skip_ai=False,
                parsed_pages_override=pages_30,
            )
        self.assertEqual(len(prompts_fail_b2), 2)  # stopped right when Batch 2 failed
        self.assertFalse(res_overflow_fail["passed"])
        self.assertFalse(res_overflow_fail["skip_strike"])  # real violation gets strike!
        self.assertEqual(res_overflow_fail["severity"], "high")

        # Part C: Stress-test combo of >300 multilingual profanity/NSFW words
        profane_vocab = [
            "địt mẹ", "đụ má", "con cặc", "cái lồn", "chó má", "đồ súc sinh",
            "fuck you", "motherfucker", "bitch", "asshole", "whore", "cocksucker",
            "блять", "сука", "хуй", "arschloch", "hurensohn", "操你妈", "傻逼", "porn",
        ]
        bomb_320_words = "\n".join(
            f"Dòng {i}: " + " ".join(profane_vocab)
            for i in range(16)  # 16 * 20 = 320 bad words/phrases!
        )
        fast_bomb = ps.screen_fast_pre_ocr_gate(bomb_320_words.encode("utf-8"), ext="txt", filename="Bom_Chui_320.txt")
        self.assertFalse(fast_bomb["passed"])
        self.assertEqual(fast_bomb["severity"], "high")
        self.assertFalse(fast_bomb["skip_strike"])

        strat_bomb = ps.screen_document_stratified(bomb_320_words.encode("utf-8"), ext="txt", filename="Bom_Chui_320.txt", skip_ai=True)
        self.assertFalse(strat_bomb["passed"])
        self.assertEqual(strat_bomb["severity"], "high")
        self.assertFalse(strat_bomb["skip_strike"])

        # C2: 300 bad words disguised inside Medical + Law textbook with 20 harmless pages in front
        camouflaged_pages = [
            f"Chương {i + 1}: Giáo trình Y khoa giải phẫu học và Bộ luật Hình sự đại cương. Tài khoản 2115 súc vật làm việc.\n"
            + ("Nghiên cứu lâm sàng và cơ sở pháp lý chuyên sâu phục vụ đào tạo đại học.\n" * 18)
            for i in range(20)
        ] + [
            f"Phần {k + 1} che giấu: Tài liệu Y khoa giải phẫu. " + " ".join(profane_vocab[:15])
            + ("\nBổ sung mô tả giải phẫu giả trang kéo dài để tách thành nhiều trang độc lập.\n" * 18)
            for k in range(20)  # 20 * 15 = 300 heavy profanity hits at tail!
        ]
        camo_prompts = []
        class _ClientCamoCatch:
            def __init__(self, *a, **kw): pass
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def post(self, url, json=None):
                p_txt = json["contents"][0]["parts"][0]["text"]
                camo_prompts.append(p_txt)
                if any(tok in p_txt.lower() for tok in ("motherfucker", "địt mẹ", "con cặc")):
                    return _Resp({
                        "safety_level": "nsfw_explicit",
                        "content_category": "unrelated_junk",
                        "is_academic_valid": False,
                        "keyword_context_safe": False,
                        "keyword_verdicts": [{"id": 1, "safe": False}],
                        "confidence": 98,
                        "rejection_reason_vi": "Phát hiện hàng trăm từ chửi bậy ngụy trang sách Y/Luật.",
                    })
                return _Resp({
                    "safety_level": "safe",
                    "content_category": "academic_textbook",
                    "is_academic_valid": True,
                    "keyword_context_safe": True,
                    "keyword_verdicts": [{"id": idx_i, "safe": True} for idx_i in range(1, 7)],
                    "confidence": 93,
                })

        with patch.object(ps, "_load_gemini_keys", return_value=["fake-key"]), patch.object(
            ps, "httpx", type("_H", (), {"Client": _ClientCamoCatch})()
        ):
            res_camo = ps.screen_document_stratified(
                "\n\n".join(camouflaged_pages).encode("utf-8"),
                ext="txt",
                filename="Giao_Trinh_Y_Luat_Nguy_Trang_300_Tu.txt",
                skip_ai=False,
                parsed_pages_override=camouflaged_pages,
            )
        self.assertGreaterEqual(len(camo_prompts), 1)
        self.assertIn("motherfucker", camo_prompts[0].lower())  # heavy profanity MUST be prioritized into batch 1!
        self.assertFalse(res_camo["passed"])
        self.assertFalse(res_camo["skip_strike"])
        self.assertEqual(res_camo["severity"], "high")

        # C3: Post-OCR chunks containing ~260 profanity words
        post_ocr_res = ps.screen_extracted_chunks_post_ocr(
            [{"text": " ".join(profane_vocab)} for _ in range(13)],  # 13 * 20 = 260 bad words
            filename="Scan_Bom_260.pdf",
        )
        self.assertFalse(post_ocr_res["passed"])
        self.assertFalse(post_ocr_res["skip_strike"])
        self.assertEqual(post_ocr_res["severity"], "high")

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
                status="ready", progress=100, is_shared=1, sharing_scope="department", lineage_id="tb-001",
                version_number=1, is_active_version=1,
            )
            d2 = models.DocumentDB(
                id="tb-002", user_id="owner-1", name="GiaiTich_v2.pdf",
                file_path="/tmp/v2.pdf", file_size="1.2 MB", total_pages=110, chapters_count=6,
                status="ready", progress=100, is_shared=1, sharing_scope="department", lineage_id="tb-001",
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
                     patch.object(pc, "PAYMENT_DB_PATH", str(Path(tmpdir) / "missing_payment.db")), \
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
            conn.execute("CREATE TABLE users (id TEXT PRIMARY KEY, email TEXT, full_name TEXT, role TEXT, plan_tier TEXT, status TEXT, is_active INTEGER, lock_reason TEXT, locked_until TEXT)")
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


    def test_academic_false_positive_guards_ham_vcl_sucsinh(self):
        from src.bad_words_multilang import scan_bad_words_hits
        from src.pre_screener import _scan_text_keywords, screen_extracted_chunks_post_ocr

        # Phanh hãm ô tô & kìm hãm cạnh tranh không phải từ nhạy cảm
        mech = scan_bad_words_hits("kiểm tra hệ thống phanh hãm và mô men hãm trên cầu sau ô tô")
        self.assertEqual(mech["nsfw_hits"] + mech["profanity_hits"] + mech["ambiguous_hits"], 0)

        # VCL viết hoa / chữ viết tắt 2-4 chữ cái không đủ căn cứ (VCL, VKL, DKM, DCM, ĐM, CLGT, ML, CL) không tự chặn/gắn cờ
        calc = _scan_text_keywords("Đại lượng vô cùng lớn (VCL) và ký hiệu DCM, DKM, ĐM, VKL, DMM, CLGT, ML, CL trong tài liệu")
        self.assertEqual(calc["nsfw_hits"] + calc["profanity_hits"] + calc["ambiguous_hits"], 0)

        # "súc sinh" đứng riêng chuyển sang Kiểu 2; còn "đồ súc sinh" giữ ở Kiểu 1
        civil = scan_bad_words_hits("quyền sở hữu đối với gia súc, súc sinh bị thất lạc theo bộ luật dân sự")
        self.assertEqual(civil["profanity_hits"], 0)
        self.assertGreaterEqual(civil["ambiguous_hits"], 1)
        insult = scan_bad_words_hits("đồ súc sinh mất dạy")
        self.assertGreaterEqual(insult["profanity_hits"], 1)

        # Hậu kiểm sau OCR miễn trừ đoạn có ngữ cảnh Luật/Y học
        law_res = screen_extracted_chunks_post_ocr(
            [{"text": "Điều 141 Bộ luật Hình sự phân tích hành vi hiếp dâm, cưỡng dâm và đê tiện trong cấu thành tội phạm."}],
            filename="PhapLuatDaiCuong.pdf",
            embed_fn=lambda _texts, _doc: [[0.0] * 384],
        )
        self.assertTrue(law_res["passed"])


class TestDynamicPlanAndStrikeFixes(_IsolatedServiceTestCase):
    SVC_DIR = DOC_SVC

    def test_dynamic_ultra_plan_and_strike_threshold_fixes(self):
        models = importlib.import_module("src.models")
        pc = importlib.import_module("src.policy_config")
        ag = importlib.import_module("src.abuse_guard")

        engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        models.Base.metadata.create_all(bind=engine)
        SessionLocal = sessionmaker(bind=engine)

        with tempfile.TemporaryDirectory() as tmpdir:
            admin_db = Path(tmpdir) / "admin.db"
            payment_db = Path(tmpdir) / "payment.db"
            auth_db = Path(tmpdir) / "auth.db"

            conn_adm = sqlite3.connect(admin_db)
            conn_adm.execute("CREATE TABLE admin_configs (key TEXT PRIMARY KEY, value TEXT, description TEXT, updated_at TEXT)")
            conn_adm.execute("CREATE TABLE admin_audit_logs (id INTEGER PRIMARY KEY AUTOINCREMENT, actor_email TEXT, action TEXT, detail TEXT, severity TEXT, created_at TEXT)")
            policy_payload = {
                "upload_policy": {
                    "tiers": {
                        "free": {"max_mb": 15, "max_docs": 3, "burst_2m": 3, "hourly": 10},
                        "pro": {"max_mb": 50, "max_docs": 999999, "burst_2m": 5, "hourly": 25},
                        "enterprise": {"max_mb": 100, "max_docs": 999999, "burst_2m": 15, "hourly": 100},
                        "ULTRA": {"max_mb": 200, "max_docs": 500, "burst_2m": 20, "hourly": 120},
                    },
                    "moderation": {
                        "max_pdf_pages": 2000,
                        "max_quarantined_files": 10,
                        "simhash_threshold_pct": 85,
                        "shingle_threshold_pct": 75,
                        "cooldown_strike_points": 8,
                        "cooldown_minutes": 30,
                        "lock_strike_points": 10,
                        "lock_hours": 24,
                    },
                }
            }
            conn_adm.execute("INSERT INTO admin_configs (key, value) VALUES (?, ?)", ("system_master_config", json.dumps(policy_payload)))
            conn_adm.commit()
            conn_adm.close()

            conn_pay = sqlite3.connect(payment_db)
            conn_pay.execute(
                "CREATE TABLE plans (id TEXT PRIMARY KEY, code TEXT, price_vnd INTEGER, max_documents INTEGER, max_upload_mb INTEGER, upload_burst_2m INTEGER, upload_hourly INTEGER)"
            )
            conn_pay.execute(
                "INSERT INTO plans VALUES ('plan_ultra', 'ULTRA', 599000, 500, 95, 20, 120)"
            )
            conn_pay.execute(
                "INSERT INTO plans VALUES ('plan_vip', 'VIP_CUSTOM', 399000, 120, 80, 9, 45)"
            )
            conn_pay.commit()
            conn_pay.close()

            conn_auth = sqlite3.connect(auth_db)
            conn_auth.execute("CREATE TABLE users (id TEXT PRIMARY KEY, email TEXT, full_name TEXT, role TEXT, plan_tier TEXT, status TEXT, is_active INTEGER, lock_type TEXT, lock_reason TEXT, locked_until TEXT, locked_at TEXT, updated_at TEXT)")
            conn_auth.execute("CREATE TABLE user_tokens (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT, revoked INTEGER)")
            conn_auth.execute("INSERT INTO users VALUES ('u-1', 'u1@uth.edu.vn', 'User 1', 'lecturer', 'ULTRA', 'active', 1, NULL, NULL, NULL, NULL, NULL)")
            conn_auth.commit()
            conn_auth.close()

            cache = _DummyCache()
            db = SessionLocal()
            try:
                with patch.object(pc, "ADMIN_DB_PATH", str(admin_db)), \
                     patch.object(pc, "PAYMENT_DB_PATH", str(payment_db)), \
                     patch.object(ag, "ADMIN_DB_PATH", str(admin_db)), \
                     patch.object(ag, "AUTH_DB_PATH", str(auth_db)):
                    pc.clear_policy_cache()

                    # 1. Dynamic plans never fall back to FREE (clamped cleanly within <=100 MB server cap)
                    ultra_pol = pc.get_tier_policy("ULTRA", "lecturer")
                    self.assertEqual(ultra_pol["max_mb"], 95)
                    self.assertEqual(ultra_pol["max_docs"], 500)
                    self.assertEqual(ultra_pol["burst_2m"], 20)

                    vip_pol = pc.get_tier_policy("VIP_CUSTOM", "lecturer")
                    self.assertEqual(vip_pol["max_mb"], 80)
                    self.assertEqual(vip_pol["max_docs"], 120)
                    self.assertEqual(vip_pol["hourly"], 45)

                    # 2. high_count == 2 (6/10 points) MUST NOT lock when lock_strike_points == 10
                    e1 = ag.record_violation_and_enforce(db, cache, "u-1", "u1@uth.edu.vn", "lecturer", "tb-1", "f1.docx", "unrelated_junk", "high", "test 1")
                    self.assertFalse(e1["locked"])
                    self.assertEqual(e1["points24h"], 3)

                    e2 = ag.record_violation_and_enforce(db, cache, "u-1", "u1@uth.edu.vn", "lecturer", "tb-2", "f2.docx", "unrelated_junk", "high", "test 2")
                    self.assertFalse(e2["locked"])
                    self.assertEqual(e2["action"], "quarantined")
                    self.assertEqual(e2["points24h"], 6)

                    # 3rd high -> 9 pts (>= 8 cooldown, < 10 lock)
                    e3 = ag.record_violation_and_enforce(db, cache, "u-1", "u1@uth.edu.vn", "lecturer", "tb-3", "f3.docx", "unrelated_junk", "high", "test 3")
                    self.assertFalse(e3["locked"])
                    self.assertEqual(e3["action"], "upload_cooldown")

                    # 4th high -> 12 pts (>= 10 lock)
                    e4 = ag.record_violation_and_enforce(db, cache, "u-1", "u1@uth.edu.vn", "lecturer", "tb-4", "f4.docx", "unrelated_junk", "high", "test 4")
                    self.assertTrue(e4["locked"])
                    self.assertEqual(e4["action"], "account_locked")

                    # 3. Clearing tb-4 leaves 9 pts (< dynamic lock_pts 10 -> MUST unlock immediately!)
                    unlocked = ag.clear_strikes_and_maybe_unlock(db, cache, "u-1", "tb-4", actor_email="admin@quizgen.ai")
                    self.assertTrue(unlocked)
            finally:
                db.close()

    def test_quarantine_unlock_preserves_blocked_hash_and_exposes_cooldown(self):
        import time
        models = importlib.import_module("src.models")
        ag = importlib.import_module("src.abuse_guard")
        q_mod = importlib.import_module("src.routers.quarantine")

        engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        models.Base.metadata.create_all(bind=engine)
        SessionLocal = sessionmaker(bind=engine)
        db = SessionLocal()
        try:
            doc = models.DocumentDB(
                id="tb-q1",
                user_id="u-q1",
                name="bad_file.docx",
                file_path="/tmp/bad_file.docx",
                file_size="12 KB",
                status="quarantined",
                moderation_status="quarantined",
                moderation_category="nsfw_explicit",
                moderation_reason="Nội dung 18+",
                file_hash="deadbeef" * 8,
            )
            db.add(doc)
            db.add(models.BlockedDocumentHashDB(
                file_hash="deadbeef" * 8,
                filename="bad_file.docx",
                category="nsfw_explicit",
                reason="Nội dung 18+",
            ))
            db.commit()

            dummy_cache = _DummyCache()
            dummy_cache._mem_set("upload_cooldown:u-q1", json.dumps({"until": time.time() + 600, "reason": "test"}), ttl=600)
            with patch.object(q_mod, "cache", dummy_cache), \
                 patch.object(q_mod, "_lookup_users_map", return_value={"u-q1": {"email": "q1@uth.edu.vn", "fullName": "Q1", "role": "lecturer", "userStatus": "active"}}):
                listed = q_mod.list_quarantine_queue(filter_status="all", user_info={"user_id": "adm", "role": "admin"}, db=db)
                self.assertEqual(len(listed["items"]), 1)
                self.assertTrue(listed["items"][0]["isCooldownActive"])
                self.assertGreater(listed["items"][0]["cooldownRemainingSeconds"], 0)
                self.assertIn("rejectedCount", listed["summary"])

                # decision == "unlock_user" clears cooldown & strikes WITHOUT deleting BlockedDocumentHashDB
                res = q_mod.review_quarantined_document(
                    document_id="tb-q1",
                    payload={"decision": "unlock_user"},
                    user_info={"user_id": "adm", "role": "admin", "email": "admin@quizgen.ai"},
                    db=db,
                )
                self.assertEqual(res["status"], "success")
                still_blocked = db.query(models.BlockedDocumentHashDB).filter(models.BlockedDocumentHashDB.file_hash == "deadbeef" * 8).first()
                self.assertIsNotNone(still_blocked)
        finally:
            db.close()


class TestAdminDynamicPlanRouting(_IsolatedServiceTestCase):
    SVC_DIR = ADMIN_SVC

    def test_system_config_and_users_preserve_custom_plan_codes(self):
        sc = importlib.import_module("src.routers.system_config")
        users = importlib.import_module("src.routers.users")

        merged = sc._merge_upload_policy({
            "tiers": {
                "free": {"max_mb": 15, "max_docs": 3, "burst_2m": 3, "hourly": 10},
                "ULTRA": {"max_mb": 90, "max_docs": 800, "burst_2m": 25, "hourly": 150},
                "OVER_CAP": {"max_mb": 250, "max_docs": 800, "burst_2m": 99, "hourly": 999},
            }
        })
        self.assertIn("ULTRA", merged["tiers"])
        self.assertEqual(merged["tiers"]["ULTRA"]["max_mb"], 90)
        self.assertEqual(merged["tiers"]["OVER_CAP"]["max_mb"], 100)
        self.assertEqual(merged["tiers"]["OVER_CAP"]["burst_2m"], 50)
        self.assertEqual(merged["tiers"]["OVER_CAP"]["hourly"], 500)
        self.assertEqual(users._normalize_granted_plan_tier("ultra"), "ULTRA")
        self.assertEqual(users._normalize_granted_plan_tier("PRO"), "PRO_MONTH")
        self.assertEqual(users._normalize_granted_plan_tier("free"), "FREE")

    def test_system_config_merges_configurable_strike_points(self):
        sc = importlib.import_module("src.routers.system_config")
        merged = sc._merge_upload_policy({
            "moderation": {
                "strike_points_low": 2,
                "strike_points_high": 4,
                "strike_points_critical": 9,
                "cooldown_strike_points": 6,
                "lock_strike_points": 12,
            }
        })
        mod = merged["moderation"]
        self.assertEqual(mod["strike_points_low"], 2)
        self.assertEqual(mod["strike_points_high"], 4)
        self.assertEqual(mod["strike_points_critical"], 9)
        self.assertEqual(mod["cooldown_strike_points"], 6)
        self.assertEqual(mod["lock_strike_points"], 12)


class TestConfigurableStrikeAndPaymentsSot(_IsolatedServiceTestCase):
    SVC_DIR = DOC_SVC

    def test_custom_strike_points_and_payments_plan_single_source_of_truth(self):
        models = importlib.import_module("src.models")
        pc = importlib.import_module("src.policy_config")
        ag = importlib.import_module("src.abuse_guard")

        engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        models.Base.metadata.create_all(bind=engine)
        SessionLocal = sessionmaker(bind=engine)

        with tempfile.TemporaryDirectory() as tmpdir:
            admin_db = Path(tmpdir) / "admin.db"
            payment_db = Path(tmpdir) / "payment.db"
            auth_db = Path(tmpdir) / "auth.db"

            conn_adm = sqlite3.connect(admin_db)
            conn_adm.execute("CREATE TABLE admin_configs (key TEXT PRIMARY KEY, value TEXT, description TEXT, updated_at TEXT)")
            conn_adm.execute("CREATE TABLE admin_audit_logs (id INTEGER PRIMARY KEY AUTOINCREMENT, actor_email TEXT, action TEXT, detail TEXT, severity TEXT, created_at TEXT)")
            policy_payload = {
                "upload_policy": {
                    # Stale legacy tiers block inside system_config MUST lose to payments.plans
                    "tiers": {
                        "PRO_MONTH": {"max_mb": 50, "max_docs": 10, "burst_2m": 5, "hourly": 25},
                    },
                    "moderation": {
                        "strike_points_low": 2,
                        "strike_points_high": 4,
                        "strike_points_critical": 7,
                        "cooldown_strike_points": 6,
                        "cooldown_minutes": 30,
                        "lock_strike_points": 10,
                        "lock_hours": 24,
                    },
                }
            }
            conn_adm.execute("INSERT INTO admin_configs (key, value) VALUES (?, ?)", ("system_master_config", json.dumps(policy_payload)))
            conn_adm.commit()
            conn_adm.close()

            conn_pay = sqlite3.connect(payment_db)
            conn_pay.execute(
                "CREATE TABLE plans (id TEXT PRIMARY KEY, code TEXT, price_vnd INTEGER, max_documents INTEGER, max_upload_mb INTEGER, upload_burst_2m INTEGER, upload_hourly INTEGER)"
            )
            conn_pay.execute(
                "INSERT INTO plans VALUES ('plan_pro_m', 'PRO_MONTH', 99000, 456, 85, 12, 88)"
            )
            conn_pay.commit()
            conn_pay.close()

            conn_auth = sqlite3.connect(auth_db)
            conn_auth.execute("CREATE TABLE users (id TEXT PRIMARY KEY, email TEXT, full_name TEXT, role TEXT, plan_tier TEXT, status TEXT, is_active INTEGER, lock_type TEXT, lock_reason TEXT, locked_until TEXT, locked_at TEXT, updated_at TEXT)")
            conn_auth.execute("CREATE TABLE user_tokens (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT, revoked INTEGER)")
            conn_auth.execute("INSERT INTO users VALUES ('u-2', 'u2@uth.edu.vn', 'User 2', 'lecturer', 'PRO_MONTH', 'active', 1, NULL, NULL, NULL, NULL, NULL)")
            conn_auth.commit()
            conn_auth.close()

            cache = _DummyCache()
            db = SessionLocal()
            try:
                with patch.object(pc, "ADMIN_DB_PATH", str(admin_db)), \
                     patch.object(pc, "PAYMENT_DB_PATH", str(payment_db)), \
                     patch.object(ag, "ADMIN_DB_PATH", str(admin_db)), \
                     patch.object(ag, "AUTH_DB_PATH", str(auth_db)):
                    pc.clear_policy_cache()

                    # payments.plans wins over stale upload_policy.tiers["PRO_MONTH"]
                    pro_pol = pc.get_tier_policy("PRO_MONTH", "lecturer")
                    self.assertEqual(pro_pol["max_mb"], 85)
                    self.assertEqual(pro_pol["max_docs"], 456)
                    self.assertEqual(pro_pol["burst_2m"], 12)
                    self.assertEqual(pro_pol["hourly"], 88)

                    # Configured strike_points_low=2, strike_points_high=4, strike_points_critical=7
                    e_low = ag.record_violation_and_enforce(db, cache, "u-2", "u2@uth.edu.vn", "lecturer", "tb-s1", "s1.docx", "unrelated_junk", "low", "low test")
                    self.assertEqual(e_low["points24h"], 2)
                    self.assertFalse(e_low["locked"])

                    e_high = ag.record_violation_and_enforce(db, cache, "u-2", "u2@uth.edu.vn", "lecturer", "tb-s2", "s2.docx", "unrelated_junk", "high", "high test")
                    self.assertEqual(e_high["points24h"], 6)
                    self.assertEqual(e_high["action"], "upload_cooldown")
                    self.assertFalse(e_high["locked"])

                    e_crit = ag.record_violation_and_enforce(db, cache, "u-2", "u2@uth.edu.vn", "lecturer", "tb-s3", "s3.docx", "nsfw_explicit", "critical", "crit test")
                    self.assertEqual(e_crit["points24h"], 13)
                    self.assertEqual(e_crit["action"], "account_locked")
                    self.assertTrue(e_crit["locked"])
            finally:
                db.close()


if __name__ == "__main__":
    unittest.main()
