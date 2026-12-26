import React, { useEffect, useMemo, useState } from 'react';
import { ArrowLeft, CheckCircle2, Loader2, XCircle } from 'lucide-react';
import { apiClient, API_BASE } from '../../services/apiClient';
import MathRenderer from '../MathRenderer';

interface AttemptReviewGradingPanelProps {
  reviewData: any;
  studentName?: string;
  isStudent: boolean;
  onBack: () => void;
  onGradesSaved?: (updated: { score: number; correctCount: number; pendingManualGrading: boolean; items: any[] }) => void;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

const isEssayItem = (it: any): boolean => {
  const qt = String(it?.questionType || '').trim().toUpperCase();
  if (qt) {
    return qt === 'ESSAY' || Boolean(it?.manualPending);
  }
  return Boolean(it?.manualPending);
};

export const AttemptReviewGradingPanel: React.FC<AttemptReviewGradingPanelProps> = ({
  reviewData,
  studentName,
  isStudent,
  onBack,
  onGradesSaved,
  onShowToast,
}) => {
  const [filterType, setFilterType] = useState<'all' | 'mcq' | 'essay' | 'pending' | 'wrong' | 'correct'>('all');
  const [selectedSection, setSelectedSection] = useState<string>('all');
  const [selectedQuestionIdx, setSelectedQuestionIdx] = useState<'all' | number>('all');
  const [manualGrades, setManualGrades] = useState<Record<string, { score: string; maxScore: number; comment: string }>>({});
  const [saving, setSaving] = useState(false);

  const items: any[] = useMemo(() => (Array.isArray(reviewData?.items) ? reviewData.items : []), [reviewData?.items]);
  const defaultQMax = useMemo(() => {
    const n = Math.max(1, items.length || Number(reviewData?.totalQuestions || 1));
    return Math.round((10 / n) * 100) / 100;
  }, [items.length, reviewData?.totalQuestions]);

  useEffect(() => {
    setFilterType('all');
    setSelectedSection('all');
    setSelectedQuestionIdx('all');
    const init: Record<string, { score: string; maxScore: number; comment: string }> = {};
    items.forEach((it: any, idx: number) => {
      if (isEssayItem(it)) {
        const qid = String(it.questionId || `q-${idx}`);
        const maxS = Number(it.manualMaxScore || it.maxScore || it.points || defaultQMax);
        init[qid] = {
          score: it.manualScore != null ? String(it.manualScore) : '',
          maxScore: Math.max(0.05, Math.round(maxS * 100) / 100),
          comment: String(it.manualComment || ''),
        };
      }
    });
    setManualGrades(init);
  }, [reviewData?.attemptId, items, defaultQMax]);

  const sections = useMemo(() => {
    const set = new Set<string>();
    items.forEach((it) => {
      const s = String(it?.sectionTitle || '').trim();
      if (s) set.add(s);
    });
    return Array.from(set);
  }, [items]);

  const filteredItems = useMemo(() => {
    return items
      .map((it, origIdx) => ({ ...it, _origIdx: origIdx }))
      .filter((it) => {
        if (selectedSection !== 'all' && String(it.sectionTitle || '').trim() !== selectedSection) return false;
        if (selectedQuestionIdx !== 'all' && it._origIdx !== selectedQuestionIdx) return false;
        if (filterType === 'mcq') return !isEssayItem(it);
        if (filterType === 'essay') return isEssayItem(it);
        if (filterType === 'pending') return Boolean(it.manualPending);
        if (filterType === 'wrong') return !it.isCorrect;
        if (filterType === 'correct') return Boolean(it.isCorrect);
        return true;
      });
  }, [items, selectedSection, selectedQuestionIdx, filterType]);

  const handleSaveManualGrades = async () => {
    if (!reviewData?.attemptId) return;
    const payload: Record<string, { score: number; maxScore: number; comment: string }> = {};
    Object.entries(manualGrades).forEach(([qid, g]) => {
      if (g.score.trim() !== '' && !Number.isNaN(Number(g.score))) {
        const clamped = Math.max(0, Math.min(g.maxScore, Number(g.score)));
        payload[qid] = {
          score: Math.round(clamped * 100) / 100,
          maxScore: g.maxScore,
          comment: g.comment || '',
        };
      }
    });
    if (Object.keys(payload).length === 0) {
      onShowToast?.('warning', 'Chưa nhập điểm', 'Vui lòng nhập điểm cho ít nhất 1 câu tự luận trước khi lưu.');
      return;
    }
    setSaving(true);
    try {
      const res = await apiClient.fetch(
        `${API_BASE}/student/attempts/${encodeURIComponent(reviewData.attemptId)}/grade-manual`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ grades: payload }),
        }
      );
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data?.detail || 'Không thể lưu điểm chấm tự luận.');
      }
      onGradesSaved?.({
        score: data.score,
        correctCount: data.correctCount,
        pendingManualGrading: Boolean(data.pendingManualGrading),
        items: data.items || items,
      });
      onShowToast?.('success', 'Đã cập nhật điểm', `Tổng điểm bài làm mới: ${data.score} điểm.`);
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi lưu điểm', err?.message || 'Không thể cập nhật điểm.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-4 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-slate-100">
        <button
          type="button"
          data-testid="attempt-review-back-btn"
          onClick={onBack}
          className="px-3 py-1.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 font-bold inline-flex items-center gap-1.5 cursor-pointer"
        >
          <ArrowLeft className="w-3.5 h-3.5" />
          <span>Quay lại</span>
        </button>

        <div className="text-right">
          <div className="font-extrabold text-slate-900">
            {studentName || reviewData?.studentName || 'Bài làm thí sinh'} — {reviewData?.title || ''}
          </div>
          <div className="text-[11px] text-slate-500">
            {isStudent && reviewData?.canViewScore === false
              ? reviewData?.pendingManualGrading
                ? 'Đang chờ Giảng viên chấm điểm tự luận'
                : 'Điểm số đang được Giảng viên khóa'
              : `Đúng ${reviewData?.correctCount ?? 0}/${reviewData?.totalQuestions ?? items.length} câu · Điểm: ${reviewData?.score ?? 0} đ`}
          </div>
        </div>
      </div>

      {isStudent && reviewData?.canViewScore === false ? (
        <div className="p-4 rounded-xl bg-amber-50 border border-amber-200 text-amber-900">
          {reviewData?.pendingManualGrading
            ? 'Bài thi có phần Tự luận do Giảng viên tự chấm. Điểm số sẽ hiển thị ngay sau khi Giảng viên hoàn tất chấm bài.'
            : 'Điểm số và đáp án chi tiết của bài kiểm tra này đang được Giảng viên khóa.'}
        </div>
      ) : !reviewData?.canViewSolutions && isStudent ? (
        <div className="p-4 rounded-xl bg-amber-50 border border-amber-200 text-amber-900">
          Giảng viên đang ẩn đáp án chi tiết (chỉ hiển thị điểm hoặc mở sau khi đóng đề).
        </div>
      ) : (
        <>
          {/* Bộ lọc gọn 1 hàng */}
          <div className="flex flex-wrap items-center gap-2">
            <select
              data-testid="attempt-review-filter-select"
              value={filterType}
              onChange={(e) => setFilterType(e.target.value as any)}
              className="px-2.5 py-1.5 rounded-xl border border-slate-200 bg-white text-xs font-bold text-slate-700 outline-none focus:border-[#008689] cursor-pointer"
            >
              <option value="all">Lọc: Tất cả ({items.length})</option>
              {!isStudent && (
                <option value="pending">
                  Chưa chấm ({items.filter((i) => Boolean(i.manualPending)).length})
                </option>
              )}
              <option value="essay">Tự luận ({items.filter((i) => isEssayItem(i)).length})</option>
              <option value="mcq">Trắc nghiệm ({items.filter((i) => !isEssayItem(i)).length})</option>
              <option value="wrong">Câu sai ({items.filter((i) => !i.isCorrect).length})</option>
              <option value="correct">Câu đúng ({items.filter((i) => i.isCorrect).length})</option>
            </select>

            {sections.length > 0 && (
              <select
                data-testid="attempt-review-section-select"
                value={selectedSection}
                onChange={(e) => setSelectedSection(e.target.value)}
                className="px-2.5 py-1.5 rounded-xl border border-slate-200 bg-white text-xs font-bold text-slate-700 outline-none focus:border-[#008689] cursor-pointer max-w-[200px]"
              >
                <option value="all">Tất cả các phần ({sections.length})</option>
                {sections.map((sec) => (
                  <option key={sec} value={sec}>
                    {sec}
                  </option>
                ))}
              </select>
            )}

            <select
              data-testid="attempt-review-question-select"
              value={selectedQuestionIdx === 'all' ? 'all' : String(selectedQuestionIdx)}
              onChange={(e) => setSelectedQuestionIdx(e.target.value === 'all' ? 'all' : Number(e.target.value))}
              className="px-2.5 py-1.5 rounded-xl border border-slate-200 bg-white text-xs font-bold text-slate-700 outline-none focus:border-[#008689] cursor-pointer"
            >
              <option value="all">Theo câu: Tất cả ({items.length})</option>
              {items.map((it, qIdx) => (
                <option key={it.questionId || qIdx} value={String(qIdx)}>
                  Câu {qIdx + 1}{isEssayItem(it) ? ' (Tự luận)' : ''}{it.manualPending ? ' · Chưa chấm' : ''}
                </option>
              ))}
            </select>
          </div>

          {/* Danh sách câu hỏi */}
          <div className="space-y-2.5 max-h-[48vh] overflow-y-auto pr-1">
            {filteredItems.length === 0 ? (
              <div className="p-6 rounded-xl border border-dashed border-slate-200 text-center text-slate-400">
                Không có câu nào khớp bộ lọc hiện tại.
              </div>
            ) : (
              filteredItems.map((it, idx) => {
                const qid = String(it.questionId || idx);
                const mg = manualGrades[qid];
                const canManualGrade = !isStudent && isEssayItem(it);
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
                    <div className="flex items-start justify-between gap-2 font-bold text-slate-900">
                      <div className="flex items-start gap-2 min-w-0">
                        {it.isCorrect ? (
                          <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                        ) : (
                          <XCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                        )}
                        <span>
                          Câu {it._origIdx + 1}
                          {it.sectionTitle ? ` (${it.sectionTitle})` : ''}: {it.content}
                        </span>
                      </div>
                      <span className="px-2 py-0.5 rounded-lg bg-white border border-slate-200 text-[10px] font-mono font-extrabold text-slate-700 shrink-0">
                        {it.manualPending
                          ? `Chờ chấm / ${it.maxScore ?? defaultQMax} đ`
                          : `${it.earnedScore ?? (it.isCorrect ? it.maxScore ?? defaultQMax : 0)} / ${it.maxScore ?? defaultQMax} đ`}
                      </span>
                    </div>

                    <div className="pl-6 space-y-1.5 text-[11px]">
                      <div>
                        <span className="text-slate-500">Bài làm / Đã chọn: </span>
                        <strong className={it.isCorrect ? 'text-emerald-700' : 'text-slate-800 whitespace-pre-wrap'}>
                          {it.chosenAnswer || it.studentAnswer || '(Bỏ trống)'}
                        </strong>
                      </div>
                      {!it.isCorrect && it.correctAnswer && (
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
                      {it.explanation && <div className="text-slate-600">Giải thích: <MathRenderer content={it.explanation} inline /></div>}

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
                                Điểm chấm (tối đa {mg.maxScore} đ)
                              </label>
                              <input
                                type="number"
                                step="0.05"
                                min={0}
                                max={mg.maxScore}
                                data-testid="attempt-review-manual-score-input"
                                value={mg.score}
                                onChange={(e) => {
                                  const rawVal = e.target.value;
                                  if (rawVal === '') {
                                    setManualGrades((prev) => ({ ...prev, [qid]: { ...mg, score: '' } }));
                                    return;
                                  }
                                  const num = Number(rawVal);
                                  if (!Number.isNaN(num)) {
                                    const clamped = Math.max(0, Math.min(mg.maxScore, num));
                                    setManualGrades((prev) => ({ ...prev, [qid]: { ...mg, score: String(clamped) } }));
                                  }
                                }}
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
                                data-testid="attempt-review-manual-comment-input"
                                value={mg.comment}
                                onChange={(e) =>
                                  setManualGrades((prev) => ({
                                    ...prev,
                                    [qid]: { ...mg, comment: e.target.value },
                                  }))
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
              })
            )}
          </div>

          {!isStudent && Object.keys(manualGrades).length > 0 && (
            <div className="sticky bottom-0 z-10 bg-white/95 backdrop-blur-xs pt-2.5 pb-1 flex justify-end border-t border-slate-200">
              <button
                type="button"
                data-testid="attempt-review-save-manual-grade-btn"
                disabled={saving}
                onClick={() => void handleSaveManualGrades()}
                className="px-4 py-2 rounded-xl bg-[#008689] hover:bg-[#007375] text-white text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer disabled:opacity-60 shadow-sm"
              >
                {saving && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                <span>Lưu điểm &amp; Cập nhật bảng điểm</span>
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
};
