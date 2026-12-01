import React from 'react';
import { ExamVariantQuestion } from './types';

interface DynamicOmrPreviewProps {
  questions: ExamVariantQuestion[];
  examCode: string;
}

export const DynamicOmrPreview: React.FC<DynamicOmrPreviewProps> = ({ questions, examCode }) => {
  if (questions.length === 0) {
    return (
      <div className="py-8 text-center text-xs text-slate-400">
        Chưa có câu hỏi để hiển thị phiếu OMR
      </div>
    );
  }

  const indexedQuestions = questions.map((q, idx) => ({ q, origIdx: idx }));
  const scorableItems = indexedQuestions.filter(({ q }) => (q.questionType || 'SINGLE_CHOICE') !== 'ESSAY');
  const essayItems = indexedQuestions.filter(({ q }) => (q.questionType || 'SINGLE_CHOICE') === 'ESSAY');

  if (scorableItems.length === 0) {
    return (
      <div className="p-4 rounded-xl bg-rose-50/70 border border-rose-200 text-xs text-rose-900 space-y-1 text-center">
        <div className="font-bold">Đề thi Tự luận hoàn toàn ({essayItems.length} câu)</div>
        <p className="text-[11px] text-rose-700">
          Không sử dụng Phiếu tô OMR — thí sinh trình bày bài làm trực tiếp trên giấy thi tự luận.
        </p>
      </div>
    );
  }

  const hasMultiPart = scorableItems.some(
    ({ q }) =>
      q.questionType === 'TRUE_FALSE_GROUP' ||
      q.questionType === 'SHORT_ANSWER' ||
      q.questionType === 'MATCHING' ||
      q.questionType === 'MULTIPLE_RESPONSE' ||
      (q.statements && q.statements.length > 0)
  );

  return (
    <div className="space-y-2.5">
      <div className="flex flex-wrap items-center justify-between gap-1.5 text-[10px] text-slate-500 bg-slate-50 px-2.5 py-1.5 rounded-lg border border-slate-200">
        <span className="font-semibold text-slate-700">
          {hasMultiPart ? 'OMR Bộ GD&ĐT 2025 (Chỉ phần tô máy)' : `OMR Trắc nghiệm • Mã ${examCode}`}
        </span>
        <span>{scorableItems.length} câu tô</span>
      </div>

      {essayItems.length > 0 && (
        <div className="p-2 rounded-lg bg-rose-50/70 border border-rose-200 text-[11px] text-rose-800">
          <strong>Đề thi kết hợp:</strong> Phiếu OMR giữ nguyên cho {scorableItems.length} câu trắc nghiệm/điền đáp án;{' '}
          {essayItems.length} câu Tự luận ({essayItems.map((e) => `Câu ${e.origIdx + 1}`).join(', ')}) đã tách riêng làm trên giấy thi.
        </div>
      )}

      <div className="space-y-2 max-h-[360px] overflow-y-auto pr-1">
        {scorableItems.map(({ q, origIdx: i }) => {
          const qType = q.questionType || 'SINGLE_CHOICE';

          if (qType === 'TRUE_FALSE_GROUP' || (q.statements && q.statements.length > 0)) {
            const stmts = q.statements && q.statements.length > 0
              ? q.statements
              : [{ label: 'a' }, { label: 'b' }, { label: 'c' }, { label: 'd' }];
            return (
              <div
                key={q.id || i}
                className="p-2.5 rounded-lg bg-emerald-50/40 border border-emerald-200 text-xs space-y-1.5"
              >
                <div className="flex items-center justify-between">
                  <span className="font-bold text-slate-800">Câu {i + 1}.</span>
                  <span className="text-[10px] font-bold text-emerald-700 bg-emerald-100 px-1.5 py-0.5 rounded">
                    Đúng / Sai (Đ / S)
                  </span>
                </div>
                <div className="grid grid-cols-2 gap-1.5">
                  {stmts.map((s: any, sIdx: number) => (
                    <div
                      key={s.id || sIdx}
                      className="flex items-center justify-between bg-white px-2 py-1 rounded border border-slate-200"
                    >
                      <span className="font-bold text-slate-700 text-[11px]">
                        {s.label || String.fromCharCode(97 + sIdx)})
                      </span>
                      <div className="flex items-center gap-1">
                        <span className="w-4 h-4 rounded-full border border-emerald-500 text-[9px] font-bold flex items-center justify-center text-emerald-700 bg-white">
                          Đ
                        </span>
                        <span className="w-4 h-4 rounded-full border border-rose-400 text-[9px] font-bold flex items-center justify-center text-rose-700 bg-white">
                          S
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            );
          }

          if (qType === 'SHORT_ANSWER') {
            return (
              <div
                key={q.id || i}
                className="p-2.5 rounded-lg bg-amber-50/50 border border-amber-200 text-xs flex items-center justify-between gap-2"
              >
                <div>
                  <span className="font-bold text-slate-800">Câu {i + 1}.</span>
                  <span className="ml-1.5 text-[10px] font-semibold text-amber-800">
                    Trả lời ngắn (- , 0–9)
                  </span>
                </div>
                <div className="flex items-center gap-1 shrink-0">
                  {[0, 1, 2, 3].map((slot) => (
                    <span
                      key={slot}
                      className="w-5 h-5 rounded border border-amber-400 bg-white text-[10px] font-mono text-slate-400 flex items-center justify-center"
                    >
                      _
                    </span>
                  ))}
                </div>
              </div>
            );
          }

          if (qType === 'MATCHING') {
            const pairCount = (q.matchingPairs || []).length || 4;
            return (
              <div
                key={q.id || i}
                className="p-2.5 rounded-lg bg-cyan-50/40 border border-cyan-200 text-xs space-y-1.5"
              >
                <div className="flex items-center justify-between">
                  <span className="font-bold text-slate-800">Câu {i + 1}.</span>
                  <span className="text-[10px] font-bold text-cyan-800 bg-cyan-100 px-1.5 py-0.5 rounded">
                    Ghép đôi Cột A – B
                  </span>
                </div>
                <div className="grid grid-cols-2 gap-1.5">
                  {Array.from({ length: pairCount }).map((_, pIdx) => (
                    <div
                      key={pIdx}
                      className="flex items-center justify-between bg-white px-2 py-1 rounded border border-slate-200"
                    >
                      <span className="font-bold text-[11px] text-slate-700">{pIdx + 1}-</span>
                      <div className="flex items-center gap-0.5">
                        {['A', 'B', 'C', 'D'].map((lbl) => (
                          <span
                            key={lbl}
                            className="w-3.5 h-3.5 rounded-full border border-slate-400 text-[8px] font-bold flex items-center justify-center text-slate-600"
                          >
                            {lbl}
                          </span>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            );
          }

          if (qType === 'ESSAY') {
            return (
              <div
                key={q.id || i}
                className="p-2.5 rounded-lg bg-rose-50/40 border border-rose-200 text-xs flex items-center justify-between"
              >
                <span className="font-bold text-slate-800">Câu {i + 1}.</span>
                <span className="text-[10px] font-semibold text-rose-700 bg-white px-2 py-0.5 rounded border border-rose-200">
                  Tự luận — Làm bài trên giấy thi
                </span>
              </div>
            );
          }

          const optLabels =
            q.options && q.options.length > 0
              ? q.options.map((o) => o.label)
              : ['A', 'B', 'C', 'D'];

          return (
            <div
              key={q.id || i}
              className="flex items-center justify-between p-2 rounded-lg bg-slate-50 border border-slate-200 text-xs"
            >
              <div className="flex items-center gap-1.5">
                <span className="font-bold text-slate-700 w-7">{i + 1}.</span>
                {qType === 'MULTIPLE_RESPONSE' && (
                  <span className="text-[9px] font-bold px-1 py-0.5 rounded bg-indigo-100 text-indigo-700">
                    Nhiều ý
                  </span>
                )}
              </div>
              <div className="flex items-center gap-1.5">
                {optLabels.slice(0, 6).map((lbl) => (
                  <span
                    key={lbl}
                    className={`w-5 h-5 border border-slate-400 text-[10px] font-bold flex items-center justify-center text-slate-600 bg-white ${
                      qType === 'MULTIPLE_RESPONSE' ? 'rounded' : 'rounded-full'
                    }`}
                  >
                    {lbl}
                  </span>
                ))}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
