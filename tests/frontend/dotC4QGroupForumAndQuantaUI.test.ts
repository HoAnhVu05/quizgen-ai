import React from 'react';
import { readFileSync } from 'fs';
import { resolve } from 'path';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ThemeProvider } from '../../src/context/ThemeContext';
import { CopilotHeader } from '../../src/components/copilot/CopilotHeader';
import { CopilotMessageList } from '../../src/components/copilot/CopilotMessageList';
import { EmptyApprovedBankState } from '../../src/components/questionbank/EmptyApprovedBankState';
import { ChatHeader } from '../../src/components/qgroup/ChatHeader';
import { readChatFiles } from '../../src/components/copilot/copilotChatHelpers';
import type { QGroup } from '../../src/types';

function readSrc(relPath: string): string {
  return readFileSync(resolve(process.cwd(), relPath), 'utf8');
}

describe('Đợt C4 — Quanta Copilot UI, Multimodal, Unfriended DM & C3 Hotfixes', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('CopilotMessageList renders transparent Like/Dislike without focus-within sticky lock', () => {
    const src = readSrc('src/components/copilot/CopilotMessageList.tsx');
    const fbSrc = readSrc('src/components/copilot/CopilotFeedbackControls.tsx');
    expect(src).not.toContain('bg-emerald-500 text-white');
    expect(src).not.toContain('bg-rose-500 text-white');
    expect(src).not.toContain('focus-within:opacity-100');
    expect(fbSrc).toContain('e.currentTarget.blur()');
    expect(fbSrc).toContain('bg-transparent border-0');

    const html = renderToStaticMarkup(
      React.createElement(
        ThemeProvider,
        null,
        React.createElement(CopilotMessageList, {
          chatContainerRef: { current: null },
          messagesEndRef: { current: null },
          messages: [
            {
              id: 'bot-1',
              role: 'assistant',
              content: 'Xin chào',
              timestamp: '10:00',
              traceId: 'tr-1',
              userFeedback: 'up',
            } as any,
          ],
          isLoading: false,
          streamStatus: '',
          streamingBotMsgId: null,
          copiedId: null,
          feedbackVotes: { 'bot-1': 'up' },
          onCopy: () => {},
          onFeedback: () => {},
          onSelectSuggestion: () => {},
          onNavigate: () => {},
          onSubmitTicket: async () => true,
          onAutoGenerateExam: () => {},
          onPatchQuestion: async () => {},
          onImportExam: async () => {},
          onSelectDisambiguation: () => {},
          onMediaLoad: () => {},
        })
      )
    );
    expect(html).toContain('copilot-msg-thumbs-up-btn-bot-1');
    expect(html).toContain('text-slate-500');
    expect(html).toContain('fill-slate-300/70');
    expect(html).not.toContain('bg-emerald-500');
    expect(html).not.toContain('text-emerald-600');
  });

  it('CopilotMessageList renders image-only user message outside #008689 bubble', () => {
    const html = renderToStaticMarkup(
      React.createElement(
        ThemeProvider,
        null,
        React.createElement(CopilotMessageList, {
          chatContainerRef: { current: null },
          messagesEndRef: { current: null },
          messages: [
            {
              id: 'usr-img-1',
              role: 'user',
              content: '',
              timestamp: '10:01',
              attachments: [
                {
                  id: 'a1',
                  name: 'photo.png',
                  mimeType: 'image/png',
                  size: 1234,
                  url: '/api/v1/ai/chat/uploads/photo.png',
                },
              ],
            } as any,
          ],
          isLoading: false,
          streamStatus: '',
          streamingBotMsgId: null,
          copiedId: null,
          feedbackVotes: {},
          onCopy: () => {},
          onFeedback: () => {},
          onSelectSuggestion: () => {},
          onNavigate: () => {},
          onSubmitTicket: async () => true,
          onAutoGenerateExam: () => {},
          onPatchQuestion: async () => {},
          onImportExam: async () => {},
          onSelectDisambiguation: () => {},
          onMediaLoad: () => {},
        })
      )
    );
    expect(html).toContain('photo.png');
    expect(html).not.toContain('bg-[#008689] text-white');
  });

  it('CopilotHeader is streamlined to 4 direct buttons matching 50fb5f1 Lọc 1', () => {
    const html = renderToStaticMarkup(
      React.createElement(
        ThemeProvider,
        null,
        React.createElement(CopilotHeader, {
          screenLabel: 'Bảng điều khiển',
          showMemoryPanel: false,
          academicMemory: null,
          isDraggingFile: false,
          effectiveActiveQuestion: null,
          onToggleMemoryPanel: () => {},
          onResetMemory: () => {},
          onClearHistory: () => {},
          onClose: () => {},
          onDismissQuestion: () => {},
        })
      )
    );
    expect(html).toContain('data-testid="copilot-header-visual-mode-btn"');
    expect(html).toContain('data-testid="copilot-header-memory-btn"');
    expect(html).toContain('data-testid="copilot-header-clear-btn"');
    expect(html).toContain('data-testid="copilot-header-close-btn"');
    expect(html).not.toContain('copilot-header-minimize-btn');
    expect(html).not.toContain('copilot-header-options-btn');
    expect(html).not.toContain('copilot-header-options-menu');
    expect(html).not.toContain('copilot-header-wide-btn');
    const src = readSrc('src/components/copilot/CopilotHeader.tsx');
    expect(src).toContain('RotateCcw');
    expect(src).not.toContain('copilot-header-options-menu');
    expect(src).not.toContain('copilot-header-options-btn');
    expect(src).not.toContain('copilot-header-wide-btn');
  });

  it('readChatFiles accepts docx/xlsx/pptx/zip and produces base64 data URL for txt', async () => {
    const OrigFileReader = globalThis.FileReader;
    class MockFileReader {
      result: string | ArrayBuffer | null = null;
      onload: (() => void) | null = null;
      onerror: (() => void) | null = null;
      readAsText() {
        this.result = 'noi dung van ban';
        this.onload?.();
      }
      readAsDataURL(file: File) {
        this.result = `data:${file.type || 'application/octet-stream'};base64,QUJD`;
        this.onload?.();
      }
    }
    vi.stubGlobal('FileReader', MockFileReader);
    try {
      const files = [
        new File(['a'], 'de.docx', { type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' }),
        new File(['b'], 'bang.xlsx', { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' }),
        new File(['c'], 'slide.pptx', { type: 'application/vnd.openxmlformats-officedocument.presentationml.presentation' }),
        new File(['d'], 'bundle.zip', { type: 'application/zip' }),
        new File(['xin chao'], 'notes.txt', { type: 'text/plain' }),
      ];
      const atts = await readChatFiles(files, 0);
      expect(atts.map((a) => a.name)).toEqual(['de.docx', 'bang.xlsx', 'slide.pptx', 'bundle.zip', 'notes.txt']);
      expect(atts[4].textContent).toBe('noi dung van ban');
      expect(atts[4].data).toMatch(/^data:text\/plain;base64,/);
    } finally {
      vi.stubGlobal('FileReader', OrigFileReader);
    }
  });

  it('ChatHeader disables Huddle and hides online status when DM is unfriended', () => {
    const unfriendedDm: QGroup = {
      id: 'dm-1',
      code: 'DM-1',
      name: 'A & B',
      ownerEmail: 'a@uth.edu.vn',
      directPartnerEmail: 'b@uth.edu.vn',
      directPartnerName: 'B',
      isDirect: true,
      type: 'direct',
      isUnfriended: true,
      members: ['a@uth.edu.vn', 'b@uth.edu.vn'],
      pendingRequests: [],
      messages: [],
      joinPolicy: 'open',
      memberCount: 2,
      updatedAt: Date.now(),
    } as QGroup;

    const html = renderToStaticMarkup(
      React.createElement(ChatHeader, {
        activeGroup: unfriendedDm,
        activeInfo: {
          displayName: 'B',
          avatarInitials: 'B',
          partnerEmail: 'b@uth.edu.vn',
          displayRoleOrMembers: 'Đồng nghiệp',
        },
        myEmail: 'a@uth.edu.vn',
        isStarred: false,
        presenceEntry: { isOnline: true, lastActiveAt: new Date().toISOString(), hidden: false },
        onToggleStarred: () => {},
        onBackToMobileList: () => {},
        onOpenProfile: () => {},
        onOpenDetails: () => {},
        onOpenDirectAddMember: () => {},
        onOpenHuddle: () => {},
        onToggleMute: () => {},
        onTogglePinConversation: () => {},
        onOpenCanvas: () => {},
        onOpenSummarize: () => {},
        onOpenChannelSettings: () => {},
        onOpenTransferOwnership: () => {},
        onDeleteChat: () => {},
        onUnfriend: () => {},
        onDisbandGroup: () => {},
        onLeaveGroup: () => {},
        onShowToast: () => {},
      })
    );
    expect(html).not.toContain('Đang hoạt động');
    expect(html).toMatch(/data-testid="qgroup-header-huddle-btn"[^>]*disabled/);

    const qgSrc =
      readSrc('src/components/QGroupScreen.tsx') +
      '\n' +
      readSrc('src/components/qgroup/screen/QGroupChatPane.tsx') +
      '\n' +
      readSrc('src/components/qgroup/UnfriendedDmBanner.tsx');
    expect(qgSrc).toContain('data-testid="qgroup-dm-refriend-btn"');
    expect(qgSrc).toContain('data-testid="qgroup-dm-unfriended-banner"');
  });

  it('useAIGenerationJob distinguishes user_cancelled AbortError from real 5-minute timeout', () => {
    const src = readSrc('src/components/aigen/useAIGenerationJob.ts');
    expect(src).toContain('abortReasonRef');
    expect(src).toContain("abortReasonRef.current = 'user_cancelled'");
    expect(src).toContain("abortReasonRef.current = 'timeout'");
    expect(src).toContain("if (isCancelledAbort)");
    expect(src).toContain("err.name === 'AbortError' && abortReason === 'timeout'");
  });

  it('EmptyApprovedBankState renders centered CTA and QuestionBankScreen removes amber banner', () => {
    const html = renderToStaticMarkup(
      React.createElement(EmptyApprovedBankState, { onBackToReview: () => {} })
    );
    expect(html).toContain('data-testid="qbank-empty-approved-state"');
    expect(html).toContain('data-testid="qbank-empty-back-review-btn"');
    expect(html).toContain('Chưa có câu hỏi nào được duyệt vào đề');
    expect(html).not.toContain('locked_for_exam');
    expect(html).not.toContain('(approved)');

    const qbSrc = readSrc('src/components/QuestionBankScreen.tsx');
    expect(qbSrc).not.toContain('Chưa có câu hỏi nào đã được chốt duyệt để lập đề thi');
    expect(qbSrc).not.toContain('(locked_for_exam)');
    expect(qbSrc).toContain('totalApprovedPoolCount={effectivePool.length}');

    const pvSrc = readSrc('src/components/questionbank/PaperPreviewView.tsx');
    expect(pvSrc).toContain('totalApprovedPoolCount === 0');
    expect(pvSrc).toContain('<EmptyApprovedBankState');
  });
});
