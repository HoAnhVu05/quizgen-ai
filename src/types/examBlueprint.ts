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
  | 'TRUE_FALSE_GROUP'    // Trắc nghiệm Đúng/Sai 4 ý độc lập (Chuẩn Bộ GD&ĐT 2025)
  | 'GROUP_PASSAGE'       // Câu hỏi chùm theo Bài đọc hiểu / Đục lỗ Cloze (1)..(N) / Tình huống
  | 'SHORT_ANSWER'        // Trả lời ngắn / Điền số chốt đáp án, Điền từ & Viết lại câu ngắn
  | 'MATCHING'            // Ghép đôi / Nối cột A – Cột B tương ứng
  | 'ESSAY';              // Tự luận / Bài tập trình bày lời giải chi tiết + Thang điểm Rubric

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
}

export const QUESTION_TYPES_CATALOG: QuestionTypeMeta[] = [
  {
    type: 'SINGLE_CHOICE',
    label: 'Trắc nghiệm đơn (4 lựa chọn A, B, C, D)',
    shortDesc: 'Chọn 1 đáp án đúng (dùng cho cả lý thuyết, bài tập tính toán chọn ABCD, sắp xếp câu/đoạn văn ABCD).',
    iconName: 'CheckCircle2',
    badgeColor: 'bg-blue-100 text-blue-800 border-blue-200',
    recommendedSubjects: ['Mọi môn học', 'STEM', 'Kinh tế', 'Ngoại ngữ'],
  },
  {
    type: 'TRUE_FALSE_GROUP',
    label: 'Trắc nghiệm Đúng / Sai 4 ý (Bộ GD&ĐT 2025)',
    shortDesc: '1 đề dẫn kèm 4 nhận định a, b, c, d độc lập để thí sinh chọn Đúng hoặc Sai (chấm lũy tiến chuẩn 2025).',
    iconName: 'Scale',
    badgeColor: 'bg-emerald-100 text-emerald-800 border-emerald-200',
    recommendedSubjects: ['Toán', 'Lý', 'Hóa', 'Sinh', 'Sử', 'Địa', 'Tin học'],
  },
  {
    type: 'GROUP_PASSAGE',
    label: 'Chùm câu hỏi Bài đọc / Đục lỗ Cloze / Tình huống',
    shortDesc: '1 đoạn văn / ca bệnh / đoạn văn đục lỗ (1)...(N) dùng chung ở trên, dưới là chùm câu hỏi A, B, C, D.',
    iconName: 'BookOpen',
    badgeColor: 'bg-purple-100 text-purple-800 border-purple-200',
    recommendedSubjects: ['Tiếng Anh (Reading/Cloze)', 'Y Dược', 'Luật', 'Kinh tế'],
  },
  {
    type: 'SHORT_ANSWER',
    label: 'Trả lời ngắn / Điền số, Điền từ & Viết lại câu',
    shortDesc: 'Thí sinh tự điền 1 con số chốt (Phần III Bộ GD&ĐT 2025), điền từ khóa hoặc viết lại 1 câu ngắn.',
    iconName: 'Hash',
    badgeColor: 'bg-amber-100 text-amber-800 border-amber-200',
    recommendedSubjects: ['Toán/Lý/Hóa 2025', 'Tiếng Anh (Viết lại câu)', 'Kế toán'],
  },
  {
    type: 'MULTIPLE_RESPONSE',
    label: 'Trắc nghiệm nhiều ý đúng (Tổ hợp A/B/C/D chuẩn OMR)',
    shortDesc: 'Đề bài nêu nhiều nhận định (1), (2), (3), (4); 4 lựa chọn A, B, C, D là các tổ hợp để tô 1 ô tròn OMR chuẩn xác.',
    iconName: 'CheckSquare',
    badgeColor: 'bg-indigo-100 text-indigo-800 border-indigo-200',
    recommendedSubjects: ['Y Dược', 'CNTT', 'Luật học', 'Quản trị'],
  },
  {
    type: 'MATCHING',
    label: 'Ghép đôi / Nối cột tương ứng (Cột A – Cột B)',
    shortDesc: 'Nối khái niệm, công thức, thuật ngữ hoặc vế câu ở Cột A với nội dung tương ứng ở Cột B.',
    iconName: 'GitFork',
    badgeColor: 'bg-cyan-100 text-cyan-800 border-cyan-200',
    recommendedSubjects: ['Ngoại ngữ', 'Sinh học', 'Lịch sử', 'Công nghệ'],
  },
  {
    type: 'ESSAY',
    label: 'Tự luận / Bài tập trình bày lời giải (+ Rubric)',
    shortDesc: 'Thí sinh trình bày lời giải/bài viết chi tiết ra giấy; AI sinh kèm Đáp án mẫu & Thang điểm từng bước.',
    iconName: 'FileText',
    badgeColor: 'bg-rose-100 text-rose-800 border-rose-200',
    recommendedSubjects: ['Đại học (TN + TL)', 'Toán/Lý chuyên', 'Writing', 'Phân tích'],
  },
];

export interface ExamTemplatePreset {
  id: string;
  name: string;
  description: string;
  targetAudience: string;
  sections: Omit<ExamSection, 'id' | 'questions'>[];
}

export const EXAM_PRESETS: ExamTemplatePreset[] = [
  {
    id: 'preset_gd_dt_2025',
    name: 'Bộ GD&ĐT 2025 (KHTN / KHXH)',
    description: '18 TN đơn + 4 Đúng/Sai 4 ý + 6 Trả lời ngắn = Tròn 10.0 điểm.',
    targetAudience: 'Lý, Hóa, Sinh, Sử, Địa, Tin (THPT 2025)',
    sections: [
      {
        order: 1,
        title: 'PHẦN I: CÂU TRẮC NGHIỆM NHIỀU PHƯƠNG ÁN LỰA CHỌN',
        instruction: 'Thí sinh trả lời từ câu 1 đến câu 18. Mỗi câu hỏi chỉ chọn một phương án.',
        questionType: 'SINGLE_CHOICE',
        scorePerQuestion: 0.25,
        totalQuestions: 18,
      },
      {
        order: 2,
        title: 'PHẦN II: CÂU TRẮC NGHIỆM ĐÚNG / SAI',
        instruction: 'Thí sinh trả lời từ câu 19 đến câu 22. Trong mỗi ý a), b), c), d), thí sinh chọn Đúng hoặc Sai.',
        questionType: 'TRUE_FALSE_GROUP',
        scorePerQuestion: 1.0,
        totalQuestions: 4,
      },
      {
        order: 3,
        title: 'PHẦN III: CÂU TRẮC NGHIỆM TRẢ LỜI NGẮN',
        instruction: 'Thí sinh trả lời từ câu 23 đến câu 28. Chỉ ghi/tô kết quả số học cuối cùng vào phiếu.',
        questionType: 'SHORT_ANSWER',
        scorePerQuestion: 0.25,
        totalQuestions: 6,
      },
    ],
  },
  {
    id: 'preset_gd_dt_2025_math',
    name: 'Bộ GD&ĐT 2025 (THPT Toán học)',
    description: '12 TN đơn + 4 Đúng/Sai 4 ý + 6 Trả lời ngắn (0.5đ) = Tròn 10.0 điểm.',
    targetAudience: 'Toán học THPT Quốc gia 2025',
    sections: [
      {
        order: 1,
        title: 'PHẦN I: CÂU TRẮC NGHIỆM NHIỀU PHƯƠNG ÁN LỰA CHỌN',
        instruction: 'Thí sinh trả lời từ câu 1 đến câu 12. Mỗi câu hỏi thí sinh chỉ chọn một phương án.',
        questionType: 'SINGLE_CHOICE',
        scorePerQuestion: 0.25,
        totalQuestions: 12,
      },
      {
        order: 2,
        title: 'PHẦN II: CÂU TRẮC NGHIỆM ĐÚNG / SAI',
        instruction: 'Thí sinh trả lời từ câu 13 đến câu 16. Trong mỗi ý a), b), c), d), thí sinh chọn Đúng hoặc Sai.',
        questionType: 'TRUE_FALSE_GROUP',
        scorePerQuestion: 1.0,
        totalQuestions: 4,
      },
      {
        order: 3,
        title: 'PHẦN III: CÂU TRẮC NGHIỆM TRẢ LỜI NGẮN',
        instruction: 'Thí sinh trả lời từ câu 17 đến câu 22. Điền kết quả số học cuối cùng (tối đa 4 ký tự).',
        questionType: 'SHORT_ANSWER',
        scorePerQuestion: 0.5,
        totalQuestions: 6,
      },
    ],
  },
  {
    id: 'preset_university_hybrid',
    name: 'Đại học: Trắc nghiệm + Tự luận (6–4)',
    description: '24 TN đơn (6đ) + 2 Tự luận trình bày lời giải (4đ) = Tròn 10.0 điểm.',
    targetAudience: 'Đại học / Cao đẳng Kết hợp TN & Tự luận',
    sections: [
      {
        order: 1,
        title: 'PHẦN I: TRẮC NGHIỆM KHÁCH QUAN (6.0 ĐIỂM)',
        instruction: 'Thí sinh chọn 1 phương án chính xác nhất cho mỗi câu hỏi.',
        questionType: 'SINGLE_CHOICE',
        scorePerQuestion: 0.25,
        totalQuestions: 24,
      },
      {
        order: 2,
        title: 'PHẦN II: TỰ LUẬN TRÌNH BÀY LỜI GIẢI CHI TIẾT (4.0 ĐIỂM)',
        instruction: 'Thí sinh trình bày rõ các bước tính toán, lập luận và kết luận vào giấy thi.',
        questionType: 'ESSAY',
        scorePerQuestion: 2.0,
        totalQuestions: 2,
      },
    ],
  },
  {
    id: 'preset_language_vstep',
    name: 'Ngoại ngữ (Cloze + Reading + Writing)',
    description: '16 TN + 6 Đục lỗ Cloze + 6 Đọc hiểu + 4 Viết lại câu + 1 Viết luận = 10.0đ.',
    targetAudience: 'Tiếng Anh THPT / VSTEP / Ngoại ngữ chuyên',
    sections: [
      {
        order: 1,
        title: 'PART I: VOCABULARY, GRAMMAR & SENTENCE ARRANGEMENT',
        instruction: 'Choose the best option (A, B, C or D) to complete each sentence or dialogue.',
        questionType: 'SINGLE_CHOICE',
        scorePerQuestion: 0.25,
        totalQuestions: 16,
      },
      {
        order: 2,
        title: 'PART II: GUIDED CLOZE PASSAGE (ĐIỀN TỪ ĐOẠN VĂN)',
        instruction: 'Read the passage and choose the correct word/phrase (A, B, C or D) for each numbered blank.',
        questionType: 'GROUP_PASSAGE',
        clozeMode: true,
        scorePerQuestion: 0.25,
        totalQuestions: 6,
      },
      {
        order: 3,
        title: 'PART III: READING COMPREHENSION',
        instruction: 'Read the passage carefully and choose the best answer (A, B, C or D) for each question.',
        questionType: 'GROUP_PASSAGE',
        clozeMode: false,
        scorePerQuestion: 0.25,
        totalQuestions: 6,
      },
      {
        order: 4,
        title: 'PART IV: SENTENCE TRANSFORMATION / WORD ORDERING',
        instruction: 'Rewrite or arrange the words to make complete sentences without changing the meaning.',
        questionType: 'SHORT_ANSWER',
        scorePerQuestion: 0.25,
        totalQuestions: 4,
      },
      {
        order: 5,
        title: 'PART V: WRITING TASK (ESSAY)',
        instruction: 'Write a coherent paragraph/short essay (120–180 words) addressing the prompt below.',
        questionType: 'ESSAY',
        scorePerQuestion: 2.0,
        totalQuestions: 1,
      },
    ],
  },
  {
    id: 'preset_university_mcq',
    name: 'Đại học 100% Trắc nghiệm (40 câu)',
    description: '40 câu Trắc nghiệm 4 lựa chọn × 0.25đ = Tròn 10.0 điểm chuẩn đầu ra.',
    targetAudience: 'Mọi học phần Đại học thi 100% trắc nghiệm',
    sections: [
      {
        order: 1,
        title: 'PHẦN THI TRẮC NGHIỆM ĐÁNH GIÁ CHUẨN ĐẦU RA',
        instruction: 'Thí sinh chọn phương án chính xác nhất cho mỗi câu hỏi (tổng 40 câu).',
        questionType: 'SINGLE_CHOICE',
        scorePerQuestion: 0.25,
        totalQuestions: 40,
      },
    ],
  },
];
