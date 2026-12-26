# -*- coding: utf-8 -*-
"""
[DOT5C/DOT6/DOT7/DOT8-ZONE-CONNECTIVITY] Contract test kiểm tra tính liên thông của cây `zones`
cho toàn bộ 11 màn hình Giảng viên (`qgroup`, `upload`, `generate`, `review`, `bank`,
`forum`, `support`, `login`, `register`, `dashboard`, `*`)
trong `src/config/quantaUIAddressMap.json`, đảm bảo `QuantaTreeRunner` có thể tự lần ngược
và mở tới mọi zone con không thuộc danh sách ngoại lệ.
"""

from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path
from typing import Dict, List, Set

REPO_ROOT = Path(__file__).resolve().parents[2]
MAP_PATH = REPO_ROOT / "src" / "config" / "quantaUIAddressMap.json"

SCREEN_ROOT_ZONES: Dict[str, str] = {
    "qgroup": "qgroup.main",
    "upload": "textbook.main",
    "generate": "generate.main",
    "review": "review.main",
    "bank": "qbank.main",
    "forum": "forum.main",
    "support": "support.main",
    "login": "auth.login",
    "register": "auth.register",
    "dashboard": "dashboard.main",
    "*": "app.sidebar",
}

# Các zone hợp lệ không có openTriggerId tĩnh (zone nền, root toàn cục hoặc overlay mở động)
ALLOWED_UNTRIGGERED_ZONES: Dict[str, Set[str]] = {
    "qgroup": {
        "qgroup.sidebar",
        "qgroup.chat_header",
        "qgroup.chat_stream",
        "qgroup.composer",
        "qgroup.confirm_modal",
        "qgroup.lightbox_modal",
        "qgroup.invite_link_modal",
        "qgroup.ai_summary_modal",
        "qgroup.incoming_huddle_modal",
    },
    "upload": {
        "textbook.dedup_modal",
    },
    "generate": {
        "aigen.progress_modal",
        "aigen.question_card",
    },
    "review": set(),
    "bank": set(),
    "forum": {
        "forum.post_card",
    },
    "support": set(),
    "login": set(),
    "register": set(),
    "dashboard": set(),
    "*": {
        "app.global_ui",
        "app.header",
        "app.sidebar",
        "copilot.confirm_modal",
        "docpreview.excel_modal",
        "docpreview.image_modal",
        "docpreview.pdf_modal",
        "docpreview.quicklook_modal",
        "lightbox.modal",
        "public_profile.modal",
    },
}

# Với màn hình dùng chung (*), chấp nhận mọi zone gốc toàn cục có parentZone=None
SHARED_ROOT_ZONES: Set[str] = {
    "app.global_ui",
    "app.header",
    "app.sidebar",
    "copilot.panel",
    "docpreview.excel_modal",
    "docpreview.image_modal",
    "docpreview.pdf_modal",
    "docpreview.quicklook_modal",
    "lightbox.modal",
    "public_profile.modal",
}


def validate_screen_zone_tree(ui_map: Dict, screen: str) -> List[str]:
    zones: Dict[str, Dict] = ui_map.get("zones") or {}
    elements: Dict[str, Dict] = ui_map.get("elements") or {}
    root_zone = SCREEN_ROOT_ZONES[screen]
    allowlist = ALLOWED_UNTRIGGERED_ZONES.get(screen, set())
    valid_roots = SHARED_ROOT_ZONES if screen == "*" else ({root_zone, "auth.login"} if screen == "register" else {root_zone})
    errors: List[str] = []

    screen_zones = [
        zname for zname, zdef in sorted(zones.items())
        if zdef.get("screen") == screen or (screen == "qgroup" and zname.startswith("qgroup."))
    ]
    if root_zone not in zones:
        errors.append(f"[{screen}] Thiếu zone gốc {root_zone}")
        return errors

    def ancestors_of(zname: str) -> List[str]:
        chain: List[str] = []
        seen: Set[str] = set()
        cur: str | None = zname
        while cur:
            if cur in seen:
                errors.append(f"[{screen}] Vòng lặp parentZone phát hiện tại {cur} (xuất phát từ {zname})")
                return chain
            seen.add(cur)
            z = zones.get(cur)
            if not z:
                errors.append(f"[{screen}] Zone {zname} trỏ tới parentZone không tồn tại: {cur}")
                return chain
            chain.append(cur)
            cur = z.get("parentZone")
        return chain

    for zname in screen_zones:
        zdef = zones[zname]
        check_sel = str(zdef.get("openCheckSelector") or "").strip()
        if not check_sel:
            errors.append(f"[{screen}] Zone {zname} thiếu openCheckSelector")

        if zname == root_zone:
            continue

        chain = ancestors_of(zname)
        if not chain or chain[-1] not in valid_roots:
            errors.append(f"[{screen}] Zone {zname} không leo về được {sorted(valid_roots)} (chain={chain})")

        trig = zdef.get("openTriggerId")
        if not trig:
            if zname not in allowlist:
                errors.append(f"[{screen}] Zone {zname} có openTriggerId=None nhưng không nằm trong allowlist ngoại lệ")
            continue

        trig_el = elements.get(trig)
        if not trig_el:
            errors.append(f"[{screen}] Zone {zname} có openTriggerId='{trig}' nhưng không tồn tại trong elements")
            continue

        parent_z = zdef.get("parentZone")
        if not parent_z:
            if screen == "*" and zname in SHARED_ROOT_ZONES:
                continue
            errors.append(f"[{screen}] Zone {zname} có openTriggerId='{trig}' nhưng thiếu parentZone")
            continue

        parent_ancestors = set(ancestors_of(parent_z))
        trig_zone = str(trig_el.get("zone") or "")
        if trig_zone not in parent_ancestors:
            errors.append(
                f"[{screen}] Zone {zname}: trigger '{trig}' nằm ở zone '{trig_zone}', "
                f"không phải tổ tiên của parentZone '{parent_z}'"
            )

    return errors


def validate_qgroup_zone_tree(ui_map: Dict) -> List[str]:
    return validate_screen_zone_tree(ui_map, "qgroup")


class TestQuantaZoneTreeConnectivity(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.ui_map = json.loads(MAP_PATH.read_text(encoding="utf-8"))

    def test_qgroup_zone_tree_is_fully_connected(self) -> None:
        errors = validate_screen_zone_tree(self.ui_map, "qgroup")
        self.assertEqual(errors, [], "Lỗi liên thông cây zone Q-Group:\n" + "\n".join(errors))

    def test_exam_4step_zone_trees_are_fully_connected(self) -> None:
        all_errors: List[str] = []
        for screen in ("upload", "generate", "review", "bank"):
            all_errors.extend(validate_screen_zone_tree(self.ui_map, screen))
        self.assertEqual(all_errors, [], "Lỗi liên thông cây zone exam_4step:\n" + "\n".join(all_errors))

    def test_dot7_dot8_all_lecturer_zone_trees_are_fully_connected(self) -> None:
        all_errors: List[str] = []
        for screen in ("forum", "support", "login", "register", "dashboard", "*"):
            all_errors.extend(validate_screen_zone_tree(self.ui_map, screen))
        self.assertEqual(all_errors, [], "Lỗi liên thông cây zone Đợt 7/8:\n" + "\n".join(all_errors))

    def test_no_dead_tbqgroup_zones_or_elements(self) -> None:
        dead_zones = [z for z in (self.ui_map.get("zones") or {}) if z.startswith("tbqgroup.")]
        dead_els = [k for k in (self.ui_map.get("elements") or {}) if k.startswith("tbqgroup-")]
        self.assertEqual(dead_zones, [], f"Còn zone mồ côi tbqgroup.*: {dead_zones}")
        self.assertEqual(dead_els, [], f"Còn phần tử mồ côi tbqgroup-*: {dead_els}")

    def test_negative_detects_missing_open_trigger(self) -> None:
        broken = copy.deepcopy(self.ui_map)
        broken["zones"]["qgroup.settings_modal"]["openTriggerId"] = None
        errors = validate_screen_zone_tree(broken, "qgroup")
        self.assertTrue(
            any("qgroup.settings_modal" in e and "openTriggerId=None" in e for e in errors),
            f"Expected error for qgroup.settings_modal missing trigger, got: {errors}",
        )

    def test_negative_detects_exam_missing_open_trigger(self) -> None:
        broken = copy.deepcopy(self.ui_map)
        broken["zones"]["qbank.question_detail_modal"]["openTriggerId"] = None
        errors = validate_screen_zone_tree(broken, "bank")
        self.assertTrue(
            any("qbank.question_detail_modal" in e and "openTriggerId=None" in e for e in errors),
            f"Expected error for qbank.question_detail_modal missing trigger, got: {errors}",
        )

    def test_negative_detects_trigger_outside_parent_chain(self) -> None:
        broken = copy.deepcopy(self.ui_map)
        broken["zones"]["qgroup.study_members"]["openTriggerId"] = "qgroup-composer-send-btn"
        errors = validate_screen_zone_tree(broken, "qgroup")
        self.assertTrue(
            any("qgroup.study_members" in e and "tổ tiên" in e for e in errors),
            f"Expected ancestor error for qgroup.study_members, got: {errors}",
        )


if __name__ == "__main__":
    unittest.main()
