import apiClient, { API_BASE } from '../apiClient';
import { QuantaDOMOperator } from '../quantaDOMOperator';
import { quantaUIDispatcher } from '../quantaUIDispatcher';
import { QuantaVisualPlayer, VisualStep } from '../quantaVisualPlayer';
import { ScreenId } from '../../types';

const VALID_SCREEN_IDS = new Set<ScreenId>([
  'dashboard',
  'upload',
  'generate',
  'review',
  'bank',
  'forum',
  'qgroup',
  'support',
  'study_groups',
  'admin_portal',
]);

export function isValidScreenId(raw?: string): raw is ScreenId {
  return Boolean(raw && VALID_SCREEN_IDS.has(raw as ScreenId));
}

export function resolveSafeScreenTarget(rawScreen?: string): ScreenId | undefined {
  const clean = String(rawScreen || '').trim();
  if (!clean) return undefined;
  if (clean === 'study_groups' || clean === 'student_groups') {
    return 'qgroup';
  }
  if (clean === 'profile.modal' || clean === 'profile') {
    dispatchWindowEvent('quanta:open-profile', { tab: 'profile' });
    return undefined;
  }
  if (clean === 'pricing.modal' || clean === 'pricing') {
    dispatchWindowEvent('quanta:open-pricing', {});
    dispatchWindowEvent('quizgen:open-pricing-modal', {});
    return undefined;
  }
  if (clean === 'billing.modal' || clean === 'billing') {
    dispatchWindowEvent('quanta:open-billing', {});
    return undefined;
  }
  if (clean === 'payment.qr' || clean === 'payment_qr.modal') {
    return undefined;
  }
  return isValidScreenId(clean) ? clean : undefined;
}

export interface StoredUserInfo {
  id: string;
  email: string;
  fullName: string;
  academicTitle: string;
  avatarUrl: string;
  department: string;
}

/**
 * Đọc thông tin giảng viên/người dùng hiện tại từ sessionStorage hoặc localStorage.
 */
export function getCurrentUserFromStorage(): StoredUserInfo {
  try {
    const raw =
      (typeof sessionStorage !== 'undefined' ? sessionStorage.getItem('quizgen_user') : null) ||
      (typeof localStorage !== 'undefined' ? localStorage.getItem('quizgen_user') : null);
    if (raw) {
      const u = JSON.parse(raw);
      return {
        id: String(u.id || '').trim(),
        email: String(u.email || '').trim().toLowerCase(),
        fullName: u.fullName || 'Giảng viên',
        academicTitle: u.academicTitle || 'TS.',
        avatarUrl: u.avatarUrl || '',
        department: u.department || 'Khoa Công nghệ Thông tin',
      };
    }
  } catch {}
  return {
    id: '',
    email: '',
    fullName: 'Giảng viên',
    academicTitle: 'TS.',
    avatarUrl: '',
    department: 'Khoa Công nghệ Thông tin',
  };
}

/**
 * Phát sự kiện CustomEvent trên window an toàn (hỗ trợ cả môi trường headless/SSR).
 */
export function dispatchWindowEvent(eventName: string, detail?: any): void {
  if (typeof window === 'undefined') return;
  window.dispatchEvent(new CustomEvent(eventName, detail !== undefined ? { detail } : undefined));
}

export function isRealAppShellMounted(): boolean {
  if (typeof document === 'undefined') return false;
  return Boolean(
    document.querySelector('[data-testid^="sidebar-"], [data-testid="topheader-particle-toggle-btn"], #root > *')
  );
}

/**
 * Chuyển màn hình trực tiếp qua QuantaUIDispatcher (Direct Surface Jump).
 */
export async function navigateToScreen(
  screen: ScreenId | string,
  onNavigate?: (s: ScreenId) => void
): Promise<boolean> {
  const raw = String(screen || '').trim();
  if (['profile.modal', 'profile', 'pricing.modal', 'pricing', 'billing.modal', 'billing'].includes(raw)) {
    resolveSafeScreenTarget(raw);
    return true;
  }
  const safeScreen = isValidScreenId(raw) ? raw : undefined;
  if (!safeScreen) return false;

  const current = quantaUIDispatcher.getSnapshot()?.global?.currentScreen;
  if (current === safeScreen) {
    return true;
  }
  dispatchWindowEvent('quanta:close-global-modals', { targetScreen: safeScreen });
  const ok = await quantaUIDispatcher.dispatch({
    type: 'NAVIGATE_SCREEN',
    payload: { screen: safeScreen },
  });
  if (!ok && onNavigate) {
    onNavigate(safeScreen);
    if (isRealAppShellMounted()) {
      await waitForScreenReady(safeScreen, 2000);
    }
    return true;
  }
  if (ok && isRealAppShellMounted()) {
    await waitForScreenReady(safeScreen, 2000);
  }
  return ok;
}

const SCREEN_READY_SELECTORS: Record<string, string> = {
  support: '[data-testid="support-main-screen"]',
  upload: '[data-testid="textbook-main-screen"]',
  forum: '[data-testid="forum-main-feed"]',
  qgroup: '[data-testid="qgroup-sidebar"]',
  review: '[data-testid="review-main-workspace"]',
  bank: '[data-testid="qbank-studio-header"]',
};

/**
 * Chờ container chính của màn hình đích mount vào DOM + thêm 1 macrotask cho React passive useEffect đăng ký listener.
 */
export async function waitForScreenReady(screen: string, timeoutMs = 3000): Promise<boolean> {
  if (typeof document === 'undefined') return true;
  const sel = SCREEN_READY_SELECTORS[String(screen || '').trim().toLowerCase()];
  if (!sel) {
    await new Promise((r) => setTimeout(r, 0));
    return true;
  }
  const el = await QuantaDOMOperator.waitForElement(sel, { timeoutMs });
  await new Promise((r) => setTimeout(r, 50));
  return Boolean(el);
}

export function normalizeVisualSteps(rawSteps: unknown): VisualStep[] {
  if (!Array.isArray(rawSteps)) return [];
  const out: VisualStep[] = [];
  for (const raw of rawSteps) {
    if (!raw || typeof raw !== 'object') continue;
    const s = raw as Record<string, any>;
    const kind = String(s.kind || '').trim();
    const action = String(s.action || '').trim().toLowerCase();
    const testId = s.testId || s.targetTestId || s.elementId;
    const selector = s.selector;
    const label = s.label ? String(s.label) : undefined;

    if (kind === 'navigate' || action === 'navigate') {
      const rawTarget = String(s.screen || s.targetScreen || '').trim();
      const target = rawTarget === 'study_groups' || rawTarget === 'student_groups' ? 'qgroup' : rawTarget;
      if (target === 'profile.modal' || target === 'profile') {
        out.push({
          kind: 'open_modal',
          triggerTestId: 'sidebar-profile-btn',
          modalTestId: 'profile-modal',
          label: label || 'Mở Hồ sơ cá nhân',
        });
      } else if (target === 'pricing.modal' || target === 'pricing') {
        out.push({
          kind: 'open_modal',
          triggerTestId: 'billing-open-pricing-btn',
          modalTestId: 'pricing-modal',
          label: label || 'Mở Bảng giá gói cước',
        });
      } else if (isValidScreenId(target)) {
        out.push({ kind: 'navigate', screen: target, label });
      }
      continue;
    }

    if (kind === 'open_modal' || action === 'open_modal') {
      out.push({
        kind: 'open_modal',
        triggerTestId: s.triggerTestId || testId,
        modalTestId: s.modalTestId,
        label,
      });
      continue;
    }

    if (kind === 'type' || action === 'type' || action === 'input') {
      out.push({
        kind: 'type',
        testId,
        selector,
        text: String(s.text ?? s.value ?? ''),
        mode: s.mode === 'append' ? 'append' : 'replace',
        label,
      });
      continue;
    }

    if (kind === 'fake_click' || action === 'fake_click' || action === 'submit_click') {
      out.push({
        kind: 'fake_click',
        testId,
        selector,
        closeTestId: s.closeTestId,
        label,
      });
      continue;
    }

    if (kind === 'sync_spotlight' || action === 'sync_spotlight') {
      out.push({
        kind: 'sync_spotlight',
        testId,
        itemSelector: s.itemSelector || selector,
        label,
        durationMs: typeof s.durationMs === 'number' ? s.durationMs : undefined,
      });
      continue;
    }

    if (kind === 'cursor' || action === 'click' || action === 'cursor') {
      const legacyModalMap: Record<string, string> = {
        'create-post-btn': 'forum-composer-title-input',
        'sidebar-profile-btn': 'profile-modal',
        'billing-open-pricing-btn': 'pricing-modal',
        'support-tab-create-ticket-btn': 'support-ticket-subject-input',
        'profile-tab-security-btn': 'profile-revoke-sessions-btn',
      };
      if (action === 'click' && typeof testId === 'string' && legacyModalMap[testId]) {
        out.push({
          kind: 'open_modal',
          triggerTestId: testId,
          modalTestId: s.modalTestId || legacyModalMap[testId],
          label,
        });
        continue;
      }
      const isSubmitBtn =
        typeof testId === 'string' &&
        (/-(?:save|submit|confirm|send|apply)(?:-btn)?$/i.test(testId) || testId === 'forum-post-submit');
      if (action === 'click' && (s.isSubmit || isSubmitBtn)) {
        out.push({
          kind: 'fake_click',
          testId,
          selector,
          closeTestId: s.closeTestId,
          label,
        });
      } else {
        out.push({
          kind: 'cursor',
          testId,
          selector,
          label,
          durationMs: typeof s.durationMs === 'number' ? s.durationMs : undefined,
        });
      }
    }
  }
  return out;
}

export async function playCommandWithReplay<T>(
  rawSteps: unknown,
  onExecute: () => Promise<T> | T,
  opts?: { skipVisual?: boolean; visualMode?: 'ghost' | 'draft' | 'legacy'; alreadyExecuted?: boolean; draftOnly?: boolean }
): Promise<T> {
  let result!: T;
  let executed = false;
  const runExec = async () => {
    if (executed) return;
    executed = true;
    result = await onExecute();
  };

  if (opts?.skipVisual || !QuantaDOMOperator.isVisualMode() || typeof document === 'undefined') {
    await runExec();
    return result;
  }

  const steps = normalizeVisualSteps(rawSteps);
  if (steps.length === 0) {
    await runExec();
    return result;
  }

  const resolvedMode: 'ghost' | 'draft' | 'legacy' =
    opts?.visualMode ||
    (opts?.draftOnly ? 'draft' : opts?.alreadyExecuted ? 'ghost' : 'legacy');

  let seqRes: { aborted: boolean } | void;
  let aborted = false;
  try {
    seqRes = await QuantaVisualPlayer.playVisualSequence(steps, runExec, { mode: resolvedMode });
    aborted = Boolean(seqRes && seqRes.aborted);
  } catch {
    await runExec();
  }
  if (aborted && !executed) {
    return { ok: false, status: 'cancelled', error: 'Thao tác đã bị hủy bởi người dùng.' } as unknown as T;
  }
  if (!executed) {
    await runExec();
  }
  return result;
}

/**
 * Tạo hiệu ứng Spotlight qua QuantaVisualPlayer khi Visual Mode bật; không làm fail lệnh nếu thiếu DOM.
 */
export async function spotlightIfVisible(
  testId?: string,
  label?: string,
  timeoutMs = 800,
  opts?: { skipVisual?: boolean }
): Promise<void> {
  if (opts?.skipVisual || !testId || !QuantaDOMOperator.isVisualMode() || typeof document === 'undefined') return;
  try {
    const escaped =
      typeof CSS !== 'undefined' && typeof CSS.escape === 'function'
        ? CSS.escape(testId)
        : testId.replace(/"/g, '\\"');
    const el = await QuantaDOMOperator.waitForElement(`[data-testid="${escaped}"]`, { timeoutMs });
    if (el) {
      await QuantaVisualPlayer.playVisualSequence(
        [{ kind: 'sync_spotlight', testId, label, durationMs: 750 }],
        () => {}
      );
    }
  } catch {
    // Non-blocking spotlight
  }
}

/**
 * Lấy danh sách hội thoại Q-Group hiện có (API ưu tiên, fallback localStorage).
 */
export async function fetchQGroupList(userEmail?: string): Promise<any[]> {
  let groups: any[] = [];
  const email = (userEmail || getCurrentUserFromStorage().email || '').trim().toLowerCase();
  try {
    const url = email
      ? `${API_BASE}/documents/qgroups?email=${encodeURIComponent(email)}`
      : `${API_BASE}/documents/qgroups`;
    const res = await apiClient.fetch(url, { headers: { 'X-Quanta-Silent': '1' } });
    if (res.ok) {
      const data = await res.json();
      if (Array.isArray(data)) groups = data;
    }
  } catch {}

  if (groups.length === 0 && typeof localStorage !== 'undefined') {
    try {
      const cached = localStorage.getItem('quizgen_qgroups');
      if (cached) groups = JSON.parse(cached) || [];
    } catch {}
  }
  return groups;
}

/**
 * Tìm đúng phòng chat / bạn bè Q-Group theo targetId, targetEmail hoặc targetName.
 */
export async function resolveQGroupTarget(
  targetId?: string,
  targetName?: string,
  targetEmail?: string
): Promise<any | null> {
  const user = getCurrentUserFromStorage();
  const groups = await fetchQGroupList(user.email);

  if (targetId) {
    const found = groups.find((g) => g.id === targetId || g.code === targetId);
    if (found) return found;
  }
  if (targetEmail) {
    const cleanEm = targetEmail.trim().toLowerCase();
    const found = groups.find(
      (g) =>
        (g.isDirect || g.type === 'direct') &&
        ((g.directPartnerEmail || '').toLowerCase() === cleanEm ||
          (g.ownerEmail || '').toLowerCase() === cleanEm ||
          (g.members || []).some((m: string) => String(m).toLowerCase() === cleanEm))
    );
    if (found) return found;
  }
  if (targetName) {
    let best: any = null;
    let bestScore = -1;
    for (const g of groups) {
      const label = g.directPartnerName || g.name || '';
      const m = QuantaDOMOperator.matchTokenSet(targetName, label);
      if (m.matched && m.score > bestScore) {
        bestScore = m.score;
        best = g;
      }
    }
    if (best) return best;
  }
  return null;
}

/**
 * Tìm bài viết Diễn đàn theo postId hoặc postTitle (API + fallback localStorage).
 */
export async function resolveForumPostTarget(postId?: string, postTitle?: string): Promise<any | null> {
  const cleanId = String(postId || '').trim();
  const cleanTitle = String(postTitle || '').trim();
  if (!cleanId && !cleanTitle) return null;

  let posts: any[] = [];
  try {
    const res = await apiClient.fetch(`${API_BASE}/documents/forum/posts`);
    if (res.ok) {
      const data = await res.json();
      if (Array.isArray(data)) posts = data;
    }
  } catch {}

  if (posts.length === 0 && typeof localStorage !== 'undefined') {
    try {
      const cached = localStorage.getItem('quizgen_academic_forum_posts_v3');
      if (cached) posts = JSON.parse(cached) || [];
    } catch {}
  }

  if (posts.length === 0) return null;
  posts.sort(
    (a, b) =>
      new Date(b.createdAt || b.timestamp || 0).getTime() -
      new Date(a.createdAt || a.timestamp || 0).getTime()
  );

  if (cleanId) {
    const byId = posts.find((p) => p.id === cleanId);
    if (byId) return byId;
  }
  if (cleanTitle) {
    const match = posts.find(
      (p) =>
        (p.title || '').toLowerCase().includes(cleanTitle.toLowerCase()) ||
        QuantaDOMOperator.matchTokenSet(cleanTitle, p.title || '').matched
    );
    if (match) return match;
  }
  return null;
}

/**
 * Tìm tài liệu/giáo trình theo ID hoặc tên từ API /documents/documents.
 */
export async function resolveDocumentTarget(
  documentId?: string,
  documentName?: string
): Promise<any | null> {
  const user = getCurrentUserFromStorage();
  const docs: any[] = [];
  try {
    const myUrl = `${API_BASE}/documents/documents?scope=my${user.id ? `&user_id=${encodeURIComponent(user.id)}` : ''}${user.email ? `&email=${encodeURIComponent(user.email)}` : ''}`;
    const [myRes, sharedRes] = await Promise.all([
      apiClient.fetch(myUrl).catch(() => null),
      apiClient.fetch(`${API_BASE}/documents/documents?scope=shared`).catch(() => null),
    ]);
    for (const r of [myRes, sharedRes]) {
      if (r && r.ok) {
        const data = await r.json().catch(() => null);
        const arr = Array.isArray(data) ? data : data?.documents;
        if (Array.isArray(arr)) docs.push(...arr);
      }
    }
  } catch {}

  if (documentId) {
    const byId = docs.find((d) => d.id === documentId);
    if (byId) return byId;
  }
  if (documentName) {
    const clean = documentName.replace(/\.(pdf|docx?|txt|pptx?)\b/gi, '').trim().toLowerCase();
    const byName = docs.find((d) => {
      const n = String(d.name || '').replace(/\.(pdf|docx?|txt|pptx?)\b/gi, '').trim().toLowerCase();
      return n.includes(clean) || QuantaDOMOperator.matchTokenSet(clean, n).matched;
    });
    if (byName) return byName;
  }
  return null;
}
