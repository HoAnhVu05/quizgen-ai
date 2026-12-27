#!/usr/bin/env node
/**
 * Quanta Capability Coverage Checker (Web Giảng Viên) — Đợt 5 (A1 Dual Accounting).
 *
 * Phân tách rõ 2 con số:
 *   1. declared  ("khai báo trong sổ"): nằm trong elementIds của capability.
 *   2. verified  ("đã được runner xác nhận"): nằm trong elementIds của capability có
 *      verifiedByRunner === true VÀ có bản ghi PASS trong capability_report.json -> verifiedElements.
 * Con số dùng để duyệt đóng nhóm (--strict / closedGroups) là `verified`.
 *
 * Cờ hỗ trợ:
 *   --scope=lecturer | --group=<id> | --strict | --report <path> | --export-excluded <path> | --json
 */

const fs = require('fs');
const path = require('path');
const { normalizeFilePath, classifyElement, buildScreenToGroup } = require('./capability_classifier.cjs');

const REPO_ROOT = path.resolve(__dirname, '..');
const MAP_PATH = path.join(REPO_ROOT, 'src', 'config', 'quantaUIAddressMap.json');
const VERBS_PATH = path.join(REPO_ROOT, 'src', 'config', 'quantaUIVerbs.json');
const REGISTRY_PATH = path.join(REPO_ROOT, 'src', 'config', 'quantaCapabilityRegistry.json');
const DEFAULT_REPORT_PATH = path.join(REPO_ROOT, 'docs', 'quanta_evolution', 'capability_report.json');

const KEBAB_RE = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
const VALID_RISKS = new Set(['read', 'write_reversible', 'write_irreversible']);
const NON_INTERACTIVE_TYPES = new Set(['heading', 'container']);

function analyzeCapabilityRegistry(uiMap, verbs, registry, opts = {}) {
  const scope = opts.scope || 'lecturer';
  const groupFilter = opts.group || '';
  const strict = Boolean(opts.strict);
  const runnerReport = opts.runnerReport || null;
  const runnerSummaryStatus = String((runnerReport && runnerReport.summary && runnerReport.summary.overallStatus) || '').trim();
  const runnerVerifiedMap = (runnerReport && runnerReport.verifiedElements && typeof runnerReport.verifiedElements === 'object')
    ? runnerReport.verifiedElements
    : {};

  const zones = uiMap.zones || {};
  const elements = uiMap.elements || {};
  const validVerbs = new Set([...(verbs.interactVerbs || []), ...(verbs.openViewVerbs || [])]);
  const groups = registry.groups || {};
  const closedGroups = new Set(Array.isArray(registry.closedGroups) ? registry.closedGroups : []);
  const screenToGroup = buildScreenToGroup(groups);

  const errors = [];
  const warnings = [];
  if (registry.scope !== 'lecturer') {
    errors.push(`registry.scope phải là "lecturer" (hiện tại: ${JSON.stringify(registry.scope)})`);
  }

  const classifications = {};
  const counts = { total: 0, lecturer: 0, admin: 0, student: 0, unclassified: 0 };
  const adminLists = { admin_portal: [], extra_admin_shared: [], extra_admin_lecturer_screen: [], admin_component_file: [] };
  const studentLists = { student_portal: [], extra_student_shared: [], extra_student_lecturer_screen: [], student_component_file: [] };
  const unclassifiedList = [];

  for (const [id, elem] of Object.entries(elements)) {
    counts.total += 1;
    const cls = classifyElement(id, elem, zones);
    const scr = String((zones[elem.zone] || {}).screen || '');
    const entry = { id, zone: elem.zone || '', screen: scr, type: elem.type || '', file: normalizeFilePath(elem.file), reason: cls.reason };
    classifications[id] = { ...cls, screen: scr, group: screenToGroup[scr] || '' };
    if (cls.bucket === 'admin') {
      counts.admin += 1;
      (adminLists[cls.sub] || (adminLists[cls.sub] = [])).push(entry);
    } else if (cls.bucket === 'student') {
      counts.student += 1;
      (studentLists[cls.sub] || (studentLists[cls.sub] = [])).push(entry);
    } else if (cls.bucket === 'lecturer') {
      counts.lecturer += 1;
    } else {
      counts.unclassified += 1;
      unclassifiedList.push(entry);
    }
  }
  if (counts.unclassified > 0) {
    errors.push(`Phát hiện ${counts.unclassified} phần tử CHƯA PHÂN LOẠI (bắt buộc = 0): ${unclassifiedList.slice(0, 10).map((x) => x.id).join(', ')}`);
  }

  const exceptionMap = new Map();
  for (const ex of (Array.isArray(registry.exceptions) ? registry.exceptions : [])) {
    const eid = String((ex && ex.elementId) || '').trim();
    if (!eid) { errors.push('Có mục exception thiếu elementId'); continue; }
    if (!elements[eid]) { errors.push(`Exception trỏ tới elementId không tồn tại: ${eid}`); continue; }
    if (classifications[eid].bucket !== 'lecturer') { errors.push(`Exception "${eid}" không thuộc phạm vi lecturer (${classifications[eid].bucket})`); continue; }
    if (!String(ex.reason || '').trim()) errors.push(`Exception "${eid}" thiếu reason bắt buộc`);
    if (typeof ex.approvedByUser !== 'boolean') errors.push(`Exception "${eid}" phải có approvedByUser kiểu boolean`);
    if (exceptionMap.has(eid)) errors.push(`Exception bị trùng elementId: ${eid}`);
    exceptionMap.set(eid, ex);
  }

  const seenCapIds = new Set();
  const declaredIds = new Set();
  const verifiedIds = new Set();
  const pipelineBypassIds = new Set();
  const observeInteractiveIds = new Set();
  const capabilities = Array.isArray(registry.capabilities) ? registry.capabilities : [];
  if (capabilities.length === 0) errors.push('registry.capabilities không được rỗng');

  for (const cap of capabilities) {
    const cid = String((cap && cap.capabilityId) || '').trim();
    if (!cid || !KEBAB_RE.test(cid)) { errors.push(`capabilityId không hợp lệ: ${JSON.stringify(cid)}`); continue; }
    if (seenCapIds.has(cid)) errors.push(`capabilityId bị trùng: ${cid}`);
    seenCapIds.add(cid);

    if (!groups[cap.group]) errors.push(`[${cid}] group không tồn tại: ${cap.group}`);
    if (String(cap.nameVi || '').trim().length < 6) errors.push(`[${cid}] nameVi phải >= 6 ký tự`);
    if (!VALID_RISKS.has(cap.risk)) errors.push(`[${cid}] risk không hợp lệ: ${cap.risk}`);
    if (cap.risk === 'write_irreversible' && cap.requiresConfirm !== true) {
      errors.push(`[${cid}] risk=write_irreversible BẮT BUỘC có requiresConfirm=true`);
    }
    if (!cap.params || typeof cap.params !== 'object' || !Array.isArray(cap.params.required) || !Array.isArray(cap.params.optional) || typeof cap.params.schema !== 'object') {
      errors.push(`[${cid}] thiếu cấu trúc params chuẩn`);
    }
    if (!cap.preconditions || typeof cap.preconditions !== 'object') errors.push(`[${cid}] thiếu preconditions`);
    if (!cap.expected || typeof cap.expected !== 'object') errors.push(`[${cid}] thiếu expected`);

    const p = cap.path;
    if (!p || typeof p !== 'object') {
      errors.push(`[${cid}] thiếu path`);
    } else if (p.kind === 'backend_tool') {
      if (!String(p.tool || '').trim()) errors.push(`[${cid}] path.kind=backend_tool thiếu path.tool`);
    } else if (p.kind === 'ui_sequence') {
      if (!Array.isArray(p.steps) || p.steps.length === 0) {
        errors.push(`[${cid}] path.kind=ui_sequence thiếu danh sách steps`);
      } else {
        for (const st of p.steps) {
          if (!validVerbs.has(st.verb)) errors.push(`[${cid}] động từ UI không hợp lệ "${st.verb}"`);
          if (st.targetName && !String(st.targetName).startsWith('[data-')) {
            if (!elements[st.targetName]) errors.push(`[${cid}] step targetName không tồn tại: ${st.targetName}`);
            else if (classifications[st.targetName].bucket !== 'lecturer') errors.push(`[${cid}] step targetName "${st.targetName}" ngoài phạm vi lecturer`);
          }
        }
      }
    } else {
      errors.push(`[${cid}] path.kind không hợp lệ: ${p.kind}`);
    }

    const capRunnerFlag = cap.verifiedByRunner === true;
    if (!Array.isArray(cap.elementIds)) {
      errors.push(`[${cid}] elementIds phải là mảng`);
      continue;
    }
    for (const eid of cap.elementIds) {
      if (!elements[eid]) { errors.push(`[${cid}] elementId không tồn tại: ${eid}`); continue; }
      if (classifications[eid].bucket !== 'lecturer') { errors.push(`[${cid}] elementId "${eid}" thuộc nhóm ${classifications[eid].bucket}`); continue; }
      declaredIds.add(eid);
      const rec = runnerVerifiedMap[eid];
      const recObj = (rec && typeof rec === 'object') ? rec : null;
      const elemType = String((elements[eid] && elements[eid].type) || '').toLowerCase();
      const isNonInteractive = NON_INTERACTIVE_TYPES.has(elemType);
      const act = String((recObj && recObj.action) || '').toLowerCase();
      const via = String((recObj && recObj.via) || '').trim();
      const isReadOnlyDom = Boolean(recObj && recObj.domReadOnly === true);
      const isAiGuardedEl = Boolean(elements[eid] && elements[eid].aiCallable === false);
      const hasPipelineVia = via === 'pipeline:be_guard+fe_treerunner'
        ? isAiGuardedEl
        : via.startsWith('pipeline:');
      const actionAllowed = act !== '' && act !== 'observe' && (act !== 'wait_for' || isNonInteractive || isReadOnlyDom);
      const recIsPass = Boolean(recObj && recObj.status === 'PASS');
      if (capRunnerFlag && recIsPass) {
        if (!hasPipelineVia) pipelineBypassIds.add(eid);
        if (!actionAllowed) observeInteractiveIds.add(eid);
        if (hasPipelineVia && actionAllowed) verifiedIds.add(eid);
      }
    }
  }

  const byGroup = {};
  for (const [gId, gDef] of Object.entries(groups)) {
    byGroup[gId] = {
      batch: gDef.batch, nameVi: gDef.nameVi, total: 0,
      declared: 0, verified: 0, covered: 0,
      exception: 0, unapprovedExceptions: 0,
      declaredOnly: 0, unverified: 0, uncovered: 0,
      closed: closedGroups.has(gId),
    };
  }
  const byScreen = {};
  for (const [id, cls] of Object.entries(classifications)) {
    if (cls.bucket !== 'lecturer') continue;
    const gId = cls.group || 'ungrouped';
    const scr = cls.screen || 'unknown';
    if (!byGroup[gId]) {
      byGroup[gId] = { batch: '?', nameVi: gId, total: 0, declared: 0, verified: 0, covered: 0, exception: 0, unapprovedExceptions: 0, declaredOnly: 0, unverified: 0, uncovered: 0, closed: closedGroups.has(gId) };
    }
    if (!byScreen[scr]) {
      byScreen[scr] = { group: gId, total: 0, declared: 0, verified: 0, exception: 0, declaredOnly: 0, unverified: 0 };
    }
    byGroup[gId].total += 1;
    byScreen[scr].total += 1;

    const isDecl = declaredIds.has(id);
    const isVer = verifiedIds.has(id);
    if (isDecl) { byGroup[gId].declared += 1; byScreen[scr].declared += 1; }
    if (isVer) {
      byGroup[gId].verified += 1;
      byGroup[gId].covered += 1;
      byScreen[scr].verified += 1;
    } else if (exceptionMap.has(id)) {
      const ex = exceptionMap.get(id);
      byGroup[gId].exception += 1;
      byScreen[scr].exception += 1;
      if (!ex.approvedByUser) byGroup[gId].unapprovedExceptions += 1;
    } else {
      byGroup[gId].unverified += 1;
      byGroup[gId].uncovered += 1;
      byScreen[scr].unverified += 1;
      if (isDecl) { byGroup[gId].declaredOnly += 1; byScreen[scr].declaredOnly += 1; }
    }
  }

  for (const gId of closedGroups) {
    const st = byGroup[gId];
    if (!st) { errors.push(`closedGroups chứa group không tồn tại: ${gId}`); continue; }
    if (st.unverified > 0) errors.push(`Nhóm đã đóng "${gId}" còn ${st.unverified} phần tử chưa được runner xác nhận`);
    if (st.unapprovedExceptions > 0) errors.push(`Nhóm đã đóng "${gId}" còn ${st.unapprovedExceptions} ngoại lệ chưa duyệt`);
  }

  const scopedGroups = groupFilter ? [groupFilter] : Object.keys(byGroup);
  if (groupFilter && !byGroup[groupFilter]) errors.push(`Không tìm thấy group "${groupFilter}"`);
  const scopedGroupSet = new Set(scopedGroups);
  const scopedBypass = [...pipelineBypassIds].filter((id) => scopedGroupSet.has((classifications[id] && classifications[id].group) || 'ungrouped'));
  const scopedObserve = [...observeInteractiveIds].filter((id) => scopedGroupSet.has((classifications[id] && classifications[id].group) || 'ungrouped'));
  let scopedUnverified = 0;
  let scopedUnapprovedEx = 0;
  for (const gId of scopedGroups) {
    const st = byGroup[gId];
    if (!st) continue;
    scopedUnverified += st.unverified;
    scopedUnapprovedEx += st.unapprovedExceptions;
  }
  if (strict) {
    if (runnerSummaryStatus !== 'PASS') {
      errors.push(`Báo cáo runner có summary.overallStatus="${runnerSummaryStatus || 'MISSING'}" (bắt buộc "PASS" với 0 http500s, 0 pageErrors, cleanupOk=true).`);
    }
    if (scopedBypass.length > 0) {
      errors.push(`Chế độ --strict phát hiện ${scopedBypass.length} phần tử PASS không đi qua pipeline Quanta (thiếu via="pipeline:*"): ${scopedBypass.slice(0, 10).join(', ')}`);
    }
    if (scopedObserve.length > 0) {
      errors.push(`Chế độ --strict phát hiện ${scopedObserve.length} phần tử tương tác chỉ dùng action="observe"/"wait_for": ${scopedObserve.slice(0, 10).join(', ')}`);
    }
    if (scopedUnverified > 0 || scopedUnapprovedEx > 0) {
      errors.push(`Chế độ --strict thất bại: còn ${scopedUnverified} phần tử chưa được runner xác nhận và ${scopedUnapprovedEx} ngoại lệ chưa duyệt`);
    }
  } else {
    if (closedGroups.size > 0 && runnerSummaryStatus !== 'PASS') {
      warnings.push(`Báo cáo runner đang có summary.overallStatus="${runnerSummaryStatus || 'MISSING'}" (cần "PASS" ở --strict).`);
    }
    if (scopedUnverified > 0) {
      warnings.push(`Còn ${scopedUnverified} phần tử lecturer chưa được runner xác nhận (chưa tính là đã phủ theo A1).`);
    }
  }

  const declaredTotal = Object.values(byGroup).reduce((s, x) => s + x.declared, 0);
  const verifiedTotal = Object.values(byGroup).reduce((s, x) => s + x.verified, 0);
  const exceptionTotal = Object.values(byGroup).reduce((s, x) => s + x.exception, 0);
  const unverifiedTotal = Object.values(byGroup).reduce((s, x) => s + x.unverified, 0);
  const declaredOnlyTotal = Object.values(byGroup).reduce((s, x) => s + x.declaredOnly, 0);

  return {
    scope,
    ok: errors.length === 0,
    runnerSummaryStatus,
    runnerVerifiedCount: Object.keys(runnerVerifiedMap).length,
    pipelineBypassCount: pipelineBypassIds.size,
    observeInteractiveCount: observeInteractiveIds.size,
    counts: {
      ...counts,
      declared: declaredTotal,
      verified: verifiedTotal,
      covered: verifiedTotal,
      declaredOnly: declaredOnlyTotal,
      exception: exceptionTotal,
      unverified: unverifiedTotal,
      uncovered: unverifiedTotal,
    },
    capabilityCount: capabilities.length,
    closedGroups: [...closedGroups],
    byGroup,
    byScreen,
    excluded: { adminCount: counts.admin, studentCount: counts.student, admin: adminLists, student: studentLists },
    unclassified: unclassifiedList,
    errors,
    warnings,
  };
}

function parseArgs(argv) {
  const opts = { scope: 'lecturer', group: '', strict: false, exportExcluded: '', report: '', json: false };
  for (let i = 0; i < argv.length; i += 1) {
    const a = argv[i];
    if (a.startsWith('--scope=')) opts.scope = a.slice(8).trim();
    else if (a.startsWith('--group=')) opts.group = a.slice(8).trim();
    else if (a === '--strict') opts.strict = true;
    else if (a === '--json') opts.json = true;
    else if (a === '--report' && argv[i + 1]) { opts.report = argv[i + 1]; i += 1; }
    else if (a.startsWith('--report=')) opts.report = a.slice(9).trim();
    else if (a === '--export-excluded' && argv[i + 1]) { opts.exportExcluded = argv[i + 1]; i += 1; }
    else if (a.startsWith('--export-excluded=')) opts.exportExcluded = a.slice(18).trim();
  }
  return opts;
}

function main() {
  const opts = parseArgs(process.argv.slice(2));
  const uiMap = JSON.parse(fs.readFileSync(MAP_PATH, 'utf8'));
  const verbs = JSON.parse(fs.readFileSync(VERBS_PATH, 'utf8'));
  const registry = JSON.parse(fs.readFileSync(REGISTRY_PATH, 'utf8'));
  const reportPath = opts.report
    ? (path.isAbsolute(opts.report) ? opts.report : path.join(REPO_ROOT, opts.report))
    : DEFAULT_REPORT_PATH;
  const runnerReport = fs.existsSync(reportPath) ? JSON.parse(fs.readFileSync(reportPath, 'utf8')) : null;

  const res = analyzeCapabilityRegistry(uiMap, verbs, registry, { ...opts, runnerReport });
  if (opts.exportExcluded) {
    const outPath = path.isAbsolute(opts.exportExcluded) ? opts.exportExcluded : path.join(REPO_ROOT, opts.exportExcluded);
    fs.mkdirSync(path.dirname(outPath), { recursive: true });
    fs.writeFileSync(outPath, JSON.stringify({
      generatedAt: new Date().toISOString(),
      scope: res.scope,
      counts: res.counts,
      byGroup: res.byGroup,
      byScreen: res.byScreen,
      excluded: res.excluded,
      unclassified: res.unclassified,
    }, null, 2), 'utf8');
  }

  if (opts.json) {
    console.log(JSON.stringify(res, null, 2));
  } else {
    console.log(`=== QUANTA CAPABILITY COVERAGE A1 (scope=${res.scope}) ===`);
    console.log(`Tổng UI map: ${res.counts.total} | lecturer: ${res.counts.lecturer} | admin (loại): ${res.counts.admin} | student (loại): ${res.counts.student} | unclassified: ${res.counts.unclassified}`);
    console.log(`Capabilities: ${res.capabilityCount} | Khai báo trong sổ: ${res.counts.declared} | Runner xác nhận (A1): ${res.counts.verified} | Chỉ khai báo (chưa chạm): ${res.counts.declaredOnly} | Ngoại lệ: ${res.counts.exception} | Chưa xác nhận: ${res.counts.unverified}`);
    console.log(`Admin tách: admin_portal=${res.excluded.admin.admin_portal.length}, extra_admin_shared=${res.excluded.admin.extra_admin_shared.length}, extra_admin_lecturer_screen=${res.excluded.admin.extra_admin_lecturer_screen.length}`);
    console.log(`Student tách: student_portal=${res.excluded.student.student_portal.length}, extra_student_shared=${res.excluded.student.extra_student_shared.length}, student_component_file=${res.excluded.student.student_component_file.length}`);
    console.log('\n--- Theo nhóm Đợt 5–8 (khai báo / runner xác nhận / ngoại lệ / chưa xác nhận) ---');
    for (const [gId, st] of Object.entries(res.byGroup)) {
      if (opts.group && gId !== opts.group) continue;
      console.log(`  [${st.batch}] ${gId}: tổng=${st.total} | khai báo=${st.declared} | xác nhận=${st.verified} | chỉ khai báo=${st.declaredOnly} | ngoại lệ=${st.exception} | chưa xác nhận=${st.unverified}${st.closed ? ' [CLOSED]' : ''}`);
    }
    console.log('\n--- Theo màn hình (lecturer) ---');
    for (const [scr, st] of Object.entries(res.byScreen).sort((a, b) => b[1].unverified - a[1].unverified)) {
      if (opts.group && st.group !== opts.group) continue;
      console.log(`  ${scr} (${st.group}): tổng=${st.total} | khai báo=${st.declared} | xác nhận=${st.verified} | ngoại lệ=${st.exception} | chưa xác nhận=${st.unverified}`);
    }
    if (res.warnings.length) { console.log('\nCẢNH BÁO:'); res.warnings.forEach((w) => console.log(`  - ${w}`)); }
    if (res.errors.length) { console.log('\nLỖI:'); res.errors.forEach((e) => console.log(`  - ${e}`)); }
    if (opts.exportExcluded) console.log(`\nĐã xuất danh sách loại trừ: ${opts.exportExcluded}`);
  }
  process.exit(res.ok ? 0 : 1);
}

if (require.main === module) main();
module.exports = { classifyElement, analyzeCapabilityRegistry };
