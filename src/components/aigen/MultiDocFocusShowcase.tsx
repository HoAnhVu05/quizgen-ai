import React, { useEffect, useRef, useState } from 'react';
import { BookOpen, ChevronDown, Eye, GitBranch, Library, Loader2, X } from 'lucide-react';
import apiClient, { API_BASE } from '../../services/apiClient';
import { DocumentItem } from './aigenTypes';

export interface MultiDocVersionOption {
  id: string;
  name: string;
  versionNumber: number;
  totalPages: number;
  chaptersCount: number;
  isActiveVersion: boolean;
  isShared?: boolean;
  status: string;
  lineageId: string;
}

interface MultiDocFocusShowcaseProps {
  focusedBookId: string;
  focusedDocument: DocumentItem | null;
  selectedBooks: string[];
  allDocuments: DocumentItem[];
  myDocuments: DocumentItem[];
  sharedDocuments: DocumentItem[];
  isLoadingDocuments?: boolean;
  focusedChaptersCount: number;
  totalChaptersCount: number;
  totalSelectedChaptersCount: number;
  onFocusBook: (bookId: string) => void;
  onRemoveBook?: (bookId: string) => void;
  onSwitchBookVersion?: (oldBookId: string, nextDoc: DocumentItem) => void;
  onOpenLibraryModal: (tab: 'my' | 'shared') => void;
  onViewOriginalDocument?: (bookId?: string) => void;
}

export const MultiDocFocusShowcase: React.FC<MultiDocFocusShowcaseProps> = ({
  focusedBookId,
  focusedDocument,
  selectedBooks,
  allDocuments,
  myDocuments,
  sharedDocuments,
  isLoadingDocuments,
  focusedChaptersCount,
  totalChaptersCount,
  totalSelectedChaptersCount,
  onFocusBook,
  onRemoveBook,
  onSwitchBookVersion,
  onOpenLibraryModal,
  onViewOriginalDocument,
}) => {
  const [dropdownOpen, setDropdownOpen] = useState(false);
  const [loadingVersions, setLoadingVersions] = useState(false);
  const [versionsCache, setVersionsCache] = useState<Record<string, MultiDocVersionOption[]>>({});
  const menuRef = useRef<HTMLDivElement>(null);
  const isMountedRef = useRef(true);

  useEffect(() => {
    isMountedRef.current = true;
    return () => { isMountedRef.current = false; };
  }, []);

  useEffect(() => {
    setDropdownOpen(false);
  }, [focusedBookId]);

  useEffect(() => {
    if (!dropdownOpen) return;
    const onDocClick = (ev: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(ev.target as Node)) {
        setDropdownOpen(false);
      }
    };
    document.addEventListener('mousedown', onDocClick);
    return () => document.removeEventListener('mousedown', onDocClick);
  }, [dropdownOpen]);

  const lineageKey = focusedDocument?.lineageId || focusedBookId;
  const cachedVersions = lineageKey ? versionsCache[lineageKey] : undefined;
  const canSwitchVersion = Boolean(
    focusedDocument && ((focusedDocument.versionCount || 1) > 1 || (cachedVersions && cachedVersions.length > 1))
  );

  const handleToggleVersionMenu = () => {
    const nextOpen = !dropdownOpen;
    setDropdownOpen(nextOpen);
    if (!nextOpen || !focusedBookId || cachedVersions) return;
    setLoadingVersions(true);
    void apiClient
      .fetch(`${API_BASE}/documents/documents/${encodeURIComponent(focusedBookId)}/versions`)
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (!isMountedRef.current) return;
        const list = Array.isArray(data?.versions) ? data.versions : [];
        const readyOpts: MultiDocVersionOption[] = list
          .filter((v: any) => String(v?.status || '').toLowerCase() === 'ready')
          .map((v: any) => ({
            id: String(v.id),
            name: String(v.name || focusedDocument?.name || 'Giáo trình'),
            versionNumber: Number(v.versionNumber ?? 1),
            totalPages: Number(v.totalPages ?? 0),
            chaptersCount: Number(v.chaptersCount ?? 0),
            isActiveVersion: Boolean(v.isActiveVersion),
            isShared: Boolean(v.isShared),
            status: 'ready',
            lineageId: String(v.lineageId || lineageKey),
          }));
        setVersionsCache((prev) => ({ ...prev, [lineageKey]: readyOpts }));
      })
      .catch(() => {})
      .finally(() => {
        if (isMountedRef.current) setLoadingVersions(false);
      });
  };

  const isSharedDoc = Boolean(
    focusedDocument?.isShared ||
      (focusedDocument as any)?.is_shared === 1 ||
      sharedDocuments.some((d) => d.id === focusedBookId)
  );

  return (
    <div className="space-y-3">
      {/* Focused Textbook Showcase Card */}
      <div className="p-4 rounded-2xl bg-gradient-to-r from-teal-50/80 via-white to-cyan-50/30 border border-teal-200 shadow-sm flex flex-col md:flex-row md:items-center justify-between gap-3">
        <div className="flex items-start gap-3 min-w-0 flex-1">
          <div className="w-11 h-11 rounded-2xl bg-[#008689] text-white flex items-center justify-center shrink-0 shadow-sm">
            <BookOpen className="w-5 h-5" />
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <h3 className="text-sm font-extrabold text-slate-900 truncate">
                {focusedDocument?.name || (isLoadingDocuments ? 'Đang đồng bộ giáo trình...' : 'Đang nạp thông tin giáo trình...')}
              </h3>
              {focusedDocument && (
                <div className="relative" ref={menuRef}>
                  {canSwitchVersion && onSwitchBookVersion ? (
                    <button
                      type="button"
                      data-testid="aigen-config-version-dropdown-btn"
                      onClick={handleToggleVersionMenu}
                      title="Đổi phiên bản Đời sách ngay tại Bước 2"
                      className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-bold bg-teal-50 hover:bg-teal-100 text-[#008689] border border-teal-300 font-mono cursor-pointer transition-colors"
                    >
                      <GitBranch className="w-2.5 h-2.5" />
                      <span>v{focusedDocument.versionNumber || 1}</span>
                      <ChevronDown className="w-2.5 h-2.5" />
                    </button>
                  ) : (
                    <span className="px-1.5 py-0.5 rounded text-[10px] font-bold bg-teal-50 text-[#008689] border border-teal-200 font-mono">
                      v{focusedDocument.versionNumber || 1}
                    </span>
                  )}

                  {dropdownOpen && (
                    <div
                      role="menu"
                      className="absolute left-0 mt-1.5 w-64 rounded-xl bg-white border border-slate-200 shadow-xl py-1.5 z-30"
                    >
                      {loadingVersions ? (
                        <div className="px-3 py-2.5 flex items-center gap-2 text-[11px] text-slate-500">
                          <Loader2 className="w-3.5 h-3.5 animate-spin text-[#008689]" />
                          <span>Đang tải phiên bản...</span>
                        </div>
                      ) : (cachedVersions || []).length === 0 ? (
                        <div className="px-3 py-2 text-[11px] text-slate-400">Không có phiên bản nào khác.</div>
                      ) : (
                        (cachedVersions || []).map((ver) => {
                          const isCurrentVer = ver.id === focusedBookId;
                          return (
                            <button
                              key={ver.id}
                              type="button"
                              data-testid={`aigen-config-version-option-${ver.id}`}
                              onClick={() => {
                                setDropdownOpen(false);
                                if (!isCurrentVer && onSwitchBookVersion) {
                                  onSwitchBookVersion(focusedBookId, {
                                    id: ver.id,
                                    name: ver.name,
                                    status: 'ready',
                                    totalPages: ver.totalPages,
                                    chaptersCount: ver.chaptersCount,
                                    isShared: ver.isShared,
                                    lineageId: ver.lineageId,
                                    versionNumber: ver.versionNumber,
                                    versionCount: (cachedVersions || []).length,
                                    isActiveVersion: ver.isActiveVersion,
                                  });
                                }
                              }}
                              className={`w-full text-left px-3 py-2 hover:bg-slate-50 flex items-center justify-between gap-2 cursor-pointer ${
                                isCurrentVer ? 'bg-teal-50/70' : ''
                              }`}
                            >
                              <div className="min-w-0">
                                <div className="flex items-center gap-1.5">
                                  <span className="font-mono font-bold text-[11px] text-slate-900">
                                    v{ver.versionNumber}
                                  </span>
                                  {ver.isActiveVersion && (
                                    <span className="text-[9px] px-1 rounded bg-teal-100 text-[#008689] font-bold">
                                      Mặc định
                                    </span>
                                  )}
                                </div>
                                <p className="text-[10px] text-slate-500 truncate">
                                  {ver.totalPages} trang · {ver.chaptersCount} chương
                                </p>
                              </div>
                              {isCurrentVer && (
                                <span className="text-[10px] font-bold text-[#008689] shrink-0">Đang chọn</span>
                              )}
                            </button>
                          );
                        })
                      )}
                    </div>
                  )}
                </div>
              )}
              <span
                className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                  isSharedDoc
                    ? 'bg-emerald-100 text-emerald-800 border border-emerald-200'
                    : 'bg-amber-100 text-amber-800 border border-amber-200'
                }`}
              >
                {isSharedDoc ? 'Dùng chung' : 'Cá nhân'}
              </span>
            </div>
            <p className="text-xs text-slate-500 mt-1 flex items-center gap-2 flex-wrap">
              <span>{focusedDocument?.chaptersCount || focusedChaptersCount} chương mục</span>
              <span>•</span>
              <span>{focusedDocument?.totalPages || '?'} trang</span>
              <span>•</span>
              <span className="font-bold text-[#008689]">
                {selectedBooks.length > 1
                  ? `Đã chọn ${totalSelectedChaptersCount}/${totalChaptersCount} chương (tất cả sách)`
                  : `Đã chọn ${totalSelectedChaptersCount}/${totalChaptersCount} chương`}
              </span>
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2 shrink-0 self-end sm:self-center flex-wrap">
          {selectedBooks.length <= 1 && (
            <button
              data-testid="aigen-config-add-book-banner-btn"
              type="button"
              onClick={() =>
                onOpenLibraryModal(
                  myDocuments.some((d) => d.id === focusedBookId) ? 'my' : 'shared'
                )
              }
              className="px-3 py-1.5 rounded-xl bg-[#008689] hover:bg-[#006f72] text-white font-bold text-xs flex items-center gap-1.5 shadow-sm transition-colors cursor-pointer"
              title="Chọn thêm giáo trình khác để kết hợp sinh đề"
            >
              <Library className="w-3.5 h-3.5" />
              + Thêm giáo trình
            </button>
          )}
          <button
            data-testid="aigen-config-view-original-btn"
            type="button"
            onClick={() => {
              if (onViewOriginalDocument) {
                onViewOriginalDocument(focusedBookId);
              } else {
                onOpenLibraryModal(
                  myDocuments.some((d) => d.id === focusedBookId) ? 'my' : 'shared'
                );
              }
            }}
            className="px-3 py-1.5 rounded-xl bg-white border border-teal-200 hover:bg-teal-50 text-[#008689] font-bold text-xs flex items-center gap-1.5 shadow-sm transition-colors cursor-pointer"
            title="Xem trước tệp giáo trình học liệu gốc (PDF/Word)"
          >
            <Eye className="w-3.5 h-3.5 text-[#008689]" />
            Xem tập gốc
          </button>
        </div>
      </div>

      {/* Multi-Document Interactive Focus Chips */}
      {selectedBooks.length > 1 && (
        <div className="flex flex-wrap items-center gap-2 p-2.5 rounded-2xl bg-teal-50/60 border border-teal-200">
          <span className="text-xs font-bold text-teal-900 flex items-center gap-1.5">
            <Library className="w-3.5 h-3.5 text-[#008689]" />
            Đã liên kết {selectedBooks.length} tài liệu giáo trình:
          </span>
          <div className="flex flex-wrap items-center gap-1.5">
            {selectedBooks.map((bId) => {
              const doc = allDocuments.find((d) => d.id === bId);
              const isFocused = bId === focusedBookId;
              return (
                <button
                  key={bId}
                  type="button"
                  data-testid={`aigen-config-focus-book-${bId}-btn`}
                  data-doc-id={bId}
                  onClick={() => onFocusBook(bId)}
                  title="Bấm để hiển thị giáo trình này lên khung phía trên"
                  className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-xl text-xs font-semibold border transition-all cursor-pointer shadow-sm ${
                    isFocused
                      ? 'bg-teal-50 text-[#006d70] border-[#008689] ring-2 ring-[#008689]/20'
                      : 'bg-white text-teal-800 border-teal-200 hover:border-[#008689]/60'
                  }`}
                >
                  <span className="max-w-[160px] truncate">
                    {doc?.name || (isLoadingDocuments ? 'Đang tải...' : 'Giáo trình đã chọn')}
                  </span>
                  <span className="shrink-0 px-1 py-0.5 rounded bg-teal-100/80 text-[#008689] text-[10px] font-bold font-mono">
                    v{doc?.versionNumber || 1}
                  </span>
                  {onRemoveBook && selectedBooks.length > 1 && (
                    <span
                      role="button"
                      tabIndex={0}
                      data-testid={`aigen-config-remove-book-${bId}-btn`}
                      onClick={(e) => {
                        e.stopPropagation();
                        onRemoveBook(bId);
                      }}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' || e.key === ' ') {
                          e.preventDefault();
                          e.stopPropagation();
                          onRemoveBook(bId);
                        }
                      }}
                      className="text-slate-400 hover:text-rose-600 rounded cursor-pointer p-0.5"
                      title="Gỡ tài liệu này"
                    >
                      <X className="w-3 h-3" />
                    </span>
                  )}
                </button>
              );
            })}
            <button
              data-testid="aigen-config-add-more-book-btn"
              type="button"
              onClick={() => onOpenLibraryModal('shared')}
              className="px-2 py-1 text-xs font-bold text-[#008689] hover:bg-teal-100 rounded-lg transition-colors cursor-pointer"
            >
              + Chọn thêm tài liệu
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
