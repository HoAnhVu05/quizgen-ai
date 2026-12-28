import React from 'react';

interface MoodleXmlExportOptionsProps {
  trueFalseMode: 'cloze' | 'split';
  onChange: (mode: 'cloze' | 'split') => void;
}

export const MoodleXmlExportOptions: React.FC<MoodleXmlExportOptionsProps> = ({
  trueFalseMode,
  onChange,
}) => (
  <div className="space-y-2 pt-2 border-t border-slate-200/80">
    <div className="font-semibold text-slate-800 text-xs">Cách xuất câu Đúng / Sai nhiều mệnh đề:</div>
    <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5">
      <button
        type="button"
        data-testid="qbank-export-modal-moodle-tf-cloze-btn"
        onClick={() => onChange('cloze')}
        className={`px-2.5 py-2 rounded-lg text-xs font-semibold border text-left cursor-pointer ${
          trueFalseMode === 'cloze'
            ? 'bg-teal-50 border-[#008689] text-[#006d70]'
            : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-50'
        }`}
      >
        <div>Gộp Cloze (1 câu đủ 4 ý)</div>
        <div className="text-[10px] text-slate-500 font-normal">Giữ nguyên ngữ cảnh chung</div>
      </button>
      <button
        type="button"
        data-testid="qbank-export-modal-moodle-tf-split-btn"
        onClick={() => onChange('split')}
        className={`px-2.5 py-2 rounded-lg text-xs font-semibold border text-left cursor-pointer ${
          trueFalseMode === 'split'
            ? 'bg-teal-50 border-[#008689] text-[#006d70]'
            : 'bg-white border-slate-200 text-slate-600 hover:bg-slate-50'
        }`}
      >
        <div>Tách từng câu True/False</div>
        <div className="text-[10px] text-slate-500 font-normal">Mỗi mệnh đề thành 1 câu riêng</div>
      </button>
    </div>
    <div className="text-[11px] text-[#006d70] bg-teal-50/70 border border-teal-200 rounded-lg px-2.5 py-2 leading-relaxed">
      <strong>Hướng dẫn nạp lên courses.ut.edu.vn:</strong> Vào Khóa học &rarr; Ngân hàng câu hỏi &rarr; Nhập (Import) &rarr; chọn <strong>Moodle XML format</strong> &rarr; tải tệp .xml lên.
    </div>
  </div>
);
