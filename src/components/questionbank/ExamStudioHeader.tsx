import React, { useEffect, useRef, useState } from 'react';
import {
  Archive,
  BarChart3,
  ChevronDown,
  Download,
  Eye,
  FileCode2,
  FileSpreadsheet,
  FolderOpen,
  KeyRound,
  ListChecks,
  Loader2,
  Save,
  ScanLine,
  Send,
  UploadCloud,
} from 'lucide-react';
import { SavedExamItem } from './types';
import { Button } from '../common/Button';
import { ExamMetadataPopover } from './ExamMetadataPopover';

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
  onExport: (format: 'docx' | 'pdf' | 'qti' | 'moodle_xml') => void;
  onExportOmr?: () => void;
  onPushMoodle?: () => void;
  onSaveExam?: () => void;
  onAssignToGroup?: () => void;
  isSavingExam?: boolean;
  onDownloadAnswerKey: () => void;
  viewMode: 'preview_paper' | 'question_list' | 'answer_key' | 'analytics';
  onViewModeChange: (mode: 'preview_paper' | 'question_list' | 'answer_key' | 'analytics') => void;
  availableCodesCount: number;
  filteredQuestionsCount: number;
}

export const ExamStudioHeader: React.FC<ExamStudioHeaderProps> = (props) => {
  const {
    savedExams,
    onOpenExamHistory,
    targetQuestionsCount,
    isExporting,
    onExport,
    onExportOmr,
    onPushMoodle,
    onSaveExam,
    onAssignToGroup,
    isSavingExam = false,
    onDownloadAnswerKey,
    viewMode,
    onViewModeChange,
    availableCodesCount,
    filteredQuestionsCount,
    examDuration,
  } = props;

  const [durationInput, setDurationInput] = useState<string>(String(examDuration || 60));
  const [openMenu, setOpenMenu] = useState<'save' | 'export' | null>(null);
  const menuHostRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setDurationInput(String(examDuration || 60));
  }, [examDuration]);

  useEffect(() => {
    const onOutside = (e: MouseEvent) => {
      if (menuHostRef.current && !menuHostRef.current.contains(e.target as Node)) {
        setOpenMenu(null);
      }
    };
    const onEsc = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setOpenMenu(null);
      }
    };
    document.addEventListener('mousedown', onOutside);
    window.addEventListener('keydown', onEsc);
    return () => {
      document.removeEventListener('mousedown', onOutside);
      window.removeEventListener('keydown', onEsc);
    };
  }, []);

  return (
    <div
      data-testid="qbank-studio-header"
      className="bg-white rounded-2xl border border-slate-200 p-4 sm:p-5 shadow-sm space-y-4 no-print"
    >
      {/* Top Row: Step 4 Studio Title + KEPT 3-Button Action Cluster with A11y */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div className="space-y-1 min-w-0">
          <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-lg text-[11px] font-extrabold uppercase tracking-wider bg-purple-50 text-purple-700 border border-purple-200 shadow-sm">
            <FileSpreadsheet className="w-3.5 h-3.5 text-purple-600" />
            <span>Bước 4/4 • Ngân Hàng &amp; Xuất Bản Đề Thi</span>
          </div>
          <h2 className="text-base sm:text-lg font-extrabold text-slate-900 tracking-tight truncate">
            {props.examTitle || 'ĐỀ THI KẾT THÚC HỌC PHẦN'}
          </h2>
        </div>

        {/* KEPT from Wave 1: EXACTLY 3 Clean Hierarchical Buttons with A11y */}
        <div ref={menuHostRef} className="flex flex-wrap items-center gap-2 shrink-0">
          {/* 1. Secondary: Kho Đề Đã Sinh */}
          <Button
            variant="secondary"
            size="md"
            data-testid="qbank-header-saved-exams-btn"
            onClick={onOpenExamHistory}
            leftIcon={<FolderOpen className="w-4 h-4 text-slate-600" />}
          >
            Kho Đề Đã Sinh{savedExams.length > 0 ? ` (${savedExams.length})` : ''}
          </Button>

          {/* 2. Secondary Dropdown: Lưu / Giao lớp */}
          {(onSaveExam || onAssignToGroup) && (
            <div className="relative">
              <Button
                variant="secondary"
                size="md"
                data-testid="qbank-header-save-assign-menu-btn"
                aria-expanded={openMenu === 'save'}
                aria-haspopup="menu"
                disabled={isSavingExam}
                isLoading={isSavingExam}
                onClick={() => setOpenMenu((m) => (m === 'save' ? null : 'save'))}
                leftIcon={<Save className="w-4 h-4 text-[#008689]" />}
                rightIcon={<ChevronDown className="w-3.5 h-3.5 text-slate-500" />}
              >
                Lưu / Giao lớp
              </Button>
              {openMenu === 'save' && (
                <div
                  data-testid="qbank-save-assign-menu"
                  role="menu"
                  aria-label="Lưu và giao đề thi"
                  className="absolute right-0 mt-1.5 w-52 rounded-xl bg-white border border-slate-200 shadow-lg p-1.5 z-popover space-y-0.5"
                >
                  {onSaveExam && (
                    <button
                      data-testid="qbank-header-save-exam-btn"
                      role="menuitem"
                      type="button"
                      disabled={isSavingExam || targetQuestionsCount === 0}
                      onClick={() => {
                        setOpenMenu(null);
                        onSaveExam();
                      }}
                      className="w-full h-9 px-3 rounded-lg text-left text-xs font-semibold text-slate-800 hover:bg-teal-50 hover:text-[#006d70] flex items-center gap-2 disabled:opacity-40 cursor-pointer"
                    >
                      {isSavingExam ? <Loader2 className="w-4 h-4 animate-spin" /> : <Save className="w-4 h-4 text-[#008689]" />}
                      <span>Lưu Đề vào Kho</span>
                    </button>
                  )}
                  {onAssignToGroup && (
                    <button
                      data-testid="qbank-header-assign-group-btn"
                      role="menuitem"
                      type="button"
                      disabled={isSavingExam || targetQuestionsCount === 0}
                      onClick={() => {
                        setOpenMenu(null);
                        onAssignToGroup();
                      }}
                      className="w-full h-9 px-3 rounded-lg text-left text-xs font-semibold text-slate-800 hover:bg-teal-50 hover:text-[#006d70] flex items-center gap-2 disabled:opacity-40 cursor-pointer"
                    >
                      <Send className="w-4 h-4 text-[#008689]" />
                      <span>Giao bài tới Lớp học</span>
                    </button>
                  )}
                </div>
              )}
            </div>
          )}

          {/* 3. Single Primary Brand Teal Dropdown: Xuất bản & In đề */}
          <div className="relative">
            <Button
              variant="primary"
              size="md"
              data-testid="qbank-header-export-menu-btn"
              aria-expanded={openMenu === 'export'}
              aria-haspopup="menu"
              disabled={isExporting !== null}
              isLoading={isExporting !== null}
              onClick={() => setOpenMenu((m) => (m === 'export' ? null : 'export'))}
              leftIcon={<Download className="w-4 h-4" />}
              rightIcon={<ChevronDown className="w-3.5 h-3.5" />}
            >
              Xuất bản &amp; In đề
            </Button>
            {openMenu === 'export' && (
              <div
                data-testid="qbank-export-menu"
                role="menu"
                aria-label="Xuất bản và in đề thi"
                className="absolute right-0 mt-1.5 w-60 rounded-xl bg-white border border-slate-200 shadow-lg p-1.5 z-popover space-y-0.5"
              >
                <button
                  data-testid="qbank-header-export-docx-btn"
                  role="menuitem"
                  type="button"
                  disabled={isExporting !== null || targetQuestionsCount === 0}
                  onClick={() => {
                    setOpenMenu(null);
                    onExport('docx');
                  }}
                  className="w-full h-9 px-3 rounded-lg text-left text-xs font-semibold text-slate-800 hover:bg-teal-50 hover:text-[#006d70] flex items-center gap-2.5 disabled:opacity-40 cursor-pointer"
                >
                  <Download className="w-4 h-4 text-[#008689]" />
                  <span>Tải Đề Word (.docx)</span>
                </button>
                <button
                  data-testid="qbank-header-export-pdf-btn"
                  role="menuitem"
                  type="button"
                  disabled={isExporting !== null || targetQuestionsCount === 0}
                  onClick={() => {
                    setOpenMenu(null);
                    onExport('pdf');
                  }}
                  className="w-full h-9 px-3 rounded-lg text-left text-xs font-semibold text-slate-800 hover:bg-teal-50 hover:text-[#006d70] flex items-center gap-2.5 disabled:opacity-40 cursor-pointer"
                >
                  <FileSpreadsheet className="w-4 h-4 text-[#008689]" />
                  <span>Tải Đề PDF chuẩn A4</span>
                </button>
                {onExportOmr && (
                  <button
                    data-testid="qbank-header-export-omr-btn"
                    role="menuitem"
                    type="button"
                    disabled={isExporting !== null || targetQuestionsCount === 0}
                    onClick={() => {
                      setOpenMenu(null);
                      onExportOmr();
                    }}
                    className="w-full h-9 px-3 rounded-lg text-left text-xs font-semibold text-slate-800 hover:bg-teal-50 hover:text-[#006d70] flex items-center gap-2.5 disabled:opacity-40 cursor-pointer"
                  >
                    <ScanLine className="w-4 h-4 text-[#008689]" />
                    <span>Tải Phiếu tô OMR</span>
                  </button>
                )}
                <div className="my-1 border-t border-slate-100" role="separator" />
                <button
                  data-testid="qbank-header-download-key-btn"
                  role="menuitem"
                  type="button"
                  disabled={targetQuestionsCount === 0}
                  onClick={() => {
                    setOpenMenu(null);
                    onDownloadAnswerKey();
                  }}
                  className="w-full h-9 px-3 rounded-lg text-left text-xs font-semibold text-slate-800 hover:bg-teal-50 hover:text-[#006d70] flex items-center gap-2.5 disabled:opacity-40 cursor-pointer"
                >
                  <KeyRound className="w-4 h-4 text-slate-600" />
                  <span>Tải Bảng Đáp Án</span>
                </button>
                <button
                  data-testid="qbank-header-export-qti-btn"
                  role="menuitem"
                  type="button"
                  disabled={isExporting !== null || targetQuestionsCount === 0}
                  title={targetQuestionsCount === 0 ? 'Chưa có câu hỏi để xuất gói LMS' : undefined}
                  onClick={() => {
                    setOpenMenu(null);
                    onExport('qti');
                  }}
                  className="w-full h-9 px-3 rounded-lg text-left text-xs font-semibold text-slate-800 hover:bg-teal-50 hover:text-[#006d70] flex items-center gap-2.5 disabled:opacity-40 cursor-pointer"
                >
                  <Archive className="w-4 h-4 text-slate-600" />
                  <span>Xuất Gói LMS (QTI 2.1)</span>
                </button>
                <div className="my-1 border-t border-slate-200" role="separator" />
                <button
                  data-testid="qbank-header-export-moodle-xml-btn"
                  role="menuitem"
                  type="button"
                  disabled={isExporting !== null || targetQuestionsCount === 0}
                  title={targetQuestionsCount === 0 ? 'Chưa có câu hỏi để xuất Moodle XML' : 'Xuất file .xml chuẩn Moodle Question Bank tương thích nhiều cổng LMS'}
                  onClick={() => {
                    setOpenMenu(null);
                    onExport('moodle_xml');
                  }}
                  className="w-full h-9 px-3 rounded-lg text-left text-xs font-semibold text-slate-800 hover:bg-teal-50 hover:text-[#006d70] flex items-center gap-2.5 disabled:opacity-40 cursor-pointer"
                >
                  <FileCode2 className="w-4 h-4 text-[#008689]" />
                  <span>Xuất Moodle XML</span>
                </button>
                {onPushMoodle && (
                  <button
                    data-testid="qbank-header-push-moodle-btn"
                    role="menuitem"
                    type="button"
                    disabled={isExporting !== null || targetQuestionsCount === 0}
                    title="Đẩy trực tiếp bộ đề sang Ngân hàng câu hỏi LMS / Moodle của trường"
                    onClick={() => {
                      setOpenMenu(null);
                      onPushMoodle();
                    }}
                    className="w-full h-9 px-3 rounded-lg text-left text-xs font-semibold text-indigo-700 hover:bg-indigo-50 flex items-center gap-2.5 disabled:opacity-40 cursor-pointer"
                  >
                    <UploadCloud className="w-4 h-4 text-indigo-600" />
                    <span>Đẩy lên LMS / Moodle</span>
                  </button>
                )}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Inline Metadata Panel (always visible per KT-1 II.9) */}
      <ExamMetadataPopover
        universityName={props.universityName}
        onUniversityNameChange={props.onUniversityNameChange}
        facultyName={props.facultyName}
        onFacultyNameChange={props.onFacultyNameChange}
        subjectName={props.subjectName}
        onSubjectNameChange={props.onSubjectNameChange}
        subjects={props.subjects}
        examTitle={props.examTitle}
        onExamTitleChange={props.onExamTitleChange}
        examCodeCount={props.examCodeCount}
        onExamCodeCountChange={props.onExamCodeCountChange}
        availableCodes={props.availableCodes}
        onCustomCodesChange={props.onCustomCodesChange}
        examDuration={props.examDuration}
        onExamDurationChange={props.onExamDurationChange}
        durationInput={durationInput}
        setDurationInput={setDurationInput}
        onReshuffleCodes={props.onReshuffleCodes}
      />

      {/* Chế độ hiển thị & đối soát: 4 View Tabs */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 pt-1">
        <span className="text-xs text-slate-500 font-medium">
          Chế độ hiển thị &amp; đối soát:
        </span>

        <div className="flex flex-wrap items-center bg-slate-100 p-1 rounded-xl border border-slate-200 max-w-full">
          {[
            { id: 'preview_paper', label: 'Xem Tờ Đề Thi A4 & OMR', icon: Eye },
            { id: 'answer_key', label: `Bảng Đáp Án (${availableCodesCount} Mã Đề)`, icon: KeyRound },
            { id: 'question_list', label: `Kho Câu Hỏi (${filteredQuestionsCount})`, icon: ListChecks },
            { id: 'analytics', label: 'Ma Trận & Chuẩn Bloom', icon: BarChart3 },
          ].map((tab) => {
            const Icon = tab.icon;
            const isAct = viewMode === tab.id;
            return (
              <button
                data-testid={`qbank-header-tab-${tab.id}-btn`}
                key={tab.id}
                type="button"
                onClick={() => onViewModeChange(tab.id as typeof viewMode)}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold transition-all cursor-pointer ${
                  isAct
                    ? 'bg-white text-purple-700 shadow-sm'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                <Icon className={`w-3.5 h-3.5 ${isAct ? 'text-purple-600' : 'text-slate-500'}`} />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
};
