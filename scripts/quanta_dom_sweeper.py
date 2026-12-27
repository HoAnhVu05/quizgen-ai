# -*- coding: utf-8 -*-
"""
Đợt 5 (A2) — DomSweeper: quét chéo toàn bộ phần tử tương tác trên DOM Chromium thật,
đối chiếu với src/config/quantaUIAddressMap.json và kiểm tra thuộc tính định danh động.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

REPO_ROOT = Path(__file__).resolve().parents[1]
UI_MAP_PATH = REPO_ROOT / "src" / "config" / "quantaUIAddressMap.json"

DYNAMIC_ITEM_PREFIXES = (
    "emoji-picker-frequent-item-", "emoji-picker-smileys-item-", "emoji-picker-search-item-", "emoji-picker-cat-",
    "toast-dismiss-btn-", "qgroup-composer-mention-item-", "qgroup-composer-remove-att-",
    "qgroup-conv-study-menu-", "qgroup-create-select-colleague-", "qgroup-create-remove-member-btn-",
    "qgroup-direct-add-now-friend-", "qgroup-direct-add-queue-friend-", "qgroup-direct-add-remove-member-btn-", "qgroup-direct-add-deselect-friend-btn-",
    "qgroup-friend-colleague-add-", "qgroup-friend-colleague-queue-", "qgroup-friend-colleague-accept-btn-",
    "qgroup-invite-accept-friend-btn-", "qgroup-invite-reject-friend-btn-",
    "qgroup-textbook-attach-", "qgroup-textbook-item-", "qgroup-study-student-public-join-btn-",
    "qgroup-transfer-owner-radio-", "qgroup-study-member-remove-btn-",
    "qgroup-att-use-textbook-btn-", "qgroup-att-download-image-btn-",
    "qgroup-msg-",
)


class DomSweeper:
    """A2: quét chéo toàn bộ phần tử tương tác trên DOM thật, đối chiếu quantaUIAddressMap.json."""

    def __init__(self, ui_map_path: Path = UI_MAP_PATH) -> None:
        ui_map = json.loads(ui_map_path.read_text(encoding="utf-8"))
        import re as _re
        els = ui_map.get("elements") or {}
        self.registered_ids = set(els.keys())
        self.registered_prefixes = set(DYNAMIC_ITEM_PREFIXES)
        for edef in els.values():
            if not isinstance(edef, dict):
                continue
            for px in _re.findall(r'data-testid\^="([^"]+)"', str(edef.get("selector") or "")):
                if px:
                    self.registered_prefixes.add(px)
        self.states_swept: List[Dict[str, Any]] = []
        self.findings: List[Dict[str, Any]] = []
        self._seen_finding_keys: set = set()
        self.dynamic_record_checks: List[Dict[str, Any]] = []
        self.total_interactive_seen = 0

    def sweep(self, page: Any, screen: str, state_name: str, root_selector: str = "") -> Dict[str, Any]:
        raw = page.evaluate(
            """(rootSel) => {
                const isInsideCopilot = (el) => Boolean(el.closest('[data-testid="copilot-panel"], [data-testid="copilot-fab"], [data-copilot-ui], .quanta-copilot-root'));
                const isVisible = (el) => {
                    const st = window.getComputedStyle(el);
                    if (st.display === 'none' || st.visibility === 'hidden' || Number(st.opacity) === 0) return false;
                    const r = el.getBoundingClientRect();
                    return r.width > 0 && r.height > 0;
                };
                const base = rootSel ? (document.querySelector(rootSel) || document) : document;
                const sel = 'button, a, input, select, textarea, [role="button"], [onclick]';
                const all = new Set(Array.from(base.querySelectorAll(sel)));
                base.querySelectorAll('div, span, li, label').forEach((el) => {
                    if (el.getAttribute('role') === 'button' || all.has(el)) return;
                    if (window.getComputedStyle(el).cursor === 'pointer' && !el.querySelector(sel)) {
                        if (!el.closest('button, a, [role="button"], label, [data-testid]')) all.add(el);
                    }
                });
                const items = [];
                for (const el of all) {
                    if (isInsideCopilot(el)) continue;
                    const tag = el.tagName.toLowerCase();
                    if (tag === 'a' && /^https?:\\/\\//i.test(el.getAttribute('href') || '') && !el.getAttribute('data-testid')) continue;
                    const isHiddenFile = tag === 'input' && el.type === 'file';
                    if (!isHiddenFile && !isVisible(el)) continue;
                    const tid = (el.getAttribute('data-testid') || '').trim();
                    const txt = (el.innerText || el.getAttribute('aria-label') || el.getAttribute('title') || el.getAttribute('placeholder') || '').replace(/\\s+/g, ' ').trim().slice(0, 60);
                    const cls = typeof el.className === 'string' ? el.className.split(/\\s+/).slice(0, 3).join('.') : '';
                    const idAttr = el.id ? '#' + el.id : '';
                    const hintSel = tid ? `[data-testid="${tid}"]` : `${tag}${idAttr}${cls ? '.' + cls : ''}`;
                    items.push({ tag, testId: tid, text: txt, selector: hintSel });
                }
                return items;
            }""",
            root_selector,
        )
        missing_tid = 0
        missing_map = 0
        for it in raw:
            self.total_interactive_seen += 1
            tid = it["testId"]
            kind = ""
            if not tid:
                kind = "MISSING_TESTID"
                missing_tid += 1
            elif tid not in self.registered_ids:
                if any(tid.startswith(px) for px in self.registered_prefixes):
                    continue
                kind = "MISSING_IN_UI_MAP"
                missing_map += 1
            if kind:
                key = (screen, kind, it["selector"], it["text"][:30])
                if key not in self._seen_finding_keys:
                    self._seen_finding_keys.add(key)
                    self.findings.append({
                        "screen": screen, "state": state_name, "kind": kind,
                        "tag": it["tag"], "testId": tid, "text": it["text"], "selector": it["selector"],
                    })
        rec = {
            "screen": screen, "state": state_name,
            "interactiveCount": len(raw), "missingTestId": missing_tid, "missingInUiMap": missing_map,
        }
        self.states_swept.append(rec)
        return rec

    def check_dynamic_identities(self, page: Any, check_name: str, selector: str, required_attrs: List[str]) -> bool:
        res = page.evaluate(
            """({ selector, requiredAttrs }) => {
                const els = Array.from(document.querySelectorAll(selector));
                if (els.length === 0) return { found: 0, ok: false, missing: ['NO_ELEMENTS'] };
                const missing = [];
                els.forEach((el, idx) => {
                    for (const attr of requiredAttrs) {
                        if (!el.getAttribute(attr)) missing.push(`item[${idx}]:${attr}`);
                    }
                });
                return { found: els.length, ok: missing.length === 0, missing: missing.slice(0, 10) };
            }""",
            {"selector": selector, "requiredAttrs": required_attrs},
        )
        ok = bool(res.get("ok"))
        self.dynamic_record_checks.append({"check": check_name, "selector": selector, "requiredAttrs": required_attrs, **res})
        return ok

    def record_dynamic_check(self, screen: str, check_name: str, ok: bool, detail: Any = None) -> bool:
        self.dynamic_record_checks.append({
            "screen": screen, "check": check_name, "ok": bool(ok), "detail": detail,
        })
        return bool(ok)

    def to_report(self) -> Dict[str, Any]:
        missing_tid = sum(1 for f in self.findings if f["kind"] == "MISSING_TESTID")
        missing_map = sum(1 for f in self.findings if f["kind"] == "MISSING_IN_UI_MAP")
        return {
            "statesSweptCount": len(self.states_swept),
            "totalInteractiveSeen": self.total_interactive_seen,
            "missingTestIdCount": missing_tid,
            "missingInUiMapCount": missing_map,
            "dynamicRecordChecks": self.dynamic_record_checks,
            "statesSwept": self.states_swept,
            "findings": self.findings,
        }
