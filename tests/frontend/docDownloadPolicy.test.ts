import React from 'react';
import { createRoot, Root } from 'react-dom/client';
import { act } from 'react-dom/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import apiClient from '../../src/services/apiClient';
import { DocumentPreviewModal } from '../../src/components/DocumentPreviewModal';
import { BookLineageVersionCard, BookVersionNode } from '../../src/components/textbook/BookLineageVersionCard';
import { MessageAttachmentList } from '../../src/components/qgroup/MessageAttachmentList';
import { SharedForumPostCard } from '../../src/components/qgroup/SharedForumPostCard';
import { ForumPostCard } from '../../src/components/forum/ForumPostCard';
import { downloadFileSafely } from '../../src/utils/fileDownloadHelper';
import { canDownloadSharedAttachment, canDownloadTextbookDoc, isLibraryDocumentUrl } from '../../src/utils/docDownloadPolicy';

vi.mock('../../src/services/apiClient', () => ({
  API_BASE: '/api/v1',
  resolveApiUrl: (u: string) => u,
  default: {
    fetch: vi.fn(async () => ({
      ok: true,
      status: 200,
      blob: async () => new Blob(['%PDF-1.4'], { type: 'application/pdf' }),
      arrayBuffer: async () => new ArrayBuffer(0),
      text: async () => '',
    })),
    getAccessToken: () => 'test-token',
  },
}));

const makeVersion = (overrides: Partial<BookVersionNode> = {}): BookVersionNode => ({
  id: 'doc-v1',
  userId: 'lec-owner',
  name: 'GiaoTrinh.pdf',
  size: '1.2 MB',
  totalPages: 40,
  chaptersCount: 5,
  status: 'ready',
  progress: 100,
  lineageId: 'lin-1',
  versionNumber: 1,
  isActiveVersion: true,
  isShared: true,
  sharingScope: 'public',
  isOwner: false,
  uploadedAt: '27/12/2026',
  ...overrides,
});

describe('KT-3C [SCRUM-297] Shared document download policy', () => {
  let container: HTMLDivElement;
  let root: Root;

  const origCreateObjectURL = Object.getOwnPropertyDescriptor(URL, 'createObjectURL');
  const origRevokeObjectURL = Object.getOwnPropertyDescriptor(URL, 'revokeObjectURL');

  beforeEach(() => {
    container = document.createElement('div');
    document.body.appendChild(container);
    root = createRoot(container);
    Object.defineProperty(URL, 'createObjectURL', { configurable: true, writable: true, value: vi.fn(() => 'blob:mock-url') });
    Object.defineProperty(URL, 'revokeObjectURL', { configurable: true, writable: true, value: vi.fn() });
    vi.mocked(apiClient.fetch).mockClear();
  });

  afterEach(() => {
    act(() => {
      root.unmount();
    });
    container.remove();
    if (origCreateObjectURL) Object.defineProperty(URL, 'createObjectURL', origCreateObjectURL);
    else delete (URL as any).createObjectURL;
    if (origRevokeObjectURL) Object.defineProperty(URL, 'revokeObjectURL', origRevokeObjectURL);
    else delete (URL as any).revokeObjectURL;
    vi.restoreAllMocks();
  });

  it('canDownloadTextbookDoc matches owner and staff roles accurately', () => {
    expect(canDownloadTextbookDoc({ isOwner: false }, { id: 'u2', role: 'lecturer' })).toBe(false);
    expect(canDownloadTextbookDoc({ isOwner: true }, { id: 'u2', role: 'lecturer' })).toBe(true);
    expect(canDownloadTextbookDoc({ isOwner: false }, { id: 'u2', role: 'admin' })).toBe(true);
    expect(canDownloadTextbookDoc({ isOwner: false }, { id: 'u2', role: 'super_admin' })).toBe(true);
    expect(canDownloadTextbookDoc({ isOwner: false }, { id: 'u2', role: 'head_of_department' })).toBe(true);
    expect(canDownloadTextbookDoc({ userId: 'u1__staff' }, { id: 'u1', role: 'lecturer' })).toBe(true);
    expect(canDownloadTextbookDoc({ userId: 'u1' }, { id: 'u2', role: 'lecturer' })).toBe(false);
  });

  it('DocumentPreviewModal quicklook .docx hides download & open-newtab when allowDownload={false} and keeps preview btn', () => {
    act(() => {
      root.render(
        React.createElement(DocumentPreviewModal, {
          isOpen: true,
          fileUrl: '/api/v1/documents/documents/doc-1/download?inline=true',
          fileName: 'BaiGiang.docx',
          fileType: 'docx',
          allowDownload: false,
          onClose: () => {},
          onDownload: () => {},
        })
      );
    });

    expect(container.querySelector('[data-testid="docpreview-quicklook-preview-btn"]')).not.toBeNull();
    expect(container.querySelector('[data-testid="docpreview-quicklook-download-btn"]')).toBeNull();
    expect(container.querySelector('[data-testid="docpreview-quicklook-open-newtab-link"]')).toBeNull();
    expect(container.textContent).toContain('Tệp được chia sẻ ở chế độ chỉ xem trực tuyến.');
  });

  it('DocumentPreviewModal office live, pdf, excel, and image hide download/open-newtab when allowDownload={false}', () => {
    const cases: Array<{ name: string; type: string; live?: boolean; forbidden: string[] }> = [
      {
        name: 'BaiGiang.docx',
        type: 'docx',
        live: true,
        forbidden: ['docpreview-office-download-btn', 'docpreview-office-open-newtab-link'],
      },
      {
        name: 'GiaoTrinh.pdf',
        type: 'pdf',
        live: true,
        forbidden: [
          'docpreview-pdf-download-btn',
          'docpreview-pdf-error-download-btn',
          'docpreview-pdf-open-newtab-link',
        ],
      },
      {
        name: 'BangDiem.xlsx',
        type: 'xlsx',
        forbidden: ['docpreview-excel-download-btn', 'docpreview-excel-error-download-btn'],
      },
      {
        name: 'SoDo.png',
        type: 'image',
        forbidden: ['docpreview-image-download-btn'],
      },
    ];

    for (const c of cases) {
      act(() => {
        root.render(
          React.createElement(DocumentPreviewModal, {
            isOpen: true,
            fileUrl: '/api/v1/documents/documents/doc-x/download?inline=true',
            fileName: c.name,
            fileType: c.type,
            initialOpenLive: Boolean(c.live),
            allowDownload: false,
            onClose: () => {},
            onDownload: () => {},
          })
        );
      });
      for (const tid of c.forbidden) {
        expect(container.querySelector(`[data-testid="${tid}"]`), `${c.name} should hide ${tid}`).toBeNull();
      }
    }
  });

  it('BookLineageVersionCard hides download button for non-owner non-staff and shows it for owner or staff', () => {
    const noop = () => {};
    act(() => {
      root.render(
        React.createElement(BookLineageVersionCard, {
          ver: makeVersion({ isOwner: false }),
          canSetDefault: false,
          busyId: null,
          onPreview: noop,
          onDownload: noop,
          onUse: noop,
          onSetDefault: noop,
        })
      );
    });
    expect(container.querySelector('[data-testid="textbook-lineage-download-btn-doc-v1"]')).toBeNull();

    act(() => {
      root.render(
        React.createElement(BookLineageVersionCard, {
          ver: makeVersion({ isOwner: true }),
          canSetDefault: false,
          busyId: null,
          onPreview: noop,
          onDownload: noop,
          onUse: noop,
          onSetDefault: noop,
        })
      );
    });
    expect(container.querySelector('[data-testid="textbook-lineage-download-btn-doc-v1"]')).not.toBeNull();

    act(() => {
      root.render(
        React.createElement(BookLineageVersionCard, {
          ver: makeVersion({ isOwner: false }),
          canSetDefault: true,
          busyId: null,
          onPreview: noop,
          onDownload: noop,
          onUse: noop,
          onSetDefault: noop,
        })
      );
    });
    expect(container.querySelector('[data-testid="textbook-lineage-download-btn-doc-v1"]')).not.toBeNull();
  });

  it('isLibraryDocumentUrl & canDownloadSharedAttachment classify library vs regular URLs', () => {
    expect(isLibraryDocumentUrl('/api/v1/documents/documents/doc-1/download?inline=true')).toBe(true);
    expect(isLibraryDocumentUrl('https://api.example.com/api/v1/documents/documents/doc-1/stream')).toBe(true);
    expect(isLibraryDocumentUrl('/api/v1/documents/qgroups/attachments/file.pdf')).toBe(false);
    expect(isLibraryDocumentUrl('blob:https://example.com/123')).toBe(false);
    expect(canDownloadSharedAttachment({ url: '/api/v1/documents/qgroups/attachments/file.pdf' }, { id: 'u2', role: 'lecturer' })).toBe(true);
    expect(canDownloadSharedAttachment({ url: '/api/v1/documents/documents/doc-1/download', ownerUserId: 'u1' }, { id: 'u2', role: 'lecturer' })).toBe(false);
    expect(canDownloadSharedAttachment({ url: '/api/v1/documents/documents/doc-1/download' }, { id: 'u2', role: 'lecturer' })).toBe(false);
    expect(canDownloadSharedAttachment({ url: '/api/v1/documents/documents/doc-1/download', ownerUserId: 'u1' }, { id: 'u1', role: 'lecturer' })).toBe(true);
    expect(canDownloadSharedAttachment({ url: '/api/v1/documents/documents/doc-1/download', ownerUserId: 'u1' }, { id: 'u2', role: 'head_of_department' })).toBe(true);
  });

  it('downloadFileSafely strips inline=true and stops cleanly on 403 without anchor fallback', async () => {
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
    const onToast = vi.fn();

    const ok = await downloadFileSafely(
      'GiaoTrinh.pdf',
      '/api/v1/documents/documents/doc-99/download?inline=true',
      onToast
    );
    expect(ok).toBe(true);
    const calledUrl = String(vi.mocked(apiClient.fetch).mock.calls[0]?.[0] || '');
    expect(calledUrl).toContain('download=true');
    expect(calledUrl).not.toContain('inline=');

    clickSpy.mockClear();
    onToast.mockClear();
    vi.mocked(apiClient.fetch).mockResolvedValueOnce({
      ok: false,
      status: 403,
      json: async () => ({ detail: 'Chi xem truc tuyen' }),
    } as any);

    const denied = await downloadFileSafely(
      'GiaoTrinh.pdf',
      '/api/v1/documents/documents/doc-99/download?inline=true',
      onToast
    );
    expect(denied).toBe(false);
    expect(clickSpy).not.toHaveBeenCalled();
    expect(onToast).toHaveBeenCalledWith('warning', 'Không có quyền tải tệp gốc', 'Chi xem truc tuyen');
  });

  it('MessageAttachmentList gates textbook download/preview by owner/staff while keeping regular file download', () => {
    const noop = () => {};
    const setPreviewFile = vi.fn();
    const tbMsg: any = {
      id: 'm-tb',
      senderEmail: 'owner@uth.edu.vn',
      attachments: [
        {
          id: 'tb-1',
          type: 'textbook',
          name: 'GT.pdf',
          size: '2 MB',
          fileUrl: '/api/v1/documents/documents/tb-1/download?inline=true',
          userId: 'u1',
        },
      ],
    };

    const renderWith = (msg: any, user: any) =>
      act(() => {
        root.render(
          React.createElement(MessageAttachmentList, {
            msg,
            currentUser: user,
            setPreviewMediaUrl: noop,
            setPreviewFile,
            onNavigate: noop,
            onShowToast: noop,
          })
        );
      });

    renderWith(tbMsg, { id: 'u2', role: 'lecturer' });
    expect(container.querySelector('[data-testid="qgroup-att-download-textbook-btn-tb-1"]')).toBeNull();
    act(() => {
      (container.querySelector('[data-testid="qgroup-att-view-textbook-btn-tb-1"]') as HTMLButtonElement).click();
    });
    expect(setPreviewFile).toHaveBeenLastCalledWith(expect.objectContaining({ allowDownload: false }));

    for (const user of [
      { id: 'u1', role: 'lecturer' },
      { id: 'u9', role: 'admin' },
      { id: 'u9', role: 'super_admin' },
      { id: 'u9', role: 'head_of_department' },
    ]) {
      renderWith(tbMsg, user);
      expect(container.querySelector('[data-testid="qgroup-att-download-textbook-btn-tb-1"]')).not.toBeNull();
      act(() => {
        (container.querySelector('[data-testid="qgroup-att-view-textbook-btn-tb-1"]') as HTMLButtonElement).click();
      });
      expect(setPreviewFile).toHaveBeenLastCalledWith(expect.objectContaining({ allowDownload: true }));
    }

    renderWith(
      {
        id: 'm-tb-legacy',
        attachments: [{ id: 'tb-legacy', type: 'textbook', name: 'Old.pdf', fileUrl: '/api/v1/documents/documents/old/download?inline=true' }],
      },
      { id: 'u2', role: 'lecturer' }
    );
    expect(container.querySelector('[data-testid="qgroup-att-download-textbook-btn-tb-legacy"]')).toBeNull();

    renderWith(
      {
        id: 'm-file',
        attachments: [{ id: 'f-1', type: 'file', name: 'Slide.pdf', size: '1 MB', fileUrl: '/api/v1/documents/qgroups/attachments/f1.pdf' }],
      },
      { id: 'u2', role: 'lecturer' }
    );
    expect(container.querySelector('[data-testid="qgroup-att-download-file-btn-f-1"]')).not.toBeNull();
  });

  it('ForumPostCard & SharedForumPostCard hide download for library docs (even if authorEmail matches) and keep regular files', () => {
    const noop = () => {};
    const makePost = (url: string, extra: any = {}): any => ({
      id: 'p-1',
      title: 'Bai chia se',
      content: 'Noi dung',
      authorName: 'GV A',
      authorEmail: 'u2@uth.edu.vn',
      createdAt: new Date().toISOString(),
      likesCount: 0,
      comments: [],
      attachmentFileName: 'TaiLieu.pdf',
      attachmentFileSize: '3 MB',
      attachmentUrl: url,
      ownerUserId: 'u1',
      ...extra,
    });
    const baseForumProps: any = {
      currentUser: { id: 'u2', email: 'u2@uth.edu.vn', role: 'lecturer' },
      isHighlighted: false,
      highlightedPostId: null,
      activeMenuId: null,
      setActiveMenuId: noop,
      isCommentsExpanded: false,
      onToggleComments: noop,
      replyDraft: '',
      onChangeReplyDraft: noop,
      onAddComment: noop,
      editingComment: null,
      setEditingComment: noop,
      onSaveEditComment: noop,
      onDeleteComment: noop,
      onToggleLike: noop,
      onStartEdit: noop,
      onDeletePost: noop,
      onOpenShareModal: noop,
      onCopyPostLink: noop,
      onDownloadFile: noop,
      onOpenLightbox: noop,
    };

    const libPost = makePost('/api/v1/documents/documents/doc-1/download');
    act(() => { root.render(React.createElement(ForumPostCard, { ...baseForumProps, post: libPost })); });
    expect(container.querySelector('[data-testid="forum-post-download-btn"]')).toBeNull();
    expect(container.textContent).toContain('Chỉ xem trực tuyến trên Thư viện');

    act(() => {
      root.render(
        React.createElement(SharedForumPostCard, {
          msg: { id: 'msg-sp1', sharedPost: libPost } as any,
          currentUser: baseForumProps.currentUser,
          setPreviewMediaUrl: noop,
          onNavigate: noop,
          onShowToast: noop,
        })
      );
    });
    expect(container.querySelector('[data-testid="qgroup-shared-post-download-btn-msg-sp1"]')).toBeNull();

    const regularPost = makePost('/api/v1/documents/qgroups/attachments/sample.pdf');
    act(() => { root.render(React.createElement(ForumPostCard, { ...baseForumProps, post: regularPost })); });
    expect(container.querySelector('[data-testid="forum-post-download-btn"]')).not.toBeNull();
    expect(container.textContent).toContain('Sẵn sàng tải về máy');

    act(() => {
      root.render(
        React.createElement(SharedForumPostCard, {
          msg: { id: 'msg-sp2', sharedPost: regularPost } as any,
          currentUser: baseForumProps.currentUser,
          setPreviewMediaUrl: noop,
          onNavigate: noop,
          onShowToast: noop,
        })
      );
    });
    expect(container.querySelector('[data-testid="qgroup-shared-post-download-btn-msg-sp2"]')).not.toBeNull();
  });
});
