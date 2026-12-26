import React, { useState } from 'react';
import { BookOpen, Scale, Hash } from 'lucide-react';
import { Question, BloomLevel } from '../../types';
import { formatTrueFalseOptionForLang, isQuestionVietnamese } from '../../utils/examPartitionUtils';
import MathRenderer from '../MathRenderer';
import { resolveImageUrl } from '../../services/apiClient';

interface QuestionReviewCardProps {
  question: Question;
  index: number;
}

const BLOOM_COLORS: Record<BloomLevel, { bg: string; text: string; border: string }> = {
  'Nhận biết': { bg: 'bg-sky-50', text: 'text-sky-700', border: 'border-sky-200' },
  'Thông hiểu': { bg: 'bg-teal-50', text: 'text-teal-700', border: 'border-teal-200' },
  'Vận dụng': { bg: 'bg-amber-50', text: 'text-amber-700', border: 'border-amber-200' },
  'Phân tích': { bg: 'bg-indigo-50', text: 'text-indigo-700', border: 'border-indigo-200' },
};

export const QuestionReviewCard: React.FC<QuestionReviewCardProps> = ({
  question,
  index,
}) => {
  const [imgError, setImgError] = useState(false);
  const bloomStyle = BLOOM_COLORS[question.bloomLevel] || BLOOM_COLORS['Nhận biết'];

  return (
    <div
      data-testid={`aigen-card-${question.id}`}
      data-question-id={question.id}
      className="p-4 rounded-xl border border-slate-200 bg-slate-50/50 hover:border-slate-300 transition-all space-y-3"
    >
      {/* Top Bar: Question Index & Bloom / LaTeX / Type Badges */}
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-center gap-2 flex-wrap">
          <span className="px-2 py-0.5 rounded-md bg-[#e0f7fa] text-[#006d70] font-extrabold text-xs">
            Câu {index + 1}
          </span>
          <span
            className={`px-2 py-0.5 rounded text-[10px] font-bold border ${bloomStyle.bg} ${bloomStyle.text} ${bloomStyle.border}`}
          >
            {question.bloomLevel}
          </span>
          {(question.hasFormula || question.question.includes('$')) && (
            <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-purple-50 text-purple-700 border border-purple-200">
              ∑ LaTeX
            </span>
          )}
          {question.confidenceScore !== undefined && (
            <span className="text-[10px] text-slate-400 font-medium">
              Độ tin cậy: {question.confidenceScore}%
            </span>
          )}
          {question.questionType === 'GROUP_PASSAGE' && (
            <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-purple-100 text-purple-700 border border-purple-200 flex items-center gap-1">
              <BookOpen className="w-3 h-3" /> Bài đọc / Tình huống
            </span>
          )}
          {question.questionType === 'TRUE_FALSE_GROUP' && (
            <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-100 text-emerald-800 border border-emerald-200 flex items-center gap-1">
              <Scale className="w-3 h-3" /> Đúng/Sai 4 ý
            </span>
          )}
          {question.questionType === 'SHORT_ANSWER' && (
            <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-amber-100 text-amber-800 border border-amber-200 flex items-center gap-1">
              <Hash className="w-3 h-3" /> Trả lời ngắn
            </span>
          )}
        </div>
      </div>

      {/* Question Content */}
      <div className="space-y-2">
        {question.passageData && (
          <div className="p-3.5 rounded-xl bg-purple-50/70 border border-purple-200 text-xs text-slate-800 space-y-2">
            <div className="flex items-center gap-2 font-bold text-purple-900 text-xs">
              <BookOpen className="w-4 h-4 text-purple-700 shrink-0" />
              <span>{question.passageData.title || 'Đoạn văn bản bài đọc / Kịch bản tình huống'}</span>
            </div>
            <div className="text-slate-700 leading-relaxed text-[11px] whitespace-pre-wrap font-sans bg-white/80 p-2.5 rounded-lg border border-purple-100">
              {question.passageData.content}
            </div>
            {question.passageData.imageUrl && (
              <div className="text-center pt-1">
                <img
                  src={resolveImageUrl(question.passageData.imageUrl)}
                  alt={question.passageData.imageCaption || 'Sơ đồ bài đọc'}
                  className="max-h-36 mx-auto rounded object-contain border border-purple-200"
                />
                {question.passageData.imageCaption && (
                  <div className="text-[10px] text-purple-800 italic mt-1">
                    {question.passageData.imageCaption}
                  </div>
                )}
              </div>
            )}
          </div>
        )}

        <div className="text-xs font-semibold text-slate-900 leading-relaxed">
          <MathRenderer content={question.question} inline />
        </div>
      </div>

      {/* Optional Image (read-only) */}
      {question.hasImage && question.imageUrl && (
        <div className="p-2 bg-white rounded-lg border border-slate-200 text-center max-w-sm mx-auto">
          {imgError ? (
            <div className="p-2.5 bg-amber-50 border border-amber-200 rounded-lg text-center">
              <p className="text-[11px] text-amber-800 font-semibold">Không thể hiển thị hình ảnh của câu hỏi</p>
            </div>
          ) : (
            <>
              <img
                src={resolveImageUrl(question.imageUrl)}
                alt={question.imageCaption || 'Hình sơ đồ'}
                className="max-h-40 mx-auto rounded object-contain"
                onError={() => setImgError(true)}
              />
              {question.imageCaption && (
                <p className="text-[10px] text-slate-500 italic mt-1">{question.imageCaption}</p>
              )}
            </>
          )}
        </div>
      )}

      {/* Options List or True/False Statements (read-only) */}
      {question.questionType === 'TRUE_FALSE_GROUP' || Boolean(question.statements && question.statements.length > 0) ? (
        <div className="space-y-2 pt-1">
          <div className="text-[11px] font-bold text-slate-600 uppercase tracking-wider flex items-center gap-1.5">
            <Scale className="w-3.5 h-3.5 text-emerald-600" />
            <span>Các nhận định đánh giá Đúng / Sai (Chuẩn Bộ GD&ĐT):</span>
          </div>
          {(question.statements || []).map((stmt, sIdx) => {
            const isStmtCorrect = stmt.isCorrect;
            const isViCard = isQuestionVietnamese(question);
            return (
              <div
                key={stmt.id || sIdx}
                className="p-2.5 rounded-xl text-xs flex flex-col sm:flex-row sm:items-center justify-between gap-2.5 bg-white border border-slate-200"
              >
                <div className="flex items-start gap-2 flex-1">
                  <span className="w-5 h-5 rounded-full bg-slate-100 text-slate-700 font-bold text-[11px] flex items-center justify-center shrink-0 border border-slate-200">
                    {stmt.label || String.fromCharCode(97 + sIdx)})
                  </span>
                  <div className="leading-snug text-slate-800">
                    <MathRenderer content={stmt.text} inline />
                  </div>
                </div>
                <div className="flex items-center gap-1.5 shrink-0 self-end sm:self-center">
                  <span
                    className={`px-3 py-1 rounded-lg text-xs font-bold ${
                      isStmtCorrect ? 'bg-emerald-600 text-white shadow-xs' : 'bg-slate-100 text-slate-400'
                    }`}
                  >
                    {isViCard ? 'ĐÚNG' : 'TRUE'}
                  </span>
                  <span
                    className={`px-3 py-1 rounded-lg text-xs font-bold ${
                      !isStmtCorrect ? 'bg-rose-600 text-white shadow-xs' : 'bg-slate-100 text-slate-400'
                    }`}
                  >
                    {isViCard ? 'SAI' : 'FALSE'}
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      ) : (question.questionType === 'SHORT_ANSWER' || (question.shortAnswer !== undefined && question.shortAnswer !== '')) ? (
        <div className="p-3 rounded-xl bg-amber-50/70 border border-amber-200 space-y-1.5">
          <div className="text-[11px] font-bold text-amber-900 flex items-center gap-1.5">
            <Hash className="w-3.5 h-3.5 text-amber-700" /> Đáp án ngắn / Giá trị điền số:
          </div>
          <div className="font-mono bg-white px-3 py-1.5 rounded-lg border border-amber-300 font-bold text-slate-900 text-xs inline-block">
            {String(question.shortAnswer || 'Chưa thiết lập đáp án')}
          </div>
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 pt-1">
          {(() => {
            const raw = question.options;
            const labels = ['A', 'B', 'C', 'D'];
            const isViCard = isQuestionVietnamese(question);
            const opts =
              Array.isArray(raw) && raw.length > 0
                ? raw.map((o, idx) => ({
                    ...o,
                    label: o.label || labels[idx] || String(idx + 1),
                    text: formatTrueFalseOptionForLang(o.text || (o as any).content || '', isViCard),
                  }))
                : [
                    { id: 'opt-a', label: 'A', text: 'Phương án A' },
                    { id: 'opt-b', label: 'B', text: 'Phương án B' },
                    { id: 'opt-c', label: 'C', text: 'Phương án C' },
                    { id: 'opt-d', label: 'D', text: 'Phương án D' },
                  ];

            return opts.map((opt) => {
              const isCorrect = opt.id === question.correctAnswerId;
              return (
                <div
                  key={opt.id}
                  className={`p-2.5 rounded-xl text-xs flex items-start gap-2 ${
                    isCorrect
                      ? 'bg-emerald-50 border-2 border-emerald-400 text-emerald-900 font-semibold shadow-2xs'
                      : 'bg-white border border-slate-200 text-slate-700'
                  }`}
                >
                  <span
                    className={`w-5 h-5 rounded-full flex items-center justify-center shrink-0 font-bold text-[11px] ${
                      isCorrect
                        ? 'bg-emerald-600 text-white'
                        : 'bg-slate-100 text-slate-600 border border-slate-200'
                    }`}
                  >
                    {opt.label}
                  </span>
                  <div className="flex-1 leading-snug">
                    <MathRenderer content={opt.text} />
                  </div>
                </div>
              );
            });
          })()}
        </div>
      )}

      {/* Explanation Box */}
      {question.explanation && (
        <div className="text-[11px] text-slate-600 bg-white p-2.5 rounded-lg border border-slate-200 leading-relaxed">
          <strong className="text-slate-800">Giải thích: </strong>
          <MathRenderer content={question.explanation} inline />
        </div>
      )}
    </div>
  );
};

export default QuestionReviewCard;
