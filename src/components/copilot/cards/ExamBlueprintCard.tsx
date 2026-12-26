import React, { useState } from 'react';
import { ArrowRight, BookOpen, CheckCircle2, Sliders, Sparkles } from 'lucide-react';
import { ScreenId } from '../../../types';
import type { ExamBlueprintActionData } from '../../QuantaMarkdownRenderer';

export const ExamBlueprintCard: React.FC<{
  data: ExamBlueprintActionData;
  onNavigate?: (screen: ScreenId) => void;
  onAutoGenerateExam?: (blueprint: ExamBlueprintActionData) => void;
}> = ({ data, onNavigate, onAutoGenerateExam }) => {
  const [isProcessing, setIsProcessing] = useState(false);
  const [isDone, setIsDone] = useState(false);
  const [isApplied, setIsApplied] = useState(false);
  const ratio = data.bloomRatio || { know: 30, understand: 40, apply: 20, analyze: 10 };

  const handleStartExamFlow = async () => {
    setIsProcessing(true);
    try {
      if (onAutoGenerateExam) await onAutoGenerateExam(data);
    } finally {
      setIsProcessing(false);
      setIsDone(true);
    }
  };

  const handleSelfCustomize = () => {
    setIsApplied(true);
    try {
      localStorage.setItem('quizgen_pending_exam_blueprint', JSON.stringify({ ...data, createdAt: Date.now() }));
      window.dispatchEvent(new CustomEvent('quizgen_apply_blueprint', { detail: data }));
    } catch {}
    onNavigate?.('generate');
  };

  return (
    <div className="my-3 p-3.5 bg-gradient-to-br from-teal-50/80 via-emerald-50/40 to-cyan-50/70 border border-teal-200 rounded-2xl shadow-sm text-slate-800 space-y-2.5">
      <div className="flex items-center justify-between pb-2 border-b border-teal-200/70">
        <div className="flex items-center gap-2">
          <div className="w-7 h-7 rounded-lg bg-[#008689] text-white flex items-center justify-center shrink-0">
            <Sparkles className="w-4 h-4" />
          </div>
          <div>
            <h4 className="text-xs font-bold text-slate-900">Kế Hoạch Sinh Đề Thi 4 Bước</h4>
            <span className="text-xs text-[#006d70]">Quanta đề xuất ma trận tối ưu</span>
          </div>
        </div>
        <span className="px-2 py-0.5 bg-teal-100 text-[#006d70] rounded-full text-xs font-bold">
          {data.questionCount || 20} câu
        </span>
      </div>

      <div className="space-y-2 text-xs">
        <div className="bg-white p-2.5 rounded-xl border border-teal-200/70 space-y-1.5">
          <div className="flex items-center gap-1.5 text-slate-800">
            <BookOpen className="w-3.5 h-3.5 text-[#008689] shrink-0" />
            <span className="font-semibold truncate">{data.documentName || 'Giáo trình hiện tại'}</span>
          </div>
          {data.chapter && (
            <p className="text-xs text-slate-600 pl-5">
              Phạm vi: <strong className="text-slate-800">{data.chapter}</strong>
            </p>
          )}
          <div className="pt-1.5 space-y-1">
            <div className="flex justify-between text-xs font-semibold text-slate-600">
              <span>Phân bổ Bloom:</span>
              <span>{data.questionCount} câu</span>
            </div>
            <div className="h-2 rounded-full bg-slate-200 flex overflow-hidden">
              <div style={{ width: `${ratio.know || 25}%` }} className="bg-sky-400" title={`Nhận biết: ${ratio.know || 25}%`} />
              <div style={{ width: `${ratio.understand || 25}%` }} className="bg-emerald-400" title={`Thông hiểu: ${ratio.understand || 25}%`} />
              <div style={{ width: `${ratio.apply || 25}%` }} className="bg-amber-400" title={`Vận dụng: ${ratio.apply || 25}%`} />
              <div style={{ width: `${ratio.analyze || 25}%` }} className="bg-rose-400" title={`Phân tích / VDC: ${ratio.analyze || 25}%`} />
            </div>
            <div className="flex justify-between text-[10px] text-slate-600 pt-0.5 flex-wrap gap-1">
              <span className="inline-flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-sky-400" />NB: {ratio.know || 25}%</span>
              <span className="inline-flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-emerald-400" />TH: {ratio.understand || 25}%</span>
              <span className="inline-flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-amber-400" />VD: {ratio.apply || 25}%</span>
              <span className="inline-flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-rose-400" />VDC: {ratio.analyze || 25}%</span>
            </div>
          </div>
        </div>

        {!isDone ? (
          <div className="flex items-center gap-2 pt-0.5">
            <button
              type="button"
              data-testid="markdown-blueprint-start-btn"
              onClick={() => void handleStartExamFlow()}
              disabled={isProcessing}
              className="flex-1 h-9 px-3 bg-[#008689] hover:bg-[#006d70] text-white font-bold text-xs rounded-xl shadow-sm transition-colors flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-50"
            >
              <Sparkles className="w-3.5 h-3.5" />
              <span>{isProcessing ? 'Đang chuẩn bị...' : 'Xác Nhận & Bắt Đầu Sinh Đề Ngay'}</span>
            </button>
            <button
              type="button"
              data-testid="markdown-blueprint-customize-btn"
              onClick={handleSelfCustomize}
              className={`h-9 px-3 border rounded-xl text-xs font-semibold flex items-center gap-1.5 cursor-pointer ${
                isApplied ? 'bg-emerald-50 border-emerald-300 text-emerald-800' : 'bg-white hover:bg-slate-50 border-slate-200 text-slate-700'
              }`}
            >
              {isApplied ? <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" /> : <Sliders className="w-3.5 h-3.5 text-slate-500" />}
              <span>{isApplied ? 'Đã nạp vào Bước 2' : 'Tự chỉnh'}</span>
            </button>
          </div>
        ) : (
          <div className="p-2.5 bg-emerald-50 border border-emerald-200 rounded-xl text-emerald-800 flex items-center justify-between text-xs gap-2">
            <span className="font-bold flex items-center gap-1.5">
              <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
              Đã chuyển sang Kiểm duyệt!
            </span>
            <button
              type="button"
              data-testid="markdown-blueprint-view-review-btn"
              onClick={() => onNavigate?.('review')}
              className="text-xs font-bold text-[#008689] underline flex items-center gap-0.5 cursor-pointer"
            >
              Xem ngay <ArrowRight className="w-3 h-3" />
            </button>
          </div>
        )}
      </div>
    </div>
  );
};
