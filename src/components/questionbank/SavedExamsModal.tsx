import React, { useState, useMemo, useEffect } from 'react';
import {
  FolderOpen,
  X,
  FileQuestion,
  Printer,
  Eye,
  ArrowLeft,
  Download,
  FileCode2,
  FileText,
  Search,
  Loader2,
  Send,
  Trash2,
} from 'lucide-react';
import { Question, UserProfile } from '../../types';
import { SavedExamItem } from './types';
import apiClient, { API_BASE } from '../../services/apiClient';
import MathRenderer from '../MathRenderer';
import { AssignToStudyGroupModal } from '../lecturer/AssignToStudyGroupModal';

interface SavedExamsModalProps {
  isOpen: boolean;
  onClose: () => void;
  savedExams: SavedExamItem[];
  onLoadExam: (exam: SavedExamItem) => void | Promise<void>;
  onDeleteExam: (id: string) => void;
  onQuickExportExam?: (exam: SavedExamItem, format: 'docx' | 'pdf' | 'moodle_xml') => void | Promise<void>;
  onOpenAssignModal?: (target: { questions: Question[]; title: string }) => void;
  currentUser?: UserProfile | null;
  onShowToast?: (
    type: 'success' | 'info' | 'warning' | 'error',
    title: string,
    message: string
  ) => void;
}

export const SavedExamsModal: React.FC<SavedExamsModalProps> = ({
  isOpen,
  onClose,
  savedExams,
  onLoadExam,
  onDeleteExam,
  onQuickExportExam,
  onOpenAssignModal,
  currentUser,
  onShowToast,
}) => {
  const [searchQuery, setSearchQuery] = useState('');
  const [previewExam, setPreviewExam] = useState<SavedExamItem | null>(null);
  const [previewQuestions, setPreviewQuestions] = useState<Question[]>([]);
  const [isLoadingPreview, setIsLoadingPreview] = useState(false);
  const [loadingAssignId, setLoadingAssignId] = useState<string | null>(null);
  const [assignTarget, setAssignTarget] = useState<{ questions: Question[]; title: string } | null>(null);

  useEffect(() => {
    if (!isOpen) {
      setPreviewExam(null);
      setPreviewQuestions([]);
      setSearchQuery('');
    }
  }, [isOpen]);

  const filteredExams = useMemo(() => {
    if (!searchQuery.trim()) return savedExams;
    const q = searchQuery.toLowerCase();
    return savedExams.filter(
      (ex) =>
        (ex.title || '').toLowerCase().includes(q) ||
        (ex.subject || '').toLowerCase().includes(q) ||
        (ex.faculty || '').toLowerCase().includes(q)
    );
  }, [savedExams, searchQuery]);

  if (!isOpen) return null;

  const handleOpenPreview = async (exam: SavedExamItem) => {
    setPreviewExam(exam);
    if (exam.questions && exam.questions.length > 0) {
      setPreviewQuestions(exam.questions);
      return;
    }
    setPreviewQuestions([]);
    setIsLoadingPreview(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/exams/${exam.id}`);
      if (res.ok) {
        const detail = await res.json();
        if (Array.isArray(detail?.questions)) {
          setPreviewQuestions(detail.questions);
        }
      }
    } catch {}
    finally {
      setIsLoadingPreview(false);
    }
  };

  const handleOpenAssignToGroup = async (exam: SavedExamItem) => {
    const openTarget = (target: { questions: Question[]; title: string }) => {
      if (onOpenAssignModal) onOpenAssignModal(target);
      else setAssignTarget(target);
    };
    if (exam.questions && exam.questions.length > 0) {
      openTarget({ questions: exam.questions, title: exam.title || 'Đề ôn tập / Thi thử' });
      return;
    }
    setLoadingAssignId(exam.id);
    try {
      const res = await apiClient.fetch(`${API_BASE}/exams/${exam.id}`);
      if (res.ok) {
        const detail = await res.json();
        if (Array.isArray(detail?.questions) && detail.questions.length > 0) {
          openTarget({ questions: detail.questions, title: exam.title || 'Đề ôn tập / Thi thử' });
          return;
        }
      }
      onShowToast?.('warning', 'Không có câu hỏi', 'Đề thi này chưa có danh sách câu hỏi để chuyển vào nhóm lớp.');
    } catch {
      onShowToast?.('error', 'Lỗi tải đề thi', 'Không thể lấy dữ liệu câu hỏi của đề thi.');
    } finally {
      setLoadingAssignId(null);
    }
  };

  return (
    <div data-testid="qbank-saved-exams-modal" className="fixed inset-0 z-50 flex items-center justify-center backdrop-blur-sm bg-slate-900/50 p-4 no-print">
      <div className="bg-white rounded-3xl border border-slate-200 shadow-2xl max-w-3xl w-full max-h-[88vh] flex flex-col overflow-hidden animate-fade-in">
        {/* Modal Header */}
        <div className="p-5 border-b border-slate-100 flex items-center justify-between bg-slate-50/70">
          <div className="flex items-center gap-2.5">
            {previewExam ? (
              <button
                data-testid="qbank-saved-preview-back-btn"
                type="button"
                onClick={() => setPreviewExam(null)}
                className="w-9 h-9 rounded-xl bg-white border border-slate-200 text-slate-700 hover:bg-slate-100 flex items-center justify-center cursor-pointer"
                title="Quay lại danh sách đề"
              >
                <ArrowLeft className="w-4 h-4" />
              </button>
            ) : (
              <div className="w-9 h-9 rounded-xl bg-teal-50 text-[#008689] flex items-center justify-center font-bold">
                <FolderOpen className="w-5 h-5" />
              </div>
            )}
            <div>
              <h3 className="text-sm font-bold text-slate-800">
                {previewExam ? `Xem nhanh đề thi: ${previewExam.title}` : 'Kho Đề Thi Đã Sinh & Đóng Gói'}
              </h3>
              <p className="text-[11px] text-slate-500">
                {previewExam
                  ? `Môn: ${previewExam.subject} • ${previewQuestions.length || previewExam.questionCount} câu • ${previewExam.durationMinutes} phút`
                  : 'Xem trước nội dung, xuất nhanh Word/PDF hoặc nạp vào bản in A4 & phiếu OMR'}
              </p>
            </div>
          </div>

          <button
            data-testid="qbank-saved-close-x-btn"
            onClick={onClose}
            className="p-1.5 rounded-xl text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition-colors cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Body */}
        {previewExam ? (
          <div className="p-5 overflow-y-auto space-y-3 flex-1 bg-slate-50/40">
            {isLoadingPreview ? (
              <div className="py-12 flex flex-col items-center justify-center gap-2 text-xs text-slate-500">
                <Loader2 className="w-6 h-6 animate-spin text-[#008689]" />
                <span>Đang tải danh sách câu hỏi của đề thi...</span>
              </div>
            ) : previewQuestions.length === 0 ? (
              <div className="py-10 text-center space-y-2 bg-white rounded-2xl border border-slate-200 p-6">
                <FileQuestion className="w-8 h-8 text-amber-500 mx-auto" />
                <p className="text-xs font-bold text-slate-700">
                  Không có dữ liệu chi tiết câu hỏi cho bản ghi này
                </p>
                <p className="text-[11px] text-slate-500 max-w-md mx-auto">
                  Đề thi cũ được lưu trước khi hệ thống đồng bộ trọn bộ câu hỏi về kho đề thi.
                </p>
              </div>
            ) : (
              previewQuestions.map((q, idx) => (
                <div key={q.id || idx} className="p-4 rounded-2xl bg-white border border-slate-200 space-y-2 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold text-[#008689]">
                      Câu {idx + 1} ({q.questionType || 'SINGLE_CHOICE'})
                    </span>
                    <span className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 text-[10px] font-semibold">
                      {q.bloomLevel}
                    </span>
                  </div>
                  <div className="font-semibold text-slate-900 leading-relaxed">
                    <MathRenderer content={q.question} />
                  </div>
                  {q.statements && q.statements.length > 0 ? (
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5 pt-1">
                      {q.statements.map((st, sIdx) => (
                        <div key={st.id || sIdx} className={`px-2.5 py-1.5 rounded-lg border text-[11px] flex items-center justify-between gap-2 ${st.isCorrect ? 'bg-emerald-50 border-emerald-200' : 'bg-slate-50 border-slate-200'}`}>
                          <span className="truncate"><strong>{st.label || String.fromCharCode(97 + sIdx)})</strong> <MathRenderer content={st.text} inline /></span>
                          <span className="font-bold shrink-0">{st.isCorrect ? 'Đ' : 'S'}</span>
                        </div>
                      ))}
                    </div>
                  ) : q.questionType === 'SHORT_ANSWER' ? (
                    <div className="px-2.5 py-1.5 rounded-lg bg-amber-50 border border-amber-200 text-[11px] font-bold text-slate-800">
                      Đáp án ngắn: {String(q.shortAnswer || '')}
                    </div>
                  ) : q.questionType === 'ESSAY' ? (
                    <div className="px-2.5 py-1.5 rounded-lg bg-rose-50 border border-rose-200 text-[11px] text-rose-900">
                      Tự luận {q.essayRubric?.length ? `(${q.essayRubric.length} ý chấm Rubric)` : ''}
                    </div>
                  ) : (
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5 pt-1">
                      {(q.options || []).map((opt) => {
                        const isCorr = opt.id === q.correctAnswerId || (q.correctAnswerIds || []).includes(opt.id);
                        return (
                          <div
                            key={opt.id}
                            className={`px-2.5 py-1.5 rounded-lg border text-[11px] flex items-start gap-1.5 ${
                              isCorr ? 'bg-emerald-50 border-emerald-300 font-bold text-emerald-950' : 'bg-slate-50 border-slate-200 text-slate-700'
                            }`}
                          >
                            <span>{opt.label}.</span>
                            <span className="flex-1"><MathRenderer content={opt.text} inline /></span>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>
              ))
            )}
          </div>
        ) : (
          <div className="p-5 overflow-y-auto space-y-3 flex-1">
            {savedExams.length > 0 && (
              <div className="relative">
                <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  data-testid="qbank-saved-search-input"
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Tìm đề thi theo tên đề, học phần hoặc khoa..."
                  className="w-full pl-8 pr-3 py-2 rounded-xl border border-slate-200 bg-slate-50 focus:bg-white focus:border-[#008689] text-xs outline-none"
                />
              </div>
            )}

            {filteredExams.length === 0 ? (
              <div className="py-12 text-center space-y-2">
                <FileQuestion className="w-10 h-10 text-slate-300 mx-auto" />
                <p className="text-xs font-semibold text-slate-700">
                  {savedExams.length === 0
                    ? 'Chưa có đề thi nào trong kho lưu trữ'
                    : 'Không tìm thấy đề thi phù hợp từ khóa'}
                </p>
                <p className="text-[11px] text-slate-400 max-w-sm mx-auto">
                  Mỗi khi bạn thực hiện xuất bản đề thi (Word, PDF, QTI), bài thi sẽ được lưu tự động tại đây để bạn có thể xem lại và in bất kỳ lúc nào.
                </p>
              </div>
            ) : (
              filteredExams.map((exam) => (
                <div
                  key={exam.id}
                  data-exam-id={exam.id}
                  className="p-4 rounded-2xl border border-slate-200 hover:border-[#008689] bg-white transition-all space-y-2.5 shadow-sm"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <h4 className="text-xs font-bold text-slate-900">{exam.title}</h4>
                      <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-500 mt-1">
                        <span className="font-semibold text-teal-800 bg-teal-50 px-2 py-0.5 rounded-md border border-teal-200">
                          Môn: {exam.subject}
                        </span>
                        <span>•</span>
                        <span>{exam.questionCount} câu hỏi</span>
                        <span>•</span>
                        <span>{exam.durationMinutes} phút</span>
                        <span>•</span>
                        <span className="font-bold text-[#008689]">
                          {exam.examCodes?.length || 4} mã đề ({exam.examCodes?.join(', ') || '101-104'})
                        </span>
                      </div>
                    </div>
                    <span className="text-[10px] text-slate-400 font-mono">
                      {exam.createdAt}
                    </span>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-100 text-xs">
                    <span className="text-slate-500 text-[11px] truncate max-w-[220px]">
                      {exam.university} — {exam.faculty}
                    </span>

                    <div className="flex flex-wrap items-center gap-1.5">
                      <button
                        data-testid={`qbank-saved-preview-${exam.id}-btn`}
                        type="button"
                        onClick={() => void handleOpenPreview(exam)}
                        className="w-8 h-8 rounded-xl border border-slate-200 hover:border-[#008689] text-slate-700 hover:text-[#008689] flex items-center justify-center transition-colors cursor-pointer"
                        title="Xem chi tiết các câu hỏi trong đề"
                        aria-label="Xem đề"
                      >
                        <Eye className="w-4 h-4" />
                      </button>

                      <button
                        data-testid={`qbank-saved-assign-group-${exam.id}-btn`}
                        type="button"
                        disabled={loadingAssignId === exam.id}
                        onClick={() => void handleOpenAssignToGroup(exam)}
                        className="w-8 h-8 rounded-xl bg-teal-50 hover:bg-teal-100 text-[#008689] border border-teal-200 flex items-center justify-center transition-colors cursor-pointer disabled:opacity-50"
                        title="Setup đề & chuyển vào nhóm lớp HS/SV"
                        aria-label="Chuyển vào nhóm lớp"
                      >
                        {loadingAssignId === exam.id ? (
                          <Loader2 className="w-4 h-4 animate-spin" />
                        ) : (
                          <Send className="w-4 h-4" />
                        )}
                      </button>

                      {onQuickExportExam && (
                        <>
                          <button
                            data-testid={`qbank-saved-export-docx-${exam.id}-btn`}
                            type="button"
                            onClick={() => void onQuickExportExam(exam, 'docx')}
                            className="w-8 h-8 rounded-xl bg-blue-50 hover:bg-blue-100 text-blue-700 border border-blue-200 flex items-center justify-center transition-colors cursor-pointer"
                            title="Xuất trực tiếp tệp Microsoft Word"
                            aria-label="Xuất Word"
                          >
                            <FileText className="w-4 h-4" />
                          </button>
                          <button
                            data-testid={`qbank-saved-export-pdf-${exam.id}-btn`}
                            type="button"
                            onClick={() => void onQuickExportExam(exam, 'pdf')}
                            className="w-8 h-8 rounded-xl bg-indigo-50 hover:bg-indigo-100 text-indigo-700 border border-indigo-200 flex items-center justify-center transition-colors cursor-pointer"
                            title="Xuất trực tiếp PDF + Phiếu OMR"
                            aria-label="Xuất PDF"
                          >
                            <Download className="w-4 h-4" />
                          </button>
                          <button
                            data-testid={`qbank-saved-export-moodle-xml-${exam.id}-btn`}
                            type="button"
                            onClick={() => void onQuickExportExam(exam, 'moodle_xml')}
                            className="w-8 h-8 rounded-xl bg-teal-50 hover:bg-teal-100 text-[#008689] border border-teal-200 flex items-center justify-center transition-colors cursor-pointer"
                            title="Xuất trực tiếp Moodle XML (.xml) cho UTH Courses"
                            aria-label="Xuất Moodle XML"
                          >
                            <FileCode2 className="w-4 h-4" />
                          </button>
                        </>
                      )}

                      <button
                        data-testid={`qbank-saved-load-${exam.id}-btn`}
                        type="button"
                        onClick={() => void onLoadExam(exam)}
                        className="w-8 h-8 rounded-xl bg-[#008689] hover:bg-[#006f72] text-white flex items-center justify-center shadow-sm transition-colors cursor-pointer"
                        title="Mở trên bản in A4"
                        aria-label="Mở trên bản in A4"
                      >
                        <Printer className="w-4 h-4" />
                      </button>

                      <button
                        data-testid={`qbank-saved-delete-${exam.id}-btn`}
                        type="button"
                        onClick={() => onDeleteExam(exam.id)}
                        className="w-8 h-8 rounded-xl border border-rose-200/80 text-rose-600 hover:bg-rose-50 flex items-center justify-center transition-colors cursor-pointer"
                        title="Xóa đề thi khỏi kho"
                        aria-label="Xóa đề"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  </div>
                </div>
              ))
            )}
          </div>
        )}

        {/* Modal Footer */}
        <div className="p-4 bg-slate-50 border-t border-slate-200 flex items-center justify-between text-xs gap-2 flex-wrap">
          <span className="text-slate-500">
            {previewExam
              ? `Mã nhận dạng: ${previewExam.id}`
              : <>Tổng cộng: <strong>{savedExams.length}</strong> bài thi đã lưu</>}
          </span>
          <div className="flex items-center gap-2">
            {previewExam && (
              <button
                data-testid="qbank-saved-preview-load-btn"
                type="button"
                onClick={() => void onLoadExam({ ...previewExam, questions: previewQuestions.length > 0 ? previewQuestions : previewExam.questions })}
                className="px-4 py-2 rounded-xl bg-[#008689] hover:bg-[#006f72] text-white font-bold flex items-center gap-1.5 cursor-pointer"
              >
                <Printer className="w-3.5 h-3.5" />
                <span>Mở đề này trên bản in A4</span>
              </button>
            )}
            <button
              data-testid="qbank-saved-close-btn"
              onClick={onClose}
              className="px-4 py-2 rounded-xl bg-white border border-slate-200 hover:bg-slate-100 text-slate-700 font-bold cursor-pointer"
            >
              Đóng
            </button>
          </div>
        </div>
      </div>

      {!onOpenAssignModal && (
        <AssignToStudyGroupModal
          isOpen={!!assignTarget}
          onClose={() => setAssignTarget(null)}
          currentUser={currentUser || null}
          questions={assignTarget?.questions || []}
          defaultTitle={assignTarget?.title || 'Đề ôn tập / Thi thử'}
          onShowToast={onShowToast}
        />
      )}
    </div>
  );
};
