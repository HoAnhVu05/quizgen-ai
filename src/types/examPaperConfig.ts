/**
 * Cấu hình trình bày tờ đề, thứ tự phần, chế độ đảo câu hỏi & điểm số cho Bước 4 Studio.
 */

export type ShuffleMode = 'shuffle_all' | 'options_only' | 'keep_order';

export interface CustomExamPaperConfig {
  /** true = giữ nguyên thứ tự Phần tùy biến của giảng viên; false = tự động gom OMR (Phần I) trước Tự luận (Phần II) */
  customSectionOrder: boolean;
  /** Chế độ trộn khi sinh các mã đề 101..10N */
  shuffleMode: ShuffleMode;
  /** Tiêu đề banner Phần I tùy chỉnh (rỗng = mặc định) */
  part1Title?: string;
  /** Tiêu đề banner Phần II tùy chỉnh (rỗng = mặc định) */
  part2Title?: string;
  /** Ghi chú chân trang A4 (VD: "HẾT — Sinh viên được sử dụng tài liệu giấy") */
  footerNote?: string;
  /** Nhãn họ tên & MSSV tùy chỉnh */
  studentNameLabel?: string;
  studentIdLabel?: string;
  /** Nhãn hộp Mã đề (VD: "MÃ ĐỀ" hoặc "TEST CODE") */
  codeLabel?: string;
  /** Bật hiển thị điểm từng câu [X điểm] và tổng điểm đề thi */
  showPoints?: boolean;
}

export const DEFAULT_CUSTOM_PAPER_CONFIG: CustomExamPaperConfig = {
  customSectionOrder: false,
  shuffleMode: 'shuffle_all',
  part1Title: '',
  part2Title: '',
  footerNote: '',
  studentNameLabel: '',
  studentIdLabel: '',
  codeLabel: '',
  showPoints: false,
};
