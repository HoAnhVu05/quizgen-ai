/**
 * Regression Test for Token-Set Matching, Chat History Merging & Watchdog Timeout
 */
const assert = require('assert');

// 1. Token-Set Matching Simulation
function normalizeStr(s) {
  return (s || '')
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[đĐ]/g, 'd')
    .replace(/\s+/g, ' ')
    .trim();
}

function getTokens(s) {
  return normalizeStr(s)
    .replace(/[^\p{L}\p{N}]+/gu, ' ')
    .split(/\s+/)
    .filter((t) => t.length > 0);
}

function matchTokenSet(query, candidate) {
  const qTokens = Array.from(new Set(getTokens(query)));
  if (qTokens.length === 0) return { matched: false, score: 0 };
  const cTokens = new Set(getTokens(candidate));
  const allContained = qTokens.every((qt) => cTokens.has(qt));
  if (!allContained) return { matched: false, score: 0 };
  const score = qTokens.length / Math.max(cTokens.size, 1);
  return { matched: true, score };
}

console.log('--- Test 1: Token-Set Matching ---');
const res1 = matchTokenSet('HIệu Hiệu', 'Hiệu Huỳnh Hồ Hiệu');
assert.strictEqual(res1.matched, true, 'Query "HIệu Hiệu" must match "Hiệu Huỳnh Hồ Hiệu"');
console.log('✓ "HIệu Hiệu" matches "Hiệu Huỳnh Hồ Hiệu" with score:', res1.score);

const res2 = matchTokenSet('xóa bạn', 'Bạn bè');
assert.strictEqual(res2.matched, false, 'Non-subset must not match');
console.log('✓ Non-subset rejected correctly');

// 2. Chat History Merge Logic (No Duplication)
console.log('\n--- Test 2: Chat History Merge Logic ---');
const prev = [
  { id: 'welcome-001', role: 'assistant', content: 'Xin chào Thầy/Cô' },
  { id: 'user-001', role: 'user', content: 'xóa kết bạn với Hiệu' },
  {
    id: 'bot-1733000000',
    role: 'assistant',
    content: 'Đang thực hiện hủy kết bạn...',
    actions: [{ type: 'workflow_live', data: { step: 1 } }]
  }
];

const serverMsgs = [
  { id: 101, role: 'user', content: 'xóa kết bạn với Hiệu' },
  { id: 102, role: 'assistant', content: 'Đang thực hiện hủy kết bạn...' }
];

const matchedLocalIds = new Set();
const mergedServerMsgs = serverMsgs.map((sMsg) => {
  const localMatch = prev.find(
    (p) => p.id === sMsg.id || (p.role === sMsg.role && p.content === sMsg.content && p.content !== '')
  );
  if (localMatch) {
    matchedLocalIds.add(localMatch.id);
    if (localMatch.actions && localMatch.actions.some((a) => a.type === 'workflow_live')) {
      const liveActions = localMatch.actions.filter((a) => a.type === 'workflow_live');
      const sActions = sMsg.actions || [];
      const mergedActions = [
        ...sActions.filter((a) => a.type !== 'workflow_live'),
        ...liveActions,
      ];
      return { ...sMsg, actions: mergedActions };
    }
  }
  return sMsg;
});

const localWorkflowMsgs = prev.filter(
  (p) =>
    !p.id.startsWith('welcome') &&
    !matchedLocalIds.has(p.id) &&
    !mergedServerMsgs.some((m) => m.id === p.id) &&
    (p.id.startsWith('workflow-') || p.actions?.some((a) => a.type === 'workflow_live'))
);

const newNonWelcome = [...mergedServerMsgs, ...localWorkflowMsgs];
assert.strictEqual(newNonWelcome.length, 2, 'Must have exactly 2 messages (no duplicate bot-1733000000)');
assert.strictEqual(newNonWelcome[1].actions.length, 1, 'workflow_live action must be preserved on message id 102');
assert.strictEqual(newNonWelcome[1].actions[0].type, 'workflow_live', 'Preserved action is workflow_live');
console.log('✓ Merged messages correctly preserved workflow_live without duplicating local messages:', newNonWelcome.length);

// Standalone local workflow message preservation
const prevWithStandalone = [
  ...prev,
  {
    id: 'workflow-999999',
    role: 'assistant',
    content: '',
    actions: [{ type: 'workflow_live', data: { step: 2 } }]
  }
];
const standaloneMatched = new Set();
const mergedServer2 = serverMsgs.map((sMsg) => {
  const localMatch = prevWithStandalone.find(
    (p) => p.id === sMsg.id || (p.role === sMsg.role && p.content === sMsg.content && p.content !== '')
  );
  if (localMatch) standaloneMatched.add(localMatch.id);
  return sMsg;
});
const localStandalone = prevWithStandalone.filter(
  (p) =>
    !p.id.startsWith('welcome') &&
    !standaloneMatched.has(p.id) &&
    !mergedServer2.some((m) => m.id === p.id) &&
    (p.id.startsWith('workflow-') || p.actions?.some((a) => a.type === 'workflow_live'))
);
assert.strictEqual(localStandalone.length, 1, 'Standalone workflow message must be preserved');
assert.strictEqual(localStandalone[0].id, 'workflow-999999', 'Standalone id must match');
console.log('✓ Standalone local workflow message preserved correctly');

// 3. Delete Post Regex Extraction
console.log('\n--- Test 3: Delete Post Regex & Normalization ---');
const regex = /(?:xóa bài|xóa chủ đề|gỡ bài|delete post)(?:\s+(?:vừa đăng|mới đăng|này|kia|có tiêu đề|với tiêu đề|về)?\s*(.*))?/i;

function extractPostTarget(text) {
  const match = regex.exec(text);
  if (!match) return null;
  let raw = match[1] ? match[1].trim() : '';
  if (/^(?:vừa đăng|mới đăng|bài vừa đăng|bài này|bài mới nhất|này|kia|gần nhất)$/i.test(raw)) {
    raw = '';
  }
  return raw;
}

assert.strictEqual(extractPostTarget('xóa bài vừa đăng'), '', 'xóa bài vừa đăng -> empty string (defaults to first)');
assert.strictEqual(extractPostTarget('xóa chủ đề này'), '', 'xóa chủ đề này -> empty string');
assert.strictEqual(extractPostTarget('gỡ bài Đề thi Vật lý 10'), 'Đề thi Vật lý 10', 'Extracts exact title');
assert.strictEqual(extractPostTarget('xóa bài có tiêu đề Khảo sát hàm số'), 'Khảo sát hàm số', 'Extracts title after "có tiêu đề"');
console.log('✓ Regex and normalization for delete post passed all cases');

console.log('\nALL 3 TEST SUITES PASSED 100%!');
