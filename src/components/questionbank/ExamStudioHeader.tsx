import React from 'react';
import {
  GraduationCap,
  Building2,
  BookOpen,
  FileText,
  Shuffle,
  FolderOpen,
  Download,
  FileSpreadsheet,
  KeyRound,
  Archive,
  Loader2,
  Eye,
  ListChecks,
  BarChart3,
  Plus,
  X,
  Save,
  Send,
  ScanLine,
} from 'lucide-react';
import { SavedExamItem } from './types';

interface ExamStudioHeaderProps {
  universityName: string;
  onUniversityNameChange: (val: string) => void;
  facultyName: string;
  onFacultyNameChange: (val: string) => void;
  subjectName: string;
  onSubjectNameChange: (val: string) => void;
  subjects: string[];
  examTitle: string;
  onExamTitleChange: (val: string) => void;
  examCodeCount: number;
  onExamCodeCountChange: (count: number) => void;
  availableCodes: string[];
  onCustomCodesChange: (codes: string[]) => void;
  examDuration: number;
  onExamDurationChange: (duration: number) => void;
  onReshuffleCodes: () => void;
  savedExams: SavedExamItem[];
  onOpenExamHistory: () => void;
  targetQuestionsCount: number;
  isExporting: string | null;
  onExport: (format: 'docx' | 'pdf' | 'qti') => void;
  onExportOmr?: () => void;
  onSaveExam?: () => void;
  onAssignToGroup?: () => void;
  isSavingExam?: boolean;
  onDownloadAnswerKey: () => void;
  viewMode: 'preview_paper' | 'question_list' | 'answer_key' | 'analytics';
  onViewModeChange: (mode: 'preview_paper' | 'question_list' | 'answer_key' | 'analytics') => void;
  availableCodesCount: number;
  filteredQuestionsCount: number;
}

export const ExamStudioHeader: React.FC<ExamStudioHeaderProps> = ({
  universityName,
  onUniversityNameChange,
  facultyName,
  onFacultyNameChange,
  subjectName,
  onSubjectNameChange,
  subjects,
  examTitle,
  onExamTitleChange,
  examCodeCount,
  onExamCodeCountChange,
  availableCodes,
  onCustomCodesChange,
  examDuration,
  onExamDurationChange,
  onReshuffleCodes,
  savedExams,
  onOpenExamHistory,
  targetQuestionsCount,
  isExporting,
  onExport,
  onExportOmr,
  onSaveExam,
  onAssignToGroup,
  isSavingExam = false,
  onDownloadAnswerKey,
  viewMode,
  onViewModeChange,
  availableCodesCount,
  filteredQuestionsCount,
}) => {
  const [durationInput, setDurationInput] = React.useState<string>(String(examDuration || 60));

  React.useEffect(() => {
    setDurationInput(String(examDuration || 60));
  }, [examDuration]);

  const presetDurations = [15, 30, 45, 60, 90, 120];
  const hasPresetMatch = presetDurations.includes(examDuration);

  const handleAddCustomCode = () => {
    if (availableCodes.length >= 12) return;
    let candidateNum = 101 + availableCodes.length;
    while (availableCodes.includes(String(candidateNum))) {
      candidateNum += 1;
    }
    onCustomCodesChange([...availableCodes, String(candidateNum)]);
  };

  const handleUpdateCodeAt = (idx: number, rawVal: string) => {
    const clean = rawVal.slice(0, 16);
    const next = [...availableCodes];
    next[idx] = clean;
    onCustomCodesChange(next);
  };

  const handleCommitCodeAt = (idx: number) => {
    const cur = (availableCodes[idx] || '').trim();
    const fallback = String(101 + idx);
    const desired = cur || fallback;
    const isDuplicate = availableCodes.some((c, i) => i !== idx && c.trim() === desired);
    const next = [...availableCodes];
    next[idx] = isDuplicate ? `${desired}-${idx + 1}` : desired;
    onCustomCodesChange(next);
  };

  const handleRemoveCodeAt = (idx: number) => {
    if (availableCodes.length <= 1) return;
    onCustomCodesChange(availableCodes.filter((_, i) => i !== idx));
  };

  return (
    <div data-testid="qbank-studio-header" className="bg-white rounded-xl border border-slate-200 p-4 sm:p-5 shadow-sm space-y-3.5 no-print">
      {/* Hàng trên: Cụm form thông tin (trái) + 5 Nút chức năng thu gọn (phải) */}
      <div className="flex flex-col 2xl:flex-row 2xl:items-start justify-between gap-3 pb-3 border-b border-slate-100">
        {/* Cụm Form Thông Tin (Góc Trên Bên Trái) */}
        <div className="flex-1 min-w-0 bg-slate-50/70 p-2.5 rounded-xl border border-slate-200/80 space-y-2">
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 xl:grid-cols-[1.1fr_1fr_1fr_1.15fr_1.1fr_1.2fr] gap-2">
            {/* 1. Tên trường / Học viện */}
            <div className="flex flex-col gap-1 min-w-0">
              <label className="text-[10px] font-bold text-slate-700 flex items-center gap-1 truncate">
                <GraduationCap className="w-3 h-3 text-[#008689] shrink-0" />
                <span className="truncate">Trường / Học viện:</span>
              </label>
              <input
                data-testid="qbank-header-university-input"
                type="text"
                value={universityName}
                onChange={(e) => onUniversityNameChange(e.target.value)}
                placeholder="VD: TRƯỜNG ĐH GIAO THÔNG VẬN TẢI TP.HCM"
                className="h-8 px-2.5 rounded-lg border border-slate-200 text-xs font-semibold text-slate-800 focus:outline-none focus:border-[#008689] focus:ring-1 focus:ring-[#008689] bg-white transition-all shadow-2xs"
              />
            </div>

            {/* 2. Tên Khoa / Viện */}
            <div className="flex flex-col gap-1 min-w-0">
              <label className="text-[10px] font-bold text-slate-700 flex items-center gap-1 truncate">
                <Building2 className="w-3 h-3 text-[#008689] shrink-0" />
                <span className="truncate">Khoa / Viện:</span>
              </label>
              <input
                data-testid="qbank-header-faculty-input"
                type="text"
                value={facultyName}
                onChange={(e) => onFacultyNameChange(e.target.value)}
                placeholder="VD: KHOA CÔNG NGHỆ THÔNG TIN"
                className="h-8 px-2.5 rounded-lg border border-slate-200 text-xs font-semibold text-slate-800 focus:outline-none focus:border-[#008689] focus:ring-1 focus:ring-[#008689] bg-white transition-all shadow-2xs"
              />
            </div>

            {/* 3. Tên học phần / Môn */}
            <div className="flex flex-col gap-1 min-w-0">
              <label className="text-[10px] font-bold text-slate-700 flex items-center justify-between">
                <span className="flex items-center gap-1 truncate">
                  <BookOpen className="w-3 h-3 text-[#008689] shrink-0" />
                  <span className="truncate">Học phần / Môn:</span>
                </span>
                {subjects.length > 0 && (
                  <span className="text-[9px] text-slate-400 font-normal shrink-0">
                    (chọn/sửa)
                  </span>
                )}
              </label>
              <div className="relative">
                <input
                  data-testid="qbank-header-subject-input"
                  type="text"
                  list="exam-subject-datalist"
                  value={subjectName}
                  onChange={(e) => onSubjectNameChange(e.target.value)}
                  placeholder="VD: Kinh tế vi mô"
                  className="w-full h-8 px-2.5 rounded-lg border border-slate-200 text-xs font-semibold text-slate-800 focus:outline-none focus:border-[#008689] focus:ring-1 focus:ring-[#008689] bg-white transition-all shadow-2xs"
                />
                <datalist id="exam-subject-datalist">
                  {subjects.map((s) => (
                    <option key={s} value={s.replace(/\.[^/.]+$/, '')}>
                      {s.replace(/\.[^/.]+$/, '')}
                    </option>
                  ))}
                </datalist>
              </div>
            </div>

            {/* 4. Tiêu đề kỳ thi */}
            <div className="flex flex-col gap-1 min-w-0">
              <label className="text-[10px] font-bold text-slate-700 flex items-center gap-1 truncate">
                <FileText className="w-3 h-3 text-[#008689] shrink-0" />
                <span className="truncate">Tiêu đề kỳ thi:</span>
              </label>
              <input
                data-testid="qbank-header-exam-title-input"
                type="text"
                value={examTitle}
                onChange={(e) => onExamTitleChange(e.target.value)}
                placeholder="VD: ĐỀ THI KẾT THÚC HỌC PHẦN"
                className="h-8 px-2.5 rounded-lg border border-slate-200 text-xs font-semibold text-slate-800 focus:outline-none focus:border-[#008689] focus:ring-1 focus:ring-[#008689] bg-white transition-all shadow-2xs"
              />
            </div>

            {/* 5. Thời lượng (phút) */}
            <div className="flex flex-col gap-1 min-w-0">
              <label className="text-[10px] font-bold text-slate-700 truncate">
                Thời lượng (phút):
              </label>
              <div className="flex items-center gap-1 flex-nowrap min-w-0">
                <div className="relative flex items-center flex-1 min-w-[54px]">
                  <input
                    data-testid="qbank-header-duration-input"
                    type="number"
                    min={1}
                    max={360}
                    value={durationInput}
                    onChange={(e) => {
                      const raw = e.target.value;
                      setDurationInput(raw);
                      const n = Number(raw);
                      if (raw.trim() !== '' && Number.isFinite(n) && n >= 1) {
                        onExamDurationChange(Math.min(360, Math.round(n)));
                      }
                    }}
                    onBlur={() => {
                      const n = Number(durationInput);
                      const clamped = Number.isFinite(n) && n >= 1 ? Math.min(360, Math.round(n)) : (examDuration || 60);
                      onExamDurationChange(clamped);
                      setDurationInput(String(clamped));
                    }}
                    title="Nhập số phút kiểm tra tùy ý (1–360 phút)"
                    className="w-full h-8 pl-2 pr-4 rounded-lg border border-slate-200 text-xs font-bold text-slate-800 bg-white focus:outline-none focus:border-[#008689] shadow-2xs"
                  />
                  <span className="absolute right-1.5 text-[10px] text-slate-400 font-semibold pointer-events-none">p</span>
                </div>

                <select
                  data-testid="qbank-header-duration-select"
                  value={hasPresetMatch ? examDuration : 'custom'}
                  onChange={(e) => {
                    const v = e.target.value;
                    if (v !== 'custom') {
                      const num = Number(v);
                      onExamDurationChange(num);
                      setDurationInput(String(num));
                    }
                  }}
                  title="Chọn nhanh mốc thời gian phổ biến"
                  className="w-14 shrink-0 h-8 px-1 rounded-lg border border-slate-200 text-[11px] font-semibold text-slate-600 bg-white focus:outline-none focus:border-[#008689] shadow-2xs cursor-pointer"
                >
                  {presetDurations.map((m) => (
                    <option key={m} value={m}>{m}p</option>
                  ))}
                  {!hasPresetMatch && (
                    <option value="custom">{examDuration}p</option>
                  )}
                </select>
              </div>
            </div>

            {/* 6. Số mã đề & Nút Trộn mã (luôn cùng hàng, không rớt xuống dưới) */}
            <div className="flex flex-col gap-1 min-w-0">
              <label className="text-[10px] font-bold text-slate-700 flex items-center justify-between">
                <span className="truncate">Số mã đề &amp; Trộn:</span>
                <span className="text-[10px] text-[#008689] font-bold shrink-0">{availableCodes.length} mã</span>
              </label>
              <div className="flex items-center gap-1 flex-nowrap min-w-0">
                <select
                  data-testid="qbank-header-code-count-select"
                  value={[1, 2, 4, 6, 8].includes(examCodeCount) ? examCodeCount : 'custom'}
                  onChange={(e) => {
                    const n = Number(e.target.value);
                    if (Number.isFinite(n) && n > 0) onExamCodeCountChange(n);
                  }}
                  className="flex-1 min-w-0 h-8 px-2 rounded-lg border border-slate-200 text-xs font-semibold text-slate-700 bg-white focus:outline-none focus:border-[#008689] shadow-2xs cursor-pointer"
                >
                  <option value={1}>1 mã</option>
                  <option value={2}>2 mã</option>
                  <option value={4}>4 mã</option>
                  <option value={6}>6 mã</option>
                  <option value={8}>8 mã</option>
                  {![1, 2, 4, 6, 8].includes(examCodeCount) && (
                    <option value="custom">{examCodeCount} mã</option>
                  )}
                </select>
                <button
                  data-testid="qbank-header-reshuffle-btn"
                  type="button"
                  onClick={onReshuffleCodes}
                  title={`Xáo trộn lại câu hỏi và các phương án A-B-C-D cho ${availableCodes.length} mã đề`}
                  className="h-8 inline-flex items-center gap-1 px-2.5 rounded-lg bg-[#e6f4f4] hover:bg-[#d5ecec] border border-[#008689]/25 text-[#008689] font-bold text-[11px] transition-colors shrink-0 shadow-2xs cursor-pointer whitespace-nowrap"
                >
                  <Shuffle className="w-3 h-3" />
                  <span>Trộn mã</span>
                </button>
              </div>
            </div>
          </div>

          {/* Hàng chỉnh tên từng mã đề trực tiếp & + Thêm mã */}
          <div className="flex flex-wrap items-center gap-1.5 pt-1 border-t border-slate-200/70">
            <span className="text-[10px] font-bold text-slate-500 uppercase tracking-wide mr-0.5 shrink-0">
              Tên các mã đề:
            </span>
            {availableCodes.map((code, idx) => (
              <div
                key={`code-chip-${idx}`}
                className="inline-flex items-center rounded-md bg-white border border-slate-200 focus-within:border-[#008689] shadow-2xs overflow-hidden"
              >
                <input
                  data-testid={`qbank-header-code-input-${idx}`}
                  type="text"
                  value={code}
                  onChange={(e) => handleUpdateCodeAt(idx, e.target.value)}
                  onBlur={() => handleCommitCodeAt(idx)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      (e.target as HTMLInputElement).blur();
                    }
                  }}
                  title="Bấm để đặt tên mã đề tùy ý (VD: 101, A, TTHCM-01...)"
                  className="w-16 sm:w-20 px-2 py-0.5 text-[11px] font-bold text-slate-800 bg-transparent focus:outline-none text-center"
                />
                {availableCodes.length > 1 && (
                  <button
                    data-testid={`qbank-header-code-del-${idx}-btn`}
                    type="button"
                    onClick={() => handleRemoveCodeAt(idx)}
                    title={`Xóa mã đề ${code}`}
                    className="px-1 py-0.5 text-slate-400 hover:text-rose-600 hover:bg-rose-50 border-l border-slate-100 cursor-pointer"
                  >
                    <X className="w-3 h-3" />
                  </button>
                )}
              </div>
            ))}
            {availableCodes.length < 12 && (
              <button
                data-testid="qbank-header-add-code-btn"
                type="button"
                onClick={handleAddCustomCode}
                title="Thêm 1 mã đề mới (tối đa 12 mã)"
                className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md border border-dashed border-[#008689]/50 bg-teal-50/50 hover:bg-teal-100/70 text-[#008689] text-[11px] font-bold transition-colors cursor-pointer"
              >
                <Plus className="w-3 h-3" />
                <span>Thêm mã</span>
              </button>
            )}
          </div>
        </div>

        {/* Nhóm Nút Chức Năng (Góc Trên Bên Phải): Kho Đề / Lưu / Giao lớp + 5 nút xuất file */}
        <div className="flex flex-wrap items-center gap-2 shrink-0 2xl:self-center">
          {/* Cột tác vụ quản lý đề */}
          <div className="flex flex-col gap-1.5">
            <button
              data-testid="qbank-header-saved-exams-btn"
              type="button"
              onClick={onOpenExamHistory}
              className="h-7 inline-flex items-center justify-center gap-1.5 px-2.5 rounded-md text-[10.5px] font-bold bg-slate-100 hover:bg-slate-200 text-slate-800 border border-slate-300 transition-colors shadow-2xs whitespace-nowrap cursor-pointer"
              title="Xem và chọn các đề thi đã lưu / đã sinh trước đó để in"
            >
              <FolderOpen className="w-3.5 h-3.5 text-slate-600" />
              <span>Kho Đề Đã Sinh{savedExams.length > 0 ? ` (${savedExams.length})` : ''}</span>
            </button>
            <div className="flex items-center gap-1.5">
              {onSaveExam && (
                <button
                  data-testid="qbank-header-save-exam-btn"
                  type="button"
                  onClick={onSaveExam}
                  disabled={isSavingExam || targetQuestionsCount === 0}
                  title={targetQuestionsCount === 0 ? 'Chưa có câu hỏi để lưu đề' : 'Lưu đề thi hiện tại vào Kho Đề trên máy chủ'}
                  className="h-7 flex-1 px-2.5 rounded-md text-[10.5px] font-bold bg-sky-600 hover:bg-sky-700 text-white transition-colors shadow-2xs disabled:opacity-40 disabled:cursor-not-allowed inline-flex items-center justify-center gap-1 whitespace-nowrap cursor-pointer"
                >
                  {isSavingExam ? <Loader2 className="w-3 h-3 animate-spin" /> : <Save className="w-3 h-3" />}
                  <span>Lưu Đề</span>
                </button>
              )}
              {onAssignToGroup && (
                <button
                  data-testid="qbank-header-assign-group-btn"
                  type="button"
                  onClick={onAssignToGroup}
                  disabled={isSavingExam || targetQuestionsCount === 0}
                  title={targetQuestionsCount === 0 ? 'Chưa có câu hỏi để giao lớp' : 'Lưu đề và giao bài thi tới Lớp Học Tập Q-Group'}
                  className="h-7 flex-1 px-2.5 rounded-md text-[10.5px] font-bold bg-indigo-600 hover:bg-indigo-700 text-white transition-colors shadow-2xs disabled:opacity-40 disabled:cursor-not-allowed inline-flex items-center justify-center gap-1 whitespace-nowrap cursor-pointer"
                >
                  <Send className="w-3 h-3" />
                  <span>Giao Lớp</span>
                </button>
              )}
            </div>
          </div>

          {/* Lưới 3x2 / 2x2 cho các nút xuất file */}
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-1.5">
            {/* Hàng trên: Tải Đề Word, Tải Đề PDF, Phiếu OMR */}
            <button
              data-testid="qbank-header-export-docx-btn"
              type="button"
              onClick={() => onExport('docx')}
              disabled={isExporting !== null || targetQuestionsCount === 0}
              title={targetQuestionsCount === 0 ? 'Chưa có câu hỏi để xuất đề thi' : 'Tải đề thi định dạng Microsoft Word (.docx)'}
              className="h-7 px-2.5 rounded-md text-[10.5px] font-bold bg-[#008689] hover:bg-[#007073] text-white transition-colors shadow-2xs disabled:opacity-40 disabled:cursor-not-allowed inline-flex items-center justify-center gap-1 whitespace-nowrap cursor-pointer"
            >
              {isExporting === 'docx' ? (
                <Loader2 className="w-3 h-3 animate-spin" />
              ) : (
                <Download className="w-3 h-3" />
              )}
              <span>Tải Đề Word</span>
            </button>

            <button
              data-testid="qbank-header-export-pdf-btn"
              type="button"
              onClick={() => onExport('pdf')}
              disabled={isExporting !== null || targetQuestionsCount === 0}
              title={targetQuestionsCount === 0 ? 'Chưa có câu hỏi để xuất đề thi' : 'Tải đề thi PDF in ấn chuẩn A4 kèm phiếu tô OMR'}
              className="h-7 px-2.5 rounded-md text-[10.5px] font-bold bg-emerald-600 hover:bg-emerald-700 text-white transition-colors shadow-2xs disabled:opacity-40 disabled:cursor-not-allowed inline-flex items-center justify-center gap-1 whitespace-nowrap cursor-pointer"
            >
              {isExporting === 'pdf' ? (
                <Loader2 className="w-3 h-3 animate-spin" />
              ) : (
                <FileSpreadsheet className="w-3 h-3" />
              )}
              <span>Tải Đề PDF</span>
            </button>

            {onExportOmr && (
              <button
                data-testid="qbank-header-export-omr-btn"
                type="button"
                onClick={onExportOmr}
                disabled={isExporting !== null || targetQuestionsCount === 0}
                title={targetQuestionsCount === 0 ? 'Chưa có câu hỏi để xuất phiếu OMR' : 'Tải riêng phiếu tô trả lời trắc nghiệm OMR chuẩn A4 (.pdf)'}
                className="h-7 px-2.5 rounded-md text-[10.5px] font-bold bg-teal-700 hover:bg-teal-800 text-white transition-colors shadow-2xs disabled:opacity-40 disabled:cursor-not-allowed inline-flex items-center justify-center gap-1 whitespace-nowrap cursor-pointer"
              >
                {isExporting === 'omr' ? (
                  <Loader2 className="w-3 h-3 animate-spin" />
                ) : (
                  <ScanLine className="w-3 h-3" />
                )}
                <span>Phiếu OMR</span>
              </button>
            )}

            {/* Hàng dưới: Tải Bảng Đáp Án & Xuất Gói LMS */}
            <button
              data-testid="qbank-header-download-key-btn"
              type="button"
              onClick={onDownloadAnswerKey}
              disabled={targetQuestionsCount === 0}
              title={targetQuestionsCount === 0 ? 'Chưa có câu hỏi để tải đáp án' : 'Tải bảng đáp án chấm thi tổng hợp cho tất cả mã đề'}
              className="h-7 px-2.5 rounded-md text-[10.5px] font-bold bg-amber-500 hover:bg-amber-600 text-white transition-colors shadow-2xs disabled:opacity-40 disabled:cursor-not-allowed inline-flex items-center justify-center gap-1 whitespace-nowrap cursor-pointer"
            >
              <KeyRound className="w-3 h-3 text-white" />
              <span>Tải Bảng Đáp Án</span>
            </button>

            <button
              data-testid="qbank-header-export-qti-btn"
              type="button"
              onClick={() => onExport('qti')}
              disabled={isExporting !== null || targetQuestionsCount === 0}
              title={targetQuestionsCount === 0 ? 'Chưa có câu hỏi để xuất gói LMS' : 'Xuất gói câu hỏi Canvas / Moodle LMS QTI 2.1 (.zip)'}
              className="h-7 px-2.5 rounded-md text-[10.5px] font-bold bg-purple-600 hover:bg-purple-700 text-white transition-colors shadow-2xs disabled:opacity-40 disabled:cursor-not-allowed inline-flex items-center justify-center gap-1 whitespace-nowrap cursor-pointer"
            >
              {isExporting === 'qti' ? (
                <Loader2 className="w-3 h-3 animate-spin" />
              ) : (
                <Archive className="w-3 h-3" />
              )}
              <span>Xuất Gói LMS</span>
            </button>
          </div>
        </div>
      </div>

      {/* Chế độ hiển thị & đối soát: 4 View Tabs */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 pt-1">
        <span className="text-xs text-slate-500 font-medium">
          Chế độ hiển thị & đối soát:
        </span>

        <div className="flex flex-wrap items-center bg-slate-100 p-1 rounded-xl border border-slate-200 max-w-full">
          {[
            { id: 'preview_paper', label: 'Xem Tờ Đề Thi A4 & OMR', icon: Eye },
            { id: 'answer_key', label: `Bảng Đáp Án (${availableCodesCount} Mã Đề)`, icon: KeyRound },
            {
              id: 'question_list',
              label: `Kho Câu Hỏi (${filteredQuestionsCount})`,
              icon: ListChecks,
            },
            {
              id: 'analytics',
              label: 'Ma Trận & Chuẩn Bloom',
              icon: BarChart3,
            },
          ].map((tab) => {
            const Icon = tab.icon;
            const isAct = viewMode === tab.id;
            return (
              <button
                data-testid={`qbank-header-tab-${tab.id}-btn`}
                key={tab.id}
                onClick={() => onViewModeChange(tab.id as typeof viewMode)}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold transition-all cursor-pointer ${
                  isAct
                    ? 'bg-white text-[#008689] shadow-xs'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
};
