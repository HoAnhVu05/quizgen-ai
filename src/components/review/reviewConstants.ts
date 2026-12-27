import { BloomLevel, Question, QuestionStatus } from '../../types';

export const BLOOM_ORDER: BloomLevel[] = ['Nhận biết', 'Thông hiểu', 'Vận dụng', 'Phân tích'];

export const BLOOM_STYLE: Record<
  BloomLevel,
  { label: string; en: string; bg: string; color: string; border: string }
> = {
  'Nhận biết': {
    label: 'Nhận biết',
    en: 'Remember',
    bg: 'bg-sky-50',
    color: 'text-sky-700',
    border: 'border-sky-200',
  },
  'Thông hiểu': {
    label: 'Thông hiểu',
    en: 'Understand',
    bg: 'bg-[#e6f4f4]',
    color: 'text-[#008689]',
    border: 'border-[#b2d8d8]',
  },
  'Vận dụng': {
    label: 'Vận dụng',
    en: 'Apply',
    bg: 'bg-amber-50',
    color: 'text-amber-700',
    border: 'border-amber-200',
  },
  'Phân tích': {
    label: 'Phân tích',
    en: 'Analyze',
    bg: 'bg-rose-50',
    color: 'text-rose-700',
    border: 'border-rose-200',
  },
};

export interface GenAuditState {
  requestedCount: number;
  generatedCount: number;
  domainRequested?: string;
  effectiveDomain?: string;
  pedagogicalPromptProvided?: boolean;
  pedagogicalPromptSnippet?: string;
  availableImagesCount?: number;
  imagesUsedCount?: number;
  samplingMode?: string;
  sampledChaptersCount?: number;
  sampledChunksCount?: number;
  criticEnabled?: boolean;
  criticPassedCount?: number;
  criticFlaggedCount?: number;
  fallbackCount?: number;
  notices?: string[];
}

export function getReviewStatusBadgeMeta(status: QuestionStatus) {
  switch (status) {
    case 'approved':
    case 'locked_for_exam':
      return { label: 'Đã chốt vào Đề thi', className: 'bg-emerald-50 text-emerald-700 border-emerald-200', kind: 'approved' as const };
    case 'rejected':
      return { label: 'Đã loại bỏ', className: 'bg-rose-50 text-rose-700 border-rose-200', kind: 'rejected' as const };
    default:
      return { label: 'Chờ kiểm tra', className: 'bg-amber-50 text-amber-800 border-amber-200', kind: 'pending' as const };
  }
}

export const SAMPLE_REVIEW_QUESTIONS: Question[] = [
  {
    id: 'sample-q1',
    sourceChunkId: 'chunk-nlp-215',
    textbookName: 'GiaoTrinh_TriTueNhanTao_2026.pdf',
    chapter: 'Chương 4: Xử lý ngôn ngữ tự nhiên (NLP) & Kiến trúc Transformer',
    bloomLevel: 'Nhận biết',
    question: 'Thành phần cốt lõi tạo nên khả năng xử lý ngữ cảnh song song vượt trội của mô hình Transformer trong NLP là gì?',
    options: [
      { id: 'opt-a', label: 'A', text: 'Cơ chế tự chú ý đa đầu (Multi-Head Self-Attention Mechanism)' },
      { id: 'opt-b', label: 'B', text: 'Mạng nơ-ron hồi quy LSTM xử lý tuần tự từng bước thời gian' },
      { id: 'opt-c', label: 'C', text: 'Tầng tích chập 1 chiều (1D-CNN) với kích thước cửa sổ cố định' },
      { id: 'opt-d', label: 'D', text: 'Mô hình phân loại Naive Bayes kết hợp Bag-of-Words' },
    ],
    correctAnswerId: 'opt-a',
    explanation: 'Self-Attention tính toán mối tương quan giữa tất cả các từ trong câu đồng thời, loại bỏ điểm nghẽn tuần tự của RNN/LSTM.',
    confidenceScore: 0.98,
    status: 'pending',
    createdAt: '2026-11-16T10:00:00Z',
    hasFormula: false,
  },
  {
    id: 'sample-q2',
    sourceChunkId: 'chunk-micro-42',
    textbookName: 'GiaoTrinh_KinhTeViMo_2025.pdf',
    chapter: 'Chương 2: Lý thuyết Chi phí sản xuất & Cân bằng thị trường',
    bloomLevel: 'Vận dụng',
    question: 'Trong kinh tế vi mô, khi hàm tổng chi phí là $TC = 2Q^2 + 10Q + 50$, chi phí biên ($MC$) tại mức sản lượng $Q = 5$ bằng bao nhiêu?',
    options: [
      { id: 'opt-a', label: 'A', text: '$MC = 30$' },
      { id: 'opt-b', label: 'B', text: '$MC = 20$' },
      { id: 'opt-c', label: 'C', text: '$MC = 50$' },
      { id: 'opt-d', label: 'D', text: '$MC = 15$' },
    ],
    correctAnswerId: 'opt-a',
    explanation: 'Chi phí biên là đạo hàm bậc nhất của tổng chi phí: $MC = \\frac{d(TC)}{dQ} = 4Q + 10$. Với $Q = 5$, ta có $MC = 4(5) + 10 = 30$.',
    confidenceScore: 0.96,
    status: 'pending',
    createdAt: '2026-11-16T10:05:00Z',
    hasFormula: true,
  },
  {
    id: 'sample-q3',
    sourceChunkId: 'chunk-rag-218',
    textbookName: 'GiaoTrinh_TriTueNhanTao_2026.pdf',
    chapter: 'Chương 4: Xử lý ngôn ngữ tự nhiên (NLP) & Kiến trúc Transformer/RAG',
    bloomLevel: 'Thông hiểu',
    question: 'Kiến trúc RAG (Retrieval-Augmented Generation) giải quyết trực tiếp thách thức cốt tử nào của các mô hình ngôn ngữ lớn (LLM) trong giáo dục?',
    options: [
      { id: 'opt-a', label: 'A', text: 'Triệt tiêu hiện tượng ảo giác (Hallucination) và cung cấp minh chứng đối soát trích dẫn số trang chính xác từ giáo trình' },
      { id: 'opt-b', label: 'B', text: 'Cho phép mô hình chạy mà không cần bộ nhớ GPU' },
      { id: 'opt-c', label: 'C', text: 'Thay thế hoàn toàn quá trình tiền huấn luyện (Pre-training)' },
      { id: 'opt-d', label: 'D', text: 'Tự động dịch đề thi sang 50 ngôn ngữ khác nhau' },
    ],
    correctAnswerId: 'opt-a',
    explanation: 'RAG truy xuất các đoạn văn bản thực tế từ giáo trình làm căn cứ ngữ cảnh (Grounding), đảm bảo mỗi câu hỏi sinh ra đều có bằng chứng trang sách rõ ràng.',
    confidenceScore: 0.99,
    status: 'pending',
    createdAt: '2026-11-16T10:10:00Z',
    hasFormula: false,
  },
  {
    id: 'sample-q4',
    sourceChunkId: 'chunk-cobb-78',
    textbookName: 'GiaoTrinh_KinhTeViMo_2025.pdf',
    chapter: 'Chương 3: Lý thuyết Hành vi Doanh nghiệp & Sản xuất',
    bloomLevel: 'Phân tích',
    question: 'Khi phân tích hàm sản xuất Cobb-Douglas $Y = A \\cdot K^\\alpha \\cdot L^\\beta$, điều kiện nào sau đây thể hiện hiệu quả kinh tế tăng theo quy mô (Increasing Returns to Scale)?',
    options: [
      { id: 'opt-a', label: 'A', text: '$\\alpha + \\beta > 1$' },
      { id: 'opt-b', label: 'B', text: '$\\alpha + \\beta = 1$' },
      { id: 'opt-c', label: 'C', text: '$\\alpha + \\beta < 1$' },
      { id: 'opt-d', label: 'D', text: '$\\alpha = \\beta = 0$' },
    ],
    correctAnswerId: 'opt-a',
    explanation: 'Nếu $\\alpha + \\beta > 1$, khi tăng tất cả các yếu tố đầu vào lên $t$ lần ($t > 1$), sản lượng đầu ra sẽ tăng hơn $t$ lần, biểu thị hiệu quả tăng theo quy mô.',
    confidenceScore: 0.95,
    status: 'pending',
    createdAt: '2026-11-16T10:15:00Z',
    hasFormula: true,
  },
  {
    id: 'sample-q5',
    sourceChunkId: 'chunk-opt-94',
    textbookName: 'GiaoTrinh_TriTueNhanTao_2026.pdf',
    chapter: 'Chương 2: Học có giám sát & Thuật toán Tối ưu hóa',
    bloomLevel: 'Thông hiểu',
    question: 'Trong thuật toán Gradient Descent tối ưu hóa hàm mất mát, công thức cập nhật trọng số nào sau đây là chuẩn xác nhất?',
    options: [
      { id: 'opt-a', label: 'A', text: '$\\theta_{t+1} = \\theta_t - \\eta \\nabla J(\\theta_t)$ với $\\eta$ là tốc độ học (learning rate)' },
      { id: 'opt-b', label: 'B', text: '$\\theta_{t+1} = \\theta_t + \\eta \\nabla J(\\theta_t)$' },
      { id: 'opt-c', label: 'C', text: '$\\theta_{t+1} = \\frac{\\theta_t}{\\nabla J(\\theta_t)}$' },
      { id: 'opt-d', label: 'D', text: '$\\theta_{t+1} = \\theta_t \\cdot \\eta$' },
    ],
    correctAnswerId: 'opt-a',
    explanation: 'Gradient Descent di chuyển ngược hướng với vector đạo hàm riêng (gradient) để tìm điểm cực tiểu của hàm mất mát: $\\theta_{t+1} = \\theta_t - \\eta \\nabla J(\\theta_t)$.',
    confidenceScore: 0.97,
    status: 'pending',
    createdAt: '2026-11-16T10:20:00Z',
    hasFormula: true,
  },
];
