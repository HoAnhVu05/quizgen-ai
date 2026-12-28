import React from 'react';
import { CheckCircle2, Loader2, XCircle } from 'lucide-react';
import MathRenderer from '../../MathRenderer';

export interface ManualGradeDraft {
  score: string;
  maxScore: number;
  comment: string;
}

interface StudyHistoryReviewPanelProps {
  reviewData: any;
  isStudent: boolean;
  reviewFilter: 'all' | 'wrong' | 'correct' | 'essay' | 'pending';
  setReviewFilter: (v: 'all' | 'wrong' | 'correct' | 'essay' | 'pending') => void;
  reviewQuestionIndex: 'all' | number;
  setReviewQuestionIndex: (v: 'all' | number) => void;
  manualGrades: Record<string, ManualGradeDraft>;
  setManualGrades: React.Dispatch<React.SetStateAction<Record<string, ManualGradeDraft>>>;
  savingManualGrades: boolean;
  onSaveManualGrades: () => void;
}

const isEssayOrManual = (it: any) =>
  String(it?.questionType || '').toUpperCase() === 'ESSAY' ||
  Boolean(it?.manualPending) ||
  !Array.isArray(it?.options) ||
  it.options.length === 0;

export const StudyHistoryReviewPanel: React.FC<StudyHistoryReviewPanelProps> = ({
  reviewData,
  isStudent,
  reviewFilter,
  setReviewFilter,
  reviewQuestionIndex,
  setReviewQuestionIndex,
  manualGrades,
  setManualGrades,
  savingManualGrades,
  onSaveManualGrades,
}) => {
  const items: any[] = reviewData.items || [];
  const hasEssay = items.some(isEssayOrManual);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 p-4 rounded-xl bg-teal-50/60 border border-teal-200">
        <div>
          <div className="font-extrabold text-slate-900 text-sm">{reviewData.title}</div>
          <div className="text-slate-600 mt-0.5">
            {isStudent && reviewData.canViewScore === false
              ? 'Điểm số đang được Giảng viên khóa'
              : `Đúng ${reviewData.correctCount}/${reviewData.totalQuestions} câu`}
          </div>
        </div>
        {!(isStudent && reviewData.canViewScore === false) && (
          <div className="px-4 py-1.5 rounded-xl bg-white border border-teal-200 text-center">
            <div className="text-[10px] font-bold text-teal-700 uppercase">Điểm</div>
            <div className="text-xl font-black text-[#008689]">{reviewData.score}</div>
          </div>
        )}
      </div>

      {isStudent && reviewData.canViewScore === false ? (
        <div className="p-4 rounded-xl bg-amber-50 border border-amber-200 text-amber-900">
          Điểm số và đáp án chi tiết của bài kiểm tra này đang được Giảng viên khóa.
        </div>
      ) : !reviewData.canViewSolutions && isStudent ? (
        <div className="p-4 rounded-xl bg-amber-50 border border-amber-200 text-amber-900">
          Giảng viên đang ẩn đáp án chi tiết (chỉ hiển thị điểm hoặc mở sau khi đóng đề).
        </div>
      ) : (
        <>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-1.5">
              {[
                { id: 'all', label: `Tất cả (${items.length})` },
                { id: 'wrong', label: `Câu sai (${items.filter((i) => !i.isCorrect).length})` },
                { id: 'correct', label: `Câu đúng (${items.filter((i) => i.isCorrect).length})` },
                ...(!isStudent && hasEssay
                  ? [
                      { id: 'essay', label: `Tự luận (${items.filter(isEssayOrManual).length})` },
                      { id: 'pending', label: `Chờ chấm (${items.filter((i) => i.manualPending).length})` },
                    ]
                  : []),
              ].map((f) => (
                <button
                  key={f.id}
                  type="button"
                  data-testid={`study-history-review-filter-${f.id}-btn`}
                  onClick={() => setReviewFilter(f.id as any)}
                  className={`px-3 py-1.5 rounded-xl font-bold cursor-pointer ${
                    reviewFilter === f.id ? 'bg-[#008689] text-white' : 'bg-slate-100 text-slate-600'
                  }`}
                >
                  {f.label}
                </button>
              ))}
            </div>

            <select
              data-testid="study-history-review-question-select"
              value={reviewQuestionIndex === 'all' ? 'all' : String(reviewQuestionIndex)}
              onChange={(e) => setReviewQuestionIndex(e.target.value === 'all' ? 'all' : Number(e.target.value))}
              className="px-3 py-1.5 rounded-xl border border-slate-200 bg-white text-xs font-bold text-slate-700 outline-none focus:border-[#008689] cursor-pointer"
            >
              <option value="all">Lọc theo câu: Tất cả ({items.length} câu)</option>
              {items.map((it, qIdx) => (
                <option key={it.questionId || qIdx} value={String(qIdx)}>
                  Câu {qIdx + 1}{it.questionType === 'ESSAY' ? ' (Tự luận)' : ''}{it.manualPending ? ' · Chờ chấm' : ''}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-2.5">
            {items
              .map((it, origIdx) => ({ ...it, _origIdx: origIdx }))
              .filter((it) => {
                if (reviewQuestionIndex !== 'all' && it._origIdx !== reviewQuestionIndex) return false;
                if (reviewFilter === 'wrong') return !it.isCorrect;
                if (reviewFilter === 'correct') return Boolean(it.isCorrect);
                if (reviewFilter === 'essay') return isEssayOrManual(it);
                if (reviewFilter === 'pending') return Boolean(it.manualPending);
                return true;
              })
              .map((it, idx) => {
                const qid = String(it.questionId || idx);
                const mg = manualGrades[qid];
                const canManualGrade = !isStudent && isEssayOrManual(it);
                return (
                  <div
                    key={qid}
                    className={`p-3.5 rounded-xl border space-y-1.5 ${
                      it.manualPending
                        ? 'bg-amber-50/50 border-amber-200'
                        : it.isCorrect
                        ? 'bg-emerald-50/40 border-emerald-200'
                        : 'bg-rose-50/50 border-rose-200'
                    }`}
                  >
                    <div className="flex items-start gap-2 font-bold text-slate-900">
                      {it.isCorrect ? (
                        <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                      ) : (
                        <XCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                      )}
                      <span>
                        Câu {it._origIdx + 1}: {it.content}
                      </span>
                    </div>
                    <div className="pl-6 space-y-1.5 text-[11px]">
                      <div>
                        <span className="text-slate-500">Đã chọn / Bài làm: </span>
                        <strong className={it.isCorrect ? 'text-emerald-700' : 'text-slate-800 whitespace-pre-wrap'}>
                          {it.chosenAnswer || it.studentAnswer || '(Bỏ trống)'}
                        </strong>
                      </div>
                      {!it.isCorrect && (
                        <div>
                          <span className="text-slate-500">Đáp án đúng / Mẫu: </span>
                          <strong className="text-emerald-700">{it.correctAnswer}</strong>
                        </div>
                      )}
                      {it.aiFeedback && (
                        <div className="p-2 rounded-lg bg-teal-50 border border-teal-200 text-teal-900">
                          <span className="font-bold">
                            {it.manualScore != null ? 'Kết quả chấm' : 'AI chấm theo tiêu chí'}
                            {typeof it.aiEarnedRatio === 'number' && !it.manualPending
                              ? ` (${Math.round(it.aiEarnedRatio * 100)}%)`
                              : ''}
                            :
                          </span>{' '}
                          {it.aiFeedback}
                        </div>
                      )}
                      {it.explanation && (
                        <div className="text-slate-600">
                          Giải thích: <MathRenderer content={it.explanation} inline />
                        </div>
                      )}

                      {canManualGrade && mg && (
                        <div className="mt-2 p-3 rounded-xl bg-white border border-teal-200 space-y-2">
                          {Array.isArray(it.essayRubric) && it.essayRubric.length > 0 && (
                            <div className="text-[11px] text-slate-600 bg-slate-50 p-2 rounded-lg border border-slate-200">
                              <div className="font-bold text-slate-700 mb-1">Tiêu chí chấm điểm:</div>
                              <ul className="list-disc pl-4 space-y-0.5">
                                {it.essayRubric.map((r: any, rIdx: number) => (
                                  <li key={rIdx}>
                                    <MathRenderer content={r.step} inline /> ({r.score} đ)
                                  </li>
                                ))}
                              </ul>
                            </div>
                          )}
                          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 items-center">
                            <div>
                              <label className="block text-[10px] font-bold text-slate-600 mb-0.5">
                                Điểm chấm (thang {mg.maxScore})
                              </label>
                              <input
                                type="number"
                                step="0.25"
                                min={0}
                                max={mg.maxScore}
                                data-testid="study-history-manual-score-input"
                                value={mg.score}
                                onChange={(e) =>
                                  setManualGrades((prev) => ({ ...prev, [qid]: { ...mg, score: e.target.value } }))
                                }
                                placeholder={`0 - ${mg.maxScore}`}
                                className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-xs font-bold text-slate-900 outline-none focus:border-[#008689]"
                              />
                            </div>
                            <div className="sm:col-span-2">
                              <label className="block text-[10px] font-bold text-slate-600 mb-0.5">
                                Nhận xét của Giảng viên (tùy chọn)
                              </label>
                              <input
                                type="text"
                                data-testid="study-history-manual-comment-input"
                                value={mg.comment}
                                onChange={(e) =>
                                  setManualGrades((prev) => ({ ...prev, [qid]: { ...mg, comment: e.target.value } }))
                                }
                                placeholder="Ghi chú góp ý cho sinh viên..."
                                className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-xs text-slate-800 outline-none focus:border-[#008689]"
                              />
                            </div>
                          </div>
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}
          </div>

          {!isStudent && Object.keys(manualGrades).length > 0 && (
            <div className="pt-2 flex justify-end border-t border-slate-100">
              <button
                type="button"
                data-testid="study-history-save-manual-grade-btn"
                disabled={savingManualGrades}
                onClick={onSaveManualGrades}
                className="px-4 py-2 rounded-xl bg-[#008689] hover:bg-[#007375] text-white text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer disabled:opacity-60"
              >
                {savingManualGrades && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                <span>Lưu điểm & Cập nhật bảng điểm</span>
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
};
