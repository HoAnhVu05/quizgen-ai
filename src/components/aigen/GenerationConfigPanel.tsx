import React, { useState } from 'react';
import { Layers } from 'lucide-react';
import {
  BloomRatioPct,
  DEFAULT_BLOOM_RATIO_PCT,
  ExamBlueprint,
  computeAggregateBlueprintBloom,
} from '../../types/examBlueprint';
import { BloomDistribution, DocumentItem } from './aigenTypes';
import { PreflightStats } from './PromptGuidanceSection';
import { ChapterSelectorCard } from './ChapterSelectorCard';
import { BloomRatioEditor } from './BloomRatioEditor';
import { BlueprintSummaryCard } from './BlueprintSummaryCard';
import { GenerationSummarySidebar } from './GenerationSummarySidebar';

interface GenerationConfigPanelProps {
  selectedBook: string;
  selectedBooks?: string[];
  focusedBookId?: string;
  onFocusBook?: (bookId: string) => void;
  onSwitchBookVersion?: (oldBookId: string, nextDoc: DocumentItem) => void;
  resolvedDocsById?: Record<string, DocumentItem>;
  selectedDocument: DocumentItem | null;
  isLoadingDocuments?: boolean;
  sharedDocuments: DocumentItem[];
  myDocuments: DocumentItem[];
  chaptersList: string[];
  filteredChapters: string[];
  selectedChapters: string[];
  chaptersGroupedByDocument?: Array<{ documentId: string; documentName: string; chapters: string[] }>;
  onRemoveBook?: (bookId: string) => void;
  chapterSearchQuery: string;
  onChapterSearchChange: (query: string) => void;
  onToggleChapter: (ch: string) => void;
  onToggleChaptersBatch?: (chapters: string[], selectAll: boolean) => void;
  onSelectAllChapters: (selectAll: boolean) => void;
  onOpenLibraryModal: (tab: 'my' | 'shared') => void;
  onNavigateUpload: () => void;
  onViewOriginalDocument?: (bookId?: string) => void;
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
  focusedBookId,
  onFocusBook,
  onSwitchBookVersion,
  resolvedDocsById = {},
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
  const [singleBloomInputMode, setSingleBloomInputMode] = useState<'slider' | 'percent'>('slider');
  const [blueprintBloomInputMode, setBlueprintBloomInputMode] = useState<'slider' | 'percent'>('slider');
  const blueprintTotal = (blueprint?.sections || []).reduce((a, s) => a + (s.totalQuestions || 0), 0);
  const effectiveTotalQuestions = isCustomBlueprint && blueprintTotal > 0 ? blueprintTotal : totalQuestions;
  const aggregateBlueprintBloom = computeAggregateBlueprintBloom(blueprint?.sections || [], defaultBloomRatio);
  const activeBarCounts = isCustomBlueprint ? aggregateBlueprintBloom.counts : bloomDistribution;

  return (
    <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
      <div className="xl:col-span-2 space-y-5">
        <ChapterSelectorCard
          selectedBook={selectedBook}
          selectedBooks={selectedBooks}
          focusedBookId={focusedBookId}
          onFocusBook={onFocusBook}
          onSwitchBookVersion={onSwitchBookVersion}
          resolvedDocsById={resolvedDocsById}
          selectedDocument={selectedDocument}
          isLoadingDocuments={isLoadingDocuments}
          sharedDocuments={sharedDocuments}
          myDocuments={myDocuments}
          chaptersList={chaptersList}
          filteredChapters={filteredChapters}
          selectedChapters={selectedChapters}
          chaptersGroupedByDocument={chaptersGroupedByDocument}
          onRemoveBook={onRemoveBook}
          chapterSearchQuery={chapterSearchQuery}
          onChapterSearchChange={onChapterSearchChange}
          onToggleChapter={onToggleChapter}
          onToggleChaptersBatch={onToggleChaptersBatch}
          onSelectAllChapters={onSelectAllChapters}
          onOpenLibraryModal={onOpenLibraryModal}
          onNavigateUpload={onNavigateUpload}
          onViewOriginalDocument={onViewOriginalDocument}
        />

        <div className="bg-white border border-slate-200 p-5 rounded-2xl space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-xs font-bold text-slate-800 uppercase tracking-wider">
              2. Cấu trúc &amp; Ma trận Bloom
            </h2>
            <span className="text-xs font-mono font-bold text-[#008689]">
              Tổng: {effectiveTotalQuestions} câu
            </span>
          </div>

          {onOpenBlueprintModal && (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 p-1.5 rounded-xl bg-slate-100 border border-slate-200">
              <button
                data-testid="aigen-config-mode-bloom-btn"
                type="button"
                onClick={() => {
                  if (onSelectBlueprintMode) onSelectBlueprintMode(false);
                  else if (onResetBlueprint) onResetBlueprint();
                }}
                className={`px-3 py-2.5 rounded-lg text-xs font-bold transition-colors text-left cursor-pointer ${
                  !isCustomBlueprint
                    ? 'bg-white text-[#008689] shadow-sm border border-[#008689]/30'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                <div>Trắc nghiệm đơn (Ma trận Bloom)</div>
                <div className="text-xs font-normal text-slate-500 mt-0.5">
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
                className={`px-3 py-2.5 rounded-lg text-xs font-bold transition-colors text-left cursor-pointer ${
                  isCustomBlueprint
                    ? 'bg-white text-purple-700 shadow-sm border border-purple-200'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                <div className="flex items-center gap-1.5">
                  <Layers className="w-3.5 h-3.5 text-purple-600" />
                  <span>Đề Đa phần (Blueprint 7 dạng)</span>
                </div>
                <div className="text-xs font-normal text-slate-500 mt-0.5">
                  Phối hợp Đúng/Sai 2025, Cloze, Trả lời ngắn, Tự luận
                </div>
              </button>
            </div>
          )}

          {!isCustomBlueprint ? (
            <BloomRatioEditor
              mode="single"
              inputMode={singleBloomInputMode}
              onInputModeChange={setSingleBloomInputMode}
              bloomDistribution={bloomDistribution}
              onBloomDistributionChange={onBloomDistributionChange}
              totalQuestions={totalQuestions}
            />
          ) : (
            <div className="space-y-4">
              <BlueprintSummaryCard
                blueprint={blueprint}
                blueprintTotal={blueprintTotal}
                onOpenBlueprintModal={onOpenBlueprintModal}
              />
              {onDefaultBloomRatioChange && (
                <BloomRatioEditor
                  mode="blueprint"
                  inputMode={blueprintBloomInputMode}
                  onInputModeChange={setBlueprintBloomInputMode}
                  bloomDistribution={bloomDistribution}
                  onBloomDistributionChange={onBloomDistributionChange}
                  totalQuestions={totalQuestions}
                  blueprintTotal={blueprintTotal}
                  defaultBloomRatio={defaultBloomRatio}
                  onDefaultBloomRatioChange={onDefaultBloomRatioChange}
                  aggregateCounts={aggregateBlueprintBloom.counts}
                  aggregatePercentages={aggregateBlueprintBloom.percentages}
                  aggregateTotal={aggregateBlueprintBloom.total}
                />
              )}
            </div>
          )}
        </div>
      </div>

      <GenerationSummarySidebar
        effectiveTotalQuestions={effectiveTotalQuestions}
        selectedDocument={selectedDocument}
        selectedChaptersCount={selectedChapters.length}
        selectedBook={selectedBook}
        isCustomBlueprint={isCustomBlueprint}
        blueprint={blueprint}
        activeBarCounts={activeBarCounts}
        isGenerating={isGenerating}
        onStartGenerate={onStartGenerate}
        totalQuestions={totalQuestions}
        onDefaultBloomRatioChange={onDefaultBloomRatioChange}
        onBloomDistributionChange={onBloomDistributionChange}
        pedagogicalPrompt={pedagogicalPrompt}
        onPedagogicalPromptChange={onPedagogicalPromptChange}
        domain={domain}
        onDomainChange={onDomainChange}
        preflightStats={preflightStats}
      />
    </div>
  );
};

export default GenerationConfigPanel;
