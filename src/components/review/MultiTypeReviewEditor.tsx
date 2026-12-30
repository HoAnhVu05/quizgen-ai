import React from 'react';
import { BookOpen, CheckSquare, FileText, GitFork, Hash, Scale } from 'lucide-react';
import { Question } from '../../types';
import { isQuestionVietnamese, resolveQuestionAnswerMode } from '../../utils/examPartitionUtils';
import { MathRenderer } from '../MathRenderer';

interface MultiTypeReviewEditorProps {
  question: Question;
  isEditing: boolean;
  editStatements: NonNullable<Question['statements']>;
  onChangeStatements: (next: NonNullable<Question['statements']>) => void;
  editShortAnswer: string;
  onChangeShortAnswer: (val: string) => void;
  editCorrectIds: string[];
  onToggleMultiCorrectId: (optId: string) => void;
  editOptions: Question['options'];
  onOptionTextChange: (optId: string, val: string) => void;
  editPassageTitle: string;
  editPassageContent: string;
  onChangePassageTitle: (val: string) => void;
  onChangePassageContent: (val: string) => void;
  editMatchingPairs: NonNullable<Question['matchingPairs']>;
  onChangeMatchingPairs: (next: NonNullable<Question['matchingPairs']>) => void;
  editSampleAnswer: string;
  onChangeSampleAnswer: (val: string) => void;
  editEssayRubric: NonNullable<Question['essayRubric']>;
  onChangeEssayRubric: (next: NonNullable<Question['essayRubric']>) => void;
}

export const PassageReviewBanner: React.FC<{
  question: Question; isEditing: boolean; editPassageTitle: string; editPassageContent: string;
  onChangePassageTitle: (val: string) => void; onChangePassageContent: (val: string) => void;
}> = ({ question, isEditing, editPassageTitle, editPassageContent, onChangePassageTitle, onChangePassageContent }) => {
  if (!question.passageData && !editPassageContent && !(isEditing && question.questionType === 'GROUP_PASSAGE')) return null;
  const isCloze = Boolean(question.passageData?.isCloze);
  return (
    <div className="p-3.5 rounded-xl bg-purple-50/70 border border-purple-200 space-y-2 mb-3">
      <div className="flex items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1.5 text-[11px] font-bold text-purple-800 uppercase">
          <BookOpen className="w-3.5 h-3.5 text-purple-600" />
          {isCloze ? 'Đoạn văn đục lỗ (Cloze Test)' : 'Bài đọc / Tình huống dùng chung'}
        </span>
      </div>
      {isEditing ? (
        <div className="space-y-2">
          <input
            data-testid="review-multitype-passage-title-input"
            type="text"
            value={editPassageTitle}
            onChange={(e) => onChangePassageTitle(e.target.value)}
            className="w-full px-2.5 py-1.5 rounded-lg border border-purple-200 bg-white text-xs font-bold text-slate-800 focus:outline-none focus:border-[#008689]"
            placeholder="Tiêu đề bài đọc..."
          />
          <textarea
            data-testid="review-multitype-passage-content-textarea"
            rows={4}
            value={editPassageContent}
            onChange={(e) => onChangePassageContent(e.target.value)}
            className="w-full px-2.5 py-1.5 rounded-lg border border-purple-200 bg-white text-xs text-slate-700 leading-relaxed focus:outline-none focus:border-[#008689]"
            placeholder="Nội dung đoạn văn..."
          />
        </div>
      ) : (
        <div className="space-y-1">
          {question.passageData?.title && (
            <div className="text-xs font-bold text-slate-900">{question.passageData.title}</div>
          )}
          <div className="text-xs text-slate-700 leading-relaxed whitespace-pre-wrap">
            <MathRenderer content={question.passageData?.content || ''} />
          </div>
        </div>
      )}
    </div>
  );
};

export const MultiTypeReviewEditor: React.FC<MultiTypeReviewEditorProps> = ({
  question,
  isEditing,
  editStatements,
  onChangeStatements,
  editShortAnswer,
  onChangeShortAnswer,
  editCorrectIds,
  onToggleMultiCorrectId,
  editOptions,
  onOptionTextChange,
  editMatchingPairs,
  onChangeMatchingPairs,
  editSampleAnswer,
  onChangeSampleAnswer,
  editEssayRubric,
  onChangeEssayRubric,
}) => {
  const qType = question.questionType || 'SINGLE_CHOICE';
  const ansMode = resolveQuestionAnswerMode(question);

  if (qType === 'TRUE_FALSE_GROUP' || (question.statements && question.statements.length > 0)) {
    const list = isEditing ? editStatements : question.statements || [];
    const isViQ = isQuestionVietnamese(question);
    return (
      <div className="space-y-2.5">
        <label className="flex items-center gap-1.5 text-[11px] font-bold text-emerald-700 uppercase">
          <Scale className="w-3.5 h-3.5" />
          4 Nhận định Đúng / Sai ({ansMode === 'MCQ_OMR' ? `Tổ hợp OMR A–D (${isViQ ? 'Đ/S' : 'T/F'})` : ansMode === 'WRITTEN' ? 'Đánh dấu trên giấy' : 'Chuẩn Bộ GD&ĐT 2025'})
        </label>
        {list.map((stmt, idx) => (
          <div
            key={stmt.id || idx}
            className={`p-3 rounded-lg border text-sm flex items-start gap-2.5 ${
              stmt.isCorrect
                ? 'bg-emerald-50/60 border-emerald-200'
                : 'bg-rose-50/40 border-rose-200'
            }`}
          >
            <button
              data-testid={`review-multitype-stmt-toggle-${idx}-btn`}
              type="button"
              disabled={!isEditing}
              onClick={() => {
                const next = editStatements.map((s, i) =>
                  i === idx ? { ...s, isCorrect: !s.isCorrect } : s
                );
                onChangeStatements(next);
              }}
              className={`px-2 py-1 rounded-md text-xs font-bold shrink-0 cursor-pointer disabled:cursor-default ${
                stmt.isCorrect
                  ? 'bg-emerald-600 text-white'
                  : 'bg-rose-600 text-white'
              }`}
              title={isEditing ? 'Bấm để đổi Đúng / Sai' : undefined}
            >
              {stmt.label || String.fromCharCode(97 + idx)}) {stmt.isCorrect ? (isViQ ? 'ĐÚNG' : 'TRUE') : (isViQ ? 'SAI' : 'FALSE')}
            </button>
            {isEditing ? (
              <input
                data-testid={`review-multitype-stmt-text-${idx}-input`}
                type="text"
                value={stmt.text}
                onChange={(e) => {
                  const next = editStatements.map((s, i) =>
                    i === idx ? { ...s, text: e.target.value } : s
                  );
                  onChangeStatements(next);
                }}
                className="flex-1 bg-white px-2.5 py-1 rounded border border-slate-300 text-sm focus:outline-none focus:border-[#008689]"
              />
            ) : (
              <div className="flex-1 text-slate-800 leading-relaxed">
                <MathRenderer content={stmt.text} />
              </div>
            )}
          </div>
        ))}
      </div>
    );
  }

  if (qType === 'SHORT_ANSWER' || (qType === 'GROUP_PASSAGE' && ansMode === 'WRITTEN')) {
    if (qType === 'SHORT_ANSWER' && ansMode === 'MCQ_OMR') {
      return null;
    }
    return (
      <div className="space-y-2">
        <label className="flex items-center gap-1.5 text-[11px] font-bold text-amber-700 uppercase">
          <Hash className="w-3.5 h-3.5" />
          {ansMode === 'OMR_2025'
            ? 'Đáp án Trả lời ngắn điền số (Chuẩn Bộ GD&ĐT 2025)'
            : 'Đáp án Tự luận ngắn / Điền trực tiếp trên giấy'}
        </label>
        {isEditing ? (
          <input
            data-testid="review-multitype-short-answer-input"
            type="text"
            value={editShortAnswer}
            onChange={(e) => onChangeShortAnswer(e.target.value)}
            className="w-full px-3 py-2 rounded-lg border border-amber-300 bg-amber-50/40 text-sm font-mono font-bold text-slate-900 focus:outline-none focus:border-[#008689]"
            placeholder="Nhập kết quả số hoặc từ/câu trả lời ngắn chính xác..."
          />
        ) : (
          <div className="p-3 rounded-lg border border-amber-200 bg-amber-50/60 text-sm flex items-center gap-2">
            <span className="text-xs font-bold text-amber-800">Đáp án chuẩn:</span>
            <span className="font-mono font-bold text-slate-900 bg-white px-2.5 py-1 rounded border border-amber-200">
              {(() => {
                const shortAnsDisplay = String(question.shortAnswer ?? question.sampleAnswer ?? '').trim();
                return shortAnsDisplay ? <MathRenderer content={shortAnsDisplay} inline /> : '(Chưa có đáp án)';
              })()}
            </span>
          </div>
        )}
      </div>
    );
  }

  if (qType === 'MULTIPLE_RESPONSE') {
    if (ansMode === 'WRITTEN') {
      const sample = isEditing ? editSampleAnswer : question.sampleAnswer || question.explanation || '';
      return (
        <div className="space-y-1.5">
          <label className="flex items-center gap-1.5 text-[11px] font-bold text-indigo-700 uppercase">
            <CheckSquare className="w-3.5 h-3.5" />
            Đáp án mẫu Nhiều ý đúng (Tự luận liệt kê trên giấy)
          </label>
          {isEditing ? (
            <textarea
              data-testid="review-multitype-multi-sample-textarea"
              rows={3}
              value={editSampleAnswer}
              onChange={(e) => onChangeSampleAnswer(e.target.value)}
              className="w-full p-2.5 rounded-lg border border-indigo-200 bg-indigo-50/20 text-xs text-slate-800 leading-relaxed focus:outline-none focus:border-[#008689]"
              placeholder="Liệt kê các nhận định đúng và lý giải ngắn gọn..."
            />
          ) : (
            <div className="p-3 rounded-lg border border-indigo-200 bg-indigo-50/30 text-xs text-slate-800 whitespace-pre-wrap leading-relaxed">
              <MathRenderer content={sample || '(Chưa có đáp án mẫu)'} />
            </div>
          )}
        </div>
      );
    }
    const opts = (isEditing ? editOptions : question.options) || [];
    const selectedIds = isEditing
      ? editCorrectIds
      : question.correctAnswerIds && question.correctAnswerIds.length > 0
      ? question.correctAnswerIds
      : [question.correctAnswerId].filter(Boolean);
    return (
      <div className="space-y-2.5">
        <label className="flex items-center gap-1.5 text-[11px] font-bold text-indigo-700 uppercase">
          <CheckSquare className="w-3.5 h-3.5" />
          Phương án trả lời — Nhiều đáp án đúng {isEditing && '(Bấm chọn nhiều ý đúng)'}
        </label>
        {opts.map((opt) => {
          const isChecked = selectedIds.includes(opt.id);
          return (
            <div
              key={opt.id}
              className={`p-3 rounded-lg border text-sm flex items-start gap-3 ${
                isChecked
                  ? 'bg-indigo-50/70 border-indigo-300 text-indigo-950'
                  : 'bg-slate-50/60 border-slate-200 text-slate-700'
              }`}
            >
              <button
                data-testid={`review-multitype-multi-toggle-${opt.id}-btn`}
                type="button"
                disabled={!isEditing}
                onClick={() => onToggleMultiCorrectId(opt.id)}
                className={`w-6 h-6 rounded-md text-xs font-bold flex items-center justify-center shrink-0 mt-0.5 cursor-pointer disabled:cursor-default ${
                  isChecked
                    ? 'bg-indigo-600 text-white'
                    : 'bg-white border border-slate-300 text-slate-600'
                }`}
              >
                {opt.label}
              </button>
              {isEditing ? (
                <input
                  data-testid={`review-multitype-multi-text-${opt.id}-input`}
                  type="text"
                  value={opt.text}
                  onChange={(e) => onOptionTextChange(opt.id, e.target.value)}
                  className="flex-1 bg-white px-2.5 py-1 rounded border border-slate-300 text-sm focus:outline-none focus:border-[#008689]"
                />
              ) : (
                <div className="flex-1 leading-relaxed">
                  <MathRenderer content={opt.text} />
                </div>
              )}
            </div>
          );
        })}
      </div>
    );
  }

  if (qType === 'MATCHING') {
    const pairs = isEditing ? editMatchingPairs : question.matchingPairs || [];
    return (
      <div className="space-y-2.5">
        <label className="flex items-center gap-1.5 text-[11px] font-bold text-cyan-700 uppercase">
          <GitFork className="w-3.5 h-3.5" />
          Các cặp Ghép đôi tương ứng (Cột A ↔ Cột B)
        </label>
        <div className="space-y-2">
          {pairs.map((pair, idx) => (
            <div
              key={pair.id || idx}
              className="grid grid-cols-1 sm:grid-cols-2 gap-2 p-2.5 rounded-lg border border-cyan-200 bg-cyan-50/40 text-xs"
            >
              {isEditing ? (
                <>
                  <input
                    data-testid={`review-multitype-match-left-${idx}-input`}
                    type="text"
                    value={pair.leftText}
                    onChange={(e) => {
                      const next = editMatchingPairs.map((p, i) =>
                        i === idx ? { ...p, leftText: e.target.value } : p
                      );
                      onChangeMatchingPairs(next);
                    }}
                    className="px-2.5 py-1.5 rounded border border-slate-300 bg-white text-slate-800"
                    placeholder={`Cột A - Mục ${idx + 1}`}
                  />
                  <input
                    data-testid={`review-multitype-match-right-${idx}-input`}
                    type="text"
                    value={pair.rightText}
                    onChange={(e) => {
                      const next = editMatchingPairs.map((p, i) =>
                        i === idx ? { ...p, rightText: e.target.value } : p
                      );
                      onChangeMatchingPairs(next);
                    }}
                    className="px-2.5 py-1.5 rounded border border-slate-300 bg-white text-slate-800"
                    placeholder={`Cột B - Mục ${idx + 1}`}
                  />
                </>
              ) : (
                <>
                  <div className="font-semibold text-slate-800 flex items-center gap-1.5">
                    <span className="font-bold text-cyan-700">{idx + 1}.</span>
                    <MathRenderer content={pair.leftText} inline />
                  </div>
                  <div className="text-slate-700 flex items-center gap-1.5 sm:border-l sm:border-cyan-200 sm:pl-2.5">
                    <span className="font-bold text-emerald-700">↔ {String.fromCharCode(65 + idx)}.</span>
                    <MathRenderer content={pair.rightText} inline />
                  </div>
                </>
              )}
            </div>
          ))}
        </div>
      </div>
    );
  }

  if (qType === 'ESSAY') {
    const rubric = isEditing ? editEssayRubric : question.essayRubric || [];
    const sample = isEditing ? editSampleAnswer : question.sampleAnswer || '';
    return (
      <div className="space-y-3">
        <div className="space-y-1.5">
          <label className="flex items-center gap-1.5 text-[11px] font-bold text-rose-700 uppercase">
            <FileText className="w-3.5 h-3.5" />
            Bài giải mẫu / Hướng dẫn trả lời Tự luận
          </label>
          {isEditing ? (
            <textarea
              data-testid="review-multitype-essay-sample-textarea"
              rows={4}
              value={editSampleAnswer}
              onChange={(e) => onChangeSampleAnswer(e.target.value)}
              className="w-full p-2.5 rounded-lg border border-rose-200 bg-rose-50/20 text-xs text-slate-800 leading-relaxed focus:outline-none focus:border-[#008689]"
              placeholder="Nhập các bước giải mẫu hoặc dàn ý trả lời chuẩn..."
            />
          ) : (
            <div className="p-3 rounded-lg border border-rose-200 bg-rose-50/30 text-xs text-slate-800 whitespace-pre-wrap leading-relaxed">
              <MathRenderer content={sample || '(Chưa có bài giải mẫu)'} />
            </div>
          )}
        </div>

        {rubric.length > 0 && (
          <div className="space-y-1.5">
            <span className="block text-[11px] font-bold text-slate-600 uppercase">
              Thang điểm chấm chi tiết (Rubric)
            </span>
            {rubric.map((rb, idx) => (
              <div
                key={rb.id || idx}
                className="flex items-center gap-2 p-2 rounded-lg border border-slate-200 bg-slate-50 text-xs"
              >
                {isEditing ? (
                  <>
                    <input
                      data-testid={`review-multitype-rubric-step-${idx}-input`}
                      type="text"
                      value={rb.step}
                      onChange={(e) => {
                        const next = editEssayRubric.map((r, i) =>
                          i === idx ? { ...r, step: e.target.value } : r
                        );
                        onChangeEssayRubric(next);
                      }}
                      className="flex-1 px-2 py-1 rounded border border-slate-300 bg-white text-slate-800"
                    />
                    <input
                      data-testid={`review-multitype-rubric-score-${idx}-input`}
                      type="number"
                      step={0.25}
                      min={0}
                      value={rb.score}
                      onChange={(e) => {
                        const parsed = Number(e.target.value);
                        const safeScore = Number.isFinite(parsed) ? Math.max(0, parsed) : 0;
                        onChangeEssayRubric(editEssayRubric.map((r, i) => (i === idx ? { ...r, score: safeScore } : r)));
                      }}
                      className="w-20 px-2 py-1 rounded border border-slate-300 bg-white font-bold text-rose-700 text-right"
                    />
                  </>
                ) : (
                  <>
                    <span className="flex-1 text-slate-700">
                      • <MathRenderer content={rb.step} inline />
                    </span>
                    <span className="px-2 py-0.5 rounded bg-rose-100 text-rose-800 font-bold shrink-0">
                      {rb.score} điểm
                    </span>
                  </>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    );
  }

  return null;
};
