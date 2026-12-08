import React, { useEffect, useState } from 'react';

export interface EssayLinesControlProps {
  questionId: string;
  label: string;
  minLines: number;
  lines: number;
  widthPct: number;
  spacing: 'compact' | 'normal' | 'wide';
  showSpacing?: boolean;
  testIdPrefix?: string;
  onChange: (patch: {
    answerLines?: number;
    answerLineWidthPct?: number;
    answerLineSpacing?: 'compact' | 'normal' | 'wide';
  }) => void;
}

export const EssayLinesControl: React.FC<EssayLinesControlProps> = ({
  questionId,
  label,
  minLines,
  lines,
  widthPct,
  spacing,
  showSpacing = true,
  testIdPrefix = 'qbank-preview-lines',
  onChange,
}) => {
  const [draftCount, setDraftCount] = useState<string>(String(lines));
  useEffect(() => {
    setDraftCount(String(lines));
  }, [lines]);

  const nextWidth = widthPct <= 55 ? 75 : widthPct <= 85 ? 100 : 50;
  const nextSpacing = spacing === 'compact' ? 'normal' : spacing === 'normal' ? 'wide' : 'compact';
  const spacingLbl = spacing === 'compact' ? 'Khít' : spacing === 'wide' ? 'Rộng' : 'Vừa';

  const commitCount = (raw: string) => {
    const parsed = Number.parseInt(raw, 10);
    const clamped = Number.isFinite(parsed) ? Math.max(minLines, Math.min(500, parsed)) : lines;
    setDraftCount(String(clamped));
    if (clamped !== lines) onChange({ answerLines: clamped });
  };

  return (
    <div className="flex flex-wrap items-center gap-1.5 text-[11px] no-print">
      <span className="text-slate-500 font-medium">{label}:</span>
      <div className="inline-flex items-center rounded-lg border border-slate-200 bg-slate-50 overflow-hidden">
        <button
          data-testid={`${testIdPrefix}-dec-${questionId}-btn`}
          type="button"
          onClick={() => onChange({ answerLines: Math.max(minLines, lines - 1) })}
          className="px-2 py-0.5 hover:bg-slate-200 font-bold text-slate-700 cursor-pointer"
          title="Giảm bớt 1 dòng chấm"
        >
          −
        </button>
        <input
          data-testid={`${testIdPrefix}-count-${questionId}-input`}
          type="number"
          min={minLines}
          max={500}
          value={draftCount}
          onChange={(e) => {
            const raw = e.target.value;
            setDraftCount(raw);
            const parsed = Number.parseInt(raw, 10);
            if (raw.trim() !== '' && Number.isFinite(parsed)) {
              onChange({ answerLines: Math.max(minLines, Math.min(500, parsed)) });
            }
          }}
          onBlur={() => commitCount(draftCount)}
          title="Nhập trực tiếp số dòng kẻ chấm (0–500 dòng, ~30 dòng = 1 trang giấy)"
          className="w-12 py-0.5 text-center font-mono font-bold text-slate-800 bg-white border-x border-slate-200 focus:outline-none focus:bg-teal-50/40"
        />
        <span className="px-1.5 py-0.5 text-[10px] font-semibold text-slate-500 bg-white border-r border-slate-200">
          dòng
        </span>
        <button
          data-testid={`${testIdPrefix}-inc-${questionId}-btn`}
          type="button"
          onClick={() => onChange({ answerLines: Math.min(500, lines + 1) })}
          className="px-2 py-0.5 hover:bg-slate-200 font-bold text-slate-700 cursor-pointer"
          title="Thêm 1 dòng chấm"
        >
          +
        </button>
      </div>
      <button
        data-testid={`${testIdPrefix}-add-page-${questionId}-btn`}
        type="button"
        onClick={() => onChange({ answerLines: Math.min(500, lines + 30) })}
        className="px-2 py-0.5 rounded-lg border border-teal-200 bg-teal-50/80 hover:bg-teal-100 text-[#008689] font-semibold cursor-pointer"
        title="Cộng nhanh 30 dòng chấm (~1 trang giấy thi A4 cho môn Văn / Tự luận dài)"
      >
        +1 trang
      </button>
      <button
        data-testid={`${testIdPrefix}-width-${questionId}-btn`}
        type="button"
        onClick={() => onChange({ answerLineWidthPct: nextWidth })}
        className="px-2 py-0.5 rounded-lg border border-slate-200 bg-slate-50 hover:bg-teal-50 hover:border-teal-300 text-slate-700 font-semibold cursor-pointer"
        title="Đổi chiều dài dòng chấm (50% / 75% / 100%)"
      >
        Dài: {widthPct}%
      </button>
      {showSpacing && (
        <button
          data-testid={`${testIdPrefix}-spacing-${questionId}-btn`}
          type="button"
          onClick={() => onChange({ answerLineSpacing: nextSpacing })}
          className="px-2 py-0.5 rounded-lg border border-slate-200 bg-slate-50 hover:bg-teal-50 hover:border-teal-300 text-slate-700 font-semibold cursor-pointer"
          title="Đổi độ giãn dòng (Khít / Vừa / Rộng)"
        >
          Giãn: {spacingLbl}
        </button>
      )}
    </div>
  );
};
