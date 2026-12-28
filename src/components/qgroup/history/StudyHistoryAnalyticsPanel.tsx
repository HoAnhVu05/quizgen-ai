import React from 'react';
import { Download, Eye, FileText } from 'lucide-react';
import { exportScoresToPdf, exportScoresToWord } from '../../../utils/scoreExportUtils';

interface StudyHistoryAnalyticsPanelProps {
  analyticsData: any;
  groupName: string;
  onOpenAttemptReview: (attemptId: string, studentName?: string) => void;
}

export const StudyHistoryAnalyticsPanel: React.FC<StudyHistoryAnalyticsPanelProps> = ({
  analyticsData,
  groupName,
  onOpenAttemptReview,
}) => {
  const submissionList = analyticsData.submissions || analyticsData.studentScores || [];
  const totalSub = analyticsData.summary?.totalAttempts ?? analyticsData.submissionCount ?? submissionList.length;
  const avgScr = analyticsData.summary?.avgScore ?? analyticsData.averageScore ?? 0;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-2">
        <div className="font-extrabold text-slate-900 text-sm">
          {analyticsData.assignment?.title || 'Bảng điểm lớp'}
        </div>
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            data-testid="study-history-export-word-btn"
            onClick={() =>
              exportScoresToWord({
                title: analyticsData.assignment?.title || 'Bảng điểm lớp',
                groupName,
                totalSubmitted: totalSub,
                avgScore: avgScr,
                maxScore: analyticsData.summary?.maxScore,
                minScore: analyticsData.summary?.minScore,
                rows: submissionList,
              })
            }
            title="Xuất bảng điểm sang file Word"
            className="w-8 h-8 rounded-lg border border-blue-200 bg-blue-50 hover:bg-blue-100 text-blue-700 inline-flex items-center justify-center cursor-pointer"
          >
            <FileText className="w-4 h-4" />
          </button>
          <button
            type="button"
            data-testid="study-history-export-pdf-btn"
            onClick={() =>
              exportScoresToPdf({
                title: analyticsData.assignment?.title || 'Bảng điểm lớp',
                groupName,
                totalSubmitted: totalSub,
                avgScore: avgScr,
                maxScore: analyticsData.summary?.maxScore,
                minScore: analyticsData.summary?.minScore,
                rows: submissionList,
              })
            }
            title="Xuất bảng điểm sang file PDF"
            className="w-8 h-8 rounded-lg border border-indigo-200 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 inline-flex items-center justify-center cursor-pointer"
          >
            <Download className="w-4 h-4" />
          </button>
        </div>
      </div>

      <div className="grid grid-cols-3 gap-3">
        <div className="p-3 rounded-xl bg-teal-50 border border-teal-200">
          <div className="text-[11px] font-bold text-teal-700">Lượt đã nộp</div>
          <div className="text-xl font-black text-[#008689]">{totalSub}</div>
        </div>
        <div className="p-3 rounded-xl bg-indigo-50 border border-indigo-200">
          <div className="text-[11px] font-bold text-indigo-700">Điểm trung bình</div>
          <div className="text-xl font-black text-indigo-700">{avgScr}</div>
        </div>
        <div className="p-3 rounded-xl bg-rose-50 border border-rose-200">
          <div className="text-[11px] font-bold text-rose-700">Câu hay sai</div>
          <div className="text-xl font-black text-rose-700">
            {(analyticsData.topWrongQuestions || []).length}
          </div>
        </div>
      </div>

      <div className="border border-slate-200 rounded-xl overflow-x-auto">
        <table className="w-full text-left border-collapse">
          <thead>
            <tr className="bg-slate-50 border-b border-slate-200 text-[10px] font-bold uppercase text-slate-500">
              <th className="py-2.5 px-3">Học sinh / Sinh viên</th>
              <th className="py-2.5 px-3">Số câu đúng</th>
              <th className="py-2.5 px-3">Điểm</th>
              <th className="py-2.5 px-3 text-right">Bài làm</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {submissionList.length === 0 ? (
              <tr>
                <td colSpan={4} className="py-6 text-center text-slate-400">
                  Chưa có sinh viên nào nộp bài.
                </td>
              </tr>
            ) : (
              submissionList.map((st: any) => (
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
                      data-testid="study-history-view-student-attempt-btn"
                      onClick={() => onOpenAttemptReview(st.attemptId, st.studentName)}
                      title="Xem chi tiết bài làm của sinh viên này"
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
    </div>
  );
};
