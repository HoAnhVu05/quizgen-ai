import { useEffect, useState } from 'react';
import { BloomLevel, Question } from '../../types';
import { AnswerMode, QuestionType } from '../../types/examBlueprint';
import { resolveQuestionAnswerMode } from '../../utils/examPartitionUtils';
import { convertQuestionType } from '../../utils/questionConversionUtils';
import { normalizeQuestionPatch } from '../../utils/questionPatchNormalizer';

interface UseReviewEditBufferParams {
  activeQuestion: Question | undefined;
  onUpdateQuestion: (updated: Question) => void;
  onSelectQuestion?: (question: Question) => void;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
}

export function useReviewEditBuffer({
  activeQuestion,
  onUpdateQuestion,
  onSelectQuestion,
  onShowToast,
}: UseReviewEditBufferParams) {
  const [isEditing, setIsEditing] = useState(false);
  const [editStem, setEditStem] = useState('');
  const [editOptions, setEditOptions] = useState<Question['options']>([]);
  const [editCorrectId, setEditCorrectId] = useState('');
  const [editExplanation, setEditExplanation] = useState('');
  const [editBloom, setEditBloom] = useState<BloomLevel>('Thông hiểu');
  const [editHasImage, setEditHasImage] = useState(false);
  const [editImageUrl, setEditImageUrl] = useState('');
  const [editImageCaption, setEditImageCaption] = useState('');
  const [editStatements, setEditStatements] = useState<NonNullable<Question['statements']>>([]);
  const [editShortAnswer, setEditShortAnswer] = useState('');
  const [editCorrectIds, setEditCorrectIds] = useState<string[]>([]);
  const [editPassageTitle, setEditPassageTitle] = useState('');
  const [editPassageContent, setEditPassageContent] = useState('');
  const [editMatchingPairs, setEditMatchingPairs] = useState<NonNullable<Question['matchingPairs']>>([]);
  const [editSampleAnswer, setEditSampleAnswer] = useState('');
  const [editEssayRubric, setEditEssayRubric] = useState<NonNullable<Question['essayRubric']>>([]);
  const [editQuestionType, setEditQuestionType] = useState<QuestionType>('SINGLE_CHOICE');
  const [editAnswerMode, setEditAnswerMode] = useState<AnswerMode>('MCQ_OMR');
  const [editSectionTitle, setEditSectionTitle] = useState('');
  const [editPoints, setEditPoints] = useState('');
  const [activeFocusedField, setActiveFocusedField] = useState<'stem' | 'explanation' | string>('stem');

  useEffect(() => {
    if (!activeQuestion) return;
    let stem = activeQuestion.question;
    let opts = activeQuestion.options.map((o) => ({ ...o }));
    let correctId = activeQuestion.correctAnswerId;
    let expl = activeQuestion.explanation;
    let bloom = activeQuestion.bloomLevel;
    let hasImg = !!activeQuestion.hasImage;
    let imgUrl = activeQuestion.imageUrl || '';
    let imgCap = activeQuestion.imageCaption || '';
    let qType: QuestionType = (activeQuestion.questionType as QuestionType) || 'SINGLE_CHOICE';
    let aMode: AnswerMode = resolveQuestionAnswerMode(activeQuestion);
    let secTitle = activeQuestion.sectionTitle || '';
    let ptsStr = activeQuestion.points !== undefined && Number(activeQuestion.points) > 0 ? String(activeQuestion.points) : '';
    let statements = (activeQuestion.statements || []).map((s) => ({ ...s }));
    let shortAns = activeQuestion.shortAnswer !== undefined ? String(activeQuestion.shortAnswer) : '';
    let correctIds =
      activeQuestion.correctAnswerIds && activeQuestion.correctAnswerIds.length > 0
        ? [...activeQuestion.correctAnswerIds]
        : activeQuestion.correctAnswerId ? [activeQuestion.correctAnswerId] : [];
    let passageTitle = activeQuestion.passageData?.title || '';
    let passageContent = activeQuestion.passageData?.content || '';
    let matchingPairs = (activeQuestion.matchingPairs || []).map((p) => ({ ...p }));
    let sampleAns = activeQuestion.sampleAnswer || '';
    let essayRubric = (activeQuestion.essayRubric || []).map((r) => ({ ...r }));
    let restoredDraft = false;

    try {
      const savedDraftStr = localStorage.getItem(`quizgen_draft_q_${activeQuestion.id}`);
      if (savedDraftStr) {
        const draft = JSON.parse(savedDraftStr);
        const hasChanges = Boolean(
          draft &&
            ((draft.stem !== undefined && draft.stem !== activeQuestion.question) ||
              (Array.isArray(draft.options) && JSON.stringify(draft.options) !== JSON.stringify(activeQuestion.options)) ||
              (draft.correctId !== undefined && draft.correctId !== activeQuestion.correctAnswerId) ||
              (draft.explanation !== undefined && draft.explanation !== activeQuestion.explanation) ||
              (draft.bloom !== undefined && draft.bloom !== activeQuestion.bloomLevel) ||
              (draft.hasImage !== undefined && Boolean(draft.hasImage) !== hasImg) ||
              (draft.imageUrl !== undefined && String(draft.imageUrl || '') !== imgUrl) ||
              (draft.imageCaption !== undefined && String(draft.imageCaption || '') !== imgCap) ||
              (draft.shortAnswer !== undefined && draft.shortAnswer !== (activeQuestion.shortAnswer !== undefined ? String(activeQuestion.shortAnswer) : '')) ||
              (draft.sampleAnswer !== undefined && draft.sampleAnswer !== (activeQuestion.sampleAnswer || '')) ||
              (Array.isArray(draft.statements) && JSON.stringify(draft.statements) !== JSON.stringify(activeQuestion.statements || [])) ||
              (Array.isArray(draft.matchingPairs) && JSON.stringify(draft.matchingPairs) !== JSON.stringify(activeQuestion.matchingPairs || [])) ||
              (Array.isArray(draft.essayRubric) && JSON.stringify(draft.essayRubric) !== JSON.stringify(activeQuestion.essayRubric || [])) ||
              (Array.isArray(draft.correctIds) && JSON.stringify(draft.correctIds) !== JSON.stringify(correctIds)) ||
              (draft.questionType && draft.questionType !== qType) ||
              (draft.answerMode && draft.answerMode !== aMode) ||
              (draft.sectionTitle !== undefined && draft.sectionTitle !== secTitle) ||
              (draft.points !== undefined && String(draft.points) !== ptsStr) ||
              (draft.passageTitle !== undefined && draft.passageTitle !== passageTitle) ||
              (draft.passageContent !== undefined && draft.passageContent !== passageContent))
        );
        if (hasChanges) {
          if (draft.stem !== undefined) stem = draft.stem;
          if (Array.isArray(draft.options)) opts = draft.options;
          if (draft.correctId !== undefined) correctId = draft.correctId;
          if (draft.explanation !== undefined) expl = draft.explanation;
          if (draft.bloom) bloom = draft.bloom;
          if (draft.hasImage !== undefined) hasImg = draft.hasImage;
          if (draft.imageUrl !== undefined) imgUrl = draft.imageUrl;
          if (draft.imageCaption !== undefined) imgCap = draft.imageCaption;
          if (draft.questionType) qType = draft.questionType as QuestionType;
          if (draft.answerMode) aMode = draft.answerMode as AnswerMode;
          if (draft.sectionTitle !== undefined) secTitle = draft.sectionTitle;
          if (draft.points !== undefined) ptsStr = String(draft.points);
          if (Array.isArray(draft.statements)) statements = draft.statements;
          if (draft.shortAnswer !== undefined) shortAns = String(draft.shortAnswer);
          if (Array.isArray(draft.correctIds)) correctIds = draft.correctIds;
          if (draft.passageTitle !== undefined) passageTitle = draft.passageTitle;
          if (draft.passageContent !== undefined) passageContent = draft.passageContent;
          if (Array.isArray(draft.matchingPairs)) matchingPairs = draft.matchingPairs;
          if (draft.sampleAnswer !== undefined) sampleAns = draft.sampleAnswer;
          if (Array.isArray(draft.essayRubric)) essayRubric = draft.essayRubric;
          restoredDraft = true;
        }
      }
    } catch (err) {
      console.warn('Không đọc được bản nháp câu hỏi:', err);
    }

    setEditStem(stem); setEditOptions(opts); setEditCorrectId(correctId); setEditExplanation(expl);
    setEditBloom(bloom); setEditHasImage(hasImg); setEditImageUrl(imgUrl); setEditImageCaption(imgCap);
    setEditStatements(statements); setEditShortAnswer(shortAns); setEditCorrectIds(correctIds);
    setEditPassageTitle(passageTitle); setEditPassageContent(passageContent);
    setEditMatchingPairs(matchingPairs); setEditSampleAnswer(sampleAns); setEditEssayRubric(essayRubric);
    setEditQuestionType(qType); setEditAnswerMode(aMode); setEditSectionTitle(secTitle); setEditPoints(ptsStr);
    setIsEditing(restoredDraft);
    if (restoredDraft) {
      onShowToast('info', 'Khôi phục bản nháp tự động', 'Đã tự động khôi phục nội dung câu hỏi đang chỉnh sửa dở dang.');
    }
    onSelectQuestion?.(activeQuestion);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeQuestion?.id, onSelectQuestion]);

  useEffect(() => {
    if (!isEditing || !activeQuestion?.id) return;
    const timer = setTimeout(() => {
      try {
        localStorage.setItem(`quizgen_draft_q_${activeQuestion.id}`, JSON.stringify({
          stem: editStem, options: editOptions, correctId: editCorrectId, correctIds: editCorrectIds,
          explanation: editExplanation, bloom: editBloom, hasImage: editHasImage, imageUrl: editImageUrl,
          imageCaption: editImageCaption, questionType: editQuestionType, answerMode: editAnswerMode,
          sectionTitle: editSectionTitle, points: editPoints, statements: editStatements,
          shortAnswer: editShortAnswer, matchingPairs: editMatchingPairs, sampleAnswer: editSampleAnswer,
          essayRubric: editEssayRubric, passageTitle: editPassageTitle, passageContent: editPassageContent,
          updatedAt: Date.now(),
        }));
      } catch (err) {
        console.warn('Không lưu được bản nháp câu hỏi:', err);
      }
    }, 500);
    return () => clearTimeout(timer);
  }, [
    isEditing, activeQuestion?.id, editStem, editOptions, editCorrectId, editCorrectIds, editExplanation,
    editBloom, editHasImage, editImageUrl, editImageCaption, editQuestionType, editAnswerMode,
    editSectionTitle, editPoints, editStatements, editShortAnswer, editMatchingPairs, editSampleAnswer,
    editEssayRubric, editPassageTitle, editPassageContent,
  ]);

  const handleInsertFormula = (snippet: string) => {
    if (activeFocusedField === 'stem') setEditStem((p) => (p ? `${p} ${snippet}` : snippet));
    else if (activeFocusedField === 'explanation') setEditExplanation((p) => (p ? `${p} ${snippet}` : snippet));
    else setEditOptions((p) => p.map((o) => (o.id === activeFocusedField ? { ...o, text: o.text ? `${o.text} ${snippet}` : snippet } : o)));
  };

  const handleSwitchReviewTypeOrMode = (nextType: QuestionType, nextMode?: AnswerMode) => {
    if (!activeQuestion) return;
    const converted = convertQuestionType({
      ...activeQuestion, question: editStem, explanation: editExplanation, options: editOptions,
      correctAnswerId: editCorrectId, correctAnswerIds: editCorrectIds, statements: editStatements,
      shortAnswer: editShortAnswer, matchingPairs: editMatchingPairs, sampleAnswer: editSampleAnswer,
      essayRubric: editEssayRubric, questionType: editQuestionType, answerMode: editAnswerMode,
    }, nextType, nextMode);
    setEditQuestionType(converted.questionType || nextType);
    setEditAnswerMode(converted.answerMode || resolveQuestionAnswerMode(converted));
    if (Array.isArray(converted.options)) {
      setEditOptions(converted.options);
      setEditCorrectId(converted.correctAnswerId || converted.options[0]?.id || '');
      setEditCorrectIds(converted.correctAnswerIds || (converted.correctAnswerId ? [converted.correctAnswerId] : []));
    }
    if (Array.isArray(converted.statements)) setEditStatements(converted.statements);
    if (converted.shortAnswer !== undefined) setEditShortAnswer(String(converted.shortAnswer));
    if (Array.isArray(converted.matchingPairs)) setEditMatchingPairs(converted.matchingPairs);
    if (converted.sampleAnswer !== undefined) setEditSampleAnswer(converted.sampleAnswer);
    if (Array.isArray(converted.essayRubric)) setEditEssayRubric(converted.essayRubric);
  };

  const handleSaveEdit = () => {
    if (!activeQuestion) return;
    if (!editStem.trim()) {
      onShowToast('warning', 'Nội dung câu hỏi trống', 'Vui lòng nhập nội dung câu hỏi trước khi lưu.');
      return;
    }
    const qType = editQuestionType || activeQuestion.questionType || 'SINGLE_CHOICE';
    const keepsSampleAnswer = qType === 'ESSAY' || (qType === 'MULTIPLE_RESPONSE' && editAnswerMode === 'WRITTEN');
    const keepsShortAnswer = qType === 'SHORT_ANSWER' || (qType === 'GROUP_PASSAGE' && editAnswerMode === 'WRITTEN');
    const hasMathToken = (s?: string) => Boolean(s && (s.includes('$') || s.includes('\\')));
    const hasFormula =
      hasMathToken(editStem) ||
      hasMathToken(editExplanation) ||
      editOptions.some((o) => hasMathToken(o.text)) ||
      editStatements.some((s) => hasMathToken(s.text)) ||
      hasMathToken(editShortAnswer) ||
      hasMathToken(editSampleAnswer) ||
      editMatchingPairs.some((p) => hasMathToken(p.leftText) || hasMathToken(p.rightText)) ||
      hasMathToken(editPassageContent) ||
      Boolean(activeQuestion.hasFormula);
    const parsedPts = editPoints.trim() ? Number.parseFloat(editPoints.trim().replace(',', '.')) : NaN;
    const resolvedMultiIds =
      qType === 'MULTIPLE_RESPONSE' && editAnswerMode !== 'WRITTEN'
        ? editCorrectIds.length > 0
          ? editCorrectIds
          : editOptions.length > 0
          ? [editOptions[0].id]
          : []
        : undefined;
    const nextPassageData =
      activeQuestion.passageData || editPassageTitle.trim() || editPassageContent.trim()
        ? { ...(activeQuestion.passageData || {}), title: editPassageTitle, content: editPassageContent }
        : undefined;
    const normalizedPatch = normalizeQuestionPatch({
      questionType: qType, answerMode: editAnswerMode,
      sectionTitle: editSectionTitle.trim() || activeQuestion.sectionTitle,
      points: Number.isFinite(parsedPts) && parsedPts >= 0 ? Math.round(parsedPts * 100) / 100 : undefined,
      question: editStem.trim(), options: editOptions,
      correctAnswerId: qType === 'MULTIPLE_RESPONSE' ? (resolvedMultiIds?.[0] || editCorrectId) : editCorrectId,
      correctAnswerIds: resolvedMultiIds,
      statements: qType === 'TRUE_FALSE_GROUP' ? editStatements : undefined,
      shortAnswer: keepsShortAnswer ? editShortAnswer : undefined,
      matchingPairs: qType === 'MATCHING' ? editMatchingPairs : undefined,
      sampleAnswer: keepsSampleAnswer ? editSampleAnswer : undefined,
      essayRubric: qType === 'ESSAY' ? editEssayRubric : undefined,
      passageData: nextPassageData,
      explanation: editExplanation, bloomLevel: editBloom,
      imageUrl: editHasImage ? editImageUrl : undefined,
      imageCaption: editHasImage ? editImageCaption : undefined,
      hasFormula,
    }, activeQuestion.questionType);
    onUpdateQuestion({
      ...activeQuestion, ...normalizedPatch,
      hasImage: editHasImage && !!editImageUrl,
      imageUrl: editHasImage ? editImageUrl : undefined,
      imageCaption: editHasImage ? editImageCaption : undefined,
      isFallback: false, needsReview: false, criticStatus: 'pass', criticNote: undefined,
    });
    try { localStorage.removeItem(`quizgen_draft_q_${activeQuestion.id}`); } catch {}
    setIsEditing(false);
    onShowToast('info', 'Đã lưu chỉnh sửa', 'Nội dung câu hỏi, công thức và hình ảnh minh họa đã được cập nhật.');
  };

  return {
    isEditing, setIsEditing, editStem, setEditStem, editOptions, setEditOptions,
    editCorrectId, setEditCorrectId, editExplanation, setEditExplanation,
    editBloom, setEditBloom, editHasImage, setEditHasImage, editImageUrl, setEditImageUrl,
    editImageCaption, setEditImageCaption, editStatements, setEditStatements,
    editShortAnswer, setEditShortAnswer, editCorrectIds, setEditCorrectIds,
    editPassageTitle, setEditPassageTitle, editPassageContent, setEditPassageContent,
    editMatchingPairs, setEditMatchingPairs, editSampleAnswer, setEditSampleAnswer,
    editEssayRubric, setEditEssayRubric, editQuestionType, editAnswerMode,
    editSectionTitle, setEditSectionTitle, editPoints, setEditPoints,
    activeFocusedField, setActiveFocusedField,
    handleInsertFormula, handleSwitchReviewTypeOrMode, handleSaveEdit,
  };
}
