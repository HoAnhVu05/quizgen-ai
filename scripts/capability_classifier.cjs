/**
 * Quanta Capability Classifier — phân loại 100% phần tử trong quantaUIAddressMap.json
 * vào đúng 1 trong 4 nhóm: admin | student | lecturer | unclassified (bắt buộc = 0).
 */

const LECTURER_SCREENS = new Set([
  'qgroup', 'bank', 'upload', 'generate', 'review',
  'forum', 'login', 'study_groups', 'register', 'support', 'dashboard', '*',
]);

// Phần tử nằm trong màn hình giảng viên nhưng bọc cứng {isAdmin && ...}
const ADMIN_ONLY_IDS = {
  'textbook-inspect-reprocess-banner-btn': 'InspectChunksModal.tsx:365 (isAdmin=true)',
  'textbook-inspect-reprocess-btn': 'InspectChunksModal.tsx:479 (isAdmin=true)',
};

// Phần tử nằm trong file dùng chung/màn hình giảng viên nhưng bọc cứng {isStudent ? ...}
const STUDENT_ONLY_IDS = {
  'qgroup-study-student-code-input': 'CreateOrJoinStudyGroupModal.tsx:278 (isStudent=true)',
  'qgroup-study-student-join-submit-btn': 'CreateOrJoinStudyGroupModal.tsx:467 (isStudent=true)',
  'qgroup-chat-start-assignment-btn': 'StudyAssignmentChatCard.tsx:88 (isStudent=true)',
  'qgroup-chat-open-history-btn': 'StudyAssignmentChatCard.tsx:99 (isStudent=true)',
  'study-history-my-review-btn': 'StudyHistoryModal.tsx:802 (isStudent=true)',
  'study-history-start-btn': 'StudyHistoryModal.tsx:813 (isStudent=true)',
};

function normalizeFilePath(p) {
  return String(p || '').replace(/\\/g, '/');
}

function resolveEffectiveScreen(zoneId, zones) {
  const seen = new Set();
  let cur = zoneId;
  while (cur && !seen.has(cur)) {
    seen.add(cur);
    const z = zones[cur];
    if (!z) break;
    if (z.screen && z.screen !== '*') return z.screen;
    cur = z.parentZone || '';
  }
  return zones[zoneId] ? (zones[zoneId].screen || '') : '';
}

function classifyElement(id, elem, zones) {
  const zoneId = String(elem.zone || '');
  const zoneDef = zones[zoneId] || {};
  const rawScreen = String(zoneDef.screen || '');
  const effectiveScreen = resolveEffectiveScreen(zoneId, zones);
  const file = normalizeFilePath(elem.file);

  if (
    rawScreen === 'admin_portal' ||
    effectiveScreen === 'admin_portal' ||
    /(^|\/)admin\//i.test(file) ||
    file.includes('AdminPortalScreen')
  ) {
    return {
      bucket: 'admin',
      sub: rawScreen === 'admin_portal' ? 'admin_portal' : 'admin_component_file',
      reason: `screen=${rawScreen || effectiveScreen}, file=${file}`,
    };
  }
  if (ADMIN_ONLY_IDS[id]) {
    return {
      bucket: 'admin',
      sub: 'extra_admin_lecturer_screen',
      reason: `admin-only guard (${id}) at ${ADMIN_ONLY_IDS[id]}`,
    };
  }
  if (/^(nav-admin-|topheader-admin-|admin-|dashboard-hero-admin-)/.test(id)) {
    return {
      bucket: 'admin',
      sub: rawScreen === '*' ? 'extra_admin_shared' : 'extra_admin_lecturer_screen',
      reason: `admin-only id (${id}) in ${file || rawScreen}`,
    };
  }

  if (
    rawScreen === 'student_portal' ||
    effectiveScreen === 'student_portal' ||
    /(^|\/)student\//i.test(file) ||
    file.includes('StudentPortalScreen')
  ) {
    return {
      bucket: 'student',
      sub: rawScreen === 'student_portal' ? 'student_portal' : 'student_component_file',
      reason: `screen=${rawScreen || effectiveScreen}, file=${file}`,
    };
  }
  if (STUDENT_ONLY_IDS[id]) {
    return {
      bucket: 'student',
      sub: 'extra_student_lecturer_screen',
      reason: `student-only guard (${id}) at ${STUDENT_ONLY_IDS[id]}`,
    };
  }
  if (/^(nav-student-|topheader-student-|student-)/.test(id)) {
    return {
      bucket: 'student',
      sub: rawScreen === '*' ? 'extra_student_shared' : 'extra_student_lecturer_screen',
      reason: `student-only id (${id}) in ${file || rawScreen}`,
    };
  }

  if (LECTURER_SCREENS.has(rawScreen) || LECTURER_SCREENS.has(effectiveScreen)) {
    return { bucket: 'lecturer', sub: rawScreen || effectiveScreen, reason: `screen=${rawScreen || effectiveScreen}` };
  }
  return { bucket: 'unclassified', sub: rawScreen || 'missing', reason: `unknown screen=${rawScreen}, zone=${zoneId}` };
}

function buildScreenToGroup(groups) {
  const m = {};
  for (const [groupId, gDef] of Object.entries(groups || {})) {
    for (const scr of gDef.screens || []) {
      m[scr] = groupId;
    }
  }
  return m;
}

module.exports = {
  LECTURER_SCREENS,
  normalizeFilePath,
  resolveEffectiveScreen,
  classifyElement,
  buildScreenToGroup,
};
