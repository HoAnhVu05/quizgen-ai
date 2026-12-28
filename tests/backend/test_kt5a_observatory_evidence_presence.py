# -*- coding: utf-8 -*-
"""KT-5A backend unit & integration tests (real SQLite + real DOCX/PDF binaries)."""

from __future__ import annotations

import asyncio
import base64
import io
import sys
import tempfile
import unittest
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _load_isolated_service(service_dir: str, modules: list[str]):
    svc_root = str(REPO_ROOT / "services" / service_dir)
    saved = {k: v for k, v in sys.modules.items() if k == "src" or k.startswith("src.")}
    for k in list(saved):
        sys.modules.pop(k, None)
    sys.path.insert(0, svc_root)
    try:
        loaded = {m: __import__(m, fromlist=["*"]) for m in modules}
        return loaded
    finally:
        if svc_root in sys.path:
            sys.path.remove(svc_root)
        for k in list(sys.modules):
            if k == "src" or k.startswith("src."):
                sys.modules.pop(k, None)
        sys.modules.update(saved)


class TestKT5AObservatoryAnalytics(unittest.TestCase):
    def setUp(self) -> None:
        mods = _load_isolated_service(
            "ai-service",
            [
                "src.models",
                "src.quanta_observatory",
                "src.quanta_observatory_analytics",
                "src.quanta_observatory_engine_stats",
            ],
        )
        self.models = mods["src.models"]
        self.obs = mods["src.quanta_observatory"]
        self.analytics = mods["src.quanta_observatory_analytics"]
        self.stats = mods["src.quanta_observatory_engine_stats"]

        self.engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        self.models.Base.metadata.create_all(bind=self.engine)
        self.Session = sessionmaker(bind=self.engine)
        self.db = self.Session()

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def _seed_data(self) -> None:
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        T = self.models.QuantaTurnTraceDB
        self.db.add_all([
            T(
                id="live-1", user_id="u1", user_email="gv1@uth.edu.vn", screen="dashboard",
                user_query="Liệt kê giáo trình", assistant_reply="OK",
                route_mode="semantic_e5", domains=["docs_generate"], tool_count=6,
                called_tools=[{"name": "search_textbook_rag", "ok": True}, {"name": "doc.list", "ok": True}],
                tool_errors=[], latency_ms=2000, prompt_tokens=1000, completion_tokens=200,
                model_name="gemini-2.5-flash", verdict="PASS", fail_category="",
                user_feedback="up", resolution_status="OPEN", created_at=now - timedelta(hours=2),
            ),
            T(
                id="live-2", user_id="u2", user_email="gv2@uth.edu.vn", screen="qgroup",
                user_query="Bấm nút gửi tin", assistant_reply="Quá tải",
                route_mode="fallback_all", domains=["qgroup"], tool_count=23,
                called_tools=[{"name": "execute_virtual_hands", "ok": False, "errorCode": "UI_MISS"}],
                tool_errors=["execute_virtual_hands:UI_MISS", "quota_429:rate_limit"],
                latency_ms=8000, prompt_tokens=2000, completion_tokens=100,
                model_name="gemini-3-flash-preview", verdict="FAIL", fail_category="quota_429",
                user_feedback="down", resolution_status="OPEN", created_at=now - timedelta(hours=1),
            ),
            T(
                id="hist-abc", user_id="u3", user_email="gv3@uth.edu.vn", screen="forum",
                user_query="Lịch sử cũ", assistant_reply="Old",
                route_mode="lexical_backfill", domains=["forum"], tool_count=0,
                called_tools=[], tool_errors=[], latency_ms=0, prompt_tokens=50, completion_tokens=50,
                model_name="historical-chat-log", verdict="PASS", fail_category="",
                user_feedback="", resolution_status="OPEN", created_at=now - timedelta(hours=3),
            ),
        ])
        self.db.add(self.models.QuantaEpisodicMemoryDB(
            id="ep-1", user_query="q", status="ACTIVE", usage_count=7,
        ))
        self.db.add(self.models.QuantaEpisodicMemoryDB(
            id="ep-2", user_query="q2", status="REVOKED", usage_count=99,
        ))
        self.db.add(self.models.UserAcademicMemoryDB(user_id="u1", interaction_count=12))
        self.db.add(self.models.UserAcademicMemoryDB(user_id="u2", interaction_count=8))
        self.db.add(self.models.QuantaEvolutionReleaseDB(
            id="rel-v3-4", version="v3.4", title="v3.4", created_at=now,
        ))
        self.db.commit()

    def test_overview_excludes_backfill_by_default_and_exposes_engine_stats(self) -> None:
        self._seed_data()
        with mock.patch.object(self.obs, "ensure_observatory_schema"), \
             mock.patch.object(self.obs, "backfill_traces_from_history", return_value=0):
            ov_live = self.analytics.get_observatory_overview(self.db, days=14, include_backfill=False)
            ov_all = self.analytics.get_observatory_overview(self.db, days=14, include_backfill=True)

        k_live = ov_live["kpis"]
        self.assertEqual(k_live["totalTurns"], 2)
        self.assertEqual(k_live["liveTurnsCount"], 2)
        self.assertEqual(k_live["backfillTurnsCount"], 1)
        self.assertEqual(k_live["totalTokens"], 3300)
        self.assertEqual(k_live["p50LatencyMs"], 2000)
        self.assertEqual(k_live["quota429Count"], 1)
        self.assertEqual(k_live["userUpvoteCount"], 1)
        self.assertEqual(k_live["userDownvoteCount"], 1)
        self.assertEqual(k_live["fallbackAllCount"], 1)
        self.assertAlmostEqual(k_live["fallbackAllRatePct"], 50.0)

        self.assertEqual(ov_all["kpis"]["totalTurns"], 3)
        self.assertEqual(ov_all["kpis"]["backfillTurnsCount"], 1)

        eh = ov_live["engineHealth"]
        self.assertEqual(eh["version"], "v3.4")
        self.assertGreater(eh["uiZonesCount"], 0)
        self.assertGreater(eh["uiElementsCount"], 0)
        self.assertTrue(eh["defaultModel"])
        self.assertEqual(eh["activeEpisodesCount"], 1)
        self.assertEqual(eh["episodeTotalReuses"], 7)
        self.assertEqual(eh["userMemoryProfilesCount"], 2)
        self.assertEqual(eh["userMemoryInteractions"], 20)

        # Model breakdown never contains historical-chat-log
        models_seen = {m["model"] for m in ov_live["modelBreakdown"]}
        self.assertEqual(models_seen, {"gemini-2.5-flash", "gemini-3-flash-preview"})

        # Router breakdown excludes lexical_backfill & uses Vietnamese labels
        router_map = {r["mode"]: r["label"] for r in ov_live["routerBreakdown"]}
        self.assertNotIn("lexical_backfill", router_map)
        self.assertEqual(router_map["semantic_e5"], "Định tuyến ngữ nghĩa")
        self.assertEqual(router_map["fallback_all"], "Tải toàn bộ công cụ")

        # Tool health maps Vietnamese labels & failure rates
        tools_map = {t["tool"]: t for t in ov_live["toolHealth"]}
        self.assertEqual(tools_map["search_textbook_rag"]["labelVi"], "Tra cứu giáo trình (RAG)")
        self.assertEqual(tools_map["execute_virtual_hands"]["errors"], 1)
        self.assertAlmostEqual(tools_map["execute_virtual_hands"]["successRatePct"], 0.0)

    def test_backfill_ttl_cache_skips_repeat_scan_within_window(self) -> None:
        self.analytics._LAST_BACKFILL_TS_BY_BIND.clear()
        self.analytics._LAST_BACKFILL_TS_BY_URL.clear()
        self.db.add(self.models.CopilotChatMessageDB(
            id="m-ttl-0", user_id="u1", role="assistant", content="first msg on fresh vm",
        ))
        self.db.commit()
        with mock.patch.object(self.obs, "ensure_observatory_schema"), \
             mock.patch.object(self.analytics.time, "monotonic", return_value=42.0):
            # Fresh VM uptime < 600s MUST still execute initial backfill (not falsely hit TTL=0.0)
            first = self.analytics.backfill_traces_from_history(self.db)
            self.assertEqual(first, 1)
            # Add another message — within 600s TTL (t=100.0) it skips scanning
            self.db.add(self.models.CopilotChatMessageDB(
                id="m-ttl-1", user_id="u1", role="assistant", content="hello",
            ))
            self.db.commit()
        with mock.patch.object(self.obs, "ensure_observatory_schema"), \
             mock.patch.object(self.analytics.time, "monotonic", return_value=100.0):
            cached = self.analytics.backfill_traces_from_history(self.db)
            self.assertEqual(cached, 0)
            # force=True bypasses TTL and creates the backfilled trace
            forced = self.analytics.backfill_traces_from_history(self.db, force=True)
            self.assertEqual(forced, 1)


class TestKT5AModerationVisualEvidence(unittest.TestCase):
    def setUp(self) -> None:
        self._svc_root = str(REPO_ROOT / "services" / "document-service")
        self._saved_src = {k: v for k, v in sys.modules.items() if k == "src" or k.startswith("src.")}
        for k in list(self._saved_src):
            sys.modules.pop(k, None)
        sys.path.insert(0, self._svc_root)
        self.ev = __import__("src.moderation_evidence", fromlist=["*"])
        self.vis = __import__("src.moderation_evidence_visual", fromlist=["*"])
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self) -> None:
        self.tmp.cleanup()
        if self._svc_root in sys.path:
            sys.path.remove(self._svc_root)
        for k in list(sys.modules):
            if k == "src" or k.startswith("src."):
                sys.modules.pop(k, None)
        sys.modules.update(self._saved_src)

    def _make_jpeg_bytes(self, color=(220, 160, 130), size=(240, 240)) -> bytes:
        from PIL import Image
        buf = io.BytesIO()
        Image.new("RGB", size, color).save(buf, format="JPEG", quality=80)
        return buf.getvalue()

    def test_docx_tile_extracts_real_thumbnail_base64(self) -> None:
        docx_path = Path(self.tmp.name) / "sample_img.docx"
        jpg = self._make_jpeg_bytes()
        with zipfile.ZipFile(docx_path, "w") as zf:
            zf.writestr("word/document.xml", "<w:document><w:body></w:body></w:document>")
            zf.writestr("word/media/image1.jpg", jpg)

        class FakeDoc:
            id = "doc-1"
            name = "sample_img.docx"
            moderation_evidence_json = None
            moderation_reason = "Phát hiện ảnh nghi vấn tại Ô #1"
            moderation_category = "nsfw_explicit"
            moderation_confidence = 92
            total_pages = 1
            file_hash = None

        fake_doc = FakeDoc()
        out = self.ev.resolve_fallback_evidence(fake_doc, phys_path=docx_path, db=None)
        items = out.get("items") or []
        self.assertGreaterEqual(len(items), 1)
        b64 = items[0].get("thumbnailBase64") or ""
        self.assertTrue(b64)
        decoded = base64.b64decode(b64)
        self.assertTrue(decoded.startswith(b"\xff\xd8"))

    def test_scanned_pdf_renders_inline_image_base64_and_page_thumb(self) -> None:
        import fitz
        pdf_path = Path(self.tmp.name) / "scan_only.pdf"
        jpg = self._make_jpeg_bytes((190, 150, 135), (300, 400))
        with fitz.open() as pdf:
            page = pdf.new_page(width=400, height=500)
            page.insert_image(fitz.Rect(20, 20, 380, 480), stream=jpg)
            pdf.save(str(pdf_path))

        self.assertEqual(self.ev.extract_inline_preview_pages(pdf_path, "pdf", [], max_pages=3), [])
        inline_pages = self.ev.extract_inline_preview_pages(pdf_path, "pdf", [1], max_pages=3)
        self.assertEqual(len(inline_pages), 1)
        self.assertEqual(inline_pages[0]["text"], "")
        self.assertTrue(inline_pages[0].get("imageBase64"))
        self.assertTrue(base64.b64decode(inline_pages[0]["imageBase64"]).startswith(b"\xff\xd8"))

        class FakePdfDoc:
            id = "pdf-1"
            name = "scan_only.pdf"
            moderation_evidence_json = None
            moderation_reason = "Ảnh nghi vấn Ô #1"
            moderation_category = "nsfw_explicit"
            moderation_confidence = 90
            total_pages = 1
            file_hash = None

        out = self.ev.resolve_fallback_evidence(FakePdfDoc(), phys_path=pdf_path, db=None)
        self.assertEqual(out["items"][0]["page"], 1)
        self.assertTrue(out["items"][0].get("thumbnailBase64"))


class TestKT5APresenceGatewayMerge(unittest.TestCase):
    def test_presence_merges_qgroup_and_student_contacts_safely(self) -> None:
        gw_root = str(REPO_ROOT / "api-gateway")
        saved = {k: v for k, v in sys.modules.items() if k == "src" or k.startswith("src.")}
        for k in list(saved):
            sys.modules.pop(k, None)
        sys.path.insert(0, gw_root)
        try:
            import importlib
            presence_mod = importlib.import_module("src.routers.presence")
        finally:
            if gw_root in sys.path:
                sys.path.remove(gw_root)
            for k in list(sys.modules):
                if k == "src" or k.startswith("src."):
                    sys.modules.pop(k, None)
            sys.modules.update(saved)

        fake_req = mock.MagicMock()
        fake_req.headers = {"authorization": "Bearer tok"}
        captured_friends = {}

        async def fake_qgroups(*_args, **_kwargs):
            return [{"id": "dm-1", "isDirect": True, "ownerEmail": "me@uth.edu.vn", "directPartnerEmail": "lec@uth.edu.vn", "members": ["me@uth.edu.vn", "lec@uth.edu.vn"]}]

        async def fake_student(*_args, **_kwargs):
            return {"stu@uth.edu.vn"}

        async def fake_get_presence(_caller, active_friends, requested_emails=None):
            captured_friends["active"] = set(active_friends)
            return {em: {"isOnline": True, "lastActiveAt": None, "hidden": False} for em in active_friends}

        with mock.patch.object(presence_mod, "_require_gw_jwt_user", return_value={"email": "me@uth.edu.vn"}), \
             mock.patch.object(presence_mod, "_main", return_value=mock.MagicMock(get_shared_proxy_client=lambda: None)), \
             mock.patch.object(presence_mod, "fetch_user_qgroups", side_effect=fake_qgroups), \
             mock.patch.object(presence_mod, "_fetch_student_social_friends", side_effect=fake_student), \
             mock.patch.object(presence_mod._presence_store, "get_friends_presence_async", side_effect=fake_get_presence):
            res = asyncio.run(presence_mod.get_friends_presence(fake_req, emails=None))

        self.assertEqual(res["status"], "success")
        self.assertEqual(captured_friends["active"], {"lec@uth.edu.vn", "stu@uth.edu.vn"})


if __name__ == "__main__":
    unittest.main()
