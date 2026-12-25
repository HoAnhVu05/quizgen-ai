# -*- coding: utf-8 -*-
"""
Đợt 6B — Parallel Multi-Browser Shard Orchestrator & helpers (giữ run_quanta_capability_runner.py < 400 dòng).
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, List

from quanta_merge_shards import merge_capability_reports, merge_dom_sweeps
from quanta_shard_isolation import cleanup_all_cap_data, provision_shard_accounts

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRATCH_DIR = REPO_ROOT / "scratch"
DEFAULT_PARALLEL_SHARDS = [
    "qgroup", "exam_6b_bank", "exam_6b_steps123", "exam_6b_special",
    "community_forum", "community_study_support",
    "shared_shell_profile_billing", "shared_preview_copilot",
    "auth_login_register", "exam_p1",
]


def check_core_dom_after(page: Any, fixture_id: str, test_qg_name: str) -> tuple[bool, str]:
    if fixture_id in ("cap_qgroup_open_room_and_star", "chain_upload_to_qgroup"):
        title = page.evaluate("() => { const el = document.querySelector('[data-testid=\"chat-header-title\"]'); return el ? (el.innerText || '').trim() : ''; }")
        return test_qg_name in title, f"chatHeaderTitle={title!r}"
    if fixture_id == "verb_matrix_type_qgroup_search":
        val = page.evaluate("() => document.querySelector('[data-testid=\"qgroup-search-input\"]')?.value ?? null")
        return val == test_qg_name, f"qgroupSearchValue={val!r}"
    if fixture_id == "verb_matrix_set_value_qgroup_search":
        val = page.evaluate("() => document.querySelector('[data-testid=\"qgroup-search-input\"]')?.value ?? null")
        return val == "", f"qgroupSearchValue={val!r}"
    if fixture_id == "verb_matrix_bank_set_value_and_type":
        st = page.evaluate("() => ({ codeCount: document.querySelector('[data-testid=\"qbank-header-code-count-select\"]')?.value ?? null, title: document.querySelector('[data-testid=\"qbank-header-exam-title-input\"]')?.value ?? null })")
        return str(st.get("codeCount")) == "2" and st.get("title") == "Kỳ thi giữa kỳ CAP", f"bankHeader={st}"
    if fixture_id == "chain_bank_to_forum":
        st = page.evaluate("() => ({ feedVisible: Boolean(document.querySelector('[data-testid=\"forum-main-feed\"]')), searchVal: document.querySelector('[data-testid=\"forum-search-input\"]')?.value ?? null })")
        return bool(st.get("feedVisible")) and st.get("searchVal") == "CAP_CHAIN_TEST", f"forumState={st}"
    if fixture_id == "chain_dashboard_to_generate":
        return bool(page.evaluate("() => Boolean(document.querySelector('[data-testid=\"aigen-header-tab-generate-btn\"]'))")), "generateTabVisible"
    return True, "ok"


def seed_qgroup_channel(page: Any, name: str, email: str) -> str:
    seeded = page.evaluate(
        """async ({ name, email }) => {
            const { default: apiClient, API_BASE } = await import('/src/services/apiClient.ts');
            const gid = 'qg-cappw-' + Date.now();
            const r = await apiClient.fetch(`${API_BASE}/documents/qgroups`, {
                method: 'POST', headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    id: gid, code: 'CAPPW' + String(Date.now()).slice(-3), name,
                    subject: 'Kiểm thử Đợt 5C', description: 'Nhóm tạm Playwright',
                    type: 'channel', isDirect: false, isStudyChannel: false,
                    ownerEmail: email, ownerName: 'Giảng viên E2E', members: [email],
                    pinnedBy: [], messages: [],
                }),
            });
            const d = await r.json().catch(() => null);
            return { status: r.status, groupId: (d && (d.id || (d.group && d.group.id))) || gid };
        }""",
        {"name": name, "email": email},
    )
    if seeded.get("status") not in (200, 201) or not seeded.get("groupId"):
        raise RuntimeError(f"Seed Q-Group failed: {seeded}")
    return str(seeded["groupId"])


def run_parallel_shards(
    runner_script: Path,
    shards: List[str],
    user_email: str,
    user_pass: str,
    out_path: Path,
    sweep_path: Path,
    max_workers: int = 3,
) -> int:
    SCRATCH_DIR.mkdir(parents=True, exist_ok=True)
    print(f"[PARALLEL] Pre-cleaning isolated DB (shards={shards}, maxWorkers={max_workers})...", flush=True)
    cleanup_all_cap_data()
    t0 = time.perf_counter()

    for sh in shards:
        provision_shard_accounts(sh)

    queue = list(shards)
    running: List[tuple[str, subprocess.Popen[str], Any, Path, Path]] = []
    shard_paths: List[Path] = []
    sweep_paths: List[Path] = []
    env = os.environ.copy()
    env["QUIZGEN_E2E_EMAIL"] = user_email
    env["QUIZGEN_E2E_PASS"] = user_pass
    env["PYTHONUNBUFFERED"] = "1"

    while queue or running:
        while queue and len(running) < max_workers:
            sh = queue.pop(0)
            s_out = SCRATCH_DIR / f"shard_{sh}.json"
            s_swp = SCRATCH_DIR / f"sweep_{sh}.json"
            s_log = SCRATCH_DIR / f"shard_{sh}.log"
            for stale_p in (s_out, s_swp):
                if stale_p.exists():
                    stale_p.unlink()
            cmd = [
                sys.executable, "-u", str(runner_script.resolve()),
                f"--shard={sh}", "--no-global-cleanup",
                f"--out={s_out}", f"--sweep-out={s_swp}",
            ]
            print(f"[PARALLEL] Launching shard '{sh}' -> {s_out.name}", flush=True)
            log_fh = s_log.open("w", encoding="utf-8")
            proc = subprocess.Popen(cmd, env=env, stdout=log_fh, stderr=subprocess.STDOUT, text=True)
            running.append((sh, proc, log_fh, s_out, s_swp))
            shard_paths.append(s_out)
            sweep_paths.append(s_swp)

        time.sleep(2.0)
        still_running = []
        for sh, proc, log_fh, s_out, s_swp in running:
            rc = proc.poll()
            if rc is None:
                still_running.append((sh, proc, log_fh, s_out, s_swp))
            else:
                log_fh.close()
                print(f"[PARALLEL] Shard '{sh}' finished with exit={rc}", flush=True)
        running = still_running

    wall_sec = round(time.perf_counter() - t0, 2)
    cleanup_ok = cleanup_all_cap_data()
    valid_shards = [p for p in shard_paths if p.exists()]
    merged = merge_capability_reports(valid_shards, out_path, cleanup_ok=cleanup_ok, wall_duration_sec=wall_sec)
    merged_swp = merge_dom_sweeps(sweep_paths, sweep_path)
    s = merged["summary"]
    print(
        f"\n[PARALLEL SUMMARY] {s['passed']}/{s['total']} PASS | status={s['overallStatus']} | "
        f"verified={merged['verifiedElementsCount']} (be_fe={merged['pipelineBeFeCount']}, "
        f"guarded={merged['pipelineGuardedCount']}, observe={merged['observeCount']}) | "
        f"gemini={merged['geminiCalls']} | domMissingTid={merged_swp['missingTestIdCount']} | "
        f"domMissingMap={merged_swp['missingInUiMapCount']} | cleanupOk={cleanup_ok} | "
        f"wall={wall_sec}s (cum={merged['cumulativeShardDurationSec']}s) | "
        f"pageErrors={len(merged['pageErrors'])} | http500s={len(merged['http500s'])}",
        flush=True,
    )
    return 0 if s["overallStatus"] == "PASS" and len(valid_shards) == len(shards) else 1
