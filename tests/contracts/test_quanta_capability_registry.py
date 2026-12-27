# -*- coding: utf-8 -*-
"""
[DOT4-CAPABILITY-REGISTRY] Contract test cho Sổ năng lực Web Giảng Viên.
Đảm bảo:
  1. Schema src/config/quantaCapabilityRegistry.json hợp lệ, không trùng ID.
  2. Mọi capability có risk="write_irreversible" bắt buộc requiresConfirm=True.
  3. 100% phần tử trong quantaUIAddressMap.json được phân loại vào đúng 1 trong 4 nhóm
     (0 unclassified); không capability nào tham chiếu phần tử admin/student.
  4. Đối xứng động từ 2 chiều: mọi interactVerb trong quantaUIVerbs.json + "navigate"
     đều có ít nhất 1 capability trong registry và được xử lý ở cả BE lẫn FE.
  5. Subprocess `node scripts/check_capability_coverage.cjs --scope=lecturer` exit 0.
  6. Kiểm tra âm (negative checks) chứng minh validator bắt đúng: unclassified,
     thiếu requiresConfirm cho write_irreversible, elementId ảo, closedGroup còn thiếu.
"""

from __future__ import annotations

import json
import subprocess
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
MAP_PATH = REPO_ROOT / "src" / "config" / "quantaUIAddressMap.json"
VERBS_PATH = REPO_ROOT / "src" / "config" / "quantaUIVerbs.json"
REGISTRY_PATH = REPO_ROOT / "src" / "config" / "quantaCapabilityRegistry.json"
CHECKER_PATH = REPO_ROOT / "scripts" / "check_capability_coverage.cjs"
NORMALIZER_PATH = REPO_ROOT / "services" / "ai-service" / "src" / "quanta_v3" / "v3_command_normalizer.py"
FE_UI_CMDS_PATH = REPO_ROOT / "src" / "services" / "quantaCommands" / "uiCommands.ts"


class TestQuantaCapabilityRegistry(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.ui_map = json.loads(MAP_PATH.read_text(encoding="utf-8"))
        cls.verbs = json.loads(VERBS_PATH.read_text(encoding="utf-8"))
        cls.registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))

    def test_checker_cli_passes_and_zero_unclassified(self) -> None:
        proc = subprocess.run(
            ["node", str(CHECKER_PATH), "--scope=lecturer", "--json"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"checker failed:\n{proc.stdout}\n{proc.stderr}")
        data = json.loads(proc.stdout)
        self.assertTrue(data["ok"])
        self.assertEqual(data["counts"]["unclassified"], 0)
        self.assertEqual(
            data["counts"]["lecturer"] + data["counts"]["admin"] + data["counts"]["student"],
            data["counts"]["total"],
        )
        self.assertGreater(data["counts"]["lecturer"], 1000)
        self.assertGreater(data["counts"]["admin"], 690)
        self.assertGreater(data["counts"]["student"], 30)

    def test_registry_schema_and_irreversible_confirm_policy(self) -> None:
        self.assertEqual(self.registry.get("scope"), "lecturer")
        caps = self.registry.get("capabilities") or []
        self.assertGreaterEqual(len(caps), 6)
        seen = set()
        for cap in caps:
            cid = cap["capabilityId"]
            self.assertNotIn(cid, seen, f"Duplicate capabilityId: {cid}")
            seen.add(cid)
            if cap["risk"] == "write_irreversible":
                self.assertTrue(cap.get("requiresConfirm"), f"{cid} must require confirm")
            for eid in cap["elementIds"]:
                self.assertIn(eid, self.ui_map["elements"], f"{cid} unknown elementId: {eid}")

    def test_ui_verb_two_way_parity_and_registry_coverage(self) -> None:
        required_verbs = set(self.verbs["interactVerbs"]) | {"navigate"}
        used_verbs = set()
        for cap in self.registry["capabilities"]:
            if cap["path"]["kind"] == "ui_sequence":
                for st in cap["path"]["steps"]:
                    used_verbs.add(st["verb"])
        missing_in_registry = required_verbs - used_verbs
        self.assertEqual(missing_in_registry, set(), f"UI verbs missing from registry: {missing_in_registry}")

        be_src = NORMALIZER_PATH.read_text(encoding="utf-8")
        fe_src = FE_UI_CMDS_PATH.read_text(encoding="utf-8")
        self.assertIn("UI_INTERACT_VERBS", be_src)
        self.assertIn("INTERACT_VERB_SET", fe_src)
        for v in self.verbs["interactVerbs"]:
            self.assertIn(v, fe_src, f"FE uiCommands.ts missing verb handler for {v}")

    def test_negative_validator_rejects_bad_registry_cases(self) -> None:
        script = r"""
const assert = require('assert');
const { analyzeCapabilityRegistry } = require('./scripts/check_capability_coverage.cjs');
const verbs = { interactVerbs: ['click', 'type'], openViewVerbs: ['navigate'] };
const baseMap = {
  zones: { 'qgroup.sidebar': { screen: 'qgroup' }, 'weird.zone': { screen: 'mystery_screen' } },
  elements: {
    'qg-btn': { zone: 'qgroup.sidebar', type: 'button', file: 'src/components/QGroupScreen.tsx' },
    'mystery-btn': { zone: 'weird.zone', type: 'button', file: 'src/components/Weird.tsx' },
  },
};
const baseGroups = { qgroup: { batch: 'dot5', nameVi: 'Q-Group', screens: ['qgroup'] } };
const validCap = {
  capabilityId: 'qg-test',
  group: 'qgroup',
  nameVi: 'Thao tác thử nghiệm',
  path: { kind: 'ui_sequence', steps: [{ verb: 'click', targetName: 'qg-btn' }] },
  params: { required: [], optional: [], schema: {} },
  preconditions: {},
  expected: {},
  risk: 'write_irreversible',
  requiresConfirm: false,
  elementIds: ['qg-btn', 'ghost-btn'],
};
const reg = { scope: 'lecturer', closedGroups: ['qgroup'], groups: baseGroups, capabilities: [validCap], exceptions: [] };
const res = analyzeCapabilityRegistry(baseMap, verbs, reg, { scope: 'lecturer' });
assert.strictEqual(res.ok, false);
assert.strictEqual(res.counts.unclassified, 1);
assert.ok(res.errors.some((e) => e.includes('requiresConfirm=true')));
assert.ok(res.errors.some((e) => e.includes('ghost-btn')));
assert.ok(res.errors.some((e) => e.includes('CHƯA PHÂN LOẠI')));

// closedGroups with uncovered element must fail
const cleanMap = {
  zones: { 'qgroup.sidebar': { screen: 'qgroup' } },
  elements: {
    'qg-btn': { zone: 'qgroup.sidebar', type: 'button', file: 'src/components/QGroupScreen.tsx' },
    'qg-btn-2': { zone: 'qgroup.sidebar', type: 'button', file: 'src/components/QGroupScreen.tsx' },
  },
};
const okCap = { ...validCap, requiresConfirm: true, elementIds: ['qg-btn'] };
const resClosed = analyzeCapabilityRegistry(cleanMap, verbs, { scope: 'lecturer', closedGroups: ['qgroup'], groups: baseGroups, capabilities: [okCap], exceptions: [] });
assert.strictEqual(resClosed.ok, false);
assert.ok(resClosed.errors.some((e) => e.includes('Nhóm đã đóng')));
console.log('NEGATIVE_CHECKS_OK');
"""
        proc = subprocess.run(
            ["node", "-e", script],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"negative checks failed:\n{proc.stdout}\n{proc.stderr}")
        self.assertIn("NEGATIVE_CHECKS_OK", proc.stdout)

    def test_generate_main_open_check_selector_uses_real_tab_ids(self) -> None:
        gen_zone = self.ui_map["zones"]["generate.main"]
        sel = str(gen_zone.get("openCheckSelector") or "")
        self.assertNotIn("aigen-header-tab-config-btn", sel)
        self.assertIn("aigen-header-tab-generate-btn", sel)
        self.assertIn("aigen-header-tab-history-btn", sel)

    def test_a1_coverage_distinguishes_declared_vs_runner_verified(self) -> None:
        script = r"""
const assert = require('assert');
const { analyzeCapabilityRegistry } = require('./scripts/check_capability_coverage.cjs');
const verbs = { interactVerbs: ['click'], openViewVerbs: ['navigate'] };
const map = {
  zones: { 'qgroup.sidebar': { screen: 'qgroup' } },
  elements: {
    'qg-a': { zone: 'qgroup.sidebar', type: 'button', file: 'src/components/QGroupScreen.tsx' },
    'qg-b': { zone: 'qgroup.sidebar', type: 'button', file: 'src/components/QGroupScreen.tsx' },
    'qg-c': { zone: 'qgroup.sidebar', type: 'button', file: 'src/components/QGroupScreen.tsx' },
  },
};
const groups = { qgroup: { batch: 'dot5', nameVi: 'Q-Group', screens: ['qgroup'] } };
const reg = {
  scope: 'lecturer',
  closedGroups: [],
  groups,
  capabilities: [
    {
      capabilityId: 'cap-verified', group: 'qgroup', nameVi: 'Nút đã xác nhận',
      path: { kind: 'ui_sequence', steps: [{ verb: 'click', targetName: 'qg-a' }] },
      params: { required: [], optional: [], schema: {} }, preconditions: {}, expected: {},
      risk: 'read', requiresConfirm: false, verifiedByRunner: true,
      elementIds: ['qg-a', 'qg-b'],
    },
    {
      capabilityId: 'cap-not-verified', group: 'qgroup', nameVi: 'Nút chưa chạy runner',
      path: { kind: 'backend_tool', tool: 'qgroup.sendMessage' },
      params: { required: [], optional: [], schema: {} }, preconditions: {}, expected: {},
      risk: 'write_reversible', requiresConfirm: false, verifiedByRunner: false,
      elementIds: ['qg-c'],
    },
  ],
  exceptions: [],
};
const report = {
  summary: { overallStatus: 'PASS' },
  verifiedElements: {
    'qg-a': { status: 'PASS', action: 'click', via: 'pipeline:ui.interact' },
    // qg-b missing from verifiedElements -> declaredOnly
    'qg-c': { status: 'PASS', action: 'click', via: 'pipeline:ui.interact' }, // capability has verifiedByRunner: false -> NOT counted
  },
};
const res = analyzeCapabilityRegistry(map, verbs, reg, { scope: 'lecturer', runnerReport: report });
assert.strictEqual(res.ok, true);
assert.strictEqual(res.counts.declared, 3);
assert.strictEqual(res.counts.verified, 1);
assert.strictEqual(res.counts.declaredOnly, 2);
assert.strictEqual(res.counts.unverified, 2);
const strictRes = analyzeCapabilityRegistry(map, verbs, reg, { scope: 'lecturer', strict: true, runnerReport: report });
assert.strictEqual(strictRes.ok, false);

// Đợt 5C strict pipeline & non-observe checks
const strictMap = {
  zones: { 'qgroup.sidebar': { screen: 'qgroup' } },
  elements: {
    'qg-btn': { zone: 'qgroup.sidebar', type: 'button', file: 'src/components/QGroupScreen.tsx' },
    'qg-hdr': { zone: 'qgroup.sidebar', type: 'heading', file: 'src/components/QGroupScreen.tsx' },
    'qg-box': { zone: 'qgroup.sidebar', type: 'container', file: 'src/components/QGroupScreen.tsx' },
    'qg-ro': { zone: 'qgroup.sidebar', type: 'input', file: 'src/components/QGroupScreen.tsx' },
  },
};
const strictReg = {
  scope: 'lecturer',
  closedGroups: ['qgroup'],
  groups,
  capabilities: [{
    capabilityId: 'cap-all', group: 'qgroup', nameVi: 'Kiểm thử strict A1',
    path: { kind: 'ui_sequence', steps: [{ verb: 'click', targetName: 'qg-btn' }] },
    params: { required: [], optional: [], schema: {} }, preconditions: {}, expected: {},
    risk: 'read', requiresConfirm: false, verifiedByRunner: true,
    elementIds: ['qg-btn', 'qg-hdr', 'qg-box', 'qg-ro'],
  }],
  exceptions: [],
};
// 1. overallStatus FAIL must fail --strict
const rFailStatus = analyzeCapabilityRegistry(strictMap, verbs, strictReg, {
  scope: 'lecturer', strict: true,
  runnerReport: {
    summary: { overallStatus: 'FAIL' },
    verifiedElements: {
      'qg-btn': { status: 'PASS', action: 'click', via: 'pipeline:ui.interact' },
      'qg-hdr': { status: 'PASS', action: 'wait_for', via: 'pipeline:ui.interact' },
      'qg-box': { status: 'PASS', action: 'wait_for', via: 'pipeline:ui.interact' },
      'qg-ro': { status: 'PASS', action: 'wait_for', via: 'pipeline:ui.interact', domReadOnly: true },
    },
  },
});
assert.strictEqual(rFailStatus.ok, false);
assert.ok(rFailStatus.errors.some((e) => e.includes('overallStatus="FAIL"')));
// 2. interactive button with observe/wait_for must fail --strict
const rObserve = analyzeCapabilityRegistry(strictMap, verbs, strictReg, {
  scope: 'lecturer', strict: true,
  runnerReport: {
    summary: { overallStatus: 'PASS' },
    verifiedElements: {
      'qg-btn': { status: 'PASS', action: 'observe', via: 'pipeline:ui.interact' },
      'qg-hdr': { status: 'PASS', action: 'wait_for', via: 'pipeline:ui.interact' },
      'qg-box': { status: 'PASS', action: 'wait_for', via: 'pipeline:ui.interact' },
      'qg-ro': { status: 'PASS', action: 'wait_for', via: 'pipeline:ui.interact', domReadOnly: true },
    },
  },
});
assert.strictEqual(rObserve.ok, false);
assert.ok(rObserve.errors.some((e) => e.includes('action="observe"')));
// 3. missing via="pipeline:*" must fail --strict
const rBypass = analyzeCapabilityRegistry(strictMap, verbs, strictReg, {
  scope: 'lecturer', strict: true,
  runnerReport: {
    summary: { overallStatus: 'PASS' },
    verifiedElements: {
      'qg-btn': { status: 'PASS', action: 'click' },
      'qg-hdr': { status: 'PASS', action: 'wait_for', via: 'pipeline:ui.interact' },
      'qg-box': { status: 'PASS', action: 'wait_for', via: 'pipeline:ui.interact' },
      'qg-ro': { status: 'PASS', action: 'wait_for', via: 'pipeline:ui.interact', domReadOnly: true },
    },
  },
});
assert.strictEqual(rBypass.ok, false);
assert.ok(rBypass.errors.some((e) => e.includes('pipeline:*')));
// 4. heading/container/domReadOnly input with wait_for + pipeline:* must PASS
const rGood = analyzeCapabilityRegistry(strictMap, verbs, strictReg, {
  scope: 'lecturer', strict: true,
  runnerReport: {
    summary: { overallStatus: 'PASS' },
    verifiedElements: {
      'qg-btn': { status: 'PASS', action: 'click', via: 'pipeline:ui.interact' },
      'qg-hdr': { status: 'PASS', action: 'wait_for', via: 'pipeline:ui.interact' },
      'qg-box': { status: 'PASS', action: 'wait_for', via: 'pipeline:ui.interact' },
      'qg-ro': { status: 'PASS', action: 'wait_for', via: 'pipeline:ui.interact', domReadOnly: true },
    },
  },
});
assert.strictEqual(rGood.ok, true, JSON.stringify(rGood.errors));
// 5. pipeline:be_guard+fe_treerunner allowed ONLY for aiCallable===false elements
const guardMap = {
  zones: { 'qgroup.sidebar': { screen: 'qgroup' } },
  elements: {
    'qg-guard-ok': { zone: 'qgroup.sidebar', type: 'button', aiCallable: false, file: 'src/components/QGroupScreen.tsx' },
    'qg-guard-bad': { zone: 'qgroup.sidebar', type: 'button', aiCallable: true, file: 'src/components/QGroupScreen.tsx' },
  },
};
const guardReg = {
  scope: 'lecturer', closedGroups: ['qgroup'], groups,
  capabilities: [{
    capabilityId: 'cap-guard', group: 'qgroup', nameVi: 'Kiểm thử guarded button',
    path: { kind: 'ui_sequence', steps: [{ verb: 'click', targetName: 'qg-guard-ok' }] },
    params: { required: [], optional: [], schema: {} }, preconditions: {}, expected: {},
    risk: 'read', requiresConfirm: false, verifiedByRunner: true,
    elementIds: ['qg-guard-ok', 'qg-guard-bad'],
  }],
  exceptions: [],
};
const rGuardBad = analyzeCapabilityRegistry(guardMap, verbs, guardReg, {
  scope: 'lecturer', strict: true,
  runnerReport: {
    summary: { overallStatus: 'PASS' },
    verifiedElements: {
      'qg-guard-ok': { status: 'PASS', action: 'click', via: 'pipeline:be_guard+fe_treerunner' },
      'qg-guard-bad': { status: 'PASS', action: 'click', via: 'pipeline:be_guard+fe_treerunner' },
    },
  },
});
assert.strictEqual(rGuardBad.ok, false);
assert.ok(rGuardBad.errors.some((e) => e.includes('qg-guard-bad')));
const rGuardOk = analyzeCapabilityRegistry(guardMap, verbs, guardReg, {
  scope: 'lecturer', strict: true,
  runnerReport: {
    summary: { overallStatus: 'PASS' },
    verifiedElements: {
      'qg-guard-ok': { status: 'PASS', action: 'click', via: 'pipeline:be_guard+fe_treerunner' },
      'qg-guard-bad': { status: 'PASS', action: 'click', via: 'pipeline:ui.interact' },
    },
  },
});
assert.strictEqual(rGuardOk.ok, true, JSON.stringify(rGuardOk.errors));
console.log('A1_ACCOUNTING_OK');
"""
        proc = subprocess.run(
            ["node", "-e", script],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"A1 checks failed:\n{proc.stdout}\n{proc.stderr}")
        self.assertIn("A1_ACCOUNTING_OK", proc.stdout)


if __name__ == "__main__":
    unittest.main()
