import React, { useState, useMemo } from 'react';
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
  Wrench,
  X,
} from 'lucide-react';
import { ExamComplianceData, AdminExamItem } from './adminTypes';
import { formatVietnameseDateTime } from '../../utils/dateUtils';
import { AdminExamPreviewModal } from './AdminExamPreviewModal';
import { AdminModerationPanel } from './AdminModerationPanel';
import { AreaTrendChartCard, LollipopChartCard, RadarBloomCard } from './AdminMiniCharts';
import { apiClient, API_BASE } from '../../services/apiClient';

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
  const [isReprocessingCorrupted, setIsReprocessingCorrupted] = useState(false);

  const handleBatchReprocessFonts = async () => {
    if (isReprocessingCorrupted) return;
    setIsReprocessingCorrupted(true);
    try {
      const res = await apiClient.fetch(
        `${API_BASE}/documents/documents/reprocess-corrupted?max_docs=20`,
        { method: 'POST' }
      );
      if (!res.ok) throw new Error('Không thể quét phục hồi font hàng loạt');
      const data = await res.json();
      const repairedCount = Number(data?.repairedCount || 0);
      const scannedCount = Number(data?.scanned || 0);
      onShowToast?.(
        repairedCount > 0 ? 'success' : 'info',
        'Đã hoàn tất quét lỗi font CMap',
        `Đã rà soát ${scannedCount} giáo trình trong kho và phục hồi sạch ${repairedCount} cuốn bị lỗi font.`
      );
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi quét phục hồi font', err?.message || 'Vui lòng thử lại sau.');
    } finally {
      setIsReprocessingCorrupted(false);
    }
  };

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
            <Database className="w-4.5 h-4.5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h3 className="text-base font-extrabold text-slate-900 tracking-tight">
                Đề thi &amp; Giáo trình
              </h3>
              <span className="text-xs font-semibold text-slate-400">
                • {examsList.length} bộ đề
              </span>
            </div>
            <p className="text-[11px] text-slate-500">
              Kiểm soát chất lượng đề thi, ma trận Bloom và duyệt giáo trình dùng chung
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0 self-start sm:self-auto">
          <div className="inline-flex bg-slate-100/90 p-0.5 rounded-xl border border-slate-200/70">
            <button
              type="button"
              data-testid="admin-exams-view-compliance-btn"
              onClick={() => setViewMode('compliance')}
              className={`px-3 py-1.5 rounded-lg text-[11px] font-bold transition-all cursor-pointer ${
                viewMode === 'compliance' ? 'bg-white text-slate-900 shadow-2xs' : 'text-slate-500 hover:text-slate-800'
              }`}
            >
              Đề thi
            </button>
            <button
              type="button"
              data-testid="admin-exams-view-moderation-btn"
              onClick={() => setViewMode('moderation')}
              className={`px-3 py-1.5 rounded-lg text-[11px] font-bold transition-all cursor-pointer ${
                viewMode === 'moderation' ? 'bg-white text-rose-600 shadow-2xs' : 'text-slate-500 hover:text-slate-800'
              }`}
            >
              Duyệt giáo trình
            </button>
          </div>

          {onSwitchToLibrary && (
            <button
              type="button"
              data-testid="admin-exams-open-library-btn"
              onClick={onSwitchToLibrary}
              title="Mở thư viện giáo trình & tài liệu RAG"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-white hover:bg-slate-50 text-slate-700 border border-slate-200/90 text-xs font-semibold transition-colors shadow-2xs cursor-pointer"
            >
              <BookOpen className="w-3.5 h-3.5 text-[#008689]" />
              <span>Thư viện giáo trình</span>
            </button>
          )}
          <button
            type="button"
            data-testid="admin-exams-reprocess-fonts-btn"
            disabled={isReprocessingCorrupted}
            onClick={() => void handleBatchReprocessFonts()}
            title="Chỉ Quản trị viên: Quét toàn bộ giáo trình cũ bị lỗi font/lệch CMap và chạy OCR phục hồi + đồng bộ lại RAG"
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-300 text-xs font-bold transition-colors shadow-2xs cursor-pointer disabled:opacity-60"
          >
            {isReprocessingCorrupted ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <Wrench className="w-3.5 h-3.5" />
            )}
            <span>{isReprocessingCorrupted ? 'Đang quét OCR...' : 'Quét lỗi font toàn kho'}</span>
          </button>
        </div>
      </div>

      {viewMode === 'moderation' ? (
        <AdminModerationPanel actorEmail={actorEmail} onShowToast={onShowToast} />
      ) : (
        <>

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
              subtitle="Thống kê thực tế từ exam.db"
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
      <div className="bg-white border border-slate-200/80 rounded-2xl overflow-hidden shadow-2xs">
        <div className="px-5 py-3.5 border-b border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Layers className="w-4 h-4 text-[#008689]" />
            <h4 className="font-bold text-slate-900 text-sm">Danh sách bộ đề</h4>
            <span className="text-[11px] font-semibold text-slate-400">
              ({filteredExams.length}/{examsList.length})
            </span>
          </div>

          <div className="relative w-full sm:w-72">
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
                    {searchTerm ? 'Không tìm thấy bộ đề phù hợp với từ khóa.' : 'Chưa có đề thi nào trong CSDL exam.db.'}
                  </td>
                </tr>
              ) : (
                filteredExams.map((ex) => (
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
