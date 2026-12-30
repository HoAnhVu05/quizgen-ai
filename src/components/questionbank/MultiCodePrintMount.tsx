import React from 'react';
import MathRenderer from '../MathRenderer';
import { ExamStandardMode, PartNumberingMode } from '../../types/examBlueprint';
import { CustomExamPaperConfig } from '../../types/examPaperConfig';
import {
  computeSectionAwareNumbers,
  ExamLanguage,
  formatTrueFalseOptionForLang,
  normalizeSectionHeaderForExam,
  partitionExamQuestions,
  resolveEssayLineConfig,
  resolveQuestionAnswerMode,
} from '../../utils/examPartitionUtils';
import { resolveImageUrl } from '../../services/apiClient';
import { PaperA4Header } from './PaperA4Header';
import { ExamVariantQuestion } from './types';

interface MultiCodePrintMountProps {
  printConfig: {
    codes: string[];
    includeAnswerKey: boolean;
    includeExplanation: boolean;
    variants: Record<string, ExamVariantQuestion[]>;
  };
  activeVariantQuestions: ExamVariantQuestion[];
  examStandard: ExamStandardMode;
  preserveOrder: boolean;
  exportPartScope: 'all' | 'separate_sheets' | 'omr' | 'written';
  effectiveLang: ExamLanguage;
  partNumberingMode: PartNumberingMode;
  universityName: string;
  facultyName: string;
  displayPaperTitle: string;
  subjectName: string;
  examDuration: number;
  isEn: boolean;
  customPaperConfig?: CustomExamPaperConfig;
}

export const MultiCodePrintMount: React.FC<MultiCodePrintMountProps> = ({
  printConfig, activeVariantQuestions, examStandard, preserveOrder, exportPartScope,
  effectiveLang, partNumberingMode, universityName, facultyName, displayPaperTitle,
  subjectName, examDuration, isEn, customPaperConfig,
}) => (
  <div id="quizgen-multi-print-source" className="hidden" aria-hidden="true">
    {printConfig.codes.map((pCode, cIdx) => {
      const rawList = printConfig.variants[pCode] || activeVariantQuestions;
      const part = partitionExamQuestions(rawList, examStandard, preserveOrder);
      const scopedQs =
        exportPartScope === 'omr' ? part.omrQuestions : exportPartScope === 'written' ? part.writtenQuestions : part.orderedQuestions;
      const showMixed = part.hasMixedParts && (exportPartScope === 'all' || exportPartScope === 'separate_sheets') && !preserveOrder;
      const pSectionNums = computeSectionAwareNumbers(scopedQs, {
        examStandard, hasMixedParts: showMixed, examLanguage: effectiveLang, partNumberingMode,
      });

      return (
        <div key={pCode} className={cIdx > 0 ? 'page-break-always space-y-6' : 'space-y-6'}>
          <PaperA4Header
            universityName={universityName} facultyName={facultyName} displayPaperTitle={displayPaperTitle}
            subjectName={subjectName} examDuration={examDuration} examCode={pCode} isEn={isEn}
            customPaperConfig={customPaperConfig}
          />

          <div className="space-y-5 pt-2">
            {scopedQs.map((q, qIdx) => {
              const qMode = resolveQuestionAnswerMode(q, examStandard);
              const isW = qMode === 'WRITTEN';
              const prevQ = qIdx > 0 ? scopedQs[qIdx - 1] : null;
              const prevMode = prevQ ? resolveQuestionAnswerMode(prevQ, examStandard) : null;
              const isP1 = qIdx === 0 && !isW && showMixed;
              const isP2 = isW && (qIdx === 0 || prevMode !== 'WRITTEN') && showMixed;
              const num = exportPartScope === 'written' || partNumberingMode === 'continuous' ? qIdx + 1 : pSectionNums[qIdx] ?? qIdx + 1;
              const secNorm = normalizeSectionHeaderForExam(q.sectionTitle, showMixed, effectiveLang);
              const showSec = Boolean(secNorm) && (!prevQ || normalizeSectionHeaderForExam(prevQ.sectionTitle, showMixed, effectiveLang) !== secNorm || isP1 || isP2);
              const showPas = q.passageData && (!prevQ || prevQ.passageData?.id !== q.passageData.id);
              const essayCfg = resolveEssayLineConfig(q);
              const saCfg = resolveEssayLineConfig({ ...q, answerLines: q.answerLines !== undefined ? q.answerLines : 1 });
              const rowH = (sp: string) => (sp === 'compact' ? 'h-3.5' : sp === 'wide' ? 'h-7' : 'h-5');

              return (
                <React.Fragment key={`${pCode}-${q.id}`}>
                  {isP1 && (
                    <div className="px-3.5 py-2 rounded-lg bg-slate-50 border-2 border-slate-800 text-slate-900 font-extrabold text-xs sm:text-sm uppercase">
                      {customPaperConfig?.part1Title?.trim() || (isEn
                        ? `PART I: OBJECTIVE MULTIPLE CHOICE (${part.hasOmr2025 ? '2025 STANDARD' : 'OMR SHEET A–B–C–D'})`
                        : `PHẦN I: TRẮC NGHIỆM KHÁCH QUAN (${part.hasOmr2025 ? 'CHUẨN BỘ GD&ĐT 2025' : 'TÔ PHIẾU OMR A–B–C–D'})`)}
                    </div>
                  )}
                  {isP2 && (
                    <>
                      {exportPartScope === 'separate_sheets' && qIdx > 0 && (
                        <div className="space-y-4">
                          <div className="text-center text-xs font-bold uppercase text-slate-600 border-t border-slate-300 pt-2">
                            {isEn ? '— END OF PART I —' : '— HẾT PHẦN I (NỘP LẠI TỜ ĐỀ & PHIẾU TRẮC NGHIỆM KHI HẾT GIỜ PHẦN I) —'}
                          </div>
                          <div className="page-break-always pt-1" />
                          <PaperA4Header
                            universityName={universityName} facultyName={facultyName} displayPaperTitle={displayPaperTitle}
                            subjectName={subjectName} examDuration={examDuration} examCode={pCode} isEn={isEn}
                            customPaperConfig={customPaperConfig}
                          />
                        </div>
                      )}
                      <div className="mt-4 px-3.5 py-2 rounded-lg bg-amber-50/90 border-2 border-amber-800 text-amber-950 font-extrabold text-xs sm:text-sm uppercase">
                        {customPaperConfig?.part2Title?.trim() || (isEn ? 'PART II: WRITTEN & CONSTRUCTED RESPONSE' : 'PHẦN II: TỰ LUẬN & LÀM BÀI TRỰC TIẾP TRÊN GIẤY')}
                      </div>
                    </>
                  )}
                  {showSec && secNorm && (
                    <div className="pt-3 pb-1.5 border-b-2 border-slate-800">
                      <h4 className="text-xs sm:text-sm font-extrabold text-slate-900 uppercase">{secNorm}</h4>
                    </div>
                  )}
                  {showPas && q.passageData && (
                    <div className="my-3 p-3.5 rounded-xl border border-slate-300 bg-white text-xs text-slate-800 space-y-2">
                      <div className="font-bold text-slate-900 uppercase">{q.passageData.title || (isEn ? 'Shared Reading Passage' : 'Bài đọc / Tình huống dùng chung')}</div>
                      <div className="leading-relaxed whitespace-pre-wrap"><MathRenderer content={q.passageData.content} /></div>
                      {q.passageData.imageUrl && (
                        <div className="text-center pt-1">
                          <img src={resolveImageUrl(q.passageData.imageUrl)} alt="diagram" className="max-h-48 mx-auto rounded border border-slate-200" />
                        </div>
                      )}
                    </div>
                  )}
                  <div className={`space-y-2 text-sm text-slate-900 exam-question-item ${isW && essayCfg.lines > 4 ? 'exam-question-flow' : ''}`}>
                    <div className="font-semibold leading-relaxed exam-q-stem">
                      <span className="font-extrabold mr-1">{isEn ? `Question ${num}:` : `Câu ${num}:`}</span>
                      {customPaperConfig?.showPoints && q.points !== undefined && Number(q.points) > 0 && (
                        <span className="mr-1.5 text-xs font-bold text-[#006d70]">({q.points} {isEn ? 'pts' : 'điểm'})</span>
                      )}
                      <MathRenderer content={q.question} inline />
                    </div>
                    {q.imageUrl && (
                      <div className="text-center my-1.5">
                        <img src={resolveImageUrl(q.imageUrl)} alt={q.imageCaption || 'figure'} className="max-h-56 mx-auto rounded border border-slate-200" />
                      </div>
                    )}
                    {(!q.questionType || q.questionType === 'TRUE_FALSE_GROUP') && q.statements && q.statements.length > 0 && (
                      <div className="space-y-1.5 pl-2 pt-1">
                        {q.statements.map((st, sIdx) => (
                          <div key={st.id || sIdx} className="text-xs sm:text-sm text-slate-800 flex items-start justify-between gap-2 border-b border-slate-100 pb-1">
                            <div><span className="font-bold">{st.label || String.fromCharCode(97 + sIdx)})</span> <MathRenderer content={st.text} inline /></div>
                            {qMode === 'WRITTEN' && <span className="text-xs font-semibold shrink-0">{isEn ? '[ ] True  [ ] False' : '[ ] Đúng  [ ] Sai'}</span>}
                          </div>
                        ))}
                      </div>
                    )}
                    {q.questionType === 'MATCHING' && qMode !== 'MCQ_OMR' && Array.isArray(q.matchingPairs) && q.matchingPairs.length > 0 && (() => {
                      const rightCol =
                        Array.isArray(q.shuffledMatchingRight) && q.shuffledMatchingRight.length > 0
                          ? q.shuffledMatchingRight
                          : q.matchingPairs.map((p, i) => ({
                              label: String.fromCharCode(65 + i),
                              text: p.rightText,
                            }));
                      return (
                        <div className="pl-2 pt-1 space-y-2 text-xs sm:text-sm text-slate-800">
                          <div className="grid grid-cols-2 gap-4">
                            <div className="space-y-1">
                              <div className="font-bold text-slate-900">{isEn ? 'Column A' : 'Cột A'}</div>
                              {q.matchingPairs.map((pair, pIdx) => (
                                <div key={pair.id || pIdx}>
                                  <span className="font-bold mr-1">{pIdx + 1}.</span>
                                  <MathRenderer content={pair.leftText} inline />
                                </div>
                              ))}
                            </div>
                            <div className="space-y-1">
                              <div className="font-bold text-slate-900">{isEn ? 'Column B' : 'Cột B'}</div>
                              {rightCol.map((item, rIdx) => (
                                <div key={rIdx}>
                                  <span className="font-bold mr-1">{item.label}.</span>
                                  <MathRenderer content={item.text} inline />
                                </div>
                              ))}
                            </div>
                          </div>
                          <div className="text-xs font-semibold text-slate-700 pt-1">
                            {isEn ? 'Match:' : 'Ghép nối:'}{' '}
                            {q.matchingPairs.map((_, i) => `${i + 1}-___`).join('   ')}
                          </div>
                        </div>
                      );
                    })()}
                    {(q.questionType === 'ESSAY' || (q.questionType === 'MULTIPLE_RESPONSE' && qMode === 'WRITTEN')) ? (
                      <div className="pl-2 pt-1 space-y-1.5">
                        {q.questionType === 'MULTIPLE_RESPONSE' && Array.isArray(q.options) && q.options.length > 0 && (
                          <div className="space-y-1 pb-1.5">
                            {q.options.map((opt, oIdx) => (
                              <div key={`${opt.id}-${oIdx}`} className="text-xs sm:text-sm text-slate-800 flex items-start gap-1.5">
                                <span className="font-mono shrink-0">[ ]</span>
                                <span className="font-bold shrink-0">{opt.label}.</span>
                                <span className="flex-1"><MathRenderer content={opt.text} inline /></span>
                              </div>
                            ))}
                          </div>
                        )}
                        {Array.from({ length: essayCfg.lines }).map((_, lIdx) => (
                          <div key={lIdx} style={{ width: `${essayCfg.widthPct}%` }} className={`border-b border-dotted border-slate-400 ${rowH(essayCfg.spacing)}`} />
                        ))}
                      </div>
                    ) : (q.questionType === 'SHORT_ANSWER' || q.questionType === 'GROUP_PASSAGE') && qMode !== 'MCQ_OMR' ? (
                      <div className="pl-2 pt-1 space-y-1.5 text-xs text-slate-700">
                        {qMode === 'OMR_2025' ? (
                          <div>{isEn ? 'Numeric answer (max 4 chars): [___][___][___][___]' : 'Điền kết quả số (tối đa 4 ký tự): [___][___][___][___]'}</div>
                        ) : saCfg.lines <= 1 ? (
                          <div className="flex items-end gap-1.5">
                            <span>{isEn ? 'Answer:' : 'Đáp án / Trả lời:'}</span>
                            <span style={{ width: `${Math.min(saCfg.widthPct, 82)}%` }} className="inline-block border-b border-dotted border-slate-500 h-4" />
                          </div>
                        ) : Array.from({ length: saCfg.lines }).map((_, lIdx) => (
                          <div key={lIdx} style={{ width: `${saCfg.widthPct}%` }} className={`border-b border-dotted border-slate-400 ${rowH(saCfg.spacing)}`} />
                        ))}
                      </div>
                    ) : qMode === 'MCQ_OMR' && q.options ? (
                      <div className="grid grid-cols-2 gap-2 pl-2 pt-1">
                        {q.options.map((opt, oIdx) => (
                          <div key={`${opt.id}-${oIdx}`} className="text-xs sm:text-sm text-slate-800 flex items-start gap-1">
                            <span className="font-bold shrink-0">{opt.label}.</span>
                            <span className="flex-1"><MathRenderer content={formatTrueFalseOptionForLang(opt.text, !isEn)} inline /></span>
                          </div>
                        ))}
                      </div>
                    ) : null}
                  </div>
                </React.Fragment>
              );
            })}
          </div>

          <div className="pt-4 border-t border-slate-200 text-center text-xs font-bold text-slate-500 uppercase exam-footer-note">
            {customPaperConfig?.footerNote?.trim() || (isEn ? '— END OF EXAM (No reference materials permitted) —' : '— HẾT (Sinh viên không được sử dụng tài liệu) —')}
          </div>

          {printConfig.includeAnswerKey && (
            <div className="page-break-always space-y-4 pt-2">
              <h3 className="text-center text-sm font-extrabold uppercase text-slate-900 border-b-2 border-slate-900 pb-2">
                {isEn ? `ANSWER KEY - TEST CODE ${pCode}` : `BẢNG ĐÁP ÁN CHUẨN - MÃ ĐỀ ${pCode}`}
              </h3>
              <div className="grid grid-cols-4 gap-2 text-xs">
                {scopedQs.map((q, qIdx) => {
                  const num = exportPartScope === 'written' || partNumberingMode === 'continuous' ? qIdx + 1 : pSectionNums[qIdx] ?? qIdx + 1;
                  return (
                    <div key={qIdx} className="p-2 border border-slate-300 rounded text-center">
                      <strong>{isEn ? 'Q' : 'Câu '}{num}:</strong> {q.correctLabel || '—'}
                    </div>
                  );
                })}
              </div>
              {printConfig.includeExplanation && (
                <div className="space-y-2 pt-2 text-xs text-slate-800">
                  <h4 className="font-extrabold uppercase border-b border-slate-300 pb-1">
                    {isEn ? 'DETAILED EXPLANATIONS' : 'HƯỚNG DẪN GIẢI CHI TIẾT'}
                  </h4>
                  {scopedQs.map((q, qIdx) => {
                    if (!q.explanation && !q.sampleAnswer) return null;
                    const num = exportPartScope === 'written' || partNumberingMode === 'continuous' ? qIdx + 1 : pSectionNums[qIdx] ?? qIdx + 1;
                    return (
                      <div key={qIdx} className="leading-relaxed">
                        <strong>{isEn ? `Question ${num}` : `Câu ${num}`} ({q.correctLabel}):</strong>{' '}
                        <MathRenderer content={q.sampleAnswer || q.explanation || ''} inline />
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}
        </div>
      );
    })}
  </div>
);
