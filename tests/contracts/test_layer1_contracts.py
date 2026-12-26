# -*- coding: utf-8 -*-
"""Permanent Layer 1 Contract & Integrity Gate: Window events, QuantaUIDispatcher, UI Map, Commands & Sync Domains."""

from __future__ import annotations

import json
import re
import unittest
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UI_MAP_PATH = ROOT / "src" / "config" / "quantaUIAddressMap.json"


class TestLayer1Contracts(unittest.TestCase):
    """Kiểm chứng hợp đồng tĩnh FE↔BE toàn hệ thống Quanta."""

    def test_window_event_parity(self) -> None:
        emitted: dict[str, list[str]] = defaultdict(list)
        listened: dict[str, list[str]] = defaultdict(list)
        for p in (ROOT / "src").rglob("*.ts*"):
            rel = str(p.relative_to(ROOT)).replace("\\", "/")
            txt = p.read_text(encoding="utf-8", errors="ignore")
            for idx, line in enumerate(txt.splitlines(), 1):
                for m in re.finditer(
                    r"(?:dispatchWindowEvent|CustomEvent(?:<[^>]+>)?)\s*\(\s*['\"]((?:quanta:|quizgen:|quizgen_)[a-zA-Z0-9_:-]+)['\"]",
                    line,
                ):
                    emitted[m.group(1)].append(f"{rel}:{idx}")
                for m in re.finditer(
                    r"addEventListener\s*\(\s*['\"]((?:quanta:|quizgen:|quizgen_)[a-zA-Z0-9_:-]+)['\"]",
                    line,
                ):
                    listened[m.group(1)].append(f"{rel}:{idx}")

        ui_cmd_txt = (ROOT / "src/services/quantaCommands/uiCommands.ts").read_text(encoding="utf-8")
        for idx, line in enumerate(ui_cmd_txt.splitlines(), 1):
            m = re.search(r":\s*['\"](quanta:[a-z0-9-]+)['\"]", line)
            if m:
                emitted[m.group(1)].append(f"src/services/quantaCommands/uiCommands.ts:{idx}")

        # Public telemetry events intentionally broadcast without mandatory in-app listener
        allowed_orphan_emitters = {"quanta:replay-changed", "quizgen:microphone-changed"}
        orphan_emitters = {
            ev: locs
            for ev, locs in emitted.items()
            if not listened.get(ev) and ev not in allowed_orphan_emitters
        }
        self.assertEqual(orphan_emitters, {}, f"Found orphan emitted events: {orphan_emitters}")

    def test_quanta_dispatcher_action_parity(self) -> None:
        dispatched: dict[str, list[str]] = defaultdict(list)
        registered: dict[str, list[str]] = defaultdict(list)
        for p in (ROOT / "src").rglob("*.ts*"):
            rel = str(p.relative_to(ROOT)).replace("\\", "/")
            txt = p.read_text(encoding="utf-8", errors="ignore")
            for idx, line in enumerate(txt.splitlines(), 1):
                m_reg = re.search(r"quantaUIDispatcher\.register\(\s*['\"]([A-Z0-9_]+)['\"]", line)
                if m_reg:
                    registered[m_reg.group(1)].append(f"{rel}:{idx}")
            for m_hook in re.finditer(r"useQuantaAction\(\s*['\"]([A-Z0-9_]+)['\"]", txt, re.DOTALL):
                line_no = txt[: m_hook.start()].count("\n") + 1
                registered[m_hook.group(1)].append(f"{rel}:{line_no}")
            for m_disp in re.finditer(
                r"(?:quantaUIDispatcher\.dispatch\s*\(|sequence\.push\s*\()\s*\{[^}]*?type:\s*['\"]([A-Z0-9_]+)['\"]",
                txt,
                re.DOTALL,
            ):
                line_no = txt[: m_disp.start()].count("\n") + 1
                dispatched[m_disp.group(1)].append(f"{rel}:{line_no}")

        legacy_dom_fallbacks = {"DOM_CLICK", "DOM_TYPE"}
        orphan_dispatches = {
            act: locs
            for act, locs in dispatched.items()
            if not registered.get(act) and act not in legacy_dom_fallbacks
        }
        self.assertEqual(orphan_dispatches, {}, f"Orphan QuantaUIDispatcher actions: {orphan_dispatches}")

    def test_ui_map_and_dom_testid_parity(self) -> None:
        ui_map = json.loads(UI_MAP_PATH.read_text(encoding="utf-8"))
        map_els = set((ui_map.get("elements") or {}).keys())
        src_tids: dict[str, list[str]] = defaultdict(list)
        for p in (ROOT / "src").rglob("*.ts*"):
            txt = p.read_text(encoding="utf-8", errors="ignore")
            for idx, line in enumerate(txt.splitlines(), 1):
                for m in re.finditer(r'data-testid=["\']([^"\']+)["\']', line):
                    src_tids[m.group(1)].append(f"{p.relative_to(ROOT)}:{idx}")
                for m in re.finditer(r"data-testid=\{`([^`]+)`\}", line):
                    src_tids[m.group(1)].append(f"{p.relative_to(ROOT)}:{idx}")

        targets = (
            list((ROOT / "services/ai-service/src/quanta_v3").rglob("*.py"))
            + list((ROOT / "src/services/quantaCommands").rglob("*.ts"))
            + list((ROOT / "src/components/copilot").rglob("*.ts"))
        )
        pat_fields = re.compile(
            r"""(?:testId|triggerTestId|modalTestId|closeTestId|spotlightTestId|elementId|spotlightIfVisible\()\s*[:=,(]?\s*['"]([a-z][a-z0-9-]+)['"]"""
        )
        pat_sel = re.compile(r"""data-testid=["\\']+([a-z][a-z0-9-]+)["\\']+""")
        ignored = {"ui", "qgroup", "forum", "review", "bank", "upload", "support", "dashboard", "generate"}

        missing_map: list[tuple[str, str]] = []
        missing_dom: list[tuple[str, str]] = []
        for p in targets:
            rel = str(p.relative_to(ROOT)).replace("\\", "/")
            txt = p.read_text(encoding="utf-8", errors="ignore")
            for idx, line in enumerate(txt.splitlines(), 1):
                for pat in (pat_fields, pat_sel):
                    for m in pat.finditer(line):
                        tid = m.group(1)
                        if tid in ignored:
                            continue
                        if tid not in map_els:
                            missing_map.append((tid, f"{rel}:{idx}"))
                        if tid not in src_tids:
                            prefix_hit = any(
                                k.startswith(tid) or tid.startswith(k.split("${")[0])
                                for k in src_tids
                                if "${" in k
                            )
                            if not prefix_hit:
                                missing_dom.append((tid, f"{rel}:{idx}"))

        self.assertEqual(missing_map, [], f"testIds missing in quantaUIAddressMap.json: {missing_map}")
        self.assertEqual(missing_dom, [], f"testIds missing in src/components DOM: {missing_dom}")

    def test_command_registry_and_sync_domains(self) -> None:
        registered_cmds: set[str] = set()
        for p in (ROOT / "src/services/quantaCommands").rglob("*.ts"):
            txt = p.read_text(encoding="utf-8")
            for m in re.finditer(r"register\(\s*['\"]([a-zA-Z0-9_.]+)['\"]", txt):
                registered_cmds.add(m.group(1))

        cmd_sources = [
            ROOT / "services/ai-service/src/quanta_v3/v3_command_normalizer.py",
            ROOT / "services/ai-service/src/quanta_v3/plan_executor.py",
        ]
        be_cmd_map: list[tuple[str, str, str]] = []
        for cmd_src in cmd_sources:
            if not cmd_src.is_file():
                continue
            src_txt = cmd_src.read_text(encoding="utf-8")
            be_cmd_map.extend(
                re.findall(
                    r'"([a-zA-Z0-9_.]+)":\s*\("([a-zA-Z0-9_.]+)",\s*[^,]+,\s*(?:"([a-zA-Z0-9_.]+)"|None)\)',
                    src_txt,
                )
            )
        self.assertGreater(len(be_cmd_map), 0)
        for raw_n, cid, _sync_dom in be_cmd_map:
            self.assertIn(cid, registered_cmds, f"BE command {raw_n} -> {cid} missing in FE quantaCommands")

        ui_cmds = (ROOT / "src/services/quantaCommands/uiCommands.ts").read_text(encoding="utf-8")
        sync_map = dict(re.findall(r"(\w+):\s*['\"](quanta:[a-z0-9-]+)['\"]", ui_cmds))
        be_syncs: set[str] = set()
        for p in (ROOT / "services/ai-service/src/quanta_v3").rglob("*.py"):
            txt = p.read_text(encoding="utf-8")
            for m in re.finditer(r'"syncDomain":\s*"([a-zA-Z0-9_.*]+)"', txt):
                be_syncs.add(m.group(1))

        missing_syncs = sorted(sd for sd in be_syncs if sd not in sync_map)
        self.assertEqual(missing_syncs, [], f"BE syncDomains missing in FE SYNC_DOMAIN_EVENT_MAP: {missing_syncs}")


if __name__ == "__main__":
    unittest.main()
