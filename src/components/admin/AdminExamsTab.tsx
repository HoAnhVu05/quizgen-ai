import React, { useState, useMemo } from 'react';
import {
  CheckCircle2,
  Database,
  Search,
  Eye,
  Download,
  FileText,
  Clock,
  Layers,
  GraduationCap,
  Sparkles,
  Loader2,
  BookOpen,
} from 'lucide-react';
import { ExamComplianceData, AdminExamItem } from './adminTypes';
import { formatVietnameseDateTime } from '../../utils/dateUtils';
import { AdminExamPreviewModal } from './AdminExamPreviewModal';
import { AdminModerationPanel } from './AdminModerationPanel';
import { DonutChartCard, HorizontalBarChartCard, VerticalBarChartCard } from './AdminMiniCharts';
import { apiClient } from '../../services/apiClient';

const API_BASE = '/api/v1';

export interface AdminExamsTabProps {
  complianceData: ExamComplianceData | null;
  totalQuestions?: number;
  isLoading?: boolean;
  onSwitchToLibrary?: () => void;
  actorEmail?: string;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const AdminExamsTab: React.FC<AdminExamsTabProps> = ({
  complianceData,
  totalQuestions = 0,
  isLoading = false,
  onSwitchToLibrary,
  actorEmail,
  onShowToast,
}) => {
  const [viewMode, setViewMode] = useState<'compliance' | 'moderation'>('compliance');
  const [searchTerm, setSearchTerm] = useState('');
  const [selectedExamForPreview, setSelectedExamForPreview] = useState<AdminExamItem | null>(null);
  const [downloadingExamId, setDownloadingExamId] = useState<string | null>(null);

  const examsList = complianceData?.recentApprovals || [];

  const filteredExams = useMemo(() => {
    if (!searchTerm.trim()) return examsList;
    const term = searchTerm.toLowerCase();
    return examsList.filter(
      (e) =>
        e.examId.toLowerCase().includes(term) ||
        e.courseName.toLowerCase().includes(term) ||
        (e.title && e.title.toLowerCase().includes(term)) ||
        (e.lecturer && e.lecturer.toLowerCase().includes(term)) ||
        (e.faculty && e.faculty.toLowerCase().includes(term))
    );
  }, [examsList, searchTerm]);

  const handleDownloadSingle = async (examId: string, courseName: string, format: 'docx' | 'pdf' | 'zip') => {
    setDownloadingExamId(`${examId}-${format}`);
    try {
      const res = await apiClient.fetch(`${API_BASE}/exams/${examId}/download?format=${format}`);
      if (!res.ok) throw new Error('Không thể tải file đề thi');
      const blob = await res.blob();
      const ext = format === 'zip' ? 'zip' : format === 'pdf' ? 'pdf' : 'docx';
      const cleanName = (courseName || 'De_Thi').replace(/[^a-zA-Z0-9_\u00C0-\u024F\u1E00-\u1EFF]/g, '_');
      const filename = `${cleanName}_${examId}.${ext}`;

      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);
    } catch (err: any) {
      alert(err.message || 'Lỗi khi tải file đề thi.');
    } finally {
      setDownloadingExamId(null);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="bg-white border border-slate-200 rounded-2xl p-6 shadow-xs">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="space-y-1">
            <h3 className="text-base font-bold text-slate-900 flex items-center gap-2">
              <Database className="w-5 h-5 text-[#008689]" />
              <span>Quản lý Đề thi &amp; Giáo trình</span>
            </h3>
            <p className="text-xs text-slate-500">
              Kiểm soát quy trình đóng gói đề thi, ngân hàng câu hỏi và tài liệu giáo trình toàn trường.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 shrink-0">
            <div className="flex bg-slate-100 p-1 rounded-xl">
              <button
                type="button"
                data-testid="admin-exams-view-compliance-btn"
                onClick={() => setViewMode('compliance')}
                className={`px-3 py-1 rounded-lg text-xs font-bold cursor-pointer ${
                  viewMode === 'compliance' ? 'bg-white text-[#008689] shadow-2xs' : 'text-slate-600'
                }`}
              >
                Đề thi &amp; Tuân thủ
              </button>
              <button
                type="button"
                data-testid="admin-exams-view-moderation-btn"
                onClick={() => setViewMode('moderation')}
                className={`px-3 py-1 rounded-lg text-xs font-bold cursor-pointer ${
                  viewMode === 'moderation' ? 'bg-white text-[#da1c2d] shadow-2xs' : 'text-slate-600'
                }`}
              >
                Kiểm duyệt Nội dung
              </button>
            </div>
            {onSwitchToLibrary && (
              <button
                type="button"
                onClick={onSwitchToLibrary}
                className="px-3.5 py-1.5 rounded-xl bg-slate-50 hover:bg-slate-100 text-slate-700 border border-slate-200 text-xs font-bold flex items-center gap-1.5 transition-colors cursor-pointer"
              >
                <BookOpen className="w-3.5 h-3.5 text-[#008689]" />
                <span>Thư viện giáo trình</span>
              </button>
            )}
            <span className="px-3 py-1.5 rounded-xl bg-teal-50 text-[#008689] border border-teal-200 text-xs font-bold flex items-center gap-1.5">
              <Sparkles className="w-3.5 h-3.5" />
              <span>{examsList.length} Bộ đề</span>
            </span>
          </div>
        </div>
      </div>

      {viewMode === 'moderation' ? (
        <AdminModerationPanel actorEmail={actorEmail} onShowToast={onShowToast} />
      ) : (
        <>

      {/* KPI Cards: Bloom Distribution & Packaging */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {/* Bloom Distribution */}
        <div className="p-5 rounded-2xl bg-white border border-slate-200 space-y-2 shadow-xs">
          <span className="text-xs font-bold text-slate-700 block border-b border-slate-100 pb-2">
            Phân Phối Ma Trận Bloom Thực Tế ({complianceData?.totalQuestionsAudited ?? totalQuestions} Câu hỏi)
          </span>
          <div className="space-y-1.5 text-xs text-slate-600 pt-1">
            <div className="flex justify-between">
              <span>Nhận biết (L1):</span>
              <span className="font-bold text-sky-600">
                {complianceData?.bloomDistribution?.remember ?? 0}%
              </span>
            </div>
            <div className="flex justify-between">
              <span>Thông hiểu (L2):</span>
              <span className="font-bold text-emerald-600">
                {complianceData?.bloomDistribution?.understand ?? 0}%
              </span>
            </div>
            <div className="flex justify-between">
              <span>Vận dụng (L3):</span>
              <span className="font-bold text-amber-600">
                {complianceData?.bloomDistribution?.apply ?? 0}%
              </span>
            </div>
            <div className="flex justify-between">
              <span>Phân tích (L4):</span>
              <span className="font-bold text-[#da1c2d]">
                {complianceData?.bloomDistribution?.analyze ?? 0}%
              </span>
            </div>
          </div>
        </div>

        {/* Packaging Standards */}
        <div className="p-5 rounded-2xl bg-white border border-slate-200 space-y-2 shadow-xs">
          <span className="text-xs font-bold text-slate-700 block border-b border-slate-100 pb-2">
            Định Dạng Đóng Gói Khảo Thí Chuẩn
          </span>
          <div className="space-y-1.5 text-xs text-slate-600 pt-1">
            <div className="flex items-center gap-1.5">
              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
              <span>DOCX Đề thi &amp; Bảng đáp án hoán vị</span>
            </div>
            <div className="flex items-center gap-1.5">
              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
              <span>PDF Phiếu trả lời trắc nghiệm OMR (50 câu)</span>
            </div>
            <div className="flex items-center gap-1.5">
              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
              <span>Gói QTI 2.1 tích hợp LMS Canvas/Moodle</span>
            </div>
          </div>
        </div>

        {/* UTH Examination Policy */}
        <div className="p-5 rounded-2xl bg-white border border-slate-200 space-y-2 shadow-xs">
          <span className="text-xs font-bold text-slate-700 block border-b border-slate-100 pb-2 flex items-center gap-1.5">
            <GraduationCap className="w-4 h-4 text-[#008689]" />
            <span>Chính Sách Khảo Thí UTH</span>
          </span>
          <p className="text-xs text-slate-500 leading-relaxed pt-1">
            Mọi đề thi đều phải trải qua kiểm định trích dẫn RAG từ giáo trình và được Trưởng bộ môn phê duyệt trước khi được in ấn khảo thí.
          </p>
        </div>
      </div>

      {/* Real-Data Exam & Bloom Visual Charts */}
      {(() => {
        const exams = complianceData?.recentApprovals || [];
        const byCourse: Record<string, number> = {};
        for (const ex of exams) {
          const name = ex.courseName || 'Chưa phân môn';
          byCourse[name] = (byCourse[name] || 0) + 1;
        }
        const palette = ['#008689', '#6366f1', '#f59e0b', '#10b981', '#ec4899', '#0ea5e9'];
        const courseBars = Object.entries(byCourse)
          .slice(0, 6)
          .map(([label, value], i) => ({
            label: label.length > 14 ? `${label.slice(0, 14)}…` : label,
            value,
            color: palette[i % palette.length],
          }));
        const variantBars = exams.slice(0, 5).map((ex, i) => ({
          id: ex.examId,
          label: ex.title || ex.courseName || ex.examId,
          sublabel: ex.questionCount ? `(${ex.questionCount} câu)` : undefined,
          value: ex.variantsCount || 0,
          color: palette[i % palette.length],
        }));
        return (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <DonutChartCard
              title="Cơ Cấu 4 Cấp Độ Bloom"
              subtitle="Tỷ lệ câu hỏi thực tế trong ngân hàng đề"
              centerLabel="Bloom"
              centerValue="100%"
              data={[
                { label: 'Nhận biết (L1)', value: complianceData?.bloomDistribution?.remember ?? 0, color: '#008689' },
                { label: 'Thông hiểu (L2)', value: complianceData?.bloomDistribution?.understand ?? 0, color: '#10b981' },
                { label: 'Vận dụng (L3)', value: complianceData?.bloomDistribution?.apply ?? 0, color: '#f59e0b' },
                { label: 'Phân tích (L4)', value: complianceData?.bloomDistribution?.analyze ?? 0, color: '#da1c2d' },
              ]}
              valueFormatter={(v) => `${v}%`}
            />
            <VerticalBarChartCard
              title="Số Bộ Đề Theo Môn Học"
              subtitle="Thống kê thực tế từ exam.db"
              data={courseBars}
            />
            <HorizontalBarChartCard
              title="Số Mã Đề Hoán Vị Gần Nhất"
              subtitle="Số lượng mã đề đã sinh trên mỗi đợt thi"
              data={variantBars}
              valueFormatter={(v) => `${v} mã đề`}
            />
          </div>
        );
      })()}

      {/* Real Exams Repository Table */}
      <div className="bg-white border border-slate-200 rounded-2xl overflow-hidden shadow-xs space-y-4 p-5">
        <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3">
          <div>
            <h4 className="font-bold text-slate-900 text-sm flex items-center gap-2">
              <Layers className="w-4 h-4 text-[#008689]" />
              <span>Danh sách đề thi ({filteredExams.length})</span>
            </h4>
            <p className="text-xs text-slate-500 mt-0.5">
              Theo dõi các bộ đề do giảng viên biên soạn, xem trước đáp án và tải file Word/PDF.
            </p>
          </div>

          {/* Search Input */}
          <div className="relative min-w-[280px]">
            <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="Tìm theo môn, mã đề, giảng viên hoặc khoa..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              className="w-full pl-10 pr-4 py-2 bg-slate-50 border border-slate-200 rounded-xl text-xs font-medium text-slate-900 outline-none focus:bg-white focus:border-[#008689]"
            />
          </div>
        </div>

        {/* Exams Table */}
        <div className="overflow-x-auto border border-slate-200 rounded-xl">
          <table className="w-full text-left text-xs text-slate-700">
            <thead className="bg-slate-50 text-[11px] text-slate-500 uppercase tracking-wider font-semibold border-b border-slate-200">
              <tr>
                <th className="py-3 px-4">Mã Đề &amp; Tiêu Đề</th>
                <th className="py-3 px-4">Môn Học &amp; Khoa</th>
                <th className="py-3 px-4">Giảng Viên Biên Soạn</th>
                <th className="py-3 px-4">Quy Cách Khảo Thí</th>
                <th className="py-3 px-4">Ngày Tạo</th>
                <th className="py-3 px-4 text-right">Thao Tác</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 font-normal">
              {filteredExams.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-8 text-center text-slate-400 italic">
                    {searchTerm ? 'Không tìm thấy bộ đề phù hợp với từ khóa.' : 'Chưa có đề thi nào trong CSDL exam.db.'}
                  </td>
                </tr>
              ) : (
                filteredExams.map((ex) => (
                  <tr key={ex.examId} className="hover:bg-slate-50/70 transition-colors">
                    {/* Code & Title */}
                    <td className="py-3 px-4">
                      <div className="font-mono font-bold text-slate-900">{ex.examId}</div>
                      <div className="text-[11px] text-slate-500 line-clamp-1">{ex.title || 'Đề thi học phần'}</div>
                    </td>

                    {/* Course & Faculty */}
                    <td className="py-3 px-4">
                      <div className="font-semibold text-slate-900">{ex.courseName}</div>
                      <div className="text-[11px] text-slate-400">{ex.faculty || 'Khoa CNTT'}</div>
                    </td>

                    {/* Lecturer */}
                    <td className="py-3 px-4">
                      <div className="font-bold text-slate-800">{ex.lecturer}</div>
                      <div className="text-[10px] text-slate-400 font-mono">{ex.userId || '—'}</div>
                    </td>

                    {/* Specifications */}
                    <td className="py-3 px-4 space-y-1">
                      <div className="flex items-center gap-2">
                        <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-slate-700">
                          <Clock className="w-3 h-3 text-slate-400" />
                          <span>{ex.durationMinutes}p</span>
                        </span>
                        <span className="text-slate-300">•</span>
                        <span className="font-bold text-[#008689]">
                          {ex.questionCount || 25} câu
                        </span>
                      </div>
                      <div className="flex items-center gap-1.5">
                        <span className="px-2 py-0.5 rounded-md text-[10px] font-bold bg-emerald-50 text-emerald-700 border border-emerald-200">
                          {ex.variantsCount} mã đề
                        </span>
                        <span className="px-1.5 py-0.5 rounded-md text-[10px] font-mono uppercase bg-slate-100 text-slate-600">
                          {ex.format || 'docx'}
                        </span>
                      </div>
                    </td>

                    {/* Creation Date */}
                    <td className="py-3 px-4 font-mono text-[11px] text-slate-500">
                      {formatVietnameseDateTime(ex.createdAt)}
                    </td>

                    {/* Actions */}
                    <td className="py-3 px-4 text-right">
                      <div className="flex items-center justify-end gap-1.5">
                        {/* Preview Button */}
                        <button
                          onClick={() => setSelectedExamForPreview(ex)}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-slate-100 hover:bg-[#008689] hover:text-white text-slate-700 font-bold text-xs transition-colors shadow-2xs"
                          title="Xem trước chi tiết các mã đề và bảng đáp án"
                        >
                          <Eye className="w-3.5 h-3.5" />
                          <span>Xem</span>
                        </button>

                        {/* Download Word */}
                        <button
                          onClick={() => handleDownloadSingle(ex.examId, ex.courseName, 'docx')}
                          disabled={downloadingExamId === `${ex.examId}-docx`}
                          className="p-1.5 rounded-xl text-blue-600 hover:bg-blue-50 border border-blue-200 transition-colors shadow-2xs disabled:opacity-50"
                          title="Tải file Word (.docx) đề thi và đáp án"
                        >
                          {downloadingExamId === `${ex.examId}-docx` ? (
                            <Loader2 className="w-3.5 h-3.5 animate-spin" />
                          ) : (
                            <FileText className="w-3.5 h-3.5" />
                          )}
                        </button>

                        {/* Download PDF/OMR */}
                        <button
                          onClick={() => handleDownloadSingle(ex.examId, ex.courseName, 'pdf')}
                          disabled={downloadingExamId === `${ex.examId}-pdf`}
                          className="p-1.5 rounded-xl text-rose-600 hover:bg-rose-50 border border-rose-200 transition-colors shadow-2xs disabled:opacity-50"
                          title="Tải file PDF đề thi hoặc phiếu OMR 50 câu"
                        >
                          {downloadingExamId === `${ex.examId}-pdf` ? (
                            <Loader2 className="w-3.5 h-3.5 animate-spin" />
                          ) : (
                            <Download className="w-3.5 h-3.5" />
                          )}
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Exam Preview Modal */}
      <AdminExamPreviewModal
        isOpen={!!selectedExamForPreview}
        exam={selectedExamForPreview}
        onClose={() => setSelectedExamForPreview(null)}
      />
        </>
      )}
    </div>
  );
};
