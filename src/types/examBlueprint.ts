/**
 * QuizGen AI - Universal Multi-Part Exam Blueprint & Assessment Types
 * Hỗ trợ đầy đủ 7 dạng câu hỏi chuẩn Quốc gia (Bộ GD&ĐT 2025, Đại học) & Quốc tế (QTI, VSTEP, IELTS, Bloom):
 * Trắc nghiệm đơn, Nhiều đáp án đúng, Đúng/Sai 4 ý, Bài đọc chùm / Đục lỗ Cloze,
 * Trả lời ngắn / Viết lại câu, Ghép đôi nối cột, Tự luận kèm Rubric chấm điểm.
 */

import { BloomLevel } from './index';

export type QuestionType =
  | 'SINGLE_CHOICE'       // Trắc nghiệm 4 lựa chọn chọn 1 đáp án đúng (lý thuyết, tính toán ABCD, sắp xếp ABCD)
  | 'MULTIPLE_RESPONSE'   // Trắc nghiệm nhiều phương án đúng (Chọn tất cả ý đúng)
  | 'TRUE_FALSE_GROUP'    // Đúng/Sai 4 ý độc lập (Tùy biến: OMR tổ hợp A-D, OMR Bộ GD 2025 Đ/S, hoặc Làm tay trên giấy)
  | 'GROUP_PASSAGE'       // Câu hỏi chùm theo Bài đọc hiểu / Đục lỗ Cloze (1)..(N) (Tùy biến: OMR A-D hoặc Tự điền/viết tay)
  | 'SHORT_ANSWER'        // Điền khuyết / Trả lời ngắn (Tùy biến: OMR A-D, Tự luận điền tay, hoặc Số 4 ký tự Bộ GD 2025)
  | 'MATCHING'            // Ghép đôi / Nối cột A – Cột B (Tùy biến: OMR tổ hợp A-D hoặc Nối cột trực tiếp trên giấy)
  | 'ESSAY';              // Tự luận / Bài tập trình bày lời giải chi tiết + Thang điểm Rubric

export type AnswerMode = 'MCQ_OMR' | 'OMR_2025' | 'WRITTEN';

export type ExamStandardMode = 'UNIVERSITY_ABCD' | 'THPT_2025' | 'GENERAL_PAPER';

export type PartNumberingMode = 'restart' | 'continuous';

export interface TrueFalseStatement {
  id: string;
  label: string;          // a, b, c, d
  text: string;           // Nội dung nhận định
  isCorrect: boolean;     // true = Đúng, false = Sai
  explanation?: string;   // Lời giải thích riêng cho ý này
}

export interface PassageData {
  id: string;
  title: string;          // Tiêu đề bài đọc hoặc tình huống (Case study)
  content: string;        // Toàn bộ nội dung văn bản bài đọc (hoặc đoạn văn đục lỗ (1) _____)
  isCloze?: boolean;      // true nếu là đoạn văn đục lỗ cần giữ nguyên thứ tự câu con (1) -> (N)
  hasImage?: boolean;
  imageUrl?: string;
  imageCaption?: string;
  audioUrl?: string;      // Tùy chọn file nghe âm thanh (cho môn Ngoại ngữ)
}

export interface MatchingPair {
  id: string;
  leftText: string;
  rightText: string;
}

export interface EssayRubricStep {
  id?: string;
  step: string;
  score: number;
}

export interface BloomRatioPct {
  nhanBiet: number;
  thongHieu: number;
  vanDung: number;
  phanTich: number;
}

export interface ExamSection {
  id: string;
  order: number;
  title: string;          // Ví dụ: "PHẦN I: TRẮC NGHIỆM ĐƠN"
  instruction: string;    // Lời dặn dò thí sinh
  questionType: QuestionType;
  answerMode?: AnswerMode; // Hình thức làm bài: 'MCQ_OMR' | 'OMR_2025' | 'WRITTEN'
  scorePerQuestion: number;
  totalQuestions: number;
  questions: any[];       // Danh sách câu hỏi thuộc phần này
  clozeMode?: boolean;    // Chế độ Đục lỗ (1)..(N) khi questionType === 'GROUP_PASSAGE'
  passageData?: PassageData;
  bloomDistribution?: BloomRatioPct | Partial<Record<BloomLevel, number>>;
}

export interface ExamBlueprint {
  id: string;
  title: string;
  subject: string;
  durationMinutes: number;
  totalScore: number;
  isCustom?: boolean;
  examStandard?: ExamStandardMode;
  partNumberingMode?: PartNumberingMode;
  includeOmrDefault?: boolean;
  defaultBloomRatio?: BloomRatioPct;
  sections: ExamSection[];
  createdAt?: string;
}

export const DEFAULT_BLOOM_RATIO_PCT: BloomRatioPct = {
  nhanBiet: 30,
  thongHieu: 40,
  vanDung: 20,
  phanTich: 10,
};

function readRatioPct(raw: any, fallback: BloomRatioPct): BloomRatioPct {
  if (!raw || typeof raw !== 'object') return fallback;
  const nb = Number(raw.nhanBiet ?? raw['Nhận biết'] ?? 0) || 0;
  const th = Number(raw.thongHieu ?? raw['Thông hiểu'] ?? 0) || 0;
  const vd = Number(raw.vanDung ?? raw['Vận dụng'] ?? 0) || 0;
  const pt = Number(raw.phanTich ?? raw['Phân tích'] ?? 0) || 0;
  const sum = nb + th + vd + pt;
  if (sum <= 0) return fallback;
  return { nhanBiet: nb, thongHieu: th, vanDung: vd, phanTich: pt };
}

/**
 * Tính tổng hợp số câu và % Bloom thực tế trên toàn bộ cấu trúc Blueprint
 * theo quy tắc: phần nào tùy chỉnh riêng thì dùng tỷ lệ riêng, còn lại dùng tỷ lệ mặc định.
 */
export function computeAggregateBlueprintBloom(
  sections: ExamSection[],
  defaultRatio: BloomRatioPct = DEFAULT_BLOOM_RATIO_PCT
): { counts: BloomRatioPct; percentages: BloomRatioPct; total: number } {
  const counts: BloomRatioPct = { nhanBiet: 0, thongHieu: 0, vanDung: 0, phanTich: 0 };
  let total = 0;

  for (const sec of sections || []) {
    const qCount = Math.max(0, Number(sec.totalQuestions || 0));
    if (qCount === 0) continue;
    total += qCount;
    const ratio = readRatioPct(sec.bloomDistribution, defaultRatio);
    const sumR = ratio.nhanBiet + ratio.thongHieu + ratio.vanDung + ratio.phanTich || 100;
    const keys: (keyof BloomRatioPct)[] = ['nhanBiet', 'thongHieu', 'vanDung', 'phanTich'];
    const rawVals: Record<keyof BloomRatioPct, number> = {
      nhanBiet: (ratio.nhanBiet / sumR) * qCount,
      thongHieu: (ratio.thongHieu / sumR) * qCount,
      vanDung: (ratio.vanDung / sumR) * qCount,
      phanTich: (ratio.phanTich / sumR) * qCount,
    };
    const floored: Record<keyof BloomRatioPct, number> = {
      nhanBiet: Math.floor(rawVals.nhanBiet),
      thongHieu: Math.floor(rawVals.thongHieu),
      vanDung: Math.floor(rawVals.vanDung),
      phanTich: Math.floor(rawVals.phanTich),
    };
    let rem = qCount - (floored.nhanBiet + floored.thongHieu + floored.vanDung + floored.phanTich);
    if (rem > 0) {
      const sorted = [...keys].sort((a, b) => (rawVals[b] - floored[b]) - (rawVals[a] - floored[a]));
      for (let i = 0; i < rem && i < sorted.length; i++) {
        floored[sorted[i]] += 1;
      }
    }
    for (const k of keys) {
      counts[k] += floored[k];
    }
  }

  const percentages: BloomRatioPct =
    total > 0
      ? {
          nhanBiet: Math.round((counts.nhanBiet / total) * 100),
          thongHieu: Math.round((counts.thongHieu / total) * 100),
          vanDung: Math.round((counts.vanDung / total) * 100),
          phanTich: Math.max(
            0,
            100 -
              Math.round((counts.nhanBiet / total) * 100) -
              Math.round((counts.thongHieu / total) * 100) -
              Math.round((counts.vanDung / total) * 100)
          ),
        }
      : { ...defaultRatio };

  return { counts, percentages, total };
}

export interface QuestionTypeMeta {
  type: QuestionType;
  label: string;
  shortDesc: string;
  iconName: string;
  badgeColor: string;
  recommendedSubjects: string[];
  supportedAnswerModes: AnswerMode[];
  defaultAnswerMode: AnswerMode;
}

export const QUESTION_TYPES_CATALOG: QuestionTypeMeta[] = [
  {
    type: 'SINGLE_CHOICE',
    label: 'Trắc nghiệm đơn (4 lựa chọn A, B, C, D)',
    shortDesc: 'Chọn 1 đáp án đúng (dùng cho cả lý thuyết, bài tập tính toán chọn ABCD, sắp xếp câu/đoạn văn ABCD).',
    iconName: 'CheckCircle2',
    badgeColor: 'bg-blue-100 text-blue-800 border-blue-200',
    recommendedSubjects: ['Mọi môn học', 'STEM', 'Kinh tế', 'Ngoại ngữ'],
    supportedAnswerModes: ['MCQ_OMR'],
    defaultAnswerMode: 'MCQ_OMR',
  },
  {
    type: 'TRUE_FALSE_GROUP',
    label: 'Đúng / Sai 4 ý (Tùy biến OMR / Giấy)',
    shortDesc: '1 đề dẫn kèm 4 nhận định a, b, c, d. Tùy chọn: Tô tổ hợp A–D, Tô Đ/S chuẩn Bộ GD 2025, hoặc Đánh dấu trên giấy.',
    iconName: 'Scale',
    badgeColor: 'bg-emerald-100 text-emerald-800 border-emerald-200',
    recommendedSubjects: ['Toán', 'Lý', 'Hóa', 'Sinh', 'Sử', 'Địa', 'Tiểu học/THCS'],
    supportedAnswerModes: ['MCQ_OMR', 'OMR_2025', 'WRITTEN'],
    defaultAnswerMode: 'OMR_2025',
  },
  {
    type: 'GROUP_PASSAGE',
    label: 'Chùm câu hỏi Bài đọc / Đục lỗ Cloze / Tình huống',
    shortDesc: '1 đoạn văn / ca bệnh / đoạn đục lỗ (1)..(N) dùng chung. Tùy chọn: Chọn A–D tô OMR hoặc Tự điền/trả lời viết tay.',
    iconName: 'BookOpen',
    badgeColor: 'bg-purple-100 text-purple-800 border-purple-200',
    recommendedSubjects: ['Tiếng Anh (Reading/Cloze)', 'Tiểu học (Đọc hiểu)', 'Y Dược', 'Luật'],
    supportedAnswerModes: ['MCQ_OMR', 'WRITTEN'],
    defaultAnswerMode: 'MCQ_OMR',
  },
  {
    type: 'SHORT_ANSWER',
    label: 'Trả lời ngắn / Điền khuyết (Tùy biến A–D / Điền tay)',
    shortDesc: 'Điền số, từ khóa hoặc viết lại câu ngắn. Tùy chọn: Có 4 đáp án A–D tô OMR, Tự luận ngắn điền giấy, hoặc Ô số 4 ký tự Bộ GD 2025.',
    iconName: 'Hash',
    badgeColor: 'bg-amber-100 text-amber-800 border-amber-200',
    recommendedSubjects: ['Toán/Lý/Hóa', 'Tiểu học/THCS', 'Tiếng Anh', 'Kế toán'],
    supportedAnswerModes: ['WRITTEN', 'MCQ_OMR', 'OMR_2025'],
    defaultAnswerMode: 'WRITTEN',
  },
  {
    type: 'MULTIPLE_RESPONSE',
    label: 'Nhiều ý đúng (Tổ hợp A–D / Giải thích)',
    shortDesc: 'Đề bài nêu các nhận định (1), (2), (3), (4). Hỗ trợ quy về 4 tổ hợp A–D chuẩn OMR hoặc liệt kê giải thích trên giấy.',
    iconName: 'CheckSquare',
    badgeColor: 'bg-indigo-100 text-indigo-800 border-indigo-200',
    recommendedSubjects: ['Y Dược', 'CNTT', 'Luật học', 'Quản trị'],
    supportedAnswerModes: ['MCQ_OMR', 'WRITTEN'],
    defaultAnswerMode: 'MCQ_OMR',
  },
  {
    type: 'MATCHING',
    label: 'Ghép đôi / Nối cột (Cột A – Cột B)',
    shortDesc: 'Nối khái niệm, công thức hoặc vế câu Cột A với Cột B. Tùy chọn: Chọn tổ hợp ghép đúng A–D (OMR) hoặc Nối/Điền trực tiếp trên giấy.',
    iconName: 'GitFork',
    badgeColor: 'bg-cyan-100 text-cyan-800 border-cyan-200',
    recommendedSubjects: ['Tiểu học/THCS', 'Ngoại ngữ', 'Sinh học', 'Lịch sử'],
    supportedAnswerModes: ['WRITTEN', 'MCQ_OMR'],
    defaultAnswerMode: 'WRITTEN',
  },
  {
    type: 'ESSAY',
    label: 'Tự luận / Bài tập trình bày lời giải (+ Rubric)',
    shortDesc: 'Thí sinh trình bày lời giải/bài viết chi tiết ra giấy; AI sinh kèm Đáp án mẫu & Thang điểm từng bước.',
    iconName: 'FileText',
    badgeColor: 'bg-rose-100 text-rose-800 border-rose-200',
    recommendedSubjects: ['Đại học (TN + TL)', 'Tập làm văn / Toán lời văn', 'Writing', 'Phân tích'],
    supportedAnswerModes: ['WRITTEN'],
    defaultAnswerMode: 'WRITTEN',
  },
];

export interface ExamTemplatePreset {
  id: string;
  name: string;
  description: string;
  targetAudience: string;
  examStandard: ExamStandardMode;
  includeOmrDefault?: boolean;
  sections: Omit<ExamSection, 'id' | 'questions'>[];
}

export const EXAM_PRESETS: ExamTemplatePreset[] = [
  {
    id: 'preset_gd_dt_2025',
    name: 'Bộ GD&ĐT 2025 (KHTN / KHXH)',
    description: '18 TN đơn + 4 Đúng/Sai 4 ý + 6 Điền số 4 ký tự = Tròn 10.0đ (OMR 2025).',
    targetAudience: 'Lý, Hóa, Sinh, Sử, Địa, Tin (THPT 2025)',
    examStandard: 'THPT_2025',
    includeOmrDefault: true,
    sections: [
      {
        order: 1,
        title: 'PHẦN I: CÂU TRẮC NGHIỆM NHIỀU PHƯƠNG ÁN LỰA CHỌN',
        instruction: 'Thí sinh trả lời từ câu 1 đến câu 18. Mỗi câu hỏi chỉ chọn một phương án A, B, C hoặc D.',
        questionType: 'SINGLE_CHOICE',
        answerMode: 'MCQ_OMR',
        scorePerQuestion: 0.25,
        totalQuestions: 18,
      },
      {
        order: 2,
        title: 'PHẦN II: CÂU TRẮC NGHIỆM ĐÚNG / SAI',
        instruction: 'Thí sinh trả lời từ câu 19 đến câu 22. Trong mỗi ý a), b), c), d), thí sinh tô Đúng hoặc Sai.',
        questionType: 'TRUE_FALSE_GROUP',
        answerMode: 'OMR_2025',
        scorePerQuestion: 1.0,
        totalQuestions: 4,
      },
      {
        order: 3,
        title: 'PHẦN III: CÂU TRẮC NGHIỆM TRẢ LỜI NGẮN (ĐIỀN SỐ)',
        instruction: 'Thí sinh trả lời từ câu 23 đến câu 28. Chỉ ghi/tô kết quả số học cuối cùng (tối đa 4 ký tự -, 0–9).',
        questionType: 'SHORT_ANSWER',
        answerMode: 'OMR_2025',
        scorePerQuestion: 0.25,
        totalQuestions: 6,
      },
    ],
  },
  {
    id: 'preset_gd_dt_2025_math',
    name: 'Bộ GD&ĐT 2025 (THPT Toán học)',
    description: '12 TN đơn + 4 Đúng/Sai 4 ý + 6 Điền số (0.5đ) = Tròn 10.0đ (OMR 2025).',
    targetAudience: 'Toán học THPT Quốc gia 2025',
    examStandard: 'THPT_2025',
    includeOmrDefault: true,
    sections: [
      {
        order: 1,
        title: 'PHẦN I: CÂU TRẮC NGHIỆM NHIỀU PHƯƠNG ÁN LỰA CHỌN',
        instruction: 'Thí sinh trả lời từ câu 1 đến câu 12. Mỗi câu hỏi thí sinh chỉ chọn một phương án.',
        questionType: 'SINGLE_CHOICE',
        answerMode: 'MCQ_OMR',
        scorePerQuestion: 0.25,
        totalQuestions: 12,
      },
      {
        order: 2,
        title: 'PHẦN II: CÂU TRẮC NGHIỆM ĐÚNG / SAI',
        instruction: 'Thí sinh trả lời từ câu 13 đến câu 16. Trong mỗi ý a), b), c), d), thí sinh chọn Đúng hoặc Sai.',
        questionType: 'TRUE_FALSE_GROUP',
        answerMode: 'OMR_2025',
        scorePerQuestion: 1.0,
        totalQuestions: 4,
      },
      {
        order: 3,
        title: 'PHẦN III: CÂU TRẮC NGHIỆM TRẢ LỜI NGẮN (ĐIỀN SỐ)',
        instruction: 'Thí sinh trả lời từ câu 17 đến câu 22. Điền kết quả số học cuối cùng (tối đa 4 ký tự).',
        questionType: 'SHORT_ANSWER',
        answerMode: 'OMR_2025',
        scorePerQuestion: 0.5,
        totalQuestions: 6,
      },
    ],
  },
  {
    id: 'preset_university_hybrid',
    name: 'Đại học / Phổ thông: OMR (A–D) + Tự luận (6–4)',
    description: 'Phần I: 24 TN (6.0đ, tô OMR A–D) + Phần II: 2 Tự luận (4.0đ, làm giấy) = 10.0đ.',
    targetAudience: 'Đại học / Cao đẳng / Kiểm tra học kỳ Kết hợp',
    examStandard: 'UNIVERSITY_ABCD',
    includeOmrDefault: true,
    sections: [
      {
        order: 1,
        title: 'PHẦN I: TRẮC NGHIỆM KHÁCH QUAN (6.0 ĐIỂM)',
        instruction: 'Thí sinh chọn 1 phương án A, B, C hoặc D chính xác nhất cho mỗi câu hỏi.',
        questionType: 'SINGLE_CHOICE',
        answerMode: 'MCQ_OMR',
        scorePerQuestion: 0.25,
        totalQuestions: 24,
      },
      {
        order: 2,
        title: 'PHẦN II: TỰ LUẬN TRÌNH BÀY LỜI GIẢI CHI TIẾT (4.0 ĐIỂM)',
        instruction: 'Thí sinh trình bày rõ các bước tính toán, lập luận và kết luận vào giấy thi.',
        questionType: 'ESSAY',
        answerMode: 'WRITTEN',
        scorePerQuestion: 2.0,
        totalQuestions: 2,
      },
    ],
  },
  {
    id: 'preset_primary_secondary_paper',
    name: 'Tiểu học / THCS: Làm trực tiếp trên giấy',
    description: '12 Khoanh tròn A–D (3đ) + 2 Nối cột (1đ) + 4 Điền khuyết (2đ) + 2 Tự luận (4đ) = 10.0đ.',
    targetAudience: 'Tiểu học (Lớp 1–5) & THCS làm trực tiếp trên đề thi',
    examStandard: 'GENERAL_PAPER',
    includeOmrDefault: false,
    sections: [
      {
        order: 1,
        title: 'PHẦN I: TRẮC NGHIỆM KHÁCH QUAN (KHOANH TRÒN A, B, C, D)',
        instruction: 'Khoanh tròn vào chữ cái đặt trước câu trả lời đúng nhất.',
        questionType: 'SINGLE_CHOICE',
        answerMode: 'MCQ_OMR',
        scorePerQuestion: 0.25,
        totalQuestions: 12,
      },
      {
        order: 2,
        title: 'PHẦN II: GHÉP ĐÔI / NỐI CỘT A – CỘT B',
        instruction: 'Nối mỗi nội dung ở Cột A với kết quả tương ứng ở Cột B (hoặc điền cặp ghép vào ô trống).',
        questionType: 'MATCHING',
        answerMode: 'WRITTEN',
        scorePerQuestion: 0.5,
        totalQuestions: 2,
      },
      {
        order: 3,
        title: 'PHẦN III: TỰ LUẬN NGẮN / ĐIỀN ĐÁP ÁN',
        instruction: 'Điền trực tiếp từ ngữ, con số hoặc câu trả lời ngắn vào chỗ trống trên đề thi.',
        questionType: 'SHORT_ANSWER',
        answerMode: 'WRITTEN',
        scorePerQuestion: 0.5,
        totalQuestions: 4,
      },
      {
        order: 4,
        title: 'PHẦN IV: TỰ LUẬN TRÌNH BÀY LỜI GIẢI / VIẾT ĐOẠN',
        instruction: 'Trình bày chi tiết bài làm vào phần dòng kẻ bên dưới.',
        questionType: 'ESSAY',
        answerMode: 'WRITTEN',
        scorePerQuestion: 2.0,
        totalQuestions: 2,
      },
    ],
  },
  {
    id: 'preset_language_vstep',
    name: 'Ngoại ngữ (Cloze + Reading ABCD + Viết câu + Essay)',
    description: '16 TN + 6 Đục lỗ + 6 Đọc hiểu (OMR A–D) + 4 Viết lại câu + 1 Essay = 10.0đ.',
    targetAudience: 'Tiếng Anh THPT / VSTEP / Ngoại ngữ chuyên',
    examStandard: 'UNIVERSITY_ABCD',
    includeOmrDefault: true,
    sections: [
      {
        order: 1,
        title: 'PART I: VOCABULARY, GRAMMAR & SENTENCE ARRANGEMENT',
        instruction: 'Choose the best option (A, B, C or D) to complete each sentence or dialogue.',
        questionType: 'SINGLE_CHOICE',
        answerMode: 'MCQ_OMR',
        scorePerQuestion: 0.25,
        totalQuestions: 16,
      },
      {
        order: 2,
        title: 'PART II: GUIDED CLOZE PASSAGE (ĐIỀN TỪ ĐOẠN VĂN)',
        instruction: 'Read the passage and choose the correct word/phrase (A, B, C or D) for each numbered blank.',
        questionType: 'GROUP_PASSAGE',
        answerMode: 'MCQ_OMR',
        clozeMode: true,
        scorePerQuestion: 0.25,
        totalQuestions: 6,
      },
      {
        order: 3,
        title: 'PART III: READING COMPREHENSION',
        instruction: 'Read the passage carefully and choose the best answer (A, B, C or D) for each question.',
        questionType: 'GROUP_PASSAGE',
        answerMode: 'MCQ_OMR',
        clozeMode: false,
        scorePerQuestion: 0.25,
        totalQuestions: 6,
      },
      {
        order: 4,
        title: 'PART IV: SENTENCE TRANSFORMATION / FILL IN THE BLANKS (WRITTEN)',
        instruction: 'Write your answer directly on the answer lines provided (NO A, B, C, D choices).',
        questionType: 'SHORT_ANSWER',
        answerMode: 'WRITTEN',
        scorePerQuestion: 0.25,
        totalQuestions: 4,
      },
      {
        order: 5,
        title: 'PART V: WRITING TASK (ESSAY)',
        instruction: 'Write a coherent paragraph/short essay (120–180 words) addressing the prompt below.',
        questionType: 'ESSAY',
        answerMode: 'WRITTEN',
        scorePerQuestion: 2.0,
        totalQuestions: 1,
      },
    ],
  },
  {
    id: 'preset_university_mcq',
    name: 'Đại học 100% Trắc nghiệm OMR (40 câu A–D)',
    description: '40 câu Trắc nghiệm 4 lựa chọn × 0.25đ = Tròn 10.0đ (1 kiểu phiếu OMR A–D).',
    targetAudience: 'Mọi học phần Đại học thi 100% trắc nghiệm',
    examStandard: 'UNIVERSITY_ABCD',
    includeOmrDefault: true,
    sections: [
      {
        order: 1,
        title: 'PHẦN THI TRẮC NGHIỆM ĐÁNH GIÁ CHUẨN ĐẦU RA',
        instruction: 'Thí sinh tô 1 phương án A, B, C hoặc D chính xác nhất cho mỗi câu hỏi (tổng 40 câu).',
        questionType: 'SINGLE_CHOICE',
        answerMode: 'MCQ_OMR',
        scorePerQuestion: 0.25,
        totalQuestions: 40,
      },
    ],
  },
  {
    id: 'preset_university_multi_omr',
    name: 'Đại học Y/Luật/CNTT: 100% OMR Đa dạng (A–D)',
    description: '20 TN đơn + 10 Nhiều ý đúng tổ hợp + 10 Tình huống đọc hiểu (Tất cả A–D) = 10.0đ.',
    targetAudience: 'Y Dược, Luật, CNTT, Kinh tế chấm máy OMR 100% A–D',
    examStandard: 'UNIVERSITY_ABCD',
    includeOmrDefault: true,
    sections: [
      {
        order: 1,
        title: 'PHẦN I: TRẮC NGHIỆM KIẾN THỨC CƠ BẢN (A–D)',
        instruction: 'Chọn 1 đáp án đúng nhất A, B, C hoặc D.',
        questionType: 'SINGLE_CHOICE',
        answerMode: 'MCQ_OMR',
        scorePerQuestion: 0.25,
        totalQuestions: 20,
      },
      {
        order: 2,
        title: 'PHẦN II: CÂU HỎI NHIỀU Ý ĐÚNG (CHỌN TỔ HỢP A–D)',
        instruction: 'Đánh giá các nhận định (1), (2), (3), (4) và chọn phương án tổ hợp A, B, C hoặc D đúng nhất.',
        questionType: 'MULTIPLE_RESPONSE',
        answerMode: 'MCQ_OMR',
        scorePerQuestion: 0.25,
        totalQuestions: 10,
      },
      {
        order: 3,
        title: 'PHẦN III: TÌNH HUỐNG CHUYÊN MÔN / CASE STUDY (A–D)',
        instruction: 'Đọc kỹ tình huống và trả lời chùm câu hỏi A, B, C, D bên dưới.',
        questionType: 'GROUP_PASSAGE',
        answerMode: 'MCQ_OMR',
        scorePerQuestion: 0.25,
        totalQuestions: 10,
      },
    ],
  },
];
