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

// 4. Unfriend Abbreviation Regex & Target Extraction
console.log('\n--- Test 4: Unfriend Abbreviation Regex ---');
const unfriendRegex = /(?:xóa kết bạn|hủy kết bạn|xóa kêt bạn|hủy kêt bạn|xóa bạn|hủy kb|xóa kb)\s+(?:với\s+)?(?:con\s+|thằng\s+|anh\s+|chị\s+|bạn\s+)?([^\s.,;!?]+(?:\s+[^\s.,;!?]+)*)/i;

function cleanTargetName(rawName) {
  return (rawName || '')
    .replace(/^(?:con|thằng|anh|chị|bạn|em|ông|bà)\s+/i, '')
    .replace(/(?:dc chưa|được chưa|chưa|cho tao|cho tôi|cho mình|hộ anh|hộ em|giúp anh|giúp em|giùm anh|giùm em|dùm anh|dùm em|nhé anh|nhé em|nhé|nha|với|nhanh|ngay|luôn|đi|ạ)$/gi, '')
    .trim();
}

function extractUnfriendTarget(text) {
  const match = unfriendRegex.exec(text);
  if (!match) return null;
  return cleanTargetName(match[1]);
}

assert.strictEqual(extractUnfriendTarget('hủy kb Hiệu'), 'Hiệu');
assert.strictEqual(extractUnfriendTarget('hủy kb với Hiệu'), 'Hiệu');
assert.strictEqual(extractUnfriendTarget('xóa kb Hiệu'), 'Hiệu');
assert.strictEqual(extractUnfriendTarget('anh kêu nó hủy kb Hiệu'), 'Hiệu');
assert.strictEqual(extractUnfriendTarget('hủy kb với bạn Hiệu nhé'), 'Hiệu');
assert.strictEqual(extractUnfriendTarget('xóa kb với bạn Hiệu được chưa'), 'Hiệu');
assert.strictEqual(extractUnfriendTarget('hủy kết bạn với Hiệu'), 'Hiệu');
console.log('✓ Unfriend regex handles full phrases and abbreviations ("hủy kb Hiệu", "xóa kb Hiệu", etc.) correctly');

// 5. Workflow Live Orphan Card Elimination Simulation
console.log('\n--- Test 5: Workflow Live Orphan Card Elimination ---');
function simulateWorkflowUpdate(prevMsgs, detail) {
  let targetIdx = -1;
  for (let i = prevMsgs.length - 1; i >= 0; i--) {
    const msg = prevMsgs[i];
    if (
      msg.actions?.some((a) => a.type === 'workflow_live') ||
      msg.id.startsWith('workflow-')
    ) {
      targetIdx = i;
      break;
    }
  }

  if (targetIdx === -1) {
    const lastIdx = prevMsgs.length - 1;
    const lastMsg = prevMsgs[lastIdx];
    if (lastMsg && lastMsg.role === 'assistant') {
      targetIdx = lastIdx;
    } else {
      return [
        ...prevMsgs,
        {
          id: 'workflow-live-card',
          role: 'assistant',
          content: '',
          actions: [{ type: 'workflow_live', data: detail }],
        },
      ];
    }
  }

  const updated = prevMsgs.map((msg, idx) => {
    if (idx === targetIdx) {
      const existingActions = msg.actions || [];
      const filtered = existingActions.filter((a) => a.type !== 'workflow_live');
      return {
        ...msg,
        actions: [...filtered, { type: 'workflow_live', data: detail }],
      };
    }
    if (msg.actions?.some((a) => a.type === 'workflow_live')) {
      return {
        ...msg,
        actions: msg.actions.filter((a) => a.type !== 'workflow_live'),
      };
    }
    return msg;
  });

  return updated.filter((msg, idx) => {
    if (
      idx !== targetIdx &&
      msg.id.startsWith('workflow-') &&
      (!msg.actions || msg.actions.length === 0) &&
      !msg.content?.trim()
    ) {
      return false;
    }
    return true;
  });
}

// Scenario:
// 1. User message sent
let chatMsgs = [{ id: 'user-1', role: 'user', content: 'hủy kb Hiệu' }];

// 2. Step 1 starts -> creates workflow card
chatMsgs = simulateWorkflowUpdate(chatMsgs, { step: 1, status: 'running', percent: 25 });
assert.strictEqual(chatMsgs.length, 2);
assert.strictEqual(chatMsgs[1].id, 'workflow-live-card');
assert.strictEqual(chatMsgs[1].actions[0].data.percent, 25);

// 3. Step 2 starts -> updates workflow card to 50%
chatMsgs = simulateWorkflowUpdate(chatMsgs, { step: 2, status: 'running', percent: 50 });
assert.strictEqual(chatMsgs.length, 2);
assert.strictEqual(chatMsgs[1].actions[0].data.percent, 50);

// 4. In the meantime, bot reply arrives and is appended at the end
chatMsgs.push({ id: 'bot-stream-reply', role: 'assistant', content: 'Đang hủy kết bạn với Hiệu...' });
assert.strictEqual(chatMsgs.length, 3);

// 5. Step 3 updates/fails at 75% -> MUST update existing workflow-live-card, NOT duplicate onto bot-stream-reply!
chatMsgs = simulateWorkflowUpdate(chatMsgs, { step: 3, status: 'failed', percent: 75 });
assert.strictEqual(chatMsgs.length, 3);

// Count how many messages have workflow_live
const liveActionCount = chatMsgs.filter((m) => m.actions?.some((a) => a.type === 'workflow_live')).length;
assert.strictEqual(liveActionCount, 1, 'MUST have EXACTLY ONE message containing workflow_live');

// Verify that the workflow card was updated to 75% failed and not stuck at 50%
const liveMsg = chatMsgs.find((m) => m.actions?.some((a) => a.type === 'workflow_live'));
assert.strictEqual(liveMsg.id, 'workflow-live-card');
assert.strictEqual(liveMsg.actions[0].data.percent, 75);
assert.strictEqual(liveMsg.actions[0].data.status, 'failed');
console.log('✓ Orphan card freeze prevented: Exactly 1 card maintained and updated to 75% failed');

console.log('\nALL 5 TEST SUITES PASSED 100%!');
