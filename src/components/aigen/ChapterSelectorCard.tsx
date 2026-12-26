import React from 'react';
import { BookOpen, Check, Library, Search, UploadCloud } from 'lucide-react';
import { normalizeVietnameseLegacyFont } from '../../utils/vietnameseFontUtils';
import { DocumentItem } from './aigenTypes';
import { MultiDocFocusShowcase } from './MultiDocFocusShowcase';

interface ChapterSelectorCardProps {
  selectedBook: string;
  selectedBooks: string[];
  focusedBookId?: string;
  onFocusBook?: (bookId: string) => void;
  onSwitchBookVersion?: (oldBookId: string, nextDoc: DocumentItem) => void;
  resolvedDocsById: Record<string, DocumentItem>;
  selectedDocument: DocumentItem | null;
  isLoadingDocuments: boolean;
  sharedDocuments: DocumentItem[];
  myDocuments: DocumentItem[];
  chaptersList: string[];
  filteredChapters: string[];
  selectedChapters: string[];
  chaptersGroupedByDocument?: Array<{ documentId: string; documentName: string; chapters: string[] }>;
  onRemoveBook?: (bookId: string) => void;
  chapterSearchQuery: string;
  onChapterSearchChange: (q: string) => void;
  onToggleChapter: (ch: string) => void;
  onToggleChaptersBatch?: (chapters: string[], selectAll: boolean) => void;
  onSelectAllChapters: (selectAll: boolean) => void;
  onOpenLibraryModal: (tab: 'my' | 'shared') => void;
  onNavigateUpload: () => void;
  onViewOriginalDocument?: (bookId?: string) => void;
}

export const ChapterSelectorCard: React.FC<ChapterSelectorCardProps> = ({
  selectedBook,
  selectedBooks,
  focusedBookId,
  onFocusBook,
  onSwitchBookVersion,
  resolvedDocsById,
  selectedDocument,
  isLoadingDocuments,
  sharedDocuments,
  myDocuments,
  chaptersList,
  filteredChapters,
  selectedChapters,
  chaptersGroupedByDocument,
  onRemoveBook,
  chapterSearchQuery,
  onChapterSearchChange,
  onToggleChapter,
  onToggleChaptersBatch,
  onSelectAllChapters,
  onOpenLibraryModal,
  onNavigateUpload,
  onViewOriginalDocument,
}) => (
  <div className="bg-white border border-slate-200 p-5 rounded-2xl space-y-4">
    <h2 className="text-xs font-bold text-slate-800 uppercase tracking-wider flex items-center gap-1.5">
      <BookOpen className="w-4 h-4 text-[#008689]" />
      1. Học liệu &amp; Chương
    </h2>

    {!selectedBook ? (
      <div className="p-7 rounded-2xl border-2 border-dashed border-teal-200 bg-teal-50/30 text-center space-y-3.5">
        <div className="w-14 h-14 rounded-2xl bg-teal-100/80 text-[#008689] flex items-center justify-center mx-auto">
          <BookOpen className="w-7 h-7" />
        </div>
        <div className="space-y-1">
          <h3 className="text-sm font-bold text-slate-900">Chưa chọn giáo trình để biên soạn đề</h3>
          <p className="text-xs text-slate-600 max-w-md mx-auto leading-relaxed">
            Chọn nhanh từ Thư viện giáo trình dùng chung ({sharedDocuments.length} môn) hoặc nạp giáo trình riêng của Thầy/Cô.
          </p>
        </div>
        <div className="flex items-center justify-center gap-3 pt-1 flex-wrap">
          <button
            data-testid="aigen-config-choose-library-btn"
            type="button"
            onClick={() => onOpenLibraryModal('shared')}
            className="h-8 px-4 rounded-xl bg-[#008689] hover:bg-[#006d70] text-white font-bold text-xs flex items-center gap-2 shadow-sm transition-colors cursor-pointer"
          >
            <Library className="w-4 h-4" />
            Chọn từ Thư viện ({sharedDocuments.length})
          </button>
          <button
            data-testid="aigen-config-upload-book-btn"
            type="button"
            onClick={onNavigateUpload}
            className="h-8 px-4 rounded-xl bg-white border border-slate-200 hover:bg-slate-50 text-slate-700 font-bold text-xs flex items-center gap-2 transition-colors cursor-pointer"
          >
            <UploadCloud className="w-4 h-4 text-[#008689]" />
            Nạp giáo trình cá nhân
          </button>
        </div>
      </div>
    ) : (
      <div className="space-y-4">
        {(() => {
          const effFocusId = focusedBookId || selectedBook || selectedBooks[0] || '';
          const allDocsList = [...Object.values(resolvedDocsById), ...myDocuments, ...sharedDocuments];
          const effFocusedDoc = allDocsList.find((d) => d.id === effFocusId) || selectedDocument;
          const focusedGroup = chaptersGroupedByDocument?.find((g) => g.documentId === effFocusId);
          return (
            <MultiDocFocusShowcase
              focusedBookId={effFocusId}
              focusedDocument={effFocusedDoc}
              selectedBooks={selectedBooks}
              allDocuments={allDocsList}
              myDocuments={myDocuments}
              sharedDocuments={sharedDocuments}
              isLoadingDocuments={isLoadingDocuments}
              focusedChaptersCount={focusedGroup?.chapters.length || chaptersList.length}
              totalChaptersCount={chaptersList.length}
              totalSelectedChaptersCount={selectedChapters.length}
              onFocusBook={(bId) => onFocusBook?.(bId)}
              onRemoveBook={onRemoveBook}
              onSwitchBookVersion={onSwitchBookVersion}
              onOpenLibraryModal={onOpenLibraryModal}
              onViewOriginalDocument={onViewOriginalDocument}
            />
          );
        })()}

        <div className="space-y-2">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-bold text-slate-700 uppercase tracking-wide">
              Chương mục áp dụng ({selectedChapters.length}/{chaptersList.length})
            </span>
            <button
              data-testid="aigen-config-toggle-all-chapters-btn"
              type="button"
              onClick={() => onSelectAllChapters(selectedChapters.length !== chaptersList.length)}
              className="h-8 px-2 text-xs font-semibold text-[#008689] hover:underline cursor-pointer"
            >
              {selectedChapters.length === chaptersList.length ? 'Bỏ chọn tất cả' : 'Chọn tất cả'}
            </button>
          </div>

          {chaptersList.length > 5 && (
            <div className="relative">
              <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" />
              <input
                data-testid="aigen-config-chapter-search-input"
                type="text"
                value={chapterSearchQuery}
                onChange={(e) => onChapterSearchChange(e.target.value)}
                placeholder="Lọc nhanh danh sách chương..."
                className="w-full h-8 pl-8 pr-3 bg-slate-50 border border-slate-200 rounded-xl text-xs outline-none focus:bg-white focus:border-[#008689]"
              />
            </div>
          )}

          {chaptersGroupedByDocument && chaptersGroupedByDocument.length > 1 ? (
            <div className="space-y-3 max-h-56 overflow-y-auto pr-1">
              {chaptersGroupedByDocument.map((group) => {
                const groupChapters = filteredChapters.filter((ch) => group.chapters.includes(ch));
                if (groupChapters.length === 0) return null;
                const groupAllSelected = groupChapters.every((ch) => selectedChapters.includes(ch));
                return (
                  <div key={group.documentId} className="space-y-1.5 rounded-xl border border-slate-200 bg-slate-50/50 p-2.5">
                    <div className="flex items-center justify-between pb-1 border-b border-slate-200">
                      <span className="text-xs font-bold text-slate-800 flex items-center gap-1.5 truncate max-w-[70%]">
                        <BookOpen className="w-3.5 h-3.5 text-[#008689] shrink-0" />
                        <span className="truncate">{group.documentName}</span>
                      </span>
                      <button
                        data-testid={`aigen-config-group-toggle-${group.documentId}-btn`}
                        type="button"
                        onClick={() => {
                          if (onToggleChaptersBatch) onToggleChaptersBatch(groupChapters, !groupAllSelected);
                          else groupChapters.forEach((ch) => {
                            if (groupAllSelected && selectedChapters.includes(ch)) onToggleChapter(ch);
                            if (!groupAllSelected && !selectedChapters.includes(ch)) onToggleChapter(ch);
                          });
                        }}
                        className="text-xs font-semibold text-[#008689] hover:underline cursor-pointer"
                      >
                        {groupAllSelected ? 'Bỏ chọn' : 'Chọn hết'}
                      </button>
                    </div>
                    <div className="space-y-1">
                      {groupChapters.map((ch, chIdx) => {
                        const isChecked = selectedChapters.includes(ch);
                        return (
                          <div
                            data-testid={`aigen-config-grouped-chapter-${group.documentId}-${chIdx}-btn`}
                            key={ch}
                            onClick={() => onToggleChapter(ch)}
                            className={`p-2 px-2.5 rounded-lg border cursor-pointer transition-colors flex items-center justify-between ${
                              isChecked
                                ? 'bg-teal-50/80 border-[#008689]/40 text-[#006d70] font-semibold'
                                : 'bg-white border-slate-200 text-slate-700 hover:bg-slate-50'
                            }`}
                          >
                            <span className="text-xs truncate pr-2" title={normalizeVietnameseLegacyFont(ch)}>
                              {normalizeVietnameseLegacyFont(ch)}
                            </span>
                            <div className={`w-4 h-4 rounded border flex items-center justify-center shrink-0 ${isChecked ? 'bg-[#008689] border-[#008689] text-white' : 'border-slate-300 bg-white'}`}>
                              {isChecked && <Check className="w-2.5 h-2.5 stroke-[3]" />}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                );
              })}
            </div>
          ) : (
            <div className="space-y-1.5 max-h-48 overflow-y-auto pr-1">
              {chaptersList.length === 0 && (
                <div className="p-4 rounded-xl border border-slate-200 bg-slate-50 text-xs text-slate-500 text-center">
                  Chưa có danh sách chương mục cho tài liệu này.
                </div>
              )}
              {filteredChapters.map((ch, chIdx) => {
                const isChecked = selectedChapters.includes(ch);
                return (
                  <div
                    data-testid={`aigen-config-chapter-item-${chIdx}-btn`}
                    key={ch}
                    onClick={() => onToggleChapter(ch)}
                    className={`p-2.5 px-3 rounded-xl border cursor-pointer transition-colors flex items-center justify-between ${
                      isChecked
                        ? 'bg-teal-50/80 border-[#008689]/40 text-[#006d70] font-semibold'
                        : 'bg-slate-50/70 border-slate-200 text-slate-700 hover:bg-white'
                    }`}
                  >
                    <span className="text-xs truncate pr-2" title={normalizeVietnameseLegacyFont(ch)}>
                      {normalizeVietnameseLegacyFont(ch)}
                    </span>
                    <div className={`w-4 h-4 rounded border flex items-center justify-center shrink-0 ${isChecked ? 'bg-[#008689] border-[#008689]' : 'border-slate-300 bg-white'}`}>
                      {isChecked && <Check className="w-3 h-3 text-white" />}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
    )}
  </div>
);
