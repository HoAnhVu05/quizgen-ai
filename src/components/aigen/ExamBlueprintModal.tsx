import React, { useEffect } from 'react';
import { AlertCircle, Check, Layers, Plus, X } from 'lucide-react';
import { BloomRatioPct, DEFAULT_BLOOM_RATIO_PCT, ExamBlueprint } from '../../types/examBlueprint';
import { useBlueprintDraft } from './useBlueprintDraft';
import { BlueprintPresetSelector } from './BlueprintPresetSelector';
import { BlueprintStandardBar } from './BlueprintStandardBar';
import { BlueprintSectionRow } from './BlueprintSectionRow';

interface ExamBlueprintModalProps {
  isOpen: boolean;
  onClose: () => void;
  blueprint: ExamBlueprint;
  defaultBloomRatio?: BloomRatioPct;
  onSaveBlueprint: (newBlueprint: ExamBlueprint) => void;
}

export const ExamBlueprintModal: React.FC<ExamBlueprintModalProps> = ({
  isOpen,
  onClose,
  blueprint,
  defaultBloomRatio = DEFAULT_BLOOM_RATIO_PCT,
  onSaveBlueprint,
}) => {
  const d = useBlueprintDraft(isOpen, blueprint, defaultBloomRatio, onSaveBlueprint, onClose);

  useEffect(() => {
    if (!isOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  return (
    <div
      data-testid="aigen-blueprint-modal"
      className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-4 bg-slate-900/45 backdrop-blur-sm animate-in fade-in duration-200"
      onClick={onClose}
    >
      <div
        className="bg-white rounded-2xl shadow-2xl border border-slate-200 w-full max-w-4xl max-h-[92vh] flex flex-col overflow-hidden text-slate-800"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="px-5 py-4 bg-gradient-to-r from-teal-50 via-white to-teal-50/40 border-b border-slate-200 flex items-center justify-between gap-3 shrink-0">
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-10 h-10 rounded-xl bg-[#008689] text-white flex items-center justify-center shadow-sm shrink-0">
              <Layers className="w-5 h-5" />
            </div>
            <div className="min-w-0">
              <h3 className="font-extrabold text-sm sm:text-base text-slate-900 flex items-center gap-2 flex-wrap">
                <span>Thiết kế Cấu trúc Đề thi Đa phần (Blueprint)</span>
                <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-teal-100 text-[#008689] border border-teal-200">
                  7 DẠNG CHUẨN
                </span>
              </h3>
              <p className="text-xs text-slate-600 mt-0.5 truncate">
                Trắc nghiệm, Đúng/Sai 4 ý, Đọc hiểu / Cloze, Trả lời ngắn, Ghép đôi &amp; Tự luận
              </p>
            </div>
          </div>
          <button
            data-testid="aigen-blueprint-close-x-btn"
            type="button"
            onClick={onClose}
            className="h-9 w-9 rounded-xl inline-flex items-center justify-center text-slate-500 hover:text-slate-800 hover:bg-slate-100 cursor-pointer shrink-0"
            aria-label="Đóng hộp thoại cấu trúc đề"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-4 sm:p-5 space-y-4">
          {d.inlineError && (
            <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-700 font-semibold flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{d.inlineError}</span>
            </div>
          )}

          <BlueprintPresetSelector selectedPresetId={d.selectedPresetId} onApplyPreset={d.handleApplyPreset} />
          <BlueprintStandardBar
            examStandard={d.examStandard}
            onChangeExamStandard={d.handleChangeExamStandard}
            partNumberingMode={d.partNumberingMode}
            onChangePartNumberingMode={d.setPartNumberingMode}
            examTitle={d.examTitle}
            onChangeExamTitle={d.setExamTitle}
            durationInput={d.durationInput}
            onChangeDurationInput={(rawVal) => {
              d.setDurationInput(rawVal);
              const n = Number(rawVal);
              if (rawVal.trim() !== '' && Number.isFinite(n) && n >= 1) d.setDuration(Math.min(360, Math.round(n)));
            }}
            onCommitDuration={() => {
              const n = Number(d.durationInput);
              const clamped = Number.isFinite(n) && n >= 1 ? Math.min(360, Math.round(n)) : 60;
              d.setDuration(clamped);
              d.setDurationInput(String(clamped));
            }}
          />

          <div className="space-y-3 pt-1">
            <div className="flex items-center justify-between gap-2">
              <h4 className="text-xs font-bold text-slate-800 uppercase tracking-wider">
                Danh sách các Phần thi ({d.sections.length} phần)
              </h4>
              <button
                data-testid="aigen-blueprint-add-section-btn"
                type="button"
                onClick={d.handleAddSection}
                className="h-8 inline-flex items-center gap-1.5 px-3.5 rounded-xl bg-[#008689] hover:bg-[#006d70] text-white text-xs font-bold shadow-sm transition-colors cursor-pointer"
              >
                <Plus className="w-4 h-4" />
                <span>Thêm phần thi</span>
              </button>
            </div>

            {d.sections.map((sec, idx) => (
              <BlueprintSectionRow
                key={sec.id}
                sec={sec}
                idx={idx}
                totalSections={d.sections.length}
                examStandard={d.examStandard}
                activeDefaultRatio={d.activeDefaultRatio}
                isPinned={d.pinnedScoreSecIds.includes(sec.id)}
                onUnpinScore={() => d.setPinnedScoreSecIds((prev) => prev.filter((id) => id !== sec.id))}
                onPinScore={() =>
                  d.setPinnedScoreSecIds((prev) => {
                    const withCur = prev.includes(sec.id) ? prev : [...prev, sec.id];
                    return withCur.length >= d.sections.length ? [sec.id] : withCur;
                  })
                }
                onMove={(dir) => d.handleMoveSection(idx, dir)}
                onRemove={() => d.handleRemoveSection(sec.id)}
                onUpdate={(updates) => d.handleUpdateSection(sec.id, updates)}
                onClearPreset={() => d.setSelectedPresetId(null)}
              />
            ))}
          </div>
        </div>

        <div className="px-5 py-3.5 bg-slate-50 border-t border-slate-200 flex flex-wrap items-center justify-between gap-3 shrink-0">
          <div className="flex flex-wrap items-center gap-3 text-xs">
            <span>
              <span className="text-slate-500">Tổng: </span>
              <strong className="text-slate-900">{d.totalQuestions} câu</strong>
            </span>
            <div className="flex items-center gap-2">
              <span>
                <span className="text-slate-500">Tổng điểm: </span>
                <strong className={`text-sm ${d.isScoreBalanced ? 'text-emerald-700' : 'text-amber-700'}`}>
                  {d.totalScore.toFixed(2)} điểm
                </strong>
              </span>
              <button
                data-testid="aigen-blueprint-balance-score-btn"
                type="button"
                onClick={d.handleBalanceToTen}
                className={`px-2.5 py-1 rounded-lg border text-[10px] font-bold cursor-pointer transition-colors ${
                  d.isScoreBalanced
                    ? 'bg-teal-50 hover:bg-teal-100 text-[#008689] border-teal-200'
                    : 'bg-amber-100 hover:bg-amber-200 text-amber-900 border-amber-300'
                }`}
                title="Giữ nguyên các cột điểm bạn vừa chỉnh và tự động chia đều điểm còn lại cho các phần khác tròn thang điểm 10"
              >
                {d.pinnedScoreSecIds.length > 0 && d.pinnedScoreSecIds.length < d.sections.length
                  ? 'Thang điểm 10 (chia đều phần còn lại)'
                  : 'Chia đều thang 10.0đ'}
              </button>
            </div>
            <div className="text-[11px]">
              <span className="text-slate-500">Phân tách xuất đề: </span>
              <strong className="text-blue-700">TN OMR {d.omrQuestionCount}c ({d.omrTotalScore.toFixed(1)}đ)</strong>
              <span className="text-slate-400 mx-1">/</span>
              <strong className="text-amber-700">TL-Giấy {d.writtenQuestionCount}c ({d.writtenTotalScore.toFixed(1)}đ)</strong>
            </div>
            <div className="px-2 py-0.5 rounded-lg bg-teal-50 border border-teal-100 text-[11px]">
              <span className="text-slate-500">Bloom: </span>
              <strong className="text-[#008689]">
                {d.aggregateBloom.percentages.nhanBiet}/{d.aggregateBloom.percentages.thongHieu}/{d.aggregateBloom.percentages.vanDung}/{d.aggregateBloom.percentages.phanTich}%
              </strong>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              data-testid="aigen-blueprint-cancel-btn"
              type="button"
              onClick={onClose}
              className="h-8 px-4 rounded-xl border border-slate-300 text-slate-700 bg-white hover:bg-slate-100 text-xs font-semibold cursor-pointer"
            >
              Hủy bỏ
            </button>
            <button
              data-testid="aigen-blueprint-save-btn"
              type="button"
              onClick={d.handleSave}
              className="h-8 px-5 rounded-xl bg-[#008689] hover:bg-[#006d70] text-white text-xs font-bold shadow-sm flex items-center gap-1.5 cursor-pointer"
            >
              <Check className="w-4 h-4" />
              <span>Áp dụng cấu trúc</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};

export default ExamBlueprintModal;
