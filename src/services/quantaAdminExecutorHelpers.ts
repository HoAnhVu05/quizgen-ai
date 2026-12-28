import apiClient, { API_BASE } from './apiClient';
import { QuantaDOMOperator } from './quantaDOMOperator';
import { quantaUIDispatcher } from './quantaUIDispatcher';

export interface WorkflowLiveStep {
  index: number;
  label: string;
  status: 'pending' | 'running' | 'done' | 'failed';
}

export interface AdminExecCallbacks {
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export function getCurrentAdminInfo(): { id: string; email: string; fullName: string } {
  try {
    const raw = sessionStorage.getItem('quizgen_user') || localStorage.getItem('quizgen_user');
    if (raw) {
      const u = JSON.parse(raw);
      return {
        id: u.id || 'usr-adm-quizgen',
        email: u.email || 'quizgen.ai.team@gmail.com',
        fullName: u.fullName || 'Quản trị viên',
      };
    }
  } catch {}
  return { id: 'usr-adm-quizgen', email: 'quizgen.ai.team@gmail.com', fullName: 'Quản trị viên' };
}

export function emitWorkflowProgress(workflowName: string, steps: WorkflowLiveStep[]): void {
  const running = steps.find((s) => s.status === 'running');
  const allDone = steps.length > 0 && steps.every((s) => s.status === 'done');
  const anyFailed = steps.some((s) => s.status === 'failed');
  const completedCount = steps.filter((s) => s.status === 'done').length;
  const status = allDone ? 'completed' : anyFailed ? 'failed' : 'running';

  window.dispatchEvent(
    new CustomEvent('quanta:admin-workflow-update', {
      detail: {
        workflowName,
        currentStepIndex: Math.min(steps.length, completedCount + 1),
        totalSteps: steps.length,
        stepDescription: running ? running.label : allDone ? 'Đã hoàn tất toàn bộ các bước!' : 'Đang xử lý...',
        status,
        steps: steps.map((s) => ({ ...s })),
      },
    })
  );
}

export const delay = (ms: number) => new Promise((r) => setTimeout(r, QuantaDOMOperator.isVisualMode() ? ms : 30));

export async function switchAdminTabAndWait(tab: string): Promise<void> {
  await quantaUIDispatcher.dispatch({ type: 'ADMIN_SET_TAB', payload: { tab } });
  await delay(280);
}

export async function resolveUser(identifier: string): Promise<any | null> {
  const clean = (identifier || '').trim().toLowerCase();
  if (!clean) return null;
  const res = await apiClient.fetch(`${API_BASE}/admin/users`);
  if (!res.ok) return null;
  const list: any[] = await res.json();
  return (
    list.find(
      (u) => String(u.id || '').toLowerCase() === clean || String(u.email || '').toLowerCase() === clean
    ) ||
    list.find(
      (u) =>
        String(u.email || '').toLowerCase().includes(clean) ||
        String(u.fullName || '').toLowerCase().includes(clean)
    ) ||
    null
  );
}

export async function findUserRowInUsersTab(email: string): Promise<HTMLElement | null> {
  const cleanEmail = email.trim().toLowerCase();
  let row = document.querySelector<HTMLElement>(`tr[data-user-email="${cleanEmail}"]`);
  if (row && QuantaDOMOperator.isVisible(row)) return row;

  const searchInput = await QuantaDOMOperator.waitForElement('[data-testid="admin-users-search-input"]', {
    timeoutMs: 2500,
    preferModal: false,
  });
  if (searchInput && (searchInput instanceof HTMLInputElement || searchInput instanceof HTMLTextAreaElement)) {
    await QuantaDOMOperator.humanType(searchInput, cleanEmail, { mode: 'replace' });
    await delay(250);
    row = document.querySelector<HTMLElement>(`tr[data-user-email="${cleanEmail}"]`);
    if (row && QuantaDOMOperator.isVisible(row)) return row;
  }
  return null;
}

export function mapDurationKey(days: number): '7d' | '30d' | '90d' | '365d' | 'permanent' {
  if (days === 0) return 'permanent';
  if (days <= 10) return '7d';
  if (days <= 45) return '30d';
  if (days <= 120) return '90d';
  return '365d';
}
