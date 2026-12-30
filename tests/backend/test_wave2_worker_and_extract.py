# -*- coding: utf-8 -*-
"""Wave 2 regression tests: worker queue swap/lease/reclaim/submit, bundle alignment, DOCX slots, OCR & batch."""

from __future__ import annotations

import importlib
import io
import json
import sys
import tempfile
import types
import unittest
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi import BackgroundTasks, HTTPException

REPO_ROOT = Path(__file__).resolve().parents[2]
DOC_SRC = REPO_ROOT / "services" / "document-service" / "src"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _load_doc_pkg(pkg_name: str):
    for k in list(sys.modules.keys()):
        if k == pkg_name or k.startswith(f"{pkg_name}."):
            sys.modules.pop(k, None)
    pkg = types.ModuleType(pkg_name)
    pkg.__path__ = [str(DOC_SRC)]
    sys.modules[pkg_name] = pkg
    return pkg


def _cleanup_pkg(pkg_name: str):
    for k in list(sys.modules.keys()):
        if k == pkg_name or k.startswith(f"{pkg_name}."):
            sys.modules.pop(k, None)


class TestWave2WorkerAndExtract(unittest.TestCase):
    def test_swap_commits_db_before_prune_and_stale_keeps_old_vectors(self):
        pkg_name = "doc_w2_swap_test"
        _load_doc_pkg(pkg_name)
        try:
            swap_mod = importlib.import_module(f"{pkg_name}.routers.worker_queue_swap")
            call_order = []

            class _FakeResp:
                status_code = 200
                text = "ok"

            class _FakeClient:
                def __init__(self, *a, **kw):
                    pass

                def __enter__(self):
                    return self

                def __exit__(self, *a):
                    return False

                def post(self, url, headers=None, json=None):
                    call_order.append(("rag_post", url, json))
                    return _FakeResp()

            fake_db = MagicMock()
            fake_db.query.return_value.filter_by.return_value.all.return_value = [("old-c1",)]
            fake_db.commit.side_effect = lambda: call_order.append(("db_commit", "", None))

            fake_job = MagicMock(id="wjob-1", worker_id="w1", lease_token="lt1", run_id="r1", attempts=1, bundle_path=None)
            fake_doc = MagicMock(id="tb-1", name="book.pdf", user_id="u1", total_pages=10, file_path=None)
            fake_wq = MagicMock()
            fake_wq.screen_document_stratified.return_value = {"passed": True}
            fake_wq.httpx.Client = _FakeClient

            with patch.object(swap_mod, "_wq_mod", return_value=fake_wq), \
                 patch.object(swap_mod, "_check_fresh_job_and_doc_validity", return_value=None), \
                 patch.object(swap_mod, "apply_worker_patch_to_slots", return_value=[{"page_number": 1, "text": "Noi dung giao trinh day du tren 20 ky tu.", "images": []}]), \
                 patch.object(swap_mod, "cleanup_worker_artifacts"), \
                 patch.object(swap_mod.cache, "clear_document_cache"):
                out = swap_mod._atomic_zero_downtime_swap_and_moderate(
                    db=fake_db, job=fake_job, doc=fake_doc, slot_results={}, cropped_figures_map={}
                )

            self.assertEqual(out["action"], "upgraded")
            # Ensure db_commit happens BEFORE /prune-except and /index-chunks happens before db_commit
            idx_index = next(i for i, (k, u, _) in enumerate(call_order) if k == "rag_post" and "/index-chunks" in u)
            idx_commit = next(i for i, (k, _, _) in enumerate(call_order) if k == "db_commit")
            idx_prune = next(i for i, (k, u, _) in enumerate(call_order) if k == "rag_post" and "/prune-except" in u)
            self.assertLess(idx_index, idx_commit)
            self.assertLess(idx_commit, idx_prune)
            self.assertEqual(fake_doc.total_pages, 10)  # never shrunk to 1

            # Now simulate stale_before_commit: old vectors must be preserved, no db_commit
            call_order.clear()
            with patch.object(swap_mod, "_wq_mod", return_value=fake_wq), \
                 patch.object(swap_mod, "_check_fresh_job_and_doc_validity", side_effect=[None, "lease_expired"]), \
                 patch.object(swap_mod, "apply_worker_patch_to_slots", return_value=[{"page_number": 1, "text": "Noi dung giao trinh day du tren 20 ky tu.", "images": []}]), \
                 patch.object(swap_mod, "cleanup_worker_artifacts"):
                with self.assertRaises(swap_mod.StaleWorkerSubmitError):
                    swap_mod._atomic_zero_downtime_swap_and_moderate(
                        db=fake_db, job=fake_job, doc=fake_doc, slot_results={}, cropped_figures_map={}
                    )
            self.assertFalse(any(k == "db_commit" for k, _, _ in call_order))
            prune_calls = [p for k, u, p in call_order if k == "rag_post" and "/prune-except" in u]
            self.assertEqual(len(prune_calls), 1)
            self.assertEqual(prune_calls[0]["keep_ids"], ["old-c1"])
        finally:
            _cleanup_pkg(pkg_name)

    def test_heartbeat_rejects_empty_lease_and_wrong_worker(self):
        pkg_name = "doc_w2_hb_test"
        _load_doc_pkg(pkg_name)
        try:
            api = importlib.import_module(f"{pkg_name}.routers.worker_queue_api")
            fake_job = MagicMock(id="wjob-1", status="claimed", worker_id="wrk-A", lease_token="tok-real", document_id="tb-1", run_id="r1")
            fake_db = MagicMock()
            fake_db.execute.return_value.scalar_one_or_none.return_value = fake_job
            fake_node = MagicMock()

            with patch.object(api, "_verify_worker_token", return_value=MagicMock()), \
                 patch.object(api, "_upsert_worker_node", return_value=fake_node):
                r_empty = api.worker_heartbeat(
                    payload=api.WorkerHeartbeatRequest(worker_id="wrk-A", current_job_id="wjob-1", lease_token=""),
                    x_worker_token="t", db=fake_db,
                )
                r_wrong_w = api.worker_heartbeat(
                    payload=api.WorkerHeartbeatRequest(worker_id="wrk-B", current_job_id="wjob-1", lease_token="tok-real"),
                    x_worker_token="t", db=fake_db,
                )
                self.assertTrue(r_empty["abortCurrentJob"])
                self.assertTrue(r_wrong_w["abortCurrentJob"])
                self.assertEqual(r_empty["abortReason"], "job_cancelled_or_lease_lost")
        finally:
            _cleanup_pkg(pkg_name)

    def test_reclaim_expired_leases_skips_concurrent_completion(self):
        pkg_name = "doc_w2_reclaim_test"
        _load_doc_pkg(pkg_name)
        try:
            helpers = importlib.import_module(f"{pkg_name}.routers.worker_queue_helpers")
            fake_job = MagicMock(id="wjob-1", document_id="tb-1", run_id="r1", attempts=1, max_attempts=3)
            fake_doc = MagicMock(active_run_id="r1", worker_status="completed")
            fake_db = MagicMock()
            fake_db.bind = None
            fake_db.execute.return_value.scalars.return_value.all.return_value = [fake_job]
            fake_db.query.return_value.filter.return_value.update.return_value = 0  # completed concurrently!

            with patch.object(helpers, "_get_worker_policy", return_value={"lease_ttl": 65, "max_attempts": 3, "auto_retry_on_fail": True}):
                helpers._reclaim_expired_leases(fake_db)

            # Must NOT touch doc.worker_status or commit when conditional update matched 0 rows
            self.assertEqual(fake_doc.worker_status, "completed")
            fake_db.commit.assert_not_called()
        finally:
            _cleanup_pkg(pkg_name)

    def test_submit_returns_202_with_background_tasks_and_cleans_on_bad_zip(self):
        pkg_name = "doc_w2_submit_test"
        _load_doc_pkg(pkg_name)
        try:
            sub = importlib.import_module(f"{pkg_name}.routers.worker_queue_submit")
            future_exp = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(minutes=5)
            fake_job = MagicMock(id="wjob-1", status="claimed", worker_id="wrk-A", lease_token="lt1", lease_expires_at=future_exp, document_id="tb-1", run_id="r1")
            fake_doc = MagicMock(id="tb-1", status="ready", active_run_id="r1", worker_status="processing")
            fake_node = MagicMock(current_job_id="wjob-1", current_doc_id="tb-1", current_doc_name="book.pdf", current_progress=80)
            fake_db = MagicMock()
            fake_db.execute.return_value.scalar_one_or_none.side_effect = [fake_job, fake_doc, fake_node]

            bad_zip = MagicMock()
            bad_zip.file = io.BytesIO(b"not a zip")
            with patch.object(sub, "_verify_worker_token", return_value=MagicMock()), \
                 patch.object(sub, "_get_worker_policy", return_value={"lease_ttl": 65, "max_attempts": 3, "auto_retry_on_fail": True}), \
                 patch.object(sub.cache, "is_run_stale_or_cancelled", return_value=False):
                with self.assertRaises(HTTPException) as ctx:
                    sub.worker_submit_result_bundle(
                        job_id="wjob-1", background_tasks=BackgroundTasks(),
                        worker_id="wrk-A", lease_token="lt1", result_zip=bad_zip,
                        x_worker_token="t", db=fake_db,
                    )
            self.assertEqual(ctx.exception.status_code, 400)
            self.assertEqual(fake_doc.worker_status, "failed")
            self.assertIsNone(fake_node.current_job_id)

            # Valid zip with BackgroundTasks returns HTTP 202
            zbuf = io.BytesIO()
            with zipfile.ZipFile(zbuf, "w") as zf:
                zf.writestr("results.json", json.dumps({"slots": {}}))
            good_zip = MagicMock()
            good_zip.file = io.BytesIO(zbuf.getvalue())
            fake_db2 = MagicMock()
            fake_job2 = MagicMock(id="wjob-2", status="claimed", worker_id="wrk-A", lease_token="lt2", lease_expires_at=future_exp, document_id="tb-2", run_id="r2")
            fake_doc2 = MagicMock(id="tb-2", status="ready", active_run_id="r2", worker_status="processing")
            fake_node2 = MagicMock(current_job_id="wjob-2")
            fake_db2.execute.return_value.scalar_one_or_none.side_effect = [fake_job2, fake_doc2, fake_node2]
            bg = BackgroundTasks()
            with patch.object(sub, "_verify_worker_token", return_value=MagicMock()), \
                 patch.object(sub, "_get_worker_policy", return_value={"lease_ttl": 65, "max_attempts": 3, "auto_retry_on_fail": True}), \
                 patch.object(sub.cache, "is_run_stale_or_cancelled", return_value=False):
                resp = sub.worker_submit_result_bundle(
                    job_id="wjob-2", background_tasks=bg,
                    worker_id="wrk-A", lease_token="lt2", result_zip=good_zip,
                    x_worker_token="t", db=fake_db2,
                )
            self.assertEqual(resp.status_code, 202)
            self.assertEqual(fake_job2.stage, "finalizing_swap")
            self.assertEqual(len(bg.tasks), 1)
        finally:
            _cleanup_pkg(pkg_name)

    def test_pdf_bundle_aligns_sparse_page_numbers(self):
        pkg_name = "doc_w2_bb_test"
        _load_doc_pkg(pkg_name)
        try:
            bb = importlib.import_module(f"{pkg_name}.bundle_builder")
            accessed_indices = []

            class _FakePage:
                def __init__(self, idx):
                    self.idx = idx
                    self.rect = types.SimpleNamespace(width=600, height=800)

                def get_images(self, full=False):
                    return [(1,)]

                def get_text(self, mode):
                    return {}

                def get_pixmap(self, matrix=None, alpha=False, annots=False):
                    return types.SimpleNamespace(tobytes=lambda fmt: f"p{self.idx + 1}".encode())

            class _FakeDoc:
                def __len__(self):
                    return 5

                def __getitem__(self, idx):
                    accessed_indices.append(idx)
                    return _FakePage(idx)

                def close(self):
                    pass

            sparse_pages = [{"page_number": 4, "text": "Trang bon co noi dung dai de kiem tra anh xa dung trang PDF.", "images": []}]
            with patch.object(bb, "fitz", types.SimpleNamespace(open=lambda **kw: _FakeDoc(), Matrix=lambda a, b: None)):
                _, slots = bb._extract_pdf_hard_page_slots(b"%PDF", sparse_pages)
            self.assertEqual(accessed_indices, [3])  # page_number=4 -> doc[3], NOT doc[0]
            self.assertEqual(slots[0]["blob"], b"p4")
        finally:
            _cleanup_pkg(pkg_name)

    def test_docx_relative_media_path_and_no_midword_split(self):
        pkg_name = "doc_w2_docx_test"
        _load_doc_pkg(pkg_name)
        try:
            dbx = importlib.import_module(f"{pkg_name}.bundle_builder_docx")
            # Build minimal DOCX with ../word/media/image1.wmf target
            zbuf = io.BytesIO()
            with zipfile.ZipFile(zbuf, "w") as zf:
                zf.writestr(
                    "word/_rels/document.xml.rels",
                    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                    '<Relationship Id="rId1" Target="../word/media/eq1.wmf"/></Relationships>',
                )
                zf.writestr(
                    "word/document.xml",
                    '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
                    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                    '<w:body><w:p><w:r><w:t>Công thức đạo hàm của hàm số một biến thực là</w:t></w:r>'
                    '<w:r><w:object><v:imagedata xmlns:v="urn:schemas-microsoft-com:vml" r:id="rId1"/></w:object></w:r>'
                    '</w:p></w:body></w:document>',
                )
                zf.writestr("word/media/eq1.wmf", b"x" * 600)
            slots = dbx._extract_docx_ordered_media_slots(zbuf.getvalue())
            self.assertEqual(len(slots), 1)
            self.assertEqual(slots[0]["kind"], "mathtype_wmf")

            pages = [{"page_number": 1, "text": "Công thức đạo hàm của hàm số một biến thực là rất quan trọng trong giải tích.\nĐoạn tiếp theo."}]
            slot_inj = [{
                "slotId": "docx_s001", "paraIdx": 0, "probeOccurrence": 0,
                "anchorContext": "Công thức đạo hàm của hàm số một biến thực là rất quan trọng trong giải tích.",
            }]
            out_pages = dbx._inject_docx_slots_into_pages(pages, slot_inj)
            txt = out_pages[0]["text"]
            self.assertIn("giải tích.\n[[MEDIA_SLOT:docx_s001]]\nĐoạn tiếp theo.", txt)
        finally:
            _cleanup_pkg(pkg_name)

    def test_batch_candidates_exclude_awaiting_lineage_confirm_and_ocr_pass2(self):
        pkg_name = "doc_w2_misc_test"
        _load_doc_pkg(pkg_name)
        try:
            brc = importlib.import_module(f"{pkg_name}.batch_reprocess_candidates")
            self.assertIn("awaiting_lineage_confirm", brc._EXCLUDED_BATCH_STATUSES)

            ocr_src = (DOC_SRC / "ocr_helper_engines.py").read_text(encoding="utf-8")
            self.assertIn("int(best_score[0]) >= 8", ocr_src)

            worker_src = (DOC_SRC / "worker_kit" / "quizgen_worker.py").read_text(encoding="utf-8")
            self.assertNotIn("else (existing_hint or joined_ocr)", worker_src)
            self.assertIn("abs(bx[1] - ly0) <= 120", worker_src)
            self.assertIn("OCR engine unavailable for full_page_replace slots", worker_src)
        finally:
            _cleanup_pkg(pkg_name)


if __name__ == "__main__":
    unittest.main()
