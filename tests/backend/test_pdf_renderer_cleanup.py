# -*- coding: utf-8 -*-
"""
[DOT6B-PDF-CLEANUP] RED -> GREEN unit test cho bug HTTP 500 khi xuất PDF qua Chromium:
`tempfile.TemporaryDirectory.__exit__` văng `OSError: [Errno 39] Directory not empty: 'Default'`
ngay cả sau khi Chromium đã ghi file `%PDF` hợp lệ.
"""

from __future__ import annotations

import errno
import importlib
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAM_SVC_DIR = REPO_ROOT / "services" / "exam-service"


def _load_exam_html_pdf_renderer():
    """Load exam-service `html_pdf_renderer` in an isolated namespace without touching `sys.modules['src']`."""
    pkg_name = "exam_svc_pdf_cleanup_test"
    prev_pkg = {k: v for k, v in sys.modules.items() if k == pkg_name or k.startswith(f"{pkg_name}.")}
    pkg = types.ModuleType(pkg_name)
    pkg.__path__ = [str(EXAM_SVC_DIR / "src")]
    pkg.__package__ = pkg_name
    sys.modules[pkg_name] = pkg
    try:
        mod = importlib.import_module(f"{pkg_name}.exporters.html_pdf_renderer")
        return mod, prev_pkg, pkg_name
    except Exception:
        for k in list(sys.modules.keys()):
            if k == pkg_name or k.startswith(f"{pkg_name}."):
                sys.modules.pop(k, None)
        sys.modules.update(prev_pkg)
        raise


def _cleanup_isolated_pkg(pkg_name: str, prev_pkg: dict) -> None:
    for k in list(sys.modules.keys()):
        if k == pkg_name or k.startswith(f"{pkg_name}."):
            sys.modules.pop(k, None)
    sys.modules.update(prev_pkg)


class TestPdfRendererCleanup(unittest.TestCase):
    def test_chromium_pdf_survives_busy_tempdir_cleanup(self) -> None:
        renderer, prev_pkg, pkg_name = _load_exam_html_pdf_renderer()
        try:
            fake_pdf = b"%PDF-1.4\n" + (b"0" * 600) + b"\n%%EOF\n"
            real_td = tempfile.TemporaryDirectory

            class BusyTempDir(real_td):  # type: ignore[misc]
                def __exit__(self, exc, value, tb) -> None:  # type: ignore[override]
                    super().__exit__(exc, value, tb)
                    raise OSError(errno.ENOTEMPTY, "Directory not empty", "Default")

            def fake_run(cmd, **_kwargs):  # type: ignore[no-untyped-def]
                for arg in cmd:
                    if str(arg).startswith("--print-to-pdf="):
                        Path(str(arg).split("=", 1)[1]).write_bytes(fake_pdf)
                return mock.Mock(returncode=0, stdout=b"", stderr=b"")

            with mock.patch.object(renderer, "find_chromium_binary", return_value="/usr/bin/chromium"), \
                 mock.patch.object(renderer.tempfile, "TemporaryDirectory", BusyTempDir), \
                 mock.patch.object(renderer.subprocess, "run", side_effect=fake_run):
                out = renderer.render_html_to_pdf_bytes_chromium("<html><body>Test</body></html>")

            self.assertIsNotNone(out)
            assert out is not None
            self.assertTrue(out.startswith(b"%PDF"))
            self.assertEqual(len(out), len(fake_pdf))
        finally:
            _cleanup_isolated_pkg(pkg_name, prev_pkg)


if __name__ == "__main__":
    unittest.main()
