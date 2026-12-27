# -*- coding: utf-8 -*-
"""
Đợt C2 — Bộ test kiểm định Bước 1 (Containment near-dup, awaiting_lineage_confirm, resolve-similar,
gom thẻ Đời sách v1/v2, quota theo Đời sách, đồng bộ chia sẻ/xóa/promote sibling, UUID ID, zh-tw, Quanta doc.*).
"""

from __future__ import annotations

import asyncio
import importlib
import json
import os
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

try:
    from jose import jwt
except ImportError:
    import jwt

REPO_ROOT = Path(__file__).resolve().parents[2]
SERVICES_DIR = REPO_ROOT / "services"
AI_SERVICE_DIR = SERVICES_DIR / "ai-service"
SHARED_DIR = REPO_ROOT / "shared"
TEST_SECRET = "quizgen-c2-test-secret-2026"

for _p in (str(REPO_ROOT), str(SHARED_DIR), str(AI_SERVICE_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def _load_pkg(pkg_name: str, service_dir: Path, submod: str = "main"):
    pkg = types.ModuleType(pkg_name)
    pkg.__path__ = [str(service_dir / "src")]
    pkg.__package__ = pkg_name
    sys.modules[pkg_name] = pkg
    return importlib.import_module(f"{pkg_name}.{submod}")


def _cleanup_pkg(pkg_name: str) -> None:
    db_mod = sys.modules.get(f"{pkg_name}.database")
    if db_mod is not None and hasattr(db_mod, "engine"):
        try:
            db_mod.engine.dispose()
        except Exception:
            pass
    for k in list(sys.modules.keys()):
        if k == pkg_name or k.startswith(f"{pkg_name}."):
            sys.modules.pop(k, None)
    # Also drop any bare `database` / `models` modules cached by relative fallback imports
    if pkg_name == "c2_doc_svc":
        for bare in ("database", "models", "auth", "cache", "text_fingerprint", "policy_config"):
            sys.modules.pop(bare, None)


def _make_tok(uid: str, email: str, role: str = "lecturer") -> str:
    return jwt.encode({"id": uid, "email": email, "role": role, "sub": email}, TEST_SECRET, algorithm="HS256")


def _make_page_text(idx: int) -> str:
    return (
        f"Chương {idx}: Phân tích cấu trúc dữ liệu và giải thuật nâng cao trong kỹ thuật phần mềm hiện đại. "
        f"Mục tiêu bài học số {idx} trình bày định lý hội tụ, độ phức tạp thời gian O(n log n), "
        f"cây cân bằng đỏ đen, bảng băm mở rộng và phương pháp quy hoạch động tối ưu hóa bộ nhớ cho hệ thống lớn {idx}. "
        f"Sinh viên cần nắm vững cách chứng minh tính đúng đắn bằng bất biến vòng lặp và phân tích khấu hao ở chương {idx}."
    )


class TestDotC2Fingerprinting(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pkg = "c2_fp_pkg"
        cls.fp = _load_pkg(cls.pkg, SERVICES_DIR / "document-service", "text_fingerprint")

    @classmethod
    def tearDownClass(cls):
        _cleanup_pkg(cls.pkg)

    def test_01_containment_catches_2_3_4_pages_plus_1_page(self):
        for base_pages in (2, 3, 4):
            base_text = "\n\n".join(_make_page_text(i) for i in range(1, base_pages + 1))
            plus_one_text = base_text + "\n\n" + _make_page_text(base_pages + 100)
            fp_a = self.fp.build_text_fingerprint(base_text)
            fp_b = self.fp.build_text_fingerprint(plus_one_text)
            cmp_res = self.fp.compare_text_fingerprints(
                fp_a, fp_b, simhash_threshold_pct=85.0, shingle_threshold_pct=75.0, containment_threshold_pct=70.0
            )
            self.assertTrue(cmp_res["matched"], f"Failed for {base_pages}+1 pages: {cmp_res}")
            self.assertGreaterEqual(cmp_res["containment_pct"], 85.0)
            self.assertGreaterEqual(cmp_res["effective_similarity_pct"], 85.0)

    def test_02_short_text_guard_prevents_false_positives(self):
        short_fp = self.fp.build_text_fingerprint("Đoạn văn ngắn chưa đủ 150 ký tự.")
        self.assertEqual(short_fp["simhash"], "")
        self.assertEqual(short_fp["shingles"], "")

    def test_03_v1_legacy_shingle_list_still_compatible(self):
        base_text = "\n\n".join(_make_page_text(i) for i in range(1, 3))
        fp_v2 = self.fp.build_text_fingerprint(base_text)
        parsed = json.loads(fp_v2["shingles"])
        self.assertEqual(parsed["v"], 2)
        legacy_fp = {"simhash": fp_v2["simhash"], "shingles": json.dumps(parsed["hashes"])}
        cmp_res = self.fp.compare_text_fingerprints(legacy_fp, fp_v2)
        self.assertTrue(cmp_res["matched"])
        self.assertEqual(cmp_res["containment_pct"], 100.0)


class TestDotC2DocumentService(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="c2_doc_"))
        cls.pkg = "c2_doc_svc"
        cls.prev_env = {}
        env_updates = {
            "DATABASE_URL": f"sqlite:///{(cls.tmp / 'docs.db').as_posix()}",
            "SECRET_KEY": TEST_SECRET,
            "ENVIRONMENT": "testing",
            "REDIS_HOST": "127.0.0.1",
            "REDIS_PORT": "16399",
            "STORAGE_DIR": str(cls.tmp / "storage"),
            "QUARANTINE_DIR": str(cls.tmp / "quarantine"),
            "EXTRACTED_IMAGES_DIR": str(cls.tmp / "images"),
            "TMP_UPLOAD_DIR": str(cls.tmp / "tmp"),
        }
        for k, v in env_updates.items():
            cls.prev_env[k] = os.environ.get(k)
            os.environ[k] = v
        cls.main = _load_pkg(cls.pkg, SERVICES_DIR / "document-service", "main")
        cls.db_mod = sys.modules[f"{cls.pkg}.database"]
        cls.models = sys.modules[f"{cls.pkg}.models"]
        cls.fp = sys.modules[f"{cls.pkg}.text_fingerprint"]
        cls.dedup = sys.modules[f"{cls.pkg}.routers.lineage_dedup"]
        cls.quar = sys.modules[f"{cls.pkg}.routers.quarantine"]
        cls.db_mod.Base.metadata.create_all(bind=cls.db_mod.engine)
        cls.main.cache.is_connected = False
        cls.main.cache.client = None
        cls.client = TestClient(cls.main.app)

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        _cleanup_pkg(cls.pkg)
        for k, v in cls.prev_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.main.cache.is_connected = False
        self.main.cache.client = None
        self.main.cache._memory_store.clear()
        with self.db_mod.SessionLocal() as db:
            db.query(self.models.DocumentChunkDB).delete(synchronize_session=False)
            db.query(self.models.DocumentChapterDB).delete(synchronize_session=False)
            db.query(self.models.DocumentReportDB).delete(synchronize_session=False)
            db.query(self.models.WorkerUpgradeJobDB).delete(synchronize_session=False)
            db.query(self.models.DocumentDB).delete(synchronize_session=False)
            db.commit()

    def _seed_doc(self, **kw):
        p = self.tmp / f"{kw['id']}.pdf"
        p.write_bytes(b"%PDF-1.4\n%fake\n")
        defaults = dict(
            file_path=str(p),
            file_size="120 KB",
            file_hash=f"hash_{kw['id']}",
            total_pages=3,
            chapters_count=2,
            status="ready",
            progress=100,
            lineage_id=kw.get("lineage_id") or kw["id"],
            version_number=1,
            is_active_version=1,
            is_shared=0,
            sharing_scope="private",
        )
        defaults.update(kw)
        with self.db_mod.SessionLocal() as db:
            db.add(self.models.DocumentDB(**defaults))
            db.commit()
        return p

    def test_04_policy_thresholds_respected_no_hardcoded_92_85(self):
        base_text = "\n\n".join(_make_page_text(i) for i in range(1, 3))
        new_text = base_text + "\n\n" + _make_page_text(99)
        fp_base = self.fp.build_text_fingerprint(base_text)
        self._seed_doc(id="tb-old", user_id="u1", name="Goc.docx", text_simhash=fp_base["simhash"], text_shingles=fp_base["shingles"])
        self._seed_doc(id="tb-new", user_id="u1", name="Moi_ThemTrang.pdf", status="screening", progress=15, text_simhash=None, text_shingles=None)
        new_file = self.tmp / "tb-new.pdf"
        try:
            import fitz
            pdf_obj = fitz.open()
            pg = pdf_obj.new_page()
            pg.insert_text((50, 72), new_text)
            new_file.write_bytes(pdf_obj.tobytes())
            pdf_obj.close()
        except Exception:
            pass
        with (
            mock.patch.object(self.main, "check_structural_gate", return_value={"passed": True}),
            mock.patch.object(self.main, "screen_fast_pre_ocr_gate", return_value={"passed": True, "profile": {"total_chars": len(new_text)}}),
            mock.patch.object(self.main, "screen_embedded_images_safety", return_value={"passed": True}),
            mock.patch.object(self.main, "get_moderation_policy", return_value={"simhash_threshold_pct": 85, "shingle_threshold_pct": 75, "containment_threshold_pct": 70}),
            mock.patch.object(self.main.DocumentParser, "parse_pdf", return_value=[{"page_number": 1, "text": new_text, "images": []}]),
        ):
            self.main.process_document_pipeline("tb-new", str(new_file), "Moi_ThemTrang.pdf", "pdf", "u1", skip_ai_metadata=True, skip_screening=False, skip_visual_confirm=True)
        with self.db_mod.SessionLocal() as db:
            d = db.query(self.models.DocumentDB).filter_by(id="tb-new").first()
            self.assertEqual(d.status, "awaiting_lineage_confirm")
            self.assertTrue(new_file.exists(), "Physical file MUST NOT be unlinked when paused!")
            meta = json.loads(d.similar_meta_json)
            self.assertEqual(meta["matchedDocId"], "tb-old")
            self.assertGreaterEqual(meta["containmentPct"], 85.0)
            self.assertEqual(meta["nextVersionNumber"], 2)

    def test_05_backfill_legacy_null_fingerprint_and_pick_highest_score(self):
        t_a = "\n\n".join(_make_page_text(i) for i in range(1, 3))
        t_b = "\n\n".join(_make_page_text(i) for i in range(1, 5))
        self._seed_doc(id="tb-legacy", user_id="u1", name="LegacyNoFp.pdf", text_simhash=None, text_shingles=None)
        with self.db_mod.SessionLocal() as db:
            db.add(self.models.DocumentChunkDB(id="ck-1", document_id="tb-legacy", page_number=1, chapter="C1", char_count=len(t_a), text_snippet=t_a))
            db.commit()
        fp_b = self.fp.build_text_fingerprint(t_b)
        with self.db_mod.SessionLocal() as db:
            hit = self.dedup.find_best_similar_document(
                db, document_id="tb-cand", text_fp=fp_b, user_id="u1", user_email="u1@uth.edu.vn",
                user_role="lecturer", cur_lineage="tb-cand", sim_thr=85.0, sh_thr=75.0, cont_thr=70.0,
                auth_db_path="", new_page_count=4,
            )
            self.assertIsNotNone(hit)
            self.assertEqual(hit["matchedDocId"], "tb-legacy")
            refreshed = db.query(self.models.DocumentDB).filter_by(id="tb-legacy").first()
            self.assertTrue(refreshed.text_simhash)

    def test_06_resolve_similar_attach_lineage_and_403_non_owner_and_409_double_click(self):
        self._seed_doc(id="tb-root", user_id="u1", name="SachGoc.docx", is_shared=1, sharing_scope="department")
        sim = {
            "matchedDocId": "tb-root", "matchedDocName": "SachGoc.docx", "matchedLineageId": "tb-root",
            "matchedVersionNumber": 1, "nextVersionNumber": 2, "similarityPct": 93.2, "containmentPct": 93.2,
            "jaccardPct": 70.0, "simhashPct": 88.0, "matchedPageCount": 3, "newPageCount": 4,
            "isSameOwner": True, "matchedIsShared": True,
        }
        self._seed_doc(id="tb-pend", user_id="u1", name="SachMoi.pdf", status="awaiting_lineage_confirm", progress=55, similar_meta_json=json.dumps(sim))
        self._seed_doc(id="tb-other-pend", user_id="u2", name="CuaU2.pdf", status="awaiting_lineage_confirm", progress=55, similar_meta_json=json.dumps({**sim, "isSameOwner": False}))

        # u2 CANNOT attach to u1's lineage -> 403
        r403 = self.client.post(
            "/documents/tb-other-pend/resolve-similar",
            json={"action": "attach_lineage"},
            headers={"Authorization": f"Bearer {_make_tok('u2', 'u2@uth.edu.vn')}"},
        )
        self.assertEqual(r403.status_code, 403)

        # u1 attaches -> v2 in tb-root lineage, kept private while processing
        with mock.patch.object(self.main, "process_document_pipeline"):
            r_ok = self.client.post(
                "/documents/tb-pend/resolve-similar",
                json={"action": "attach_lineage", "version_note": "Thêm 1 trang"},
                headers={"Authorization": f"Bearer {_make_tok('u1', 'u1@uth.edu.vn')}"},
            )
        self.assertEqual(r_ok.status_code, 200)
        body = r_ok.json()
        self.assertEqual(body["lineageId"], "tb-root")
        self.assertEqual(body["versionNumber"], 2)
        with self.db_mod.SessionLocal() as db:
            v2 = db.query(self.models.DocumentDB).filter_by(id="tb-pend").first()
            self.assertEqual(v2.is_shared, 0)
            self.assertEqual(v2.is_active_version, 0)
            self.assertEqual(v2.version_note, "Thêm 1 trang")

        # Double click -> 409
        r409 = self.client.post(
            "/documents/tb-pend/resolve-similar",
            json={"action": "attach_lineage"},
            headers={"Authorization": f"Bearer {_make_tok('u1', 'u1@uth.edu.vn')}"},
        )
        self.assertEqual(r409.status_code, 409)

    def test_07_resolve_similar_keep_independent(self):
        self._seed_doc(id="tb-root2", user_id="u1", name="Goc2.pdf")
        sim = {"matchedDocId": "tb-root2", "matchedDocName": "Goc2.pdf", "matchedLineageId": "tb-root2", "matchedVersionNumber": 1, "nextVersionNumber": 2, "similarityPct": 82.0}
        self._seed_doc(id="tb-ind", user_id="u1", name="DocLap.pdf", status="awaiting_lineage_confirm", similar_meta_json=json.dumps(sim))
        with mock.patch.object(self.main, "process_document_pipeline"):
            r = self.client.post(
                "/documents/tb-ind/resolve-similar",
                json={"action": "keep_independent"},
                headers={"Authorization": f"Bearer {_make_tok('u1', 'u1@uth.edu.vn')}"},
            )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["lineageId"], "tb-ind")
        self.assertEqual(r.json()["versionNumber"], 1)

    def test_08_resolve_similar_discard_deletes_file_and_returns_existing(self):
        self._seed_doc(id="tb-exist", user_id="u1", name="Exist.pdf")
        sim = {"matchedDocId": "tb-exist", "matchedDocName": "Exist.pdf", "matchedLineageId": "tb-exist", "matchedVersionNumber": 1, "nextVersionNumber": 2, "similarityPct": 90.0}
        p_tmp = self._seed_doc(id="tb-disc", user_id="u1", name="Disc.pdf", status="awaiting_lineage_confirm", similar_meta_json=json.dumps(sim))
        r = self.client.post(
            "/documents/tb-disc/resolve-similar",
            json={"action": "discard_use_existing"},
            headers={"Authorization": f"Bearer {_make_tok('u1', 'u1@uth.edu.vn')}"},
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["existingDocId"], "tb-exist")
        self.assertFalse(p_tmp.exists())
        with self.db_mod.SessionLocal() as db:
            self.assertIsNone(db.query(self.models.DocumentDB).filter_by(id="tb-disc").first())

    def test_09_get_documents_group_by_lineage_true_and_false(self):
        self._seed_doc(id="tb-v1", user_id="u1", name="Sach.pdf", lineage_id="tb-v1", version_number=1, is_active_version=0)
        self._seed_doc(id="tb-v2", user_id="u1", name="Sach_v2.pdf", lineage_id="tb-v1", version_number=2, is_active_version=1)
        self._seed_doc(id="tb-v3", user_id="u1", name="Sach_v3.pdf", lineage_id="tb-v1", version_number=3, is_active_version=0, status="awaiting_lineage_confirm", progress=55, similar_meta_json=json.dumps({"matchedDocId": "tb-v2", "similarityPct": 91.0}))

        r_grp = self.client.get("/documents?scope=my&user_id=u1&group_by_lineage=true")
        self.assertEqual(r_grp.status_code, 200)
        items = r_grp.json()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["id"], "tb-v2")
        self.assertEqual(items[0]["versionCount"], 3)
        self.assertEqual(items[0]["latestVersionNumber"], 3)
        self.assertEqual(items[0]["pendingVersion"]["id"], "tb-v3")

        r_raw = self.client.get("/documents?scope=my&user_id=u1&group_by_lineage=false")
        self.assertEqual(len(r_raw.json()), 3)

    def test_10_scope_shared_strictly_ready_only(self):
        self._seed_doc(id="tb-sh-ok", user_id="u1", name="Ready.pdf", is_shared=1, status="ready")
        for st in ("uploading", "extracting", "embedding", "error", "awaiting_lineage_confirm"):
            self._seed_doc(id=f"tb-sh-{st}", user_id="u1", name=f"{st}.pdf", is_shared=1, status=st)
        r = self.client.get("/documents?scope=shared")
        self.assertEqual(r.status_code, 200)
        ids = [x["id"] for x in r.json()]
        self.assertEqual(ids, ["tb-sh-ok"])

    def test_11_quota_counts_distinct_lineages_not_versions(self):
        self._seed_doc(id="tb-q1", user_id="u1", name="Q_v1.pdf", lineage_id="tb-q1", version_number=1, is_active_version=0)
        self._seed_doc(id="tb-q2", user_id="u1", name="Q_v2.pdf", lineage_id="tb-q1", version_number=2, is_active_version=0)
        self._seed_doc(id="tb-q3", user_id="u1", name="Q_v3.pdf", lineage_id="tb-q1", version_number=3, is_active_version=1)
        with self.db_mod.SessionLocal() as db:
            self.assertEqual(self.dedup.count_distinct_user_lineages(db, ["u1"]), 1)

    def test_12_revoke_share_syncs_all_lineage_siblings(self):
        self._seed_doc(id="tb-s1", user_id="u1", name="S_v1.pdf", lineage_id="tb-s1", version_number=1, is_active_version=0, is_shared=1, sharing_scope="department")
        self._seed_doc(id="tb-s2", user_id="u1", name="S_v2.pdf", lineage_id="tb-s1", version_number=2, is_active_version=1, is_shared=1, sharing_scope="department")
        r = self.client.post(
            "/documents/tb-s2/share",
            json={"isShared": False},
            headers={"Authorization": f"Bearer {_make_tok('u1', 'u1@uth.edu.vn')}"},
        )
        self.assertEqual(r.status_code, 200)
        with self.db_mod.SessionLocal() as db:
            s1 = db.query(self.models.DocumentDB).filter_by(id="tb-s1").first()
            s2 = db.query(self.models.DocumentDB).filter_by(id="tb-s2").first()
            self.assertEqual(s1.is_shared, 0)
            self.assertEqual(s1.sharing_scope, "private")
            self.assertEqual(s2.is_shared, 0)

    def test_13_delete_version_promotes_sibling_and_delete_lineage_wipes_all(self):
        self._seed_doc(id="tb-d1", user_id="u1", name="D_v1.pdf", lineage_id="tb-d1", version_number=1, is_active_version=0)
        self._seed_doc(id="tb-d2", user_id="u1", name="D_v2.pdf", lineage_id="tb-d1", version_number=2, is_active_version=1)
        hdr = {"Authorization": f"Bearer {_make_tok('u1', 'u1@uth.edu.vn')}"}
        r_del_v2 = self.client.delete("/documents/tb-d2?scope=version", headers=hdr)
        self.assertEqual(r_del_v2.status_code, 200)
        self.assertEqual(r_del_v2.json().get("promotedDocumentId"), "tb-d1")
        with self.db_mod.SessionLocal() as db:
            v1 = db.query(self.models.DocumentDB).filter_by(id="tb-d1").first()
            self.assertEqual(v1.is_active_version, 1)

        # Reject purge via quarantine promotes sibling too
        self._seed_doc(id="tb-d3", user_id="u1", name="D_v3.pdf", lineage_id="tb-d1", version_number=3, is_active_version=1, status="quarantined")
        with self.db_mod.SessionLocal() as db:
            doc_d3 = db.query(self.models.DocumentDB).filter_by(id="tb-d3").first()
            self.dedup.promote_healthy_sibling(db, doc_d3)
            db.commit()
            self.assertEqual(db.query(self.models.DocumentDB).filter_by(id="tb-d1").first().is_active_version, 1)

        # Delete entire lineage
        r_lin = self.client.delete("/documents/tb-d1?scope=lineage", headers=hdr)
        self.assertEqual(r_lin.status_code, 200)
        self.assertIn("tb-d1", r_lin.json()["deletedIds"])
        self.assertIn("tb-d3", r_lin.json()["deletedIds"])
        with self.db_mod.SessionLocal() as db:
            self.assertEqual(db.query(self.models.DocumentDB).count(), 0)

    def test_14_uuid_id_never_reused_and_zh_tw_preserved(self):
        tmp_up = self.tmp / "up.pdf"
        tmp_up.write_bytes(b"%PDF-1.4\nhello world content for uuid test\n")
        with mock.patch.object(self.main, "_check_structural_gate_file", return_value={"ok": True, "passed": True}):
            res = self.main._finalize_upload_from_disk_sync(
                tmp_path=tmp_up, total_bytes=tmp_up.stat().st_size, file_hash="h-uuid-1",
                filename="TraditionalCN.pdf", ext="pdf", user_id="u1", real_role="lecturer",
                caller_email="u1@uth.edu.vn", scan_language="zh-tw", parent_document_id=None, version_note=None,
                max_bytes=50 * 1024 * 1024, max_pdf_pages=2000,
            )
        self.assertRegex(res["doc_id"], r"^tb-[0-9a-f]{10}$")
        self.assertEqual(res["clean_scan_lang"], "zh-tw")


class TestDotC2QuantaDocs(unittest.TestCase):
    def test_15_quanta_doc_list_exposes_lineage_fields(self):
        from src.quanta_v3.executors import docs_exec
        fake_rows = [{
            "id": "tb-abc", "name": "GT.pdf", "userId": "u1", "totalPages": 10, "chaptersCount": 3,
            "status": "ready", "isShared": False, "lineageId": "tb-root", "versionNumber": 2,
            "versionCount": 2, "isActiveVersion": True, "pendingVersion": {"id": "tb-v3", "status": "awaiting_lineage_confirm"},
        }]
        with mock.patch.object(docs_exec, "http_get_json", new=mock.AsyncMock(return_value=fake_rows)):
            res = asyncio.run(docs_exec.exec_doc_list({"scope": "documents", "include_shared": False}, {"userId": "u1", "userEmail": "u1@uth.edu.vn"}, "xem sách"))
        self.assertTrue(res["ok"])
        item = res["items"][0]
        self.assertEqual(item["lineageId"], "tb-root")
        self.assertEqual(item["versionNumber"], 2)
        self.assertEqual(item["versionCount"], 2)
        self.assertEqual(item["pendingVersion"]["id"], "tb-v3")

    def test_16_quanta_doc_manage_resolve_similar_and_delete_lineage(self):
        from src.quanta_v3.executors import docs_exec
        doc_row = {"id": "tb-p1", "name": "Sach.pdf", "userId": "u1", "status": "awaiting_lineage_confirm", "isShared": False}
        with (
            mock.patch.object(docs_exec, "http_get_json", new=mock.AsyncMock(return_value=doc_row)),
            mock.patch.object(docs_exec, "http_json_with_status", new=mock.AsyncMock(return_value={"ok": True, "data": {"ok": True, "lineageId": "tb-root", "versionNumber": 2}})) as m_http,
        ):
            r1 = asyncio.run(docs_exec.exec_doc_manage(
                {"action": "resolve_similar", "documentId": "tb-p1", "resolveAction": "attach_lineage"},
                {"userId": "u1", "userEmail": "u1@uth.edu.vn", "userRole": "lecturer"},
                "ghép vào đời sách",
            ))
            self.assertTrue(r1["ok"])
            self.assertIn("/resolve-similar", m_http.call_args.args[1])

            r2 = asyncio.run(docs_exec.exec_doc_manage(
                {"action": "delete", "documentId": "tb-p1", "deleteScope": "lineage"},
                {"userId": "u1", "userEmail": "u1@uth.edu.vn", "userRole": "lecturer"},
                "xóa cả đời sách",
            ))
            self.assertTrue(r2["ok"])
            self.assertEqual(m_http.call_args.kwargs.get("params"), {"scope": "lineage"})


if __name__ == "__main__":
    unittest.main()
