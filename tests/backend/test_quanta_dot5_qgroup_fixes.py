# -*- coding: utf-8 -*-
"""
[DOT5-QGROUP] RED -> GREEN test cho lỗi mặc định `isStudyChannel = True` tại
services/document-service/src/routers/qgroups.py:567-568.
"""

from __future__ import annotations

import asyncio
import copy
import importlib
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
DOC_SERVICE_ROOT = REPO_ROOT / "services" / "document-service"


def _load_qgroups_module():
    prev_src = {k: v for k, v in sys.modules.items() if k == "src" or k.startswith("src.")}
    for k in list(prev_src.keys()):
        sys.modules.pop(k, None)
    injected = []
    for opt in ("fitz", "pdfplumber", "pptx", "docx", "chromadb"):
        if opt not in sys.modules:
            sys.modules[opt] = types.ModuleType(opt)
            injected.append(opt)
    sys.path.insert(0, str(DOC_SERVICE_ROOT))
    try:
        return importlib.import_module("src.routers.qgroups")
    finally:
        if sys.path and sys.path[0] == str(DOC_SERVICE_ROOT):
            sys.path.pop(0)
        for k in list(sys.modules.keys()):
            if k == "src" or k.startswith("src."):
                sys.modules.pop(k, None)
        sys.modules.update(prev_src)
        for opt in injected:
            sys.modules.pop(opt, None)


class _FakeRequest:
    def __init__(self, body: dict):
        self._body = body
        self.headers = {}

    async def json(self):
        return self._body


class TestDot5QGroupStudyChannelDefault(unittest.TestCase):
    def _save_one(self, payload: dict) -> dict:
        mod = _load_qgroups_module()
        store: list = []

        with (
            mock.patch.object(mod, "load_server_qgroups", side_effect=lambda: copy.deepcopy(store)),
            mock.patch.object(mod, "save_server_qgroups", side_effect=lambda groups, **kw: store.__setitem__(slice(None), copy.deepcopy(groups))),
            mock.patch.object(mod, "get_system_avatar_map", return_value={}),
        ):
            res = asyncio.run(mod.save_qgroups_endpoint(
                _FakeRequest(payload),
                user_info={"id": "u-lec", "email": "lecturer@vnu.edu.vn", "role": "lecturer", "is_admin": False},
            ))
        self.assertEqual(res.get("status"), "success")
        return res["group"]

    def test_non_study_channel_omitting_flag_stays_academic_channel(self) -> None:
        saved = self._save_one({
            "id": "ch-dot5-custom",
            "code": "DOT501",
            "name": "Kênh học thuật custom ID",
            "ownerEmail": "lecturer@vnu.edu.vn",
            "members": ["lecturer@vnu.edu.vn"],
        })
        self.assertFalse(bool(saved.get("isStudyChannel")), f"Expected isStudyChannel falsy, got: {saved}")

    def test_sgrp_channel_omitting_flag_defaults_to_study_channel(self) -> None:
        saved = self._save_one({
            "id": "sgrp-dot5-custom",
            "code": "SG501",
            "name": "Lớp học tập custom",
            "ownerEmail": "lecturer@vnu.edu.vn",
            "members": ["lecturer@vnu.edu.vn"],
        })
        self.assertTrue(bool(saved.get("isStudyChannel")), f"Expected isStudyChannel True for sgrp-*, got: {saved}")


if __name__ == "__main__":
    unittest.main()
