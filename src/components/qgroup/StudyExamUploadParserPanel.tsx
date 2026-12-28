import React, { useState } from 'react';
import { AlertTriangle, Check, CheckCircle2, FileUp, Loader2, Sparkles, Trash2 } from 'lucide-react';
import { apiClient, API_BASE } from '../../services/apiClient';
import {
  ParsedExamImagePoolItem,
  StudyExamMathPreview,
  StudyExamQuestionImagePicker,
} from './StudyExamQuestionImagePicker';

const QUESTION_TYPE_LABELS: Record<string, string> = {
  SINGLE_CHOICE: 'Trắc nghiệm 1 đáp án',
  MULTI_CHOICE: 'Trắc nghiệm nhiều đáp án',
  TRUE_FALSE: 'Đúng / Sai',
  FILL_BLANK: 'Điền khuyết',
  MATCHING: 'Nối cột / Ghép đôi',
  ORDERING: 'Sắp xếp thứ tự',
  ESSAY: 'Tự luận',
};

interface StudyExamUploadParserPanelProps {
  groupId: string;
  questions: any[];
  onParsedChange: (questions: any[], detectedTitle?: string, draftId?: string | null) => void;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const StudyExamUploadParserPanel: React.FC<StudyExamUploadParserPanelProps> = ({
  groupId,
  questions,
  onParsedChange,
  onShowToast,
}) => {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [parsing, setParsing] = useState(false);
  const [typeSummary, setTypeSummary] = useState<Record<string, number>>({});
  const [fileNameLabel, setFileNameLabel] = useState('');
  const [imagePool, setImagePool] = useState<ParsedExamImagePoolItem[]>([]);

  const recomputeSummary = (list: any[]) => {
    const next: Record<string, number> = {};
    list.forEach((q) => {
      const t = String(q.questionType || 'SINGLE_CHOICE');
      next[t] = (next[t] || 0) + 1;
    });
    setTypeSummary(next);
  };

  const handleScanFile = async () => {
    if (!selectedFile) {
      onShowToast?.('warning', 'Chưa chọn tệp', 'Vui lòng chọn file đề thi (.docx, .pdf, .txt hoặc ảnh) trước.');
      return;
    }
    setParsing(true);
    try {
      const formData = new FormData();
      formData.append('group_id', groupId);
      formData.append('file', selectedFile);
      const res = await apiClient.fetch(`${API_BASE}/student/assignments/parse-uploaded-exam`, {
        method: 'POST',
        body: formData,
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(typeof data?.detail === 'string' ? data.detail : `Không thể quét đề thi (HTTP ${res.status}).`);
      }
      const parsedList = Array.isArray(data?.questions) ? data.questions : [];
      setTypeSummary(data?.typeSummary || {});
      setFileNameLabel(data?.fileName || selectedFile.name);
      setImagePool(Array.isArray(data?.imagePool) ? data.imagePool : []);
      onParsedChange(parsedList, data?.detectedTitle || '', data?.draftId || null);
      onShowToast?.(
        'success',
        'Quanta đã quét xong đề thi',
        `Nhận dạng thành công ${parsedList.length} câu hỏi từ "${selectedFile.name}".`
      );
    } catch (err: any) {
      onShowToast?.('error', 'Không thể quét đề thi', err?.message || 'Quanta AI chưa thể đọc tệp đề thi này.');
    } finally {
      setParsing(false);
    }
  };

  const updateQuestion = (idx: number, patch: Record<string, any>) => {
    const updated = questions.map((q, i) => (i === idx ? { ...q, ...patch } : q));
    if ('questionType' in patch) recomputeSummary(updated);
    onParsedChange(updated);
  };

  const handleQuestionTypeChange = (idx: number, nextType: string) => {
    const q = questions[idx];
    if (!q) return;
    const patch: Record<string, any> = { questionType: nextType };
    const hasOpts = Array.isArray(q.options) && q.options.length > 0;
    if ((nextType === 'SINGLE_CHOICE' || nextType === 'MULTI_CHOICE') && !hasOpts) {
      patch.options = [
        { id: 'opt-a', label: 'A', text: 'Đáp án A' },
        { id: 'opt-b', label: 'B', text: 'Đáp án B' },
        { id: 'opt-c', label: 'C', text: 'Đáp án C' },
        { id: 'opt-d', label: 'D', text: 'Đáp án D' },
      ];
      patch.correctAnswerId = 'opt-a';
      patch.correctAnswerIds = ['opt-a'];
      patch.needsAnswerReview = true;
    } else if (nextType === 'TRUE_FALSE' && !hasOpts) {
      patch.options = [
        { id: 'opt-a', label: 'A', text: 'Đúng' },
        { id: 'opt-b', label: 'B', text: 'Sai' },
      ];
      patch.correctAnswerId = 'opt-a';
      patch.correctAnswerIds = ['opt-a'];
      patch.needsAnswerReview = true;
    } else if (nextType === 'MATCHING' && (!Array.isArray(q.matchingPairs) || q.matchingPairs.length === 0)) {
      patch.matchingPairs = [
        { id: 'pair-1', leftText: 'Ý trái 1', rightText: 'Ý phải 1' },
        { id: 'pair-2', leftText: 'Ý trái 2', rightText: 'Ý phải 2' },
      ];
    } else if (nextType === 'ORDERING' && (!Array.isArray(q.orderingItems) || q.orderingItems.length === 0)) {
      patch.orderingItems = ['Bước 1', 'Bước 2', 'Bước 3'];
    }
    updateQuestion(idx, patch);
  };

  const handleToggleOptionCorrect = (qIdx: number, optId: string) => {
    const q = questions[qIdx];
    if (!q) return;
    if (q.questionType === 'MULTI_CHOICE') {
      const currIds: string[] = Array.isArray(q.correctAnswerIds) ? q.correctAnswerIds : [];
      const exists = currIds.includes(optId);
      const nextIds = exists ? currIds.filter((id) => id !== optId) : [...currIds, optId];
      updateQuestion(qIdx, {
        correctAnswerIds: nextIds,
        correctAnswerId: nextIds[0] || '',
        needsAnswerReview: nextIds.length === 0,
      });
    } else {
      updateQuestion(qIdx, {
        correctAnswerId: optId,
        correctAnswerIds: [optId],
        needsAnswerReview: false,
      });
    }
  };

  const handleOptionTextChange = (qIdx: number, optIdx: number, text: string) => {
    const q = questions[qIdx];
    if (!q || !Array.isArray(q.options)) return;
    const nextOpts = q.options.map((o: any, oi: number) => (oi === optIdx ? { ...o, text } : o));
    updateQuestion(qIdx, { options: nextOpts });
  };

  const handleRemoveQuestion = (idx: number) => {
    const updated = questions.filter((_, i) => i !== idx);
    recomputeSummary(updated);
    onParsedChange(updated);
  };

  return (
    <div className="space-y-3 p-2.5 sm:p-4 rounded-xl border border-indigo-200 bg-indigo-50/30">
      <div className="flex flex-col sm:flex-row sm:items-center gap-2">
        <label className="flex-1 flex items-center gap-2.5 px-3 py-2.5 sm:py-2 min-h-[44px] sm:min-h-0 rounded-xl border border-dashed border-indigo-300 bg-white cursor-pointer hover:border-[#008689] transition-colors min-w-0">
          <FileUp className="w-4 h-4 text-indigo-600 shrink-0" />
          <span className="text-xs text-slate-700 font-semibold truncate">
            {selectedFile ? selectedFile.name : 'Chọn file đề (.docx, .pdf, .txt, ảnh)'}
          </span>
          <input
            type="file"
            data-testid="study-history-upload-file-input"
            accept=".docx,.pdf,.txt,.md,.png,.jpg,.jpeg,.webp"
            onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
            className="hidden"
          />
        </label>

        <button
          type="button"
          data-testid="study-history-upload-scan-btn"
          onClick={() => void handleScanFile()}
          disabled={parsing || !selectedFile}
          className="w-full sm:w-auto px-3.5 py-2.5 sm:py-2 min-h-[42px] sm:min-h-0 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-extrabold inline-flex items-center justify-center gap-1.5 shadow-xs cursor-pointer disabled:opacity-50 shrink-0 transition-colors"
        >
          {parsing ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
          <span>{parsing ? 'Quanta đang quét...' : 'Quanta Quét & Nhận dạng'}</span>
        </button>
      </div>

      {questions.length > 0 && (
        <div className="space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
            <div className="flex items-center gap-1.5 text-xs font-extrabold text-emerald-700">
              <CheckCircle2 className="w-4 h-4 shrink-0" />
              <span>
                Đã nhận dạng {questions.length} câu{fileNameLabel ? ` từ "${fileNameLabel}"` : ''} (nhấn vào chữ cái A/B/C/D để chọn đáp án đúng)
              </span>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {Object.entries(typeSummary).map(([qType, cnt]) => (
                <span
                  key={qType}
                  className="px-2 py-0.5 rounded-lg bg-white border border-indigo-200 text-[11px] font-bold text-indigo-800"
                >
                  {QUESTION_TYPE_LABELS[qType] || qType}: {cnt}
                </span>
              ))}
            </div>
          </div>

          <div className="max-h-[52dvh] sm:max-h-[380px] overflow-y-auto overscroll-contain space-y-2.5 pr-0.5 sm:pr-1">
            {questions.map((q, idx) => {
              const qType = String(q.questionType || 'SINGLE_CHOICE');
              const correctIds: string[] =
                qType === 'MULTI_CHOICE'
                  ? Array.isArray(q.correctAnswerIds)
                    ? q.correctAnswerIds
                    : []
                  : q.correctAnswerId
                  ? [q.correctAnswerId]
                  : [];

              return (
                <div
                  key={q.id || idx}
                  className="p-2.5 sm:p-3 rounded-xl bg-white border border-slate-200 text-xs space-y-2 shadow-2xs"
                >
                  <div className="flex items-start sm:items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1.5 sm:gap-2 flex-1 min-w-0">
                      <span className="px-2 py-0.5 rounded-md bg-teal-50 border border-teal-200 text-[11px] font-extrabold text-[#008689] shrink-0">
                        Câu {idx + 1}
                      </span>
                      <select
                        data-testid="study-history-upload-qtype-select"
                        value={qType}
                        onChange={(e) => handleQuestionTypeChange(idx, e.target.value)}
                        className="px-2 py-1.5 sm:py-1 rounded-lg border border-slate-200 bg-slate-50 text-[11px] font-bold text-slate-700 outline-none focus:border-[#008689] max-w-full min-w-0"
                      >
                        {Object.entries(QUESTION_TYPE_LABELS).map(([k, lbl]) => (
                          <option key={k} value={k}>
                            {lbl}
                          </option>
                        ))}
                      </select>
                      {q.needsAnswerReview && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-lg bg-amber-50 border border-amber-200 text-[10px] font-bold text-amber-800">
                          <AlertTriangle className="w-3 h-3" />
                          Chưa rõ đáp án — vui lòng chọn
                        </span>
                      )}
                    </div>

                    <button
                      type="button"
                      data-testid="study-history-upload-remove-q-btn"
                      onClick={() => handleRemoveQuestion(idx)}
                      title="Xóa câu này khỏi đề giao"
                      className="min-w-[32px] min-h-[32px] sm:min-w-0 sm:min-h-0 p-1.5 sm:p-1 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 cursor-pointer shrink-0 flex items-center justify-center"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>

                  <StudyExamMathPreview
                    content={q.question}
                    testId="study-history-upload-qtext-textarea"
                    onChange={(val) => updateQuestion(idx, { question: val })}
                  />

                  <StudyExamQuestionImagePicker
                    imageUrl={q.imageUrl}
                    imagePool={imagePool}
                    onChangeImage={(nextUrl) => updateQuestion(idx, { imageUrl: nextUrl, hasImage: Boolean(nextUrl) })}
                  />

                  {Array.isArray(q.options) && q.options.length > 0 && (
                    <div className="space-y-1.5 pl-0.5">
                      {q.options.map((opt: any, oi: number) => {
                        const isCorrect = correctIds.includes(opt.id);
                        return (
                          <div
                            key={opt.id || oi}
                            className={`flex items-center gap-2 p-1.5 rounded-lg border transition-colors ${
                              isCorrect
                                ? 'bg-emerald-50/90 border-emerald-400'
                                : 'bg-slate-50/60 border-slate-200'
                            }`}
                          >
                            <button
                              type="button"
                              data-testid="study-history-upload-toggle-correct-btn"
                              onClick={() => handleToggleOptionCorrect(idx, opt.id)}
                              title={isCorrect ? 'Đang là đáp án đúng' : 'Bấm để đặt làm đáp án đúng'}
                              className={`min-w-[34px] min-h-[34px] sm:min-w-0 sm:min-h-0 px-2 py-1 rounded-md text-[11px] font-extrabold inline-flex items-center justify-center gap-1 cursor-pointer shrink-0 transition-colors ${
                                isCorrect
                                  ? 'bg-emerald-600 text-white shadow-2xs'
                                  : 'bg-white text-slate-600 border border-slate-300 hover:border-emerald-500 hover:text-emerald-700'
                              }`}
                            >
                              {isCorrect && <Check className="w-3 h-3" />}
                              <span>{opt.label || String.fromCharCode(65 + oi)}</span>
                            </button>
                            <div className="flex-1 min-w-0">
                              <StudyExamMathPreview
                                content={opt.text}
                                compact
                                testId="study-history-upload-option-input"
                                onChange={(val) => handleOptionTextChange(idx, oi, val)}
                                className={isCorrect ? 'border-emerald-300 font-bold text-emerald-950' : ''}
                              />
                            </div>
                            {isCorrect && (
                              <span className="text-[10px] font-extrabold text-emerald-700 px-1.5 shrink-0 hidden sm:inline">
                                Đáp án đúng
                              </span>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  )}

                  {qType === 'FILL_BLANK' && (
                    <div>
                      <label className="block text-[10px] font-bold text-slate-500 mb-1">
                        Đáp án điền khuyết đúng (cách nhau dấu ;)
                      </label>
                      <input
                        type="text"
                        data-testid="study-history-upload-fillblank-input"
                        value={Array.isArray(q.correctAnswers) ? q.correctAnswers.join('; ') : ''}
                        onChange={(e) =>
                          updateQuestion(idx, {
                            correctAnswers: e.target.value
                              .split(';')
                              .map((s) => s.trim())
                              .filter(Boolean),
                            needsAnswerReview: false,
                          })
                        }
                        placeholder="Nhập các đáp án đúng..."
                        className="w-full px-2.5 py-1.5 rounded-lg border border-emerald-300 bg-emerald-50/40 text-xs font-semibold text-emerald-950 outline-none focus:border-emerald-600"
                      />
                    </div>
                  )}

                  {qType === 'ESSAY' && (
                    <div>
                      <label className="block text-[10px] font-bold text-slate-500 mb-1">
                        Đáp án mẫu / Gợi ý chấm Tự luận
                      </label>
                      <textarea
                        data-testid="study-history-upload-sample-textarea"
                        rows={2}
                        value={q.sampleAnswer || ''}
                        onChange={(e) => updateQuestion(idx, { sampleAnswer: e.target.value, needsAnswerReview: false })}
                        placeholder="Nhập đáp án mẫu hoặc ý chính cần chấm..."
                        className="w-full px-2.5 py-1.5 rounded-lg border border-emerald-300 bg-emerald-50/40 text-xs text-slate-800 outline-none focus:border-emerald-600 resize-y"
                      />
                    </div>
                  )}

                  {qType === 'MATCHING' && Array.isArray(q.matchingPairs) && q.matchingPairs.length > 0 && (
                    <div className="space-y-1 bg-slate-50 p-2 rounded-lg border border-slate-200">
                      <div className="text-[10px] font-bold text-slate-500">Các cặp ghép đúng:</div>
                      {q.matchingPairs.map((pair: any, pi: number) => (
                        <div key={pair.id || pi} className="text-[11px] text-slate-700 grid grid-cols-[1fr_auto_1fr] items-start gap-1.5">
                          <span className="font-bold text-indigo-700 break-words">{pi + 1}. {pair.leftText}</span>
                          <span className="text-slate-400">↔</span>
                          <span className="font-semibold text-emerald-700 break-words">{pair.rightText}</span>
                        </div>
                      ))}
                    </div>
                  )}

                  {qType === 'ORDERING' && Array.isArray(q.orderingItems) && q.orderingItems.length > 0 && (
                    <div className="space-y-1 bg-slate-50 p-2 rounded-lg border border-slate-200">
                      <div className="text-[10px] font-bold text-slate-500">Thứ tự đúng:</div>
                      {q.orderingItems.map((stepTxt: string, si: number) => (
                        <div key={si} className="text-[11px] text-emerald-800 font-semibold">
                          {si + 1}. {stepTxt}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
};
