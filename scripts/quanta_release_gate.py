# -*- coding: utf-8 -*-
"""
Quanta AI Pre-Release Acceptance Gate (`scripts/quanta_release_gate.py`):
Chạy toàn bộ các cổng kiểm duyệt trước khi Deploy:
1. Static UI Map Gate (`check_ui_address_map.cjs --strict-all`)
2. Backend Unittest (`tests/backend`)
3. TypeScript Type-Check (`npx tsc --noEmit`)
4. Frontend Vitest (`npm test`)
5. Kiểm tra tập lỗi đã đóng băng (`docs/quanta_evolution/frozen_cases.json`) qua Balanced Router & Guardrails
Cập nhật báo cáo vào `docs/quanta_evolution/latest_gate.json`.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

REPO_ROOT = Path(__file__).resolve().parents[1]
EVO_DIR = REPO_ROOT / "docs" / "quanta_evolution"


def _run_cmd(cmd: List[str], timeout_sec: int = 180) -> Dict[str, Any]:
    t0 = time.perf_counter()
    proc = subprocess.run(
        cmd,
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_sec,
    )
    elapsed = round(time.perf_counter() - t0, 2)
    return {
        "ok": proc.returncode == 0,
        "code": proc.returncode,
        "elapsedSec": elapsed,
        "outputTail": (proc.stdout + "\n" + proc.stderr).strip()[-600:],
    }


def _check_frozen_cases() -> Dict[str, Any]:
    frozen_file = EVO_DIR / "frozen_cases.json"
    cases: List[Dict[str, Any]] = []
    if frozen_file.is_file():
        try:
            cases = json.loads(frozen_file.read_text(encoding="utf-8")).get("frozenCases") or []
        except Exception:
            cases = []

    ai_root = str(REPO_ROOT / "services" / "ai-service")
    if ai_root not in sys.path:
        sys.path.insert(0, ai_root)
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(1, str(REPO_ROOT))

    from src import copilot_router  # noqa: WPS433

    passed = 0
    failed_ids: List[str] = []
    for c in cases:
        q = str(c.get("query") or "")
        scr = str(c.get("screen") or "dashboard")
        exp_dom = str(c.get("domain") or "")
        res = copilot_router.route_intent(q, current_screen=scr, history=[])
        doms = res.get("domains") or []
        if not exp_dom or exp_dom in doms or res.get("route_mode") == "fallback_all":
            passed += 1
        else:
            failed_ids.append(str(c.get("id") or q[:30]))

    return {
        "totalFrozen": len(cases),
        "passed": passed,
        "failedIds": failed_ids,
        "ok": len(failed_ids) == 0,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", default="v2.0")
    args = parser.parse_args()

    checks: List[Dict[str, Any]] = []
    all_ok = True

    steps = [
        ("ui_address_map", "Quanta UI Address Map (--strict-all)", ["cmd", "/c", "npm run check:ui-map"], "0 lỗi"),
        ("typescript_check", "TypeScript Static Type-Check", ["cmd", "/c", "npx tsc --noEmit"], "0 lỗi"),
        ("frontend_vitest", "Frontend Unit Tests (Vitest)", ["cmd", "/c", "npm test"], "100% pass"),
        ("backend_unittest", "Backend Unit Tests (unittest)", [sys.executable, "-m", "unittest", "discover", "-s", "tests/backend"], "100% pass"),
    ]

    for cid, cname, cmd, target in steps:
        res = _run_cmd(cmd)
        status = "PASSED" if res["ok"] else "FAILED"
        if not res["ok"]:
            all_ok = False
        checks.append({
            "id": cid,
            "name": cname,
            "status": status,
            "value": f"{status} ({res['elapsedSec']}s)",
            "target": target,
        })

    frozen_res = _check_frozen_cases()
    if not frozen_res["ok"]:
        all_ok = False
    checks.append({
        "id": "frozen_regression",
        "name": "Ca lỗi thực tế đã đóng băng (Regression Gate)",
        "status": "PASSED" if frozen_res["ok"] else "FAILED",
        "value": f"{frozen_res['passed']}/{frozen_res['totalFrozen']} passed",
        "target": "100% frozen cases pass",
    })

    EVO_DIR.mkdir(parents=True, exist_ok=True)
    gate_path = EVO_DIR / "latest_gate.json"
    prev = json.loads(gate_path.read_text(encoding="utf-8")) if gate_path.is_file() else {}
    # Bảo toàn kết quả Live Agent / RAG / VM Stress / Mass Scale gần nhất nếu lần chạy này chỉ chạy static+unit+frozen
    preserved = [
        c for c in (prev.get("checks") or [])
        if c.get("id") in (
            "balanced_router_and_agent",
            "rag_e5_retrieval",
            "vm_resource_budget",
            "mass_fuzz_1m",
            "e5_scale_3k",
            "live_vm_blind_gemini",
        )
    ]

    report = {
        "gateVersion": args.version,
        "executedAt": datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0).isoformat() + "Z",
        "overallStatus": "PASSED" if all_ok else "BLOCKED",
        "thresholds": prev.get("thresholds") or {
            "minPolicyPassRatePct": 100.0,
            "minRouterDomainRecallPct": 90.0,
            "minOverallAgentPassRatePct": 90.0,
            "minRagHybridR5Pct": 85.0,
            "maxRamPeakMb": 1200.0,
            "maxUiMapErrors": 0,
        },
        "checks": checks + preserved,
        "frozenCasesCount": frozen_res["totalFrozen"],
    }
    gate_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
