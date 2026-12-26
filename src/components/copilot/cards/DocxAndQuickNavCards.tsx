import React, { useState } from 'react';
import { ArrowRight, Compass, Download, Printer } from 'lucide-react';
import { ScreenId } from '../../../types';
import { downloadQuestionsAsDocx, quickPrintQuestions } from '../copilotExportHelpers';
import type { ExportDocxActionData, NavigateActionData } from '../../QuantaMarkdownRenderer';

export const DocxExportCard: React.FC<{ data: ExportDocxActionData }> = ({ data }) => {
  const [isDownloading, setIsDownloading] = useState(false);
  const title = data.title || 'Đề Thi Quanta Copilot';
  const questions = data.questions || [];
  const count = data.questionCount || questions.length;
  const isPdf = data.format === 'pdf' || data.fileName?.toLowerCase().endsWith('.pdf');
  const isBundle = data.format === 'zip' || data.format === 'bundle' || data.fileName?.toLowerCase().endsWith('.zip');
  const fileLabel = isPdf ? 'Tệp PDF (.pdf)' : isBundle ? 'Gói đề (.zip)' : 'Word (.docx)';
  const subtitleLabel = isPdf
    ? `Tệp PDF chuẩn A4 kèm Đáp án & OMR (${count} câu)`
    : isBundle
    ? `Gói khảo thí (.zip) đầy đủ (${count} câu)`
    : `File Word (.docx) chuẩn A4 (${count} câu)`;

  const handleDownload = async () => {
    setIsDownloading(true);
    try {
      await downloadQuestionsAsDocx(title, questions, data.downloadUrl, data.fileName);
    } finally {
      setIsDownloading(false);
    }
  };

  return (
    <div className="my-3 p-3.5 bg-teal-50/60 border border-teal-200 rounded-2xl shadow-sm text-slate-800 space-y-2.5">
      <div className="flex items-center gap-2">
        <div className="w-7 h-7 rounded-lg bg-[#008689] text-white flex items-center justify-center shrink-0">
          <Download className="w-4 h-4" />
        </div>
        <div>
          <h4 className="text-xs font-bold text-slate-900">{title}</h4>
          <p className="text-xs text-[#006d70]">{subtitleLabel}</p>
        </div>
      </div>
      <div className="grid grid-cols-2 gap-2">
        <button
          type="button"
          data-testid="markdown-export-download-btn"
          onClick={() => void handleDownload()}
          disabled={isDownloading}
          className="h-9 px-3 bg-[#008689] hover:bg-[#006d70] text-white font-bold text-xs rounded-xl flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-50"
        >
          <Download className="w-3.5 h-3.5" />
          <span>{isDownloading ? 'Đang tải...' : `Tải ${fileLabel}`}</span>
        </button>
        <button
          type="button"
          data-testid="markdown-export-print-btn"
          onClick={() => quickPrintQuestions(title, questions)}
          className="h-9 px-3 bg-white hover:bg-slate-50 border border-teal-200 text-[#008689] font-semibold text-xs rounded-xl flex items-center justify-center gap-1.5 cursor-pointer"
        >
          <Printer className="w-3.5 h-3.5" />
          <span>In nhanh</span>
        </button>
      </div>
    </div>
  );
};

const SCREEN_TITLES: Record<string, string> = {
  upload: 'Bước 1: Kho Giáo Trình & Tài Liệu',
  generate: 'Bước 2: Cấu Hình & Sinh Đề AI',
  review: 'Bước 3: Không Gian Đối Soát & Biên Tập',
  bank: 'Bước 4: Ngân Hàng Đề & Xuất Word/PDF',
  qgroup: 'Hội Nhóm Chuyên Môn Q-Group',
  forum: 'Diễn Đàn Khảo Thí',
  support: 'Trung Tâm Hỗ Trợ & FAQ',
  dashboard: 'Bảng Điều Khiển Học Thuật',
};

export const QuickNavCard: React.FC<{
  data: NavigateActionData;
  onNavigate?: (screen: ScreenId) => void;
}> = ({ data, onNavigate }) => {
  const label = data.label || SCREEN_TITLES[data.targetScreen] || `Chuyển tới ${data.targetScreen}`;
  return (
    <div className="my-2">
      <button
        type="button"
        data-testid="markdown-quicknav-btn"
        onClick={() => onNavigate?.(data.targetScreen)}
        className="w-full h-10 group px-3 bg-teal-50 hover:bg-teal-100 border border-teal-200 rounded-xl flex items-center justify-between text-xs transition-colors shadow-sm cursor-pointer"
      >
        <span className="flex items-center gap-2 min-w-0">
          <span className="w-6 h-6 rounded-lg bg-[#008689] text-white flex items-center justify-center shrink-0">
            <Compass className="w-3.5 h-3.5" />
          </span>
          <span className="font-semibold text-slate-800 truncate">{label}</span>
        </span>
        <ArrowRight className="w-3.5 h-3.5 text-[#008689] group-hover:translate-x-0.5 transition-transform shrink-0" />
      </button>
    </div>
  );
};
