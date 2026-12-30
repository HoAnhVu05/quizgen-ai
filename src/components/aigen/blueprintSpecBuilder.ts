import { ExamBlueprint, BloomRatioPct } from '../../types/examBlueprint';

export function normalizeBlueprintSectionType(
  rawType: unknown
): ExamBlueprint['sections'][number]['questionType'] {
  const key = String(rawType || 'SINGLE_CHOICE').trim().toUpperCase();
  const alias: Record<string, ExamBlueprint['sections'][number]['questionType']> = {
    SINGLE_CHOICE: 'SINGLE_CHOICE',
    MCQ: 'SINGLE_CHOICE',
    MULTIPLE_CHOICE: 'SINGLE_CHOICE',
    SINGLE: 'SINGLE_CHOICE',
    MULTIPLE_RESPONSE: 'MULTIPLE_RESPONSE',
    MULTI_CHOICE: 'MULTIPLE_RESPONSE',
    MULTI_RESPONSE: 'MULTIPLE_RESPONSE',
    TRUE_FALSE_GROUP: 'TRUE_FALSE_GROUP',
    TRUE_FALSE: 'TRUE_FALSE_GROUP',
    TF: 'TRUE_FALSE_GROUP',
    GROUP_PASSAGE: 'GROUP_PASSAGE',
    PASSAGE: 'GROUP_PASSAGE',
    CLOZE: 'GROUP_PASSAGE',
    READING: 'GROUP_PASSAGE',
    SHORT_ANSWER: 'SHORT_ANSWER',
    SHORT: 'SHORT_ANSWER',
    FILL_BLANK: 'SHORT_ANSWER',
    MATCHING: 'MATCHING',
    MATCH: 'MATCHING',
    ESSAY: 'ESSAY',
    WRITTEN: 'ESSAY',
  };
  return alias[key] || 'SINGLE_CHOICE';
}

/** Tạo cấu trúc ExamBlueprint đa phần từ spec (`sections` hoặc `mcqCount`/`essayCount`/...) */
export function buildCustomBlueprintFromSpec(
  bp: Record<string, any> | null | undefined,
  baseBlueprint: ExamBlueprint,
  resolvedRatioPct: BloomRatioPct,
  totalCount: number
): ExamBlueprint | undefined {
  if (!bp || typeof bp !== 'object') return undefined;
  const explicitSections = Array.isArray(bp.sections) ? bp.sections : null;
  const essayCnt = Math.max(0, Number(bp.essayCount || 0));
  const tfCnt = Math.max(0, Number(bp.trueFalseCount || 0));
  const shortCnt = Math.max(0, Number(bp.shortAnswerCount || 0));
  const matchCnt = Math.max(0, Number(bp.matchingCount || 0));
  const hasExplicitMcq = bp.mcqCount !== undefined && bp.mcqCount !== null;
  const explicitMcqCnt = Math.max(0, Number(bp.mcqCount || 0));
  const hasMixedCounts = hasExplicitMcq || essayCnt > 0 || tfCnt > 0 || shortCnt > 0 || matchCnt > 0;

  const buildSection = (
    order: number,
    qType: ExamBlueprint['sections'][number]['questionType'],
    qCount: number,
    titleOverride?: string,
    instructionOverride?: string,
    answerModeOverride?: ExamBlueprint['sections'][number]['answerMode'],
    scoreOverride?: number
  ): ExamBlueprint['sections'][number] => {
    const roman = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X'][order - 1] || String(order);
    const labelMap: Record<
      string,
      { title: string; instruction: string; answerMode: ExamBlueprint['sections'][number]['answerMode'] }
    > = {
      SINGLE_CHOICE: {
        title: `PHẦN ${roman}: TRẮC NGHIỆM KHÁCH QUAN`,
        instruction: 'Thí sinh chọn một phương án trả lời đúng nhất.',
        answerMode: 'MCQ_OMR',
      },
      GROUP_PASSAGE: {
        title: `PHẦN ${roman}: ĐỌC HIỂU / ĐỤC LỖ`,
        instruction: 'Đọc kỹ đoạn văn bản và trả lời các câu hỏi kèm theo.',
        answerMode: 'MCQ_OMR',
      },
      TRUE_FALSE_GROUP: {
        title: `PHẦN ${roman}: CÂU HỎI ĐÚNG / SAI`,
        instruction: 'Trong mỗi ý a), b), c), d) thí sinh chọn Đúng hoặc Sai.',
        answerMode: bp.examStandard === 'THPT_2025' ? 'OMR_2025' : 'MCQ_OMR',
      },
      SHORT_ANSWER: {
        title: `PHẦN ${roman}: TRẢ LỜI NGẮN`,
        instruction: 'Thí sinh điền đáp án ngắn gọn vào phiếu trả lời.',
        answerMode: bp.examStandard === 'THPT_2025' ? 'OMR_2025' : 'WRITTEN',
      },
      MATCHING: {
        title: `PHẦN ${roman}: GHÉP ĐÔI NỐI CỘT`,
        instruction: 'Thí sinh nối mỗi mục ở cột A với mục tương ứng ở cột B.',
        answerMode: 'MCQ_OMR',
      },
      MULTIPLE_RESPONSE: {
        title: `PHẦN ${roman}: TRẮC NGHIỆM NHIỀU LỰA CHỌN`,
        instruction: 'Thí sinh chọn tất cả các phương án đúng.',
        answerMode: 'MCQ_OMR',
      },
      ESSAY: {
        title: `PHẦN ${roman}: TỰ LUẬN`,
        instruction: 'Thí sinh trình bày lời giải chi tiết vào giấy làm bài.',
        answerMode: 'WRITTEN',
      },
    };
    const meta = labelMap[qType] || labelMap.SINGLE_CHOICE;
    return {
      id: `sec-${order}`,
      order,
      title: titleOverride || meta.title,
      instruction: instructionOverride || meta.instruction,
      questionType: qType,
      answerMode: answerModeOverride || meta.answerMode,
      scorePerQuestion: scoreOverride || 0.25,
      totalQuestions: qCount,
      questions: [],
    };
  };

  if (explicitSections && explicitSections.length > 0) {
    const mapped: ExamBlueprint['sections'] = explicitSections.map((s: any, idx: number) =>
      buildSection(
        idx + 1,
        normalizeBlueprintSectionType(s?.questionType || s?.question_type),
        Math.max(1, Number(s?.totalQuestions ?? s?.total_questions ?? 1)),
        s?.title ? String(s.title) : undefined,
        s?.instruction ? String(s.instruction) : undefined,
        s?.answerMode || s?.answer_mode,
        typeof (s?.scorePerQuestion ?? s?.score_per_question) === 'number'
          ? (s?.scorePerQuestion ?? s?.score_per_question)
          : undefined
      )
    );
    const totalSecQ = mapped.reduce((acc: number, s) => acc + s.totalQuestions, 0) || totalCount || 1;
    mapped.forEach((s) => {
      const srcSec = explicitSections[s.order - 1];
      const rawExplicitScore = srcSec?.scorePerQuestion ?? srcSec?.score_per_question;
      if (typeof rawExplicitScore !== 'number' || !Number.isFinite(rawExplicitScore)) {
        s.scorePerQuestion = Number((10 / totalSecQ).toFixed(2));
      }
    });
    return {
      ...baseBlueprint,
      id: `bp-quanta-${Date.now()}`,
      isCustom: true,
      examStandard: bp.examStandard || baseBlueprint.examStandard || 'UNIVERSITY_ABCD',
      defaultBloomRatio: resolvedRatioPct,
      sections: mapped,
    };
  }

  if (hasMixedCounts) {
    const otherTyped = essayCnt + tfCnt + shortCnt + matchCnt;
    const resolvedMcq = hasExplicitMcq ? explicitMcqCnt : Math.max(0, totalCount - otherTyped);
    const rawSpecs: Array<{ type: ExamBlueprint['sections'][number]['questionType']; count: number }> = [
      ...(resolvedMcq > 0 ? [{ type: 'SINGLE_CHOICE' as const, count: resolvedMcq }] : []),
      ...(tfCnt > 0 ? [{ type: 'TRUE_FALSE_GROUP' as const, count: tfCnt }] : []),
      ...(shortCnt > 0 ? [{ type: 'SHORT_ANSWER' as const, count: shortCnt }] : []),
      ...(matchCnt > 0 ? [{ type: 'MATCHING' as const, count: matchCnt }] : []),
      ...(essayCnt > 0 ? [{ type: 'ESSAY' as const, count: essayCnt }] : []),
    ];
    if (rawSpecs.length > 0) {
      const grandTotal = rawSpecs.reduce((sum, item) => sum + item.count, 0) || 1;
      const perScore = Number((10 / grandTotal).toFixed(2));
      return {
        ...baseBlueprint,
        id: `bp-quanta-${Date.now()}`,
        isCustom: true,
        examStandard: bp.examStandard || baseBlueprint.examStandard || 'UNIVERSITY_ABCD',
        defaultBloomRatio: resolvedRatioPct,
        sections: rawSpecs.map((item, idx) =>
          buildSection(idx + 1, item.type, item.count, undefined, undefined, undefined, perScore)
        ),
      };
    }
  }

  if (bp.examStandard) {
    const safeTotal = Math.max(1, Number(totalCount || 0));
    const singleScore = Number((10 / safeTotal).toFixed(2));
    return {
      ...baseBlueprint,
      id: `bp-quanta-${Date.now()}`,
      isCustom: true,
      examStandard: bp.examStandard,
      defaultBloomRatio: resolvedRatioPct,
      sections:
        totalCount > 0
          ? [buildSection(1, 'SINGLE_CHOICE', safeTotal, undefined, undefined, undefined, singleScore)]
          : baseBlueprint.sections,
    };
  }
  return undefined;
}
