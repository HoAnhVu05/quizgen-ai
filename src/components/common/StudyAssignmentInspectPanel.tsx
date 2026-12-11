import React, { useCallback, useEffect, useState } from 'react';
import {
  ArrowLeft,
  BarChart3,
  CheckCircle2,
  Download,
  Eye,
  FileCheck2,
  FileText,
  Loader2,
  Lock,
  Monitor,
  RefreshCw,
  ShieldAlert,
  XCircle,
} from 'lucide-react';
import { apiClient, API_BASE } from '../../services/apiClient';
import { exportScoresToPdf, exportScoresToWord } from '../../utils/scoreExportUtils';

export type StudyInspectTab = 'submissions' | 'seb_warnings' | 'overview';
export type StudyInspectMode = 'overview_only' | 'monitor_only' | 'all';

interface StudyAssignmentInspectPanelProps {
  assignmentId: string;
  assignmentTitle?: string;
  initialTab?: StudyInspectTab;
  mode?: StudyInspectMode;
  isAdmin?: boolean;
  onBack?: () => void;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const StudyAssignmentInspectPanel: React.FC<StudyAssignmentInspectPanelProps> = ({
  assignmentId,
  assignmentTitle,
  initialTab = 'submissions',
  mode = 'all',
  isAdmin = false,
  onBack,
  onShowToast,
}) => {
  const [activeTab, setActiveTab] = useState<StudyInspectTab>(
    mode === 'overview_only' ? 'overview' : mode === 'monitor_only' && initialTab === 'overview' ? 'submissions' : initialTab
  );
  const [analytics, setAnalytics] = useState<any | null>(null);
  const [monitor, setMonitor] = useState<any | null>(null);
  const [loading, setLoading] = useState(true);
  const [reviewData, setReviewData] = useState<any | null>(null);
  const [reviewStudentName, setReviewStudentName] = useState<string>('');
  const [reviewFilter, setReviewFilter] = useState<'all' | 'wrong' | 'correct'>('all');

  useEffect(() => {
    if (mode === 'overview_only') setActiveTab('overview');
    else if (mode === 'monitor_only') setActiveTab(initialTab === 'seb_warnings' ? 'seb_warnings' : 'submissions');
    else setActiveTab(initialTab);
  }, [initialTab, assignmentId, mode]);

  const fetchAll = useCallback(async (silent = false) => {
    if (!assignmentId) return;
    if (!silent) setLoading(true);
    try {
      const [anRes, monRes] = await Promise.all([
        apiClient.fetch(`${API_BASE}/student/assignments/${encodeURIComponent(assignmentId)}/analytics`),
        apiClient.fetch(`${API_BASE}/student/assignments/${encodeURIComponent(assignmentId)}/live-monitor`),
      ]);
      if (anRes.ok) setAnalytics(await anRes.json());
      if (monRes.ok) setMonitor(await monRes.json());
    } finally {
      if (!silent) setLoading(false);
    }
  }, [assignmentId]);

  useEffect(() => {
    setReviewData(null);
    void fetchAll(false);
    const timer = window.setInterval(() => {
      void fetchAll(true);
    }, 5000);
    return () => window.clearInterval(timer);
  }, [fetchAll]);

  const handleOpenAttemptReview = async (attemptId: string, studentName?: string) => {
    const res = await apiClient.fetch(
      `${API_BASE}/student/attempts/${encodeURIComponent(attemptId)}/review?viewer_role=lecturer`
    );
    if (res.ok) {
      const data = await res.json();
      setReviewData(data?.review || data);
      setReviewStudentName(studentName || '');
      setReviewFilter('all');
    } else {
      onShowToast?.('warning', 'Không thể xem', 'Không tìm thấy chi tiết bài làm của thí sinh này.');
    }
  };

  const handleLockAttempt = async (attemptId: string, studentName?: string) => {
    const res = await apiClient.fetch(`${API_BASE}/student/attempts/${encodeURIComponent(attemptId)}/lock`, {
      method: 'POST',
    });
    if (res.ok) {
      onShowToast?.(
        'success',
        'Đã khóa bài thi',
        `Đã khóa bài thi của ${studentName || 'thí sinh'} do vi phạm SEB (> 2 lần).`
      );
      await fetchAll(false);
    } else {
      onShowToast?.('error', 'Không thể khóa', 'Lỗi khóa bài thi của thí sinh.');
    }
  };

  const submissions: any[] = analytics?.submissions || analytics?.studentScores || [];
  const monitorStudents: any[] = monitor?.students || [];
  const warningStudents = monitorStudents.filter((s) => Number(s.outCount || 0) > 0);
  const topWrong: any[] = analytics?.topWrongQuestions || [];

  const totalSubmitted = analytics?.summary?.totalAttempts ?? analytics?.submissionCount ?? submissions.length;
  const avgScore = analytics?.summary?.avgScore ?? analytics?.averageScore ?? 0;
  const maxScore = analytics?.summary?.maxScore ?? 0;
  const minScore = analytics?.summary?.minScore ?? 0;
  const activeCount = monitor?.summary?.activeCount ?? monitorStudents.filter((s) => s.status === 'in_progress').length;
  const resolvedTitle = assignmentTitle || analytics?.assignment?.title || monitor?.assignment?.title || assignmentId;

  if (reviewData) {
    const items = (reviewData.items || []).filter((it: any) =>
      reviewFilter === 'all' ? true : reviewFilter === 'wrong' ? !it.isCorrect : it.isCorrect
    );
    return (
      <div className="p-4 space-y-3 text-xs">
        <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-slate-100">
          <div className="flex items-center gap-2">
            <button
              type="button"
              data-testid="study-inspect-review-back-btn"
              onClick={() => setReviewData(null)}
              className="w-8 h-8 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 inline-flex items-center justify-center cursor-pointer"
              title="Quay lại danh sách lượt nộp"
            >
              <ArrowLeft className="w-4 h-4" />
            </button>
            <div>
              <div className="font-extrabold text-slate-900">
                Bài làm của {reviewStudentName || reviewData.studentName || 'Thí sinh'}
              </div>
              <div className="text-[11px] text-slate-500">
                Đúng {reviewData.correctCount}/{reviewData.totalQuestions} câu • Điểm:{' '}
                <strong className="text-[#008689]">{reviewData.score} đ</strong>
              </div>
            </div>
          </div>

          <div className="flex items-center gap-1">
            {[
              { id: 'all', label: `Tất cả (${reviewData.items?.length || 0})` },
              { id: 'wrong', label: `Sai (${(reviewData.items || []).filter((i: any) => !i.isCorrect).length})` },
              { id: 'correct', label: `Đúng (${(reviewData.items || []).filter((i: any) => i.isCorrect).length})` },
            ].map((f) => (
              <button
                key={f.id}
                type="button"
                data-testid={`study-inspect-review-filter-${f.id}-btn`}
                onClick={() => setReviewFilter(f.id as any)}
                className={`px-2.5 py-1 rounded-lg font-bold cursor-pointer ${
                  reviewFilter === f.id ? 'bg-[#008689] text-white' : 'bg-slate-100 text-slate-600'
                }`}
              >
                {f.label}
              </button>
            ))}
          </div>
        </div>

        <div className="space-y-2 max-h-[380px] overflow-y-auto pr-1">
          {items.map((it: any, idx: number) => (
            <div
              key={it.questionId || idx}
              className={`p-3 rounded-xl border space-y-1 ${
                it.isCorrect ? 'bg-emerald-50/40 border-emerald-200' : 'bg-rose-50/50 border-rose-200'
              }`}
            >
              <div className="flex items-start gap-2 font-bold text-slate-900">
                {it.isCorrect ? (
                  <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                ) : (
                  <XCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                )}
                <span>{it.content}</span>
              </div>
              <div className="pl-6 space-y-0.5 text-[11px]">
                <div>
                  <span className="text-slate-500">Đã chọn: </span>
                  <strong className={it.isCorrect ? 'text-emerald-700' : 'text-rose-700'}>
                    {it.chosenAnswer || it.studentAnswer || '(Bỏ trống)'}
                  </strong>
                </div>
                {!it.isCorrect && (
                  <div>
                    <span className="text-slate-500">Đáp án đúng: </span>
                    <strong className="text-emerald-700">{it.correctAnswer}</strong>
                  </div>
                )}
                {it.explanation && <div className="text-slate-600">Giải thích: {it.explanation}</div>}
              </div>
            </div>
          ))}
        </div>
      </div>
    );
  }

  return (
    <div className="p-4 space-y-3 text-xs">
      {/* Header & Tabs */}
      <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-slate-100">
        <div className="flex items-center gap-2 min-w-0">
          {onBack && (
            <button
              type="button"
              data-testid="study-inspect-back-btn"
              onClick={onBack}
              title="Quay lại danh sách bài thi"
              className="w-8 h-8 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 inline-flex items-center justify-center cursor-pointer shrink-0"
            >
              <ArrowLeft className="w-4 h-4" />
            </button>
          )}
          <div className="font-extrabold text-slate-900 truncate">{resolvedTitle}</div>
        </div>

        <div className="flex items-center gap-1 shrink-0">
          <button
            type="button"
            data-testid="study-inspect-export-word-btn"
            onClick={() =>
              exportScoresToWord({
                title: resolvedTitle,
                totalSubmitted,
                avgScore,
                maxScore,
                minScore,
                rows: submissions,
              })
            }
            title="Xuất bảng điểm ra file Word"
            className="w-8 h-8 rounded-lg border border-blue-200 bg-blue-50 hover:bg-blue-100 text-blue-700 inline-flex items-center justify-center cursor-pointer"
          >
            <FileText className="w-3.5 h-3.5" />
          </button>
          <button
            type="button"
            data-testid="study-inspect-export-pdf-btn"
            onClick={() =>
              exportScoresToPdf({
                title: resolvedTitle,
                totalSubmitted,
                avgScore,
                maxScore,
                minScore,
                rows: submissions,
              })
            }
            title="Xuất bảng điểm ra file PDF"
            className="w-8 h-8 rounded-lg border border-indigo-200 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 inline-flex items-center justify-center cursor-pointer"
          >
            <Download className="w-3.5 h-3.5" />
          </button>
          <button
            type="button"
            data-testid="study-inspect-refresh-btn"
            onClick={() => void fetchAll(false)}
            title="Làm mới số liệu"
            className="w-8 h-8 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-600 inline-flex items-center justify-center cursor-pointer shrink-0"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          </button>
        </div>
      </div>

      {/* Tabs (hidden when mode is overview_only; only Submissions & SEB when monitor_only) */}
      {mode !== 'overview_only' && (
        <div className="flex flex-wrap gap-1 bg-slate-100 p-1 rounded-xl">
          <button
            type="button"
            data-testid="study-inspect-tab-submissions-btn"
            onClick={() => setActiveTab('submissions')}
            className={`flex-1 min-w-[110px] py-1.5 px-2.5 rounded-lg font-bold inline-flex items-center justify-center gap-1.5 cursor-pointer transition-all ${
              activeTab === 'submissions' ? 'bg-white text-[#008689] shadow-2xs' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <FileCheck2 className="w-3.5 h-3.5" />
            <span>Lượt nộp bài ({submissions.length})</span>
          </button>
          <button
            type="button"
            data-testid="study-inspect-tab-seb-btn"
            onClick={() => setActiveTab('seb_warnings')}
            className={`flex-1 min-w-[110px] py-1.5 px-2.5 rounded-lg font-bold inline-flex items-center justify-center gap-1.5 cursor-pointer transition-all ${
              activeTab === 'seb_warnings' ? 'bg-white text-rose-700 shadow-2xs' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <ShieldAlert className="w-3.5 h-3.5" />
            <span>Cảnh báo SEB ({warningStudents.length})</span>
          </button>
          {mode === 'all' && (
            <button
              type="button"
              data-testid="study-inspect-tab-overview-btn"
              onClick={() => setActiveTab('overview')}
              className={`flex-1 min-w-[130px] py-1.5 px-2.5 rounded-lg font-bold inline-flex items-center justify-center gap-1.5 cursor-pointer transition-all ${
                activeTab === 'overview' ? 'bg-white text-indigo-700 shadow-2xs' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <Monitor className="w-3.5 h-3.5" />
              <span>Tổng quan & Thống kê</span>
            </button>
          )}
        </div>
      )}

      {loading && !analytics && !monitor ? (
        <div className="py-10 flex items-center justify-center gap-2 text-slate-500">
          <Loader2 className="w-4 h-4 animate-spin text-[#008689]" />
          <span>Đang tải dữ liệu bài kiểm tra...</span>
        </div>
      ) : activeTab === 'submissions' ? (
        /* TAB 1: LƯỢT NỘP BÀI (Kèm nút con mắt ở cuối từng người nộp) */
        <div className="border border-slate-200 rounded-xl overflow-hidden">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 text-[10px] font-bold uppercase text-slate-500">
                <th className="py-2.5 px-3">Học sinh / Sinh viên</th>
                <th className="py-2.5 px-3">Số câu đúng</th>
                <th className="py-2.5 px-3">Điểm</th>
                <th className="py-2.5 px-3 text-right">Xem bài</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {submissions.length === 0 ? (
                <tr>
                  <td colSpan={4} className="py-8 text-center text-slate-400">
                    Chưa có học sinh / sinh viên nào nộp bài.
                  </td>
                </tr>
              ) : (
                submissions.map((st: any) => (
                  <tr key={st.attemptId} className="hover:bg-slate-50">
                    <td className="py-2.5 px-3">
                      <div className="font-bold text-slate-900">{st.studentName || st.studentEmail}</div>
                      <div className="text-[10px] text-slate-500 font-mono">{st.studentEmail}</div>
                    </td>
                    <td className="py-2.5 px-3 font-mono text-slate-700">
                      {st.correctCount}/{st.totalQuestions}
                    </td>
                    <td className="py-2.5 px-3 font-black text-[#008689]">{st.score} đ</td>
                    <td className="py-2.5 px-3 text-right">
                      <button
                        type="button"
                        data-testid="study-inspect-view-attempt-btn"
                        onClick={() => void handleOpenAttemptReview(st.attemptId, st.studentName)}
                        title="Xem chi tiết bài làm của thí sinh này"
                        className="w-8 h-8 rounded-lg border border-slate-200 bg-white hover:bg-teal-50 text-slate-600 hover:text-[#008689] inline-flex items-center justify-center cursor-pointer"
                      >
                        <Eye className="w-4 h-4" />
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      ) : activeTab === 'seb_warnings' ? (
        /* TAB 2: CẢNH BÁO SEB (Tách riêng) */
        <div className="border border-rose-200 rounded-xl overflow-hidden">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-rose-50/70 border-b border-rose-200 text-[10px] font-bold uppercase text-rose-700">
                <th className="py-2.5 px-3">Thí sinh vi phạm</th>
                <th className="py-2.5 px-3">Trạng thái</th>
                <th className="py-2.5 px-3">Số lần thoát web</th>
                <th className="py-2.5 px-3 text-right">Chi tiết</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-rose-100">
              {warningStudents.length === 0 ? (
                <tr>
                  <td colSpan={4} className="py-8 text-center text-slate-400">
                    Không ghi nhận cảnh báo thoát tab / thoát toàn màn hình (SEB).
                  </td>
                </tr>
              ) : (
                warningStudents.map((st: any) => (
                  <tr key={st.attemptId} className="bg-rose-50/30 hover:bg-rose-50/60">
                    <td className="py-2.5 px-3">
                      <div className="font-bold text-slate-900">{st.studentName}</div>
                      <div className="text-[10px] text-slate-500 font-mono">{st.studentEmail}</div>
                    </td>
                    <td className="py-2.5 px-3">
                      <span
                        className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                          st.status === 'locked_by_admin'
                            ? 'bg-rose-600 text-white'
                            : st.status === 'in_progress'
                            ? 'bg-amber-100 text-amber-800'
                            : 'bg-emerald-100 text-emerald-700'
                        }`}
                      >
                        {st.status === 'locked_by_admin'
                          ? 'Đã bị Admin khóa'
                          : st.status === 'in_progress'
                          ? 'Đang làm'
                          : 'Đã nộp'}
                      </span>
                    </td>
                    <td className="py-2.5 px-3 font-black text-rose-600">{st.outCount} lần</td>
                    <td className="py-2.5 px-3 text-right">
                      <div className="inline-flex items-center gap-1 justify-end">
                        {isAdmin && Number(st.outCount || 0) > 2 && st.status !== 'locked_by_admin' && (
                          <button
                            type="button"
                            data-testid="admin-seb-lock-attempt-btn"
                            onClick={() => void handleLockAttempt(st.attemptId, st.studentName)}
                            title="Khóa bài thi của thí sinh này ngay lập tức (vi phạm > 2 lần)"
                            className="w-8 h-8 rounded-lg bg-rose-600 hover:bg-rose-700 text-white inline-flex items-center justify-center cursor-pointer shadow-2xs"
                          >
                            <Lock className="w-4 h-4" />
                          </button>
                        )}
                        {st.status !== 'in_progress' ? (
                          <button
                            type="button"
                            data-testid="study-inspect-seb-view-attempt-btn"
                            onClick={() => void handleOpenAttemptReview(st.attemptId, st.studentName)}
                            title="Xem bài làm của thí sinh này"
                            className="w-8 h-8 rounded-lg border border-rose-200 bg-white hover:bg-rose-50 text-rose-600 inline-flex items-center justify-center cursor-pointer"
                          >
                            <Eye className="w-4 h-4" />
                          </button>
                        ) : (
                          <span className="text-[10px] text-slate-500">
                            {st.lastOutAt ? new Date(st.lastOutAt).toLocaleTimeString('vi-VN') : 'Đang thi'}
                          </span>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      ) : (
        /* TAB 3: TỔNG QUAN & THỐNG KÊ CHI TIẾT (Nút máy tính) */
        <div className="space-y-4">
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5">
            <div className="p-3 rounded-xl bg-teal-50 border border-teal-200">
              <div className="text-[10px] font-bold text-teal-700">Đã nộp bài</div>
              <div className="text-lg font-black text-[#008689]">{totalSubmitted}</div>
            </div>
            <div className="p-3 rounded-xl bg-amber-50 border border-amber-200">
              <div className="text-[10px] font-bold text-amber-800">Đang làm</div>
              <div className="text-lg font-black text-amber-700">{activeCount}</div>
            </div>
            <div className="p-3 rounded-xl bg-indigo-50 border border-indigo-200">
              <div className="text-[10px] font-bold text-indigo-700">Điểm TB</div>
              <div className="text-lg font-black text-indigo-700">{avgScore}</div>
            </div>
            <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200">
              <div className="text-[10px] font-bold text-emerald-700">Cao / Thấp</div>
              <div className="text-sm font-black text-emerald-700 mt-1">
                {maxScore} / {minScore}
              </div>
            </div>
            <div className="p-3 rounded-xl bg-rose-50 border border-rose-200">
              <div className="text-[10px] font-bold text-rose-700">Cảnh báo SEB</div>
              <div className="text-lg font-black text-rose-600">{warningStudents.length}</div>
            </div>
          </div>

          {/* Biểu đồ dữ liệu thật: Phân bố thang điểm & Tỷ lệ đúng/sai */}
          {(() => {
            const buckets = [
              { label: '0 - 2đ', min: 0, max: 2, color: 'bg-rose-500' },
              { label: '2 - 4đ', min: 2, max: 4, color: 'bg-orange-500' },
              { label: '4 - 6đ', min: 4, max: 6, color: 'bg-amber-500' },
              { label: '6 - 8đ', min: 6, max: 8, color: 'bg-teal-500' },
              { label: '8 - 10đ', min: 8, max: 10.001, color: 'bg-emerald-500' },
            ].map((b) => {
              const count = submissions.filter((s) => {
                const sc = Number(s.score ?? 0);
                return sc >= b.min && sc < b.max;
              }).length;
              return { ...b, count };
            });
            const maxBucketCount = Math.max(1, ...buckets.map((b) => b.count));

            const totalCorrectSum = submissions.reduce((acc, s) => acc + Number(s.correctCount || 0), 0);
            const totalQuestionSum = submissions.reduce((acc, s) => acc + Number(s.totalQuestions || 0), 0);
            const totalWrongSum = Math.max(0, totalQuestionSum - totalCorrectSum);
            const correctPct = totalQuestionSum > 0 ? Math.round((totalCorrectSum / totalQuestionSum) * 100) : 0;
            const wrongPct = totalQuestionSum > 0 ? 100 - correctPct : 0;
            const radius = 38;
            const circumference = 2 * Math.PI * radius;
            const correctStroke = totalQuestionSum > 0 ? (correctPct / 100) * circumference : 0;

            return (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {/* Biểu đồ phân bố thang điểm */}
                <div className="p-3.5 rounded-xl border border-slate-200 bg-white space-y-3">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-slate-800 flex items-center gap-1.5">
                      <BarChart3 className="w-3.5 h-3.5 text-[#008689]" />
                      <span>Phân bố thang điểm (thực tế)</span>
                    </span>
                    <span className="text-[10px] font-semibold text-slate-500">{submissions.length} bài nộp</span>
                  </div>
                  {submissions.length === 0 ? (
                    <div className="h-32 flex items-center justify-center text-slate-400 text-[11px]">
                      Chưa có bài nộp để hiển thị phổ điểm.
                    </div>
                  ) : (
                    <div className="h-36 pt-5 flex items-end justify-between gap-2">
                      {buckets.map((b) => {
                        const heightPct = b.count > 0 ? Math.max(12, Math.round((b.count / maxBucketCount) * 100)) : 4;
                        return (
                          <div key={b.label} className="flex-1 flex flex-col items-center gap-1.5 h-full justify-end">
                            <span className="text-[10px] font-black text-slate-700">{b.count}</span>
                            <div className="w-full max-w-[36px] flex-1 flex items-end justify-center bg-slate-100 rounded-t-lg overflow-hidden">
                              <div
                                className={`w-full ${b.count > 0 ? b.color : 'bg-slate-200'} rounded-t-lg transition-all duration-300`}
                                style={{ height: `${heightPct}%` }}
                                title={`${b.label}: ${b.count} thí sinh`}
                              />
                            </div>
                            <span className="text-[10px] font-bold text-slate-500">{b.label}</span>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>

                {/* Biểu đồ tròn tỷ lệ câu đúng / sai */}
                <div className="p-3.5 rounded-xl border border-slate-200 bg-white space-y-3">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-slate-800 flex items-center gap-1.5">
                      <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                      <span>Tỷ lệ Câu đúng / Câu sai</span>
                    </span>
                    <span className="text-[10px] font-semibold text-slate-500">{totalQuestionSum} lượt câu</span>
                  </div>
                  {totalQuestionSum === 0 ? (
                    <div className="h-32 flex items-center justify-center text-slate-400 text-[11px]">
                      Chưa có dữ liệu trả lời câu hỏi.
                    </div>
                  ) : (
                    <div className="flex items-center justify-around gap-4 py-1">
                      <div className="relative w-24 h-24 shrink-0 flex items-center justify-center">
                        <svg className="w-24 h-24 -rotate-90" viewBox="0 0 96 96">
                          <circle
                            cx="48"
                            cy="48"
                            r={radius}
                            fill="transparent"
                            stroke="#ffe4e6"
                            strokeWidth="12"
                          />
                          <circle
                            cx="48"
                            cy="48"
                            r={radius}
                            fill="transparent"
                            stroke="#10b981"
                            strokeWidth="12"
                            strokeDasharray={`${correctStroke} ${circumference}`}
                            strokeLinecap="round"
                          />
                        </svg>
                        <div className="absolute inset-0 flex flex-col items-center justify-center">
                          <span className="text-sm font-black text-slate-900">{correctPct}%</span>
                          <span className="text-[9px] font-bold text-slate-500">ĐÚNG</span>
                        </div>
                      </div>
                      <div className="space-y-2 flex-1 text-[11px]">
                        <div className="flex items-center justify-between p-2 rounded-lg bg-emerald-50 border border-emerald-200">
                          <span className="font-bold text-emerald-800">Câu đúng</span>
                          <span className="font-black text-emerald-700">
                            {totalCorrectSum} ({correctPct}%)
                          </span>
                        </div>
                        <div className="flex items-center justify-between p-2 rounded-lg bg-rose-50 border border-rose-200">
                          <span className="font-bold text-rose-800">Câu sai</span>
                          <span className="font-black text-rose-700">
                            {totalWrongSum} ({wrongPct}%)
                          </span>
                        </div>
                      </div>
                    </div>
                  )}
                </div>
              </div>
            );
          })()}

          <div className="border border-slate-200 rounded-xl overflow-hidden">
            <div className="px-3 py-2 bg-slate-50 border-b border-slate-200 font-bold text-slate-700 flex items-center gap-1.5">
              <Monitor className="w-3.5 h-3.5 text-[#008689]" />
              <span>Tình hình tham gia & Tiến độ làm bài</span>
            </div>
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="bg-slate-50/70 border-b border-slate-200 text-[10px] font-bold uppercase text-slate-500">
                  <th className="py-2 px-3">Thí sinh</th>
                  <th className="py-2 px-3">Trạng thái</th>
                  <th className="py-2 px-3">Tiến độ</th>
                  <th className="py-2 px-3 text-right">Kết quả</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {monitorStudents.length === 0 ? (
                  <tr>
                    <td colSpan={4} className="py-6 text-center text-slate-400">
                      Chưa có thí sinh nào bắt đầu làm bài kiểm tra này.
                    </td>
                  </tr>
                ) : (
                  monitorStudents.map((st: any) => (
                    <tr key={st.attemptId} className="hover:bg-slate-50">
                      <td className="py-2 px-3">
                        <div className="font-bold text-slate-900">{st.studentName}</div>
                        <div className="text-[10px] text-slate-500 font-mono">{st.studentEmail}</div>
                      </td>
                      <td className="py-2 px-3">
                        <span
                          className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                            st.status === 'in_progress'
                              ? 'bg-amber-100 text-amber-800'
                              : 'bg-emerald-100 text-emerald-700'
                          }`}
                        >
                          {st.status === 'in_progress' ? 'Đang làm bài' : 'Đã nộp'}
                        </span>
                      </td>
                      <td className="py-2 px-3 font-mono text-slate-700">
                        Câu {st.currentQuestionIndex}/{st.totalQuestions} ({st.answeredCount} đã chọn)
                      </td>
                      <td className="py-2 px-3 text-right font-black text-[#008689]">
                        {st.status === 'in_progress' ? '—' : `${st.score ?? 0} đ`}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          {topWrong.length > 0 && (
            <div className="border border-slate-200 rounded-xl overflow-hidden">
              <div className="px-3 py-2 bg-slate-50 border-b border-slate-200 font-bold text-slate-700 flex items-center gap-1.5">
                <BarChart3 className="w-3.5 h-3.5 text-rose-600" />
                <span>Thống kê câu hay làm sai ({topWrong.length})</span>
              </div>
              <div className="divide-y divide-slate-100 max-h-56 overflow-y-auto">
                {topWrong.map((q: any, idx: number) => (
                  <div key={q.questionId || idx} className="px-3 py-2.5 space-y-1.5">
                    <div className="flex items-center justify-between gap-3">
                      <span className="text-slate-700 line-clamp-1 font-medium">{q.content}</span>
                      <span className="px-2 py-0.5 rounded-full bg-rose-50 text-rose-700 font-bold shrink-0">
                        {q.wrongCount} sai ({q.wrongRate}%)
                      </span>
                    </div>
                    <div className="h-1.5 w-full bg-slate-100 rounded-full overflow-hidden">
                      <div
                        className="h-full bg-rose-500 rounded-full"
                        style={{ width: `${Math.min(100, Math.max(4, Number(q.wrongRate || 0)))}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
