# -*- coding: utf-8 -*-
"""
G3 Contract Test — No Internal Tool Names in User-Facing Strings:
Quét AST toàn bộ `services/ai-service/src/quanta_v3/executors/*.py`, `error_catalog.py`,
`narrator_templates.py` (và `state_snapshot.py` khóa `"message"`), loại trừ `tools_catalog.py`.
Bất kỳ chuỗi `"hint"`, `"message"` (trong `state_snapshot.py`), `INTERNAL_ERR_CODE_VI_MAP`,
hoặc chuỗi trong `narrator_templates.py` nào chứa tên công cụ dạng `<domain>.<method>` đều fail.
"""

from __future__ import annotations

import ast
import re
import sys
import unittest
from pathlib import Path
from typing import List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
AI_ROOT = REPO_ROOT / "services" / "ai-service"
for p in (str(REPO_ROOT), str(AI_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from src.quanta_v3.error_catalog import sanitize_user_facing_error  # noqa: E402

TOOL_NAME_RE = re.compile(
    r"\b(?:doc|exam|qgroup|forum|studyGroup|billing|support|account|payment|ui|web)\.[A-Za-z]+\b"
)


def _extract_strings(node: ast.AST) -> List[str]:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, ast.JoinedStr):
        return [v.value for v in node.values if isinstance(v, ast.Constant) and isinstance(v.value, str)]
    if isinstance(node, ast.BinOp):
        return _extract_strings(node.left) + _extract_strings(node.right)
    if isinstance(node, ast.IfExp):
        return _extract_strings(node.body) + _extract_strings(node.orelse)
    return []


class TestQuantaNoToolNameInUserText(unittest.TestCase):
    def test_ast_no_tool_names_in_hints_error_catalog_or_narrator(self) -> None:
        v3_root = AI_ROOT / "src" / "quanta_v3"
        exec_files = sorted((v3_root / "executors").glob("*.py"))
        error_file = v3_root / "error_catalog.py"
        narrator_file = v3_root / "narrator_templates.py"
        snap_file = v3_root / "state_snapshot.py"

        leaks: List[Tuple[str, int, str, List[str], str]] = []

        # 1) Executors: dict key "hint"
        for f in exec_files:
            tree = ast.parse(f.read_text(encoding="utf-8"), filename=str(f))
            for node in ast.walk(tree):
                if isinstance(node, ast.Dict):
                    for k, v in zip(node.keys, node.values):
                        if isinstance(k, ast.Constant) and k.value == "hint":
                            for s in _extract_strings(v):
                                m = TOOL_NAME_RE.findall(s)
                                if m:
                                    leaks.append((f.name, getattr(v, "lineno", 0), "hint", m, s[:100]))

        # 2) error_catalog.py: values in INTERNAL_ERR_CODE_VI_MAP
        err_tree = ast.parse(error_file.read_text(encoding="utf-8"), filename=str(error_file))
        for node in ast.walk(err_tree):
            target_id = ""
            val_node = None
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                target_id, val_node = node.targets[0].id, node.value
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                target_id, val_node = node.target.id, node.value
            if target_id == "INTERNAL_ERR_CODE_VI_MAP" and isinstance(val_node, ast.Dict):
                for k, v in zip(val_node.keys, val_node.values):
                    for s in _extract_strings(v):
                        m = TOOL_NAME_RE.findall(s)
                        if m:
                            k_lbl = k.value if isinstance(k, ast.Constant) else "?"
                            leaks.append((error_file.name, getattr(v, "lineno", 0), f"map:{k_lbl}", m, s[:100]))

        # 3) narrator_templates.py: string literals inside functions (user-facing Vietnamese replies)
        nar_tree = ast.parse(narrator_file.read_text(encoding="utf-8"), filename=str(narrator_file))
        for node in ast.walk(nar_tree):
            if isinstance(node, (ast.Return,)):
                for s in _extract_strings(node.value):
                    m = TOOL_NAME_RE.findall(s)
                    if m:
                        leaks.append((narrator_file.name, getattr(node, "lineno", 0), "narrator_return", m, s[:100]))

        # 4) state_snapshot.py: dict key "message"
        snap_tree = ast.parse(snap_file.read_text(encoding="utf-8"), filename=str(snap_file))
        for node in ast.walk(snap_tree):
            if isinstance(node, ast.Dict):
                for k, v in zip(node.keys, node.values):
                    if isinstance(k, ast.Constant) and k.value == "message":
                        for s in _extract_strings(v):
                            m = TOOL_NAME_RE.findall(s)
                            if m:
                                leaks.append((snap_file.name, getattr(v, "lineno", 0), "message", m, s[:100]))

        self.assertEqual(leaks, [], f"Internal tool names found in user-facing text: {leaks}")
        print(f"[G3-AST] scanned_executors={len(exec_files)} + error_catalog + narrator_templates + state_snapshot -> leaks=0")

    def test_sanitize_user_facing_error_strips_backticked_and_bare_tool_names(self) -> None:
        raw_1 = "Vui lòng dùng `qgroup.group` / `qgroup.membership` / `qgroup.chatManage` để thao tác."
        clean_1 = sanitize_user_facing_error(raw_1)
        self.assertIsNone(TOOL_NAME_RE.search(clean_1), f"Still leaked in: {clean_1}")
        self.assertNotIn("`", clean_1)

        raw_2 = "Không thể thực hiện, hãy gọi studyGroup.manage(action='send_message') hoặc doc.list."
        clean_2 = sanitize_user_facing_error(raw_2)
        self.assertIsNone(TOOL_NAME_RE.search(clean_2), f"Still leaked in: {clean_2}")


if __name__ == "__main__":
    unittest.main()
