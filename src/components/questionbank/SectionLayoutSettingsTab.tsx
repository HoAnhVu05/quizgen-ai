import React from 'react';
import { Shuffle } from 'lucide-react';
import { ExamStandardMode } from '../../types/examBlueprint';
import { CustomExamPaperConfig, ShuffleMode } from '../../types/examPaperConfig';

interface SectionLayoutSettingsTabProps {
  draftExamStandard: ExamStandardMode;
  setDraftExamStandard: (s: ExamStandardMode) => void;
  draftPaperConfig: CustomExamPaperConfig;
  setDraftPaperConfig: React.Dispatch<React.SetStateAction<CustomExamPaperConfig>>;
  totalPoints: number;
  onDistribute10Points: () => void;
}

export const SectionLayoutSettingsTab: React.FC<SectionLayoutSettingsTabProps> = ({
  draftExamStandard,
  setDraftExamStandard,
  draftPaperConfig,
  setDraftPaperConfig,
  totalPoints,
  onDistribute10Points,
}) => (
  <div className="space-y-4 text-xs">
    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
      <div className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/60 space-y-2">
        <span className="font-bold text-slate-800 block">Thứ tự các Phần khi Xem trước &amp; Xuất PDF/Word:</span>
        <div className="grid grid-cols-2 gap-2">
          <button
            data-testid="qbank-struct-order-auto-btn"
            type="button"
            onClick={() => setDraftPaperConfig((prev) => ({ ...prev, customSectionOrder: false }))}
            className={`p-2.5 rounded-lg border text-left cursor-pointer ${
              !draftPaperConfig.customSectionOrder
                ? 'bg-white border-[#008689] text-[#006d70] font-bold shadow-sm'
                : 'bg-white/60 border-slate-200 text-slate-600'
            }`}
          >
            Tự động chuẩn OMR
            <span className="block text-xs font-normal text-slate-500 mt-0.5">OMR trước, Tự luận sau</span>
          </button>
          <button
            data-testid="qbank-struct-order-custom-btn"
            type="button"
            onClick={() => setDraftPaperConfig((prev) => ({ ...prev, customSectionOrder: true }))}
            className={`p-2.5 rounded-lg border text-left cursor-pointer ${
              draftPaperConfig.customSectionOrder
                ? 'bg-white border-[#008689] text-[#006d70] font-bold shadow-sm'
                : 'bg-white/60 border-slate-200 text-slate-600'
            }`}
          >
            Theo thứ tự tự xếp
            <span className="block text-xs font-normal text-slate-500 mt-0.5">Giữ vị trí vừa đổi ↑/↓</span>
          </button>
        </div>
      </div>

      <div className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/60 space-y-2">
        <label className="font-bold text-slate-800 flex items-center gap-1.5">
          <Shuffle className="w-3.5 h-3.5 text-[#008689]" /> Chế độ trộn khi tạo nhiều Mã đề:
        </label>
        <select
          data-testid="qbank-struct-shuffle-mode-select"
          value={draftPaperConfig.shuffleMode}
          onChange={(e) => setDraftPaperConfig((prev) => ({ ...prev, shuffleMode: e.target.value as ShuffleMode }))}
          className="w-full h-9 px-3 rounded-lg border border-slate-300 bg-white font-semibold"
        >
          <option value="shuffle_all">Trộn cả thứ tự câu hỏi + đáp án A–D</option>
          <option value="options_only">Giữ thứ tự câu hỏi, chỉ trộn đáp án A–D</option>
          <option value="keep_order">Giữ nguyên 100% thứ tự câu &amp; đáp án gốc</option>
        </select>
      </div>
    </div>

    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
      <div className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/60 space-y-2">
        <label className="font-bold text-slate-800 block">Chuẩn Định dạng &amp; Phiếu OMR:</label>
        <select
          data-testid="qbank-struct-standard-select"
          value={draftExamStandard}
          onChange={(e) => setDraftExamStandard(e.target.value as ExamStandardMode)}
          className="w-full h-9 px-3 rounded-lg border border-slate-300 bg-white font-semibold"
        >
          <option value="UNIVERSITY_ABCD">Đại học / Trắc nghiệm OMR A–B–C–D</option>
          <option value="THPT_2025">Chuẩn Bộ GD&amp;ĐT 2025 (Đ/S &amp; Số 4–6 ký tự)</option>
          <option value="GENERAL_PAPER">Đề Tự luận / Làm bài trên giấy (Không OMR)</option>
        </select>
      </div>

      <div className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/60 space-y-2">
        <span className="font-bold text-slate-800 block">Thang điểm trên đề thi:</span>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <label className="inline-flex items-center gap-2 font-semibold text-slate-700 cursor-pointer">
            <input
              data-testid="qbank-struct-show-points-checkbox"
              type="checkbox"
              checked={Boolean(draftPaperConfig.showPoints)}
              onChange={(e) => setDraftPaperConfig((prev) => ({ ...prev, showPoints: e.target.checked }))}
              className="rounded accent-[#008689]"
            />
            <span>Hiện điểm cạnh câu ({totalPoints}đ)</span>
          </label>
          <button
            data-testid="qbank-struct-equal-10pts-btn"
            type="button"
            onClick={onDistribute10Points}
            className="h-8 px-3 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-bold cursor-pointer"
          >
            Chia đều thang 10
          </button>
        </div>
      </div>
    </div>

    <div className="p-4 rounded-xl border border-slate-200 bg-slate-50/60 space-y-3">
      <span className="font-bold text-slate-800 block">
        Tùy biến chữ Header, Banner Phần I/II &amp; Chân trang A4 (để trống = tự động):
      </span>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <div>
          <label className="font-semibold text-slate-600 block mb-1">Banner Phần I (OMR):</label>
          <input
            data-testid="qbank-struct-part1-title-input"
            type="text"
            value={draftPaperConfig.part1Title || ''}
            onChange={(e) => setDraftPaperConfig((prev) => ({ ...prev, part1Title: e.target.value }))}
            placeholder="VD: PHẦN I: TRẮC NGHIỆM KHÁCH QUAN..."
            className="w-full h-9 px-2.5 rounded-lg border border-slate-300 bg-white font-semibold"
          />
        </div>
        <div>
          <label className="font-semibold text-slate-600 block mb-1">Banner Phần II (Tự luận):</label>
          <input
            data-testid="qbank-struct-part2-title-input"
            type="text"
            value={draftPaperConfig.part2Title || ''}
            onChange={(e) => setDraftPaperConfig((prev) => ({ ...prev, part2Title: e.target.value }))}
            placeholder="VD: PHẦN II: TỰ LUẬN & BÀI TẬP..."
            className="w-full h-9 px-2.5 rounded-lg border border-slate-300 bg-white font-semibold"
          />
        </div>
        <div>
          <label className="font-semibold text-slate-600 block mb-1">Nhãn Họ tên thí sinh:</label>
          <input
            data-testid="qbank-struct-stu-name-input"
            type="text"
            value={draftPaperConfig.studentNameLabel || ''}
            onChange={(e) => setDraftPaperConfig((prev) => ({ ...prev, studentNameLabel: e.target.value }))}
            placeholder="VD: Họ và tên sinh viên:"
            className="w-full h-9 px-2.5 rounded-lg border border-slate-300 bg-white"
          />
        </div>
        <div>
          <label className="font-semibold text-slate-600 block mb-1">Nhãn Mã số &amp; Hộp Mã đề:</label>
          <div className="grid grid-cols-2 gap-2">
            <input
              data-testid="qbank-struct-stu-id-input"
              type="text"
              value={draftPaperConfig.studentIdLabel || ''}
              onChange={(e) => setDraftPaperConfig((prev) => ({ ...prev, studentIdLabel: e.target.value }))}
              placeholder="MSSV:"
              className="h-9 px-2.5 rounded-lg border border-slate-300 bg-white"
            />
            <input
              data-testid="qbank-struct-code-label-input"
              type="text"
              value={draftPaperConfig.codeLabel || ''}
              onChange={(e) => setDraftPaperConfig((prev) => ({ ...prev, codeLabel: e.target.value }))}
              placeholder="MÃ ĐỀ:"
              className="h-9 px-2.5 rounded-lg border border-slate-300 bg-white"
            />
          </div>
        </div>
      </div>
      <div>
        <label className="font-semibold text-slate-600 block mb-1">Ghi chú cuối tờ đề (Footer):</label>
        <input
          data-testid="qbank-struct-footer-note-input"
          type="text"
          value={draftPaperConfig.footerNote || ''}
          onChange={(e) => setDraftPaperConfig((prev) => ({ ...prev, footerNote: e.target.value }))}
          placeholder="VD: — HẾT (Sinh viên được sử dụng tài liệu giấy) —"
          className="w-full h-9 px-2.5 rounded-lg border border-slate-300 bg-white font-semibold"
        />
      </div>
    </div>
  </div>
);
