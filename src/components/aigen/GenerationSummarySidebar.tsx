import React, { useState } from 'react';
import { ChevronDown, Sparkles } from 'lucide-react';
import { BloomRatioPct, ExamBlueprint } from '../../types/examBlueprint';
import { BloomDistribution, DocumentItem } from './aigenTypes';
import { PreflightStats, PromptGuidanceSection } from './PromptGuidanceSection';

interface GenerationSummarySidebarProps {
  effectiveTotalQuestions: number;
  selectedDocument: DocumentItem | null;
  selectedChaptersCount: number;
  selectedBook: string;
  isCustomBlueprint: boolean;
  blueprint?: ExamBlueprint;
  activeBarCounts: BloomDistribution;
  isGenerating: boolean;
  onStartGenerate: () => void;
  totalQuestions: number;
  onDefaultBloomRatioChange?: (ratio: BloomRatioPct) => void;
  onBloomDistributionChange: (dist: BloomDistribution) => void;
  pedagogicalPrompt: string;
  onPedagogicalPromptChange: (val: string) => void;
  domain: string;
  onDomainChange?: (dom: string) => void;
  preflightStats?: PreflightStats | null;
}

export const GenerationSummarySidebar: React.FC<GenerationSummarySidebarProps> = ({
  effectiveTotalQuestions,
  selectedDocument,
  selectedChaptersCount,
  selectedBook,
  isCustomBlueprint,
  blueprint,
  activeBarCounts,
  isGenerating,
  onStartGenerate,
  totalQuestions,
  onDefaultBloomRatioChange,
  onBloomDistributionChange,
  pedagogicalPrompt,
  onPedagogicalPromptChange,
  domain,
  onDomainChange,
  preflightStats,
}) => {
  const [showGuidance, setShowGuidance] = useState(false);
  const isDisabled = isGenerating || effectiveTotalQuestions === 0 || selectedChaptersCount === 0 || !selectedBook;

  return (
    <div>
      <div className="bg-white border border-slate-200 p-4 sm:p-5 rounded-2xl space-y-4 sticky xl:top-6">
        <h3 className="text-xs font-bold text-slate-800 uppercase tracking-wider pb-3 border-b border-slate-100">
          Tóm tắt cấu hình
        </h3>

        <div className="space-y-2.5 text-xs">
          <div className="flex justify-between text-slate-600">
            <span>Tổng số câu:</span>
            <span className="font-bold text-slate-900 font-mono">{effectiveTotalQuestions} câu</span>
          </div>
          <div className="flex justify-between text-slate-600">
            <span>Giáo trình:</span>
            <span className="font-semibold text-slate-800 truncate max-w-[160px]" title={selectedDocument?.name || ''}>
              {selectedDocument?.name || 'Chưa chọn'}
            </span>
          </div>
          <div className="flex justify-between text-slate-600">
            <span>Số chương:</span>
            <span className="font-semibold text-slate-800">{selectedChaptersCount} chương</span>
          </div>
          <div className="flex justify-between text-slate-600 pt-1.5 border-t border-slate-100">
            <span>Chế độ:</span>
            <span className="font-semibold text-[#008689]">
              {isCustomBlueprint ? `Blueprint (${blueprint?.sections?.length || 1} phần)` : 'Trắc nghiệm đơn Bloom'}
            </span>
          </div>
        </div>

        {effectiveTotalQuestions > 0 && (
          <div className="w-full h-2 rounded-full flex overflow-hidden bg-slate-100">
            <div style={{ width: `${(activeBarCounts.nhanBiet / effectiveTotalQuestions) * 100}%` }} className="bg-sky-500" />
            <div style={{ width: `${(activeBarCounts.thongHieu / effectiveTotalQuestions) * 100}%` }} className="bg-[#008689]" />
            <div style={{ width: `${(activeBarCounts.vanDung / effectiveTotalQuestions) * 100}%` }} className="bg-amber-500" />
            <div style={{ width: `${(activeBarCounts.phanTich / effectiveTotalQuestions) * 100}%` }} className="bg-slate-600" />
          </div>
        )}

        {effectiveTotalQuestions > 0 && (activeBarCounts.vanDung + activeBarCounts.phanTich) / effectiveTotalQuestions > 0.6 && (
          <div className="p-3 bg-amber-50 border border-amber-200 rounded-xl flex items-start justify-between gap-2 text-xs text-amber-900">
            <div className="flex items-start gap-1.5">
              <Sparkles className="w-3.5 h-3.5 text-amber-700 shrink-0 mt-0.5" />
              <span>
                Tỷ lệ Vận dụng &amp; Phân tích đang chiếm {Math.round(((activeBarCounts.vanDung + activeBarCounts.phanTich) / effectiveTotalQuestions) * 100)}%, đề có thể quá sức.
              </span>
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
                  onBloomDistributionChange({ nhanBiet: nb, thongHieu: th, vanDung: vd, phanTich: Math.max(0, totalQuestions - nb - th - vd) });
                }
              }}
              className="h-9 px-2.5 bg-white hover:bg-amber-100 border border-amber-300 text-amber-900 font-semibold rounded-xl text-xs whitespace-nowrap shrink-0 cursor-pointer"
            >
              Cân bằng 3-4-2-1
            </button>
          </div>
        )}

        {/* Progressive Disclosure Block 3: Collapsed by default */}
        <div className="border border-slate-200 rounded-xl overflow-hidden">
          <button
            type="button"
            data-testid="aigen-config-guidance-toggle-btn"
            aria-expanded={showGuidance}
            onClick={() => setShowGuidance((p) => !p)}
            className="w-full h-9 px-3 bg-slate-50 hover:bg-slate-100 flex items-center justify-between gap-2 text-xs font-bold text-slate-800 cursor-pointer"
          >
            <span>3. Định hướng sư phạm {pedagogicalPrompt.trim() ? '• đã nhập' : '(tùy chọn)'}</span>
            <ChevronDown className={`w-4 h-4 text-slate-500 transition-transform ${showGuidance ? 'rotate-180' : ''}`} />
          </button>
          {showGuidance && (
            <div className="p-3 bg-white border-t border-slate-200">
              <PromptGuidanceSection
                value={pedagogicalPrompt}
                onChange={onPedagogicalPromptChange}
                domain={domain}
                onDomainChange={onDomainChange}
                preflightStats={preflightStats}
                requestedTotalQuestions={effectiveTotalQuestions}
              />
            </div>
          )}
        </div>

        <button
          type="button"
          data-testid="generate-exam-start-btn"
          data-action="generate-exam"
          onClick={onStartGenerate}
          disabled={isDisabled}
          className={`w-full h-10 text-xs font-bold rounded-xl flex items-center justify-center space-x-2 transition-colors ${
            isDisabled
              ? 'bg-slate-100 text-slate-500 cursor-not-allowed'
              : 'bg-[#008689] hover:bg-[#006d70] text-white shadow-sm cursor-pointer'
          }`}
        >
          <Sparkles className="w-4 h-4" />
          <span>{isGenerating ? 'Đang sinh câu hỏi...' : `Sinh ${effectiveTotalQuestions} câu hỏi AI (Bước 2)`}</span>
        </button>
      </div>

      {/* Sticky Bottom Action Bar for < xl viewports */}
      <div className="xl:hidden fixed bottom-0 left-0 right-0 z-sticky bg-white/95 backdrop-blur-sm border-t border-slate-200 px-4 py-2.5 flex items-center justify-between gap-3 shadow-lg">
        <div className="min-w-0 text-xs">
          <div className="font-bold text-slate-900 truncate">{effectiveTotalQuestions} câu · {selectedChaptersCount} chương</div>
          <div className="text-slate-600 truncate">{selectedDocument?.name || 'Chưa chọn giáo trình'}</div>
        </div>
        <button
          type="button"
          data-testid="aigen-sticky-generate-btn"
          onClick={onStartGenerate}
          disabled={isDisabled}
          className={`h-9 px-4 shrink-0 text-xs font-bold rounded-xl inline-flex items-center gap-1.5 transition-colors ${
            isDisabled
              ? 'bg-slate-100 text-slate-500 cursor-not-allowed'
              : 'bg-[#008689] hover:bg-[#006d70] text-white shadow-sm cursor-pointer'
          }`}
        >
          <Sparkles className="w-3.5 h-3.5" />
          <span>{isGenerating ? 'Đang sinh...' : 'Sinh đề AI'}</span>
        </button>
      </div>
    </div>
  );
};
