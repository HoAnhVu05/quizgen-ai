# -*- coding: utf-8 -*-
"""
Unit test (isolated package namespace — 0 sys.modules['src'] leak) cho D2:
Chuyển đổi `services/document-service/src/ocr_helper.py` sang SDK mới `google.genai`.
"""

from __future__ import annotations

import importlib
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
DOC_SVC = REPO_ROOT / "services" / "document-service"


def _load_ocr_helper():
    pkg_name = "doc_svc_ocr_genai_test"
    prev = {k: v for k, v in sys.modules.items() if k == pkg_name or k.startswith(f"{pkg_name}.")}
    pkg = types.ModuleType(pkg_name)
    pkg.__path__ = [str(DOC_SVC / "src")]
    pkg.__package__ = pkg_name
    sys.modules[pkg_name] = pkg
    try:
        mod = importlib.import_module(f"{pkg_name}.ocr_helper")
        return mod, pkg_name, prev
    except Exception:
        for k in list(sys.modules.keys()):
            if k == pkg_name or k.startswith(f"{pkg_name}."):
                sys.modules.pop(k, None)
        sys.modules.update(prev)
        raise


class TestOcrHelperGoogleGenai(unittest.TestCase):
    def test_ocr_batch_uses_google_genai_rotates_keys_and_parses_pages(self) -> None:
        ocr_helper, pkg_name, prev = _load_ocr_helper()
        try:
            seen_keys = []
            seen_parts = []

            class _FakeModels:
                def __init__(self, key: str) -> None:
                    self._key = key

                def generate_content(self, model: str, contents: list):
                    seen_parts.append((self._key, model, contents))
                    if self._key == "bad-key":
                        raise RuntimeError("429 quota")
                    return types.SimpleNamespace(text="===PAGE 1===\nTrang một\n===PAGE 2===\nTrang hai")

            class _FakeClient:
                def __init__(self, api_key: str, http_options=None) -> None:
                    seen_keys.append((api_key, http_options))
                    self.models = _FakeModels(api_key)

            class _FakeTypes:
                @staticmethod
                def HttpOptions(timeout: int):
                    return {"timeout": timeout}

                @staticmethod
                def Part_from_bytes(data: bytes, mime_type: str):
                    return {"bytes": data, "mime_type": mime_type}

            _FakeTypes.Part = types.SimpleNamespace(from_bytes=_FakeTypes.Part_from_bytes)
            fake_genai = types.SimpleNamespace(Client=_FakeClient)
            fake_google = types.ModuleType("google")
            fake_google.genai = fake_genai
            fake_genai_mod = types.ModuleType("google.genai")
            fake_genai_mod.types = _FakeTypes
            fake_types_mod = types.ModuleType("google.genai.types")
            fake_types_mod.HttpOptions = _FakeTypes.HttpOptions
            fake_types_mod.Part = _FakeTypes.Part

            with mock.patch.dict(
                sys.modules,
                {"google": fake_google, "google.genai": fake_genai_mod, "google.genai.types": fake_types_mod},
            ):
                # Ensure `from google import genai` uses our fake module cleanly
                fake_google.genai = fake_genai_mod
                fake_genai_mod.Client = _FakeClient
                res = ocr_helper._ocr_batch_with_gemini(
                    [(1, b"jpg1"), (2, b"jpg2")],
                    ["bad-key", "good-key"],
                    batch_idx=0,
                )

            self.assertEqual([k for k, _ in seen_keys], ["bad-key", "good-key"])
            self.assertEqual(seen_keys[1][1], {"timeout": 60000})
            self.assertEqual(res, {1: "Trang một", 2: "Trang hai"})
            self.assertIn({"bytes": b"jpg1", "mime_type": "image/jpeg"}, seen_parts[1][2])
        finally:
            for k in list(sys.modules.keys()):
                if k == pkg_name or k.startswith(f"{pkg_name}."):
                    sys.modules.pop(k, None)
            sys.modules.update(prev)


if __name__ == "__main__":
    unittest.main()
