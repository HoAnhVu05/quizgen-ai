import { Question } from '../../types';
import { ExamStandardMode } from '../../types/examBlueprint';
import { ShuffleMode } from '../../types/examPaperConfig';
import { partitionExamQuestions, resolveQuestionAnswerMode } from '../../utils/examPartitionUtils';
import { ExamVariantQuestion, shuffleWithSeed } from './types';

function isClozePassage(q: Question): boolean {
  if (!q.passageData) return false;
  if (q.passageData.isCloze) return true;
  return /\(\d+\)\s*_{2,}|_{3,}\s*\(\d+\)/.test(q.passageData.content || '');
}

export interface BuildExamVariantsOptions {
  preserveSectionOrder?: boolean;
  shuffleMode?: ShuffleMode;
}

export function buildExamVariants(
  availableCodes: string[],
  targetExamQuestions: Question[],
  shuffleCounter: number,
  examStandard?: ExamStandardMode,
  options?: BuildExamVariantsOptions
): Record<string, ExamVariantQuestion[]> {
  const labels = ['A', 'B', 'C', 'D', 'E', 'F'];
  const map: Record<string, ExamVariantQuestion[]> = {};
  const preserveSectionOrder = Boolean(options?.preserveSectionOrder);
  const shuffleMode: ShuffleMode = options?.shuffleMode || 'shuffle_all';
  const partitionedInput = partitionExamQuestions(
    targetExamQuestions,
    examStandard,
    preserveSectionOrder
  ).orderedQuestions;

  availableCodes.forEach((code, cIdx) => {
    const cleanCode = String(code || '').trim();
    const numericVal = /^\d+$/.test(cleanCode)
      ? Number(cleanCode)
      : Array.from(cleanCode).reduce((acc, ch, idx) => acc + ch.charCodeAt(0) * (idx + 3), 101);
    const baseSeed = numericVal * 31 + shuffleCounter * 97 + cIdx * 17;

    // 1. Nhóm theo Phần thi (chỉ tách khối OMR/Written nếu KHÔNG bật custom section order)
    const sectionGroups: Array<{ key: string; questions: Question[] }> = [];
    const sectionIndexMap = new Map<string, number>();

    partitionedInput.forEach((q) => {
      const partBucket = resolveQuestionAnswerMode(q, examStandard) === 'WRITTEN' ? 'WRITTEN' : 'OMR';
      const secIdent = q.sectionId || q.sectionTitle || '__default__';
      const secKey = preserveSectionOrder ? secIdent : `${partBucket}::${secIdent}`;
      const existingIdx = sectionIndexMap.get(secKey);
      if (existingIdx !== undefined) {
        sectionGroups[existingIdx].questions.push(q);
      } else {
        sectionIndexMap.set(secKey, sectionGroups.length);
        sectionGroups.push({ key: secKey, questions: [q] });
      }
    });

    const shuffledQs: Question[] = [];

    sectionGroups.forEach((secGroup, secIdx) => {
      // 2. Trong từng phần, gom cụm bài đọc chung (Passage Clusters) để không bị xé lẻ
      const clusters: Question[][] = [];
      let currentPassageId: string | null = null;
      let currentCluster: Question[] = [];

      secGroup.questions.forEach((q) => {
        const pId = q.passageData?.id || null;
        if (pId && pId === currentPassageId) {
          currentCluster.push(q);
        } else {
          if (currentCluster.length > 0) clusters.push(currentCluster);
          currentCluster = [q];
          currentPassageId = pId;
        }
      });
      if (currentCluster.length > 0) clusters.push(currentCluster);

      const orderedClusters =
        shuffleMode === 'shuffle_all'
          ? shuffleWithSeed(clusters, baseSeed + secIdx * 41)
          : clusters;
      orderedClusters.forEach((cl, clIdx) => {
        if (cl.length > 1 && cl[0]?.passageData) {
          if (isClozePassage(cl[0]) || shuffleMode !== 'shuffle_all') {
            shuffledQs.push(...cl);
          } else {
            shuffledQs.push(...shuffleWithSeed(cl, baseSeed + secIdx * 41 + clIdx * 7));
          }
        } else {
          shuffledQs.push(...cl);
        }
      });
    });

    map[code] = shuffledQs.map((q, qIdx) => {
      const qType = q.questionType || 'SINGLE_CHOICE';
      const qStd = (q.examStandard || examStandard || 'UNIVERSITY_ABCD') as ExamStandardMode;
      const qMode = resolveQuestionAnswerMode(q, qStd);
      const normalizedRawCorrectIds = Array.isArray(q.correctAnswerIds)
        ? q.correctAnswerIds.map((x) => String(x || '').trim()).filter(Boolean)
        : [];
      const isMultiple =
        qMode === 'MCQ_OMR' &&
        ((qType === 'MULTIPLE_RESPONSE' && normalizedRawCorrectIds.length > 1) ||
          normalizedRawCorrectIds.length > 1);
      const isNonChoice = qMode !== 'MCQ_OMR';

      const rawOpts =
        Array.isArray(q.options) && q.options.length > 0
          ? q.options
          : !isNonChoice
          ? [
              { id: 'opt-a', label: 'A', text: 'Phương án A', isCorrect: true },
              { id: 'opt-b', label: 'B', text: 'Phương án B', isCorrect: false },
              { id: 'opt-c', label: 'C', text: 'Phương án C', isCorrect: false },
              { id: 'opt-d', label: 'D', text: 'Phương án D', isCorrect: false },
            ]
          : [];

      const matchesMultiId = (opt: any) => {
        const oid = String(opt?.id || '').trim();
        const olabel = String(opt?.label || '').trim().toUpperCase();
        return normalizedRawCorrectIds.some((cid) => {
          const cleanCid = cid.replace(/^opt[-_]/i, '').toUpperCase();
          return cid === oid || (olabel && cleanCid === olabel);
        }) || Boolean(opt?.isCorrect);
      };

      const orderedRawOpts =
        shuffleMode === 'keep_order'
          ? rawOpts
          : shuffleWithSeed(rawOpts, baseSeed + qIdx * 13);

      const shuffledOpts = orderedRawOpts.map((opt, oIdx) => ({
        id: opt.id || `opt-${oIdx}`,
        label: labels[oIdx] || opt.label || String.fromCharCode(65 + oIdx),
        text:
          typeof opt === 'string'
            ? opt
            : opt.text || (opt as any).content || `Phương án ${labels[oIdx] || oIdx + 1}`,
        isCorrect: isMultiple
          ? matchesMultiId(opt)
          : opt.id === q.correctAnswerId ||
            (normalizedRawCorrectIds.length === 1 && matchesMultiId(opt)) ||
            Boolean((opt as any).isCorrect),
      }));

      if (shuffledOpts.length > 0 && shuffledOpts.length < 4 && !isNonChoice) {
        while (shuffledOpts.length < 4) {
          const idx = shuffledOpts.length;
          shuffledOpts.push({
            id: `opt-${String.fromCharCode(97 + idx)}`,
            label: labels[idx] || String.fromCharCode(65 + idx),
            text: `Phương án ${labels[idx] || idx + 1}`,
            isCorrect: false,
          });
        }
      }

      const correctOpt = shuffledOpts.find((o) => o.isCorrect) || shuffledOpts[0];
      const correctLabels = shuffledOpts.filter((o) => o.isCorrect).map((o) => o.label);

      // Xử lý trộn Cột B cho dạng MATCHING và ánh xạ đáp án chuẩn
      let shuffledMatchingRight: ExamVariantQuestion['shuffledMatchingRight'];
      let correctLabel = correctOpt ? correctOpt.label : 'A';

      if (qMode !== 'MCQ_OMR' && qType === 'MATCHING' && Array.isArray(q.matchingPairs) && q.matchingPairs.length > 0) {
        const indexedRight = q.matchingPairs.map((pair, pIdx) => ({
          text: pair.rightText,
          origIndex: pIdx,
        }));
        const mixedRight =
          shuffleMode === 'keep_order'
            ? indexedRight
            : shuffleWithSeed(indexedRight, baseSeed + qIdx * 19);
        shuffledMatchingRight = mixedRight.map((item, rIdx) => ({
          label: labels[rIdx] || String.fromCharCode(65 + rIdx),
          text: item.text,
          origIndex: item.origIndex,
        }));
        correctLabel = q.matchingPairs
          .map((_, leftIdx) => {
            const foundRight = shuffledMatchingRight!.find((r) => r.origIndex === leftIdx);
            return `${leftIdx + 1}-${foundRight?.label || 'A'}`;
          })
          .join(', ');
      } else if (qType === 'ESSAY' || (qType === 'MULTIPLE_RESPONSE' && qMode === 'WRITTEN')) {
        correctLabel = 'Tự luận';
      } else if (qMode === 'MCQ_OMR' && isMultiple && correctLabels.length > 0) {
        correctLabel = correctLabels.join(', ');
      } else if (qMode !== 'MCQ_OMR' && (qType === 'TRUE_FALSE_GROUP' || (q.statements && q.statements.length > 0))) {
        correctLabel = (q.statements || [])
          .map((s) => `${s.label}:${s.isCorrect ? 'Đ' : 'S'}`)
          .join(' ');
      } else if (qMode !== 'MCQ_OMR' && (qType === 'SHORT_ANSWER' || qType === 'GROUP_PASSAGE')) {
        const sa = q.shortAnswer ?? q.sampleAnswer;
        correctLabel = sa !== null && sa !== undefined && String(sa).toLowerCase() !== 'null' ? String(sa) : 'Điền giấy';
      }

      return {
        id: q.id,
        question: q.question,
        bloomLevel: q.bloomLevel,
        chapter: q.chapter,
        textbookName: q.textbookName,
        explanation: q.explanation,
        options: shuffledOpts,
        correctLabel,
        hasImage: q.hasImage || !!((q as any).imageUrl || (q as any).image_url),
        imageUrl: (q as any).imageUrl || (q as any).image_url || q.imageUrl,
        imageCaption: (q as any).imageCaption || (q as any).image_caption || q.imageCaption,
        imageWidthPct: Number((q as any).imageWidthPct ?? (q as any).image_width_pct ?? 60),
        imageAlign: ((q as any).imageAlign || (q as any).image_align || 'center') as 'left' | 'center' | 'right',
        imageOffsetPct:
          (q as any).imageOffsetPct !== undefined || (q as any).image_offset_pct !== undefined
            ? Number((q as any).imageOffsetPct ?? (q as any).image_offset_pct)
            : undefined,
        hasFormula: q.hasFormula,
        questionType: qType,
        answerMode: qMode,
        examStandard: qStd,
        shortAnswer: q.shortAnswer,
        correctAnswerId: q.correctAnswerId,
        correctAnswerIds: q.correctAnswerIds,
        sectionId: q.sectionId,
        sectionOrder: q.sectionOrder,
        passageData: q.passageData,
        statements: q.statements,
        matchingPairs: q.matchingPairs,
        shuffledMatchingRight,
        sampleAnswer: q.sampleAnswer,
        essayRubric: q.essayRubric,
        sectionTitle: q.sectionTitle,
        points: q.points,
        answerLines: q.answerLines,
        answerLineSpacing: q.answerLineSpacing,
        answerLineWidthPct: q.answerLineWidthPct,
      };
    });
  });

  return map;
}
