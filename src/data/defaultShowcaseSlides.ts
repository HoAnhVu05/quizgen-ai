import { API_BASE } from '../services/apiClient';

export type ShowcaseIconKey =
  | 'PlayCircle'
  | 'Sparkles'
  | 'BookOpen'
  | 'FileCheck2'
  | 'Users'
  | 'ShieldCheck'
  | 'Bot'
  | 'Layers';

export interface ShowcaseHighlightItem {
  label: string;
  detail: string;
}

export interface ShowcaseSlideConfig {
  id: string;
  badge: string;
  title: string;
  description: string;
  image: string;
  video?: string;
  iconKey: ShowcaseIconKey;
  highlights: ShowcaseHighlightItem[];
  footerNote: string;
  enabled?: boolean;
  durationSec?: number;
}

export const DEFAULT_SHOWCASE_SLIDES: ShowcaseSlideConfig[] = [
  {
    id: 'video-intro',
    badge: 'Video Giới thiệu · 30s',
    title: 'Toàn Cảnh Hệ Sinh Thái QuizGen AI Trong 30 Giây',
    description:
      'Xem nhanh quy trình khép kín từ tải giáo trình PDF, cấu hình ma trận Bloom, đối soát minh chứng RAG đến xuất 8 mã đề A4 kèm phiếu OMR.',
    image: '/showcase/ai-quiz.jpg',
    video: '/showcase/quizgen-intro-30s.mp4',
    iconKey: 'PlayCircle',
    highlights: [],
    footerNote: 'Tự động chuyển sang 5 trang tính năng chi tiết sau khi hết video 30s',
    enabled: true,
    durationSec: 30,
  },
  {
    id: 'ai-quiz',
    badge: 'Công nghệ AI Khảo thí',
    title: 'Sinh Đề Thi Chuẩn Ma Trận Bloom Chỉ Trong Vài Giây',
    description:
      'Tự động phân tích giáo trình, đề cương và tạo bộ câu hỏi đa dạng theo 6 mức độ nhận thức Bloom kèm đáp án và lời giải chi tiết.',
    image: '/showcase/ai-quiz.jpg',
    iconKey: 'Sparkles',
    highlights: [
      { label: '7 dạng câu hỏi chuẩn', detail: 'Trắc nghiệm, Đúng/Sai, Điền khuyết, Ghép nối, Tự luận...' },
      { label: 'Ma trận độ khó', detail: 'Tùy chỉnh tỷ lệ Nhận biết, Thông hiểu, Vận dụng linh hoạt' },
      { label: 'Kiểm soát công thức', detail: 'Hiển thị chuẩn LaTeX/KaTeX cho Toán, Lý, Hóa, Kỹ thuật' },
    ],
    footerNote: 'Tối ưu thời gian soạn đề lên đến 85% cho Giảng viên',
    enabled: true,
    durationSec: 5,
  },
  {
    id: 'rag-textbook',
    badge: 'Tri thức Học thuật',
    title: 'Kho Giáo Trình Số Hóa & Truy Xuất Ngữ Cảnh RAG',
    description:
      'Tải lên PDF hoặc Word, hệ thống tự động OCR, sửa lỗi font tiếng Việt cũ và đánh dấu Ngành, Khoa, Trường, Tác giả thông minh.',
    image: '/showcase/rag-textbook.jpg',
    iconKey: 'BookOpen',
    highlights: [
      { label: 'OCR & Sửa font 0 Token', detail: 'Khôi phục văn bản tiếng Việt từ tài liệu scan hoặc lỗi bảng mã' },
      { label: 'Phân loại học thuật', detail: 'Lọc nhanh giáo trình theo Trường, Khoa/Viện và Chuyên ngành' },
      { label: 'Trích dẫn chính xác', detail: 'Sinh câu hỏi bám sát từng chương mục trong giáo trình gốc' },
    ],
    footerNote: 'Đồng bộ trực tiếp với ChromaDB Vector Search tốc độ cao',
    enabled: true,
    durationSec: 5,
  },
  {
    id: 'exam-bank',
    badge: 'Quản lý Khảo thí',
    title: 'Ngân Hàng Câu Hỏi, Trộn Mã Đề & Xuất Phiếu OMR',
    description:
      'Tổ chức kho đề theo học phần, tự động hoán vị nhiều mã đề thi chống sao chép và xuất file in ấn chuyên nghiệp.',
    image: '/showcase/exam-bank.jpg',
    iconKey: 'FileCheck2',
    highlights: [
      { label: 'Trộn nhiều mã đề', detail: 'Hoán vị câu hỏi và đáp án tự động, xuất kèm bảng đáp án từng mã' },
      { label: 'Xuất Word / PDF / ZIP', detail: 'Định dạng chuẩn đề thi đại học, sẵn sàng in ấn ngay' },
      { label: 'Phiếu tô trắc nghiệm OMR', detail: 'Tích hợp phiếu trả lời chuẩn hóa cho chấm thi tự động' },
    ],
    footerNote: 'Hỗ trợ quy trình phê duyệt đề thi của Trưởng bộ môn',
    enabled: true,
    durationSec: 5,
  },
  {
    id: 'qgroup-forum',
    badge: 'Cộng đồng Giảng viên',
    title: 'Kết Nối Chuyên Môn, Chia Sẻ Học Liệu & Họp Nhóm',
    description:
      'Không gian trao đổi học thuật giữa các giảng viên cùng chuyên ngành, chia sẻ giáo trình chuẩn và thảo luận trực tuyến.',
    image: '/showcase/qgroup-forum.jpg',
    iconKey: 'Users',
    highlights: [
      { label: 'Hội nhóm Q-Group', detail: 'Nhắn tin thời gian thực, ghim thông báo và họp nhóm Huddle' },
      { label: 'Diễn đàn học thuật', detail: 'Chia sẻ kinh nghiệm ra đề, ngân hàng câu hỏi và tài liệu mở' },
      { label: 'Kiểm duyệt chuẩn hóa', detail: 'Nội dung chia sẻ công khai được rà soát đảm bảo chất lượng' },
    ],
    footerNote: 'Xây dựng cộng đồng giảng dạy số đồng bộ toàn trường',
    enabled: true,
    durationSec: 5,
  },
  {
    id: 'quanta-security',
    badge: 'Trợ lý & An toàn',
    title: 'Trợ Lý Ảo Quanta AI & Bảo Mật Đa Lớp 2FA',
    description:
      'Điều phối thao tác nhanh bằng ngôn ngữ tự nhiên cùng hệ thống bảo vệ tài khoản, nhật ký kiểm toán và quản lý hạn mức minh bạch.',
    image: '/showcase/quanta-security.jpg',
    iconKey: 'ShieldCheck',
    highlights: [
      { label: 'Bàn tay ảo Quanta', detail: 'Hỗ trợ tra cứu, hướng dẫn và thao tác giao diện thông minh' },
      { label: 'Xác thực 2FA qua Email', detail: 'Bảo vệ tài khoản quản trị và dữ liệu đề thi tuyệt đối' },
      { label: 'Giám sát minh bạch', detail: 'Theo dõi Token AI, phiên đăng nhập và nhật ký an ninh chi tiết' },
    ],
    footerNote: 'Kiến trúc Microservices ổn định, sẵn sàng mở rộng',
    enabled: true,
    durationSec: 5,
  },
];

export function resolveShowcaseMediaUrl(raw?: string): string {
  const val = (raw || '').trim();
  if (!val) return '';
  if (val.startsWith('/theme/showcase/media/')) {
    return `${API_BASE}${val}`;
  }
  return val;
}
