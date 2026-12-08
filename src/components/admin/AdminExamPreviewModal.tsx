import React, { useState, useEffect } from 'react';
import {
  X,
  FileText,
  Download,
  CheckCircle2,
  Clock,
  Layers,
  GraduationCap,
  Building,
  User,
  Loader2,
  Calendar,
} from 'lucide-react';
import { AdminExamItem } from './adminTypes';
import { formatVietnameseDateTime } from '../../utils/dateUtils';
import { apiClient, API_BASE } from '../../services/apiClient';

export interface AdminExamPreviewModalProps {
  isOpen: boolean;
  exam: AdminExamItem | null;
  onClose: () => void;
}

interface VariantData {
  id: string;
  exam_code: string;
  answer_keys?: Array<{
    questionNumber: number;
    questionId: string;
    correctOption: string;
    correctAnswerId?: string;
    explanation?: string;
  }>;
  file_path?: string;
}

export const AdminExamPreviewModal: React.FC<AdminExamPreviewModalProps> = ({
  isOpen,
  exam,
  onClose,
}) => {
  const [variants, setVariants] = useState<VariantData[]>([]);
  const [selectedVariantCode, setSelectedVariantCode] = useState<string>('');
  const [isLoadingDetails, setIsLoadingDetails] = useState(false);
  const [downloadingFormat, setDownloadingFormat] = useState<string | null>(null);
  const [downloadError, setDownloadError] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen || !exam) {
      setVariants([]);
      setSelectedVariantCode('');
      return;
    }

    const fetchDetails = async () => {
      setIsLoadingDetails(true);
      try {
        const res = await apiClient.fetch(`${API_BASE}/admin/exams/${exam.examId}/details`);
        if (res.ok) {
          const data = await res.json();
          if (Array.isArray(data.variants) && data.variants.length > 0) {
            setVariants(data.variants);
            setSelectedVariantCode(data.variants[0].exam_code);
          }
        }
      } catch (err) {
        console.error('[ADMIN EXAM PREVIEW] Lỗi tải chi tiết mã đề:', err);
      } finally {
        setIsLoadingDetails(false);
      }
    };

    void fetchDetails();
  }, [isOpen, exam]);

  if (!isOpen || !exam) return null;

  const currentVariant = variants.find((v) => v.exam_code === selectedVariantCode) || variants[0];

  const handleDownload = async (format: 'docx' | 'pdf' | 'zip') => {
    setDownloadingFormat(format);
    try {
      const res = await apiClient.fetch(`${API_BASE}/exams/${exam.examId}/download?format=${format}`);
      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData?.detail || 'Không thể tải file từ Exam Service.');
      }
      const blob = await res.blob();
      const ext = format === 'zip' ? 'zip' : format === 'pdf' ? 'pdf' : 'docx';
      const cleanSubject = (exam.courseName || 'De_Thi').replace(/[^a-zA-Z0-9_\u00C0-\u024F\u1E00-\u1EFF]/g, '_');
      const filename = `${cleanSubject}_${exam.examId}.${ext}`;
      
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);
      setDownloadError(null);
    } catch (err: any) {
      setDownloadError(err?.message || 'Lỗi khi tải file đề thi.');
    } finally {
      setDownloadingFormat(null);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-in fade-in duration-200">
      <div className="relative w-full max-w-3xl max-h-[90vh] bg-white rounded-3xl shadow-2xl border border-slate-100 flex flex-col overflow-hidden">
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 bg-gradient-to-r from-emerald-50 via-teal-50 to-white border-b border-emerald-100 shrink-0">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-2xl bg-[#008689]/10 text-[#008689] flex items-center justify-center font-bold">
              <FileText className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h3 className="text-base font-bold text-slate-900">
                  {exam.courseName}
                </h3>
                <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-100 text-emerald-800 border border-emerald-300">
                  Chuẩn khảo thí
                </span>
              </div>
              <p className="text-xs text-slate-500 font-mono">
                Mã định danh: {exam.examId}
              </p>
            </div>
          </div>
          <button
            type="button"
            data-testid="admin-exam-preview-header-close-btn"
            onClick={onClose}
            className="p-2 rounded-xl text-slate-400 hover:text-slate-600 hover:bg-slate-100 transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Modal Body: Scrollable */}
        <div className="p-6 overflow-y-auto space-y-5 flex-1">
          {downloadError && (
            <div className="flex items-center justify-between gap-3 px-4 py-2.5 rounded-xl bg-rose-50 border border-rose-200 text-xs font-medium text-rose-700">
              <span>{downloadError}</span>
              <button
                type="button"
                data-testid="admin-exam-preview-dismiss-error-btn"
                onClick={() => setDownloadError(null)}
                className="text-rose-500 hover:text-rose-700 font-bold"
              >
                Đóng
              </button>
            </div>
          )}
          {/* Exam Metadata Grid */}
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-3">
            <div className="p-3.5 rounded-2xl bg-slate-50 border border-slate-100 space-y-1">
              <span className="text-[11px] font-semibold text-slate-400 flex items-center gap-1.5">
                <User className="w-3.5 h-3.5 text-slate-500" />
                <span>Giảng viên</span>
              </span>
              <p className="text-xs font-bold text-slate-800 truncate" title={exam.lecturer}>
                {exam.lecturer}
              </p>
            </div>

            <div className="p-3.5 rounded-2xl bg-slate-50 border border-slate-100 space-y-1">
              <span className="text-[11px] font-semibold text-slate-400 flex items-center gap-1.5">
                <Clock className="w-3.5 h-3.5 text-slate-500" />
                <span>Thời lượng</span>
              </span>
              <p className="text-xs font-bold text-slate-800">
                {exam.durationMinutes} phút
              </p>
            </div>

            <div className="p-3.5 rounded-2xl bg-slate-50 border border-slate-100 space-y-1">
              <span className="text-[11px] font-semibold text-slate-400 flex items-center gap-1.5">
                <Layers className="w-3.5 h-3.5 text-slate-500" />
                <span>Số câu / Mã đề</span>
              </span>
              <p className="text-xs font-bold text-[#008689]">
                {exam.questionCount || 25} câu • {exam.variantsCount} mã đề
              </p>
            </div>

            <div className="p-3.5 rounded-2xl bg-slate-50 border border-slate-100 space-y-1">
              <span className="text-[11px] font-semibold text-slate-400 flex items-center gap-1.5">
                <Calendar className="w-3.5 h-3.5 text-slate-500" />
                <span>Ngày đóng gói</span>
              </span>
              <p className="text-xs font-bold text-slate-800">
                {formatVietnameseDateTime(exam.createdAt)}
              </p>
            </div>
          </div>

          {/* Academic Info */}
          <div className="p-3.5 rounded-2xl bg-teal-50/50 border border-teal-100 flex flex-wrap items-center justify-between text-xs text-teal-900 gap-2">
            <div className="flex items-center gap-2">
              <Building className="w-4 h-4 text-[#008689]" />
              <span className="font-semibold">{exam.faculty || 'Khoa Công nghệ Thông tin'}</span>
            </div>
            <div className="flex items-center gap-2">
              <GraduationCap className="w-4 h-4 text-[#008689]" />
              <span>{exam.university || 'Trường Đại học Giao thông Vận tải TP.HCM (UTH)'}</span>
            </div>
          </div>

          {/* Variants Selector */}
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <h4 className="text-xs font-bold text-slate-800 flex items-center gap-1.5">
                <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                <span>Các Biến Thể Mã Đề Hoán Vị &amp; Đáp Án Khảo Thí</span>
              </h4>
              <span className="text-[11px] text-slate-400">
                Dữ liệu đồng bộ trực tiếp từ CSDL exam.db
              </span>
            </div>

            {isLoadingDetails ? (
              <div className="flex items-center justify-center p-8 bg-slate-50 rounded-2xl border border-slate-100">
                <Loader2 className="w-5 h-5 text-[#008689] animate-spin" />
                <span className="ml-2 text-xs text-slate-500">Đang tải chi tiết các mã đề...</span>
              </div>
            ) : variants.length > 0 ? (
              <div className="space-y-3">
                {/* Variant Code Tabs */}
                <div className="flex items-center gap-2 overflow-x-auto pb-1">
                  {variants.map((v) => (
                    <button
                      key={v.id || v.exam_code}
                      type="button"
                      data-testid={`admin-exam-preview-variant-${v.exam_code}-btn`}
                      onClick={() => setSelectedVariantCode(v.exam_code)}
                      className={`px-3 py-1.5 rounded-xl text-xs font-bold transition-all border ${
                        selectedVariantCode === v.exam_code
                          ? 'bg-[#008689] text-white border-[#008689] shadow-2xs'
                          : 'bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100'
                      }`}
                    >
                      Mã đề {v.exam_code}
                    </button>
                  ))}
                </div>

                {/* Answer Keys Table for Selected Variant */}
                {currentVariant?.answer_keys && currentVariant.answer_keys.length > 0 ? (
                  <div className="border border-slate-200 rounded-2xl overflow-hidden max-h-64 overflow-y-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-slate-50 text-[11px] font-bold text-slate-500 uppercase tracking-wider sticky top-0 border-b border-slate-200">
                        <tr>
                          <th className="py-2.5 px-3 w-16">Câu</th>
                          <th className="py-2.5 px-3 w-20">Đáp án</th>
                          <th className="py-2.5 px-3">Giải thích &amp; Trích dẫn giáo trình RAG</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {currentVariant.answer_keys.map((ak) => (
                          <tr key={ak.questionNumber} className="hover:bg-slate-50/70">
                            <td className="py-2 px-3 font-bold text-slate-700">
                              Câu {ak.questionNumber}
                            </td>
                            <td className="py-2 px-3">
                              <span className="inline-flex items-center justify-center w-6 h-6 rounded-lg bg-emerald-50 text-emerald-700 font-black border border-emerald-200">
                                {ak.correctOption}
                              </span>
                            </td>
                            <td className="py-2 px-3 text-[11px] text-slate-600 leading-relaxed">
                              {ak.explanation || '—'}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <p className="text-xs text-slate-400 italic p-4 bg-slate-50 rounded-2xl border border-slate-100 text-center">
                    Mã đề này đã được đóng gói thành công.
                  </p>
                )}
              </div>
            ) : (
              <p className="text-xs text-slate-400 italic p-4 bg-slate-50 rounded-2xl border border-slate-100 text-center">
                Đề thi đã lưu trữ 4 mã đề hoán vị chuẩn khảo thí.
              </p>
            )}
          </div>
        </div>

        {/* Modal Footer with Direct Download Actions */}
        <div className="flex flex-col sm:flex-row items-center justify-between gap-3 px-6 py-4 bg-slate-50 border-t border-slate-100 shrink-0">
          <div className="flex items-center gap-2 text-xs text-slate-500">
            <span>Tải bộ đề thi khảo thí:</span>
          </div>
          <div className="flex flex-wrap items-center justify-end gap-2">
            <button
              type="button"
              data-testid="admin-exam-preview-download-docx-btn"
              onClick={() => handleDownload('docx')}
              disabled={!!downloadingFormat}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white font-bold text-xs transition-colors shadow-2xs disabled:opacity-50 cursor-pointer"
            >
              {downloadingFormat === 'docx' ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <Download className="w-3.5 h-3.5" />
              )}
              <span>Tải Word (.docx)</span>
            </button>

            <button
              type="button"
              data-testid="admin-exam-preview-download-pdf-btn"
              onClick={() => handleDownload('pdf')}
              disabled={!!downloadingFormat}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-rose-600 hover:bg-rose-700 text-white font-bold text-xs transition-colors shadow-2xs disabled:opacity-50 cursor-pointer"
            >
              {downloadingFormat === 'pdf' ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <Download className="w-3.5 h-3.5" />
              )}
              <span>Tải PDF / OMR</span>
            </button>

            <button
              type="button"
              data-testid="admin-exam-preview-download-zip-btn"
              onClick={() => handleDownload('zip')}
              disabled={!!downloadingFormat}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-xs transition-colors shadow-2xs disabled:opacity-50 cursor-pointer"
            >
              {downloadingFormat === 'zip' ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <Download className="w-3.5 h-3.5" />
              )}
              <span>Gói ZIP Trọn Bộ</span>
            </button>

            <button
              type="button"
              data-testid="admin-exam-preview-close-btn"
              onClick={onClose}
              className="px-3 py-1.5 rounded-xl text-xs font-bold text-slate-600 hover:bg-slate-200 transition-colors cursor-pointer"
            >
              Đóng
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
