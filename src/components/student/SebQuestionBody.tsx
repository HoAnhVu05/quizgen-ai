import React, { useMemo, useState } from 'react';
import { ArrowDown, ArrowUp, BookOpen, Check, CheckCircle2, GripVertical, Volume2, ZoomIn, X } from 'lucide-react';
import MathRenderer from '../MathRenderer';

export interface SebQuestionItem {
  id: string;
  content: string;
  options: Array<string | { id?: string; label?: string; text?: string }>;
  type?: string;
  questionType?: string;
  difficulty?: string;
  points?: number;
  sectionTitle?: string;
  hasFormula?: boolean;
  hasImage?: boolean;
  imageUrl?: string;
  imageCaption?: string;
  imageWidthPct?: number;
  imageAlign?: 'left' | 'center' | 'right';
  audioUrl?: string;
  passageData?: {
    id?: string;
    title?: string;
    content?: string;
    isCloze?: boolean;
    hasImage?: boolean;
    imageUrl?: string;
    imageCaption?: string;
    audioUrl?: string;
  };
  statements?: Array<{
    id: string;
    label: string;
    text: string;
  }>;
  matchingLeft?: Array<{
    id: string;
    text: string;
  }>;
  matchingRightOptions?: string[];
  orderingItems?: string[];
  blanks?: Array<{
    id: string;
    label: string;
  }>;
}

interface SebQuestionBodyProps {
  question: SebQuestionItem;
  rawAnswer: string;
  onChangeAnswer: (qId: string, nextValue: string) => void;
}

const QUESTION_TYPE_LABELS: Record<string, string> = {
  SINGLE_CHOICE: 'Trắc nghiệm 1 đáp án',
  MULTIPLE_RESPONSE: 'Chọn nhiều đáp án đúng',
  TRUE_FALSE_GROUP: 'Trắc nghiệm Đúng / Sai',
  SHORT_ANSWER: 'Trả lời ngắn',
  FILL_IN_BLANKS: 'Điền nhiều chỗ trống',
  MATCHING: 'Ghép đôi nối ý',
  ORDERING: 'Sắp xếp thứ tự',
  ESSAY: 'Tự luận',
  GROUP_PASSAGE: 'Đọc hiểu theo đoạn văn',
};

export const SebQuestionBody: React.FC<SebQuestionBodyProps> = ({
  question,
  rawAnswer,
  onChangeAnswer,
}) => {
  const [zoomedImageUrl, setZoomedImageUrl] = useState<string | null>(null);
  const [draggedRightOption, setDraggedRightOption] = useState<string | null>(null);
  const [selectedRightOption, setSelectedRightOption] = useState<string | null>(null);

  const qType = useMemo(() => {
    if (Array.isArray(question.matchingLeft) && question.matchingLeft.length > 0) return 'MATCHING';
    if (Array.isArray(question.orderingItems) && question.orderingItems.length > 0) return 'ORDERING';
    if (Array.isArray(question.blanks) && question.blanks.length > 0) return 'FILL_IN_BLANKS';
    if (Array.isArray(question.statements) && question.statements.length > 0) return 'TRUE_FALSE_GROUP';
    const raw = String(question.questionType || question.type || 'SINGLE_CHOICE').trim().toUpperCase();
    if (raw === 'ESSAY' || raw === 'WRITTEN' || raw === 'TU_LUAN') return 'ESSAY';
    if (raw === 'TRUE_FALSE' || raw === 'TRUE_FALSE_GROUP') return 'TRUE_FALSE_GROUP';
    if (raw === 'FILL_IN_BLANK' || raw === 'SHORT_ANSWER') return 'SHORT_ANSWER';
    if (raw === 'READING' || raw === 'GROUP_PASSAGE') {
      return Array.isArray(question.options) && question.options.length > 0 ? 'GROUP_PASSAGE' : 'ESSAY';
    }
    if (raw === 'MULTIPLE_CHOICE' || raw === 'MCQ' || raw === 'SINGLE_CHOICE') {
      return Array.isArray(question.options) && question.options.length > 0 ? 'SINGLE_CHOICE' : 'ESSAY';
    }
    return raw;
  }, [question.questionType, question.type, question.matchingLeft, question.statements, question.options]);

  const parsedJsonObject = useMemo<Record<string, any>>(() => {
    if (!rawAnswer || !rawAnswer.trim().startsWith('{')) return {};
    try {
      const obj = JSON.parse(rawAnswer);
      return obj && typeof obj === 'object' && !Array.isArray(obj) ? obj : {};
    } catch {
      return {};
    }
  }, [rawAnswer]);

  const parsedMultiList = useMemo<string[]>(() => {
    if (!rawAnswer) return [];
    if (rawAnswer.trim().startsWith('[')) {
      try {
        const arr = JSON.parse(rawAnswer);
        return Array.isArray(arr) ? arr.map(String) : [];
      } catch {
        return [];
      }
    }
    return rawAnswer.split(',').map((s) => s.trim()).filter(Boolean);
  }, [rawAnswer]);

  const handleToggleMulti = (optText: string) => {
    const exists = parsedMultiList.includes(optText);
    const next = exists ? parsedMultiList.filter((x) => x !== optText) : [...parsedMultiList, optText];
    onChangeAnswer(question.id, next.length > 0 ? JSON.stringify(next) : '');
  };

  const handleSetTrueFalse = (stmtKey: string, val: boolean) => {
    const next = { ...parsedJsonObject, [stmtKey]: val };
    onChangeAnswer(question.id, JSON.stringify(next));
  };

  const handleSetMatching = (leftId: string, rightVal: string) => {
    const next = { ...parsedJsonObject };
    if (!rightVal) {
      delete next[leftId];
    } else {
      next[leftId] = rightVal;
    }
    onChangeAnswer(question.id, Object.keys(next).length > 0 ? JSON.stringify(next) : '');
  };

  const renderFigure = (url?: string, caption?: string, widthPct?: number) => {
    if (!url) return null;
    return (
      <figure className="my-3 rounded-2xl border border-slate-200 bg-slate-50/70 p-3 flex flex-col items-center gap-2">
        <div
          className="relative group cursor-zoom-in max-w-full flex justify-center"
          style={widthPct ? { width: `${Math.min(100, Math.max(25, widthPct))}%` } : undefined}
          onClick={() => setZoomedImageUrl(url)}
          title="Nhấn để phóng to hình ảnh"
        >
          <img
            src={url}
            alt={caption || 'Hình minh họa câu hỏi'}
            className="max-h-72 w-auto rounded-xl object-contain border border-slate-200 bg-white shadow-2xs"
          />
          <span className="absolute bottom-2 right-2 px-2 py-1 rounded-lg bg-slate-900/75 text-white text-[10px] font-bold inline-flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
            <ZoomIn className="w-3 h-3" />
            <span>Phóng to</span>
          </span>
        </div>
        {caption && (
          <figcaption className="text-[11px] text-slate-500 italic text-center">
            <MathRenderer content={caption} inline />
          </figcaption>
        )}
      </figure>
    );
  };

  return (
    <div className="space-y-5 font-sans antialiased">
      {/* Type + Difficulty metadata row */}
      <div className="flex flex-wrap items-center gap-2">
        <span className="px-2.5 py-1 rounded-lg bg-teal-50 border border-teal-200 text-[#008689] text-[11px] font-bold">
          {QUESTION_TYPE_LABELS[qType] || 'Câu hỏi'}
        </span>
        {question.difficulty && (
          <span className="px-2.5 py-1 rounded-lg bg-slate-100 text-slate-600 text-[11px] font-semibold">
            {question.difficulty}
          </span>
        )}
        {question.sectionTitle && (
          <span className="px-2.5 py-1 rounded-lg bg-indigo-50 text-indigo-700 text-[11px] font-semibold">
            {question.sectionTitle}
          </span>
        )}
      </div>

      {/* Reading Passage (if GROUP_PASSAGE or passageData present) */}
      {question.passageData && (question.passageData.content || question.passageData.imageUrl || question.passageData.audioUrl) && (
        <div className="p-4 rounded-2xl border border-indigo-200/80 bg-indigo-50/35 space-y-2.5">
          <div className="flex items-center justify-between gap-2 text-xs font-extrabold text-indigo-900">
            <span className="inline-flex items-center gap-2">
              <BookOpen className="w-4 h-4 text-indigo-600 shrink-0" />
              <span>{question.passageData.title || (question.passageData.isCloze ? 'Đoạn văn đục lỗ (Cloze Test)' : 'Đoạn văn / Ngữ liệu đọc hiểu')}</span>
            </span>
            {question.passageData.isCloze && (
              <span className="px-2 py-0.5 rounded-full bg-indigo-100 text-indigo-700 text-[10px] font-bold">
                Cloze Test
              </span>
            )}
          </div>
          {question.passageData.audioUrl && (
            <div className="p-2.5 rounded-xl bg-white border border-indigo-200 flex items-center gap-2.5">
              <Volume2 className="w-4 h-4 text-indigo-600 shrink-0" />
              <audio controls src={question.passageData.audioUrl} className="w-full h-8" />
            </div>
          )}
          {question.passageData.content && (
            <div className="text-xs sm:text-sm text-slate-800 leading-relaxed whitespace-pre-wrap max-h-60 overflow-y-auto pr-1">
              <MathRenderer content={question.passageData.content} />
            </div>
          )}
          {renderFigure(question.passageData.imageUrl, question.passageData.imageCaption)}
        </div>
      )}

      {/* Question Audio (Listening) */}
      {question.audioUrl && (
        <div className="p-3 rounded-2xl bg-slate-50 border border-slate-200 flex items-center gap-3">
          <div className="w-8 h-8 rounded-xl bg-[#008689]/10 text-[#008689] flex items-center justify-center shrink-0">
            <Volume2 className="w-4 h-4" />
          </div>
          <div className="flex-1 min-w-0">
            <div className="text-[11px] font-bold text-slate-600 mb-1">File nghe / Audio câu hỏi</div>
            <audio controls src={question.audioUrl} className="w-full h-8" />
          </div>
        </div>
      )}

      {/* Question Stem (hỗ trợ cả code block ```...``` và Toán học KaTeX) */}
      <div className="text-sm sm:text-base font-bold text-slate-900 leading-relaxed whitespace-pre-wrap break-words space-y-2">
        {question.content.includes('```') ? (
          question.content.split(/(```[\s\S]*?```)/g).map((part, pIdx) =>
            part.startsWith('```') && part.endsWith('```') ? (
              <pre
                key={pIdx}
                className="p-3.5 rounded-xl bg-slate-900 text-emerald-300 font-mono text-xs overflow-x-auto leading-relaxed font-normal"
              >
                <code>{part.replace(/^```[a-zA-Z0-9_-]*\n?/, '').replace(/\n?```$/, '')}</code>
              </pre>
            ) : (
              <React.Fragment key={pIdx}>
                <MathRenderer content={part} />
              </React.Fragment>
            )
          )
        ) : (
          <MathRenderer content={question.content} />
        )}
      </div>

      {/* Question Image */}
      {renderFigure(question.imageUrl, question.imageCaption, question.imageWidthPct)}

      {/* Interactive Answer Area by Question Type */}
      {qType === 'TRUE_FALSE_GROUP' && Array.isArray(question.statements) && question.statements.length > 0 ? (
        <div className="space-y-2.5">
          {question.statements.map((stmt, sIdx) => {
            const key = stmt.id || stmt.label || `s-${sIdx}`;
            const currentVal = parsedJsonObject[key];
            return (
              <div
                key={key}
                className="p-3.5 rounded-2xl border border-slate-200 bg-slate-50/60 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
              >
                <div className="flex items-start gap-2.5 text-xs sm:text-sm text-slate-800 flex-1">
                  <span className="w-6 h-6 rounded-lg bg-white border border-slate-300 text-slate-700 font-black text-xs flex items-center justify-center shrink-0">
                    {stmt.label || String.fromCharCode(97 + sIdx)}
                  </span>
                  <span className="leading-relaxed">
                    <MathRenderer content={stmt.text} inline />
                  </span>
                </div>
                <div className="flex items-center gap-1.5 shrink-0 self-end sm:self-center">
                  <button
                    type="button"
                    data-testid="seb-tf-true-btn"
                    onClick={() => handleSetTrueFalse(key, true)}
                    className={`px-3.5 py-1.5 rounded-xl text-xs font-bold border cursor-pointer transition-all ${
                      currentVal === true
                        ? 'bg-emerald-600 border-emerald-600 text-white shadow-2xs'
                        : 'bg-white border-slate-200 text-slate-600 hover:bg-emerald-50'
                    }`}
                  >
                    Đúng
                  </button>
                  <button
                    type="button"
                    data-testid="seb-tf-false-btn"
                    onClick={() => handleSetTrueFalse(key, false)}
                    className={`px-3.5 py-1.5 rounded-xl text-xs font-bold border cursor-pointer transition-all ${
                      currentVal === false
                        ? 'bg-rose-600 border-rose-600 text-white shadow-2xs'
                        : 'bg-white border-slate-200 text-slate-600 hover:bg-rose-50'
                    }`}
                  >
                    Sai
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      ) : qType === 'MATCHING' && Array.isArray(question.matchingLeft) && question.matchingLeft.length > 0 ? (
        <div className="space-y-3">
          <div className="px-3 py-2 rounded-xl bg-teal-50/70 border border-teal-200 text-[11px] font-semibold text-teal-900">
            Kéo thẻ đáp án ở cột phải thả vào ô tương ứng bên trái (hoặc bấm chọn thẻ bên phải rồi bấm vào ô bên trái để ghép).
          </div>
          <div className="grid grid-cols-1 md:grid-cols-12 gap-3 items-start">
            {/* Cột trái: Các vế + Vùng thả */}
            <div className="md:col-span-7 space-y-2.5">
              {question.matchingLeft.map((leftItem, lIdx) => {
                const chosenRight = String(parsedJsonObject[leftItem.id] || '');
                return (
                  <div
                    key={leftItem.id}
                    onDragOver={(e) => e.preventDefault()}
                    onDrop={(e) => {
                      e.preventDefault();
                      const dropped = e.dataTransfer.getData('text/plain') || draggedRightOption;
                      if (dropped) {
                        handleSetMatching(leftItem.id, dropped);
                        setDraggedRightOption(null);
                        setSelectedRightOption(null);
                      }
                    }}
                    className={`p-3 rounded-2xl border transition-all space-y-2 ${
                      chosenRight
                        ? 'border-[#008689] bg-teal-50/40'
                        : selectedRightOption || draggedRightOption
                        ? 'border-dashed border-[#008689] bg-teal-50/20'
                        : 'border-slate-200 bg-slate-50/60'
                    }`}
                  >
                    <div className="flex items-start gap-2 text-xs sm:text-sm text-slate-800 font-semibold">
                      <span className="w-6 h-6 rounded-lg bg-[#008689]/10 text-[#008689] font-black text-xs flex items-center justify-center shrink-0">
                        {lIdx + 1}
                      </span>
                      <span className="leading-relaxed">
                        <MathRenderer content={leftItem.text} inline />
                      </span>
                    </div>

                    {chosenRight ? (
                      <div className="flex items-center justify-between gap-2 px-3 py-2 rounded-xl bg-white border border-[#008689]/40 shadow-2xs text-xs font-bold text-teal-900">
                        <span className="leading-relaxed">
                          <MathRenderer content={chosenRight} inline />
                        </span>
                        <button
                          type="button"
                          data-testid="seb-matching-clear-btn"
                          onClick={() => handleSetMatching(leftItem.id, '')}
                          title="Gỡ ghép đôi"
                          className="w-6 h-6 rounded-lg hover:bg-rose-50 text-slate-400 hover:text-rose-600 inline-flex items-center justify-center shrink-0 cursor-pointer"
                        >
                          <X className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    ) : (
                      <button
                        type="button"
                        data-testid="seb-matching-left-slot-btn"
                        onClick={() => {
                          if (selectedRightOption) {
                            handleSetMatching(leftItem.id, selectedRightOption);
                            setSelectedRightOption(null);
                          }
                        }}
                        className="w-full px-3 py-2 rounded-xl border border-dashed border-slate-300 bg-white/80 text-[11px] font-semibold text-slate-400 hover:border-[#008689] hover:text-[#008689] text-center cursor-pointer transition-colors"
                      >
                        {selectedRightOption
                          ? `Bấm để ghép "${selectedRightOption}" vào mục ${lIdx + 1}`
                          : 'Thả đáp án vào đây'}
                      </button>
                    )}
                  </div>
                );
              })}
            </div>

            {/* Cột phải: Thẻ đáp án kéo-thả */}
            <div className="md:col-span-5 space-y-2 p-3 rounded-2xl border border-slate-200 bg-slate-50/70">
              <div className="text-[11px] font-extrabold text-slate-600 uppercase tracking-wide mb-1">
                Đáp án để kéo ghép ({(question.matchingRightOptions || []).length})
              </div>
              {(question.matchingRightOptions || []).map((rOpt, rIdx) => {
                const isUsed = Object.values(parsedJsonObject).includes(rOpt);
                const isSelected = selectedRightOption === rOpt;
                return (
                  <button
                    key={rIdx}
                    type="button"
                    draggable
                    data-testid="seb-matching-right-chip-btn"
                    onDragStart={(e) => {
                      e.dataTransfer.setData('text/plain', rOpt);
                      setDraggedRightOption(rOpt);
                    }}
                    onDragEnd={() => setDraggedRightOption(null)}
                    onClick={() => setSelectedRightOption((prev) => (prev === rOpt ? null : rOpt))}
                    className={`w-full p-2.5 rounded-xl border text-left text-xs font-bold transition-all flex items-start gap-2 cursor-grab active:cursor-grabbing ${
                      isSelected
                        ? 'border-[#008689] bg-teal-50 text-teal-950 ring-2 ring-[#008689]/30'
                        : isUsed
                        ? 'border-emerald-200 bg-emerald-50/60 text-emerald-800 opacity-75'
                        : 'border-slate-200 bg-white hover:border-[#008689] text-slate-800 shadow-2xs'
                    }`}
                  >
                    <span className="w-5 h-5 rounded-md bg-slate-100 text-slate-600 font-black text-[10px] flex items-center justify-center shrink-0 mt-0.5">
                      {String.fromCharCode(65 + rIdx)}
                    </span>
                    <span className="flex-1 leading-relaxed">
                      <MathRenderer content={rOpt} inline />
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      ) : qType === 'ORDERING' && Array.isArray(question.orderingItems) && question.orderingItems.length > 0 ? (
        (() => {
          const currentOrder =
            parsedMultiList.length === question.orderingItems.length
              ? parsedMultiList
              : question.orderingItems;
          const moveItem = (fromIdx: number, toIdx: number) => {
            if (toIdx < 0 || toIdx >= currentOrder.length) return;
            const next = [...currentOrder];
            const [moved] = next.splice(fromIdx, 1);
            next.splice(toIdx, 0, moved);
            onChangeAnswer(question.id, JSON.stringify(next));
          };
          return (
            <div className="space-y-2.5">
              <div className="px-3 py-2 rounded-xl bg-teal-50/70 border border-teal-200 text-[11px] font-semibold text-teal-900">
                Kéo thả hoặc bấm nút mũi tên ↑ / ↓ để sắp xếp các bước theo đúng thứ tự.
              </div>
              {currentOrder.map((itemText, oIdx) => (
                <div
                  key={`${oIdx}-${itemText}`}
                  draggable
                  onDragStart={(e) => e.dataTransfer.setData('text/plain', String(oIdx))}
                  onDragOver={(e) => e.preventDefault()}
                  onDrop={(e) => {
                    e.preventDefault();
                    const fromIdx = Number(e.dataTransfer.getData('text/plain'));
                    if (Number.isInteger(fromIdx) && fromIdx !== oIdx) {
                      moveItem(fromIdx, oIdx);
                    }
                  }}
                  className="p-3 rounded-2xl border border-slate-200 bg-white hover:border-[#008689] flex items-center justify-between gap-3 cursor-grab active:cursor-grabbing shadow-2xs"
                >
                  <div className="flex items-center gap-2.5 min-w-0 flex-1">
                    <GripVertical className="w-4 h-4 text-slate-400 shrink-0" />
                    <span className="w-6 h-6 rounded-lg bg-[#008689]/10 text-[#008689] font-black text-xs flex items-center justify-center shrink-0">
                      {oIdx + 1}
                    </span>
                    <span className="text-xs sm:text-sm font-semibold text-slate-800 leading-relaxed">
                      <MathRenderer content={itemText} inline />
                    </span>
                  </div>
                  <div className="flex items-center gap-1 shrink-0">
                    <button
                      type="button"
                      data-testid="seb-ordering-up-btn"
                      disabled={oIdx === 0}
                      onClick={() => moveItem(oIdx, oIdx - 1)}
                      title="Di chuyển lên"
                      className="w-7 h-7 rounded-lg border border-slate-200 bg-slate-50 hover:bg-teal-50 text-slate-600 hover:text-[#008689] inline-flex items-center justify-center disabled:opacity-35 cursor-pointer"
                    >
                      <ArrowUp className="w-3.5 h-3.5" />
                    </button>
                    <button
                      type="button"
                      data-testid="seb-ordering-down-btn"
                      disabled={oIdx === currentOrder.length - 1}
                      onClick={() => moveItem(oIdx, oIdx + 1)}
                      title="Di chuyển xuống"
                      className="w-7 h-7 rounded-lg border border-slate-200 bg-slate-50 hover:bg-teal-50 text-slate-600 hover:text-[#008689] inline-flex items-center justify-center disabled:opacity-35 cursor-pointer"
                    >
                      <ArrowDown className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          );
        })()
      ) : qType === 'FILL_IN_BLANKS' && Array.isArray(question.blanks) && question.blanks.length > 0 ? (
        <div className="space-y-2.5 p-4 rounded-2xl border border-slate-200 bg-slate-50/70">
          <div className="text-xs font-bold text-slate-700">Điền đáp án vào từng chỗ trống tương ứng:</div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {question.blanks.map((b, bIdx) => {
              const bid = b.id || `b-${bIdx}`;
              const val = String(parsedJsonObject[bid] || '');
              return (
                <div key={bid} className="space-y-1">
                  <label className="block text-[11px] font-bold text-slate-600">
                    {b.label || `Chỗ trống (${bIdx + 1})`}
                  </label>
                  <input
                    type="text"
                    data-testid="seb-blank-input"
                    value={val}
                    onChange={(e) => {
                      const next = { ...parsedJsonObject, [bid]: e.target.value };
                      onChangeAnswer(question.id, JSON.stringify(next));
                    }}
                    placeholder={`Nhập từ / số cho chỗ trống ${bIdx + 1}...`}
                    className="w-full px-3 py-2 rounded-xl border border-slate-300 bg-white text-xs sm:text-sm font-bold text-slate-900 outline-none focus:border-[#008689]"
                  />
                </div>
              );
            })}
          </div>
        </div>
      ) : qType === 'SHORT_ANSWER' ? (
        <div className="p-4 rounded-2xl border border-slate-200 bg-slate-50/70 space-y-2">
          <label className="block text-xs font-bold text-slate-600">
            Nhập đáp án trả lời ngắn (hỗ trợ số thập phân dấu phẩy hoặc chấm, ví dụ: 3.5 hoặc 3,5):
          </label>
          <input
            type="text"
            data-testid="seb-short-answer-input"
            value={rawAnswer}
            onChange={(e) => onChangeAnswer(question.id, e.target.value)}
            placeholder="Nhập kết quả của bạn..."
            className="w-full px-4 py-3 rounded-xl border border-slate-300 bg-white text-sm font-bold text-slate-900 outline-none focus:border-[#008689] focus:ring-2 focus:ring-[#008689]/15"
          />
        </div>
      ) : qType === 'ESSAY' ? (
        <div className="p-4 rounded-2xl border border-slate-200 bg-slate-50/70 space-y-2">
          <div className="flex items-center justify-between text-xs text-slate-600">
            <span className="font-bold">Bài làm tự luận (tự động lưu liên tục):</span>
            <span className="font-mono text-[11px] text-slate-400">{rawAnswer.length} ký tự</span>
          </div>
          <textarea
            data-testid="seb-essay-textarea"
            rows={6}
            value={rawAnswer}
            onChange={(e) => onChangeAnswer(question.id, e.target.value)}
            placeholder="Trình bày lời giải chi tiết hoặc lập luận của bạn tại đây..."
            className="w-full px-4 py-3 rounded-xl border border-slate-300 bg-white text-xs sm:text-sm text-slate-900 leading-relaxed outline-none focus:border-[#008689] focus:ring-2 focus:ring-[#008689]/15 resize-y"
          />
        </div>
      ) : qType === 'MULTIPLE_RESPONSE' ? (
        <div className="space-y-3">
          {(question.options || []).map((opt, oIdx) => {
            const optText =
              typeof opt === 'string' ? opt : String(opt?.text ?? opt?.label ?? opt?.id ?? '');
            const optLabel =
              typeof opt === 'object' && opt?.label ? String(opt.label) : String.fromCharCode(65 + oIdx);
            const checked = parsedMultiList.includes(optText);
            return (
              <button
                key={oIdx}
                type="button"
                data-testid="seb-multi-option-btn"
                onClick={() => handleToggleMulti(optText)}
                className={`w-full p-4 rounded-2xl border text-left text-xs sm:text-sm transition-all cursor-pointer flex items-center gap-3.5 ${
                  checked
                    ? 'border-[#008689] bg-teal-50/90 font-bold text-teal-950 shadow-sm ring-1 ring-[#008689]/30'
                    : 'border-slate-200 bg-slate-50/60 hover:bg-white hover:border-slate-300 hover:shadow-2xs text-slate-800'
                }`}
              >
                <span
                  className={`w-6 h-6 rounded-lg border flex items-center justify-center shrink-0 transition-colors ${
                    checked
                      ? 'bg-[#008689] border-[#008689] text-white'
                      : 'bg-white border-slate-300 text-transparent'
                  }`}
                >
                  <Check className="w-3.5 h-3.5" />
                </span>
                <span className="font-black text-xs text-slate-500 shrink-0">{optLabel}.</span>
                <span className="flex-1 leading-relaxed">
                  <MathRenderer content={optText} inline />
                </span>
              </button>
            );
          })}
        </div>
      ) : (
        <div className="space-y-3">
          {(question.options || []).map((opt, oIdx) => {
            const optText =
              typeof opt === 'string' ? opt : String(opt?.text ?? opt?.label ?? opt?.id ?? '');
            const optLabel =
              typeof opt === 'object' && opt?.label ? String(opt.label) : String.fromCharCode(65 + oIdx);
            const chosen = rawAnswer === optText;
            return (
              <button
                key={oIdx}
                type="button"
                data-testid="seb-option-btn"
                onClick={() => onChangeAnswer(question.id, optText)}
                className={`w-full p-4 rounded-2xl border text-left text-xs sm:text-sm transition-all cursor-pointer flex items-center gap-3.5 ${
                  chosen
                    ? 'border-[#008689] bg-teal-50/90 font-bold text-teal-950 shadow-sm ring-1 ring-[#008689]/30'
                    : 'border-slate-200 bg-slate-50/60 hover:bg-white hover:border-slate-300 hover:shadow-2xs text-slate-800'
                }`}
              >
                <span
                  className={`w-7 h-7 rounded-xl border text-xs font-black flex items-center justify-center shrink-0 transition-colors ${
                    chosen
                      ? 'bg-[#008689] border-[#008689] text-white'
                      : 'bg-white border-slate-300 text-slate-600'
                  }`}
                >
                  {optLabel}
                </span>
                <span className="flex-1 leading-relaxed">
                  <MathRenderer content={optText} inline />
                </span>
                {chosen && <CheckCircle2 className="w-4 h-4 text-[#008689] shrink-0" />}
              </button>
            );
          })}
        </div>
      )}

      {/* Lightbox phóng to ảnh ngay bên trong phòng thi SEB */}
      {zoomedImageUrl && (
        <div
          onClick={() => setZoomedImageUrl(null)}
          className="fixed inset-0 z-[310] bg-slate-950/85 backdrop-blur-sm flex items-center justify-center p-4"
        >
          <button
            type="button"
            data-testid="seb-image-zoom-close-btn"
            onClick={() => setZoomedImageUrl(null)}
            title="Đóng xem ảnh phóng to"
            className="absolute top-4 right-4 w-10 h-10 rounded-xl bg-white/15 hover:bg-white/25 text-white inline-flex items-center justify-center cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
          <img
            src={zoomedImageUrl}
            alt="Ảnh phóng to"
            onClick={(e) => e.stopPropagation()}
            className="max-w-full max-h-[90vh] rounded-2xl object-contain bg-white shadow-2xl"
          />
        </div>
      )}
    </div>
  );
};
