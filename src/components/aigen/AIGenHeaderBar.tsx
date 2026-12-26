import React from 'react';
import { History, Sparkles } from 'lucide-react';
import { GenerationPreset } from './aigenTypes';

interface AIGenHeaderBarProps {
  activeMainTab: 'generate' | 'history';
  onTabChange: (tab: 'generate' | 'history') => void;
  historyCount: number;
  activePreset: GenerationPreset;
  onApplyPreset: (preset: GenerationPreset) => void;
}

export const AIGenHeaderBar: React.FC<AIGenHeaderBarProps> = ({
  activeMainTab,
  onTabChange,
  historyCount,
  activePreset,
  onApplyPreset,
}) => (
  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 sm:gap-4 pb-3 sm:pb-4 border-b border-slate-200">
    <div>
      <div className="flex items-center gap-2 mb-1.5">
        <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-lg text-xs font-bold uppercase tracking-wider bg-teal-50 text-[#008689] border border-teal-200">
          <Sparkles className="w-3.5 h-3.5" />
          Bước 2/4 • Sinh Câu Hỏi AI (Bloom)
        </span>
      </div>
      <h1 className="text-xl font-extrabold text-slate-900 tracking-tight">
        Sinh câu hỏi AI theo Ma trận Bloom
      </h1>
      <p className="text-xs text-slate-600 mt-0.5">
        Chọn giáo trình, cấu hình ma trận Bloom hoặc tra cứu lại lịch sử các đợt sinh câu hỏi AI.
      </p>
    </div>

    <div className="flex items-center gap-2 flex-wrap">
      <div className="flex items-center bg-slate-100 p-1 rounded-xl border border-slate-200">
        <button
          type="button"
          data-testid="aigen-header-tab-generate-btn"
          onClick={() => onTabChange('generate')}
          className={`h-9 flex items-center gap-1.5 px-3 rounded-lg text-xs font-bold transition-colors cursor-pointer ${
            activeMainTab === 'generate'
              ? 'bg-[#008689] text-white shadow-sm'
              : 'text-slate-600 hover:text-slate-900'
          }`}
        >
          <Sparkles className="w-3.5 h-3.5" />
          <span>Cấu hình sinh mới</span>
        </button>

        <button
          type="button"
          data-testid="aigen-header-tab-history-btn"
          onClick={() => onTabChange('history')}
          className={`h-9 flex items-center gap-1.5 px-3 rounded-lg text-xs font-bold transition-colors cursor-pointer ${
            activeMainTab === 'history'
              ? 'bg-[#008689] text-white shadow-sm'
              : 'text-slate-600 hover:text-slate-900'
          }`}
        >
          <History className="w-3.5 h-3.5" />
          <span>Lịch sử sinh câu hỏi</span>
          {historyCount > 0 && (
            <span
              className={`ml-0.5 px-1.5 py-0.5 rounded-full text-xs font-bold ${
                activeMainTab === 'history' ? 'bg-white/20 text-white' : 'bg-slate-200 text-slate-700'
              }`}
            >
              {historyCount}
            </span>
          )}
        </button>
      </div>

      {activeMainTab === 'generate' && (
        <div className="flex items-center gap-1.5 flex-wrap">
          {[
            { id: 'giuaKy' as const, label: 'Giữa kỳ (20 câu)' },
            { id: 'cuoiKy' as const, label: 'Cuối kỳ (40 câu)' },
            { id: 'quiz15p' as const, label: '15p (10 câu)' },
          ].map((preset) => (
            <button
              type="button"
              data-testid={`aigen-header-preset-${preset.id.toLowerCase()}-btn`}
              key={preset.id}
              onClick={() => onApplyPreset(preset.id)}
              className={`h-9 px-3 rounded-xl text-xs font-semibold transition-colors cursor-pointer ${
                activePreset === preset.id
                  ? 'bg-[#008689] text-white shadow-sm'
                  : 'bg-white border border-slate-200 text-slate-700 hover:border-[#008689]/50 hover:text-[#008689]'
              }`}
            >
              {preset.label}
            </button>
          ))}
        </div>
      )}
    </div>
  </div>
);
