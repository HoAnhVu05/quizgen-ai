# -*- coding: utf-8 -*-
"""
Layer A — Offline Static Tool Contracts (`tests/contracts/test_quanta_tool_contracts.py`):
1. Mọi giá trị nguy hiểm trong enum của `V3_TOOLS` đều đi qua cổng xác nhận `PAUSED_CONFIRM`
   (hoặc nằm trong `DANGER_ENUM_EXCEPTIONS` kèm lý do rõ ràng, không có ngoại lệ thừa/cũ).
2. Mọi tool trong `WRITE_TOOL_NAMES` đều có `confirmPolicy != "none"` (hoặc ngoại lệ có lý do).
3. Mọi cặp công cụ dễ nhầm ở F1 đều ghi rõ tên công cụ anh em và ranh giới sử dụng trong mô tả.
4. Luật `overallStatus` của `scripts/quanta_release_gate.py` trả `PASSED_WITH_STALE` khi còn mục `STALE`.
"""

from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
AI_ROOT = REPO_ROOT / "services" / "ai-service"
for p in (str(REPO_ROOT), str(AI_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from src.quanta_v3.capability_registry import (  # noqa: E402
    CAPABILITY_SPECS,
    detect_confirm_from_registry,
)
from src.quanta_v3.tools_catalog import V3_TOOLS, WRITE_TOOL_NAMES  # noqa: E402

DANGER_VERBS: Tuple[str, ...] = (
    "delete",
    "remove",
    "kick",
    "transfer",
    "clear",
    "recall",
    "revoke",
    "leave",
    "regenerate",
    "close",
    "cancel",
    "lock",
    "grade",
    "reject",
)

DANGER_ENUM_EXCEPTIONS: Dict[Tuple[str, str, str], str] = {
    ("doc.manage", "action", "cancel_ocr"): (
        "Chỉ dừng tác vụ bóc tách OCR đang chạy; file giáo trình gốc giữ nguyên và có thể chạy lại."
    ),
    ("doc.manage", "ocrAction", "cancel"): (
        "Tham số phụ dừng tác vụ OCR đang chạy; file gốc không bị xóa và có thể chạy lại."
    ),
    ("exam.list", "status", "rejected"): (
        "Công cụ chỉ đọc (`readOnly=True`): chỉ dùng để lọc danh sách câu hỏi có trạng thái bị từ chối."
    ),
    ("exam.reviewAction", "reviewAction", "reject"): (
        "Chỉ đánh dấu loại bỏ 1 câu nháp ở màn duyệt Bước 3 (không xóa đề thi đã lưu, có thể duyệt lại)."
    ),
    ("qgroup.group", "decision", "reject"): (
        "Quyết định từ chối yêu cầu/lời mời tham gia nhóm đang chờ xử lý."
    ),
    ("qgroup.friend", "decision", "reject"): (
        "Quyết định từ chối lời mời kết bạn đang chờ xử lý."
    ),
    ("qgroup.friend", "action", "cancel_request"): (
        "Thu hồi lời mời kết bạn do chính mình gửi đi chưa được chấp nhận (có thể gửi lại)."
    ),
    ("studyGroup.manage", "action", "toggle_close_assignment"): (
        "Đóng/mở tạm bài giao trong lớp học tập (có thể đảo ngược ngay bằng toggleAction='reopen')."
    ),
    ("studyGroup.manage", "joinPolicy", "closed"): (
        "Thiết lập chính sách tham gia lớp học tập (có thể mở lại bất cứ lúc nào)."
    ),
    ("studyGroup.manage", "resultPolicy", "after_close"): (
        "Cấu hình thời điểm công bố kết quả cho sinh viên (không đóng hay xóa dữ liệu)."
    ),
    ("studyGroup.manage", "toggleAction", "close"): (
        "Đóng tạm bài giao trong lớp học tập (có thể đảo ngược ngay bằng toggleAction='reopen')."
    ),
}

WRITE_TOOL_NO_CONFIRM_EXCEPTIONS: Dict[str, str] = {
    "exam.generate": (
        "Chỉ sinh bộ câu hỏi nháp vào không gian duyệt Bước 3; không xóa/ghi đè đề đã lưu và không tạo đơn thanh toán."
    ),
}

CONFUSABLE_TOOL_GROUPS: Dict[str, Dict[str, Dict[str, Any]]] = {
    "qgroup_vs_study_group": {
        "qgroup.sendMessage": {
            "siblings": ("studyGroup.manage", "qgroup.findContacts", "studyGroup.list"),
            "markers": ("qg-*", "sgrp-*"),
        },
        "qgroup.chatManage": {
            "siblings": ("studyGroup.manage", "qgroup.findContacts", "studyGroup.list"),
            "markers": ("qg-*", "sgrp-*"),
        },
        "qgroup.group": {
            "siblings": ("studyGroup.manage", "qgroup.findContacts", "studyGroup.list"),
            "markers": ("qg-*", "sgrp-*"),
        },
        "studyGroup.list": {
            "siblings": ("qgroup.findContacts",),
            "markers": ("sgrp-*", "qg-*"),
        },
        "studyGroup.manage": {
            "siblings": ("qgroup.sendMessage", "qgroup.chatManage", "qgroup.group", "qgroup.findContacts", "studyGroup.list"),
            "markers": ("sgrp-*", "qg-*"),
        },
    },
    "billing_vs_payment": {
        "billing.read": {
            "siblings": ("payment.manage",),
            "markers": ("auto_detect", "create_order"),
        },
        "payment.manage": {
            "siblings": ("billing.read",),
            "markers": ("create_order", "auto_detect"),
        },
    },
    "contacts_vs_friend": {
        "qgroup.findContacts": {
            "siblings": ("qgroup.friend",),
            "markers": ("chỉ gọi", "tìm"),
        },
        "qgroup.friend": {
            "siblings": ("qgroup.findContacts",),
            "markers": ("send_request", "kết bạn"),
        },
    },
}


def _build_confirm_args(tool_name: str, prop_name: str, enum_val: str) -> Dict[str, Any]:
    args: Dict[str, Any] = {prop_name: enum_val}
    if tool_name == "studyGroup.manage" and prop_name == "memberAction":
        args["action"] = "member_action"
    elif tool_name == "support.prepareTicket" and prop_name == "status":
        args["mode"] = "update_status"
    return args


def _load_release_gate_module():
    path = REPO_ROOT / "scripts" / "quanta_release_gate.py"
    spec = importlib.util.spec_from_file_location("quanta_release_gate_contract", path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestQuantaToolContracts(unittest.TestCase):
    def test_dangerous_enum_values_require_confirmation(self):
        checked_danger_pairs: List[Tuple[str, str, str]] = []
        missing_confirm: List[Tuple[str, str, str]] = []
        seen_enum_keys: Set[Tuple[str, str, str]] = set()

        for tool_name, meta in V3_TOOLS.items():
            schema = meta.get("schema")
            props = getattr(schema, "properties", None) or {}
            for prop_name, prop_schema in props.items():
                enum_vals = list(getattr(prop_schema, "enum", None) or [])
                for raw_val in enum_vals:
                    val = str(raw_val)
                    val_low = val.lower()
                    seen_enum_keys.add((tool_name, prop_name, val))
                    if not any(verb in val_low for verb in DANGER_VERBS):
                        continue
                    checked_danger_pairs.append((tool_name, prop_name, val))
                    if (tool_name, prop_name, val) in DANGER_ENUM_EXCEPTIONS:
                        continue
                    args = _build_confirm_args(tool_name, prop_name, val)
                    confirm = detect_confirm_from_registry(tool_name, args, bridge_getter=lambda: None)
                    if confirm is None:
                        missing_confirm.append((tool_name, prop_name, val))

        stale_exceptions = sorted(k for k in DANGER_ENUM_EXCEPTIONS if k not in seen_enum_keys)
        self.assertEqual(stale_exceptions, [], f"Stale DANGER_ENUM_EXCEPTIONS entries: {stale_exceptions}")
        self.assertGreaterEqual(len(checked_danger_pairs), 15)
        self.assertEqual(
            missing_confirm,
            [],
            f"Dangerous enum values bypassing PAUSED_CONFIRM: {missing_confirm}",
        )
        print(
            f"[LAYER-A] dangerous_enums_checked={len(checked_danger_pairs)} "
            f"exceptions={len(DANGER_ENUM_EXCEPTIONS)} missing=0"
        )

    def test_write_tools_have_explicit_confirm_policy(self):
        missing_policy: List[str] = []
        for tool_name in sorted(WRITE_TOOL_NAMES):
            spec = CAPABILITY_SPECS.get(tool_name)
            self.assertIsNotNone(spec, f"Missing CapabilitySpec for write tool {tool_name}")
            if spec.confirmPolicy == "none" and tool_name not in WRITE_TOOL_NO_CONFIRM_EXCEPTIONS:
                missing_policy.append(tool_name)
        stale = sorted(t for t in WRITE_TOOL_NO_CONFIRM_EXCEPTIONS if t not in WRITE_TOOL_NAMES)
        self.assertEqual(stale, [], f"Stale WRITE_TOOL_NO_CONFIRM_EXCEPTIONS: {stale}")
        self.assertEqual(missing_policy, [], f"Write tools missing confirmPolicy: {missing_policy}")
        print(
            f"[LAYER-A] write_tools_checked={len(WRITE_TOOL_NAMES)} "
            f"exceptions={len(WRITE_TOOL_NO_CONFIRM_EXCEPTIONS)} missing=0"
        )

    def test_confusable_tool_groups_declare_clear_boundaries(self):
        for group_name, tools_map in CONFUSABLE_TOOL_GROUPS.items():
            for tool_name, rule in tools_map.items():
                self.assertIn(tool_name, V3_TOOLS, f"Unknown tool {tool_name} in group {group_name}")
                desc = str(V3_TOOLS[tool_name].get("description") or "")
                desc_low = desc.lower()
                for sibling in rule["siblings"]:
                    self.assertIn(
                        sibling,
                        desc,
                        f"[{group_name}] {tool_name} description missing sibling tool reference '{sibling}'",
                    )
                for marker in rule["markers"]:
                    self.assertIn(
                        marker.lower(),
                        desc_low,
                        f"[{group_name}] {tool_name} description missing boundary marker '{marker}'",
                    )
        print(f"[LAYER-A] confusable_groups_checked={len(CONFUSABLE_TOOL_GROUPS)}")

    def test_release_gate_status_rule_when_stale(self):
        gate_mod = _load_release_gate_module()
        self.assertEqual(gate_mod.compute_overall_gate_status(True, 6), "PASSED_WITH_STALE")
        self.assertEqual(gate_mod.compute_overall_gate_status(True, 1), "PASSED_WITH_STALE")
        self.assertEqual(gate_mod.compute_overall_gate_status(True, 0), "PASSED")
        self.assertEqual(gate_mod.compute_overall_gate_status(False, 0), "BLOCKED")
        self.assertEqual(gate_mod.compute_overall_gate_status(False, 6), "BLOCKED")

    def test_entity_id_params_reject_ui_testids(self):
        from src.quanta_v3.input_and_entity_guard import (
            ENTITY_ID_PARAM_KEYS,
            validate_and_resolve_entity_ids,
        )
        from src.quanta_v3.ui_whitelist import load_ui_whitelist

        wl_elems = list((load_ui_whitelist().get("elements") or {}).keys())
        self.assertGreater(len(wl_elems), 100, "UI whitelist must be populated")
        sample_testid = next((eid for eid in wl_elems if eid.endswith("-btn")), wl_elems[0])
        checked = 0
        for tool_name, meta in V3_TOOLS.items():
            if tool_name in ("ui.openView", "ui.interact"):
                continue
            props = getattr(meta.get("schema"), "properties", None) or {}
            for prop_name in props:
                if prop_name not in ENTITY_ID_PARAM_KEYS:
                    continue
                checked += 1
                ok_bad, _, err_code, _ = validate_and_resolve_entity_ids(tool_name, {prop_name: sample_testid}, {})
                self.assertFalse(ok_bad, f"{tool_name}.{prop_name} must reject UI testId '{sample_testid}'")
                self.assertEqual(err_code, "INVALID_ENTITY_ID_IS_UI_TESTID")
                ok_good, resolved, _, _ = validate_and_resolve_entity_ids(tool_name, {prop_name: "q-40244-1"}, {})
                self.assertTrue(ok_good, f"{tool_name}.{prop_name} must allow real entity ID")
                self.assertEqual(resolved.get(prop_name), "q-40244-1")
        self.assertGreaterEqual(checked, 10)
        print(f"[DOT2-CONTRACT] entity_id_params_checked={checked} sample_testid={sample_testid}")

    def test_ui_verbs_single_source_matches_backend_and_frontend(self):
        import json as _json
        from src.quanta_v3.ui_verbs import UI_INTERACT_VERBS, UI_OPEN_VIEW_VERBS, VALID_UI_ACTION_TYPES

        verbs_file = REPO_ROOT / "src" / "config" / "quantaUIVerbs.json"
        self.assertTrue(verbs_file.is_file(), "Missing src/config/quantaUIVerbs.json")
        raw = _json.loads(verbs_file.read_text(encoding="utf-8"))
        interact_json = set(raw.get("interactVerbs") or [])
        open_json = set(raw.get("openViewVerbs") or [])
        self.assertIn("select_item", interact_json)
        self.assertEqual(interact_json, set(UI_INTERACT_VERBS))
        self.assertEqual(open_json, set(UI_OPEN_VIEW_VERBS))
        self.assertEqual(interact_json | open_json, set(VALID_UI_ACTION_TYPES))

        ui_cmd_src = (REPO_ROOT / "src" / "services" / "quantaCommands" / "uiCommands.ts").read_text(encoding="utf-8")
        self.assertIn("quantaUIVerbs.json", ui_cmd_src)
        for v in interact_json:
            self.assertIn(f"'{v}'", ui_cmd_src, f"FE uiCommands.ts missing interact verb '{v}'")
        print(f"[DOT3-VERBS] interact={sorted(interact_json)} open_view_count={len(open_json)}")


if __name__ == "__main__":
    unittest.main()
