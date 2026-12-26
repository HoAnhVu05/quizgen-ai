import React from 'react';
import { CheckCircle2, Clock, XCircle } from 'lucide-react';
import { Question } from '../../types';
import { getAnswerModeMeta, resolveQuestionAnswerMode } from '../../utils/examPartitionUtils';
import MathRenderer from '../MathRenderer';
import { BLOOM_STYLE, getReviewStatusBadgeMeta } from './reviewConstants';

interface ReviewQuestionListPaneProps {
  filteredQuestions: Question[];
  activeQuestionId?: string;
  isFullscreenSplit: boolean;
  isDocSplitExpanded: boolean;
  onSelectQuestion: (id: string) => void;
}

export const ReviewQuestionListPane: React.FC<ReviewQuestionListPaneProps> = ({
  filteredQuestions,
  activeQuestionId,
  isFullscreenSplit,
  isDocSplitExpanded,
  onSelectQuestion,
}) => {
  const renderStatusIcon = (status: Question['status']) => {
    const kind = getReviewStatusBadgeMeta(status).kind;
    if (kind === 'approved') return <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />;
    if (kind === 'rejected') return <XCircle className="w-3.5 h-3.5 text-rose-500 shrink-0" />;
    return <Clock className="w-3.5 h-3.5 text-amber-500 shrink-0" />;
  };

  return (
    <div
      className={`${
        isFullscreenSplit ? 'hidden' : isDocSplitExpanded ? 'lg:hidden' : 'lg:col-span-3'
      } bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden`}
    >
      <div className="p-3.5 border-b border-slate-200 bg-slate-50 flex items-center justify-between">
        <span className="text-xs font-bold text-slate-600 uppercase tracking-wider">
          Danh sách câu hỏi ({filteredQuestions.length})
        </span>
      </div>

      <div className="divide-y divide-slate-100 max-h-56 sm:max-h-72 lg:max-h-[600px] overflow-y-auto">
        {filteredQuestions.map((q, idx) => {
          const isSelected = activeQuestionId === q.id;
          const bloomCfg = BLOOM_STYLE[q.bloomLevel];
          const qMode = resolveQuestionAnswerMode(q);
          const modeMeta = getAnswerModeMeta(qMode);
          return (
            <button
              data-testid={`review-list-item-${q.id}-btn`}
              data-question-id={q.id}
              key={q.id}
              type="button"
              onClick={() => onSelectQuestion(q.id)}
              className={`w-full text-left p-3.5 transition-colors flex items-start gap-2.5 cursor-pointer ${
                isSelected
                  ? 'bg-[#e6f4f4]/70 border-l-4 border-l-[#008689]'
                  : 'hover:bg-slate-50'
              }`}
            >
              <div className="mt-0.5">{renderStatusIcon(q.status)}</div>
              <div className="min-w-0 flex-1">
                <div className="flex items-center justify-between gap-1 flex-wrap">
                  <div className="flex items-center gap-1.5">
                    <span className="text-xs font-bold text-slate-700">Câu {idx + 1}</span>
                    <span className={`text-xs font-semibold px-1.5 py-0.5 rounded border ${modeMeta.badgeClass}`}>
                      {modeMeta.badgeLabel}
                    </span>
                    {(q.isFallback || q.criticStatus === 'fallback_warning') ? (
                      <span className="text-xs font-bold px-1.5 py-0.5 rounded bg-rose-600 text-white">
                        Dự phòng
                      </span>
                    ) : q.needsReview ? (
                      <span className="text-xs font-semibold px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 border border-amber-300">
                        Cần xem
                      </span>
                    ) : null}
                  </div>
                  <span
                    className={`text-xs font-semibold px-1.5 py-0.5 rounded border ${bloomCfg.bg} ${bloomCfg.color} ${bloomCfg.border}`}
                  >
                    {q.bloomLevel}
                  </span>
                </div>
                <div className="text-xs text-slate-600 line-clamp-2 mt-1">
                  <MathRenderer content={q.question} inline />
                </div>
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
};
