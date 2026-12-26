import React, { useState } from 'react';
import { BookOpen, Check, CheckCircle2, ChevronDown, ChevronUp, Download, FileQuestion, Printer } from 'lucide-react';
import { ScreenId } from '../../../types';
import { downloadQuestionsAsDocx, quickPrintQuestions } from '../copilotExportHelpers';
import type { ImportExamActionData } from '../../QuantaMarkdownRenderer';

/** Compact, collapsible exam import card */
export const ExamImportCard: React.FC<{
  data: ImportExamActionData;
  onImportExam?: (data: ImportExamActionData, targetScreen?: ScreenId) => Promise<boolean> | void;
  onNavigate?: (screen: ScreenId) => void;
}> = ({ data, onImportExam, onNavigate }) => {
  const [isImporting, setIsImporting] = useState<string | null>(null);
  const [isImported, setIsImported] = useState(false);
  const [isExpanded, setIsExpanded] = useState(false);

  const questions = data.questions || [];
  const title = data.title || 'Bộ Đề Khảo Thí Quanta AI';

  const handleImport = async (targetScreen: ScreenId) => {
    setIsImporting(targetScreen);
    try {
      if (onImportExam) await onImportExam(data, targetScreen);
      else onNavigate?.(targetScreen);
      setIsImported(true);
    } catch (e) {
      console.error('Lỗi khi nạp đề thi từ Quanta:', e);
    } finally {
      setIsImporting(null);
    }
  };

  return (
    <div className="my-3 p-3.5 bg-gradient-to-br from-indigo-50 via-purple-50/50 to-pink-50/40 border border-indigo-200/90 rounded-2xl shadow-sm text-slate-800 space-y-2.5">
      <div className="flex items-center justify-between gap-2 pb-2 border-b border-indigo-200/70">
        <div className="flex items-center gap-2 min-w-0">
          <div className="w-7 h-7 rounded-lg bg-indigo-600 text-white flex items-center justify-center shrink-0">
            <BookOpen className="w-4 h-4" />
          </div>
          <div className="min-w-0">
            <h4 className="text-xs font-bold text-slate-900 truncate">{title}</h4>
            <span className="text-[11px] text-indigo-700">{questions.length} câu hỏi chuẩn cấu trúc</span>
          </div>
        </div>
        {questions.length > 2 && (
          <button
            type="button"
            data-testid="markdown-import-toggle-expand-btn"
            onClick={() => setIsExpanded((p) => !p)}
            className="px-2.5 py-1 rounded-lg border border-indigo-200 bg-white hover:bg-indigo-50 text-[11px] font-semibold text-indigo-700 inline-flex items-center gap-1 shrink-0 cursor-pointer"
          >
            {isExpanded ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
            <span>{isExpanded ? 'Thu gọn' : `Xem tất cả (${questions.length})`}</span>
          </button>
        )}
      </div>

      <div className="space-y-1.5 max-h-56 overflow-y-auto pr-1">
        {(isExpanded ? questions : questions.slice(0, 2)).map((q, idx) => (
          <div key={idx} className="bg-white p-2.5 rounded-xl border border-indigo-100 text-xs space-y-1">
            <div className="flex items-center justify-between gap-1">
              <span className="font-bold text-indigo-900">Câu {idx + 1}:</span>
              <span className="px-1.5 py-0.5 bg-indigo-50 border border-indigo-200 text-indigo-700 rounded text-[10px] font-semibold">
                {q.bloomLevel || 'Thông hiểu'}
              </span>
            </div>
            <p className="text-slate-700">{q.question}</p>
            {q.correctAnswerId && (
              <div className="text-[11px] text-emerald-700 font-semibold flex items-center gap-1">
                <Check className="w-3 h-3" />
                <span>Đáp án: {q.correctAnswerId}</span>
              </div>
            )}
          </div>
        ))}
        {!isExpanded && questions.length > 2 && (
          <p className="text-[11px] text-indigo-600 font-medium text-center py-0.5">
            …và còn {questions.length - 2} câu hỏi nữa
          </p>
        )}
      </div>

      {!isImported ? (
        <div className="space-y-2">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
            <button
              type="button"
              data-testid="markdown-import-bank-btn"
              onClick={() => void handleImport('bank')}
              disabled={Boolean(isImporting)}
              className="py-2 px-3 bg-gradient-to-r from-indigo-600 to-purple-600 hover:brightness-105 text-white font-bold text-xs rounded-xl shadow-sm transition-all flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-50"
            >
              <Printer className="w-3.5 h-3.5" />
              <span>{isImporting === 'bank' ? 'Đang nạp...' : '🚀 Nạp Vào Bước 4 (In Đề)'}</span>
            </button>
            <button
              type="button"
              data-testid="markdown-import-review-btn"
              onClick={() => void handleImport('review')}
              disabled={Boolean(isImporting)}
              className="py-2 px-3 bg-white hover:bg-indigo-50 border border-indigo-300 text-indigo-700 font-bold text-xs rounded-xl transition-colors flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-50"
            >
              <FileQuestion className="w-3.5 h-3.5" />
              <span>{isImporting === 'review' ? 'Đang nạp...' : '📝 Nạp Vào Bước 3 (Duyệt)'}</span>
            </button>
          </div>
          <div className="grid grid-cols-2 gap-2">
            <button
              type="button"
              data-testid="markdown-import-docx-btn"
              onClick={() => void downloadQuestionsAsDocx(title, questions)}
              className="py-1.5 px-2.5 bg-emerald-600 hover:bg-emerald-700 text-white font-semibold text-xs rounded-xl flex items-center justify-center gap-1.5 cursor-pointer"
            >
              <Download className="w-3.5 h-3.5" />
              <span>📄 Xuất Word (.docx)</span>
            </button>
            <button
              type="button"
              data-testid="markdown-import-print-btn"
              onClick={() => quickPrintQuestions(title, questions)}
              className="py-1.5 px-2.5 bg-white hover:bg-slate-50 border border-slate-200 text-slate-700 font-semibold text-xs rounded-xl flex items-center justify-center gap-1.5 cursor-pointer"
            >
              <Printer className="w-3.5 h-3.5" />
              <span>🖨️ In nhanh</span>
            </button>
          </div>
        </div>
      ) : (
        <div className="py-2 px-3 bg-emerald-500 text-white font-bold text-xs rounded-xl flex items-center justify-center gap-1.5">
          <CheckCircle2 className="w-4 h-4" />
          <span>Đã nạp bộ đề vào hệ thống!</span>
        </div>
      )}
    </div>
  );
};
