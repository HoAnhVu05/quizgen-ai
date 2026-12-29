export type LegalPageKey = 'terms' | 'privacy' | 'refund';

export interface LegalSection {
  id: string;
  heading: string;
  paragraphs: string[];
  bullets?: string[];
  callout?: string;
}

export interface LegalDocument {
  key: LegalPageKey;
  tabLabel: string;
  title: string;
  subtitle: string;
  effectiveDate: string;
  sections: LegalSection[];
}

export const LEGAL_UPDATED_DATE = '29/12/2026';
export const LEGAL_SUPPORT_EMAIL = 'quizgen.ai.team@gmail.com';

export const LEGAL_TAB_ORDER: LegalPageKey[] = ['terms', 'privacy', 'refund'];

export const LEGAL_DOCUMENTS: Record<LegalPageKey, LegalDocument> = {
  terms: {
    key: 'terms',
    tabLabel: 'Điều khoản',
    title: 'Điều khoản sử dụng dịch vụ',
    subtitle: 'Quy định quyền lợi, trách nhiệm và tiêu chuẩn học thuật khi sử dụng nền tảng QuizGen AI.',
    effectiveDate: LEGAL_UPDATED_DATE,
    sections: [
      {
        id: 'scope',
        heading: '1. Phạm vi cung cấp dịch vụ',
        paragraphs: [
          'QuizGen AI là nền tảng khảo thí và hỗ trợ khởi tạo câu hỏi, đề thi trắc nghiệm ứng dụng công nghệ AI & RAG (Retrieval-Augmented Generation), phục vụ 3 nhóm đối tượng: Giảng viên/Trưởng bộ môn, Học sinh/Sinh viên và Quản trị viên đơn vị đào tạo.',
          'Bằng việc tạo tài khoản, đăng nhập bằng email/mật khẩu, Google OAuth 2.0 hoặc sử dụng các tính năng của hệ thống, người dùng đồng ý tuân thủ đầy đủ các điều khoản dưới đây.',
        ],
      },
      {
        id: 'account-and-content',
        heading: '2. Bảo mật tài khoản & quy định nội dung tải lên',
        paragraphs: [
          'Người dùng có trách nhiệm giữ bí mật thông tin đăng nhập, mật khẩu, mã OTP và không chia sẻ phiên làm việc cho người không có thẩm quyền. Mọi hoạt động phát sinh từ tài khoản đã xác thực được xem là do chủ tài khoản thực hiện.',
        ],
        bullets: [
          'Nghiêm cấm tải lên giáo trình, hình ảnh hoặc tệp tin chứa nội dung khiêu dâm (18+), bạo lực, kích động thù hận hoặc vi phạm pháp luật Việt Nam.',
          'Nghiêm cấm phát tán mã độc, tập lệnh tấn công, nội dung spam, quảng cáo rác hoặc thực hiện hành vi dò quét/tấn công hạ tầng QuizGen AI.',
          'Người dùng cam kết có quyền sử dụng hợp pháp đối với tài liệu, giáo trình và ngân hàng câu hỏi tải lên hệ thống; tôn trọng quyền sở hữu trí tuệ và bản quyền tác giả.',
        ],
      },
      {
        id: 'academic-disclaimer',
        heading: '3. Miễn trừ & trách nhiệm rà soát học thuật',
        paragraphs: [
          'Các câu hỏi trắc nghiệm, đáp án, giải thích, ma trận Bloom và gợi ý từ trợ lý AI Quanta chỉ mang tính chất hỗ trợ biên soạn. Mô hình AI có thể tồn tại sai sót về ngữ cảnh, công thức hoặc kiến thức chuyên ngành.',
        ],
        callout:
          'Giảng viên và người tổ chức khảo thí chịu trách nhiệm hoàn toàn trong việc rà soát, hiệu đính, kiểm duyệt tính chính xác học thuật và tính công bằng của câu hỏi/đề thi trước khi sử dụng để kiểm tra hoặc thi chính thức.',
      },
      {
        id: 'suspension-and-updates',
        heading: '4. Tạm ngưng, khóa tài khoản & cập nhật điều khoản',
        paragraphs: [
          'QuizGen AI có quyền cảnh báo, tạm ngưng hoặc khóa tài khoản vi phạm chính sách nội dung, lạm dụng tài nguyên hệ thống hoặc có dấu hiệu gian lận thanh toán/truy cập trái phép. Các tài khoản bị xử lý sẽ được thông báo lý do và có thể gửi yêu cầu hỗ trợ qua email chính thức.',
          'Điều khoản sử dụng có thể được cập nhật theo từng giai đoạn phát triển sản phẩm hoặc yêu cầu pháp lý mới. Phiên bản mới nhất luôn được công bố công khai tại đường dẫn /terms kèm ngày hiệu lực cập nhật.',
        ],
      },
    ],
  },
  privacy: {
    key: 'privacy',
    tabLabel: 'Bảo mật',
    title: 'Chính sách bảo mật dữ liệu cá nhân',
    subtitle: 'Minh bạch thu thập, xử lý, lưu trữ và bảo vệ quyền riêng tư theo Nghị định 13/2023/NĐ-CP.',
    effectiveDate: LEGAL_UPDATED_DATE,
    sections: [
      {
        id: 'data-collected',
        heading: '1. Danh mục dữ liệu cá nhân thu thập',
        paragraphs: [
          'Tuân thủ nguyên tắc tối thiểu hóa dữ liệu theo Nghị định 13/2023/NĐ-CP về bảo vệ dữ liệu cá nhân, QuizGen AI chỉ thu thập các thông tin cần thiết để vận hành dịch vụ:',
        ],
        bullets: [
          'Thông tin định danh cơ bản: họ và tên, địa chỉ email, vai trò (Giảng viên/Sinh viên/Quản trị), trường/khoa/bộ môn, mã định danh học thuật (nếu người dùng tự khai báo) và ảnh đại diện (nếu có).',
          'Dữ liệu học thuật do người dùng chủ động tạo hoặc tải lên: giáo trình PDF/DOCX, câu hỏi trắc nghiệm, đề thi, bài làm thi thử, nội dung trao đổi trong Q-Group hoặc Diễn đàn.',
          'Dữ liệu kỹ thuật & an ninh: thông tin phiên đăng nhập (JWT/refresh token đã băm), địa chỉ IP phục vụ chống tấn công/giới hạn tần suất, nhật ký thao tác hệ thống và trạng thái đơn hàng nâng cấp gói.',
        ],
      },
      {
        id: 'purposes',
        heading: '2. Mục đích xử lý dữ liệu',
        paragraphs: [
          'Dữ liệu được sử dụng đúng mục đích học thuật và vận hành kỹ thuật của nền tảng:',
        ],
        bullets: [
          'Xác thực danh tính, phân quyền truy cập theo vai trò (RBAC) và bảo vệ phiên làm việc an toàn.',
          'Phân tích giáo trình, lập chỉ mục RAG và sinh câu hỏi/đề thi theo yêu cầu trực tiếp của người dùng.',
          'Gửi mã OTP khôi phục mật khẩu, thông báo hệ thống và hóa đơn/chứng từ thanh toán điện tử.',
          'Kiểm duyệt nội dung vi phạm chính sách, ngăn chặn lạm dụng, khắc phục sự cố và hỗ trợ kỹ thuật.',
        ],
      },
      {
        id: 'third-party-processors',
        heading: '3. Đơn vị hạ tầng & bên xử lý thứ ba thực tế',
        paragraphs: [
          'Để đảm bảo độ ổn định, bảo mật và năng lực xử lý AI, QuizGen AI hợp tác với các nhà cung cấp hạ tầng uy tín sau:',
        ],
        bullets: [
          'Microsoft Azure: máy chủ ứng dụng và cơ sở dữ liệu PostgreSQL.',
          'Cloudflare Pages & Cloudflare R2: phân phối giao diện web, bảo vệ đường truyền và lưu trữ/sao lưu tệp ngoài trang (offsite backup).',
          'Google Gemini AI: xử lý suy luận ngôn ngữ/thị giác phục vụ bóc tách tài liệu và sinh câu hỏi theo yêu cầu người dùng.',
          'Google OAuth 2.0: cung cấp tùy chọn đăng nhập an toàn bằng tài khoản Google.',
          'PayOS VietQR: xử lý xác thực giao dịch chuyển khoản và webhook kích hoạt gói cước.',
        ],
      },
      {
        id: 'security-commitment',
        heading: '4. Cam kết bảo mật & không thương mại hóa dữ liệu',
        paragraphs: [
          'QuizGen AI cam kết tuyệt đối KHÔNG bán, cho thuê hoặc trao đổi dữ liệu cá nhân của người dùng cho bất kỳ đơn vị quảng cáo hay môi giới dữ liệu thứ ba nào.',
          'Toàn bộ kết nối giữa trình duyệt và máy chủ được mã hóa qua HTTPS/TLS; mật khẩu cục bộ được băm bằng Bcrypt; hệ thống áp dụng phân quyền theo vai trò (RBAC), chặn truy cập trái phép chéo tài khoản (IDOR) và lưu vết nhật ký an ninh.',
        ],
      },
      {
        id: 'user-rights',
        heading: '5. Quyền của chủ thể dữ liệu & tự xóa tài khoản',
        paragraphs: [
          'Theo Nghị định 13/2023/NĐ-CP, người dùng có quyền xem, chỉnh sửa thông tin cá nhân, tải về dữ liệu học thuật của mình, rút lại sự đồng ý xử lý hoặc yêu cầu xóa/ẩn danh tài khoản.',
        ],
        callout: `Người dùng có thể tự xóa vĩnh viễn tài khoản và ẩn danh toàn bộ PII ngay tại mục Hồ sơ cá nhân → Bảo mật (gọi API DELETE /api/v1/auth/me), hoặc gửi yêu cầu trực tiếp tới ${LEGAL_SUPPORT_EMAIL}.`,
      },
    ],
  },
  refund: {
    key: 'refund',
    tabLabel: 'Hoàn tiền',
    title: 'Chính sách thanh toán, hủy gói & hoàn tiền',
    subtitle: 'Quy trình thanh toán VietQR tự động, xử lý hết hạn gói và điều kiện hoàn tiền minh bạch.',
    effectiveDate: LEGAL_UPDATED_DATE,
    sections: [
      {
        id: 'payment-method',
        heading: '1. Phương thức thanh toán & kích hoạt tự động',
        paragraphs: [
          'QuizGen AI hỗ trợ thanh toán nâng cấp gói cước tự động 24/7 qua cổng PayOS VietQR (chuyển khoản ngân hàng trực tiếp về tài khoản thụ hưởng đã xác thực).',
          'Sau khi giao dịch chuyển khoản thành công và khớp nội dung/số tiền, hệ thống nhận Webhook bảo mật từ PayOS để kích hoạt gói cước tức thì (kể cả khi người dùng đóng trình duyệt ngay sau khi chuyển tiền) và gửi chứng từ thanh toán điện tử qua email đăng ký.',
        ],
      },
      {
        id: 'expiration-and-cancel',
        heading: '2. Gia hạn, hủy gói & bảo lưu dữ liệu khi hết hạn',
        paragraphs: [
          'Các gói cước hiện hành trên QuizGen AI không tự động trừ tiền định kỳ từ thẻ hoặc tài khoản ngân hàng. Người dùng chủ động chọn nâng cấp/gia hạn khi có nhu cầu.',
          'Khi gói cước hết hạn, tài khoản sẽ tự động chuyển về hạn mức của gói FREE. Toàn bộ giáo trình, ngân hàng câu hỏi và đề thi đã tạo trước đó vẫn được bảo lưu nguyên vẹn để người dùng tiếp tục quản lý.',
        ],
      },
      {
        id: 'refund-eligibility',
        heading: '3. Điều kiện & thời gian hoàn tiền',
        paragraphs: [
          'QuizGen AI tiếp nhận yêu cầu hoàn tiền trong vòng 7 ngày kể từ thời điểm giao dịch phát sinh đối với các trường hợp hợp lệ sau:',
        ],
        bullets: [
          'Lỗi kỹ thuật từ phía hệ thống QuizGen AI khiến gói cước không thể kích hoạt hoặc không sử dụng được và không thể khắc phục trong thời gian hợp lý.',
          'Thanh toán trùng lặp cho cùng một đơn hàng hoặc cùng một chu kỳ nâng cấp.',
          'Chuyển nhầm số tiền hoặc sai nội dung chuyển khoản dẫn đến giao dịch treo chưa được ghi nhận tự động.',
        ],
        callout:
          'Sau khi xác minh hợp lệ, khoản hoàn tiền sẽ được xử lý dự kiến trong 3–7 ngày làm việc và hoàn về đúng tài khoản ngân hàng gốc đã thực hiện giao dịch.',
      },
      {
        id: 'support-channel',
        heading: '4. Kênh tiếp nhận hỗ trợ & khiếu nại',
        paragraphs: [
          `Mọi yêu cầu đối soát giao dịch, hủy gói hoặc hoàn tiền vui lòng gửi kèm mã đơn hàng (#QZ...) và ảnh biên lai chuyển khoản tới email hỗ trợ chính thức: ${LEGAL_SUPPORT_EMAIL}.`,
        ],
      },
    ],
  },
};
