import React, { useEffect, useRef, useState } from 'react';
import {
  Archive,
  BarChart3,
  ChevronDown,
  Download,
  Eye,
  FileSpreadsheet,
  FolderOpen,
  KeyRound,
  ListChecks,
  Loader2,
  Save,
  ScanLine,
  Send,
  Settings2,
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

export const ExamStudioHeader: React.FC<ExamStudioHeaderProps> = (props) => {
  const {
    universityName,
    subjectName,
    examTitle,
    onExamTitleChange,
    availableCodes,
    examDuration,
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
  } = props;

  const [durationInput, setDurationInput] = useState<string>(String(examDuration || 60));
  const [isMetaOpen, setIsMetaOpen] = useState(false);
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
        setIsMetaOpen(false);
      }
    };
    document.addEventListener('mousedown', onOutside);
    window.addEventListener('keydown', onEsc);
    return () => {
      document.removeEventListener('mousedown', onOutside);
      window.removeEventListener('keydown', onEsc);
    };
  }, []);

  const shortUniv = (universityName || 'Trường').replace(/^TRƯỜNG\s+/i, '').slice(0, 18);
  const metaSummary = `${shortUniv} · ${subjectName || 'Môn học'} · ${examDuration} phút · ${availableCodes.length} mã đề`;

  return (
    <div
      data-testid="qbank-studio-header"
      className="bg-white rounded-2xl border border-slate-200 px-4 py-3 shadow-sm no-print"
    >
      {/* Document Studio 1-row Header: Title + Metadata Pill | 3 Clean Hierarchical Buttons */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5 min-w-0 flex-1">
          <input
            type="text"
            aria-label="Tiêu đề đề thi"
            data-testid="qbank-header-inline-title-input"
            value={examTitle}
            onChange={(e) => onExamTitleChange(e.target.value)}
            placeholder="ĐỀ THI KẾT THÚC HỌC PHẦN"
            className="min-w-[200px] max-w-md flex-1 h-9 px-2.5 -ml-2.5 rounded-xl bg-transparent hover:bg-slate-50 focus:bg-white border border-transparent focus:border-[#008689] text-sm font-bold text-slate-900 outline-none truncate"
          />

          <button
            type="button"
            data-testid="qbank-header-metadata-popover-btn"
            onClick={() => setIsMetaOpen((v) => !v)}
            className={`inline-flex items-center gap-1.5 h-8 px-3 rounded-full border text-xs font-medium transition-colors cursor-pointer shrink-0 ${
              isMetaOpen
                ? 'bg-teal-50 border-[#008689] text-[#006d70]'
                : 'bg-slate-50 hover:bg-slate-100 border-slate-200 text-slate-600'
            }`}
            title="Chỉnh sửa trường, khoa, môn, thời lượng và tên các mã đề"
          >
            <Settings2 className="w-3.5 h-3.5 text-[#008689] shrink-0" />
            <span className="truncate max-w-[260px]">{metaSummary}</span>
            <ChevronDown className={`w-3.5 h-3.5 transition-transform ${isMetaOpen ? 'rotate-180' : ''}`} />
          </button>
        </div>

        {/* EXACTLY 3 Clean Hierarchical Buttons (No Rainbow!) */}
        <div ref={menuHostRef} className="flex flex-wrap items-center gap-2 shrink-0">
          {/* 1. Secondary: Kho Đề */}
          <Button
            variant="secondary"
            size="md"
            data-testid="qbank-header-saved-exams-btn"
            onClick={onOpenExamHistory}
            leftIcon={<FolderOpen className="w-4 h-4 text-slate-600" />}
          >
            Kho Đề{savedExams.length > 0 ? ` (${savedExams.length})` : ''}
          </Button>

          {/* 2. Secondary Dropdown: Lưu / Giao lớp */}
          {(onSaveExam || onAssignToGroup) && (
            <div className="relative">
              <Button
                variant="secondary"
                size="md"
                data-testid="qbank-header-save-assign-menu-btn"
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
                  className="absolute right-0 mt-1.5 w-52 rounded-xl bg-white border border-slate-200 shadow-lg p-1.5 z-popover space-y-0.5"
                >
                  {onSaveExam && (
                    <button
                      data-testid="qbank-header-save-exam-btn"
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
                className="absolute right-0 mt-1.5 w-60 rounded-xl bg-white border border-slate-200 shadow-lg p-1.5 z-popover space-y-0.5"
              >
                <button
                  data-testid="qbank-header-export-docx-btn"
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
                <div className="my-1 border-t border-slate-100" />
                <button
                  data-testid="qbank-header-download-key-btn"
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
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Expandable Metadata Popover Panel (preserves all C7 unified duration + code controls) */}
      <ExamMetadataPopover
        isOpen={isMetaOpen}
        onClose={() => setIsMetaOpen(false)}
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

      {/* 4 View Tabs */}
      <div className="mt-3 pt-2.5 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center bg-slate-100 p-1 rounded-xl border border-slate-200 max-w-full gap-0.5">
          {[
            { id: 'preview_paper', label: 'Tờ Đề A4 & OMR', icon: Eye },
            { id: 'answer_key', label: `Đáp Án (${availableCodesCount} Mã)`, icon: KeyRound },
            { id: 'question_list', label: `Câu Hỏi (${filteredQuestionsCount})`, icon: ListChecks },
            { id: 'analytics', label: 'Ma Trận Bloom', icon: BarChart3 },
          ].map((tab) => {
            const Icon = tab.icon;
            const isAct = viewMode === tab.id;
            return (
              <button
                data-testid={`qbank-header-tab-${tab.id}-btn`}
                key={tab.id}
                type="button"
                onClick={() => onViewModeChange(tab.id as typeof viewMode)}
                className={`flex items-center gap-1.5 h-8 px-3 rounded-lg text-xs font-semibold transition-colors cursor-pointer ${
                  isAct
                    ? 'bg-white text-[#006d70] shadow-sm'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                <Icon className={`w-3.5 h-3.5 ${isAct ? 'text-[#008689]' : 'text-slate-500'}`} />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>
        <span className="text-xs text-slate-500 hidden sm:inline">
          Tổng câu trong đề: <strong className="text-slate-800">{targetQuestionsCount}</strong>
        </span>
      </div>
    </div>
  );
};
