import React from 'react';
import { ExamStandardMode, PartNumberingMode } from '../../types/examBlueprint';

interface BlueprintStandardBarProps {
  examStandard: ExamStandardMode;
  onChangeExamStandard: (nextStd: ExamStandardMode) => void;
  partNumberingMode: PartNumberingMode;
  onChangePartNumberingMode: (mode: PartNumberingMode) => void;
  examTitle: string;
  onChangeExamTitle: (title: string) => void;
  durationInput: string;
  onChangeDurationInput: (val: string) => void;
  onCommitDuration: () => void;
}

export const BlueprintStandardBar: React.FC<BlueprintStandardBarProps> = ({
  examStandard,
  onChangeExamStandard,
  partNumberingMode,
  onChangePartNumberingMode,
  examTitle,
  onChangeExamTitle,
  durationInput,
  onChangeDurationInput,
  onCommitDuration,
}) => (
  <div className="space-y-4">
    <div className="p-3.5 rounded-xl bg-teal-50/40 border border-teal-200/80 space-y-2.5">
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-3">
        <div className="lg:col-span-2 space-y-1.5">
          <span className="text-xs font-bold text-slate-800 block">Chuẩn đề thi &amp; Quy cách Phiếu OMR:</span>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-1.5">
            {[
              { id: 'UNIVERSITY_ABCD' as ExamStandardMode, tid: 'aigen-blueprint-standard-university-btn', title: 'OMR A–D + Tự luận', sub: 'ĐH / Phổ thông' },
              { id: 'THPT_2025' as ExamStandardMode, tid: 'aigen-blueprint-standard-thpt2025-btn', title: 'Bộ GD&ĐT 2025', sub: 'ABCD + Đ/S + Số 4 ký tự' },
              { id: 'GENERAL_PAPER' as ExamStandardMode, tid: 'aigen-blueprint-standard-paper-btn', title: 'Làm trên giấy', sub: 'Mặc định tắt OMR' },
            ].map((stdOpt) => (
              <button
                key={stdOpt.id}
                data-testid={stdOpt.tid}
                type="button"
                onClick={() => onChangeExamStandard(stdOpt.id)}
                className={`px-3 py-2 rounded-xl border text-left transition-all cursor-pointer ${
                  examStandard === stdOpt.id
                    ? 'bg-white border-[#008689] text-[#006d70] ring-1 ring-[#008689]/30 shadow-sm'
                    : 'bg-white/70 border-slate-200 text-slate-700 hover:border-[#008689]/50'
                }`}
              >
                <div className="text-xs font-bold leading-tight">{stdOpt.title}</div>
                <div className="text-xs text-slate-500 mt-0.5">{stdOpt.sub}</div>
              </button>
            ))}
          </div>
        </div>

        <div className="space-y-1.5">
          <span className="text-xs font-bold text-slate-800 block">Đánh số câu khi tách Phần II:</span>
          <div className="grid grid-cols-2 gap-1.5">
            <button
              data-testid="aigen-blueprint-numbering-restart-btn"
              type="button"
              onClick={() => onChangePartNumberingMode('restart')}
              className={`px-3 py-2 rounded-xl border text-left transition-all cursor-pointer ${
                partNumberingMode === 'restart'
                  ? 'bg-white border-[#008689] text-[#006d70] ring-1 ring-[#008689]/30 shadow-sm'
                  : 'bg-white/70 border-slate-200 text-slate-700 hover:border-[#008689]/50'
              }`}
            >
              <div className="text-xs font-bold">Từ Câu 1</div>
              <div className="text-xs text-slate-500">Khớp OMR</div>
            </button>
            <button
              data-testid="aigen-blueprint-numbering-continuous-btn"
              type="button"
              onClick={() => onChangePartNumberingMode('continuous')}
              className={`px-3 py-2 rounded-xl border text-left transition-all cursor-pointer ${
                partNumberingMode === 'continuous'
                  ? 'bg-white border-[#008689] text-[#006d70] ring-1 ring-[#008689]/30 shadow-sm'
                  : 'bg-white/70 border-slate-200 text-slate-700 hover:border-[#008689]/50'
              }`}
            >
              <div className="text-xs font-bold">Nối tiếp</div>
              <div className="text-xs text-slate-500">Câu 1 → Cuối</div>
            </button>
          </div>
        </div>
      </div>
    </div>

    <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
      <div className="sm:col-span-2">
        <label className="block text-xs font-semibold text-slate-700 mb-1">Tiêu đề / Tên bài thi:</label>
        <input
          data-testid="aigen-blueprint-title-input"
          type="text"
          value={examTitle}
          onChange={(e) => onChangeExamTitle(e.target.value)}
          className="w-full h-9 px-3 rounded-xl border border-slate-300 text-xs font-medium focus:outline-none focus:border-[#008689]"
          placeholder="Ví dụ: Đề thi Kết thúc Học phần - Học kỳ I"
        />
      </div>
      <div>
        <label className="block text-xs font-semibold text-slate-700 mb-1">Thời gian làm bài (phút):</label>
        <input
          data-testid="aigen-blueprint-duration-input"
          type="number"
          min={1}
          max={360}
          value={durationInput}
          onChange={(e) => onChangeDurationInput(e.target.value)}
          onBlur={onCommitDuration}
          placeholder="VD: 15, 45, 90..."
          className="w-full h-9 px-3 rounded-xl border border-slate-300 text-xs font-medium focus:outline-none focus:border-[#008689]"
        />
      </div>
    </div>
  </div>
);
