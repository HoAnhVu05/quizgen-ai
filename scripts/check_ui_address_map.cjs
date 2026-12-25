/**
 * Script kiểm tra tính hợp lệ, chống trùng ID và thống kê độ phủ của File Địa Chỉ UI:
 * `src/config/quantaUIAddressMap.json`
 *
 * Cách dùng:
 *   node scripts/check_ui_address_map.cjs
 *   node scripts/check_ui_address_map.cjs --suggest <feature> <zone> <action>
 */

const { execSync } = require('child_process');
const fs = require('fs');
const path = require('path');

function isWeakVietnameseLabel(label, elId = '') {
  const s = String(label || '').trim();
  if (s.length < 8) return 'Label quá ngắn (< 8 ký tự), không đủ rõ nghĩa cho Quanta.';
  if (/^thao\s+t[áa]c\b/i.test(s)) return 'Label máy móc dạng "Thao tác ..." — hãy mô tả rõ chức năng bằng tiếng Việt tự nhiên.';
  if (elId && s.toLowerCase() === String(elId).replace(/[-_]+/g, ' ').toLowerCase()) {
    return 'Label chỉ lặp lại tên ID tiếng Anh — hãy giải thích chức năng bằng tiếng Việt.';
  }
  return null;
}

function getStagedAddedLabels() {
  try {
    const diff = execSync('git diff --cached -U0 -- src/config/quantaUIAddressMap.json', {
      cwd: path.resolve(__dirname, '..'),
      encoding: 'utf8',
      stdio: ['ignore', 'pipe', 'ignore'],
    });
    const added = [];
    for (const line of diff.split(/\r?\n/)) {
      if (!line.startsWith('+') || line.startsWith('+++')) continue;
      const m = /^\+\s*"label"\s*:\s*"([^"]+)"/.exec(line);
      if (m) added.push(m[1]);
    }
    return added;
  } catch {
    return [];
  }
}

const ROOT = path.resolve(__dirname, '..');
const MAP_PATH = path.join(ROOT, 'src', 'config', 'quantaUIAddressMap.json');
const COMPONENTS_DIR = path.join(ROOT, 'src', 'components');

function walkTsx(dir) {
  let results = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      results = results.concat(walkTsx(full));
    } else if (entry.isFile() && entry.name.endsWith('.tsx')) {
      results.push(full);
    }
  }
  return results;
}

function slugify(str) {
  return String(str || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[đĐ]/g, 'd')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '');
}

function loadAddressMap() {
  const raw = fs.readFileSync(MAP_PATH, 'utf8');
  return JSON.parse(raw);
}

function collectExistingTestIds(tsxFiles) {
  const seenInCode = new Map(); // testid -> [{ file, line }]
  let totalButtons = 0;
  let buttonsWithIdOrTestId = 0;

  for (const filePath of tsxFiles) {
    const rel = path.relative(ROOT, filePath).replace(/\\/g, '/');
    const content = fs.readFileSync(filePath, 'utf8');
    const lines = content.split(/\r?\n/);

    const buttonMatches = content.match(/<button\b[\s\S]*?>/g) || [];
    totalButtons += buttonMatches.length;
    for (const tag of buttonMatches) {
      if (/\b(?:data-testid|id)=/.test(tag)) {
        buttonsWithIdOrTestId += 1;
      }
    }

    lines.forEach((line, idx) => {
      const re = /data-testid=["']([^"']+)["']/g;
      let m;
      while ((m = re.exec(line)) !== null) {
        const tid = m[1];
        if (!seenInCode.has(tid)) seenInCode.set(tid, []);
        seenInCode.get(tid).push({ file: rel, line: idx + 1 });
      }
    });
  }

  return { seenInCode, totalButtons, buttonsWithIdOrTestId };
}

function collectCoverage(tsxFiles, { includeAdmin }) {
  let nonAdminBtns = 0;
  let nonAdminTaggedBtns = 0;
  let nonAdminFields = 0;
  let nonAdminTaggedFields = 0;
  let adminBtns = 0;
  let adminTaggedBtns = 0;
  let adminFields = 0;
  let adminTaggedFields = 0;
  const untaggedItems = [];
  const untaggedAdminItems = [];

  for (const filePath of tsxFiles) {
    const rel = path.relative(ROOT, filePath).replace(/\\/g, '/');
    const isAdminFile =
      rel.startsWith('src/components/admin/') || rel === 'src/components/AdminPortalScreen.tsx';
    if (isAdminFile && !includeAdmin) {
      continue;
    }
    const lines = fs.readFileSync(filePath, 'utf8').split(/\r?\n/);
    for (let i = 0; i < lines.length; i++) {
      const l = lines[i];
      if (/<button\b/.test(l)) {
        let chunk = lines.slice(i, Math.min(i + 15, lines.length)).join(' ');
        const end = chunk.indexOf('>');
        if (end !== -1) chunk = chunk.slice(0, end + 1);
        const hasTag = /data-testid=/.test(chunk);
        if (isAdminFile) {
          adminBtns++;
          if (hasTag) adminTaggedBtns++;
          else untaggedAdminItems.push(`${rel}:${i + 1} (<button>)`);
        } else {
          nonAdminBtns++;
          if (hasTag) nonAdminTaggedBtns++;
          else untaggedItems.push(`${rel}:${i + 1} (<button>)`);
        }
      }
      if (/<(input|textarea|select)\b/.test(l)) {
        let chunk = lines.slice(i, Math.min(i + 15, lines.length)).join(' ');
        const end = chunk.indexOf('>');
        if (end !== -1) chunk = chunk.slice(0, end + 1);
        const hasTag = /(?:data-testid|id)=/.test(chunk);
        if (isAdminFile) {
          adminFields++;
          if (hasTag) adminTaggedFields++;
          else untaggedAdminItems.push(`${rel}:${i + 1} (<form-control>)`);
        } else {
          nonAdminFields++;
          if (hasTag) nonAdminTaggedFields++;
          else untaggedItems.push(`${rel}:${i + 1} (<form-control>)`);
        }
      }
    }
  }
  return {
    nonAdminBtns,
    nonAdminTaggedBtns,
    nonAdminFields,
    nonAdminTaggedFields,
    adminBtns,
    adminTaggedBtns,
    adminFields,
    adminTaggedFields,
    untaggedItems,
    untaggedAdminItems,
  };
}

function main() {
  const args = process.argv.slice(2);
  const map = loadAddressMap();
  const zones = map.zones || {};
  const elements = map.elements || {};
  const tsxFiles = walkTsx(COMPONENTS_DIR);
  const { seenInCode, totalButtons, buttonsWithIdOrTestId } = collectExistingTestIds(tsxFiles);

  if (args[0] === '--suggest') {
    const feature = slugify(args[1] || 'app');
    const zone = slugify(args[2] || 'main');
    const action = slugify(args[3] || 'action');
    const base = [feature, zone, action].filter(Boolean).join('-');
    let candidate = base;
    let counter = 2;
    while (elements[candidate] || seenInCode.has(candidate)) {
      candidate = `${base}-${counter++}`;
    }
    console.log(`Suggested unique ID: ${candidate}`);
    return;
  }

  let errors = 0;
  const warnings = [];

  // 1. Check duplicate JSON keys in raw text (since JSON.parse silently overwrites duplicate keys)
  const rawText = fs.readFileSync(MAP_PATH, 'utf8');
  const elementsSectionIdx = rawText.indexOf('"elements"');
  if (elementsSectionIdx !== -1) {
    const keyMatches = [...rawText.slice(elementsSectionIdx).matchAll(/^ {4}"([^"]+)":\s*\{/gm)].map((m) => m[1]);
    const keyCount = new Map();
    for (const k of keyMatches) keyCount.set(k, (keyCount.get(k) || 0) + 1);
    for (const [k, count] of keyCount.entries()) {
      if (count > 1) {
        console.error(`[ERROR] Trùng key "${k}" (${count} lần) trong quantaUIAddressMap.json!`);
        errors++;
      }
    }
  }

  // 2. Validate zones parent pointers, cycle freedom, openTriggerId, modal chain, and screen IDs
  const ALLOWED_SCREENS = new Set([
    '*', 'login', 'register', 'dashboard', 'upload', 'generate', 'review', 'bank', 'qgroup', 'study_groups', 'forum', 'support', 'admin_portal', 'student_portal',
  ]);
  const DYNAMIC_MODALS = new Set([
    'public_profile.modal',
    'lightbox.modal',
    'docpreview.image_modal',
    'docpreview.excel_modal',
    'docpreview.pdf_modal',
    'docpreview.quicklook_modal',
    'diagram.modal',
  ]);
  for (const [zoneId, zoneDef] of Object.entries(zones)) {
    if (zoneDef.screen && !ALLOWED_SCREENS.has(zoneDef.screen)) {
      console.error(`[ERROR] Zone "${zoneId}" khai báo screen không hợp lệ: "${zoneDef.screen}"`);
      errors++;
    }
    if (zoneDef.parentZone && !zones[zoneDef.parentZone]) {
      console.error(`[ERROR] Zone "${zoneId}" tham chiếu parentZone không tồn tại: "${zoneDef.parentZone}"`);
      errors++;
    }
    if (zoneDef.openTriggerId && !elements[zoneDef.openTriggerId]) {
      console.error(`[ERROR] Zone "${zoneId}" tham chiếu openTriggerId chưa đăng ký: "${zoneDef.openTriggerId}"`);
      errors++;
    }
    // Kiểm tra chống vòng lặp vô hạn trong chuỗi parentZone -> ... -> root
    if (zoneDef.parentZone) {
      const seen = new Set([zoneId]);
      let cur = zoneDef.parentZone;
      while (cur && zones[cur]) {
        if (seen.has(cur)) {
          console.error(`[ERROR] Phát hiện vòng lặp parentZone tại zone "${zoneId}" -> "${cur}"`);
          errors++;
          break;
        }
        seen.add(cur);
        cur = zones[cur].parentZone;
      }
    }
    // Mọi modal mới đều phải khai báo parentZone để gắn đúng nhánh cây (hoặc dynamicOpen: true nếu là overlay mở toàn cục)
    const isModalZone = zoneId.endsWith('.modal') || zoneId.endsWith('_modal');
    if (isModalZone && !DYNAMIC_MODALS.has(zoneId) && !zoneDef.dynamicOpen) {
      if (!zoneDef.parentZone) {
        console.error(`[ERROR] Modal "${zoneId}" thiếu parentZone (hoặc dynamicOpen: true nếu là overlay độc lập).`);
        errors++;
      }
    }
  }

  // 3. Validate elements zone & file existence & check code duplicates
  for (const [elId, elDef] of Object.entries(elements)) {
    if (!elDef.zone || !zones[elDef.zone]) {
      console.error(`[ERROR] Element "${elId}" khai báo zone không hợp lệ: "${elDef.zone}"`);
      errors++;
    }
    if (!elDef.selector || !elDef.label) {
      console.error(`[ERROR] Element "${elId}" thiếu selector hoặc label mô tả.`);
      errors++;
    }
    if (elDef.file && !fs.existsSync(path.join(ROOT, elDef.file))) {
      console.error(`[ERROR] Element "${elId}" trỏ tới file không tồn tại: "${elDef.file}"`);
      errors++;
    }
    if (elDef.aiCallable !== undefined && typeof elDef.aiCallable !== 'boolean') {
      console.error(`[ERROR] Element "${elId}" có aiCallable không hợp lệ (phải là boolean): ${String(elDef.aiCallable)}`);
      errors++;
    }
  }

  // Thu thập testid thuộc zone container/openCheck để không báo warning thừa
  const zoneTestIds = new Set();
  for (const zoneDef of Object.values(zones)) {
    const raw = `${zoneDef.containerSelector || ''} ${zoneDef.openCheckSelector || ''}`;
    let zm;
    const zre = /data-testid=["']([^"']+)["']/g;
    while ((zm = zre.exec(raw)) !== null) {
      zoneTestIds.add(zm[1]);
    }
  }

  const isStrictAll = args.includes('--strict-all');
  const isStrictNonAdmin = isStrictAll || args.includes('--strict-non-admin');
  const checkStagedLabels = args.includes('--check-staged-labels');

  // 3b. Thống kê label máy móc hiện có & chặn tuyệt đối nếu commit mới thêm/sửa label yếu
  let legacyWeakLabels = 0;
  for (const [elId, elDef] of Object.entries(elements)) {
    if (isWeakVietnameseLabel(elDef.label, elId)) {
      legacyWeakLabels++;
    }
  }
  if (checkStagedLabels) {
    const stagedLabels = getStagedAddedLabels();
    for (const lbl of stagedLabels) {
      const reason = isWeakVietnameseLabel(lbl);
      if (reason) {
        console.error(`[ERROR] Staged label không đạt chuẩn: "${lbl}" -> ${reason}`);
        errors++;
      }
    }
  }

  // 4. Check data-testid in TSX vs quantaUIAddressMap.json
  for (const [tid, locs] of seenInCode.entries()) {
    if (locs.length > 1) {
      console.error(`[ERROR] data-testid="${tid}" bị dùng trùng ở ${locs.length} chỗ: ${locs.map((l) => `${l.file}:${l.line}`).join(', ')}`);
      errors++;
    }
    if (!elements[tid] && !zoneTestIds.has(tid)) {
      const isAdminOnlyLoc = locs.every(
        (l) => l.file.startsWith('src/components/admin/') || l.file === 'src/components/AdminPortalScreen.tsx'
      );
      if (isStrictAll || (isStrictNonAdmin && !isAdminOnlyLoc)) {
        console.error(`[ERROR] data-testid="${tid}" trong code (${locs[0].file}:${locs[0].line}) CHƯA đăng ký vào src/config/quantaUIAddressMap.json.`);
        errors++;
      } else {
        warnings.push(`data-testid="${tid}" trong code (${locs[0].file}:${locs[0].line}) chưa đăng ký vào quantaUIAddressMap.json.`);
      }
    }
  }

  const coverage = collectCoverage(tsxFiles, { includeAdmin: true });
  console.log(`=== QUANTA UI ADDRESS MAP REPORT ===`);
  console.log(`Zones đã khai báo        : ${Object.keys(zones).length}`);
  console.log(`Phần tử đã đăng ký Map   : ${Object.keys(elements).length}`);
  console.log(`Nút <button> toàn app    : ${buttonsWithIdOrTestId} / ${totalButtons}`);
  console.log(`Nút User/Lecturer (!admin): ${coverage.nonAdminTaggedBtns} / ${coverage.nonAdminBtns}`);
  console.log(`Ô nhập User/Lecturer     : ${coverage.nonAdminTaggedFields} / ${coverage.nonAdminFields}`);
  console.log(`Nút Admin Portal (admin) : ${coverage.adminTaggedBtns} / ${coverage.adminBtns}`);
  console.log(`Ô nhập Admin Portal      : ${coverage.adminTaggedFields} / ${coverage.adminFields}`);
  console.log(`Label máy móc cũ (warn)  : ${legacyWeakLabels}`);

  if (isStrictNonAdmin && coverage.untaggedItems.length > 0) {
    console.error(`\n[ERROR] Còn ${coverage.untaggedItems.length} phần tử ngoài Admin chưa có data-testid:`);
    coverage.untaggedItems.forEach((u) => console.error(`  - ${u}`));
    errors += coverage.untaggedItems.length;
  }
  if (isStrictAll && coverage.untaggedAdminItems.length > 0) {
    console.error(`\n[ERROR] Còn ${coverage.untaggedAdminItems.length} phần tử Admin chưa có data-testid:`);
    coverage.untaggedAdminItems.forEach((u) => console.error(`  - ${u}`));
    errors += coverage.untaggedAdminItems.length;
  }

  // 5. Tự động kiểm tra đồng bộ Hợp đồng Quanta <-> Frontend (4-Step & Workflows)
  function walkContractFiles(dir, predicate) {
    if (!fs.existsSync(dir)) return [];
    let results = [];
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) {
        results = results.concat(walkContractFiles(full, predicate));
      } else if (entry.isFile() && predicate(entry.name, full)) {
        results.push(full);
      }
    }
    return results;
  }

  function checkQuantaContractSync() {
    let syncErrors = 0;
    const rootDir = path.resolve(__dirname, '..');
    const servicesDir = path.join(rootDir, 'src', 'services');
    const quantaCommandsDir = path.join(servicesDir, 'quantaCommands');
    const copilotDir = path.join(rootDir, 'src', 'components', 'copilot');
    const isRuntimeTs = (name) => /\.ts$/i.test(name) && !/\.d\.ts$/i.test(name) && !/\.test\.ts$/i.test(name);
    const workflowFiles = Array.from(
      new Set([
        ...walkContractFiles(servicesDir, (name) => isRuntimeTs(name) && /^quanta/i.test(name)),
        ...walkContractFiles(quantaCommandsDir, isRuntimeTs),
        ...walkContractFiles(copilotDir, isRuntimeTs),
      ])
    ).sort((a, b) => a.localeCompare(b));

    const zoneCallRe = /QuantaTreeRunner\.ensureZoneOpen\(\s*['"]([^'"]+)['"]/g;
    const addrCallRe = /QuantaTreeRunner\.(?:clickAddress|typeAddress|setAddressValue|selectDynamicItem)\(\s*['"]([^'"]+)['"]/g;

    for (const wfPath of workflowFiles) {
      const content = fs.readFileSync(wfPath, 'utf8');
      const relWf = path.relative(rootDir, wfPath).replace(/\\/g, '/');

      let zm;
      while ((zm = zoneCallRe.exec(content)) !== null) {
        const zId = zm[1];
        if (!zones[zId]) {
          console.error(`[ERROR] [QUANTA CONTRACT SYNC] ${relWf} phụ thuộc zone "${zId}" nhưng zone này đã bị xóa/đổi tên khỏi quantaUIAddressMap.json!`);
          syncErrors++;
        }
      }

      let am;
      while ((am = addrCallRe.exec(content)) !== null) {
        const elId = am[1];
        if (!elements[elId] && !zones[elId]) {
          console.error(`[ERROR] [QUANTA CONTRACT SYNC] ${relWf} phụ thuộc ID "${elId}" nhưng ID này không còn trong quantaUIAddressMap.json! Hãy đồng bộ lại.`);
          syncErrors++;
          continue;
        }
        const elDef = elements[elId];
        if (elDef && elDef.file && !elDef.isDynamic) {
          const targetTsx = path.join(rootDir, elDef.file);
          if (fs.existsSync(targetTsx)) {
            const tsxSrc = fs.readFileSync(targetTsx, 'utf8');
            if (!tsxSrc.includes(elId) && !(elDef.selector && !elDef.selector.includes(elId))) {
              warnings.push(`[QUANTA CONTRACT SYNC] "${elId}" (${relWf}) được map tới ${elDef.file}, nhưng file này hiện không thấy chuỗi "${elId}" (có thể đã bị đổi tên hoặc chuyển sang file con).`);
            }
          }
        }
      }
    }

    const requiredObservers = [
      { file: 'src/components/TextbookUploadScreen.tsx', key: 'step1_upload' },
      { file: 'src/components/AIGenerationScreen.tsx', key: 'step2_generate' },
      { file: 'src/components/ReviewWorkspaceScreen.tsx', key: 'step3_review' },
      { file: 'src/components/QuestionBankScreen.tsx', key: 'step4_bank' },
    ];
    for (const obs of requiredObservers) {
      const obsPath = path.join(rootDir, obs.file);
      if (!fs.existsSync(obsPath)) continue;
      const obsSrc = fs.readFileSync(obsPath, 'utf8');
      if (!obsSrc.includes(`'${obs.key}'`) && !obsSrc.includes(`"${obs.key}"`)) {
        console.error(`[ERROR] [4-STEP SYNC] ${obs.file} bị thiếu useQuantaStateObserver('${obs.key}', ...) — Quanta sẽ mất khả năng quan sát bước này!`);
        syncErrors++;
      }
    }
    return syncErrors;
  }

  errors += checkQuantaContractSync();

  if (warnings.length > 0) {
    console.warn(`\nWarnings (${warnings.length}):`);
    warnings.forEach((w) => console.warn(`  - ${w}`));
  }

  if (errors > 0) {
    console.error(`\nFAILED với ${errors} lỗi!`);
    process.exit(1);
  }
  console.log(`\nPASSED: 0 lỗi trùng ID hoặc sai cấu trúc!`);
}

main();
