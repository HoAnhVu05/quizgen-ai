import React from 'react';
import { ExamStandardMode, PartNumberingMode } from '../../types/examBlueprint';
import {
  computeSectionAwareNumbers,
  ExamLanguage,
  normalizeSectionHeaderForExam,
  resolveQuestionAnswerMode,
} from '../../utils/examPartitionUtils';
import { ExamVariantQuestion } from './types';

interface DynamicOmrPreviewProps {
  questions: ExamVariantQuestion[];
  examCode: string;
  examStandard?: ExamStandardMode;
  partNumberingMode?: PartNumberingMode;
  includeOmrSheet?: boolean;
  examLanguage?: ExamLanguage;
}

export const DynamicOmrPreview: React.FC<DynamicOmrPreviewProps> = ({
  questions,
  examCode,
  examStandard = 'UNIVERSITY_ABCD',
  partNumberingMode = 'restart',
  includeOmrSheet = true,
  examLanguage = 'vi',
}) => {
  const isEn = examLanguage === 'en';
  if (questions.length === 0) {
    return (
      <div className="py-8 text-center text-xs text-slate-400">
        Chưa có câu hỏi để hiển thị phiếu OMR
      </div>
    );
  }

  const hasMixed =
    questions.some((q) => resolveQuestionAnswerMode(q, examStandard) !== 'WRITTEN') &&
    questions.some((q) => resolveQuestionAnswerMode(q, examStandard) === 'WRITTEN');
  const sectionNumbers = computeSectionAwareNumbers(questions, {
    examStandard,
    hasMixedParts: hasMixed,
    examLanguage,
    partNumberingMode,
  });

  const indexedQuestions = questions.map((q, idx) => ({
    q,
    origIdx: idx,
    displayNum: sectionNumbers[idx] ?? idx + 1,
    secTitle: normalizeSectionHeaderForExam(q.sectionTitle, hasMixed, examLanguage),
    mode: resolveQuestionAnswerMode(q, examStandard),
  }));
  const scorableItems = indexedQuestions.filter(
    ({ mode }) => mode === 'MCQ_OMR' || mode === 'OMR_2025'
  );
  const writtenItems = indexedQuestions.filter(({ mode }) => mode === 'WRITTEN');

  if (scorableItems.length === 0) {
    return (
      <div className="p-4 rounded-xl bg-amber-50/70 border border-amber-200 text-xs text-amber-900 space-y-1 text-center">
        <div className="font-bold">Đề thi Tự luận / Làm trực tiếp trên giấy ({writtenItems.length} câu)</div>
        <p className="text-[11px] text-amber-800">
          Không sử dụng Phiếu tô OMR — thí sinh điền đáp án hoặc trình bày trực tiếp trên tờ đề / giấy thi.
        </p>
      </div>
    );
  }

  if (!includeOmrSheet) {
    return (
      <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-700 space-y-1 text-center">
        <div className="font-bold">Phiếu OMR đang tắt (Chế độ làm trực tiếp trên đề giấy)</div>
        <p className="text-[11px] text-slate-500">
          Thí sinh khoanh tròn đáp án A, B, C, D và làm bài trực tiếp trên đề thi. Bật công tắc OMR nếu cần in phiếu chấm máy.
        </p>
      </div>
    );
  }

  const hasOmr2025 = scorableItems.some(({ mode }) => mode === 'OMR_2025');

  return (
    <div className="space-y-2.5">
      <div className="flex flex-wrap items-center justify-between gap-1.5 text-[10px] text-slate-500 bg-slate-50 px-2.5 py-1.5 rounded-lg border border-slate-200">
        <span className="font-semibold text-slate-700">
          {hasOmr2025 ? `OMR Bộ GD&ĐT 2025 • Mã ${examCode}` : `OMR Chuẩn A–B–C–D • Mã ${examCode}`}
        </span>
        <span>{scorableItems.length} câu tô OMR</span>
      </div>

      {writtenItems.length > 0 && (
        <div className="p-2 rounded-lg bg-amber-50/80 border border-amber-200 text-[11px] text-amber-900">
          <strong>Phần Tự luận / Làm trên giấy ({writtenItems.length} câu):</strong>{' '}
          {writtenItems
            .map(({ displayNum }) => `Câu ${displayNum}`)
            .join(', ')}{' '}
          làm trực tiếp trên đề / giấy thi — KHÔNG tô vào phiếu OMR.
        </div>
      )}

      <div className="space-y-2 max-h-[360px] overflow-y-auto pr-1">
        {scorableItems.map(({ q, origIdx: i, displayNum, mode }) => {
          const qType = q.questionType || 'SINGLE_CHOICE';
          const isTrueFalseOmr =
            mode !== 'MCQ_OMR' &&
            (qType === 'TRUE_FALSE_GROUP' || (Array.isArray(q.statements) && q.statements.length > 0));
          const isShortAnsOmr = mode === 'OMR_2025' && qType === 'SHORT_ANSWER';

          if (isTrueFalseOmr) {
            const stmts = q.statements && q.statements.length > 0
              ? q.statements
              : [{ label: 'a' }, { label: 'b' }, { label: 'c' }, { label: 'd' }];
            return (
              <div
                key={q.id || i}
                className="p-2.5 rounded-lg bg-emerald-50/40 border border-emerald-200 text-xs space-y-1.5"
              >
                <div className="flex items-center justify-between">
                  <span className="font-bold text-slate-800">{isEn ? `Q${displayNum}.` : `Câu ${displayNum}.`}</span>
                  <span className="text-[10px] font-bold text-emerald-700 bg-emerald-100 px-1.5 py-0.5 rounded">
                    {isEn ? 'True / False (T / F)' : 'Đúng / Sai (Đ / S)'}
                  </span>
                </div>
                <div className="grid grid-cols-2 gap-1.5">
                  {stmts.map((s: any, sIdx: number) => (
                    <div
                      key={s.id || sIdx}
                      className="flex items-center justify-between bg-white px-2 py-1 rounded border border-slate-200"
                    >
                      <span className="font-bold text-slate-700 text-[11px]">
                        {s.label || String.fromCharCode(97 + sIdx)})
                      </span>
                      <div className="flex items-center gap-1">
                        <span className="w-4 h-4 rounded-full border border-emerald-500 text-[9px] font-bold flex items-center justify-center text-emerald-700 bg-white">
                          {isEn ? 'T' : 'Đ'}
                        </span>
                        <span className="w-4 h-4 rounded-full border border-rose-400 text-[9px] font-bold flex items-center justify-center text-rose-700 bg-white">
                          {isEn ? 'F' : 'S'}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            );
          }

          if (isShortAnsOmr) {
            const ansLen =
              q.shortAnswer !== undefined && q.shortAnswer !== null
                ? String(q.shortAnswer).trim().length
                : 0;
            const slotCount = Math.min(6, Math.max(4, ansLen));
            return (
              <div
                key={q.id || i}
                className="p-2.5 rounded-lg bg-amber-50/50 border border-amber-200 text-xs flex items-center justify-between gap-2"
              >
                <div>
                  <span className="font-bold text-slate-800">{isEn ? `Q${displayNum}.` : `Câu ${displayNum}.`}</span>
                  <span className="ml-1.5 text-[10px] font-semibold text-amber-800">
                    {isEn
                      ? `Grid 2025 (${slotCount} chars: - , 0–9)`
                      : `Điền ô 2025 (${slotCount} ký tự: - , 0–9)`}
                  </span>
                </div>
                <div className="flex items-center gap-1 shrink-0">
                  {Array.from({ length: slotCount }, (_, slot) => (
                    <span
                      key={slot}
                      className="w-5 h-5 rounded border border-amber-400 bg-white text-[10px] font-mono text-slate-400 flex items-center justify-center"
                    >
                      _
                    </span>
                  ))}
                </div>
              </div>
            );
          }

          const optLabels =
            q.options && q.options.length > 0
              ? q.options.map((o) => o.label)
              : ['A', 'B', 'C', 'D'];

          return (
            <div
              key={q.id || i}
              className="flex items-center justify-between gap-2 p-2 rounded-lg bg-slate-50 border border-slate-200 text-xs"
            >
              <span className="font-bold text-slate-700 w-10 shrink-0">{isEn ? `${displayNum}.` : `Câu ${displayNum}:`}</span>
              <div className="flex items-center gap-1.5 flex-wrap justify-end">
                {optLabels.slice(0, 6).map((lbl) => (
                  <span
                    key={lbl}
                    className="w-5 h-5 rounded-full border border-slate-400 text-[10px] font-bold flex items-center justify-center text-slate-600 bg-white shrink-0"
                  >
                    {lbl}
                  </span>
                ))}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
