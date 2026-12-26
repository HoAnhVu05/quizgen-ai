import React, { useState } from 'react';
import type { DisambiguationChoicesActionData } from '../../QuantaMarkdownRenderer';

export const DisambiguationChoicesCard: React.FC<{
  data: DisambiguationChoicesActionData;
  onSelectDisambiguation?: (sessionId: string, choiceId: string, label: string) => void;
}> = ({ data, onSelectDisambiguation }) => {
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const choices = Array.isArray(data?.choices) ? data.choices : [];
  const sessionId = String(data?.sessionId || data?.session_id || '').trim();
  if (choices.length === 0) return null;

  return (
    <div className="my-2.5 p-3 rounded-xl bg-teal-50/70 border border-teal-200/80 space-y-2">
      <div className="text-[11px] font-bold text-teal-900">
        {data?.prompt || 'Vui lòng chọn mục chính xác để Quanta tiếp tục:'}
      </div>
      <div className="flex flex-col gap-1.5">
        {choices.map((choice, idx) => {
          const isChosen = selectedId === choice.id;
          return (
            <button
              key={choice.id || idx}
              type="button"
              data-testid={`markdown-disambiguation-choice-btn-${idx}`}
              disabled={Boolean(selectedId)}
              onClick={() => {
                setSelectedId(choice.id);
                onSelectDisambiguation?.(sessionId, choice.id, choice.label);
              }}
              className={`w-full text-left px-3 py-2 rounded-lg border text-xs transition-all cursor-pointer disabled:cursor-default ${
                isChosen
                  ? 'bg-teal-600 text-white border-teal-600 font-semibold'
                  : 'bg-white hover:bg-teal-50 text-slate-800 border-slate-200 hover:border-teal-400 disabled:opacity-60'
              }`}
            >
              <div className="font-semibold">{choice.label}</div>
              {choice.subtitle && (
                <div className={`text-[10px] mt-0.5 ${isChosen ? 'text-teal-100' : 'text-slate-500'}`}>
                  {choice.subtitle}
                </div>
              )}
            </button>
          );
        })}
      </div>
    </div>
  );
};
