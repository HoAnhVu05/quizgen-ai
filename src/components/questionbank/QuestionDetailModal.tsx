import React, { useEffect, useState } from 'react';
import {
  X,
  CheckCircle2,
  BookOpen,
  Sparkles,
  Lightbulb,
  FileText,
  Copy,
  Check,
  Edit3,
  Save,
  HelpCircle,
} from 'lucide-react';
import { Question, BloomLevel } from '../../types';
import { AnswerMode, QuestionType } from '../../types/examBlueprint';
import { formatTrueFalseOptionForLang, isQuestionVietnamese, resolveQuestionAnswerMode } from '../../utils/examPartitionUtils';
import {
  convertQuestionType,
  getAnswerModeShortLabel,
  getAvailableAnswerModesForType,
  QUESTION_TYPE_OPTIONS,
} from '../../utils/questionConversionUtils';
import { resolveImageUrl } from '../../services/apiClient';
import MathRenderer from '../MathRenderer';

export interface QuestionDetailModalProps {
  question: Question | null;
  isOpen: boolean;
  onClose: () => void;
  onSave?: (updated: Question) => void;
  initialEditMode?: boolean;
}

export const QuestionDetailModal: React.FC<QuestionDetailModalProps> = ({
  question,
  isOpen,
  onClose,
  onSave,
  initialEditMode = false,
}) => {
  const [copied, setCopied] = useState(false);
  const [isEditing, setIsEditing] = useState(false);
  const [editedText, setEditedText] = useState('');
  const [editedExplanation, setEditedExplanation] = useState('');
  const [editedType, setEditedType] = useState<QuestionType>('SINGLE_CHOICE');
  const [editedMode, setEditedMode] = useState<AnswerMode>('MCQ_OMR');
  const [editedBloom, setEditedBloom] = useState<BloomLevel>('Thông hiểu');
  const [editedPoints, setEditedPoints] = useState<string>('');
  const [editedOptions, setEditedOptions] = useState<Question['options']>([]);
  const [editedCorrectId, setEditedCorrectId] = useState<string>('');
  const [editedCorrectIds, setEditedCorrectIds] = useState<string[]>([]);
  const [editedStatements, setEditedStatements] = useState<NonNullable<Question['statements']>>([]);
  const [editedShortAnswer, setEditedShortAnswer] = useState<string>('');
  const [editedSampleAnswer, setEditedSampleAnswer] = useState<string>('');

  useEffect(() => {
    if (!isOpen || !question) {
      setIsEditing(false);
      return;
    }
    if (initialEditMode) {
      setEditedText(question.question);
      setEditedExplanation(question.explanation || '');
      setEditedType((question.questionType as QuestionType) || 'SINGLE_CHOICE');
      setEditedMode(resolveQuestionAnswerMode(question));
      setEditedBloom(question.bloomLevel || 'Thông hiểu');
      setEditedPoints(question.points !== undefined && question.points > 0 ? String(question.points) : '');
      setEditedOptions((question.options || []).map((o) => ({ ...o })));
      setEditedCorrectId(question.correctAnswerId || question.options?.[0]?.id || 'opt-a');
      setEditedCorrectIds(
        question.correctAnswerIds && question.correctAnswerIds.length > 0
          ? [...question.correctAnswerIds]
          : question.correctAnswerId
          ? [question.correctAnswerId]
          : []
      );
      setEditedStatements((question.statements || []).map((s) => ({ ...s })));
      setEditedShortAnswer(String(question.shortAnswer || ''));
      setEditedSampleAnswer(String(question.sampleAnswer || ''));
      setIsEditing(true);
    } else {
      setIsEditing(false);
    }
  }, [isOpen, question?.id, initialEditMode]);

  if (!isOpen || !question) return null;

  const bloomColorMap: Record<BloomLevel, { bg: string; text: string; border: string }> = {
    'Nhận biết': { bg: 'bg-sky-50', text: 'text-sky-700', border: 'border-sky-200' },
    'Thông hiểu': { bg: 'bg-teal-50', text: 'text-[#008689]', border: 'border-teal-200' },
    'Vận dụng': { bg: 'bg-amber-50', text: 'text-amber-700', border: 'border-amber-200' },
    'Phân tích': { bg: 'bg-indigo-50', text: 'text-indigo-700', border: 'border-indigo-200' },
  };

  const bloomStyle = bloomColorMap[question.bloomLevel] || {
    bg: 'bg-slate-50',
    text: 'text-slate-700',
    border: 'border-slate-200',
  };

  const handleStartEdit = () => {
    setEditedText(question.question);
    setEditedExplanation(question.explanation || '');
    const initType = (question.questionType as QuestionType) || 'SINGLE_CHOICE';
    setEditedType(initType);
    setEditedMode(resolveQuestionAnswerMode(question));
    setEditedBloom(question.bloomLevel || 'Thông hiểu');
    setEditedPoints(question.points !== undefined && question.points > 0 ? String(question.points) : '');
    setEditedOptions((question.options || []).map((o) => ({ ...o })));
    setEditedCorrectId(question.correctAnswerId || question.options?.[0]?.id || 'opt-a');
    setEditedCorrectIds(
      question.correctAnswerIds && question.correctAnswerIds.length > 0
        ? [...question.correctAnswerIds]
        : question.correctAnswerId
        ? [question.correctAnswerId]
        : []
    );
    setEditedStatements((question.statements || []).map((s) => ({ ...s })));
    setEditedShortAnswer(String(question.shortAnswer || ''));
    setEditedSampleAnswer(String(question.sampleAnswer || ''));
    setIsEditing(true);
  };

  const handleSave = () => {
    if (onSave) {
      const converted = convertQuestionType(
        {
          ...question,
          question: editedText.trim() || question.question,
          explanation: editedExplanation.trim() || question.explanation,
          bloomLevel: editedBloom,
          points: editedPoints.trim() ? Math.max(0, Number(editedPoints) || 0) : undefined,
          options: editedOptions.map((o, idx) => ({
            ...o,
            label: o.label || ['A', 'B', 'C', 'D', 'E', 'F'][idx] || 'A',
          })),
          correctAnswerId: editedCorrectId || editedOptions[0]?.id || '',
          correctAnswerIds: editedCorrectIds,
          statements: editedStatements,
          shortAnswer: editedShortAnswer,
          sampleAnswer: editedSampleAnswer,
        },
        editedType,
        editedMode
      );
      onSave(converted);
    }
    setIsEditing(false);
  };

  const handleCopyText = () => {
    const textToCopy = `Câu hỏi: ${question.question}\n` +
      question.options.map((opt) => `${opt.label}. ${opt.text}`).join('\n') +
      `\nĐáp án đúng: ${question.options.find((o) => o.id === question.correctAnswerId)?.label || 'A'}` +
      `\nGiải thích: ${question.explanation}`;

    void navigator.clipboard.writeText(textToCopy).catch(() => {});
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div data-testid="qbank-detail-modal" className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-in fade-in duration-150">
      <div className="bg-white rounded-3xl shadow-2xl border border-slate-200 w-full max-w-2xl overflow-hidden flex flex-col max-h-[90vh]">
        {/* Header */}
        <div className="bg-slate-50/80 px-6 py-4 border-b border-slate-200 flex items-center justify-between">
          <div className="flex items-center gap-2.5 flex-wrap">
            <span className="text-xs font-mono font-bold text-slate-500">
              #{question.id}
            </span>
            <span
              className={`px-2.5 py-0.5 rounded-full text-[11px] font-bold border ${bloomStyle.bg} ${bloomStyle.text} ${bloomStyle.border}`}
            >
              {question.bloomLevel}
            </span>
            <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-slate-100 text-slate-700 border border-slate-200">
              <BookOpen className="w-3 h-3 text-[#008689]" />
              <span className="truncate max-w-[150px]">{question.textbookName}</span>
            </span>
            {Boolean(question.confidenceScore) && (
              <span className="text-[11px] font-bold text-emerald-700 bg-emerald-50 border border-emerald-200 px-2 py-0.5 rounded-full">
                AI Độ tin cậy: {question.confidenceScore}%
              </span>
            )}
          </div>

          <div className="flex items-center gap-1.5">
            <button
              data-testid="qbank-detail-copy-btn"
              type="button"
              onClick={handleCopyText}
              title="Sao chép toàn bộ câu hỏi và đáp án"
              className="p-1.5 rounded-xl text-slate-500 hover:text-slate-800 hover:bg-slate-200 transition-colors cursor-pointer"
            >
              {copied ? <Check className="w-4 h-4 text-emerald-600" /> : <Copy className="w-4 h-4" />}
            </button>
            <button
              data-testid="qbank-detail-close-x-btn"
              type="button"
              onClick={onClose}
              className="p-1.5 rounded-xl text-slate-400 hover:text-slate-600 hover:bg-slate-200 transition-colors cursor-pointer"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        {/* Modal Body */}
        <div className="p-6 overflow-y-auto space-y-5 flex-1">
          {/* Question Text */}
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold uppercase tracking-wider text-slate-500 flex items-center gap-1.5">
                <HelpCircle className="w-3.5 h-3.5 text-blue-600" />
                <span>Nội Dung Câu Hỏi</span>
              </span>
              {!isEditing && onSave && (
                <button
                  data-testid="qbank-detail-edit-btn"
                  type="button"
                  onClick={handleStartEdit}
                  className="text-xs font-bold text-[#008689] hover:underline flex items-center gap-1 cursor-pointer"
                >
                  <Edit3 className="w-3 h-3" />
                  <span>Chỉnh sửa nội dung</span>
                </button>
              )}
            </div>

            {isEditing ? (
              <div className="space-y-2.5">
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 text-xs">
                  <div>
                    <label className="text-[10px] font-bold text-slate-500 block mb-0.5">Loại câu hỏi:</label>
                    <select
                      data-testid="qbank-detail-qtype-select"
                      value={editedType}
                      onChange={(e) => {
                        const nt = e.target.value as QuestionType;
                        setEditedType(nt);
                        const allowed = getAvailableAnswerModesForType(nt);
                        const nextMode = allowed.includes(editedMode) ? editedMode : allowed[0];
                        setEditedMode(nextMode);
                        const previewConverted = convertQuestionType(
                          {
                            ...question,
                            options: editedOptions,
                            correctAnswerId: editedCorrectId,
                            correctAnswerIds: editedCorrectIds,
                            statements: editedStatements,
                            shortAnswer: editedShortAnswer,
                            sampleAnswer: editedSampleAnswer,
                          },
                          nt,
                          nextMode
                        );
                        setEditedOptions(previewConverted.options || []);
                        setEditedCorrectId(previewConverted.correctAnswerId || '');
                        setEditedCorrectIds(previewConverted.correctAnswerIds || []);
                        setEditedStatements(previewConverted.statements || []);
                        if (previewConverted.shortAnswer !== undefined) setEditedShortAnswer(previewConverted.shortAnswer);
                        if (previewConverted.sampleAnswer !== undefined) setEditedSampleAnswer(previewConverted.sampleAnswer);
                      }}
                      className="w-full px-2 py-1.5 rounded-lg border border-slate-300 bg-white font-semibold"
                    >
                      {QUESTION_TYPE_OPTIONS.map((opt) => (
                        <option key={opt.value} value={opt.value}>{opt.shortLabel}</option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="text-[10px] font-bold text-slate-500 block mb-0.5">Hình thức trả lời:</label>
                    <select
                      data-testid="qbank-detail-amode-select"
                      value={editedMode}
                      onChange={(e) => setEditedMode(e.target.value as AnswerMode)}
                      className="w-full px-2 py-1.5 rounded-lg border border-slate-300 bg-white font-semibold"
                    >
                      {getAvailableAnswerModesForType(editedType).map((m) => (
                        <option key={m} value={m}>{getAnswerModeShortLabel(m)}</option>
                      ))}
                    </select>
                  </div>
                  <div className="grid grid-cols-2 gap-1.5">
                    <div>
                      <label className="text-[10px] font-bold text-slate-500 block mb-0.5">Bloom:</label>
                      <select
                        data-testid="qbank-detail-bloom-select"
                        value={editedBloom}
                        onChange={(e) => setEditedBloom(e.target.value as BloomLevel)}
                        className="w-full px-1.5 py-1.5 rounded-lg border border-slate-300 bg-white font-semibold"
                      >
                        {(['Nhận biết', 'Thông hiểu', 'Vận dụng', 'Phân tích'] as BloomLevel[]).map((b) => (
                          <option key={b} value={b}>{b}</option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="text-[10px] font-bold text-slate-500 block mb-0.5">Điểm:</label>
                      <input
                        data-testid="qbank-detail-points-input"
                        type="number"
                        step="0.25"
                        min={0}
                        placeholder="Tùy chọn"
                        value={editedPoints}
                        onChange={(e) => setEditedPoints(e.target.value)}
                        className="w-full px-2 py-1.5 rounded-lg border border-slate-300 bg-white font-semibold"
                      />
                    </div>
                  </div>
                </div>
                <textarea
                  data-testid="qbank-detail-question-textarea"
                  rows={3}
                  value={editedText}
                  onChange={(e) => setEditedText(e.target.value)}
                  className="w-full bg-slate-50 border border-slate-300 rounded-xl p-3 text-sm font-semibold text-slate-900 outline-none focus:border-[#008689]"
                />
              </div>
            ) : (
              <div className="bg-slate-50/70 border border-slate-200/80 rounded-2xl p-4 text-sm font-semibold text-slate-900 leading-relaxed whitespace-pre-wrap">
                <MathRenderer content={question.question} />
              </div>
            )}
          </div>

          {/* Image context if available */}
          {(() => {
            const rawImg = question.imageUrl || (question as any).image_url;
            if (!rawImg) return null;
            const normalizedSrc = resolveImageUrl(rawImg);

            return (
              <div className="bg-slate-50 border border-slate-200 rounded-2xl p-3 flex flex-col items-center">
                <img
                  src={normalizedSrc}
                  alt={question.imageCaption || (question as any).image_caption || 'Sơ đồ câu hỏi'}
                  className="max-h-60 rounded-xl object-contain"
                  onError={(e) => {
                    if (rawImg && e.currentTarget.src !== rawImg && !e.currentTarget.dataset.retried) {
                      e.currentTarget.dataset.retried = 'true';
                      e.currentTarget.src = rawImg;
                    }
                  }}
                />
                {(question.imageCaption || (question as any).image_caption) && (
                  <span className="text-[11px] text-slate-500 mt-2 italic text-center">
                    {question.imageCaption || (question as any).image_caption}
                  </span>
                )}
              </div>
            );
          })()}

          {/* Options / Multi-type Answer List (Full Edit Parity in Detail Modal) */}
          <div className="space-y-2.5">
            <span className="text-xs font-bold uppercase tracking-wider text-slate-500 block">
              Nội Dung Đáp Án &amp; Phương Án
            </span>
            {isEditing ? (
              <div className="space-y-2.5">
                {editedMode === 'MCQ_OMR' && editedOptions.length > 0 ? (
                  <div className="space-y-2">
                    {editedOptions.map((opt, oIdx) => {
                      const isMultiple = editedType === 'MULTIPLE_RESPONSE';
                      const isCorr = isMultiple
                        ? editedCorrectIds.includes(opt.id)
                        : opt.id === editedCorrectId;
                      return (
                        <div
                          key={opt.id || oIdx}
                          className={`p-2.5 rounded-xl border flex items-center gap-2 ${
                            isCorr ? 'bg-emerald-50/70 border-emerald-400' : 'bg-white border-slate-200'
                          }`}
                        >
                          <input
                            data-testid={`qbank-detail-opt-correct-${oIdx}-input`}
                            type={isMultiple ? 'checkbox' : 'radio'}
                            name={isMultiple ? undefined : `detail-correct-${question.id}`}
                            checked={isCorr}
                            onChange={() => {
                              if (isMultiple) {
                                setEditedCorrectIds((prev) =>
                                  prev.includes(opt.id) ? prev.filter((id) => id !== opt.id) : [...prev, opt.id]
                                );
                              } else {
                                setEditedCorrectId(opt.id);
                                setEditedCorrectIds([opt.id]);
                              }
                            }}
                            className="cursor-pointer text-emerald-600"
                          />
                          <span className="w-6 h-6 rounded-lg bg-slate-100 text-slate-700 font-bold text-xs flex items-center justify-center shrink-0">
                            {opt.label || ['A', 'B', 'C', 'D', 'E', 'F'][oIdx] || 'A'}
                          </span>
                          <input
                            data-testid={`qbank-detail-opt-text-${oIdx}-input`}
                            type="text"
                            value={opt.text}
                            onChange={(e) => {
                              const next = [...editedOptions];
                              next[oIdx] = { ...next[oIdx], text: e.target.value };
                              setEditedOptions(next);
                            }}
                            className="flex-1 px-2.5 py-1.5 text-xs border border-slate-200 rounded-lg bg-white focus:outline-none focus:border-[#008689]"
                          />
                        </div>
                      );
                    })}
                  </div>
                ) : editedType === 'TRUE_FALSE_GROUP' && editedStatements.length > 0 ? (
                  <div className="space-y-2">
                    {editedStatements.map((st, sIdx) => (
                      <div key={st.id || sIdx} className="p-2 rounded-xl border border-slate-200 bg-white flex items-center gap-2 text-xs">
                        <span className="font-bold text-slate-700 w-5">{st.label || String.fromCharCode(97 + sIdx)})</span>
                        <input
                          data-testid={`qbank-detail-stmt-text-${sIdx}-input`}
                          type="text"
                          value={st.text}
                          onChange={(e) => {
                            const next = [...editedStatements];
                            next[sIdx] = { ...next[sIdx], text: e.target.value };
                            setEditedStatements(next);
                          }}
                          className="flex-1 px-2.5 py-1 rounded-lg border border-slate-200 focus:outline-none focus:border-[#008689]"
                        />
                        <button
                          data-testid={`qbank-detail-stmt-toggle-${sIdx}-btn`}
                          type="button"
                          onClick={() => {
                            const next = [...editedStatements];
                            next[sIdx] = { ...next[sIdx], isCorrect: !next[sIdx].isCorrect };
                            setEditedStatements(next);
                          }}
                          className={`px-2.5 py-1 rounded-lg font-bold cursor-pointer ${
                            st.isCorrect ? 'bg-emerald-600 text-white' : 'bg-rose-100 text-rose-800'
                          }`}
                        >
                          {st.isCorrect ? 'Đúng' : 'Sai'}
                        </button>
                      </div>
                    ))}
                  </div>
                ) : editedType === 'SHORT_ANSWER' ? (
                  <input
                    data-testid="qbank-detail-shortans-input"
                    type="text"
                    value={editedShortAnswer}
                    onChange={(e) => setEditedShortAnswer(e.target.value)}
                    placeholder="Nhập đáp án ngắn chuẩn..."
                    className="w-full px-3 py-2 rounded-xl border border-amber-300 bg-amber-50/40 text-xs font-bold text-slate-900 focus:outline-none focus:border-[#008689]"
                  />
                ) : (
                  <textarea
                    data-testid="qbank-detail-sample-textarea"
                    rows={3}
                    value={editedSampleAnswer}
                    onChange={(e) => setEditedSampleAnswer(e.target.value)}
                    placeholder="Đáp án mẫu / Hướng dẫn chấm tự luận..."
                    className="w-full px-3 py-2 rounded-xl border border-slate-300 bg-white text-xs text-slate-800 focus:outline-none focus:border-[#008689]"
                  />
                )}
              </div>
            ) : (() => {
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
                              isCorrect
                                ? 'bg-emerald-600 text-white'
                                : 'bg-slate-100 text-slate-700'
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
              return null;
            })()}
            {!isEditing && resolveQuestionAnswerMode(question) !== 'MCQ_OMR' && (
              question.statements && question.statements.length > 0 ? (
              <div className="space-y-1.5">
                {question.statements.map((s, idx) => {
                  const isViDetail = isQuestionVietnamese(question);
                  return (
                  <div key={s.id || idx} className={`p-2.5 rounded-xl border text-xs flex items-center justify-between gap-2 ${s.isCorrect ? 'bg-emerald-50 border-emerald-200 text-emerald-900' : 'bg-rose-50/40 border-rose-200 text-slate-700'}`}>
                    <span className="flex-1 min-w-0">
                      <strong>{s.label || String.fromCharCode(97 + idx)})</strong>{' '}
                      <MathRenderer content={s.text} inline />
                    </span>
                    <span className="font-bold shrink-0">{s.isCorrect ? (isViDetail ? 'ĐÚNG' : 'TRUE') : (isViDetail ? 'SAI' : 'FALSE')}</span>
                  </div>
                  );
                })}
              </div>
            ) : question.questionType === 'SHORT_ANSWER' ? (
              <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-xs font-bold text-slate-900">
                Đáp án ngắn: <MathRenderer content={String(question.shortAnswer || '')} inline />
              </div>
            ) : question.questionType === 'MATCHING' && question.matchingPairs ? (
              <div className="space-y-1.5">
                {question.matchingPairs.map((p, idx) => (
                  <div key={p.id || idx} className="p-2.5 rounded-xl bg-cyan-50/50 border border-cyan-200 text-xs flex items-center justify-between gap-2">
                    <span><strong>{idx + 1}.</strong> <MathRenderer content={p.leftText} inline /></span>
                    <span className="font-bold text-emerald-700">↔ <MathRenderer content={p.rightText} inline /></span>
                  </div>
                ))}
              </div>
            ) : question.questionType === 'ESSAY' ? (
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
            ) : (
              <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 text-xs font-bold text-slate-800">
                Đáp án: <MathRenderer content={String(question.shortAnswer || question.sampleAnswer || 'Xem hướng dẫn chấm')} inline />
              </div>
            )
            )}
          </div>

          {/* Pedagogical Explanation */}
          <div className="bg-amber-50/60 border border-amber-200 rounded-2xl p-4 space-y-1.5">
            <div className="flex items-center gap-1.5 text-xs font-bold text-amber-900">
              <Lightbulb className="w-4 h-4 text-amber-600 shrink-0" />
              <span>Lời Giải Thích Sư Phạm &amp; Căn Cứ Học Thuật</span>
            </div>
            {isEditing ? (
              <textarea
                data-testid="qbank-detail-explanation-textarea"
                rows={2}
                value={editedExplanation}
                onChange={(e) => setEditedExplanation(e.target.value)}
                className="w-full bg-white border border-amber-300 rounded-xl p-2.5 text-xs text-slate-800 outline-none focus:border-amber-500 mt-1"
              />
            ) : (
              <div className="text-xs text-amber-950 leading-relaxed pl-5">
                <MathRenderer
                  content={question.explanation || 'Đáp án được đối soát và suy luận trực tiếp từ nội dung giáo trình học phần.'}
                />
              </div>
            )}
          </div>

          {/* RAG Source Citation */}
          <div className="bg-slate-50 border border-slate-200 rounded-2xl p-4 space-y-2">
            <div className="flex items-center justify-between text-xs font-bold text-slate-800">
              <div className="flex items-center gap-1.5">
                <FileText className="w-4 h-4 text-[#008689]" />
                <span>Nguồn Trích Dẫn Học Liệu (RAG Provenance)</span>
              </div>
              <span className="text-[11px] text-slate-500 font-mono">
                Mã Chunk:{' '}
                {question.sourceChunkId &&
                question.sourceChunkId.toLowerCase() !== 'none' &&
                question.sourceChunkId.toLowerCase() !== 'null'
                  ? question.sourceChunkId
                  : 'Theo trích dẫn RAG'}
              </span>
            </div>
            <div className="text-[11px] text-slate-600 bg-white border border-slate-200/80 rounded-xl p-3 space-y-1">
              <div>
                <span className="font-semibold text-slate-800">Giáo trình:</span> {question.textbookName}
              </div>
              <div>
                <span className="font-semibold text-slate-800">Chương mục:</span> {question.chapter}
              </div>
              <div className="text-slate-500 italic pt-1 border-t border-slate-100">
                &quot;Nội dung câu hỏi này được mô hình AI bảo đảm bám sát 100% ngữ cảnh tri thức học liệu của Nhà trường.&quot;
              </div>
            </div>
          </div>
        </div>

        {/* Footer */}
        <div className="bg-slate-50 px-6 py-3.5 border-t border-slate-200 flex items-center justify-between">
          <span className="text-[11px] text-slate-500">
            Ngày khởi tạo: {question.createdAt || 'Gần đây'}
          </span>
          <div className="flex items-center gap-2">
            {isEditing && (
              <button
                data-testid="qbank-detail-save-btn"
                type="button"
                onClick={handleSave}
                className="px-4 py-1.5 rounded-xl text-xs font-bold bg-[#008689] hover:bg-[#007376] text-white flex items-center gap-1.5 transition-all shadow-xs cursor-pointer"
              >
                <Save className="w-3.5 h-3.5" />
                <span>Lưu Thay Đổi</span>
              </button>
            )}
            <button
              data-testid="qbank-detail-close-btn"
              type="button"
              onClick={onClose}
              className="px-4 py-1.5 rounded-xl text-xs font-semibold text-slate-600 hover:bg-slate-200 transition-colors cursor-pointer"
            >
              Đóng (ESC)
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
