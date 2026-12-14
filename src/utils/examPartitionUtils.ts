import { Question } from '../types';
import {
  AnswerMode,
  ExamSection,
  ExamStandardMode,
  PartNumberingMode,
  QUESTION_TYPES_CATALOG,
  QuestionType,
} from '../types/examBlueprint';

export type QuestionLike = Omit<Partial<Question>, 'questionType' | 'options'> & {
  id?: string;
  questionType?: string;
  options?: Array<Record<string, any>>;
  answerMode?: AnswerMode | string;
  examStandard?: ExamStandardMode | string;
};

/**
 * Suy luận chính xác hình thức trả lời ('MCQ_OMR' | 'OMR_2025' | 'WRITTEN')
 * hỗ trợ cả câu hỏi mới (có field answerMode) lẫn dữ liệu đề cũ lưu trong DB/localStorage.
 */
export function resolveQuestionAnswerMode(
  q: QuestionLike,
  fallbackStandard?: ExamStandardMode
): AnswerMode {
  const explicit = String(q?.answerMode || '').trim().toUpperCase();
  if (explicit === 'MCQ_OMR' || explicit === 'OMR_2025' || explicit === 'WRITTEN') {
    return explicit as AnswerMode;
  }

  const qType = (q?.questionType || 'SINGLE_CHOICE') as QuestionType;
  const std = (q?.examStandard || fallbackStandard || 'UNIVERSITY_ABCD') as ExamStandardMode;
  const hasRealOptions = Array.isArray(q?.options) && q.options.length >= 2;

  if (qType === 'ESSAY') return 'WRITTEN';
  if (qType === 'SINGLE_CHOICE' || qType === 'MULTIPLE_RESPONSE') {
    if (qType === 'MULTIPLE_RESPONSE' && !hasRealOptions && q?.statements?.length) {
      return 'WRITTEN';
    }
    return 'MCQ_OMR';
  }
  if (qType === 'GROUP_PASSAGE') {
    return hasRealOptions ? 'MCQ_OMR' : 'WRITTEN';
  }
  if (qType === 'TRUE_FALSE_GROUP') {
    if (hasRealOptions) return 'MCQ_OMR';
    return std === 'THPT_2025' ? 'OMR_2025' : 'WRITTEN';
  }
  if (qType === 'SHORT_ANSWER') {
    if (hasRealOptions) return 'MCQ_OMR';
    if (std === 'THPT_2025') return 'OMR_2025';
    return 'WRITTEN';
  }
  if (qType === 'MATCHING') {
    return hasRealOptions ? 'MCQ_OMR' : 'WRITTEN';
  }

  return hasRealOptions ? 'MCQ_OMR' : 'WRITTEN';
}

export function resolveSectionAnswerMode(
  sec: Pick<ExamSection, 'questionType' | 'answerMode'>,
  examStandard: ExamStandardMode = 'UNIVERSITY_ABCD'
): AnswerMode {
  if (sec.answerMode) return sec.answerMode;
  if (sec.questionType === 'ESSAY') return 'WRITTEN';
  if (sec.questionType === 'SINGLE_CHOICE' || sec.questionType === 'MULTIPLE_RESPONSE' || sec.questionType === 'GROUP_PASSAGE') {
    return 'MCQ_OMR';
  }
  if (sec.questionType === 'TRUE_FALSE_GROUP' || sec.questionType === 'SHORT_ANSWER') {
    return examStandard === 'THPT_2025' ? 'OMR_2025' : 'WRITTEN';
  }
  return 'WRITTEN';
}

export function isAbcdChoiceQuestion(q: QuestionLike, fallbackStandard?: ExamStandardMode): boolean {
  return resolveQuestionAnswerMode(q, fallbackStandard) === 'MCQ_OMR';
}

export function isOmrScannableQuestion(q: QuestionLike, fallbackStandard?: ExamStandardMode): boolean {
  const mode = resolveQuestionAnswerMode(q, fallbackStandard);
  return mode === 'MCQ_OMR' || mode === 'OMR_2025';
}

export interface PartitionedExamResult<T extends QuestionLike> {
  omrQuestions: T[];
  writtenQuestions: T[];
  orderedQuestions: T[];
  hasMixedParts: boolean;
  hasOmr2025: boolean;
}

/**
 * Tự động gom & phân tách đề thi hỗn hợp thành 2 khối chuẩn:
 * - Khối 1: Phần Trắc nghiệm tô OMR (MCQ_OMR / OMR_2025)
 * - Khối 2: Phần Tự luận & Làm bài trực tiếp trên giấy (WRITTEN)
 * Giữ nguyên thứ tự tương đối của các section & cụm bài đọc bên trong mỗi khối.
 */
export function partitionExamQuestions<T extends QuestionLike>(
  questions: T[],
  fallbackStandard?: ExamStandardMode,
  preserveOrder: boolean = false
): PartitionedExamResult<T> {
  const omrQuestions: T[] = [];
  const writtenQuestions: T[] = [];
  let hasOmr2025 = false;

  for (const q of questions || []) {
    const mode = resolveQuestionAnswerMode(q, fallbackStandard);
    if (mode === 'OMR_2025') hasOmr2025 = true;
    if (mode === 'MCQ_OMR' || mode === 'OMR_2025') {
      omrQuestions.push(q);
    } else {
      writtenQuestions.push(q);
    }
  }

  return {
    omrQuestions,
    writtenQuestions,
    orderedQuestions: preserveOrder ? [...(questions || [])] : [...omrQuestions, ...writtenQuestions],
    hasMixedParts: omrQuestions.length > 0 && writtenQuestions.length > 0,
    hasOmr2025,
  };
}

/**
 * Tính số thứ tự hiển thị cho từng câu theo chế độ đánh số:
 * - 'restart': Phần I (1..M), Phần II đánh lại (1..K)
 * - 'continuous': Nối tiếp (1..M+K)
 */
export function getPartAwareQuestionNumber(
  orderedIndexZeroBased: number,
  omrCount: number,
  isWritten: boolean,
  partNumberingMode: PartNumberingMode = 'restart'
): number {
  if (!isWritten || partNumberingMode === 'continuous') {
    return orderedIndexZeroBased + 1;
  }
  return Math.max(1, orderedIndexZeroBased - omrCount + 1);
}

/**
 * Tính số thứ tự theo từng Phần / Section (Phần I, II, III, IV...):
 * - 'continuous': đánh liên tục 1..N
 * - 'restart': mỗi khi chuyển Phần (Section header khác hoặc chuyển từ Phần OMR sang Phần Tự luận)
 *   thì đánh lại từ Câu 1.
 */
export function computeSectionAwareNumbers<T extends QuestionLike>(
  orderedQuestions: T[],
  opts: {
    examStandard?: ExamStandardMode;
    hasMixedParts?: boolean;
    examLanguage?: ExamLanguage;
    partNumberingMode?: PartNumberingMode;
  } = {}
): number[] {
  const {
    examStandard = 'UNIVERSITY_ABCD',
    hasMixedParts = false,
    examLanguage = 'vi',
    partNumberingMode = 'restart',
  } = opts;
  if (!orderedQuestions || orderedQuestions.length === 0) return [];
  if (partNumberingMode === 'continuous') {
    return orderedQuestions.map((_, i) => i + 1);
  }

  const out: number[] = [];
  let counter = 0;
  let prevIsWritten: boolean | null = null;
  let prevSecHdr = '';

  for (let i = 0; i < orderedQuestions.length; i++) {
    const q = orderedQuestions[i];
    const isW = resolveQuestionAnswerMode(q, examStandard) === 'WRITTEN';
    const secHdr = normalizeSectionHeaderForExam(q.sectionTitle, hasMixedParts, examLanguage);
    const crossedPartBoundary = hasMixedParts && prevIsWritten !== null && isW !== prevIsWritten;
    const crossedSectionBoundary = Boolean(secHdr) && (i === 0 || secHdr !== prevSecHdr);

    if (i === 0 || crossedPartBoundary || crossedSectionBoundary) {
      counter = 1;
    } else {
      counter += 1;
    }
    out.push(counter);
    prevIsWritten = isW;
    if (secHdr) {
      prevSecHdr = secHdr;
    } else if (crossedPartBoundary) {
      prevSecHdr = '';
    }
  }
  return out;
}

export function getAnswerModeMeta(mode: AnswerMode): {
  shortLabel: string;
  badgeLabel: string;
  badgeClass: string;
  desc: string;
} {
  if (mode === 'MCQ_OMR') {
    return {
      shortLabel: 'Trắc nghiệm OMR (A–D)',
      badgeLabel: 'Tô OMR A–D',
      badgeClass: 'bg-blue-50 text-blue-700 border-blue-200',
      desc: 'Tất cả câu đều có 4 phương án A, B, C, D để tô 1 ô tròn OMR.',
    };
  }
  if (mode === 'OMR_2025') {
    return {
      shortLabel: 'Chuẩn Bộ GD 2025',
      badgeLabel: 'OMR Bộ GD 2025',
      badgeClass: 'bg-emerald-50 text-emerald-700 border-emerald-200',
      desc: 'Định dạng tô máy 2025 (Đ/S 4 ý hoặc điền số học tối đa 4 ký tự).',
    };
  }
  return {
    shortLabel: 'Tự luận / Điền giấy',
    badgeLabel: 'Làm trên giấy',
    badgeClass: 'bg-amber-50 text-amber-800 border-amber-200',
    desc: 'Không có lựa chọn A–D; in chỗ trống / bảng nối / ô Đ-S / dòng kẻ làm trên giấy.',
  };
}

export function getQuestionTypeDisplayLabel(q: QuestionLike, fallbackStandard?: ExamStandardMode): string {
  const qType = (q?.questionType || 'SINGLE_CHOICE') as QuestionType;
  const mode = resolveQuestionAnswerMode(q, fallbackStandard);

  if (qType === 'SHORT_ANSWER') {
    if (mode === 'MCQ_OMR') return 'Điền khuyết / Trả lời ngắn (A–D)';
    if (mode === 'OMR_2025') return 'Trả lời ngắn điền số (GD 2025)';
    return 'Tự luận ngắn / Điền đáp án';
  }
  if (qType === 'GROUP_PASSAGE') {
    const isCloze = Boolean(q?.passageData?.isCloze);
    if (mode === 'WRITTEN') {
      return isCloze ? 'Đoạn văn đục lỗ (Tự điền giấy)' : 'Đọc hiểu / Tình huống (Trả lời viết)';
    }
    return isCloze ? 'Đoạn văn đục lỗ Cloze (A–D)' : 'Bài đọc / Tình huống (A–D)';
  }
  if (qType === 'MATCHING') {
    return mode === 'MCQ_OMR' ? 'Ghép đôi Cột A–B (Chọn A–D)' : 'Ghép đôi / Nối cột trên giấy';
  }
  if (qType === 'TRUE_FALSE_GROUP') {
    if (mode === 'MCQ_OMR') return 'Đúng / Sai 4 ý (Tổ hợp A–D)';
    if (mode === 'OMR_2025') return 'Đúng / Sai 4 ý (OMR 2025)';
    return 'Đúng / Sai 4 ý (Đánh dấu giấy)';
  }
  if (qType === 'MULTIPLE_RESPONSE') {
    return mode === 'WRITTEN' ? 'Nhiều ý đúng (Liệt kê giải thích)' : 'Nhiều ý đúng (Tổ hợp A–D)';
  }
  const found = QUESTION_TYPES_CATALOG.find((c) => c.type === qType);
  return found ? found.label : 'Trắc nghiệm 4 lựa chọn';
}

export function getSupportedModesForType(qType: QuestionType): AnswerMode[] {
  const found = QUESTION_TYPES_CATALOG.find((c) => c.type === qType);
  return found ? found.supportedAnswerModes : ['MCQ_OMR'];
}

export function getDefaultSectionTitleAndInstruction(
  qType: QuestionType,
  mode: AnswerMode,
  clozeMode?: boolean
): { title: string; instruction: string } {
  if (qType === 'SHORT_ANSWER') {
    if (mode === 'MCQ_OMR') {
      return {
        title: 'PHẦN TRẮC NGHIỆM ĐIỀN KHUYẾT / TRẢ LỜI NGẮN (A–D)',
        instruction: 'Chọn phương án A, B, C hoặc D chính xác nhất điền vào chỗ trống / trả lời câu hỏi.',
      };
    }
    if (mode === 'OMR_2025') {
      return {
        title: 'PHẦN CÂU TRẮC NGHIỆM TRẢ LỜI NGẮN (ĐIỀN SỐ 2025)',
        instruction: 'Chỉ ghi/tô kết quả số học cuối cùng vào phiếu (tối đa 4 ký tự -, 0–9).',
      };
    }
    return {
      title: 'PHẦN TỰ LUẬN NGẮN / ĐIỀN ĐÁP ÁN',
      instruction: 'Thí sinh tự điền từ khóa, con số hoặc câu trả lời ngắn trực tiếp vào phần trống bên dưới.',
    };
  }
  if (qType === 'GROUP_PASSAGE') {
    if (mode === 'WRITTEN') {
      return {
        title: clozeMode ? 'PHẦN ĐỌC ĐIỀN TỪ VÀO ĐOẠN VĂN (VIẾT TAY)' : 'PHẦN ĐỌC HIỂU / TÌNH HUỐNG (TRẢ LỜI VIẾT)',
        instruction: clozeMode
          ? 'Đọc đoạn văn và tự điền từ/cụm từ thích hợp vào từng chỗ trống (1)...(N) trên giấy.'
          : 'Đọc kỹ đoạn văn bản/tình huống và viết câu trả lời vào dòng kẻ bên dưới.',
      };
    }
    return {
      title: clozeMode ? 'PHẦN ĐỤC LỖ ĐOẠN VĂN (CLOZE TEST A–D)' : 'PHẦN BÀI ĐỌC HIỂU / TÌNH HUỐNG (A–D)',
      instruction: clozeMode
        ? 'Đọc đoạn văn và chọn đáp án đúng (A, B, C hoặc D) cho từng chỗ trống được đánh số.'
        : 'Đọc kỹ đoạn văn bản/tình huống và chọn phương án A, B, C hoặc D cho các câu hỏi dưới đây.',
    };
  }
  if (qType === 'TRUE_FALSE_GROUP') {
    if (mode === 'MCQ_OMR') {
      return {
        title: 'PHẦN ĐÁNH GIÁ ĐÚNG / SAI (CHỌN TỔ HỢP A–D)',
        instruction: 'Xét tính Đúng/Sai của 4 nhận định a, b, c, d và chọn tổ hợp phương án A, B, C hoặc D phù hợp.',
      };
    }
    if (mode === 'OMR_2025') {
      return {
        title: 'PHẦN CÂU TRẮC NGHIỆM ĐÚNG / SAI (CHUẨN BỘ GD&ĐT 2025)',
        instruction: 'Trong mỗi ý a), b), c), d) ở mỗi câu, thí sinh chọn Đúng hoặc Sai và tô vào phiếu.',
      };
    }
    return {
      title: 'PHẦN ĐÚNG / SAI (ĐÁNH DẤU TRỰC TIẾP TRÊN GIẤY)',
      instruction: 'Đánh dấu [✓] vào ô Đúng hoặc Sai tương ứng với từng nhận định a, b, c, d ngay trên tờ đề.',
    };
  }
  if (qType === 'MATCHING') {
    if (mode === 'MCQ_OMR') {
      return {
        title: 'PHẦN GHÉP ĐÔI CỘT A – CỘT B (CHỌN TỔ HỢP A–D)',
        instruction: 'Đối chiếu Cột A và Cột B rồi chọn bộ ghép đôi chính xác (A, B, C hoặc D).',
      };
    }
    return {
      title: 'PHẦN GHÉP ĐÔI / NỐI CỘT (LÀM TRÊN GIẤY)',
      instruction: 'Nối hoặc viết cặp ghép tương ứng giữa Cột A và Cột B vào chỗ trống trên đề thi.',
    };
  }
  if (qType === 'MULTIPLE_RESPONSE') {
    if (mode === 'WRITTEN') {
      return {
        title: 'PHẦN PHÂN TÍCH NHIỀU NHẬN ĐỊNH (TỰ LUẬN)',
        instruction: 'Chỉ ra tất cả các nhận định đúng và giải thích ngắn gọn căn cứ vào giấy thi.',
      };
    }
    return {
      title: 'PHẦN TRẮC NGHIỆM NHIỀU Ý ĐÚNG (CHỌN TỔ HỢP A–D)',
      instruction: 'Đánh giá các nhận định (1), (2), (3), (4) và chọn phương án tổ hợp A, B, C hoặc D đúng nhất.',
    };
  }
  if (qType === 'ESSAY') {
    return {
      title: 'PHẦN TỰ LUẬN TRÌNH BÀY LỜI GIẢI CHI TIẾT',
      instruction: 'Thí sinh trình bày rõ các bước tính toán, lập luận và kết luận vào giấy thi.',
    };
  }
  return {
    title: 'PHẦN TRẮC NGHIỆM KHÁCH QUAN (4 LỰA CHỌN A, B, C, D)',
    instruction: 'Chọn một phương án đúng nhất (A, B, C hoặc D) cho mỗi câu hỏi.',
  };
}

export type ExamLanguage = 'vi' | 'en';

const VI_DIACRITIC_PATTERN =
  /[àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđÀÁẢÃẠĂẰẮẲẴẶÂẦẤẨẪẬÈÉẺẼẸÊỀẾỂỄỆÌÍỈĨỊÒÓỎÕỌÔỒỐỔỖỘƠỜỚỞỠỢÙÚỦŨỤƯỪỨỬỮỰỲÝỶỸỴĐ]/;

export function isTextVietnamese(text?: string | null): boolean {
  return Boolean(text && VI_DIACRITIC_PATTERN.test(text));
}

export function isQuestionVietnamese(q: QuestionLike): boolean {
  const optTexts = (q?.options || []).slice(0, 4).map((o) => String(o?.text || '')).join(' ');
  const stmtTexts = (q?.statements || []).slice(0, 4).map((s) => String(s?.text || '')).join(' ');
  return isTextVietnamese(`${q?.question || ''} ${optTexts} ${stmtTexts}`);
}

export function detectExamLanguage(
  questions: QuestionLike[],
  subjectName?: string,
  examTitle?: string
): ExamLanguage {
  const sample = (questions || []).slice(0, 15);
  if (sample.length === 0) {
    return isTextVietnamese(`${subjectName || ''} ${examTitle || ''}`) ? 'vi' : 'en';
  }
  let viCount = 0;
  let validCount = 0;
  for (const q of sample) {
    const qStr = `${q?.question || ''} ${(q?.options || []).slice(0, 2).map((o) => o?.text || '').join(' ')}`.trim();
    if (qStr.length >= 4) {
      validCount += 1;
      if (isQuestionVietnamese(q)) viCount += 1;
    }
  }
  if (validCount === 0) return 'vi';
  return viCount * 2 >= validCount ? 'vi' : 'en';
}

export function formatTrueFalseOptionForLang(text: string, isVi: boolean): string {
  if (isVi || !text) return text;
  return text
    .replace(/([a-dA-D])\s*-\s*Đ\b/g, '$1-T')
    .replace(/([a-dA-D])\s*-\s*S\b/g, '$1-F');
}

const EN_TO_VI_SECTION_MAP: Array<[string, string]> = [
  ['vocabulary, grammar & sentence arrangement', 'TỪ VỰNG, NGỮ PHÁP & SẮP XẾP CÂU'],
  ['vocabulary & grammar', 'TỪ VỰNG & NGỮ PHÁP'],
  ['reading comprehension (mcqs)', 'ĐỌC HIỂU (TRẮC NGHIỆM)'],
  ['reading comprehension', 'ĐỌC HIỂU'],
  ['open cloze test', 'ĐIỀN TỪ VÀO ĐOẠN VĂN (CLOZE)'],
  ['cloze test', 'ĐIỀN TỪ VÀO ĐOẠN VĂN (CLOZE)'],
  ['reading passage / cloze questions', 'BÀI ĐỌC HIỂU / ĐIỀN KHUYẾT'],
  ['multiple choice questions', 'CÂU HỎI TRẮC NGHIỆM KHÁCH QUAN'],
  ['objective multiple choice', 'TRẮC NGHIỆM KHÁCH QUAN'],
  ['true / false evaluation', 'ĐÁNH GIÁ ĐÚNG / SAI'],
  ['true/false evaluation', 'ĐÁNH GIÁ ĐÚNG / SAI'],
  ['short answer questions', 'CÂU HỎI TRẢ LỜI NGẮN'],
  ['matching questions', 'CÂU HỎI GHÉP ĐÔI'],
  ['essay / constructed response', 'TỰ LUẬN / VIẾT CÂU TRẢ LỜI'],
  ['constructed response', 'TỰ LUẬN / VIẾT CÂU TRẢ LỜI'],
];

export function normalizeSectionHeaderForExam(
  sectionTitle: string | undefined,
  hasMixedPartsBanner: boolean,
  examLang: ExamLanguage = 'vi'
): string {
  let s = (sectionTitle || '').trim();
  if (!s) return '';
  if (hasMixedPartsBanner) {
    s = s.replace(/^(?:PHẦN|PART)\s+(?:[IVXLCDM]+|\d+)\s*[:.\-–]\s*/i, '').trim();
  }
  const low = s.toLowerCase();
  if (examLang === 'en') {
    if (
      low.includes('nhiều phương án lựa chọn') ||
      low.includes('trắc nghiệm đơn') ||
      low.includes('trắc nghiệm 4 lựa chọn') ||
      low.includes('trắc nghiệm khách quan')
    ) {
      return hasMixedPartsBanner ? 'MULTIPLE CHOICE QUESTIONS' : 'PART I: MULTIPLE CHOICE QUESTIONS';
    }
    if (low.includes('từ vựng') && low.includes('ngữ pháp')) {
      return 'VOCABULARY, GRAMMAR & SENTENCE ARRANGEMENT';
    }
    if (low.includes('đúng / sai') || low.includes('đúng/sai')) {
      return 'TRUE / FALSE EVALUATION';
    }
    if (low.includes('trả lời ngắn') || low.includes('tự luận ngắn') || low.includes('điền khuyết')) {
      return 'SHORT ANSWER QUESTIONS';
    }
    if (low.includes('ghép đôi') || low.includes('nối cột')) {
      return 'MATCHING QUESTIONS';
    }
    if (low.includes('đọc hiểu') || low.includes('đục lỗ') || low.includes('bài đọc')) {
      return 'READING PASSAGE / CLOZE QUESTIONS';
    }
    if (low.includes('tự luận')) {
      return 'ESSAY / CONSTRUCTED RESPONSE';
    }
  } else {
    const stripped = low.replace(/^(?:PHẦN|PART)\s+(?:[IVXLCDM]+|\d+)\s*[:.\-–]\s*/i, '').trim();
    for (const [enKey, viVal] of EN_TO_VI_SECTION_MAP) {
      if (stripped.includes(enKey)) {
        return viVal;
      }
    }
  }
  return s;
}

export function resolveEssayLineConfig(q: {
  answerLines?: number;
  answerLineSpacing?: 'compact' | 'normal' | 'wide';
  answerLineWidthPct?: number;
}): {
  lines: number;
  spacing: 'compact' | 'normal' | 'wide';
  widthPct: number;
} {
  const rawLines = typeof q.answerLines === 'number' && !Number.isNaN(q.answerLines) ? q.answerLines : 3;
  const lines = Math.max(0, Math.min(500, Math.round(rawLines)));
  const spacing: 'compact' | 'normal' | 'wide' =
    q.answerLineSpacing === 'compact' || q.answerLineSpacing === 'wide' ? q.answerLineSpacing : 'normal';
  const rawW = typeof q.answerLineWidthPct === 'number' && !Number.isNaN(q.answerLineWidthPct) ? q.answerLineWidthPct : 100;
  const widthPct = Math.max(30, Math.min(100, Math.round(rawW)));
  return { lines, spacing, widthPct };
}
