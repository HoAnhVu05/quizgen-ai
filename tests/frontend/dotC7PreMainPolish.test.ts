import fs from 'node:fs';
import path from 'node:path';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import {
  buildDrawioImageOverlayXml,
  clearDiagramSourceCacheForTests,
  loadDiagramSource,
  normalizeDataUrlForDrawioStyle,
  saveDiagramSource,
} from '../../src/utils/diagramStudioSource';

const ROOT = path.resolve(__dirname, '..', '..');

function readRepoFile(relPath: string): string {
  return fs.readFileSync(path.join(ROOT, relPath), 'utf8');
}

function readFileAndSubdir(mainRelPath: string, subdirRelPath: string): string {
  const parts = [readRepoFile(mainRelPath)];
  const dir = path.join(ROOT, subdirRelPath);
  if (fs.existsSync(dir)) {
    for (const entry of fs.readdirSync(dir).sort()) {
      if (entry.endsWith('.ts') || entry.endsWith('.tsx')) {
        parts.push(fs.readFileSync(path.join(dir, entry), 'utf8'));
      }
    }
  }
  return parts.join('\n');
}

describe('Dot C7 — Pre-main polish & Diagram Studio re-edit', () => {
  beforeEach(() => {
    clearDiagramSourceCacheForTests();
  });

  it('A1: qgroup.chatManage(start_huddle) falls back to quizgen:open-group when sidebar item is hidden', async () => {
    const dispatched: Array<{ type: string; detail: any }> = [];
    const origWindow = (globalThis as any).window;
    const origCustomEvent = (globalThis as any).CustomEvent;
    (globalThis as any).CustomEvent = class FakeCustomEvent {
      type: string;
      detail: any;
      constructor(type: string, init?: { detail?: any }) {
        this.type = type;
        this.detail = init?.detail;
      }
    };
    (globalThis as any).window = {
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: (ev: any) => {
        dispatched.push({ type: ev.type, detail: ev.detail });
        return true;
      },
    };

    try {
      const { registerQGroupCommands } = await import('../../src/services/quantaCommands/qgroupCommands');
      const handlers = new Map<string, (params?: any) => Promise<any>>();
      const register = (name: string, fn: (params?: any) => Promise<any>) => {
        handlers.set(name, fn);
      };
      const run = vi.fn(async (cmd: string, params: any = {}) => {
        if (cmd === 'ui.openView') return { ok: true };
        if (cmd === 'ui.interact' && params.actionType === 'select_item') {
          return { ok: false, error: 'ELEMENT_NOT_FOUND' };
        }
        if (cmd === 'ui.interact' && params.actionType === 'wait_for') return { ok: true };
        if (cmd === 'ui.interact' && params.actionType === 'click') return { ok: true };
        return { ok: true };
      });
      registerQGroupCommands(register as any, run as any);
      const handler = handlers.get('qgroup.chatManage')!;
      const res = await handler({ action: 'start_huddle', targetId: 'qg-mobile-1', targetName: 'Nhóm Mobile' });
      expect(res.ok).toBe(true);
      expect(res.status).toBe('huddle_started');
      expect(res.data?.openedViaEventFallback).toBe(true);
      expect(dispatched).toEqual([{ type: 'quizgen:open-group', detail: { groupId: 'qg-mobile-1' } }]);
    } finally {
      (globalThis as any).window = origWindow;
      (globalThis as any).CustomEvent = origCustomEvent;
    }
  });

  it('B: ExamStudioHeader + ExamMetadataPopover use responsive 2xl grid, unified duration input/select wrapper, inline metadata, and 3 clean studio buttons', () => {
    const headerSrc = readRepoFile('src/components/questionbank/ExamStudioHeader.tsx');
    const metaSrc = readRepoFile('src/components/questionbank/ExamMetadataPopover.tsx');
    expect(metaSrc).toContain('2xl:grid-cols-[1.1fr_1fr_1fr_1.15fr_1.35fr_1.45fr]');
    expect(metaSrc).toContain('data-testid="qbank-header-duration-input"');
    expect(metaSrc).toContain('data-testid="qbank-header-duration-select"');
    expect(metaSrc).toContain('w-[68px] shrink-0');
    expect(metaSrc).toContain('border-l border-slate-200');
    expect(metaSrc).not.toContain('qbank-metadata-popover-close-btn');
    expect(headerSrc).toContain('data-testid="qbank-header-saved-exams-btn"');
    expect(headerSrc).toContain('Kho Đề Đã Sinh');
    expect(headerSrc).toContain('data-testid="qbank-header-save-assign-menu-btn"');
    expect(headerSrc).toContain('Lưu / Giao lớp');
    expect(headerSrc).toContain('data-testid="qbank-header-export-menu-btn"');
    expect(headerSrc).toContain('Xuất bản &amp; In đề');
    expect(headerSrc).not.toContain('qbank-header-metadata-popover-btn');
  });

  it('C: Package C P0 fixes are wired cleanly across Review, Forum, Auth, Support, Admin, Student/SEB, Toast & App', () => {
    const review = readRepoFile('src/components/ReviewWorkspaceScreen.tsx');
    expect(review).not.toContain('(Amber)');

    const forum = readFileAndSubdir('src/components/ForumScreen.tsx', 'src/components/forum');
    expect(forum).toMatch(/catch\s*\(err\)\s*\{[\s\S]*?savePosts\(previousPosts\);[\s\S]*?onShowToast\('error'/);

    const login = readFileAndSubdir('src/components/LoginScreen.tsx', 'src/components/auth');
    expect(login).not.toContain('{!isLocked && errors.general && failedAttempts < 3 && (');
    expect(login).toContain('data-testid="login-locked-support-btn"');

    const reg = readFileAndSubdir('src/components/RegisterScreen.tsx', 'src/components/auth');
    expect(reg).not.toContain("[&_input:not([type='checkbox'])]:border-[var(--auth-input-border)]");

    const support = readFileAndSubdir('src/components/SupportCenterScreen.tsx', 'src/components/support');
    expect(support).not.toContain('alert(');
    expect(support).toContain('/support/faq/articles/${encodeURIComponent(artId)}/vote');
    expect(support).not.toContain('selectedArticle.helpful_count + 1})');

    const admin = readFileAndSubdir('src/components/AdminPortalScreen.tsx', 'src/components/admin/portal');
    expect(admin).not.toContain("useState('Admin@123456')");
    expect(admin).not.toContain('p-5 sm:p-6 space-y-5 sm:space-y-6 select-none');

    const secretAdmin = readFileAndSubdir('src/components/admin/AdminSecretCommandCenterScreen.tsx', 'src/components/admin/secret');
    expect(secretAdmin).toContain('fixed inset-0 z-[260]');

    const gateView = readRepoFile('src/components/admin/quanta/QuantaGateAndEvolutionView.tsx');
    expect(gateView).toContain("gate?.overallStatus || 'UNKNOWN'");
    expect(gateView).toContain('CHƯA CÓ DỮ LIỆU CỔNG PHÁT HÀNH');

    const payments = readFileAndSubdir('src/components/admin/AdminPaymentsTab.tsx', 'src/components/admin/payments');
    expect(payments).not.toContain('06020501360812');
    expect(payments).not.toContain('HO ANH VU');

    const seb = readRepoFile('src/components/student/SebExamRunnerModal.tsx');
    expect(seb).toContain('isEditable');
    expect(seb).toContain('Quay lại làm bài');
    expect(seb).toContain('Quay lại làm tiếp');
    expect(seb).toContain('Xác nhận nộp bài');

    const overview = readFileAndSubdir('src/components/student/StudentOverviewDashboard.tsx', 'src/components/student/overview');
    expect(overview).toContain('quanta:study-groups-sync');

    const portal = readRepoFile('src/components/student/StudentPortalScreen.tsx');
    expect(portal).toContain("currentScreen={activeTab === 'groups' ? 'qgroup' : activeTab}");

    const toast = readRepoFile('src/components/ToastContainer.tsx');
    // KT-4E: toast moved back to top-right below TopHeader on both desktop and mobile
    expect(toast).toContain('fixed top-[68px] right-3 sm:top-[76px] sm:right-4');
    expect(toast).not.toContain('fixed bottom-5 left-5');

    const app = readRepoFile('src/App.tsx');
    expect(app).not.toContain('window.confirm(`Bạn có chắc chắn muốn hủy kết bạn');
    expect(app).toContain('data-testid="public-profile-unfriend-confirm-modal"');
    // KT-4C ([SCRUM-321]): keep ErrorBoundary keyed only by currentScreen to avoid remount storms when switching adminTab/studentTab
    expect(app).not.toContain('ErrorBoundary key={`${currentScreen}-${studentTab}-${adminTab}`}');
    expect(app).toContain('ErrorBoundary key={currentScreen}');
  });

  it('Diagram Studio Re-Edit: normalizes data URI for Draw.io XML, persists XML/JME sources, and removes alerts', () => {
    expect(normalizeDataUrlForDrawioStyle('data:image/png;base64,iVBORw0KGgo=')).toBe('data:image/png,iVBORw0KGgo=');
    const xml = buildDrawioImageOverlayXml('data:image/png;base64,ABCDEF==', 500, 300);
    expect(xml).toContain('shape=image;');
    expect(xml).toContain('image=data:image/png,ABCDEF==');
    expect(xml).not.toContain('image=data:image/png;base64,');

    saveDiagramSource('/api/v1/documents/diagrams/d1.png?v=1', {
      tab: 'drawio',
      xml: '<mxGraphModel><root><mxCell id="0"/></root></mxGraphModel>',
    });
    const loadedDrawio = loadDiagramSource('/api/v1/documents/diagrams/d1.png?v=2');
    expect(loadedDrawio?.tab).toBe('drawio');
    expect(loadedDrawio?.xml).toContain('<mxGraphModel>');

    saveDiagramSource('/api/v1/documents/diagrams/mol1.png', {
      tab: 'molview',
      jme: '6 6 C 0.00 0.00 C 1.21 0.70',
    });
    const loadedChem = loadDiagramSource('/api/v1/documents/diagrams/mol1.png');
    expect(loadedChem?.tab).toBe('molview');
    expect(loadedChem?.jme).toContain('6 6 C');

    const studio = readRepoFile('src/components/DiagramStudioModal.tsx');
    expect(studio).not.toContain('alert(');
    expect(studio).toContain("format: 'xmlpng'");
    expect(studio).toContain("msg.event === 'chem_ready'");
    expect(studio).toContain('loadDiagramSource(existingUrl)');

    const chem = readRepoFile('public/chem-editor.html');
    expect(chem).not.toContain('alert(');
    expect(chem).toContain("msg.action === 'load'");
    expect(chem).toContain('jme: jmeStr');
  });
});
