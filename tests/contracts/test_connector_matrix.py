# -*- coding: utf-8 -*-
"""
Đợt H (H2) — Auto-Generated Connector Matrix Contract Test (`tests/contracts/test_connector_matrix.py`).
- Lấy danh sách công cụ ghi động từ `WRITE_TOOL_NAMES` / `V3_TOOLS` (KHÔNG viết cứng danh sách 23).
- Tái sử dụng trực tiếp các test/contract đã có (Lớp A, Lớp B, AST Error Catalog, UI Ledger, API Ledger).
- Xuất bảng trực quan ra `docs/quanta_evolution/connector_matrix.md`.
- Fail ngay nếu có bất kỳ ô `✖` nào không có ngoại lệ kỹ thuật chính đáng ghi ngay trong test.
"""

from __future__ import annotations

import asyncio
import ast
import importlib.util
import os
import re
import sys
import unittest
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple
from unittest import mock

import httpx

REPO_ROOT = Path(__file__).resolve().parents[2]
AI_ROOT = REPO_ROOT / "services" / "ai-service"
RAG_ROOT = REPO_ROOT / "services" / "rag-service"
TEST_BACKEND_DIR = REPO_ROOT / "tests" / "backend"
TEST_CONTRACTS_DIR = REPO_ROOT / "tests" / "contracts"
for _p in (str(REPO_ROOT), str(AI_ROOT), str(RAG_ROOT), str(TEST_BACKEND_DIR), str(TEST_CONTRACTS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from src.quanta_v3.capability_registry import CAPABILITY_SPECS, detect_confirm_from_registry  # noqa: E402
from src.quanta_v3.error_catalog import INTERNAL_ERR_CODE_VI_MAP  # noqa: E402
from src.quanta_v3.narrator_templates import build_fast_phase3_reply  # noqa: E402
from src.quanta_v3.plan_executor import ExecutionResult  # noqa: E402
from src.quanta_v3.tools_catalog import (  # noqa: E402
    READ_TOOL_NAMES,
    V3_DOMAIN_TOOLS,
    V3_TOOLS,
    WRITE_TOOL_NAMES,
    _PLANNER_DOMAIN_TOOL_MAP,
    _apply_role_tool_filter,
    execute_v3_tool,
)
from src.quanta_v3.v3_command_normalizer import cmd_map  # noqa: E402

import test_ledger_coverage as api_ledger  # noqa: E402
import test_quanta_error_catalog_coverage as err_ast  # noqa: E402
import test_quanta_tool_contracts as layer_a  # noqa: E402
import test_ui_ledger_coverage as ui_ledger  # noqa: E402

MATRIX_OUT_PATH = REPO_ROOT / "docs" / "quanta_evolution" / "connector_matrix.md"
FE_REGISTRY_PATH = REPO_ROOT / "src" / "services" / "quantaCommandRegistry.ts"
FE_COMMANDS_DIR = REPO_ROOT / "src" / "services" / "quantaCommands"
EXECUTORS_DIR = AI_ROOT / "src" / "quanta_v3" / "executors"

_INTERNAL_TOOL_RE = re.compile(
    r"\b(?:doc|exam|qgroup|forum|studyGroup|billing|support|account|payment|ui|web)\.[A-Za-z]+\b"
)
_SENTINEL_FALLBACK = "__GENERIC_FALLBACK__"

# Ngoại lệ kỹ thuật thực sự (được giải trình rõ, không thêm ngoại lệ để che ô ✖ thật).
CONNECTOR_EXCEPTIONS: Dict[Tuple[str, str], str] = {
    ("ui.openView", "fe_and_ledger"): (
        "Lệnh điều hướng/tương tác UI thuần túy; có trong `cmd_map`, `ALL_QUANTA_COMMANDS`, `registerUiCommands` "
        "và có cơ chế riêng thay vì route ghi dữ liệu backend trong `ATOMIC_ROUTE_TO_TOOL_ACTIONS` hay nút `aiCallable=false`."
    ),
    ("exam.generate", "capability_spec"): (
        "Ngoại lệ Lớp A (`WRITE_TOOL_NO_CONFIRM_EXCEPTIONS`): chỉ sinh câu hỏi nháp vào không gian duyệt Bước 3, "
        "không xóa/ghi đè đề đã lưu và không tạo đơn thanh toán."
    ),
}


def _load_hostile_args_module():
    path = TEST_BACKEND_DIR / "test_quanta_v3_hostile_args.py"
    spec = importlib.util.spec_from_file_location("hostile_args_contract_reuse", path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _collect_transitive_executor_files(start_file: str) -> Set[str]:
    """Theo dấu import tương đối nội bộ trong `EXECUTORS_DIR` (bắc cầu) cho module đã tách phẳng."""
    visited: Set[str] = set()
    stack: List[str] = [start_file]
    while stack:
        cur = stack.pop()
        if cur in visited:
            continue
        cur_path = EXECUTORS_DIR / cur
        if not cur_path.is_file():
            continue
        visited.add(cur)
        tree = ast.parse(cur_path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level == 1:
                if node.module:
                    cand = f"{node.module}.py"
                    if cand not in visited and (EXECUTORS_DIR / cand).is_file():
                        stack.append(cand)
                else:
                    for alias in node.names:
                        cand = f"{alias.name}.py"
                        if cand not in visited and (EXECUTORS_DIR / cand).is_file():
                            stack.append(cand)
    return visited


def _map_tools_to_executor_files() -> Dict[str, Set[str]]:
    """Ánh xạ động `tool_name -> set(executor .py filenames)` qua `executors/__init__.py` (theo dấu cả submodule phẳng)."""
    init_path = EXECUTORS_DIR / "__init__.py"
    tree = ast.parse(init_path.read_text(encoding="utf-8"))
    func_to_file: Dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module:
            mod_file = f"{node.module}.py"
            if (EXECUTORS_DIR / mod_file).is_file():
                for alias in node.names:
                    func_to_file[alias.name] = mod_file

    transitive_cache: Dict[str, Set[str]] = {}
    tool_to_files: Dict[str, Set[str]] = {}
    for node in tree.body:
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "execute_domain_tool":
            for stmt in ast.walk(node):
                if isinstance(stmt, ast.If) and isinstance(stmt.test, ast.Compare):
                    if isinstance(stmt.test.left, ast.Name) and stmt.test.left.id == "tool_name":
                        t_names: List[str] = []
                        for comp in stmt.test.comparators:
                            if isinstance(comp, ast.Constant) and isinstance(comp.value, str):
                                t_names.append(comp.value)
                            elif isinstance(comp, (ast.Tuple, ast.Set, ast.List)):
                                t_names.extend(
                                    e.value for e in comp.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)
                                )
                        called_files: Set[str] = set()
                        for sub in stmt.body:
                            for call in ast.walk(sub):
                                if isinstance(call, ast.Call) and isinstance(call.func, ast.Name):
                                    if call.func.id in func_to_file:
                                        root_f = func_to_file[call.func.id]
                                        if root_f not in transitive_cache:
                                            transitive_cache[root_f] = _collect_transitive_executor_files(root_f)
                                        called_files.update(transitive_cache[root_f])
                        for tn in t_names:
                            tool_to_files.setdefault(tn, set()).update(called_files)
    return tool_to_files


def _scan_error_codes_in_file(py_path: Path) -> Set[str]:
    found: Set[str] = set()
    tree = ast.parse(py_path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            fn = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
            if fn == "norm_result":
                for kw in node.keywords:
                    if kw.arg == "error":
                        err_ast._extract_codes_from_expr(kw.value, found)
        if isinstance(node, ast.Dict):
            for k, v in zip(node.keys, node.values):
                if isinstance(k, ast.Constant) and k.value == "errorCode":
                    err_ast._extract_codes_from_expr(v, found)
    return found


def _collect_fe_commands() -> Tuple[Set[str], Set[str]]:
    reg_txt = FE_REGISTRY_PATH.read_text(encoding="utf-8")
    # Lấy các command id dạng `'domain.method'` trong 3 mảng export của quantaCommandRegistry.ts
    listed_cmds: Set[str] = set()
    for block_name in ("CONSOLIDATED_QUANTA_COMMANDS", "LECTURER_EXTENDED_COMMANDS", "V3_DOMAIN_COMMANDS"):
        m = re.search(rf"{block_name}\s*=\s*\[(.*?)\]", reg_txt, re.DOTALL)
        if m:
            listed_cmds.update(re.findall(r"['\"]([a-zA-Z]+\.[a-zA-Z]+)['\"]", m.group(1)))

    registered_cmds: Set[str] = set()
    for ts_file in sorted(FE_COMMANDS_DIR.glob("*.ts")):
        txt = ts_file.read_text(encoding="utf-8", errors="ignore")
        registered_cmds.update(re.findall(r"register\(\s*['\"]([a-zA-Z]+\.[a-zA-Z]+)['\"]", txt))
    return listed_cmds, registered_cmds


def _primary_enum_actions(tool_name: str) -> List[Tuple[str, str]]:
    props = getattr(V3_TOOLS[tool_name].get("schema"), "properties", None) or {}
    for key in ("action", "operation", "reviewAction", "actionType", "mode", "scope"):
        ps = props.get(key)
        enums = list(getattr(ps, "enum", None) or []) if ps is not None else []
        if enums:
            return [(key, str(v)) for v in enums]
    return [("", "")]


def _check_narrator_for_tool(tool_name: str) -> Tuple[bool, str]:
    cmd_info = cmd_map.get(tool_name)
    cid = cmd_info[0] if cmd_info else tool_name
    pairs = _primary_enum_actions(tool_name)
    bad: List[str] = []
    for key, val in pairs:
        params: Dict[str, Any] = {}
        if key:
            params[key] = val
        if tool_name == "qgroup.chatManage" and val == "mute":
            params["muted"] = True
        elif tool_name == "qgroup.chatManage" and val == "pin":
            params["pinned"] = True
        elif tool_name == "qgroup.chatManage" and val == "hide_chat":
            params["hidden"] = True
        elif tool_name == "qgroup.sendMessage" and val == "single":
            params["targetName"] = "Nhóm chuyên môn"
        elif tool_name == "support.prepareTicket" and val == "feedback":
            params["rating"] = 5
        elif tool_name == "exam.export":
            params["format"] = "docx"
            params["examTitle"] = "Đề mẫu"

        exec_res = ExecutionResult(
            ok=True,
            status="completed",
            stepsExecuted=[{"id": "s1", "tool": tool_name, "ok": True, "error": ""}],
            stepOutputs={"s1": {"ok": True}},
            actions=[{"type": "virtual_hands", "data": {}}],
            v3Commands=[{"commandId": cid, "command": cid, "params": params, "deltaPayload": params}],
        )
        rep = build_fast_phase3_reply(exec_res, lambda _r: _SENTINEL_FALLBACK)
        if not rep or rep == _SENTINEL_FALLBACK:
            bad.append(f"{key}={val or 'default'}:fallback")
        elif _INTERNAL_TOOL_RE.search(rep):
            bad.append(f"{key}={val or 'default'}:tool_leak")
        elif tool_name == "qgroup.chatManage" and val != "mute" and "thông báo" in rep.lower():
            bad.append(f"{key}={val}:wrong_mute_fallback")
    if bad:
        return False, "; ".join(bad[:4])
    return True, f"✔ ({len(pairs)} action)"


_READ_OUTAGE_SAMPLE_ARGS: Dict[str, Dict[str, Any]] = {
    "billing.read": {"scope": "list_plans"},
    "doc.list": {"limit": 10},
    "doc.readPages": {"documentId": "doc-1", "startPage": 1, "endPage": 2},
    "doc.searchRag": {"query": "chương 1", "scope": "textbook"},
    "exam.list": {"scope": "exams", "limit": 10},
    "forum.listPosts": {"limit": 10},
    "qgroup.findContacts": {"kind": "channels", "limit": 10},
    "studyGroup.list": {"scope": "lecturer", "limit": 10},
    "web.search": {"query": "thông tư bộ giáo dục"},
}


async def _probe_read_tool_outage(tool_name: str) -> Tuple[bool, str]:
    orig_client = httpx.AsyncClient

    class _DeadTransport(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("Simulated microservice outage", request=request)

    class _DeadClient(orig_client):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            kwargs["transport"] = _DeadTransport()
            super().__init__(*args, **kwargs)

    ctx = {"userId": "u-matrix-test", "userEmail": "gv@uth.edu.vn", "userRole": "lecturer", "currentScreen": "dashboard"}
    sample_args = _READ_OUTAGE_SAMPLE_ARGS.get(tool_name, {})
    with mock.patch.dict(os.environ, {"QUANTA_ALLOW_CROSS_DB_FALLBACK": "0"}, clear=False), mock.patch("httpx.AsyncClient", _DeadClient):
        res = await execute_v3_tool(tool_name, sample_args, ctx, "test outage")
    ok = bool(res.get("ok"))
    err = str(res.get("error") or "").strip()
    if ok:
        return False, f"ok=True, items={len(res.get('items') or [])}"
    if not err:
        return False, "ok=False nhưng rỗng error"
    if tool_name == "doc.readPages" and err.startswith("DOCUMENT_NOT_FOUND"):
        return False, f"nhầm outage thành {err}"
    head = err.split(":", 1)[0]
    return True, f"✔ ({head})"


def _build_read_matrix_section(
    tool_to_exec: Dict[str, Set[str]],
    planner_all_tools: Set[str],
    v3_domain_all: Set[str],
    lecturer_view: Dict[str, Any],
    student_view: Dict[str, Any],
) -> Dict[str, Any]:
    read_tools = sorted(READ_TOOL_NAMES)
    columns = ("domain_role", "capability_spec", "error_catalog", "service_outage_honesty")
    stats = Counter({"total_cells": 0, "pass_cells": 0, "exception_cells": 0, "fail_cells": 0})
    rows: List[Dict[str, Any]] = []
    failures: List[str] = []

    for tool in read_tools:
        cells: Dict[str, str] = {}
        spec = CAPABILITY_SPECS.get(tool)
        in_v3_dom = tool in v3_domain_all
        in_plan_dom = tool in planner_all_tools
        role_ok = (
            spec is not None
            and (tool in lecturer_view) == ("lecturer" in spec.allowedRoles)
            and (tool in student_view) == ("student" in spec.allowedRoles)
        )
        cells["domain_role"] = "✔" if (in_v3_dom and in_plan_dom and role_ok) else f"✖ (v3={in_v3_dom},plan={in_plan_dom},role={role_ok})"

        if spec is not None and spec.readOnly and spec.confirmPolicy == "none":
            cells["capability_spec"] = "✔ (readOnly)"
        else:
            cells["capability_spec"] = f"✖ (spec={bool(spec)},ro={getattr(spec, 'readOnly', None)},pol={getattr(spec, 'confirmPolicy', None)})"

        exec_files = sorted(tool_to_exec.get(tool) or set())
        if not exec_files:
            cells["error_catalog"] = "✖ (không ánh xạ được executor)"
        else:
            codes: Set[str] = set()
            for ef in exec_files:
                codes.update(_scan_error_codes_in_file(EXECUTORS_DIR / ef))
            miss_codes = sorted(c for c in codes if c not in INTERNAL_ERR_CODE_VI_MAP)
            cells["error_catalog"] = f"✔ ({len(codes)} mã)" if not miss_codes else f"✖ (thiếu {','.join(miss_codes[:3])})"

        out_ok, out_lbl = asyncio.run(_probe_read_tool_outage(tool))
        cells["service_outage_honesty"] = out_lbl if out_ok else f"✖ ({out_lbl})"

        for col in columns:
            val = cells[col]
            stats["total_cells"] += 1
            if val.startswith("✔"):
                stats["pass_cells"] += 1
            else:
                stats["fail_cells"] += 1
                failures.append(f"{tool}.{col}: {val}")
        rows.append({"tool": tool, **cells})

    return {"readTools": read_tools, "rows": rows, "stats": dict(stats), "failures": failures}


def _build_matrix_report() -> Dict[str, Any]:
    hostile_mod = _load_hostile_args_module()
    tool_to_exec = _map_tools_to_executor_files()
    listed_fe_cmds, registered_fe_cmds = _collect_fe_commands()

    ui_backed_tools = {v[1] for v in ui_ledger.BACKED_AI_CALLABLE_FALSE.values() if v[0] == "v3_tool"}
    api_backed_tools = {t for specs in api_ledger.ATOMIC_ROUTE_TO_TOOL_ACTIONS.values() for (t, _act) in specs}

    write_tools = sorted(WRITE_TOOL_NAMES)
    planner_all_tools = {t for s in _PLANNER_DOMAIN_TOOL_MAP.values() for t in s}
    v3_domain_all = {t for s in V3_DOMAIN_TOOLS.values() for t in s}
    lecturer_view = _apply_role_tool_filter(dict(V3_TOOLS), "lecturer")
    student_view = _apply_role_tool_filter(dict(V3_TOOLS), "student")

    columns = (
        "domain_role",
        "capability_spec",
        "confirm_gate",
        "hostile_args",
        "error_catalog",
        "narrator",
        "fe_and_ledger",
    )
    rows: List[Dict[str, Any]] = []
    stats = Counter({"total_cells": 0, "pass_cells": 0, "exception_cells": 0, "fail_cells": 0})
    hostile_details: List[Dict[str, Any]] = []
    failures: List[str] = []
    used_exceptions: Set[Tuple[str, str]] = set()

    for tool in write_tools:
        cells: Dict[str, str] = {}

        # 1. Domain & Role
        spec = CAPABILITY_SPECS.get(tool)
        in_v3_dom = tool in v3_domain_all
        in_plan_dom = tool in planner_all_tools
        role_ok = (
            spec is not None
            and (tool in lecturer_view) == ("lecturer" in spec.allowedRoles)
            and (tool in student_view) == ("student" in spec.allowedRoles)
        )
        if in_v3_dom and in_plan_dom and role_ok:
            cells["domain_role"] = "✔"
        else:
            cells["domain_role"] = f"✖ (v3={in_v3_dom},plan={in_plan_dom},role={role_ok})"

        # 2. CapabilitySpec
        if spec is not None and not spec.readOnly:
            if spec.confirmPolicy != "none":
                cells["capability_spec"] = "✔"
            elif (tool, "capability_spec") in CONNECTOR_EXCEPTIONS:
                used_exceptions.add((tool, "capability_spec"))
                cells["capability_spec"] = "Ngoại lệ (chỉ sinh nháp)"
            else:
                cells["capability_spec"] = "✖ (confirmPolicy=none)"
        else:
            cells["capability_spec"] = "✖ (thiếu CapabilitySpec)"

        # 3. Confirm Gate (Layer A)
        props = getattr(V3_TOOLS[tool].get("schema"), "properties", None) or {}
        d_total = 0
        d_miss: List[str] = []
        for prop_name, prop_schema in props.items():
            for raw_val in list(getattr(prop_schema, "enum", None) or []):
                val = str(raw_val)
                if not any(v in val.lower() for v in layer_a.DANGER_VERBS):
                    continue
                d_total += 1
                if (tool, prop_name, val) in layer_a.DANGER_ENUM_EXCEPTIONS:
                    continue
                args = layer_a._build_confirm_args(tool, prop_name, val)
                if detect_confirm_from_registry(tool, args, bridge_getter=lambda: None) is None:
                    d_miss.append(f"{prop_name}={val}")
        if not d_miss:
            cells["confirm_gate"] = f"✔ ({d_total} enum)"
        else:
            cells["confirm_gate"] = f"✖ ({','.join(d_miss)})"

        # 4. Hostile Args (Layer B)
        actions = hostile_mod._iter_tool_actions(tool)
        covered = 0
        skipped = 0
        skip_reasons: Counter[str] = Counter()
        bad_skip: List[str] = []
        for act_key, act_val in actions:
            for cat in ("missing_params", "wrong_domain_id", "ambiguous_name"):
                args_b, reason = hostile_mod._build_hostile_args(tool, act_key, act_val, cat)
                if args_b is None:
                    skipped += 1
                    skip_reasons[reason] += 1
                    if reason in ("unclassified_tool", "unknown_category"):
                        bad_skip.append(f"{act_val}:{cat}={reason}")
                else:
                    covered += 1
        hostile_details.append({
            "tool": tool, "actions": len(actions), "covered": covered, "skipped": skipped, "reasons": dict(skip_reasons),
        })
        if covered > 0 and not bad_skip:
            cells["hostile_args"] = f"✔ ({covered}/{covered + skipped})"
        else:
            cells["hostile_args"] = f"✖ (cov={covered},bad={bad_skip})"

        # 5. Error Catalog (AST)
        exec_files = sorted(tool_to_exec.get(tool) or set())
        if not exec_files:
            cells["error_catalog"] = "✖ (không ánh xạ được executor)"
        else:
            codes: Set[str] = set()
            for ef in exec_files:
                codes.update(_scan_error_codes_in_file(EXECUTORS_DIR / ef))
            miss_codes = sorted(c for c in codes if c not in INTERNAL_ERR_CODE_VI_MAP)
            if not miss_codes:
                cells["error_catalog"] = f"✔ ({len(codes)} mã)"
            else:
                cells["error_catalog"] = f"✖ (thiếu {','.join(miss_codes[:3])})"

        # 6. Narrator Template
        n_ok, n_lbl = _check_narrator_for_tool(tool)
        cells["narrator"] = n_lbl if n_ok else f"✖ ({n_lbl})"

        # 7. FE Command & Ledger
        mapped = cmd_map.get(tool)
        cid = mapped[0] if mapped else ""
        fe_ok = bool(cid and cid in listed_fe_cmds and cid in registered_fe_cmds)
        in_ledger = (tool in ui_backed_tools) or (tool in api_backed_tools)
        if fe_ok and in_ledger:
            cells["fe_and_ledger"] = f"✔ ({cid})"
        elif fe_ok and (tool, "fe_and_ledger") in CONNECTOR_EXCEPTIONS:
            used_exceptions.add((tool, "fe_and_ledger"))
            cells["fe_and_ledger"] = f"Ngoại lệ ({cid})"
        else:
            cells["fe_and_ledger"] = f"✖ (cmd={cid or 'none'},fe={fe_ok},ledger={in_ledger})"

        for col in columns:
            val = cells[col]
            stats["total_cells"] += 1
            if val.startswith("✔"):
                stats["pass_cells"] += 1
            elif val.startswith("Ngoại lệ"):
                stats["exception_cells"] += 1
            else:
                stats["fail_cells"] += 1
                failures.append(f"{tool}.{col}: {val}")

        rows.append({"tool": tool, **cells})

    stale_exceptions = sorted(k for k in CONNECTOR_EXCEPTIONS if k not in used_exceptions)
    read_sec = _build_read_matrix_section(tool_to_exec, planner_all_tools, v3_domain_all, lecturer_view, student_view)
    combined_failures = failures + read_sec["failures"]
    return {
        "writeTools": write_tools,
        "readTools": read_sec["readTools"],
        "columns": columns,
        "rows": rows,
        "readRows": read_sec["rows"],
        "stats": dict(stats),
        "readStats": read_sec["stats"],
        "hostileDetails": hostile_details,
        "failures": combined_failures,
        "staleExceptions": stale_exceptions,
    }


def _render_markdown(report: Dict[str, Any]) -> str:
    st = report["stats"]
    rst = report["readStats"]
    total_tools = len(report["writeTools"]) + len(report["readTools"])
    total_cells = st["total_cells"] + rst["total_cells"]
    total_pass = st["pass_cells"] + rst["pass_cells"]
    total_exc = st["exception_cells"] + rst["exception_cells"]
    total_fail = st["fail_cells"] + rst["fail_cells"]
    lines = [
        "# Ma trận Đầu nối Toàn bộ 23 Công cụ Quanta v3 (Tự sinh từ code)",
        "",
        "> File này được tự sinh bởi `tests/contracts/test_connector_matrix.py` từ `WRITE_TOOL_NAMES`, `READ_TOOL_NAMES` / `V3_TOOLS` (không viết cứng danh sách).",
        "",
        f"- **Tổng công cụ phủ:** `{total_tools}/{len(V3_TOOLS)}` (`{len(report['writeTools'])}` ghi + `{len(report['readTools'])}` đọc)",
        f"- **Tổng số ô:** `{total_cells}` (`{len(report['writeTools'])} × 7 = {st['total_cells']}` ghi + `{len(report['readTools'])} × 4 = {rst['total_cells']}` đọc)",
        f"- **Đạt (`✔`):** `{total_pass}` (`{st['pass_cells']}` ghi + `{rst['pass_cells']}` đọc)",
        f"- **Ngoại lệ có giải trình:** `{total_exc}`",
        f"- **Thiếu (`✖`):** `{total_fail}`",
        "",
        "## 1. Bảng ma trận 14 Công cụ Ghi × 7 Đầu nối",
        "",
        "| Công cụ | Domain & Role | CapabilitySpec | Confirm Gate (A) | Hostile Args (B) | Error Catalog (AST) | Narrator | FE Cmd & Ledger |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in report["rows"]:
        lines.append(
            f"| `{r['tool']}` | {r['domain_role']} | {r['capability_spec']} | {r['confirm_gate']} "
            f"| {r['hostile_args']} | {r['error_catalog']} | {r['narrator']} | {r['fe_and_ledger']} |"
        )
    lines += [
        "",
        "## 2. Bảng ma trận 9 Công cụ Đọc × 4 Đầu nối",
        "",
        "| Công cụ | Domain & Role | CapabilitySpec (`readOnly` & `none`) | Error Catalog (AST) | Service Outage Honesty |",
        "|---|---|---|---|---|",
    ]
    for r in report["readRows"]:
        lines.append(
            f"| `{r['tool']}` | {r['domain_role']} | {r['capability_spec']} | {r['error_catalog']} | {r['service_outage_honesty']} |"
        )
    lines += [
        "",
        "## 3. Danh sách ngoại lệ kỹ thuật chính đáng",
        "",
        "| Công cụ | Đầu nối | Lý do |",
        "|---|---|---|",
    ]
    for (tool, col), reason in sorted(CONNECTOR_EXCEPTIONS.items()):
        lines.append(f"| `{tool}` | `{col}` | {reason} |")
    lines += [
        "",
        "## 4. Phân rã độ phủ đầu vào xấu (Lớp B) theo từng công cụ ghi",
        "",
        "| Công cụ | Số action | Covered | Skipped | Lý do skip |",
        "|---|---:|---:|---:|---|",
    ]
    for h in report["hostileDetails"]:
        reasons_txt = ", ".join(f"`{k}`: {v}" for k, v in sorted(h["reasons"].items())) or "—"
        lines.append(f"| `{h['tool']}` | {h['actions']} | {h['covered']} | {h['skipped']} | {reasons_txt} |")
    lines.append("")
    return "\n".join(lines)


class TestConnectorMatrix(unittest.TestCase):
    def test_write_tool_connector_matrix_complete_and_export(self) -> None:
        report = _build_matrix_report()
        MATRIX_OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
        MATRIX_OUT_PATH.write_text(_render_markdown(report), encoding="utf-8")

        st = report["stats"]
        rst = report["readStats"]
        total_tools = len(report["writeTools"]) + len(report["readTools"])
        print(
            f"[H2-MATRIX] write={len(report['writeTools'])}/{st['total_cells']} "
            f"read={len(report['readTools'])}/{rst['total_cells']} "
            f"total_tools={total_tools}/{len(V3_TOOLS)} "
            f"pass={st['pass_cells'] + rst['pass_cells']} "
            f"exceptions={st['exception_cells'] + rst['exception_cells']} "
            f"fail={st['fail_cells'] + rst['fail_cells']}"
        )
        self.assertEqual(total_tools, len(V3_TOOLS), "Write + Read tools must cover 100% of V3_TOOLS")
        self.assertEqual(report["staleExceptions"], [], f"Stale CONNECTOR_EXCEPTIONS: {report['staleExceptions']}")
        self.assertEqual(report["failures"], [], f"Unexplained connector gaps: {report['failures']}")


if __name__ == "__main__":
    unittest.main()
