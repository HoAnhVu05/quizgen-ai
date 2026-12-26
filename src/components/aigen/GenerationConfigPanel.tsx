import React from 'react';
import {
  BookOpen,
  Library,
  UploadCloud,
  Check,
  Search,
  Sparkles,
  Eye,
  Layers,
  X,
} from 'lucide-react';
import { BloomDistribution, DocumentItem } from './aigenTypes';
import { PromptGuidanceSection, PreflightStats } from './PromptGuidanceSection';
import { normalizeVietnameseLegacyFont } from '../../utils/vietnameseFontUtils';
import {
  ExamBlueprint,
  BloomRatioPct,
  DEFAULT_BLOOM_RATIO_PCT,
  computeAggregateBlueprintBloom,
  QUESTION_TYPES_CATALOG,
} from '../../types/examBlueprint';
import { getAnswerModeMeta, resolveSectionAnswerMode } from '../../utils/examPartitionUtils';

interface GenerationConfigPanelProps {
  selectedBook: string;
  selectedBooks?: string[];
  selectedDocument: DocumentItem | null;
  isLoadingDocuments?: boolean;
  sharedDocuments: DocumentItem[];
  myDocuments: DocumentItem[];
  chaptersList: string[];
  filteredChapters: string[];
  selectedChapters: string[];
  chaptersGroupedByDocument?: Array<{
    documentId: string;
    documentName: string;
    chapters: string[];
  }>;
  onRemoveBook?: (bookId: string) => void;
  chapterSearchQuery: string;
  onChapterSearchChange: (query: string) => void;
  onToggleChapter: (ch: string) => void;
  onToggleChaptersBatch?: (chapters: string[], selectAll: boolean) => void;
  onSelectAllChapters: (selectAll: boolean) => void;
  onOpenLibraryModal: (tab: 'my' | 'shared') => void;
  onNavigateUpload: () => void;
  onViewOriginalDocument?: () => void;
  bloomDistribution: BloomDistribution;
  onBloomDistributionChange: (dist: BloomDistribution) => void;
  totalQuestions: number;
  pedagogicalPrompt: string;
  onPedagogicalPromptChange: (val: string) => void;
  domain?: string;
  onDomainChange?: (dom: string) => void;
  preflightStats?: PreflightStats | null;
  isGenerating: boolean;
  onStartGenerate: () => void;
  blueprint?: ExamBlueprint;
  isCustomBlueprint?: boolean;
  defaultBloomRatio?: BloomRatioPct;
  onDefaultBloomRatioChange?: (ratio: BloomRatioPct) => void;
  onSelectBlueprintMode?: (useBlueprint: boolean) => void;
  onResetBlueprint?: () => void;
  onOpenBlueprintModal?: () => void;
  subscriptionInfo?: {
    plan_name?: string;
    plan_code?: string;
    tokens_remaining?: number;
    monthly_token_limit?: number;
  } | null;
}

export const GenerationConfigPanel: React.FC<GenerationConfigPanelProps> = ({
  selectedBook,
  selectedBooks = [],
  selectedDocument,
  isLoadingDocuments = false,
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
  bloomDistribution,
  onBloomDistributionChange,
  totalQuestions,
  pedagogicalPrompt,
  onPedagogicalPromptChange,
  domain = 'auto',
  onDomainChange,
  preflightStats,
  isGenerating,
  onStartGenerate,
  blueprint,
  isCustomBlueprint = false,
  defaultBloomRatio = DEFAULT_BLOOM_RATIO_PCT,
  onDefaultBloomRatioChange,
  onSelectBlueprintMode,
  onResetBlueprint,
  onOpenBlueprintModal,
}) => {
  const [blueprintBloomInputMode, setBlueprintBloomInputMode] = React.useState<'slider' | 'percent'>('slider');
  const [singleBloomInputMode, setSingleBloomInputMode] = React.useState<'slider' | 'percent'>('slider');
  const [singlePercentRatio, setSinglePercentRatio] = React.useState<BloomRatioPct>({
    nhanBiet: 40,
    thongHieu: 40,
    vanDung: 20,
    phanTich: 0,
  });
  const [singleTotalTarget, setSingleTotalTarget] = React.useState<number>(totalQuestions || 20);
  const [sliderCounts, setSliderCounts] = React.useState<{
    nhanBiet: number;
    thongHieu: number;
    vanDung: number;
    phanTich: number;
  }>({ nhanBiet: 0, thongHieu: 0, vanDung: 0, phanTich: 0 });

  const blueprintTotal = (blueprint?.sections || []).reduce((a, s) => a + (s.totalQuestions || 0), 0);
  const effectiveTotalQuestions = isCustomBlueprint && blueprintTotal > 0 ? blueprintTotal : totalQuestions;
  const aggregateBlueprintBloom = computeAggregateBlueprintBloom(
    blueprint?.sections || [],
    defaultBloomRatio
  );
  const activeBarCounts = isCustomBlueprint ? aggregateBlueprintBloom.counts : bloomDistribution;

  const skipNextSliderSyncRef = React.useRef(false);
  const prevBlueprintTotalRef = React.useRef(blueprintTotal);
  // Đồng bộ giá trị ban đầu của thanh kéo số câu theo tổng hợp Blueprint hiện tại
  React.useEffect(() => {
    const totalChanged = prevBlueprintTotalRef.current !== blueprintTotal;
    prevBlueprintTotalRef.current = blueprintTotal;
    if (skipNextSliderSyncRef.current && !totalChanged) {
      skipNextSliderSyncRef.current = false;
      return;
    }
    setSliderCounts({
      nhanBiet: aggregateBlueprintBloom.counts.nhanBiet,
      thongHieu: aggregateBlueprintBloom.counts.thongHieu,
      vanDung: aggregateBlueprintBloom.counts.vanDung,
      phanTich: aggregateBlueprintBloom.counts.phanTich,
    });
  }, [
    blueprintTotal,
    defaultBloomRatio.nhanBiet,
    defaultBloomRatio.thongHieu,
    defaultBloomRatio.vanDung,
    defaultBloomRatio.phanTich,
  ]);

  const skipNextBloomPctSyncRef = React.useRef(false);

  const applySinglePercentToCounts = (targetTotal: number, pcts: BloomRatioPct) => {
    const safeTotal = Math.max(1, Math.min(80, Number.isFinite(targetTotal) ? Math.round(targetTotal) : 20));
    setSingleTotalTarget(safeTotal);
    setSinglePercentRatio(pcts);
    const keys: (keyof BloomRatioPct)[] = ['nhanBiet', 'thongHieu', 'vanDung', 'phanTich'];
    const nonZeroKeys = keys.filter((k) => Math.max(0, Number(pcts[k] || 0)) > 0);
    const sumPct = nonZeroKeys.reduce((acc, k) => acc + Math.max(0, Number(pcts[k] || 0)), 0) || 100;
    const raw: Record<keyof BloomRatioPct, number> = {
      nhanBiet: (Math.max(0, Number(pcts.nhanBiet || 0)) / sumPct) * safeTotal,
      thongHieu: (Math.max(0, Number(pcts.thongHieu || 0)) / sumPct) * safeTotal,
      vanDung: (Math.max(0, Number(pcts.vanDung || 0)) / sumPct) * safeTotal,
      phanTich: (Math.max(0, Number(pcts.phanTich || 0)) / sumPct) * safeTotal,
    };
    const floored: Record<keyof BloomRatioPct, number> = {
      nhanBiet: pcts.nhanBiet > 0 ? Math.floor(raw.nhanBiet) : 0,
      thongHieu: pcts.thongHieu > 0 ? Math.floor(raw.thongHieu) : 0,
      vanDung: pcts.vanDung > 0 ? Math.floor(raw.vanDung) : 0,
      phanTich: pcts.phanTich > 0 ? Math.floor(raw.phanTich) : 0,
    };
    let rem = safeTotal - (floored.nhanBiet + floored.thongHieu + floored.vanDung + floored.phanTich);
    // Chỉ phân bổ phần dư vào các mức có tỷ lệ > 0% (không đẩy vào mức 0%)
    const poolKeys = nonZeroKeys.length > 0 ? nonZeroKeys : keys;
    const sorted = [...poolKeys].sort((a, b) => (raw[b] - floored[b]) - (raw[a] - floored[a]));
    for (let pass = 0; pass < safeTotal && rem > 0; pass++) {
      for (const k of sorted) {
        if (rem <= 0) break;
        floored[k] += 1;
        rem -= 1;
      }
    }
    skipNextBloomPctSyncRef.current = true;
    onBloomDistributionChange(floored);
  };

  React.useEffect(() => {
    if (skipNextBloomPctSyncRef.current) {
      skipNextBloomPctSyncRef.current = false;
      return;
    }
    if (totalQuestions > 0) {
      setSingleTotalTarget(totalQuestions);
      const nb = Math.round((bloomDistribution.nhanBiet / totalQuestions) * 100);
      const th = Math.round((bloomDistribution.thongHieu / totalQuestions) * 100);
      const vd = Math.round((bloomDistribution.vanDung / totalQuestions) * 100);
      const pt = Math.max(0, 100 - nb - th - vd);
      setSinglePercentRatio({ nhanBiet: nb, thongHieu: th, vanDung: vd, phanTich: pt });
    }
  }, [
    totalQuestions,
    bloomDistribution.nhanBiet,
    bloomDistribution.thongHieu,
    bloomDistribution.vanDung,
    bloomDistribution.phanTich,
  ]);

  const applyCountsToDefaultRatio = (nextCounts: {
    nhanBiet: number;
    thongHieu: number;
    vanDung: number;
    phanTich: number;
  }) => {
    skipNextSliderSyncRef.current = true;
    setSliderCounts(nextCounts);
    if (!onDefaultBloomRatioChange) return;
    const sum = nextCounts.nhanBiet + nextCounts.thongHieu + nextCounts.vanDung + nextCounts.phanTich;
    if (sum <= 0) return;
    const nb = Math.round((nextCounts.nhanBiet / sum) * 100);
    const th = Math.round((nextCounts.thongHieu / sum) * 100);
    const vd = Math.round((nextCounts.vanDung / sum) * 100);
    const pt = Math.max(0, 100 - nb - th - vd);
    onDefaultBloomRatioChange({ nhanBiet: nb, thongHieu: th, vanDung: vd, phanTich: pt });
  };
  return (
    <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
      {/* Left Form: Parameters (2 Cols) */}
      <div className="xl:col-span-2 space-y-5">
        {/* Card 1: Chọn giáo trình & chương (Modern Unified UX) */}
        <div className="bg-white border border-slate-200 p-5 rounded-2xl space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-xs font-bold text-slate-800 uppercase tracking-wider flex items-center gap-1.5">
              <BookOpen className="w-3.5 h-3.5 text-[#008689]" />
              1. Giáo trình &amp; Chương mục
            </h2>
          </div>

          {!selectedBook ? (
            <div className="p-7 rounded-2xl border-2 border-dashed border-teal-200 bg-gradient-to-br from-teal-50/40 via-white to-teal-50/20 text-center space-y-3.5">
              <div className="w-14 h-14 rounded-2xl bg-teal-100/80 text-[#008689] flex items-center justify-center mx-auto shadow-xs">
                <BookOpen className="w-7 h-7" />
              </div>
              <div className="space-y-1">
                <h3 className="text-sm font-bold text-slate-900">
                  Chưa chọn giáo trình để biên soạn đề
                </h3>
                <p className="text-xs text-slate-500 max-w-md mx-auto leading-relaxed">
                  Chọn nhanh từ Thư viện giáo trình dùng chung ({sharedDocuments.length} môn) hoặc
                  nạp giáo trình riêng của Thầy/Cô để AI bóc tách chương mục và ma trận câu hỏi.
                </p>
              </div>
              <div className="flex items-center justify-center gap-3 pt-1 flex-wrap">
                <button
                  data-testid="aigen-config-choose-library-btn"
                  type="button"
                  onClick={() => onOpenLibraryModal('shared')}
                  className="px-4 py-2.5 rounded-xl bg-[#008689] hover:bg-[#006f72] text-white font-bold text-xs flex items-center gap-2 shadow-xs transition-colors cursor-pointer"
                >
                  <Library className="w-4 h-4" />
                  Chọn từ Thư viện giáo trình ({sharedDocuments.length})
                </button>
                <button
                  data-testid="aigen-config-upload-book-btn"
                  type="button"
                  onClick={onNavigateUpload}
                  className="px-4 py-2.5 rounded-xl bg-white border border-slate-200 hover:bg-slate-50 text-slate-700 font-bold text-xs flex items-center gap-2 shadow-2xs transition-colors cursor-pointer"
                >
                  <UploadCloud className="w-4 h-4 text-[#008689]" />
                  Nạp giáo trình cá nhân
                </button>
              </div>
            </div>
          ) : (
            <div className="space-y-4">
              {/* Selected Textbook Showcase Banner */}
              <div className="p-4 rounded-2xl bg-gradient-to-r from-teal-50/80 via-white to-cyan-50/30 border border-teal-200 shadow-2xs flex flex-col md:flex-row md:items-center justify-between gap-3">
                <div className="flex items-start gap-3 min-w-0 flex-1">
                  <div className="w-11 h-11 rounded-2xl bg-[#008689] text-white flex items-center justify-center shrink-0 shadow-xs">
                    <BookOpen className="w-5 h-5" />
                  </div>
                  <div className="min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <h3 className="text-sm font-extrabold text-slate-900 truncate">
                        {selectedDocument?.name || (isLoadingDocuments ? 'Đang đồng bộ giáo trình...' : 'Đang nạp thông tin giáo trình...')}
                      </h3>
                      {selectedDocument && (
                        <span className="px-1.5 py-0.5 rounded text-[10px] font-bold bg-teal-50 text-[#008689] border border-teal-200 font-mono">
                          v{selectedDocument.versionNumber || 1}
                        </span>
                      )}
                      {(() => {
                        const isSharedDoc = Boolean(
                          (selectedDocument as any)?.isShared ||
                            (selectedDocument as any)?.is_shared === 1 ||
                            sharedDocuments.some((d) => d.id === selectedBook)
                        );
                        return (
                          <span
                            className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                              isSharedDoc
                                ? 'bg-emerald-100 text-emerald-800 border border-emerald-200'
                                : 'bg-amber-100 text-amber-800 border border-amber-200'
                            }`}
                          >
                            {isSharedDoc ? 'Dùng chung' : 'Cá nhân'}
                          </span>
                        );
                      })()}
                    </div>
                    <p className="text-xs text-slate-500 mt-1 flex items-center gap-2 flex-wrap">
                      <span>{chaptersList.length} chương mục</span>
                      <span>•</span>
                      <span>{selectedDocument?.totalPages || '?'} trang</span>
                      <span>•</span>
                      <span className="font-bold text-[#008689]">
                        Đã chọn {selectedChapters.length}/{chaptersList.length} chương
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
                          myDocuments.some((d) => d.id === selectedBook) ? 'my' : 'shared'
                        )
                      }
                      className="px-3 py-1.5 rounded-xl bg-[#008689] hover:bg-[#006f72] text-white font-bold text-xs flex items-center gap-1.5 shadow-2xs transition-colors cursor-pointer"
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
                        onViewOriginalDocument();
                      } else {
                        onOpenLibraryModal(
                          myDocuments.some((d) => d.id === selectedBook) ? 'my' : 'shared'
                        );
                      }
                    }}
                    className="px-3 py-1.5 rounded-xl bg-white border border-teal-200 hover:bg-teal-50 text-[#008689] font-bold text-xs flex items-center gap-1.5 shadow-2xs transition-colors cursor-pointer"
                    title="Xem trước tệp giáo trình học liệu gốc (PDF/Word)"
                  >
                    <Eye className="w-3.5 h-3.5 text-[#008689]" />
                    Xem tập gốc
                  </button>
                </div>
              </div>

              {/* [SCRUM-145] Multi-Document Connected Strip */}
              {selectedBooks && selectedBooks.length > 1 && (
                <div className="flex flex-wrap items-center gap-2 p-2.5 rounded-2xl bg-teal-50/60 border border-teal-200">
                  <span className="text-xs font-bold text-teal-900 flex items-center gap-1.5">
                    <Library className="w-3.5 h-3.5 text-[#008689]" />
                    Đã liên kết {selectedBooks.length} tài liệu giáo trình:
                  </span>
                  <div className="flex flex-wrap items-center gap-1.5">
                    {selectedBooks.map((bId) => {
                      const doc = [...sharedDocuments, ...myDocuments].find((d) => d.id === bId);
                      return (
                        <span
                          key={bId}
                          data-doc-id={bId}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-xl text-xs font-semibold bg-white border border-teal-200 text-teal-800 shadow-2xs"
                        >
                          <span className="max-w-[180px] truncate">{doc?.name || (isLoadingDocuments ? 'Đang tải...' : 'Giáo trình đã chọn')}</span>
                          {onRemoveBook && selectedBooks.length > 1 && (
                            <button
                              data-testid={`aigen-config-remove-book-${bId}-btn`}
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                onRemoveBook(bId);
                              }}
                              className="text-slate-400 hover:text-rose-600 rounded cursor-pointer p-0.5"
                              title="Gỡ tài liệu này"
                            >
                              <X className="w-3 h-3" />
                            </button>
                          )}
                        </span>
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

              {/* Chapter Selection Controls */}
              <div className="space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-bold text-slate-700 uppercase tracking-wide">
                      Chương mục áp dụng ({selectedChapters.length}/{chaptersList.length})
                    </span>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      data-testid="aigen-config-toggle-all-chapters-btn"
                      type="button"
                      onClick={() => {
                        const allSelected = selectedChapters.length === chaptersList.length;
                        onSelectAllChapters(!allSelected);
                      }}
                      className="text-xs font-semibold text-[#008689] hover:underline cursor-pointer"
                    >
                      {selectedChapters.length === chaptersList.length
                        ? 'Bỏ chọn tất cả'
                        : 'Chọn tất cả'}
                    </button>
                  </div>
                </div>

                {chaptersList.length > 5 && (
                  <div className="relative">
                    <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
                    <input
                      data-testid="aigen-config-chapter-search-input"
                      type="text"
                      value={chapterSearchQuery}
                      onChange={(e) => onChapterSearchChange(e.target.value)}
                      placeholder="Lọc nhanh danh sách chương..."
                      className="w-full pl-8 pr-3 py-1.5 bg-slate-50 border border-slate-200 rounded-lg text-xs outline-none focus:bg-white focus:border-[#008689]"
                    />
                  </div>
                )}

                {/* [SCRUM-145] Chapters List: Hỗ trợ phân nhóm theo từng tài liệu khi chọn nhiều sách */}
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
                                if (onToggleChaptersBatch) {
                                  onToggleChaptersBatch(groupChapters, !groupAllSelected);
                                } else {
                                  groupChapters.forEach((ch) => {
                                    if (groupAllSelected && selectedChapters.includes(ch)) onToggleChapter(ch);
                                    if (!groupAllSelected && !selectedChapters.includes(ch)) onToggleChapter(ch);
                                  });
                                }
                              }}
                              className="text-[11px] font-semibold text-[#008689] hover:underline cursor-pointer"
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
                                  className={`p-2 px-2.5 rounded-lg border cursor-pointer transition-all flex items-center justify-between ${
                                    isChecked
                                      ? 'bg-[#e0f7fa]/60 border-[#008689]/40 text-[#006d70] font-semibold shadow-2xs'
                                      : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-50'
                                  }`}
                                >
                                  <span className="text-xs truncate pr-2" title={normalizeVietnameseLegacyFont(ch)}>
                                    {normalizeVietnameseLegacyFont(ch)}
                                  </span>
                                  <div
                                    className={`w-3.5 h-3.5 rounded border flex items-center justify-center shrink-0 ${
                                      isChecked ? 'bg-[#008689] border-[#008689] text-white' : 'border-slate-300 bg-white'
                                    }`}
                                  >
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
                      <div className="p-4 rounded-xl border border-slate-200 bg-slate-50 text-xs text-slate-400 text-center">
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
                          className={`p-2.5 px-3 rounded-xl border cursor-pointer transition-all flex items-center justify-between ${
                            isChecked
                              ? 'bg-[#e0f7fa]/60 border-[#008689]/40 text-[#006d70] font-semibold shadow-2xs'
                              : 'bg-slate-50/70 border-slate-200 text-slate-600 hover:bg-white'
                          }`}
                        >
                          <span className="text-xs truncate pr-2" title={normalizeVietnameseLegacyFont(ch)}>
                            {normalizeVietnameseLegacyFont(ch)}
                          </span>
                          <div
                            className={`w-4 h-4 rounded border flex items-center justify-center shrink-0 ${
                              isChecked
                                ? 'bg-[#008689] border-[#008689]'
                                : 'border-slate-300 bg-white'
                            }`}
                          >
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

        {/* Card 2: Chế độ cấu trúc đề & Thang đo Bloom (Gộp thông minh, không xung đột) */}
        <div className="bg-white border border-slate-200 p-5 rounded-2xl space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-xs font-bold text-slate-800 uppercase tracking-wider">
              2. Cấu trúc Đề thi &amp; Phân bổ Bloom
            </h2>
            <span className="text-xs font-mono font-bold text-[#008689]">
              Tổng: {effectiveTotalQuestions} câu
            </span>
          </div>

          {/* 2-Mode Switcher */}
          {onOpenBlueprintModal && (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 p-1.5 rounded-xl bg-slate-100 border border-slate-200">
              <button
                data-testid="aigen-config-mode-bloom-btn"
                type="button"
                onClick={() => {
                  if (onSelectBlueprintMode) onSelectBlueprintMode(false);
                  else if (onResetBlueprint) onResetBlueprint();
                }}
                className={`px-3 py-2 rounded-lg text-xs font-bold transition-all text-left cursor-pointer ${
                  !isCustomBlueprint
                    ? 'bg-white text-[#008689] shadow-xs border border-teal-200'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                <div>Trắc nghiệm đơn (Ma trận Bloom)</div>
                <div className="text-[10px] font-normal text-slate-500 mt-0.5">
                  100% câu 4 lựa chọn A, B, C, D theo số lượng Bloom
                </div>
              </button>

              <button
                data-testid="aigen-config-mode-blueprint-btn"
                type="button"
                onClick={() => {
                  if (onSelectBlueprintMode) onSelectBlueprintMode(true);
                  else onOpenBlueprintModal();
                }}
                className={`px-3 py-2 rounded-lg text-xs font-bold transition-all text-left cursor-pointer ${
                  isCustomBlueprint
                    ? 'bg-white text-purple-700 shadow-xs border border-purple-200'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                <div className="flex items-center gap-1.5">
                  <Layers className="w-3.5 h-3.5 text-purple-600" />
                  <span>Đề Đa phần (Blueprint 7 dạng)</span>
                </div>
                <div className="text-[10px] font-normal text-slate-500 mt-0.5">
                  Phối hợp Đúng/Sai 2025, Cloze, Trả lời ngắn, Tự luận + Bloom
                </div>
              </button>
            </div>
          )}

          {!isCustomBlueprint ? (
            <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 space-y-3">
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <span className="text-xs font-bold text-slate-800">
                  Phân bổ mức độ nhận thức Bloom:
                </span>
                <div className="flex items-center gap-2">
                  <button
                    data-testid="aigen-config-single-bloom-mode-btn"
                    type="button"
                    onClick={() =>
                      setSingleBloomInputMode((prev) => (prev === 'slider' ? 'percent' : 'slider'))
                    }
                    className="px-2.5 py-1 rounded-lg bg-white border border-slate-200 hover:border-[#008689] text-[11px] font-bold text-[#008689] transition-colors cursor-pointer shadow-2xs"
                  >
                    {singleBloomInputMode === 'slider' ? 'Chuyển nhập %' : 'Chuyển thanh kéo (Số câu)'}
                  </button>
                  <button
                    data-testid="aigen-config-single-bloom-preset-btn"
                    type="button"
                    onClick={() =>
                      applySinglePercentToCounts(singleTotalTarget || 20, {
                        nhanBiet: 30,
                        thongHieu: 40,
                        vanDung: 20,
                        phanTich: 10,
                      })
                    }
                    className="text-[11px] font-bold text-slate-600 hover:text-[#008689] hover:underline cursor-pointer"
                  >
                    Chuẩn 30/40/20/10
                  </button>
                </div>
              </div>

              {singleBloomInputMode === 'slider' ? (
                <div className="bg-white border border-slate-200/90 rounded-xl p-3">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-4 gap-y-2.5">
                    {[
                      { key: 'nhanBiet' as const, label: 'Mức 1: Nhận biết', accent: 'accent-sky-500', badge: 'bg-sky-50 text-sky-700 border-sky-200' },
                      { key: 'thongHieu' as const, label: 'Mức 2: Thông hiểu', accent: 'accent-teal-600', badge: 'bg-teal-50 text-[#008689] border-teal-200' },
                      { key: 'vanDung' as const, label: 'Mức 3: Vận dụng', accent: 'accent-amber-500', badge: 'bg-amber-50 text-amber-700 border-amber-200' },
                      { key: 'phanTich' as const, label: 'Mức 4: Phân tích', accent: 'accent-indigo-600', badge: 'bg-indigo-50 text-indigo-700 border-indigo-200' },
                    ].map(({ key, label, accent, badge }) => {
                      const pct = totalQuestions > 0 ? Math.round((bloomDistribution[key] / totalQuestions) * 100) : 0;
                      return (
                        <div key={key} className="space-y-1">
                          <div className="flex justify-between items-center text-[11px]">
                            <span className="font-semibold text-slate-700">{label}</span>
                            <span className={`font-mono font-bold px-2 py-0.2 rounded-md border ${badge}`}>
                              {bloomDistribution[key]} câu ({pct}%)
                            </span>
                          </div>
                          <input
                            data-testid={`aigen-config-bloom-${key.toLowerCase()}-slider`}
                            type="range"
                            min="0"
                            max="20"
                            value={bloomDistribution[key]}
                            onChange={(e) =>
                              onBloomDistributionChange({
                                ...bloomDistribution,
                                [key]: parseInt(e.target.value) || 0,
                              })
                            }
                            className={`w-full h-1.5 bg-slate-200 rounded-lg appearance-none cursor-pointer ${accent}`}
                          />
                        </div>
                      );
                    })}
                  </div>
                </div>
              ) : (
                <div className="space-y-2">
                  <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
                    <div className="bg-white border border-teal-200 rounded-xl p-2">
                      <label className="block text-[10px] font-bold text-[#008689] mb-1">Tổng số câu</label>
                      <input
                        data-testid="aigen-config-single-bloom-total-input"
                        type="number"
                        min={1}
                        max={80}
                        value={singleTotalTarget}
                        onChange={(e) =>
                          applySinglePercentToCounts(
                            Math.max(1, Math.min(80, Number(e.target.value) || 1)),
                            singlePercentRatio
                          )
                        }
                        className="w-full px-2 py-1 rounded-lg border border-teal-300 text-xs font-mono font-bold text-slate-900 focus:outline-none focus:border-[#008689]"
                      />
                    </div>
                    {[
                      { k: 'nhanBiet' as const, label: 'Nhận biết (%)' },
                      { k: 'thongHieu' as const, label: 'Thông hiểu (%)' },
                      { k: 'vanDung' as const, label: 'Vận dụng (%)' },
                      { k: 'phanTich' as const, label: 'Phân tích (%)' },
                    ].map(({ k, label }) => (
                      <div key={k} className="bg-white border border-slate-200 rounded-xl p-2">
                        <label className="block text-[10px] font-semibold text-slate-500 mb-1">{label}</label>
                        <input
                          data-testid={`aigen-config-single-bloom-pct-${k.toLowerCase()}-input`}
                          type="number"
                          min={0}
                          max={100}
                          step={5}
                          value={singlePercentRatio[k]}
                          onChange={(e) =>
                            applySinglePercentToCounts(singleTotalTarget, {
                              ...singlePercentRatio,
                              [k]: Math.max(0, Math.min(100, Number(e.target.value) || 0)),
                            })
                          }
                          className="w-full px-2 py-1 rounded-lg border border-slate-300 text-xs font-mono font-bold text-slate-900 focus:outline-none focus:border-[#008689]"
                        />
                      </div>
                    ))}
                  </div>
                  <div className="text-[11px] text-slate-600 flex items-center justify-between gap-2 flex-wrap">
                    <span>Quy đổi số câu thực tế ({totalQuestions} câu):</span>
                    <span className="font-mono font-bold text-[#008689]">
                      NB {bloomDistribution.nhanBiet} · TH {bloomDistribution.thongHieu} · VD {bloomDistribution.vanDung} · PT {bloomDistribution.phanTich}
                    </span>
                  </div>
                </div>
              )}

              {totalQuestions > 40 && (
                <div className="p-2.5 rounded-xl bg-teal-50/70 border border-teal-200 text-[11px] text-teal-900">
                  Sinh đề quy mô lớn (<strong>{totalQuestions}/80 câu</strong>): hệ thống tự động chia thành từng đợt nhỏ (≤12 câu/lượt) để đảm bảo ổn định chất lượng và chống timeout.
                </div>
              )}
            </div>
          ) : (
            <div className="space-y-4">
              {/* Tóm tắt các phần thi Blueprint */}
              <div className="p-3.5 rounded-xl bg-purple-50/50 border border-purple-200 space-y-2.5">
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <div>
                    <div className="text-xs font-bold text-slate-900">
                      {blueprint?.title || 'Đề thi Đa phần Chuẩn hóa'}
                    </div>
                    <div className="text-[11px] text-slate-500">
                      {blueprint?.sections?.length || 1} phần thi • {blueprintTotal} câu • {blueprint?.durationMinutes || 60} phút
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5">
                    {onOpenBlueprintModal && (
                      <button
                        data-testid="aigen-config-blueprint-btn"
                        type="button"
                        onClick={onOpenBlueprintModal}
                        className="px-3 py-1.5 rounded-xl bg-[#008689] hover:bg-[#006f72] text-white text-xs font-bold shadow-xs transition-all flex items-center gap-1.5 cursor-pointer"
                      >
                        <Sparkles className="w-3.5 h-3.5 text-amber-200" />
                        <span>Chỉnh cấu trúc đề</span>
                      </button>
                    )}
                  </div>
                </div>

                <div className="space-y-1.5">
                  {(blueprint?.sections || []).map((sec, sIdx) => {
                    const meta = QUESTION_TYPES_CATALOG.find((c) => c.type === sec.questionType);
                    const secMode = resolveSectionAnswerMode(sec, blueprint?.examStandard || 'UNIVERSITY_ABCD');
                    const modeMeta = getAnswerModeMeta(secMode);
                    const hasOverride = Boolean(sec.bloomDistribution);
                    return (
                      <div
                        key={sec.id || sIdx}
                        className="px-3 py-2 rounded-lg bg-white border border-purple-100 flex items-center justify-between gap-2 text-xs"
                      >
                        <div className="min-w-0">
                          <div className="font-bold text-slate-800 truncate">{sec.title}</div>
                          <div className="text-[10px] text-slate-500 flex items-center gap-1.5 flex-wrap">
                            <span>{meta?.label || sec.questionType}</span>
                            <span className={`px-1.5 py-0.2 rounded border font-bold ${modeMeta.badgeClass}`}>
                              {modeMeta.badgeLabel}
                            </span>
                            {hasOverride && (
                              <span className="px-1.5 py-0.2 rounded bg-teal-50 text-[#008689] border border-teal-200 font-semibold">
                                Bloom riêng: {(sec.bloomDistribution as any).nhanBiet}/{(sec.bloomDistribution as any).thongHieu}/{(sec.bloomDistribution as any).vanDung}/{(sec.bloomDistribution as any).phanTich}%
                              </span>
                            )}
                          </div>
                        </div>
                        <div className="text-right shrink-0 font-mono text-[11px] font-bold text-purple-800">
                          {sec.totalQuestions} câu • {(sec.totalQuestions * sec.scorePerQuestion).toFixed(2)}đ
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* Tỷ lệ Bloom mặc định cho Blueprint: Chuyển linh hoạt giữa Thanh kéo (Số câu) và Nhập (%) */}
              {onDefaultBloomRatioChange && (
                <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 space-y-3">
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    <span className="text-xs font-bold text-slate-800">
                      Phân bổ Bloom mặc định cho đề Blueprint:
                    </span>
                    <div className="flex items-center gap-2">
                      <button
                        data-testid="aigen-config-bloom-input-mode-btn"
                        type="button"
                        onClick={() =>
                          setBlueprintBloomInputMode((prev) => (prev === 'slider' ? 'percent' : 'slider'))
                        }
                        className="px-2.5 py-1 rounded-lg bg-white border border-slate-200 hover:border-[#008689] text-[11px] font-bold text-[#008689] transition-colors cursor-pointer shadow-2xs"
                      >
                        {blueprintBloomInputMode === 'slider' ? 'Chuyển nhập %' : 'Chuyển thanh kéo (Số câu)'}
                      </button>
                      <button
                        data-testid="aigen-config-default-bloom-preset-btn"
                        type="button"
                        onClick={() =>
                          onDefaultBloomRatioChange({ nhanBiet: 30, thongHieu: 40, vanDung: 20, phanTich: 10 })
                        }
                        className="text-[11px] font-bold text-slate-600 hover:text-[#008689] hover:underline cursor-pointer"
                      >
                        Chuẩn 30/40/20/10
                      </button>
                    </div>
                  </div>

                  {blueprintBloomInputMode === 'slider' ? (
                    <div className="bg-white border border-slate-200/90 rounded-xl p-3 space-y-2.5">
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-4 gap-y-2.5">
                        {[
                          { key: 'nhanBiet' as const, label: 'Mức 1: Nhận biết', accent: 'accent-sky-500', badge: 'bg-sky-50 text-sky-700 border-sky-200' },
                          { key: 'thongHieu' as const, label: 'Mức 2: Thông hiểu', accent: 'accent-teal-600', badge: 'bg-teal-50 text-[#008689] border-teal-200' },
                          { key: 'vanDung' as const, label: 'Mức 3: Vận dụng', accent: 'accent-amber-500', badge: 'bg-amber-50 text-amber-700 border-amber-200' },
                          { key: 'phanTich' as const, label: 'Mức 4: Phân tích', accent: 'accent-indigo-600', badge: 'bg-indigo-50 text-indigo-700 border-indigo-200' },
                        ].map(({ key, label, accent, badge }) => (
                          <div key={key} className="space-y-1">
                            <div className="flex justify-between items-center text-[11px]">
                              <span className="font-semibold text-slate-700">{label}</span>
                              <span className={`font-mono font-bold px-2 py-0.2 rounded-md border ${badge}`}>
                                {sliderCounts[key]} câu ({defaultBloomRatio[key]}%)
                              </span>
                            </div>
                            <input
                              data-testid={`aigen-config-blueprint-bloom-${key.toLowerCase()}-slider`}
                              type="range"
                              min="0"
                              max={Math.max(10, blueprintTotal || 40)}
                              value={sliderCounts[key]}
                              onChange={(e) => {
                                const val = Math.max(0, parseInt(e.target.value, 10) || 0);
                                applyCountsToDefaultRatio({ ...sliderCounts, [key]: val });
                              }}
                              className={`w-full h-1.5 bg-slate-200 rounded-lg appearance-none cursor-pointer ${accent}`}
                            />
                          </div>
                        ))}
                      </div>
                      {(() => {
                        const sliderSum =
                          sliderCounts.nhanBiet + sliderCounts.thongHieu + sliderCounts.vanDung + sliderCounts.phanTich;
                        if (blueprintTotal > 0 && sliderSum !== blueprintTotal) {
                          return (
                            <div className="flex items-center justify-between gap-2 pt-1.5 border-t border-slate-100 text-[11px] text-amber-700">
                              <span>
                                Tổng thanh kéo đang là <strong>{sliderSum}/{blueprintTotal}</strong> câu (AI tự quy đổi theo đúng tỷ lệ % cho {blueprintTotal} câu).
                              </span>
                              <button
                                data-testid="aigen-config-blueprint-bloom-fit-btn"
                                type="button"
                                onClick={() =>
                                  setSliderCounts({
                                    nhanBiet: aggregateBlueprintBloom.counts.nhanBiet,
                                    thongHieu: aggregateBlueprintBloom.counts.thongHieu,
                                    vanDung: aggregateBlueprintBloom.counts.vanDung,
                                    phanTich: aggregateBlueprintBloom.counts.phanTich,
                                  })
                                }
                                className="px-2 py-0.5 rounded-lg bg-amber-50 hover:bg-amber-100 border border-amber-200 font-bold shrink-0 cursor-pointer"
                              >
                                Khớp {blueprintTotal} câu
                              </button>
                            </div>
                          );
                        }
                        return null;
                      })()}
                    </div>
                  ) : (
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                      {[
                        { k: 'nhanBiet' as const, label: 'Nhận biết (%)' },
                        { k: 'thongHieu' as const, label: 'Thông hiểu (%)' },
                        { k: 'vanDung' as const, label: 'Vận dụng (%)' },
                        { k: 'phanTich' as const, label: 'Phân tích (%)' },
                      ].map(({ k, label }) => (
                        <div key={k} className="bg-white border border-slate-200 rounded-xl p-2">
                          <label className="block text-[10px] font-semibold text-slate-500 mb-1">{label}</label>
                          <input
                            data-testid={`aigen-config-default-bloom-${k.toLowerCase()}-input`}
                            type="number"
                            min={0}
                            max={100}
                            step={5}
                            value={defaultBloomRatio[k]}
                            onChange={(e) =>
                              onDefaultBloomRatioChange({
                                ...defaultBloomRatio,
                                [k]: Math.max(0, Math.min(100, Number(e.target.value) || 0)),
                              })
                            }
                            className="w-full px-2 py-1 rounded-lg border border-slate-300 text-xs font-mono font-bold text-slate-900 focus:outline-none focus:border-[#008689]"
                          />
                        </div>
                      ))}
                    </div>
                  )}

                  <div className="text-[11px] text-slate-600 flex items-center justify-between gap-2 flex-wrap pt-0.5">
                    <span>
                      Tổng hợp Bloom thực tế toàn đề ({aggregateBlueprintBloom.total} câu):
                    </span>
                    <span className="font-mono font-bold text-[#008689]">
                      NB {aggregateBlueprintBloom.counts.nhanBiet} ({aggregateBlueprintBloom.percentages.nhanBiet}%) · TH {aggregateBlueprintBloom.counts.thongHieu} ({aggregateBlueprintBloom.percentages.thongHieu}%) · VD {aggregateBlueprintBloom.counts.vanDung} ({aggregateBlueprintBloom.percentages.vanDung}%) · PT {aggregateBlueprintBloom.counts.phanTich} ({aggregateBlueprintBloom.percentages.phanTich}%)
                    </span>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Right Summary Sidebar (1 Col) */}
      <div>
        <div className="bg-white border border-slate-200 p-4 sm:p-5 rounded-2xl space-y-4 sticky xl:top-6">
          <h3 className="text-xs font-bold text-slate-800 uppercase tracking-wider pb-3 border-b border-slate-100">
            Tóm tắt cấu hình
          </h3>

          <div className="space-y-2.5 text-xs">
            <div className="flex justify-between text-slate-500">
              <span>Tổng số câu:</span>
              <span className="font-bold text-slate-900 font-mono">{effectiveTotalQuestions} câu</span>
            </div>
            <div className="flex justify-between text-slate-500">
              <span>Giáo trình:</span>
              <span
                className="font-semibold text-slate-800 truncate max-w-[160px]"
                title={selectedDocument?.name || ''}
              >
                {selectedDocument?.name || 'Chưa chọn'}
              </span>
            </div>
            <div className="flex justify-between text-slate-500">
              <span>Số chương:</span>
              <span className="font-semibold text-slate-800">
                {selectedChapters.length} chương
              </span>
            </div>
            <div className="flex justify-between text-slate-500 pt-1 border-t border-slate-100">
              <span>Chế độ:</span>
              <span className={`font-semibold ${isCustomBlueprint ? 'text-purple-700' : 'text-[#008689]'}`}>
                {isCustomBlueprint ? `Blueprint (${blueprint?.sections?.length || 1} phần)` : 'Trắc nghiệm đơn Bloom'}
              </span>
            </div>
          </div>

          {effectiveTotalQuestions > 0 && (
            <div className="w-full h-2 rounded-full flex overflow-hidden bg-slate-100">
              <div
                style={{ width: `${(activeBarCounts.nhanBiet / effectiveTotalQuestions) * 100}%` }}
                className="bg-sky-500"
              />
              <div
                style={{ width: `${(activeBarCounts.thongHieu / effectiveTotalQuestions) * 100}%` }}
                className="bg-[#008689]"
              />
              <div
                style={{ width: `${(activeBarCounts.vanDung / effectiveTotalQuestions) * 100}%` }}
                className="bg-amber-500"
              />
              <div
                style={{ width: `${(activeBarCounts.phanTich / effectiveTotalQuestions) * 100}%` }}
                className="bg-indigo-500"
              />
            </div>
          )}

          {/* Quanta Proactive Butler: Cảnh báo khảo thí thông minh khi ma trận Bloom lệch chuẩn */}
          {effectiveTotalQuestions > 0 && ((activeBarCounts.vanDung + activeBarCounts.phanTich) / effectiveTotalQuestions) > 0.6 && (
            <div className="p-2.5 bg-amber-50/90 border border-amber-200/80 rounded-xl flex items-start justify-between gap-2 text-[11px] text-amber-900 shadow-2xs">
              <div className="flex items-start gap-1.5">
                <Sparkles className="w-3.5 h-3.5 text-amber-600 shrink-0 mt-0.5" />
                <div>
                  <span className="font-bold">Quanta gợi ý khảo thí: </span>
                  <span>
                    Tỷ lệ Vận dụng &amp; Phân tích đang chiếm {Math.round(((activeBarCounts.vanDung + activeBarCounts.phanTich) / effectiveTotalQuestions) * 100)}%, đề thi có thể gây quá tải cho người học.
                  </span>
                </div>
              </div>
              <button
                data-testid="aigen-config-balance-bloom-btn"
                type="button"
                onClick={() => {
                  if (isCustomBlueprint && onDefaultBloomRatioChange) {
                    onDefaultBloomRatioChange({ nhanBiet: 30, thongHieu: 40, vanDung: 20, phanTich: 10 });
                  } else {
                    const nb = Math.round(totalQuestions * 0.3);
                    const th = Math.round(totalQuestions * 0.4);
                    const vd = Math.round(totalQuestions * 0.2);
                    const vdc = Math.max(0, totalQuestions - nb - th - vd);
                    onBloomDistributionChange({ nhanBiet: nb, thongHieu: th, vanDung: vd, phanTich: vdc });
                  }
                }}
                className="px-2 py-1 bg-white hover:bg-amber-100 border border-amber-300 text-amber-800 font-semibold rounded-lg text-[10px] whitespace-nowrap shrink-0 transition-colors cursor-pointer"
              >
                Cân bằng chuẩn 3-4-2-1
              </button>
            </div>
          )}

          {/* 3. Khung Định hướng & Yêu cầu Sư phạm Bổ sung */}
          <PromptGuidanceSection
            value={pedagogicalPrompt}
            onChange={onPedagogicalPromptChange}
            domain={domain}
            onDomainChange={onDomainChange}
            preflightStats={preflightStats}
            requestedTotalQuestions={effectiveTotalQuestions}
          />

          <button
            data-testid="generate-exam-start-btn"
            data-action="generate-exam"
            onClick={onStartGenerate}
            disabled={
              isGenerating || effectiveTotalQuestions === 0 || selectedChapters.length === 0 || !selectedBook
            }
            className={`w-full py-3 text-xs font-bold rounded-xl flex items-center justify-center space-x-2 transition-all ${
              effectiveTotalQuestions === 0 || selectedChapters.length === 0 || !selectedBook
                ? 'bg-slate-100 text-slate-400 cursor-not-allowed'
                : 'bg-blue-600 hover:bg-blue-700 text-white shadow-sm shadow-blue-600/25'
            }`}
          >
            <Sparkles className="w-4 h-4" />
            <span>
              {isGenerating ? 'Đang sinh câu hỏi...' : `Sinh ${effectiveTotalQuestions} câu hỏi AI (Bước 2)`}
            </span>
          </button>
        </div>
      </div>
    </div>
  );
};

export default GenerationConfigPanel;
