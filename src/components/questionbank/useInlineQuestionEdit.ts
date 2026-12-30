import { useState } from 'react';
import { BloomLevel, Question } from '../../types';
import { AnswerMode, ExamStandardMode, QuestionType } from '../../types/examBlueprint';
import { resolveEssayLineConfig, resolveQuestionAnswerMode } from '../../utils/examPartitionUtils';
import { convertQuestionType } from '../../utils/questionConversionUtils';
import { repairLatexControlChars } from '../../utils/vietnameseFontUtils';
import { ExamVariantQuestion } from './types';

interface UseInlineQuestionEditParams {
  examStandard: ExamStandardMode;
  onQuickEditQuestion?: (questionId: string, updatedData: any) => void;
  setBrokenImageIds: React.Dispatch<React.SetStateAction<Record<string, boolean>>>;
}

export function useInlineQuestionEdit({
  examStandard,
  onQuickEditQuestion,
  setBrokenImageIds,
}: UseInlineQuestionEditParams) {
  const [editingQId, setEditingQId] = useState<string | null>(null);
  const [editText, setEditText] = useState('');
  const [editQuestionType, setEditQuestionType] = useState<QuestionType>('SINGLE_CHOICE');
  const [editAnswerMode, setEditAnswerMode] = useState<AnswerMode>('MCQ_OMR');
  const [editSectionTitle, setEditSectionTitle] = useState('');
  const [editPoints, setEditPoints] = useState<string>('');
  const [editOptions, setEditOptions] = useState<Array<{ id: string; label: string; text: string; isCorrect: boolean }>>([]);
  const [editCorrectId, setEditCorrectId] = useState('');
  const [editCorrectIds, setEditCorrectIds] = useState<string[]>([]);
  const [editStatements, setEditStatements] = useState<Array<{ id: string; label: string; text: string; isCorrect: boolean; explanation?: string }>>([]);
  const [editPassageTitle, setEditPassageTitle] = useState('');
  const [editPassageContent, setEditPassageContent] = useState('');
  const [editShortAnswer, setEditShortAnswer] = useState('');
  const [editMatchingPairs, setEditMatchingPairs] = useState<Array<{ id: string; leftText: string; rightText: string }>>([]);
  const [editSampleAnswer, setEditSampleAnswer] = useState('');
  const [editEssayRubric, setEditEssayRubric] = useState<Array<{ step: string; score: number }>>([]);
  const [editExplanation, setEditExplanation] = useState('');
  const [editBloom, setEditBloom] = useState<BloomLevel>('Nhận biết');
  const [editHasImage, setEditHasImage] = useState(false);
  const [editImageUrl, setEditImageUrl] = useState('');
  const [editImageCaption, setEditImageCaption] = useState('');
  const [editAnswerLines, setEditAnswerLines] = useState<number>(3);
  const [editAnswerLineSpacing, setEditAnswerLineSpacing] = useState<'compact' | 'normal' | 'wide'>('normal');
  const [editAnswerLineWidthPct, setEditAnswerLineWidthPct] = useState<number>(100);
  const [activeFocusField, setActiveFocusField] = useState<string>('stem');

  const handleInsertFormula = (latexSnippet: string) => {
    if (activeFocusField === 'explanation') setEditExplanation((p) => (p ? `${p} ${latexSnippet}` : latexSnippet));
    else if (activeFocusField === 'shortAnswer') setEditShortAnswer((p) => (p ? `${p} ${latexSnippet}` : latexSnippet));
    else if (activeFocusField === 'sampleAnswer') setEditSampleAnswer((p) => (p ? `${p} ${latexSnippet}` : latexSnippet));
    else if (activeFocusField.startsWith('opt:')) {
      const idx = Number(activeFocusField.slice(4));
      setEditOptions((prev) => prev.map((o, i) => (i === idx ? { ...o, text: o.text ? `${o.text} ${latexSnippet}` : latexSnippet } : o)));
    } else if (activeFocusField.startsWith('stmt:')) {
      const idx = Number(activeFocusField.slice(5));
      setEditStatements((prev) => prev.map((s, i) => (i === idx ? { ...s, text: s.text ? `${s.text} ${latexSnippet}` : latexSnippet } : s)));
    } else {
      setEditText((p) => (p ? `${p} ${latexSnippet}` : latexSnippet));
    }
  };

  const handleStartEdit = (q: ExamVariantQuestion) => {
    setEditingQId(q.id);
    setActiveFocusField('stem');
    setEditText(repairLatexControlChars(q.question));
    setEditQuestionType((q.questionType as QuestionType) || 'SINGLE_CHOICE');
    setEditAnswerMode(resolveQuestionAnswerMode(q, examStandard));
    setEditSectionTitle(q.sectionTitle || '');
    setEditPoints(q.points !== undefined && q.points > 0 ? String(q.points) : '');
    const labels = ['A', 'B', 'C', 'D'];
    const opts = q.options && q.options.length > 0
      ? q.options.map((o, idx) => ({ ...o, text: repairLatexControlChars(o.text), label: o.label || labels[idx] || String(idx + 1) }))
      : [
          { id: 'opt-a', label: 'A', text: 'Phương án A', isCorrect: true },
          { id: 'opt-b', label: 'B', text: 'Phương án B', isCorrect: false },
          { id: 'opt-c', label: 'C', text: 'Phương án C', isCorrect: false },
          { id: 'opt-d', label: 'D', text: 'Phương án D', isCorrect: false },
        ];
    setEditOptions(opts);
    const corrOpts = opts.filter((o) => o.isCorrect);
    const initialCorrectId = corrOpts[0] ? corrOpts[0].id : (q.correctAnswerId || opts[0]?.id || '');
    setEditCorrectId(initialCorrectId);
    setEditCorrectIds(
      q.correctAnswerIds && q.correctAnswerIds.length > 0
        ? q.correctAnswerIds
        : corrOpts.length > 0 ? corrOpts.map((o) => o.id) : initialCorrectId ? [initialCorrectId] : []
    );
    setEditStatements(
      q.statements && q.statements.length > 0
        ? q.statements.map((s) => ({ ...s }))
        : [
            { id: 'stmt-a', label: 'a', text: 'Nhận định a', isCorrect: true },
            { id: 'stmt-b', label: 'b', text: 'Nhận định b', isCorrect: false },
            { id: 'stmt-c', label: 'c', text: 'Nhận định c', isCorrect: true },
            { id: 'stmt-d', label: 'd', text: 'Nhận định d', isCorrect: false },
          ]
    );
    setEditPassageTitle(q.passageData?.title || '');
    setEditPassageContent(q.passageData?.content || '');
    setEditShortAnswer(q.shortAnswer !== null && q.shortAnswer !== undefined && String(q.shortAnswer).trim().toLowerCase() !== 'null' ? String(q.shortAnswer) : '');
    setEditMatchingPairs((q.matchingPairs || []).map((p) => ({ ...p })));
    setEditSampleAnswer(repairLatexControlChars(q.sampleAnswer || ''));
    setEditEssayRubric(Array.isArray(q.essayRubric) ? q.essayRubric.map((r) => ({ ...r })) : []);
    setEditExplanation(repairLatexControlChars(q.explanation || ''));
    setEditBloom(q.bloomLevel || 'Nhận biết');
    const initialImg = q.imageUrl || (q as any).image_url || '';
    setEditImageUrl(initialImg);
    setEditHasImage(Boolean(q.hasImage || initialImg));
    setEditImageCaption(q.imageCaption || (q as any).image_caption || '');
    const lineCfg = resolveEssayLineConfig(q);
    setEditAnswerLines(lineCfg.lines);
    setEditAnswerLineSpacing(lineCfg.spacing);
    setEditAnswerLineWidthPct(lineCfg.widthPct);
  };

  const handleSwitchInlineTypeOrMode = (q: ExamVariantQuestion, nextType: QuestionType, nextMode?: AnswerMode) => {
    const converted = convertQuestionType({
      ...(q as unknown as Question),
      question: editText, explanation: editExplanation, options: editOptions,
      correctAnswerId: editCorrectId, correctAnswerIds: editCorrectIds, statements: editStatements,
      shortAnswer: editShortAnswer, matchingPairs: editMatchingPairs, sampleAnswer: editSampleAnswer,
      essayRubric: editEssayRubric, answerLines: editAnswerLines, answerLineSpacing: editAnswerLineSpacing,
      answerLineWidthPct: editAnswerLineWidthPct, questionType: editQuestionType, answerMode: editAnswerMode,
    }, nextType, nextMode);
    setEditQuestionType(converted.questionType || nextType);
    setEditAnswerMode(converted.answerMode || resolveQuestionAnswerMode(converted, examStandard));
    if (Array.isArray(converted.options)) {
      const cIds = new Set(converted.correctAnswerIds || (converted.correctAnswerId ? [converted.correctAnswerId] : []));
      setEditOptions(converted.options.map((o) => ({ ...o, isCorrect: cIds.has(o.id) })));
      setEditCorrectId(converted.correctAnswerId || converted.options[0]?.id || '');
      setEditCorrectIds(Array.from(cIds));
    }
    if (Array.isArray(converted.statements) && converted.statements.length > 0) setEditStatements(converted.statements.map((s) => ({ ...s })));
    if (converted.shortAnswer !== undefined) setEditShortAnswer(String(converted.shortAnswer));
    if (Array.isArray(converted.matchingPairs)) setEditMatchingPairs(converted.matchingPairs.map((p) => ({ ...p })));
    if (converted.sampleAnswer !== undefined) setEditSampleAnswer(converted.sampleAnswer);
    if (Array.isArray(converted.essayRubric)) setEditEssayRubric(converted.essayRubric.map((r) => ({ ...r })));
    if (converted.answerLines !== undefined) setEditAnswerLines(converted.answerLines);
    if (converted.answerLineSpacing) setEditAnswerLineSpacing(converted.answerLineSpacing);
    if (converted.answerLineWidthPct) setEditAnswerLineWidthPct(converted.answerLineWidthPct);
  };

  const handleSaveEdit = (q: ExamVariantQuestion) => {
    if (!onQuickEditQuestion) return;
    const isTf = editQuestionType === 'TRUE_FALSE_GROUP' && editStatements.length > 0;
    const isShort = editQuestionType === 'SHORT_ANSWER' || (editQuestionType === 'GROUP_PASSAGE' && editAnswerMode === 'WRITTEN');
    const isMultiple = editAnswerMode === 'MCQ_OMR' && editQuestionType === 'MULTIPLE_RESPONSE';
    const cleanImgUrl = editHasImage && editImageUrl.trim() ? editImageUrl.trim() : '';
    const parsedPts = editPoints.trim() ? Number.parseFloat(editPoints.trim().replace(',', '.')) : NaN;

    const payload: any = {
      question: editText, explanation: editExplanation, bloomLevel: editBloom,
      questionType: editQuestionType, answerMode: editAnswerMode,
      sectionTitle: editSectionTitle.trim() || q.sectionTitle,
      points: Number.isFinite(parsedPts) && parsedPts >= 0 ? Math.round(parsedPts * 100) / 100 : undefined,
      hasImage: Boolean(cleanImgUrl), imageUrl: cleanImgUrl || undefined, image_url: cleanImgUrl || undefined,
      imageCaption: cleanImgUrl ? editImageCaption : undefined, image_caption: cleanImgUrl ? editImageCaption : undefined,
      hasFormula:
        editText.includes('$') || editExplanation.includes('$') || editShortAnswer.includes('$') ||
        editSampleAnswer.includes('$') || editOptions.some((o) => o.text.includes('$')) ||
        editStatements.some((s) => s.text.includes('$')) || editMatchingPairs.some((p) => p.leftText.includes('$') || p.rightText.includes('$')),
      statements: isTf ? editStatements : undefined,
      shortAnswer: isShort ? editShortAnswer.trim() : undefined,
      matchingPairs: editQuestionType === 'MATCHING' ? editMatchingPairs : undefined,
    };
    if (q.passageData) payload.passageData = { ...q.passageData, title: editPassageTitle, content: editPassageContent };
    if (editQuestionType === 'ESSAY') {
      payload.sampleAnswer = editSampleAnswer;
      payload.essayRubric = editEssayRubric.filter((r) => r.step.trim().length > 0);
    } else if (editQuestionType === 'MULTIPLE_RESPONSE' && editAnswerMode === 'WRITTEN') {
      payload.sampleAnswer = editSampleAnswer;
    } else if (editQuestionType === 'SINGLE_CHOICE') {
      payload.sampleAnswer = undefined;
      payload.essayRubric = undefined;
    }
    if (editQuestionType === 'ESSAY' || isShort || (editQuestionType === 'MULTIPLE_RESPONSE' && editAnswerMode === 'WRITTEN')) {
      payload.answerLines = Math.max(0, Math.min(500, editAnswerLines));
      payload.answerLineSpacing = editAnswerLineSpacing;
      payload.answerLineWidthPct = Math.max(30, Math.min(100, editAnswerLineWidthPct));
    }
    if (editAnswerMode === 'MCQ_OMR' && editOptions.length > 0) {
      const labels = ['A', 'B', 'C', 'D', 'E', 'F'];
      payload.options = editOptions.map((o, idx) => ({ id: o.id || `opt-${idx}`, label: labels[idx] || String(idx + 1), text: o.text }));
      if (isMultiple) {
        payload.correctAnswerIds = editCorrectIds.length > 0 ? editCorrectIds : [editOptions[0]?.id || 'opt-a'];
        payload.correctAnswerId = payload.correctAnswerIds[0];
      } else {
        payload.correctAnswerId = editCorrectId || editOptions[0]?.id || 'opt-a';
        payload.correctAnswerIds = [payload.correctAnswerId];
      }
    }
    setBrokenImageIds((prev) => ({ ...prev, [q.id]: false }));
    onQuickEditQuestion(q.id, payload);
    setEditingQId(null);
  };

  return {
    editingQId, setEditingQId, editText, setEditText, editQuestionType, editAnswerMode,
    editSectionTitle, setEditSectionTitle, editPoints, setEditPoints,
    editOptions, setEditOptions, editCorrectId, setEditCorrectId, editCorrectIds, setEditCorrectIds,
    editStatements, setEditStatements, editPassageTitle, setEditPassageTitle, editPassageContent, setEditPassageContent,
    editShortAnswer, setEditShortAnswer, editMatchingPairs, setEditMatchingPairs,
    editSampleAnswer, setEditSampleAnswer, editEssayRubric, setEditEssayRubric,
    editExplanation, setEditExplanation, editBloom, setEditBloom,
    editHasImage, setEditHasImage, editImageUrl, setEditImageUrl, editImageCaption, setEditImageCaption,
    editAnswerLines, setEditAnswerLines, editAnswerLineSpacing, setEditAnswerLineSpacing,
    editAnswerLineWidthPct, setEditAnswerLineWidthPct, setActiveFocusField,
    handleInsertFormula, handleStartEdit, handleSwitchInlineTypeOrMode, handleSaveEdit,
  };
}
