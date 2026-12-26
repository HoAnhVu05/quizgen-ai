import React from 'react';
import { Building2, BookOpen, FileText, GraduationCap, Plus, Shuffle, X } from 'lucide-react';
import { Button } from '../common/Button';

interface ExamMetadataPopoverProps {
  isOpen: boolean;
  onClose: () => void;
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
  durationInput: string;
  setDurationInput: (v: string) => void;
  onReshuffleCodes: () => void;
}

const PRESET_DURATIONS = [15, 30, 45, 60, 90, 120];

export const ExamMetadataPopover: React.FC<ExamMetadataPopoverProps> = ({
  isOpen,
  onClose,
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
  durationInput,
  setDurationInput,
  onReshuffleCodes,
}) => {
  if (!isOpen) return null;

  const hasPresetMatch = PRESET_DURATIONS.includes(examDuration);

  const handleAddCustomCode = () => {
    if (availableCodes.length >= 12) return;
    let candidate = 101 + availableCodes.length;
    while (availableCodes.includes(String(candidate))) candidate += 1;
    onCustomCodesChange([...availableCodes, String(candidate)]);
  };

  const handleUpdateCodeAt = (idx: number, rawVal: string) => {
    const next = [...availableCodes];
    next[idx] = rawVal.slice(0, 16);
    onCustomCodesChange(next);
  };

  const handleCommitCodeAt = (idx: number) => {
    const desired = (availableCodes[idx] || '').trim() || String(101 + idx);
    const dup = availableCodes.some((c, i) => i !== idx && c.trim() === desired);
    const next = [...availableCodes];
    next[idx] = dup ? `${desired}-${idx + 1}` : desired;
    onCustomCodesChange(next);
  };

  const handleRemoveCodeAt = (idx: number) => {
    if (availableCodes.length <= 1) return;
    onCustomCodesChange(availableCodes.filter((_, i) => i !== idx));
  };

  return (
    <div
      data-testid="qbank-metadata-popover"
      className="mt-2.5 p-4 rounded-2xl bg-slate-50 border border-slate-200 shadow-sm space-y-3 animate-in fade-in duration-150"
    >
      <div className="flex items-center justify-between gap-2 pb-2 border-b border-slate-200/80">
        <span className="text-xs font-bold text-slate-800">Thông tin đầu đề &amp; cấu hình mã đề</span>
        <button
          type="button"
          data-testid="qbank-metadata-popover-close-btn"
          onClick={onClose}
          title="Thu gọn bảng thông tin đề"
          aria-label="Thu gọn bảng thông tin đề"
          className="p-1 rounded-lg text-slate-500 hover:bg-slate-200/70 hover:text-slate-800 cursor-pointer"
        >
          <X className="w-4 h-4" />
        </button>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-[1.1fr_1fr_1fr_1.15fr_1.35fr_1.45fr] gap-2.5">
        <div className="flex flex-col gap-1 min-w-0">
          <label className="text-xs font-semibold text-slate-600 flex items-center gap-1 truncate">
            <GraduationCap className="w-3.5 h-3.5 text-[#008689] shrink-0" />
            <span>Trường / Học viện</span>
          </label>
          <input
            data-testid="qbank-header-university-input"
            type="text"
            value={universityName}
            onChange={(e) => onUniversityNameChange(e.target.value)}
            placeholder="VD: TRƯỜNG ĐH GTVT TP.HCM"
            className="h-9 px-2.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-800 bg-white focus:outline-none focus:border-[#008689]"
          />
        </div>

        <div className="flex flex-col gap-1 min-w-0">
          <label className="text-xs font-semibold text-slate-600 flex items-center gap-1 truncate">
            <Building2 className="w-3.5 h-3.5 text-[#008689] shrink-0" />
            <span>Khoa / Viện</span>
          </label>
          <input
            data-testid="qbank-header-faculty-input"
            type="text"
            value={facultyName}
            onChange={(e) => onFacultyNameChange(e.target.value)}
            placeholder="VD: KHOA CNTT"
            className="h-9 px-2.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-800 bg-white focus:outline-none focus:border-[#008689]"
          />
        </div>

        <div className="flex flex-col gap-1 min-w-0">
          <label className="text-xs font-semibold text-slate-600 flex items-center gap-1 truncate">
            <BookOpen className="w-3.5 h-3.5 text-[#008689] shrink-0" />
            <span>Học phần / Môn</span>
          </label>
          <input
            data-testid="qbank-header-subject-input"
            type="text"
            list="exam-subject-datalist"
            value={subjectName}
            onChange={(e) => onSubjectNameChange(e.target.value)}
            placeholder="VD: Kinh tế vi mô"
            className="w-full h-9 px-2.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-800 bg-white focus:outline-none focus:border-[#008689]"
          />
          <datalist id="exam-subject-datalist">
            {subjects.map((s) => (
              <option key={s} value={s.replace(/\.[^/.]+$/, '')}>
                {s.replace(/\.[^/.]+$/, '')}
              </option>
            ))}
          </datalist>
        </div>

        <div className="flex flex-col gap-1 min-w-0">
          <label className="text-xs font-semibold text-slate-600 flex items-center gap-1 truncate">
            <FileText className="w-3.5 h-3.5 text-[#008689] shrink-0" />
            <span>Tiêu đề kỳ thi</span>
          </label>
          <input
            data-testid="qbank-header-exam-title-input"
            type="text"
            value={examTitle}
            onChange={(e) => onExamTitleChange(e.target.value)}
            placeholder="VD: ĐỀ THI KẾT THÚC HỌC PHẦN"
            className="h-9 px-2.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-800 bg-white focus:outline-none focus:border-[#008689]"
          />
        </div>

        <div className="flex flex-col gap-1 min-w-0">
          <label className="text-xs font-semibold text-slate-600 truncate">Thời lượng (phút)</label>
          <div className="flex items-center rounded-xl border border-slate-200 bg-white overflow-hidden focus-within:border-[#008689] h-9 min-w-0">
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
                const clamped = Number.isFinite(n) && n >= 1 ? Math.min(360, Math.round(n)) : examDuration || 60;
                onExamDurationChange(clamped);
                setDurationInput(String(clamped));
              }}
              className="min-w-0 flex-1 bg-transparent px-2.5 py-2 text-xs font-bold text-slate-800 outline-none"
            />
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
              className="w-[68px] shrink-0 bg-slate-100 border-l border-slate-200 px-1.5 py-2 text-xs font-semibold text-slate-700 outline-none cursor-pointer"
            >
              {PRESET_DURATIONS.map((m) => (
                <option key={m} value={m}>{m}p</option>
              ))}
              {!hasPresetMatch && <option value="custom">{examDuration}p</option>}
            </select>
          </div>
        </div>

        <div className="flex flex-col gap-1 min-w-0">
          <label className="text-xs font-semibold text-slate-600 flex items-center justify-between">
            <span>Số mã đề &amp; Trộn</span>
            <span className="text-[#008689] font-bold">{availableCodes.length} mã</span>
          </label>
          <div className="flex items-center gap-1.5 min-w-0">
            <select
              data-testid="qbank-header-code-count-select"
              value={[1, 2, 4, 6, 8].includes(examCodeCount) ? examCodeCount : 'custom'}
              onChange={(e) => {
                const n = Number(e.target.value);
                if (Number.isFinite(n) && n > 0) onExamCodeCountChange(n);
              }}
              className="flex-1 min-w-0 h-9 px-2 rounded-xl border border-slate-200 text-xs font-semibold text-slate-700 bg-white focus:outline-none focus:border-[#008689] cursor-pointer"
            >
              {[1, 2, 4, 6, 8].map((n) => (
                <option key={n} value={n}>{n} mã</option>
              ))}
              {![1, 2, 4, 6, 8].includes(examCodeCount) && <option value="custom">{examCodeCount} mã</option>}
            </select>
            <Button
              variant="secondary"
              size="md"
              data-testid="qbank-header-reshuffle-btn"
              onClick={onReshuffleCodes}
              leftIcon={<Shuffle className="w-3.5 h-3.5 text-[#008689]" />}
              className="border-teal-200 text-[#006d70] bg-teal-50/70 hover:bg-teal-100/70"
            >
              Trộn mã
            </Button>
          </div>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-1.5 pt-2 border-t border-slate-200/70">
        <span className="text-xs font-semibold text-slate-500 mr-1">Tên các mã đề:</span>
        {availableCodes.map((code, idx) => (
          <div
            key={`code-chip-${idx}`}
            className="inline-flex items-center rounded-lg bg-white border border-slate-200 focus-within:border-[#008689] overflow-hidden"
          >
            <input
              data-testid={`qbank-header-code-input-${idx}`}
              type="text"
              value={code}
              onChange={(e) => handleUpdateCodeAt(idx, e.target.value)}
              onBlur={() => handleCommitCodeAt(idx)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') (e.target as HTMLInputElement).blur();
              }}
              className="w-16 sm:w-20 px-2 py-1 text-xs font-bold text-slate-800 bg-transparent outline-none text-center"
            />
            {availableCodes.length > 1 && (
              <button
                data-testid={`qbank-header-code-del-${idx}-btn`}
                type="button"
                onClick={() => handleRemoveCodeAt(idx)}
                title={`Xóa mã đề ${code}`}
                className="px-1.5 py-1 text-slate-500 hover:text-rose-600 hover:bg-rose-50 border-l border-slate-100 cursor-pointer"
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
            className="inline-flex items-center gap-1 h-7 px-2.5 rounded-lg border border-dashed border-[#008689]/50 bg-teal-50/60 hover:bg-teal-100/70 text-[#006d70] text-xs font-semibold cursor-pointer"
          >
            <Plus className="w-3 h-3" />
            <span>Thêm mã</span>
          </button>
        )}
      </div>
    </div>
  );
};
