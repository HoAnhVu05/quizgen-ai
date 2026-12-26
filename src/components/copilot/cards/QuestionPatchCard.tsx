import React, { useState } from 'react';
import { CheckCheck, CheckCircle2, Sparkles, Wand2 } from 'lucide-react';
import type { PatchQuestionActionData } from '../../QuantaMarkdownRenderer';

export const QuestionPatchCard: React.FC<{
  data: PatchQuestionActionData;
  onPatchQuestion?: (data: PatchQuestionActionData) => Promise<boolean> | void;
}> = ({ data, onPatchQuestion }) => {
  const [isApplying, setIsApplying] = useState(false);
  const [isApplied, setIsApplied] = useState(Boolean(data?.autoExecute));
  const patch = data.patch || {};

  const handleApply = async () => {
    setIsApplying(true);
    try {
      if (onPatchQuestion) await onPatchQuestion(data);
      setIsApplied(true);
    } catch (err) {
      console.error('Lỗi khi áp dụng bản vá câu hỏi:', err);
    } finally {
      setIsApplying(false);
    }
  };

  return (
    <div className="my-3 p-3.5 bg-gradient-to-br from-emerald-50 via-teal-50/40 to-cyan-50/60 border border-emerald-300/80 rounded-2xl shadow-sm text-slate-800 space-y-2.5">
      <div className="flex items-center justify-between pb-2 border-b border-emerald-200/70 gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <div className="w-7 h-7 rounded-lg bg-emerald-600 text-white flex items-center justify-center shrink-0">
            <Wand2 className="w-4 h-4" />
          </div>
          <div className="min-w-0">
            <h4 className="text-xs font-bold text-slate-900">Đề Xuất Tinh Chỉnh Câu Hỏi</h4>
            <span className="text-[11px] text-emerald-700">Quanta Butler điều phối sửa trực tiếp</span>
          </div>
        </div>
        <span className="px-2 py-0.5 bg-white text-emerald-800 border border-emerald-200 rounded-full text-[10px] font-mono font-bold truncate max-w-[120px]">
          {data.questionId || 'Active'}
        </span>
      </div>

      <div className="space-y-2 text-xs">
        {data.diffSummary && (
          <div className="bg-white p-2.5 rounded-xl border border-teal-200 text-slate-800 font-medium flex items-start gap-1.5">
            <Sparkles className="w-3.5 h-3.5 text-[#008689] shrink-0 mt-0.5" />
            <span>{data.diffSummary}</span>
          </div>
        )}
        <div className="bg-white p-2.5 rounded-xl border border-slate-200 space-y-2">
          {patch.question && (
            <div>
              <span className="text-xs font-bold text-slate-500 uppercase block mb-0.5">Câu hỏi mới:</span>
              <p className="text-slate-800 font-semibold">{patch.question}</p>
            </div>
          )}
          {patch.correctAnswerId && (
            <div className="flex items-center gap-2">
              <span className="text-xs font-bold text-slate-500">Đáp án đúng:</span>
              <span className="px-2 py-0.5 bg-emerald-500 text-white font-bold rounded-md">
                Phương án {patch.correctAnswerId}
              </span>
            </div>
          )}
          {patch.bloomLevel && (
            <div className="flex items-center gap-2">
              <span className="text-xs font-bold text-slate-500">Bloom:</span>
              <span className="px-2 py-0.5 bg-sky-50 text-sky-800 border border-sky-200 font-semibold rounded-md">
                {patch.bloomLevel}
              </span>
            </div>
          )}
          {patch.explanation && (
            <div>
              <span className="text-xs font-bold text-slate-500 block mb-0.5">Lời giải:</span>
              <p className="text-slate-600 italic bg-slate-50 p-2 rounded-lg border border-slate-200">{patch.explanation}</p>
            </div>
          )}
        </div>

        {!isApplied ? (
          <button
            type="button"
            data-testid="markdown-patch-apply-btn"
            onClick={() => void handleApply()}
            disabled={isApplying}
            className="w-full py-2 px-3 bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-xs rounded-xl shadow-sm transition-colors flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-50"
          >
            <CheckCheck className="w-4 h-4" />
            <span>{isApplying ? 'Đang cập nhật...' : 'Xác Nhận Áp Dụng Thay Đổi (1-Chạm)'}</span>
          </button>
        ) : (
          <div className="p-2.5 bg-emerald-50 border border-emerald-200 rounded-xl text-emerald-900 flex items-center justify-between text-xs font-semibold">
            <span className="flex items-center gap-1.5">
              <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
              Đã cập nhật câu hỏi ở Bước 3!
            </span>
            <span className="text-xs text-emerald-800 bg-white px-2 py-0.5 rounded-full border border-emerald-200">Đã đồng bộ</span>
          </div>
        )}
      </div>
    </div>
  );
};
