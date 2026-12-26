import React from 'react';
import { Loader2, Sparkles, X } from 'lucide-react';
import { GenAuditState } from './reviewConstants';

interface GenerationAuditBannerProps {
  genAudit: GenAuditState;
  totalCount: number;
  isGeneratingMissing: boolean;
  canGenerateMissing: boolean;
  onGenerateMissing: () => void;
  onDismissAudit: () => void;
}

export const GenerationAuditBanner: React.FC<GenerationAuditBannerProps> = ({
  genAudit,
  totalCount,
  isGeneratingMissing,
  canGenerateMissing,
  onGenerateMissing,
  onDismissAudit,
}) => {
  const hasFallback = (genAudit.fallbackCount ?? 0) > 0;
  const hasFlagged = (genAudit.criticFlaggedCount ?? 0) > 0;

  return (
    <div
      className={`rounded-xl border px-3 py-2 flex flex-wrap items-start justify-between gap-2 text-[11px] ${
        hasFallback
          ? 'bg-rose-50 border-rose-300 text-rose-900'
          : hasFlagged
          ? 'bg-amber-50 border-amber-300 text-amber-900'
          : 'bg-teal-50/70 border-teal-200 text-slate-800'
      }`}
    >
      <div className="space-y-1.5 flex-1 min-w-0">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="inline-flex items-center gap-1 font-bold text-[#006d70]">
            <Sparkles className="w-3.5 h-3.5 text-[#008689] shrink-0" />
            <span>Đối soát chất lượng sinh đề:</span>
          </span>
          <span className="px-2 py-0.5 rounded bg-white border border-slate-200 font-semibold text-slate-800">
            Số lượng: {genAudit.generatedCount}/{genAudit.requestedCount} câu
          </span>
          <span className="px-2 py-0.5 rounded bg-white border border-slate-200 font-semibold text-slate-700">
            Chuyên gia: {genAudit.effectiveDomain || genAudit.domainRequested || 'auto'}
          </span>
          {typeof genAudit.sampledChunksCount === 'number' && genAudit.sampledChunksCount > 0 && (
            <span className="px-2 py-0.5 rounded bg-white border border-slate-200 text-slate-700">
              {genAudit.samplingMode === 'stratified_uniform' ? 'Phủ đều' : 'RAG'}: {genAudit.sampledChunksCount} đoạn/{genAudit.sampledChaptersCount || 1} chương
            </span>
          )}
          {typeof genAudit.criticPassedCount === 'number' && (
            <span
              className={`px-2 py-0.5 rounded border font-semibold ${
                hasFlagged ? 'bg-amber-50 text-amber-800 border-amber-200' : 'bg-emerald-50 text-emerald-700 border-emerald-200'
              }`}
            >
              {genAudit.criticEnabled ? 'AI Critic' : 'Kiểm tra công thức'}: {genAudit.criticPassedCount} đạt
              {hasFlagged ? ` • ${genAudit.criticFlaggedCount} cần xem` : ''}
            </span>
          )}
          {hasFallback && (
            <span className="px-2 py-0.5 rounded bg-rose-600 text-white font-bold">
              {genAudit.fallbackCount} câu dự phòng
            </span>
          )}
          {genAudit.pedagogicalPromptProvided && (
            <span className="px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200 text-[11px] font-semibold">
              Đã áp dụng chỉ đạo sư phạm riêng
            </span>
          )}
          <span className="px-2 py-0.5 rounded bg-white border border-slate-200 text-slate-600">
            Hình: {genAudit.imagesUsedCount ?? 0}/{genAudit.availableImagesCount ?? 0}
          </span>
        </div>

        {genAudit.notices && genAudit.notices.length > 0 && (
          <ul className="text-[11px] text-rose-800 list-disc pl-4 space-y-0.5 font-medium">
            {genAudit.notices.map((n, i) => (
              <li key={i}>{n}</li>
            ))}
          </ul>
        )}
      </div>

      <div className="flex items-center gap-1.5 shrink-0">
        {canGenerateMissing && genAudit.requestedCount > totalCount && (
          <button
            type="button"
            data-testid="review-generate-missing-btn"
            disabled={isGeneratingMissing}
            onClick={onGenerateMissing}
            className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-[#008689] hover:bg-[#006d70] text-white text-[11px] font-bold shadow-sm transition-colors cursor-pointer disabled:opacity-60"
          >
            {isGeneratingMissing ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
            <span>
              {isGeneratingMissing
                ? `Đang sinh bổ sung ${genAudit.requestedCount - totalCount} câu...`
                : `Sinh bổ sung ${genAudit.requestedCount - totalCount} câu còn thiếu`}
            </span>
          </button>
        )}
        <button
          data-testid="review-audit-dismiss-btn"
          type="button"
          onClick={onDismissAudit}
          className="p-1 text-slate-500 hover:text-slate-800 rounded-md hover:bg-white/80 cursor-pointer"
          title="Ẩn báo cáo đối soát"
          aria-label="Ẩn báo cáo đối soát"
        >
          <X className="w-3.5 h-3.5" />
        </button>
      </div>
    </div>
  );
};
