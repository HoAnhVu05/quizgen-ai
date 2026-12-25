# -*- coding: utf-8 -*-
"""
Đợt 6B — Shared helpers cho Parallel Shards (giữ quanta_pipeline_driver.py < 400 dòng):
  1. resolve_canonical_element_id(tid): ánh xạ dynamic ID `[data-testid^="..."]` về canonical key trong quantaUIAddressMap.json.
  2. grant_clipboard_png(context, page): cấp quyền clipboard + ghi PNG hợp lệ nhỏ vào navigator.clipboard.
  3. quanta_file_upload_any(...): upload file qua pipeline Quanta thật (hỗ trợ cả nút aiCallable=false và label/input).
"""

from __future__ import annotations

import base64
import json
import re
import struct
import zlib
from pathlib import Path
from typing import Any, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[1]
UI_MAP_PATH = REPO_ROOT / "src" / "config" / "quantaUIAddressMap.json"
PREFIX_RE = re.compile(r'\[data-testid\^="([^"]+)"\]')
SUFFIX_RE = re.compile(r'\[data-testid\$="([^"]+)"\]')

_CACHE_MTIME: float = -1.0
_CACHE_ELEMENTS: dict[str, Any] = {}
_CACHE_RULES: List[Tuple[str, str, str]] = []  # (prefix, suffix, canonical_id)


def _load_ui_map_cache() -> None:
    global _CACHE_MTIME, _CACHE_ELEMENTS, _CACHE_RULES
    try:
        mt = UI_MAP_PATH.stat().st_mtime
    except OSError:
        return
    if mt == _CACHE_MTIME and _CACHE_ELEMENTS:
        return
    data = json.loads(UI_MAP_PATH.read_text(encoding="utf-8"))
    elems = data.get("elements") or {}
    rules: List[Tuple[str, str, str]] = []
    for eid, edef in elems.items():
        sel = str((edef or {}).get("selector") or "")
        pm = PREFIX_RE.search(sel)
        if not pm:
            continue
        sm = SUFFIX_RE.search(sel)
        rules.append((pm.group(1), sm.group(1) if sm else "", str(eid)))
    # Ưu tiên prefix dài nhất, rồi có suffix dài nhất để khớp chính xác nhất
    rules.sort(key=lambda t: (len(t[0]), len(t[1])), reverse=True)
    _CACHE_MTIME = mt
    _CACHE_ELEMENTS = elems
    _CACHE_RULES = rules


def resolve_canonical_element_id(tid: str) -> str:
    """Ánh xạ `data-testid` động (vd `textbook-lineage-set-default-btn-doc-cap-...`) về key gốc trong UI Map."""
    raw = str(tid or "").strip()
    if not raw:
        return ""
    _load_ui_map_cache()
    if raw in _CACHE_ELEMENTS:
        return raw
    for prefix, suffix, canonical_id in _CACHE_RULES:
        if raw.startswith(prefix) and (not suffix or raw.endswith(suffix)):
            return canonical_id
    return raw


def build_minimal_png_bytes(width: int = 16, height: int = 16, rgb: Tuple[int, int, int] = (0, 134, 137)) -> bytes:
    """Sinh file PNG hợp lệ nhỏ nhất bằng Python thuần (không cần Pillow)."""
    r, g, b = rgb
    raw_rows = b"".join(b"\x00" + bytes([r, g, b]) * width for _ in range(height))

    def _chunk(ctype: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(ctype + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + ctype + payload + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(raw_rows, 9))
        + _chunk(b"IEND", b"")
    )


def write_sample_png(dest: Path, width: int = 32, height: int = 32) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(build_minimal_png_bytes(width, height))
    return dest


def grant_clipboard_png(context: Any, page: Any, png_path: Optional[Path] = None) -> Path:
    """Cấp quyền clipboard và nạp 1 ảnh PNG thật vào navigator.clipboard để test `diagram-paste-clipboard-btn`."""
    if png_path is None:
        png_path = REPO_ROOT / "scratch" / "cap_clipboard_sample.png"
    if not png_path.exists():
        write_sample_png(png_path, 24, 24)
    try:
        context.grant_permissions(["clipboard-read", "clipboard-write"])
    except Exception:
        pass
    b64 = base64.b64encode(png_path.read_bytes()).decode("ascii")
    ok = page.evaluate(
        """async (b64) => {
            try {
                const bin = atob(b64);
                const bytes = new Uint8Array(bin.length);
                for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
                const blob = new Blob([bytes], { type: 'image/png' });
                if (navigator.clipboard && navigator.clipboard.write && window.ClipboardItem) {
                    await navigator.clipboard.write([new ClipboardItem({ 'image/png': blob })]);
                    return true;
                }
                return false;
            } catch {
                return false;
            }
        }""",
        b64,
    )
    if not ok:
        raise RuntimeError("Failed to write PNG blob into navigator.clipboard")
    return png_path


def quanta_file_upload_any(
    executor: Any,
    page: Any,
    user_ctx: dict[str, Any],
    ledger: Any,
    *,
    trigger_id: str,
    file_input_id: str,
    file_path: Path,
    suite: str,
    target_screen: str = "upload",
    wait_ms: int = 1000,
    record_trigger: bool = True,
) -> bool:
    """
    Upload file qua đúng pipeline Quanta thật (`PlanExecutor -> quantaCommandRegistry -> QuantaTreeRunner`)
    bên trong `page.expect_file_chooser()`. Hỗ trợ cả phần tử `aiCallable=false` (đi nhánh `be_guard+fe_treerunner`).
    Ghi nhận canonical `elementId` vào VerificationLedger.
    """
    from quanta_pipeline_driver import _build_snapshot, _execute_emitted_fe
    from quanta_runner_core import run_coro_sync

    canon_trig = resolve_canonical_element_id(trigger_id)
    canon_input = resolve_canonical_element_id(file_input_id)
    snapshot, be_ctx = _build_snapshot(page, user_ctx, target_screen)
    step = {
        "stepId": "s1",
        "tool": "ui.openView",
        "args": {"actionType": "click", "targetScreen": target_screen, "targetName": trigger_id},
    }
    be_res = run_coro_sync(executor.execute_plan(
        steps=[step],
        snapshot=snapshot,
        context=be_ctx,
        user_message=f"[CAP_PIPELINE] {suite}:file_upload:{canon_trig}",
        enforce_preconditions=True,
        allow_disambiguation=False,
    ))
    emitted = list(be_res.v3Commands or [])
    is_be_guarded = False
    if not be_res.ok or not emitted:
        if (not be_res.ok) and be_res.errorCode == "UI_ELEMENT_NOT_AI_CALLABLE":
            is_be_guarded = True
            emitted = [{"commandId": "ui.interact", "command": "ui.interact", "params": {**step["args"], "elementId": trigger_id}}]
        else:
            ledger.record(canon_input, "set_input_files", f"BE_FAIL:{be_res.errorCode}", "FAIL", suite, via="pipeline:be_rejected")
            return False

    via_tag = "pipeline:be_guard+fe_treerunner" if is_be_guarded else f"pipeline:{emitted[0].get('commandId') or 'ui.interact'}"
    try:
        with page.expect_file_chooser(timeout=8000) as fc_info:
            fe_results = _execute_emitted_fe(page, emitted)
        all_fe_ok = len(fe_results) == len(emitted) and all(bool((r.get("res") or {}).get("ok")) for r in fe_results)
        if not all_fe_ok:
            err_msg = str(((fe_results[0].get("res") if fe_results else None) or {}).get("error") or "fe_fail")[:120]
            ledger.record(canon_input, "set_input_files", f"FE_FAIL:{err_msg}", "FAIL", suite, via=via_tag)
            return False
        fc_info.value.set_files(str(file_path))
        if wait_ms > 0:
            page.wait_for_timeout(wait_ms)
        if record_trigger and canon_trig != canon_input:
            ledger.record(canon_trig, "click", "pipeline:file_chooser_opened", "PASS", suite, via=via_tag)
        ledger.record(canon_input, "set_input_files", f"uploaded={file_path.name}", "PASS", suite, via=via_tag)
        return True
    except Exception as exc:
        ledger.record(canon_input, "set_input_files", f"err={str(exc)[:140]}", "FAIL", suite, via=via_tag)
        return False
