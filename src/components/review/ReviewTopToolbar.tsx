import React, { useEffect, useRef, useState } from 'react';
import {
  AlertTriangle, ArrowRight, CheckSquare, Filter, ShieldCheck, Sparkles, X,
} from 'lucide-react';
import { BloomLevel, QuestionStatus } from '../../types';
import { Button } from '../common/Button';
import { BLOOM_ORDER, BLOOM_STYLE, GenAuditState } from './reviewConstants';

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
}) => {
  const [openPopover, setOpenPopover] = useState<'filter' | 'audit' | null>(null);
  const hostRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onOutside = (e: MouseEvent) => {
      if (hostRef.current && !hostRef.current.contains(e.target as Node)) setOpenPopover(null);
    };
    const onEsc = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpenPopover(null); };
    document.addEventListener('mousedown', onOutside);
    window.addEventListener('keydown', onEsc);
    return () => { document.removeEventListener('mousedown', onOutside); window.removeEventListener('keydown', onEsc); };
  }, []);

  const activeAdvancedCount = (filterBloom !== 'all' ? 1 : 0) + (filterPart !== 'all' ? 1 : 0);

  return (
    <div ref={hostRef} className="relative bg-white rounded-2xl border border-slate-200 px-3.5 py-2 shadow-sm">
      {/* Compact single 52px Top Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 min-h-[36px]">
        {/* Left: Status Tabs + Filter Popover + Audit Popover */}
        <div className="flex flex-wrap items-center gap-1.5 min-w-0">
          <div className="flex flex-wrap items-center bg-slate-100 p-0.5 rounded-xl border border-slate-200 gap-0.5">
            {[
              { id: 'all', label: `Tất cả (${totalCount})` },
              ...(flaggedCount > 0 ? [{ id: 'flagged', label: `Rà soát (${flaggedCount})` }] : []),
              { id: 'pending', label: `Chờ (${pendingCount})` },
              { id: 'approved', label: `Chốt (${approvedCount})` },
              { id: 'rejected', label: `Loại (${rejectedCount})` },
            ].map((tab) => (
              <button
                data-testid={`review-filter-status-${tab.id}-btn`}
                key={tab.id}
                type="button"
                onClick={() => onFilterStatusChange(tab.id as typeof filterStatus)}
                className={`h-8 px-2.5 rounded-lg text-xs font-semibold transition-colors cursor-pointer ${
                  filterStatus === tab.id ? 'bg-white text-[#006d70] shadow-sm' : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          {/* Filter Popover Trigger (Bloom + Part) */}
          <div className="relative">
            <button
              type="button"
              data-testid="review-filter-popover-btn"
              onClick={() => setOpenPopover((p) => (p === 'filter' ? null : 'filter'))}
              className={`inline-flex items-center gap-1.5 h-9 px-3 rounded-xl border text-xs font-semibold transition-colors cursor-pointer ${
                activeAdvancedCount > 0 || openPopover === 'filter'
                  ? 'bg-teal-50 border-[#008689] text-[#006d70]'
                  : 'bg-white hover:bg-slate-50 border-slate-200 text-slate-700'
              }`}
            >
              <Filter className="w-3.5 h-3.5 text-[#008689]" />
              <span>Lọc{activeAdvancedCount > 0 ? ` (${activeAdvancedCount})` : ''}</span>
            </button>

            {openPopover === 'filter' && (
              <div
                data-testid="review-filter-popover"
                className="absolute left-0 mt-1.5 w-72 rounded-xl bg-white border border-slate-200 shadow-lg p-3.5 z-popover space-y-3"
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-slate-800">Lọc nâng cao</span>
                  <button
                    type="button"
                    data-testid="review-filter-popover-close-btn"
                    onClick={() => setOpenPopover(null)}
                    className="p-1 rounded-md text-slate-500 hover:bg-slate-100 cursor-pointer"
                    aria-label="Đóng bộ lọc nâng cao"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                </div>

                <div className="space-y-1">
                  <label className="text-xs font-semibold text-slate-600 block">Mức độ nhận thức Bloom</label>
                  <select
                    data-testid="review-filter-bloom-select"
                    value={filterBloom}
                    onChange={(e) => onFilterBloomChange(e.target.value as typeof filterBloom)}
                    className="w-full h-9 px-2.5 rounded-lg border border-slate-200 text-xs font-semibold text-slate-700 bg-white focus:outline-none focus:border-[#008689]"
                  >
                    <option value="all">Tất cả mức Bloom</option>
                    {BLOOM_ORDER.map((lvl) => (
                      <option key={lvl} value={lvl}>{BLOOM_STYLE[lvl].label} ({BLOOM_STYLE[lvl].en})</option>
                    ))}
                  </select>
                </div>

                {hasMixedParts && (
                  <div className="space-y-1.5">
                    <label className="text-xs font-semibold text-slate-600 block">Phần đề thi</label>
                    <div className="grid grid-cols-1 gap-1">
                      {[
                        { id: 'all', label: `Cả 2 phần (${totalCount})` },
                        { id: 'omr', label: `Phần I: OMR (${omrCount})` },
                        { id: 'written', label: `Phần II: Tự luận/Giấy (${writtenCount})` },
                      ].map((pt) => (
                        <button
                          data-testid={`review-filter-part-${pt.id}-btn`}
                          key={pt.id}
                          type="button"
                          onClick={() => onFilterPartChange(pt.id as 'all' | 'omr' | 'written')}
                          className={`h-8 px-2.5 rounded-lg text-xs font-semibold text-left border cursor-pointer ${
                            filterPart === pt.id
                              ? 'bg-teal-50 border-[#008689] text-[#006d70]'
                              : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-50'
                          }`}
                        >
                          {pt.label}
                        </button>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Audit Popover Trigger */}
          {genAudit && (
            <div className="relative">
              <button
                type="button"
                data-testid="review-audit-popover-btn"
                onClick={() => setOpenPopover((p) => (p === 'audit' ? null : 'audit'))}
                className={`inline-flex items-center gap-1.5 h-9 px-3 rounded-xl border text-xs font-semibold transition-colors cursor-pointer ${
                  (genAudit.fallbackCount ?? 0) > 0
                    ? 'bg-rose-50 border-rose-300 text-rose-800'
                    : (genAudit.criticFlaggedCount ?? 0) > 0
                    ? 'bg-amber-50 border-amber-300 text-amber-800'
                    : 'bg-teal-50 border-teal-200 text-[#006d70]'
                }`}
              >
                <Sparkles className="w-3.5 h-3.5 shrink-0" />
                <span>Kiểm định ({genAudit.generatedCount}/{genAudit.requestedCount})</span>
              </button>

              {openPopover === 'audit' && (
                <div
                  data-testid="review-audit-popover"
                  className="absolute left-0 mt-1.5 w-80 sm:w-96 rounded-xl bg-white border border-slate-200 shadow-lg p-4 z-popover space-y-2.5 text-xs"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-[#006d70] flex items-center gap-1.5">
                      <Sparkles className="w-4 h-4 text-[#008689]" />
                      <span>Đối soát chất lượng sinh đề</span>
                    </span>
                    <button
                      data-testid="review-audit-dismiss-btn"
                      type="button"
                      onClick={() => { setOpenPopover(null); onDismissAudit(); }}
                      className="p-1 text-slate-500 hover:text-slate-800 rounded-md hover:bg-slate-100 cursor-pointer"
                      title="Ẩn báo cáo đối soát"
                    >
                      <X className="w-4 h-4" />
                    </button>
                  </div>

                  <div className="flex flex-wrap gap-1.5">
                    <span className="px-2 py-0.5 rounded bg-slate-50 border border-slate-200 font-semibold">
                      Số lượng: {genAudit.generatedCount}/{genAudit.requestedCount} câu
                    </span>
                    <span className="px-2 py-0.5 rounded bg-slate-50 border border-slate-200 font-semibold">
                      Chuyên gia: {genAudit.effectiveDomain || genAudit.domainRequested || 'auto'}
                    </span>
                    {typeof genAudit.sampledChunksCount === 'number' && genAudit.sampledChunksCount > 0 && (
                      <span className="px-2 py-0.5 rounded bg-slate-50 border border-slate-200 text-slate-700">
                        {genAudit.samplingMode === 'stratified_uniform' ? 'Phủ đều' : 'RAG'}: {genAudit.sampledChunksCount} đoạn/{genAudit.sampledChaptersCount || 1} chương
                      </span>
                    )}
                    {typeof genAudit.criticPassedCount === 'number' && (
                      <span className={`px-2 py-0.5 rounded border font-semibold ${
                        (genAudit.criticFlaggedCount ?? 0) > 0 ? 'bg-amber-50 text-amber-800 border-amber-200' : 'bg-teal-50 text-[#006d70] border-teal-200'
                      }`}>
                        {genAudit.criticEnabled ? 'AI Critic' : 'Kiểm tra công thức'}: {genAudit.criticPassedCount} đạt
                        {(genAudit.criticFlaggedCount ?? 0) > 0 ? ` • ${genAudit.criticFlaggedCount} cần xem` : ''}
                      </span>
                    )}
                    {(genAudit.fallbackCount ?? 0) > 0 && (
                      <span className="px-2 py-0.5 rounded bg-rose-600 text-white font-bold">
                        {genAudit.fallbackCount} câu dự phòng
                      </span>
                    )}
                    <span className="px-2 py-0.5 rounded bg-slate-50 border border-slate-200 text-slate-600">
                      Hình: {genAudit.imagesUsedCount ?? 0}/{genAudit.availableImagesCount ?? 0}
                    </span>
                  </div>

                  {genAudit.notices && genAudit.notices.length > 0 && (
                    <ul className="text-xs text-rose-800 list-disc pl-4 space-y-0.5 font-medium">
                      {genAudit.notices.map((n, i) => <li key={i}>{n}</li>)}
                    </ul>
                  )}

                  {canGenerateMissing && genAudit.requestedCount > totalCount && (
                    <Button
                      variant="primary"
                      size="md"
                      data-testid="review-generate-missing-btn"
                      isLoading={isGeneratingMissing}
                      disabled={isGeneratingMissing}
                      onClick={() => { setOpenPopover(null); onGenerateMissing(); }}
                      leftIcon={<Sparkles className="w-3.5 h-3.5" />}
                      className="w-full"
                    >
                      {isGeneratingMissing
                        ? `Đang sinh bổ sung ${genAudit.requestedCount - totalCount} câu...`
                        : `Sinh bổ sung ${genAudit.requestedCount - totalCount} câu còn thiếu`}
                    </Button>
                  )}
                </div>
              )}
            </div>
          )}
        </div>

        {/* Right: Health Indicator + Batch Approve + Primary Brand Teal CTA */}
        <div className="flex flex-wrap items-center gap-2 shrink-0">
          {flaggedCount === 0 ? (
            <span className="hidden xl:inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-semibold bg-teal-50 text-[#006d70] border border-teal-200">
              <ShieldCheck className="w-3.5 h-3.5 text-[#008689]" />
              0 cảnh báo
            </span>
          ) : (
            <span className="hidden xl:inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-semibold bg-amber-50 text-amber-800 border border-amber-200">
              <AlertTriangle className="w-3.5 h-3.5 text-amber-600" />
              {flaggedCount} cần rà soát
            </span>
          )}

          {pendingCount > 0 && (
            <Button
              variant="secondary"
              size="md"
              data-testid="review-batch-approve-btn"
              onClick={onBatchApprove}
              leftIcon={<CheckSquare className="w-3.5 h-3.5 text-[#008689]" />}
            >
              Chốt tất cả ({pendingCount})
            </Button>
          )}

          <Button
            variant="primary"
            size="md"
            data-testid="review-proceed-export-btn"
            onClick={onProceedToStep4}
            rightIcon={<ArrowRight className="w-3.5 h-3.5" />}
          >
            Sang Bước 4 ({approvedCount + pendingCount})
          </Button>
        </div>
      </div>
    </div>
  );
};
