import React from 'react';
import { Check, RotateCcw, Sparkles } from 'lucide-react';
import { EXAM_PRESETS } from '../../types/examBlueprint';

interface BlueprintPresetSelectorProps {
  selectedPresetId: string | null;
  onApplyPreset: (presetId: string) => void;
}

export const BlueprintPresetSelector: React.FC<BlueprintPresetSelectorProps> = ({
  selectedPresetId,
  onApplyPreset,
}) => (
  <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200">
    <div className="flex items-center justify-between gap-2 mb-2.5 flex-wrap">
      <span className="text-xs font-bold text-slate-800 flex items-center gap-1.5">
        <Sparkles className="w-3.5 h-3.5 text-[#008689]" />
        Mẫu đề thi chuẩn Quốc gia &amp; Quốc tế (Tròn 10.0 điểm):
      </span>
      <button
        data-testid="aigen-blueprint-default-preset-btn"
        type="button"
        onClick={() => onApplyPreset('preset_university_mcq')}
        className="h-8 px-2.5 rounded-lg text-xs font-semibold text-slate-600 hover:text-[#008689] hover:bg-teal-50 flex items-center gap-1 transition-colors cursor-pointer"
      >
        <RotateCcw className="w-3.5 h-3.5" />
        Mặc định (40 câu)
      </button>
    </div>
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
      {EXAM_PRESETS.map((preset) => {
        const pScore = preset.sections.reduce((acc, s) => acc + s.totalQuestions * s.scorePerQuestion, 0);
        const isSelected = selectedPresetId === preset.id;
        return (
          <button
            data-testid={`aigen-blueprint-preset-${preset.id}-btn`}
            key={preset.id}
            type="button"
            aria-pressed={isSelected}
            onClick={() => onApplyPreset(preset.id)}
            className={`p-3 rounded-xl border transition-all text-left group cursor-pointer ${
              isSelected
                ? 'bg-teal-50/90 border-[#008689] ring-2 ring-[#008689]/25 shadow-sm'
                : 'bg-white border-slate-200 hover:border-[#008689]/60 hover:bg-slate-50'
            }`}
          >
            <div className="flex items-start justify-between gap-1.5">
              <div className={`font-bold text-xs ${isSelected ? 'text-[#006d70]' : 'text-slate-800 group-hover:text-[#008689]'}`}>
                {preset.name}
              </div>
              {isSelected && (
                <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded-full text-xs font-bold bg-[#008689] text-white shrink-0">
                  <Check className="w-3 h-3 stroke-[3]" />
                  Chọn
                </span>
              )}
            </div>
            <div className="text-xs text-slate-600 mt-1 line-clamp-2">{preset.description}</div>
            <div className="text-xs font-semibold text-[#008689] mt-2 flex items-center justify-between">
              <span>{preset.sections.length} phần thi</span>
              <span className={`px-2 py-0.5 rounded border ${isSelected ? 'bg-white border-[#008689]/30 text-[#006d70]' : 'bg-teal-50 border-teal-100'}`}>
                {pScore.toFixed(1)}đ
              </span>
            </div>
          </button>
        );
      })}
    </div>
  </div>
);
