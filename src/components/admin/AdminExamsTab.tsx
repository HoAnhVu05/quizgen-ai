import React, { useEffect, useState, useMemo } from 'react';
import {
  Database,
  Search,
  Eye,
  Download,
  FileText,
  Clock,
  Layers,
  Loader2,
  BookOpen,
  X,
} from 'lucide-react';
import { ExamComplianceData, AdminExamItem } from './adminTypes';
import { formatVietnameseDateTime } from '../../utils/dateUtils';
import { AdminExamPreviewModal } from './AdminExamPreviewModal';
import { AreaTrendChartCard, LollipopChartCard, RadarBloomCard } from './AdminMiniCharts';
import { AdminPaginationBar } from './AdminPaginationBar';
import { apiClient, API_BASE } from '../../services/apiClient';
import { extractExamCourses, filterAdminExams } from './exams/adminExamsFilter';

export { extractExamCourses, filterAdminExams };

export interface AdminExamsTabProps {
  complianceData: ExamComplianceData | null;
  totalQuestions?: number;
  isLoading?: boolean;
  onSwitchToLibrary?: () => void;
  hideLibraryShortcut?: boolean;
  actorEmail?: string;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const AdminExamsTab: React.FC<AdminExamsTabProps> = ({
  complianceData,
  totalQuestions = 0,
  isLoading = false,
  onSwitchToLibrary,
  hideLibraryShortcut = false,
  onShowToast,
}) => {
  const [searchTerm, setSearchTerm] = useState('');
  const [courseFilter, setCourseFilter] = useState<string>('all');
  const [selectedExamForPreview, setSelectedExamForPreview] = useState<AdminExamItem | null>(null);
  const [downloadingExamId, setDownloadingExamId] = useState<string | null>(null);
  const [currentPage, setCurrentPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);

  const examsList = complianceData?.recentApprovals || [];
  const courseOptions = useMemo(() => extractExamCourses(examsList), [examsList]);
  const effectiveCourseFilter =
    courseFilter !== 'all' && courseOptions.includes(courseFilter) ? courseFilter : 'all';

  useEffect(() => {
    setCurrentPage(1);
  }, [searchTerm, effectiveCourseFilter]);

  const filteredExams = useMemo(
    () => filterAdminExams(examsList, searchTerm, effectiveCourseFilter),
    [examsList, searchTerm, effectiveCourseFilter]
  );

  const totalExamPages = Math.max(1, Math.ceil(filteredExams.length / pageSize));
  const safeExamPage = Math.min(currentPage, totalExamPages);
  const paginatedExams = filteredExams.slice(
    (safeExamPage - 1) * pageSize,
    safeExamPage * pageSize
  );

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
      onShowToast?.('error', 'Không thể tải đề thi', err?.message || 'Lỗi khi tải file đề thi.');
    } finally {
      setDownloadingExamId(null);
    }
  };

  return (
    <div className="space-y-5">
      {/* Minimalist Header Bar */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-xl bg-[#008689]/10 text-[#008689] flex items-center justify-center shrink-0">
            <Database className="w-[18px] h-[18px]" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h3 className="text-base font-extrabold text-slate-900 tracking-tight">
                Kho Đề thi &amp; Tuân thủ Khảo thí
              </h3>
              <span className="text-xs font-semibold text-slate-400">
                • {examsList.length} bộ đề
              </span>
            </div>
            <p className="text-[11px] text-slate-500">
              Kiểm soát chất lượng đề thi, ma trận Bloom và lưu trữ đề xuất PDF/Word toàn hệ thống
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0 self-start sm:self-auto">
          {!hideLibraryShortcut && onSwitchToLibrary && (
            <button
              type="button"
              data-testid="admin-exams-open-library-btn"
              onClick={onSwitchToLibrary}
              title="Mở thư viện giáo trình, kiểm duyệt chia sẻ chung & quét sửa lỗi font RAG"
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-white hover:bg-teal-50/60 text-slate-700 hover:text-[#008689] border border-slate-200/90 text-xs font-bold transition-colors shadow-sm cursor-pointer"
            >
              <BookOpen className="w-3.5 h-3.5 text-[#008689]" />
              <span>Thư viện Giáo trình &amp; Kiểm duyệt</span>
            </button>
          )}
        </div>
      </div>

      {/* Diverse Real-Data Exam & Bloom Visual Charts (Radar + Lollipop + Area Trend) */}
      {(() => {
        const exams = complianceData?.recentApprovals || [];
        const byCourse: Record<string, number> = {};
        const byDate: Record<string, { exams: number; variants: number }> = {};
        for (const ex of exams) {
          const name = ex.courseName || 'Chưa phân môn';
          byCourse[name] = (byCourse[name] || 0) + 1;
          const dKey = String(ex.createdAt || '').slice(0, 10);
          if (dKey) {
            if (!byDate[dKey]) byDate[dKey] = { exams: 0, variants: 0 };
            byDate[dKey].exams += 1;
            byDate[dKey].variants += ex.variantsCount || 0;
          }
        }
        const palette = ['#008689', '#6366f1', '#f59e0b', '#10b981', '#ec4899', '#0ea5e9'];
        const courseLollipops = Object.entries(byCourse)
          .sort((a, b) => b[1] - a[1])
          .slice(0, 5)
          .map(([label, value], i) => ({
            label,
            value,
            color: palette[i % palette.length],
          }));
        const trendPoints = Object.keys(byDate)
          .sort((a, b) => a.localeCompare(b))
          .slice(-10)
          .map((d) => ({
            label: d.slice(5),
            value: byDate[d].exams,
            secondaryValue: byDate[d].variants,
          }));
        return (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 items-stretch">
            <RadarBloomCard
              title="Ma Trận Radar 4 Cấp Độ Bloom"
              subtitle={`Phân phối thực tế (${complianceData?.totalQuestionsAudited ?? totalQuestions} câu hỏi)`}
              remember={complianceData?.bloomDistribution?.remember ?? 0}
              understand={complianceData?.bloomDistribution?.understand ?? 0}
              apply={complianceData?.bloomDistribution?.apply ?? 0}
              analyze={complianceData?.bloomDistribution?.analyze ?? 0}
            />
            <LollipopChartCard
              title="Bộ Đề Theo Môn Học"
              subtitle="Thống kê thực tế từ hệ thống PostgreSQL"
              data={courseLollipops}
              valueFormatter={(v) => `${v} bộ đề`}
            />
            <AreaTrendChartCard
              title="Tiến Độ Sinh Đề & Mã Đề"
              subtitle="Số bộ đề và mã đề hoán vị theo ngày"
              primaryLabel="Bộ đề"
              secondaryLabel="Mã đề"
              points={trendPoints}
            />
          </div>
        );
      })()}

      {/* Minimalist Real Exams Table */}
      <div className="bg-white border border-slate-200/80 rounded-2xl overflow-hidden shadow-sm">
        <div className="px-5 py-3.5 border-b border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Layers className="w-4 h-4 text-[#008689]" />
            <h4 className="font-bold text-slate-900 text-sm">Danh sách bộ đề</h4>
            <span className="text-[11px] font-semibold text-slate-400">
              ({filteredExams.length}/{examsList.length})
            </span>
          </div>

          <div className="flex flex-col sm:flex-row sm:items-center gap-2 w-full sm:w-auto">
            <select
              data-testid="admin-exams-course-select"
              aria-label="Lọc theo môn học"
              value={effectiveCourseFilter}
              onChange={(e) => setCourseFilter(e.target.value)}
              className="w-full sm:w-52 px-3 py-1.5 bg-slate-50/80 border border-slate-200/80 rounded-xl text-xs font-medium text-slate-800 outline-none focus:bg-white focus:border-[#008689] cursor-pointer"
            >
              <option value="all">Tất cả môn học</option>
              {courseOptions.map((course) => (
                <option key={course} value={course}>
                  {course}
                </option>
              ))}
            </select>
            <div className="relative w-full sm:w-64">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input
                type="text"
                data-testid="admin-exams-search-input"
                placeholder="Tìm môn, mã đề, giảng viên..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                className="w-full pl-9 pr-7 py-1.5 bg-slate-50/80 border border-slate-200/80 rounded-xl text-xs text-slate-900 placeholder-slate-400 outline-none focus:bg-white focus:border-[#008689]"
              />
              {searchTerm && (
                <button
                  type="button"
                  data-testid="admin-exams-search-clear-btn"
                  onClick={() => setSearchTerm('')}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer"
                >
                  <X className="w-3 h-3" />
                </button>
              )}
            </div>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs text-slate-700">
            <thead className="bg-slate-50/50 text-[10px] text-slate-400 uppercase tracking-wider font-bold border-b border-slate-100">
              <tr>
                <th className="py-3 px-4">Bộ đề</th>
                <th className="py-3 px-4">Môn học &amp; Khoa</th>
                <th className="py-3 px-4">Giảng viên</th>
                <th className="py-3 px-4">Quy cách</th>
                <th className="py-3 px-4">Ngày tạo</th>
                <th className="py-3 pl-4 pr-5 text-right w-32">Thao tác</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100/90">
              {filteredExams.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-12 text-center text-slate-400 text-xs">
                    {searchTerm || effectiveCourseFilter !== 'all' ? 'Không tìm thấy bộ đề phù hợp với bộ lọc hiện tại.' : 'Chưa có đề thi nào trong hệ thống PostgreSQL.'}
                  </td>
                </tr>
              ) : (
                paginatedExams.map((ex) => (
                  <tr key={ex.examId} className="hover:bg-slate-50/70 transition-colors">
                    <td className="py-3 px-4">
                      <div className="font-mono font-semibold text-slate-900">{ex.examId}</div>
                      <div className="text-[11px] text-slate-400 line-clamp-1 max-w-[200px]">{ex.title || 'Đề thi học phần'}</div>
                    </td>

                    <td className="py-3 px-4">
                      <div className="font-semibold text-slate-800">{ex.courseName}</div>
                      <div className="text-[11px] text-slate-400">{ex.faculty || 'Chưa phân khoa'}</div>
                    </td>

                    <td className="py-3 px-4">
                      <div className="font-medium text-slate-800">{ex.lecturer}</div>
                      <div className="text-[10px] text-slate-400 font-mono">{ex.userId || '—'}</div>
                    </td>

                    <td className="py-3 px-4">
                      <div className="flex items-center gap-2 text-[11px]">
                        <span className="inline-flex items-center gap-1 text-slate-600">
                          <Clock className="w-3 h-3 text-slate-400" />
                          {ex.durationMinutes}p
                        </span>
                        <span className="text-slate-300">•</span>
                        <span className="font-semibold text-[#008689]">
                          {ex.questionCount ?? 0} câu
                        </span>
                      </div>
                      <div className="flex items-center gap-1.5 mt-1">
                        <span className="px-1.5 py-0.5 rounded text-[10px] font-semibold bg-emerald-50 text-emerald-700">
                          {ex.variantsCount} mã đề
                        </span>
                        <span className="px-1.5 py-0.5 rounded text-[10px] font-mono uppercase bg-slate-100 text-slate-500">
                          {ex.format || 'docx'}
                        </span>
                      </div>
                    </td>

                    <td className="py-3 px-4 font-mono text-[11px] text-slate-500">
                      {formatVietnameseDateTime(ex.createdAt)}
                    </td>

                    {/* Icon-only Action Cluster */}
                    <td className="py-3 pl-4 pr-5 text-right">
                      <div className="inline-flex items-center justify-end gap-0.5">
                        <button
                          type="button"
                          data-testid={`admin-exams-preview-${ex.examId}-btn`}
                          onClick={() => setSelectedExamForPreview(ex)}
                          className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-500 hover:text-[#008689] hover:bg-teal-50 transition-colors cursor-pointer"
                          title="Xem trước chi tiết các mã đề & bảng đáp án"
                        >
                          <Eye className="w-4 h-4" />
                        </button>

                        <button
                          type="button"
                          data-testid={`admin-exams-download-docx-${ex.examId}-btn`}
                          onClick={() => handleDownloadSingle(ex.examId, ex.courseName, 'docx')}
                          disabled={downloadingExamId === `${ex.examId}-docx`}
                          className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-400 hover:text-blue-600 hover:bg-blue-50 transition-colors disabled:opacity-40 cursor-pointer"
                          title="Tải file Word (.docx) đề thi & đáp án"
                        >
                          {downloadingExamId === `${ex.examId}-docx` ? (
                            <Loader2 className="w-3.5 h-3.5 animate-spin text-blue-600" />
                          ) : (
                            <FileText className="w-3.5 h-3.5" />
                          )}
                        </button>

                        <button
                          type="button"
                          data-testid={`admin-exams-download-pdf-${ex.examId}-btn`}
                          onClick={() => handleDownloadSingle(ex.examId, ex.courseName, 'pdf')}
                          disabled={downloadingExamId === `${ex.examId}-pdf`}
                          className="w-8 h-8 rounded-lg inline-flex items-center justify-center text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition-colors disabled:opacity-40 cursor-pointer"
                          title="Tải file PDF đề thi / phiếu OMR"
                        >
                          {downloadingExamId === `${ex.examId}-pdf` ? (
                            <Loader2 className="w-3.5 h-3.5 animate-spin text-rose-600" />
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
        <AdminPaginationBar
          totalItems={filteredExams.length}
          currentPage={safeExamPage}
          pageSize={pageSize}
          onPageChange={setCurrentPage}
          onPageSizeChange={setPageSize}
          itemLabel="bộ đề"
          testIdPrefix="admin-exams"
        />
      </div>

      {/* Exam Preview Modal */}
      <AdminExamPreviewModal
        isOpen={!!selectedExamForPreview}
        exam={selectedExamForPreview}
        onClose={() => setSelectedExamForPreview(null)}
      />
    </div>
  );
};
