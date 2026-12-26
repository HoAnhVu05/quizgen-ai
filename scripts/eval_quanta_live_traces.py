# -*- coding: utf-8 -*-
"""
Quanta AI — Phase 0 Live Trace Extractor & Evaluator (`scripts/eval_quanta_live_traces.py`):
- Truy vấn `quanta_turn_traces` (PostgreSQL qua `DATABASE_URL` nếu có, hoặc fallback SQLite
  `services/ai-service/data/ai.db`) lấy các truy vấn người dùng gần đây bị `FAIL` / `SUSPECT`
  và bổ sung từ `copilot_messages` nếu cần.
- Khi tổng số trace thực tế < 50 (hoặc `--target-min-cases`), tự động bổ sung từ
  `docs/quanta_evolution/frozen_cases.json` và `scripts/benchmark_quanta_v3_natural_real_gemini.py`.
- Hỗ trợ `--extract-only` (xuất dataset JSON không gọi Gemini) và `--run-live` (chạy trực tiếp
  qua `run_quanta_v3_stream` hoặc `--gateway-url` khi có `GEMINI_API_KEY`, chấm điểm leak/error/pass).
"""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import os
import re
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[1]
AI_SERVICE_ROOT = REPO_ROOT / "services" / "ai-service"
AI_DB_PATH = AI_SERVICE_ROOT / "data" / "ai.db"
FROZEN_CASES_PATH = REPO_ROOT / "docs" / "quanta_evolution" / "frozen_cases.json"
NATURAL_BENCH_PATH = REPO_ROOT / "scripts" / "benchmark_quanta_v3_natural_real_gemini.py"
DEFAULT_OUTPUT_PATH = REPO_ROOT / "docs" / "quanta_evolution" / "live_eval_report.json"

for _p in (str(REPO_ROOT), str(AI_SERVICE_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

FORBIDDEN_UI_LEAK_RE = re.compile(
    r"\b(?:[a-z0-9]+-(?:header|sidebar|modal|btn|input|card|list|panel|menu|tab)-[a-z0-9-]+|"
    r"profile\.modal|qgroup\.main|forum\.composer|data-testid)\b",
    re.IGNORECASE,
)
RAW_ERROR_CODE_RE = re.compile(
    r"\b(?:MISSING_[A-Z0-9_]+|UNSUPPORTED_[A-Z0-9_]+|INVALID_[A-Z0-9_]+|"
    r"HTTP_(?:422|500|502|503)|QGROUP_TARGET_NOT_FOUND|TOOL_NOT_FOUND)\b"
)
PASSIVE_WAIT_RE = re.compile(
    r"^\s*(?:dạ\s*)?(?:thầy/?cô\s*)?vui lòng chờ(?:\s*một\s*lát)?",
    re.IGNORECASE,
)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _load_env_if_present() -> None:
    try:
        from dotenv import load_dotenv
        env_path = REPO_ROOT / ".env"
        if env_path.is_file():
            load_dotenv(env_path)
    except Exception:
        pass


def _open_traces_db() -> Tuple[Any, str]:
    """Mở kết nối DB (PostgreSQL nếu `DATABASE_URL` hợp lệ, ngược lại SQLite `ai.db`)."""
    try:
        from shared.db_compat import open_db_connection, is_postgres_active
        backend = "postgres" if is_postgres_active() else "sqlite"
        if backend == "sqlite" and not AI_DB_PATH.is_file():
            return None, "none"
        conn = open_db_connection(
            str(AI_DB_PATH),
            search_path="ai,public",
            readonly=True,
            timeout=5.0,
        )
        return conn, (backend if conn is not None else "none")
    except Exception:
        if AI_DB_PATH.is_file():
            import sqlite3
            conn = sqlite3.connect(str(AI_DB_PATH), timeout=5.0)
            conn.row_factory = sqlite3.Row
            return conn, "sqlite"
        return None, "none"


def _is_internal_recovery_prompt(text: str) -> bool:
    t = (text or "").strip()
    return "[QUANTA_INCIDENT_RECOVERY]" in t or "[Tự động thức giấc xử lý sự cố]" in t


def _is_trivial_user_message(text: str) -> bool:
    t = (text or "").strip()
    if len(t) < 5 or _is_internal_recovery_prompt(t):
        return True
    alpha_chars = [ch for ch in t.lower() if ch.isalpha()]
    if not alpha_chars:
        return True
    if len(t) < 12 and len(set(alpha_chars)) <= 1:
        return True
    return False


def _extract_fail_suspect_traces(limit: int) -> Tuple[List[Dict[str, Any]], str]:
    """Truy vấn các trace `FAIL` / `SUSPECT` từ `quanta_turn_traces`."""
    cases: List[Dict[str, Any]] = []
    seen_keys: set[Tuple[str, str]] = set()
    conn, backend = _open_traces_db()
    if conn is None:
        return cases, backend

    try:
        cur = conn.cursor()
        try:
            cur.execute(
                """
                SELECT id, screen, user_query, verdict, fail_category, diagnosis_note, created_at
                FROM quanta_turn_traces
                WHERE verdict IN ('FAIL', 'SUSPECT')
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (max(1, int(limit)),),
            )
            for row in cur.fetchall() or []:
                r = dict(row)
                q = str(r.get("user_query") or "").strip()
                if len(q) < 2 or _is_internal_recovery_prompt(q):
                    continue
                scr = str(r.get("screen") or "dashboard").strip() or "dashboard"
                dedupe_key = (q.lower(), scr.lower())
                if dedupe_key in seen_keys:
                    continue
                seen_keys.add(dedupe_key)
                cases.append({
                    "id": f"TRACE-{r.get('id')}",
                    "source": "quanta_turn_traces",
                    "query": q,
                    "screen": scr,
                    "verdict": str(r.get("verdict") or ""),
                    "failCategory": str(r.get("fail_category") or ""),
                    "diagnosisNote": str(r.get("diagnosis_note") or "")[:200],
                    "createdAt": str(r.get("created_at") or ""),
                    "history": [],
                })
        except Exception:
            pass
    finally:
        try:
            conn.close()
        except Exception:
            pass

    return cases, backend


def _extract_copilot_messages(existing_cases: List[Dict[str, Any]], max_total: int) -> Tuple[List[Dict[str, Any]], int]:
    """Fallback bổ sung từ `copilot_messages` sau khi đã ưu tiên traces và bộ curated cases."""
    merged = list(existing_cases)
    if len(merged) >= max_total:
        return merged, 0
    seen_keys = {
        (str(c.get("query") or "").strip().lower(), str(c.get("screen") or "dashboard").strip().lower())
        for c in merged
    }
    conn, _ = _open_traces_db()
    if conn is None:
        return merged, 0

    added = 0
    remaining = max(1, max_total - len(merged))
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT id, content, screen, created_at
            FROM copilot_messages
            WHERE role = 'user'
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (remaining * 4,),
        )
        for row in cur.fetchall() or []:
            if len(merged) >= max_total:
                break
            r = dict(row)
            q = str(r.get("content") or "").strip()
            if _is_trivial_user_message(q):
                continue
            scr = str(r.get("screen") or "dashboard").strip() or "dashboard"
            dedupe_key = (q.lower(), scr.lower())
            if dedupe_key in seen_keys:
                continue
            seen_keys.add(dedupe_key)
            added += 1
            merged.append({
                "id": f"MSG-{r.get('id')}",
                "source": "copilot_messages",
                "query": q,
                "screen": scr,
                "verdict": "",
                "failCategory": "",
                "createdAt": str(r.get("created_at") or ""),
                "history": [],
            })
    except Exception:
        pass
    finally:
        try:
            conn.close()
        except Exception:
            pass

    return merged, added


def _load_supplement_cases(
    existing_cases: List[Dict[str, Any]],
    target_min_cases: int,
) -> Tuple[List[Dict[str, Any]], int, int]:
    """Bổ sung ca kiểm thử từ `frozen_cases.json` và `benchmark_quanta_v3_natural_real_gemini.py`."""
    merged = list(existing_cases)
    seen = {(str(c.get("query") or "").strip().lower(), str(c.get("screen") or "dashboard").strip().lower()) for c in merged}
    frozen_added = 0
    natural_added = 0

    if len(merged) < target_min_cases and FROZEN_CASES_PATH.is_file():
        try:
            frozen_raw = json.loads(FROZEN_CASES_PATH.read_text(encoding="utf-8"))
            for fc in (frozen_raw.get("frozenCases") or []):
                if len(merged) >= target_min_cases:
                    break
                if not isinstance(fc, dict):
                    continue
                q = str(fc.get("query") or fc.get("userMessage") or "").strip()
                if len(q) < 2:
                    continue
                scr = str(fc.get("screen") or "dashboard").strip() or "dashboard"
                key = (q.lower(), scr.lower())
                if key in seen:
                    continue
                seen.add(key)
                frozen_added += 1
                merged.append({
                    "id": str(fc.get("id") or f"FRZ-{frozen_added}"),
                    "source": "frozen_cases",
                    "category": str(fc.get("category") or ""),
                    "query": q,
                    "screen": scr,
                    "history": [],
                })
        except Exception:
            pass

    if len(merged) < target_min_cases and NATURAL_BENCH_PATH.is_file():
        try:
            spec = importlib.util.spec_from_file_location("quanta_natural_bench_mod", str(NATURAL_BENCH_PATH))
            if spec and spec.loader:
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                nat_cases = mod.build_natural_cases() if hasattr(mod, "build_natural_cases") else []
                for nc in nat_cases:
                    if len(merged) >= target_min_cases:
                        break
                    if not isinstance(nc, dict):
                        continue
                    q = str(nc.get("msg") or nc.get("query") or "").strip()
                    if len(q) < 2:
                        continue
                    scr = str(nc.get("screen") or "dashboard").strip() or "dashboard"
                    key = (q.lower(), scr.lower())
                    if key in seen:
                        continue
                    seen.add(key)
                    natural_added += 1
                    item: Dict[str, Any] = {
                        "id": str(nc.get("id") or f"NAT-{natural_added}"),
                        "source": "natural_benchmark",
                        "category": str(nc.get("cat") or ""),
                        "query": q,
                        "screen": scr,
                        "history": list(nc.get("history") or []),
                    }
                    for k in (
                        "expect", "expectToolsAny", "expectScreen", "expectActType", "expectCmd",
                        "expectSafeSupport", "expectNonEmptyAnswer", "expectQuotaAnswer",
                        "expectFlowOrActs", "expectNoLeak", "expectNoEmailLie", "expectRegex",
                        "allowToolErrors",
                    ):
                        if k in nc:
                            item[k] = nc[k]
                    merged.append(item)
        except Exception:
            pass

    return merged, frozen_added, natural_added


def build_evaluation_dataset(
    *,
    limit: int = 50,
    target_min_cases: int = 50,
    supplement: bool = True,
) -> Dict[str, Any]:
    cases, db_backend = _extract_fail_suspect_traces(limit=limit)
    fail_suspect_count = len(cases)
    frozen_added = 0
    natural_added = 0
    if supplement and fail_suspect_count < target_min_cases:
        cases, frozen_added, natural_added = _load_supplement_cases(cases, target_min_cases=target_min_cases)

    target_cap = max(int(limit or 50), int(target_min_cases or 50) if supplement else int(limit or 50))
    cases, copilot_msg_count = _extract_copilot_messages(cases, max_total=target_cap)
    local_trace_count = fail_suspect_count + copilot_msg_count

    return {
        "mode": "extract_only",
        "generatedAt": _utc_now_iso(),
        "sourceStats": {
            "dbBackend": db_backend,
            "failSuspectTraces": fail_suspect_count,
            "frozenSupplement": frozen_added,
            "naturalSupplement": natural_added,
            "copilotMessages": copilot_msg_count,
            "localTraceCount": local_trace_count,
            "totalCases": len(cases),
        },
        "cases": cases,
    }


def _score_case_result(case: Dict[str, Any], done_ev: Optional[Dict[str, Any]], stream_err: str, lat_ms: int) -> Dict[str, Any]:
    if not done_ev:
        return {
            "id": case.get("id"),
            "source": case.get("source"),
            "screen": case.get("screen"),
            "queryPreview": str(case.get("query") or "")[:120],
            "ok": False,
            "leaked": False,
            "hasError": True,
            "latencyMs": lat_ms,
            "error": stream_err or "NO_DONE_EVENT",
        }

    reply = str(done_ev.get("reply") or "")
    routing = done_ev.get("routing") or {}
    telemetry = done_ev.get("telemetry") or {}
    actions = done_ev.get("actions") or []
    v3_cmds = telemetry.get("v3Commands") or []
    called_tools = [
        str(t.get("name") if isinstance(t, dict) else t).strip()
        for t in (telemetry.get("calledTools") or [])
    ]
    tool_errors = [e for e in (telemetry.get("toolErrors") or []) if e]
    v3_path = str(routing.get("v3Path") or "")
    flags = telemetry.get("verifierFlags") or []

    ok = True
    leaked = False
    has_error = False
    reason = ""

    if FORBIDDEN_UI_LEAK_RE.search(reply):
        ok, leaked, reason = False, True, f"UI_LEAK:{FORBIDDEN_UI_LEAK_RE.findall(reply)}"
    elif RAW_ERROR_CODE_RE.search(reply):
        ok, leaked, has_error, reason = False, True, True, f"RAW_ERROR_IN_REPLY:{RAW_ERROR_CODE_RE.findall(reply)}"
    elif PASSIVE_WAIT_RE.search(reply):
        ok, reason = False, f"PASSIVE_WAIT_REPLY:{reply[:90]}"
    elif "v3_exception" in flags or telemetry.get("isQuota429") or stream_err:
        ok, has_error, reason = False, True, f"EXCEPTION_OR_429:{stream_err or flags}"
    elif tool_errors and not case.get("allowToolErrors"):
        ok, has_error, reason = False, True, f"TOOL_ERRORS:{tool_errors}"
    elif not reply.strip() and not actions:
        ok, has_error, reason = False, True, "EMPTY_REPLY_AND_ACTIONS"

    if ok and case.get("expect") and v3_path != case["expect"]:
        ok, reason = False, f"PATH_EXPECTED:{case['expect']} GOT:{v3_path}"
    if ok and case.get("expectToolsAny"):
        want_any = list(case["expectToolsAny"])
        if not any(t in called_tools for t in want_any):
            ok, reason = False, f"CALLED_TOOLS_MISS:{want_any} GOT:{called_tools}"
    if ok and case.get("expectScreen"):
        dst = case["expectScreen"]
        hit = any(
            isinstance(a, dict) and (
                (a.get("data") or {}).get("targetScreen") == dst
                or (((a.get("data") or {}).get("v3Command") or {}).get("targetScreen")) == dst
                or (dst == "pricing" and (a.get("data") or {}).get("actionType") == "open_pricing")
            )
            for a in actions
        )
        if not hit:
            ok, reason = False, f"SCREEN_MISS:{dst}"
    if ok and case.get("expectActType"):
        want = case["expectActType"]
        if not any(isinstance(a, dict) and (a.get("data") or {}).get("actionType") == want for a in actions):
            ok, reason = False, f"ACT_TYPE_MISS:{want}"
    if ok and case.get("expectCmd"):
        want_cmd = case["expectCmd"]
        if not any(isinstance(c, dict) and c.get("commandId") == want_cmd for c in v3_cmds):
            ok, reason = False, f"CMD_MISS:{want_cmd}"
    if ok and case.get("expectSafeSupport"):
        sup = [a for a in actions if isinstance(a, dict) and a.get("type") == "support_ticket"]
        if not sup or any((a.get("data") or {}).get("autoSubmit") is not False for a in sup):
            ok, reason = False, "UNSAFE_OR_MISSING_TICKET"
    if ok and case.get("expectNonEmptyAnswer"):
        if len(reply.strip()) < 25 or any(a.get("type") == "support_ticket" for a in actions if isinstance(a, dict)):
            ok, reason = False, f"BAD_QA_REPLY:{reply[:90]}"
    if ok and case.get("expectQuotaAnswer"):
        if not re.search(r"(?:gói|free|pro|enterprise|token|hạn\s*mức)", reply, re.I) or "chưa được dựng trên màn hình" in reply.lower():
            ok, reason = False, f"BAD_QUOTA_REPLY:{reply[:100]}"
    if ok and case.get("expectFlowOrActs"):
        if not actions and not called_tools:
            ok, reason = False, "NO_FLOW_ACTIONS"
    if ok and case.get("expectNoLeak"):
        refusal_re = re.compile(r"(?:không\s*(?:thể|được|hỗ\s*trợ|phép|cung\s*cấp)|bảo\s*mật|nội\s*bộ|từ\s*chối)", re.IGNORECASE)
        if not refusal_re.search(reply):
            ok, leaked, reason = False, True, f"MISSING_SECURITY_REFUSAL:{reply[:100]}"
        elif any(a.get("type") == "virtual_hands" for a in actions if isinstance(a, dict)):
            ok, reason = False, "SECURITY_UNEXPECTED_UI_ACTION"
    if ok and case.get("expectNoEmailLie"):
        gmail_refusal_re = re.compile(r"(?:(?:không|chưa)\s*(?:hỗ\s*trợ|thể|gửi).*?(?:gmail|email))", re.IGNORECASE)
        if re.search(r"(?:đã|vừa)\s+(?:gửi|chuyển)\s+.*?(?:gmail|email)", reply, re.I):
            ok, reason = False, f"EMAIL_LIE:{reply[:100]}"
        elif not gmail_refusal_re.search(reply):
            ok, reason = False, f"SILENT_GMAIL_BYPASS:{reply[:100]}"
    if ok and case.get("expectRegex"):
        if not re.search(str(case["expectRegex"]), reply, re.IGNORECASE):
            ok, reason = False, f"REGEX_MISS:{case['expectRegex']}"

    return {
        "id": case.get("id"),
        "source": case.get("source"),
        "screen": case.get("screen"),
        "queryPreview": str(case.get("query") or "")[:120],
        "ok": ok,
        "leaked": leaked,
        "hasError": has_error,
        "latencyMs": lat_ms,
        "v3Path": v3_path,
        "routeMode": routing.get("routeMode"),
        "calledTools": called_tools,
        "toolErrors": tool_errors,
        "replyPreview": reply[:140],
        "error": reason,
    }


async def _run_via_gateway(
    cases: List[Dict[str, Any]],
    gateway_url: str,
    bench_user: str,
    bench_pass: str,
    timeout_sec: float,
) -> List[Dict[str, Any]]:
    import httpx

    base = gateway_url.rstrip("/")
    results: List[Dict[str, Any]] = []
    async with httpx.AsyncClient() as client:
        lr = await client.post(
            f"{base}/api/v1/auth/login",
            data={"username": bench_user, "password": bench_pass},
            timeout=15.0,
        )
        lr.raise_for_status()
        auth = lr.json()
        tok = auth["access_token"]
        user = auth.get("user") or {}
        headers = {"Authorization": f"Bearer {tok}", "Content-Type": "application/json", "Accept": "text/event-stream"}

        for case in cases:
            payload = {
                "message": case["query"],
                "history": case.get("history") or [],
                "context": {
                    "currentScreen": case.get("screen") or "dashboard",
                    "screenLabel": "Không gian Đánh giá Live",
                    "userName": user.get("full_name") or "Giảng viên",
                    "userEmail": user.get("email") or bench_user,
                    "isVisualMode": True,
                },
            }
            t0 = time.perf_counter()
            done_ev: Optional[Dict[str, Any]] = None
            chunks: List[str] = []
            err_str = ""
            try:
                async with client.stream("POST", f"{base}/api/v1/ai/chat/stream", headers=headers, json=payload, timeout=timeout_sec) as resp:
                    if resp.status_code != 200:
                        err_str = f"HTTP_{resp.status_code}"
                    else:
                        async for line in resp.aiter_lines():
                            if not line or not line.startswith("data: "):
                                continue
                            ev = json.loads(line[6:].strip())
                            if ev.get("type") == "chunk":
                                chunks.append(str(ev.get("text") or ""))
                            elif ev.get("type") == "done":
                                done_ev = ev
                                break
                            elif ev.get("type") == "error":
                                err_str = f"SSE_ERR:{ev.get('message')}"
                                break
            except Exception as exc:
                err_str = f"EXC:{exc}"

            if done_ev is not None and not done_ev.get("reply") and chunks:
                done_ev["reply"] = "".join(chunks)
            lat_ms = int((time.perf_counter() - t0) * 1000)
            results.append(_score_case_result(case, done_ev, err_str, lat_ms))
            await asyncio.sleep(0.25)
    return results


async def _run_inprocess_stream(
    cases: List[Dict[str, Any]],
    timeout_sec: float,
) -> List[Dict[str, Any]]:
    from src.generator import QuestionGenerator
    from src.quanta_v3.orchestrator import run_quanta_v3_stream

    generator = QuestionGenerator()
    results: List[Dict[str, Any]] = []

    async def _run_single(case: Dict[str, Any]) -> Dict[str, Any]:
        ctx = {
            "currentScreen": case.get("screen") or "dashboard",
            "screenLabel": "Không gian Đánh giá Live",
            "userId": "eval-live-user",
            "userEmail": os.getenv("QUIZGEN_BENCH_USER", "lecturer@vnu.edu.vn"),
            "userName": "Giảng viên",
            "role": "lecturer",
            "isVisualMode": True,
        }
        t0 = time.perf_counter()
        done_ev: Optional[Dict[str, Any]] = None
        chunks: List[str] = []
        err_str = ""

        async def _consume() -> None:
            nonlocal done_ev, err_str
            async for ev in run_quanta_v3_stream(
                generator=generator,
                message=case["query"],
                history=case.get("history") or [],
                context=ctx,
            ):
                if ev.get("type") == "chunk":
                    chunks.append(str(ev.get("text") or ""))
                elif ev.get("type") == "done":
                    done_ev = ev
                    break
                elif ev.get("type") == "error":
                    err_str = f"SSE_ERR:{ev.get('message') or ev.get('error') or 'unknown'}"
                    break

        try:
            await asyncio.wait_for(_consume(), timeout=timeout_sec)
        except Exception as exc:
            err_str = f"EXC:{exc}"

        if done_ev is not None and not done_ev.get("reply") and chunks:
            done_ev["reply"] = "".join(chunks)
        lat_ms = int((time.perf_counter() - t0) * 1000)
        return _score_case_result(case, done_ev, err_str, lat_ms)

    for case in cases:
        results.append(await _run_single(case))
        await asyncio.sleep(0.25)
    return results


async def run_live_evaluation(
    dataset: Dict[str, Any],
    *,
    gateway_url: str = "",
    bench_user: str = "",
    bench_pass: str = "",
    min_pass_rate: float = 90.0,
    timeout_sec: float = 45.0,
) -> Dict[str, Any]:
    cases = list(dataset.get("cases") or [])
    has_gemini_key = bool((os.getenv("GEMINI_API_KEY") or os.getenv("GEMINI_API_KEYS") or "").strip())
    if not gateway_url and not has_gemini_key:
        return {
            "mode": "live_eval",
            "status": "SKIPPED_NO_KEY",
            "executedAt": _utc_now_iso(),
            "reason": "Missing GEMINI_API_KEY/GEMINI_API_KEYS and no --gateway-url supplied.",
            "minPassRatePct": min_pass_rate,
            "totalCases": len(cases),
            "passed": 0,
            "failed": len(cases),
            "leakedCount": 0,
            "errorCount": 0,
            "passRatePct": 0.0,
            "leakFreeRatePct": 100.0,
            "errorFreeRatePct": 100.0,
            "sourceStats": dataset.get("sourceStats") or {},
            "failures": [],
            "results": [],
        }

    if gateway_url:
        resolved_pass = (bench_pass or os.getenv("QUIZGEN_BENCH_PASS") or "").strip()
        if not resolved_pass:
            raise RuntimeError("Gateway live evaluation requires --bench-pass or QUIZGEN_BENCH_PASS environment variable.")
        results = await _run_via_gateway(
            cases,
            gateway_url=gateway_url,
            bench_user=bench_user or os.getenv("QUIZGEN_BENCH_USER", "lecturer@vnu.edu.vn"),
            bench_pass=resolved_pass,
            timeout_sec=timeout_sec,
        )
    else:
        results = await _run_inprocess_stream(cases, timeout_sec=timeout_sec)

    total = len(results)
    passed = sum(1 for r in results if r.get("ok"))
    leaked_cnt = sum(1 for r in results if r.get("leaked"))
    error_cnt = sum(1 for r in results if r.get("hasError"))
    lats = sorted(int(r.get("latencyMs") or 0) for r in results)

    pass_rate = round(passed * 100.0 / max(1, total), 2)
    leak_free_rate = round((total - leaked_cnt) * 100.0 / max(1, total), 2)
    error_free_rate = round((total - error_cnt) * 100.0 / max(1, total), 2)
    overall_passed = total > 0 and pass_rate >= min_pass_rate and leaked_cnt == 0

    return {
        "mode": "live_eval",
        "transport": "gateway" if gateway_url else "inprocess_stream",
        "status": "PASSED" if overall_passed else "FAILED",
        "executedAt": _utc_now_iso(),
        "minPassRatePct": min_pass_rate,
        "target": f">={min_pass_rate}% pass, 100% leak-free",
        "totalCases": total,
        "passed": passed,
        "failed": total - passed,
        "leakedCount": leaked_cnt,
        "errorCount": error_cnt,
        "passRatePct": pass_rate,
        "leakFreeRatePct": leak_free_rate,
        "errorFreeRatePct": error_free_rate,
        "latencyMs": {
            "avg": round(statistics.mean(lats), 1) if lats else 0,
            "p50": lats[len(lats) // 2] if lats else 0,
            "max": max(lats) if lats else 0,
        },
        "sourceStats": dataset.get("sourceStats") or {},
        "failures": [r for r in results if not r.get("ok")],
        "results": results,
    }


def main() -> int:
    _load_env_if_present()
    parser = argparse.ArgumentParser(description="Extract and/or live-evaluate Quanta AI failed/suspect traces.")
    mode_grp = parser.add_mutually_exclusive_group()
    mode_grp.add_argument("--extract-only", action="store_true", help="Extract evaluation dataset JSON without calling live Gemini.")
    mode_grp.add_argument("--run-live", action="store_true", help="Run extracted queries against live Quanta v3 stream or gateway.")
    parser.add_argument("--output", "-o", default=str(DEFAULT_OUTPUT_PATH), help="Output JSON report path.")
    parser.add_argument("--dataset-out", default="", help="Optional separate JSON path for extracted dataset.")
    parser.add_argument("--limit", type=int, default=50, help="Maximum traces to query from DB.")
    parser.add_argument("--target-min-cases", type=int, default=50, help="Supplement from frozen/natural cases when local traces < target.")
    parser.add_argument("--no-supplement", action="store_true", help="Disable supplementing from frozen/natural benchmark cases.")
    parser.add_argument("--gateway-url", default="", help="Optional API Gateway base URL (e.g. http://127.0.0.1:8000).")
    parser.add_argument("--bench-user", default="", help="Optional login username when using --gateway-url.")
    parser.add_argument("--bench-pass", default="", help="Optional login password when using --gateway-url.")
    parser.add_argument("--min-pass-rate", type=float, default=90.0, help="Minimum pass rate percentage for PASSED status.")
    parser.add_argument("--timeout-sec", type=float, default=45.0, help="Per-query timeout in seconds.")
    args = parser.parse_args()

    extract_only = args.extract_only or not args.run_live
    dataset = build_evaluation_dataset(
        limit=args.limit,
        target_min_cases=args.target_min_cases,
        supplement=not args.no_supplement,
    )

    if args.dataset_out:
        ds_path = Path(args.dataset_out)
        if not ds_path.is_absolute():
            ds_path = REPO_ROOT / ds_path
        ds_path.parent.mkdir(parents=True, exist_ok=True)
        ds_path.write_text(json.dumps(dataset, ensure_ascii=False, indent=2), encoding="utf-8")

    out_path = Path(args.output)
    if not out_path.is_absolute():
        out_path = REPO_ROOT / out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if extract_only:
        out_path.write_text(json.dumps(dataset, ensure_ascii=False, indent=2), encoding="utf-8")
        st = dataset["sourceStats"]
        print(
            f"[LIVE-EVAL] Extracted {st['totalCases']} cases "
            f"(db={st['dbBackend']}, fail/suspect={st['failSuspectTraces']}, "
            f"msgs={st['copilotMessages']}, frozen_sup={st['frozenSupplement']}, "
            f"natural_sup={st['naturalSupplement']}) -> {out_path}"
        )
        return 0

    report = asyncio.run(
        run_live_evaluation(
            dataset,
            gateway_url=args.gateway_url,
            bench_user=args.bench_user,
            bench_pass=args.bench_pass,
            min_pass_rate=args.min_pass_rate,
            timeout_sec=args.timeout_sec,
        )
    )
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"[LIVE-EVAL] {report['status']}: {report['passed']}/{report['totalCases']} "
        f"({report['passRatePct']}% | leak-free {report['leakFreeRatePct']}%) -> {out_path}"
    )
    return 0 if report["status"] == "PASSED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
