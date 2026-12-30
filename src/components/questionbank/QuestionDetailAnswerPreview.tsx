import React from 'react';
import { Question } from '../../types';
import {
  formatTrueFalseOptionForLang,
  isQuestionVietnamese,
  resolveQuestionAnswerMode,
} from '../../utils/examPartitionUtils';
import MathRenderer from '../MathRenderer';
import { formatShortAnswerValue } from './questionDetailHelpers';

export const QuestionDetailAnswerPreview: React.FC<{ question: Question }> = ({ question }) => {
  const qMode = resolveQuestionAnswerMode(question);
  const qType = question.questionType || 'SINGLE_CHOICE';
  const isViDetail = isQuestionVietnamese(question);

  if (qMode === 'MCQ_OMR') {
    return (
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
        {question.options.map((opt) => {
          const isCorrect =
            qType === 'MULTIPLE_RESPONSE' && question.correctAnswerIds?.length
              ? question.correctAnswerIds.includes(opt.id)
              : opt.id === question.correctAnswerId;
          return (
            <div
              key={opt.id}
              className={`p-3 rounded-2xl border transition-all flex items-start gap-3 ${
                isCorrect
                  ? 'bg-emerald-50/80 border-emerald-300 ring-1 ring-emerald-300'
                  : 'bg-white border-slate-200'
              }`}
            >
              <div
                className={`w-6 h-6 rounded-lg font-bold text-xs flex items-center justify-center shrink-0 ${
                  isCorrect ? 'bg-emerald-600 text-white' : 'bg-slate-100 text-slate-700'
                }`}
              >
                {opt.label}
              </div>
              <div className="text-xs text-slate-800 leading-relaxed flex-1">
                <MathRenderer content={formatTrueFalseOptionForLang(opt.text, isViDetail)} />
              </div>
            </div>
          );
        })}
      </div>
    );
  }

  if (question.statements && question.statements.length > 0) {
    return (
      <div className="space-y-1.5">
        {question.statements.map((s, idx) => (
          <div
            key={s.id || idx}
            className={`p-2.5 rounded-xl border text-xs flex items-center justify-between gap-2 ${
              s.isCorrect ? 'bg-emerald-50 border-emerald-200 text-emerald-900' : 'bg-rose-50/40 border-rose-200 text-slate-700'
            }`}
          >
            <span className="flex-1 min-w-0">
              <strong>{s.label || String.fromCharCode(97 + idx)})</strong>{' '}
              <MathRenderer content={s.text} inline />
            </span>
            <span className="font-bold shrink-0">
              {s.isCorrect ? (isViDetail ? 'ĐÚNG' : 'TRUE') : isViDetail ? 'SAI' : 'FALSE'}
            </span>
          </div>
        ))}
      </div>
    );
  }

  if (question.questionType === 'SHORT_ANSWER') {
    return (
      <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-xs font-bold text-slate-900">
        Đáp án ngắn: <MathRenderer content={formatShortAnswerValue(question.shortAnswer)} inline />
      </div>
    );
  }

  if (question.questionType === 'MATCHING' && question.matchingPairs) {
    return (
      <div className="space-y-1.5">
        {question.matchingPairs.map((p, idx) => (
          <div key={p.id || idx} className="p-2.5 rounded-xl bg-cyan-50/50 border border-cyan-200 text-xs flex items-center justify-between gap-2">
            <span><strong>{idx + 1}.</strong> <MathRenderer content={p.leftText} inline /></span>
            <span className="font-bold text-emerald-700">↔ <MathRenderer content={p.rightText} inline /></span>
          </div>
        ))}
      </div>
    );
  }

  if (question.questionType === 'ESSAY') {
    return (
      <div className="p-3 rounded-xl bg-rose-50/50 border border-rose-200 text-xs space-y-2">
        {question.sampleAnswer && (
          <div className="whitespace-pre-wrap text-slate-800">
            <MathRenderer content={question.sampleAnswer} />
          </div>
        )}
        {question.essayRubric && question.essayRubric.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {question.essayRubric.map((rb, idx) => (
              <span key={idx} className="px-2 py-0.5 rounded bg-white border border-rose-200 text-rose-800 font-bold">
                <MathRenderer content={rb.step} inline /> ({rb.score}đ)
              </span>
            ))}
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 text-xs font-bold text-slate-800">
      Đáp án: <MathRenderer content={formatShortAnswerValue(question.shortAnswer ?? question.sampleAnswer) || 'Xem hướng dẫn chấm'} inline />
    </div>
  );
};
