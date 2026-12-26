import React from 'react';
import { AlertTriangle, ArrowRight, CheckSquare, ShieldCheck } from 'lucide-react';
import { BloomLevel, QuestionStatus } from '../../types';
import { BLOOM_ORDER, BLOOM_STYLE, GenAuditState } from './reviewConstants';
import { GenerationAuditBanner } from './GenerationAuditBanner';

interface ReviewTopToolbarProps {
  totalCount: number;
  pendingCount: number;
  approvedCount: number;
  rejectedCount: number;
  flaggedCount: number;
  hasMixedParts: boolean;
  omrCount: number;
  writtenCount: number;
  filterStatus: 'all' | 'flagged' | QuestionStatus;
  onFilterStatusChange: (s: 'all' | 'flagged' | QuestionStatus) => void;
  filterBloom: 'all' | BloomLevel;
  onFilterBloomChange: (b: 'all' | BloomLevel) => void;
  filterPart: 'all' | 'omr' | 'written';
  onFilterPartChange: (p: 'all' | 'omr' | 'written') => void;
  genAudit: GenAuditState | null;
  isGeneratingMissing: boolean;
  canGenerateMissing: boolean;
  onGenerateMissing: () => void;
  onDismissAudit: () => void;
  onBatchApprove: () => void;
  onProceedToStep4: () => void;
}

export const ReviewTopToolbar: React.FC<ReviewTopToolbarProps> = ({
  totalCount, pendingCount, approvedCount, rejectedCount, flaggedCount,
  hasMixedParts, omrCount, writtenCount,
  filterStatus, onFilterStatusChange, filterBloom, onFilterBloomChange,
  filterPart, onFilterPartChange,
  genAudit, isGeneratingMissing, canGenerateMissing, onGenerateMissing, onDismissAudit,
  onBatchApprove, onProceedToStep4,
}) => (
  <div className="space-y-3">
    <div className="bg-white rounded-2xl border border-slate-200 px-4 py-3 shadow-sm space-y-3">
      {/* Row 1: Amber Step 3/4 strip + Primary Actions */}
      <div className="flex flex-wrap items-center justify-between gap-2.5">
        <div className="flex flex-wrap items-center gap-2 min-w-0">
          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-lg text-[11px] font-extrabold uppercase tracking-wider bg-amber-50 text-amber-800 border border-amber-200 shadow-sm">
            <CheckSquare className="w-3.5 h-3.5 text-amber-600" />
            Bước 3/4 • Đối Soát Minh Chứng &amp; Biên Tập Đề
          </span>
          <span className="text-xs text-slate-500 font-semibold bg-slate-100 px-2 py-0.5 rounded-md hidden md:inline-block">
            Đối chiếu song song giáo trình gốc
          </span>
          {flaggedCount === 0 ? (
            <span className="hidden xl:inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
              <ShieldCheck className="w-3.5 h-3.5 text-emerald-600" />
              0 cảnh báo
            </span>
          ) : (
            <span className="hidden xl:inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-amber-50 text-amber-800 border border-amber-200">
              <AlertTriangle className="w-3.5 h-3.5 text-amber-600" />
              {flaggedCount} cần rà soát
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          {pendingCount > 0 && (
            <button
              data-testid="review-batch-approve-btn"
              type="button"
              onClick={onBatchApprove}
              className="flex items-center gap-1.5 px-3.5 py-2 bg-emerald-50 hover:bg-emerald-100 text-emerald-800 border border-emerald-200 font-semibold text-xs rounded-lg transition-colors cursor-pointer"
            >
              <CheckSquare className="w-3.5 h-3.5 text-emerald-600" />
              Chốt nhanh tất cả ({pendingCount} câu)
            </button>
          )}
          <button
            data-testid="review-proceed-export-btn"
            type="button"
            onClick={onProceedToStep4}
            className="flex items-center gap-1.5 px-4 py-2 bg-purple-600 hover:bg-purple-700 text-white font-bold text-xs rounded-lg transition-all shadow-sm shadow-purple-600/20 cursor-pointer"
          >
            <span>Duyệt nhanh &amp; Sang Bước 4 ({approvedCount + pendingCount} câu)</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* Row 2: Inline Status Tabs + Inline Bloom Select + Inline Part Filters */}
      <div className="flex flex-wrap items-center justify-between gap-2.5 pt-2.5 border-t border-slate-100">
        <div className="flex flex-wrap items-center bg-slate-100 p-0.5 rounded-lg border border-slate-200 gap-0.5">
          {[
            { id: 'all', label: `Tất cả (${totalCount})` },
            ...(flaggedCount > 0 ? [{ id: 'flagged', label: `Cần rà soát (${flaggedCount})` }] : []),
            { id: 'pending', label: `Chờ kiểm tra (${pendingCount})` },
            { id: 'approved', label: `Đã chốt (${approvedCount})` },
            { id: 'rejected', label: `Đã loại (${rejectedCount})` },
          ].map((tab) => (
            <button
              data-testid={`review-filter-status-${tab.id}-btn`}
              key={tab.id}
              type="button"
              onClick={() => onFilterStatusChange(tab.id as typeof filterStatus)}
              className={`px-2.5 py-1.5 rounded-md text-xs font-semibold transition-all cursor-pointer ${
                filterStatus === tab.id ? 'bg-white text-slate-800 shadow-sm' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            data-testid="review-filter-bloom-select"
            value={filterBloom}
            onChange={(e) => onFilterBloomChange(e.target.value as typeof filterBloom)}
            className="h-9 px-2.5 rounded-lg border border-slate-200 text-xs font-semibold text-slate-700 bg-white focus:outline-none focus:border-[#008689]"
          >
            <option value="all">Tất cả mức Bloom</option>
            {BLOOM_ORDER.map((lvl) => (
              <option key={lvl} value={lvl}>
                {BLOOM_STYLE[lvl].label} ({BLOOM_STYLE[lvl].en})
              </option>
            ))}
          </select>

          {hasMixedParts && (
            <div className="inline-flex items-center bg-slate-100 p-0.5 rounded-lg border border-slate-200 gap-0.5">
              {[
                { id: 'all', label: `Cả 2 phần (${totalCount})` },
                { id: 'omr', label: `OMR (${omrCount})` },
                { id: 'written', label: `Giấy (${writtenCount})` },
              ].map((pt) => (
                <button
                  data-testid={`review-filter-part-${pt.id}-btn`}
                  key={pt.id}
                  type="button"
                  onClick={() => onFilterPartChange(pt.id as 'all' | 'omr' | 'written')}
                  className={`px-2.5 py-1 rounded-md text-xs font-semibold transition-colors cursor-pointer ${
                    filterPart === pt.id ? 'bg-white text-[#006d70] shadow-sm' : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  {pt.label}
                </button>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>

    {genAudit && (
      <GenerationAuditBanner
        genAudit={genAudit}
        totalCount={totalCount}
        isGeneratingMissing={isGeneratingMissing}
        canGenerateMissing={canGenerateMissing}
        onGenerateMissing={onGenerateMissing}
        onDismissAudit={onDismissAudit}
      />
    )}
  </div>
);
