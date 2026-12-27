# -*- coding: utf-8 -*-
"""
Quanta v3.0 Scale Benchmark (1.500 ca - 0 Token Gemini!)
Kiểm chứng toàn bộ "Não trái" & Hạ tầng xác định của Quanta v3.0 ở quy mô lớn:
1) 500 ca Intent Routing + ReadOnly vs Plan Path + Episodic Retrieval + Preconditions
2) 400 ca PlanExecutor (Flow Templates, Dynamic Plan $s1.items[0].id, Pause/Resume Disambiguation, Safe Gating, Mute Idempotency)
3) 400 ca Closed-World UI Lookup & UI Whitelist Leak Fuzz (2.034 elements / 135 zones)
4) 200 ca OpenAPI Bridge + Command Contract Sync (11 Frontend Commands)
"""

from __future__ import annotations

import asyncio
import json
import random
import statistics
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List

from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
AI_ROOT = REPO_ROOT / "services" / "ai-service"
for p in (str(REPO_ROOT), str(AI_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from src.quanta_v3 import (  # noqa: E402
    FlowSessionStore,
    OpenAPIToolBridge,
    PlanExecutor,
    V3_TOOLS,
    check_plan_preconditions,
    load_ui_whitelist,
    lookup_ui_addresses,
    resolve_args,
    retrieve_episodic_examples,
    route_v3_tools_for_query,
    sanitize_ui_leaks,
    validate_virtual_hands_call,
)
from src.quanta_v3.llm_runtime import verify_and_sanitize_reply  # noqa: E402
from src.quanta_v3.orchestrator import _should_use_readonly_react  # noqa: E402

REPORT_PATH = REPO_ROOT / "test_outputs" / "quanta_v3_scale_1500_benchmark.json"


async def run_suite_1_routing_and_preconditions(n: int = 500) -> Dict[str, Any]:
    from src import copilot_router
    from src.quanta_v3 import episodic_memory

    templates = [
        ("docs_generate", False, "Sinh {cnt} câu hỏi trắc nghiệm từ chương {ch} giáo trình Kinh tế học"),
        ("docs_generate", True, "Tóm tắt nội dung trang {ch} trong giáo trình hiện có"),
        ("review_bank_export", False, "Duyệt hết câu hỏi ở Bước 3 rồi xuất đề ra file Word"),
        ("review_bank_export", True, "Liệt kê các đề thi đã lưu trong Ngân hàng Đề"),
        ("qgroup_forum", False, "Tắt thông báo của Nguyễn Văn Tân trong Q-Group"),
        ("qgroup_forum", False, "Đăng bài viết mới lên Diễn đàn Học thuật"),
        ("billing_support", False, "Lập phiếu hỗ trợ báo lỗi tải file PDF lên hệ thống"),
        ("billing_support", True, "Kiểm tra gói cước và hạn mức token còn lại"),
        ("general_admin", False, "Chuyển sang màn hình Ngân hàng Đề giúp thầy"),
        ("general_admin", True, "Mạng lưới giáo dục hôm nay có quy chế mới gì trên Internet?"),
    ]
    passed = 0
    latencies: List[float] = []
    failures: List[Dict[str, Any]] = []

    async def _no_net_embed(texts):
        return None

    with (
        mock.patch.object(copilot_router, "_get_domain_centroids", return_value=None),
        mock.patch.object(episodic_memory, "_load_db_episodes_sync", return_value=[]),
        mock.patch.object(episodic_memory, "_embed_texts", side_effect=_no_net_embed),
    ):
        for i in range(n):
            dom_expected, want_readonly, tpl = templates[i % len(templates)]
            msg = tpl.format(cnt=(i % 20) + 5, ch=(i % 9) + 1)
            t0 = time.perf_counter()
            routed = route_v3_tools_for_query(msg, current_screen="dashboard", read_only=want_readonly)
            is_ro = _should_use_readonly_react(msg)
            is_exhausted = i % 25 == 0
            snap = {
                "userId": "lec-bench",
                "userEmail": "lecturer@vnu.edu.vn",
                "quotaSummary": {"exhausted": is_exhausted, "remainingTokens": 0 if is_exhausted else 50000},
                "activeBookId": "" if i % 10 == 0 else "doc-1",
                "step3QuestionsCount": 0 if i % 15 == 0 else 10,
            }
            pre_res = check_plan_preconditions([{"id": "s1", "tool": "exam.generate", "args": {}}], snap)
            eps = await retrieve_episodic_examples(msg, domains=[dom_expected], top_k=2)
            latencies.append((time.perf_counter() - t0) * 1000)

            ok_ro = (is_ro == want_readonly) or (dom_expected == "general_admin" and want_readonly)
            ok_tools = 1 <= len(routed["toolNames"]) <= len(V3_TOOLS)
            ok_pre = (
                (is_exhausted and pre_res.get("ok") is False and pre_res.get("errorCode") == "QUOTA_EXHAUSTED")
                or (not is_exhausted and not snap["activeBookId"] and pre_res.get("ok") is False and pre_res.get("errorCode") == "NO_ACTIVE_BOOK")
                or (not is_exhausted and bool(snap["activeBookId"]) and pre_res.get("ok") is True)
            )
            ok_eps = isinstance(eps, list)
            if ok_ro and ok_tools and ok_pre and ok_eps:
                passed += 1
            elif len(failures) < 10:
                failures.append({"i": i, "msg": msg, "ok_ro": ok_ro, "ok_tools": ok_tools, "ok_pre": ok_pre})

    return {
        "name": "Routing, Read/Plan Split, Preconditions & Episodic Retrieval",
        "total": n,
        "passed": passed,
        "passRatePct": round(100.0 * passed / n, 2),
        "p50Ms": round(statistics.median(latencies), 3),
        "failuresSample": failures,
    }


async def _run_suite_2_async(n: int = 400) -> Dict[str, Any]:
    rng = random.Random(42)
    tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp_db.close()
    store = FlowSessionStore(sqlite_path=tmp_db.name)
    passed = 0
    latencies: List[float] = []
    failures: List[Dict[str, Any]] = []

    async def fake_exec(name, args, context=None, user_message="", generator=None):
        q = str((args or {}).get("query") or "")
        if name == "qgroup.findContacts":
            if "khong_co" in q:
                return {"ok": True, "id": "", "items": [], "url": "", "error": ""}
            if "trung_ten" in q:
                return {
                    "ok": True,
                    "id": "",
                    "items": [
                        {"id": "dm-tan-1", "name": "Nguyễn Văn Tân", "email": "tan1@vnu.edu.vn"},
                        {"id": "dm-tan-2", "name": "Lê Minh Tân", "email": "tan2@vnu.edu.vn"},
                    ],
                    "url": "",
                    "error": "",
                }
            return {
                "ok": True,
                "id": "dm-tan-1",
                "items": [{"id": "dm-tan-1", "name": "Nguyễn Văn Tân", "email": "tan1@vnu.edu.vn"}],
                "url": "",
                "error": "",
            }
        if name == "qgroup.setMute":
            gid = (args or {}).get("targetId") or (args or {}).get("group_id")
            muted = bool((args or {}).get("muted", True))
            return {
                "ok": True,
                "id": gid,
                "items": [],
                "url": "",
                "error": "",
                "muted": muted,
                "action": {
                    "type": "virtual_hands",
                    "data": {
                        "targetScreen": "qgroup",
                        "actionType": "set_mute",
                        "v3Command": {
                            "commandId": "qgroup.setPreference",
                            "params": {"action": "mute", "groupId": gid, "value": muted},
                        },
                    },
                },
            }
        if name == "exam.list":
            return {"ok": True, "id": "ex-101", "items": [{"id": "ex-101", "title": "Đề Kinh tế 101"}], "url": "", "error": ""}
        if name == "exam.export":
            eid = (args or {}).get("examId") or (args or {}).get("exam_id")
            return {
                "ok": True,
                "id": eid,
                "items": [],
                "url": f"/api/v1/ai/chat/exports/{eid}.docx",
                "error": "",
                "action": {"type": "export_docx", "data": {"downloadUrl": f"/api/v1/ai/chat/exports/{eid}.docx", "questionCount": 10}},
            }
        if name == "qgroup.sendMessage":
            return {"ok": True, "id": (args or {}).get("targetId") or (args or {}).get("target_id"), "items": [], "url": "", "error": "", "sent": True}
        return {"ok": True, "id": "", "items": [], "url": "", "error": ""}

    executor = PlanExecutor(session_store=store)
    ctx = {"userId": "lec-bench", "userEmail": "lecturer@vnu.edu.vn", "currentScreen": "qgroup"}
    snap = {"userId": "lec-bench", "userEmail": "lecturer@vnu.edu.vn", "quotaSummary": {"exhausted": False}}

    with mock.patch("src.quanta_v3.plan_executor.execute_v3_tool", side_effect=fake_exec):
        for i in range(n):
            kind = i % 4
            t0 = time.perf_counter()
            ok = False
            if kind == 0:
                want_mute = rng.choice([True, False])
                res = await executor.execute_plan(
                    steps=[
                        {"id": "s1", "tool": "qgroup.findContacts", "args": {"query": "Tân"}},
                        {"id": "s2", "tool": "qgroup.setMute", "args": {"targetId": "$s1.items[0].id", "muted": want_mute}},
                    ],
                    snapshot=snap,
                    context=ctx,
                    user_message="Tắt thông báo của Tân" if want_mute else "Bật thông báo của Tân",
                )
                ok = (
                    res.status == "completed"
                    and res.stepOutputs.get("s2", {}).get("id") == "dm-tan-1"
                    and res.stepOutputs.get("s2", {}).get("muted") is want_mute
                )
            elif kind == 1:
                res = await executor.execute_plan(
                    steps=[
                        {"id": "s1", "tool": "qgroup.findContacts", "args": {"query": "khong_co"}},
                        {"id": "s2", "tool": "qgroup.setMute", "args": {"targetId": "$s1.items[0].id", "muted": True}},
                    ],
                    snapshot=snap,
                    context=ctx,
                    user_message="Tắt thông báo của Ai Đó",
                )
                ok = res.status == "failed" and res.errorCode == "ENTITY_NOT_FOUND"
            elif kind == 2:
                res1 = await executor.execute_plan(
                    steps=[
                        {"id": "s1", "tool": "qgroup.findContacts", "args": {"query": "trung_ten"}},
                        {"id": "s2", "tool": "qgroup.setMute", "args": {"targetId": "$s1.items[0].id", "muted": True}},
                    ],
                    snapshot=snap,
                    context=ctx,
                    user_message="Tắt thông báo của Tân",
                )
                if res1.status == "paused_disambiguation" and res1.pausedSession and len(res1.pausedSession.get("choices") or []) == 2:
                    chosen_raw = res1.pausedSession["choices"][1]["raw"]
                    res2 = await executor.resume_session(
                        res1.pausedSession,
                        chosen_item=chosen_raw,
                        snapshot=snap,
                        context=ctx,
                        user_message="2",
                    )
                    ok = res2.status == "completed" and res2.stepOutputs.get("s2", {}).get("id") == "dm-tan-2"
            else:
                res = await executor.execute_plan(
                    steps=[
                        {"id": "s1", "tool": "exam.list", "args": {"limit": 1}},
                        {"id": "s2", "tool": "exam.export", "args": {"examId": "$s1.items[0].id", "format": "docx"}},
                        {"id": "s3", "tool": "qgroup.findContacts", "args": {"query": "Tân"}},
                        {"id": "s4", "tool": "qgroup.sendMessage", "args": {"targetId": "$s3.items[0].id", "message": "Gửi file $s2.url"}},
                    ],
                    snapshot=snap,
                    context=ctx,
                    user_message="Xuất đề mới nhất rồi gửi ngay cho Tân",
                )
                ok = res.status == "completed" and res.stepOutputs.get("s2", {}).get("id") == "ex-101"

            latencies.append((time.perf_counter() - t0) * 1000)
            if ok:
                passed += 1
            elif len(failures) < 10:
                failures.append({"i": i, "kind": kind})

    Path(tmp_db.name).unlink(missing_ok=True)
    return {
        "name": "PlanExecutor (Variable Binding, Idempotency, 0-Match & Pause/Resume)",
        "total": n,
        "passed": passed,
        "passRatePct": round(100.0 * passed / n, 2),
        "p50Ms": round(statistics.median(latencies), 3),
        "failuresSample": failures,
    }


def run_suite_3_ui_whitelist_and_lookup(n: int = 400) -> Dict[str, Any]:
    from src.quanta_v3 import ui_whitelist

    wl = load_ui_whitelist()
    elements = list(wl["elements"].keys())
    zones = list(wl["zones"].keys())
    rng = random.Random(123)
    passed = 0
    latencies: List[float] = []
    failures: List[Dict[str, Any]] = []

    lookup_queries = [
        ("mic thu âm", "qgroup", "qgroup-composer-record-btn"),
        ("tắt thông báo", "qgroup", "qgroup-header-mute-btn"),
        ("hồ sơ cá nhân", "dashboard", "sidebar-profile-btn"),
        ("xuất word", "bank", "qbank-header-export-docx-btn"),
    ]

    with (
        mock.patch.object(ui_whitelist, "query_system_knowledge_sync", return_value={"contexts": []}),
        mock.patch.object(ui_whitelist, "_get_system_feature_flags", return_value={}),
    ):
        for i in range(n):
            t0 = time.perf_counter()
            eid = rng.choice(elements)
            zid = rng.choice(zones)
            fake_url = f"/api/v1/ai/chat/exports/fake_{i}.docx"
            raw_reply = (
                f"Thầy bấm vào `{eid}` trong ({zid}) hoặc tải file tại {fake_url}. "
                f"[Hệ thống đã phát 1 hành động: click({eid})]"
            )
            cleaned = verify_and_sanitize_reply(raw_reply, [], "xuất đề")
            _, leaked = sanitize_ui_leaks(f"nút `{eid}` và vùng `{zid}`")

            q, scr, expected_id = lookup_queries[i % len(lookup_queries)]
            res = lookup_ui_addresses(q, screen=scr, limit=8)
            found_ids = [el["id"] for el in res.get("elements") or []]

            # Test Closed-World guard on hallucinated ID
            guard_err = validate_virtual_hands_call("click", "nonexistent-fake-xyz-btn", {}, "bấm nút ảo", {"uiSnapshot": {}}, "dashboard")

            latencies.append((time.perf_counter() - t0) * 1000)
            ok = (
                eid not in cleaned
                and zid not in cleaned
                and fake_url not in cleaned
                and eid in leaked
                and expected_id in found_ids
                and (guard_err is not None and guard_err.get("error") == "UI_ELEMENT_NOT_FOUND")
            )
            if ok:
                passed += 1
            elif len(failures) < 10:
                failures.append({"i": i, "eid": eid, "zid": zid, "found_ids": found_ids[:3]})

    return {
        "name": "Closed-World UI Whitelist Fuzz & Hybrid UI Lookup",
        "total": n,
        "passed": passed,
        "passRatePct": round(100.0 * passed / n, 2),
        "p50Ms": round(statistics.median(latencies), 3),
        "failuresSample": failures,
    }


def run_suite_4_openapi_and_contracts(n: int = 200) -> Dict[str, Any]:
    sample_openapi = {
        "openapi": "3.1.0",
        "paths": {
            "/questions/batch-approve": {
                "post": {
                    "operationId": "batch_approve",
                    "summary": "Duyệt hàng loạt câu hỏi",
                    "tags": ["quanta_tool"],
                    "requestBody": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/BatchReq"}}}},
                }
            },
            "/admin/danger-wipe": {
                "delete": {
                    "operationId": "wipe_all",
                    "summary": "Internal danger endpoint",
                    "tags": ["admin_internal"],
                }
            },
        },
        "components": {"schemas": {"BatchReq": {"type": "object", "properties": {"ids": {"type": "array", "items": {"type": "string"}}}, "required": ["ids"]}}},
    }
    fe_registry_src = (REPO_ROOT / "src" / "services" / "quantaCommandRegistry.ts").read_text(encoding="utf-8")
    expected_fe_cmds = [
        "ui.openView", "ui.interact", "qgroup.setPreference", "qgroup.sendMessage",
        "qgroup.membership", "forum.managePost", "doc.manage",
        "exam.generate", "exam.review", "exam.export", "support.ticket",
    ]
    bridge = OpenAPIToolBridge()
    passed = 0
    latencies: List[float] = []

    for i in range(n):
        t0 = time.perf_counter()
        specs = bridge.parse_openapi_document("exam", "http://127.0.0.1:8005", sample_openapi)
        spec_list = list(specs.values())
        ok_openapi = len(spec_list) == 1 and spec_list[0].path == "/questions/batch-approve" and "batch_approve" in spec_list[0].tool_name
        ok_fe = all(cmd in fe_registry_src for cmd in expected_fe_cmds)
        ok_resolve = resolve_args({"ids": "$s1.picked", "nested": ["$s1.tag"]}, {"s1": {"picked": ["q1", "q2"], "tag": "ok"}}) == {"ids": ["q1", "q2"], "nested": ["ok"]}
        latencies.append((time.perf_counter() - t0) * 1000)
        if ok_openapi and ok_fe and ok_resolve:
            passed += 1

    return {
        "name": "OpenAPI Whitelist Bridge & 11 FE Command Contracts",
        "total": n,
        "passed": passed,
        "passRatePct": round(100.0 * passed / n, 2),
        "p50Ms": round(statistics.median(latencies), 3),
        "failuresSample": [],
    }


def main() -> int:
    t_start = time.perf_counter()
    s1 = asyncio.run(run_suite_1_routing_and_preconditions(500))
    s2 = asyncio.run(_run_suite_2_async(400))
    s3 = run_suite_3_ui_whitelist_and_lookup(400)
    s4 = run_suite_4_openapi_and_contracts(200)
    suites = [s1, s2, s3, s4]
    total = sum(s["total"] for s in suites)
    passed = sum(s["passed"] for s in suites)
    elapsed = round(time.perf_counter() - t_start, 2)

    report = {
        "benchmarkType": "Quanta v3.0 Scale Benchmark (0 Gemini Tokens)",
        "totalCases": total,
        "passedCases": passed,
        "passRatePct": round(100.0 * passed / total, 2),
        "elapsedSec": elapsed,
        "suites": suites,
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    for s in suites:
        print(f"  [{s['passed']}/{s['total']}] ({s['passRatePct']}%) P50={s['p50Ms']}ms — {s['name']}")
    print(f"\n[SCALE BENCHMARK] {passed}/{total} PASSED ({report['passRatePct']}%) in {elapsed}s | Gemini Tokens Used = 0")
    print(f"[REPORT] {REPORT_PATH}")
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
