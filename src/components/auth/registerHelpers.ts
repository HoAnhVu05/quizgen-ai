import { UserRole } from '../../types';

export interface RegisterForm {
  fullName: string;
  academicTitle: string;
  email: string;
  role: UserRole;
  faculty: string;
  university: string;
  password: string;
  confirmPassword: string;
}

export interface FormErrors {
  fullName?: string;
  academicTitle?: string;
  email?: string;
  university?: string;
  faculty?: string;
  password?: string;
  confirmPassword?: string;
  general?: string;
}

export const SYSTEM_DEFAULT_EMAILS = [
  'lecturer@vnu.edu.vn',
  'truongbomon@vnu.edu.vn',
  'admin.khaothi@vnu.edu.vn',
  'admin@ut.edu.vn',
];

export const VIETNAMESE_NAME_REGEX =
  /^[a-zA-ZÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚĂĐĨŨƠàáâãèéêìíòóôõùúăđĩũơƯĂẠẢẤẦẨẪẬẮẰẲẴẶẸẺẼỀỀỂưăạảấầẩẫậắằẳẵặẹẻẽềềểỄỆỈỊỌỎỐỒỔỖỘỚỜỞỠỢỤỦỨỪễệỉịọỏốồổỗộớờởỡợụủứừỬỮỰỲỴÝỶỸửữựỳỵýỷỹ\s]{3,50}$/;

export const STRICT_EMAIL_REGEX =
  /^[a-zA-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)+$/;

export function checkEmailAlreadyExists(emailToCheck: string): boolean {
  const normalized = emailToCheck.trim().toLowerCase();
  if (SYSTEM_DEFAULT_EMAILS.includes(normalized)) return true;
  try {
    const registered = JSON.parse(localStorage.getItem('quizgen_registered_users') || '[]');
    if (Array.isArray(registered)) {
      return registered.some((u: any) => (u.email || '').toLowerCase() === normalized);
    }
  } catch {
    // Ignored
  }
  return false;
}

export function getRegisterRoleLabel(role: UserRole): string {
  switch (role) {
    case 'student':
      return 'Học sinh / Sinh viên';
    case 'head_of_department':
      return 'Trưởng bộ môn';
    case 'admin':
      return 'Quản trị Khảo thi';
    default:
      return 'Giảng viên';
  }
}

export function validateRegisterStep1(
  form: RegisterForm,
  passwordCriteria: { minLength: boolean },
  isPasswordSecure: boolean
): FormErrors {
  const newErrors: FormErrors = {};
  const trimmedName = form.fullName.trim();
  const trimmedEmail = form.email.trim().toLowerCase();

  if (!trimmedName) {
    newErrors.fullName = 'Vui lòng nhập họ và tên của bạn.';
  } else if (trimmedName.split(/\s+/).length < 2) {
    newErrors.fullName = 'Vui lòng nhập đầy đủ cả Họ và Tên (tối thiểu 2 từ).';
  } else if (!VIETNAMESE_NAME_REGEX.test(trimmedName)) {
    newErrors.fullName = 'Họ và tên chỉ bao gồm chữ cái hợp lệ, không chứa số hay ký tự đặc biệt.';
  }

  if (!trimmedEmail) {
    newErrors.email = 'Vui lòng nhập email để nhận mã OTP.';
  } else if (!STRICT_EMAIL_REGEX.test(trimmedEmail)) {
    newErrors.email = 'Định dạng email không hợp lệ (ví dụ: ten@gmail.com).';
  } else if (checkEmailAlreadyExists(trimmedEmail)) {
    newErrors.email = 'Email này đã tồn tại trong hệ thống. Vui lòng chuyển sang Đăng nhập.';
  }

  if (!form.password) {
    newErrors.password = 'Vui lòng thiết lập mật khẩu bảo mật.';
  } else if (!passwordCriteria.minLength) {
    newErrors.password = 'Mật khẩu phải có tối thiểu 8 ký tự.';
  } else if (!isPasswordSecure) {
    newErrors.password = 'Mật khẩu chưa đáp ứng đủ 4 tiêu chí bảo mật bên dưới.';
  }

  if (!form.confirmPassword) {
    newErrors.confirmPassword = 'Vui lòng nhập lại mật khẩu để xác nhận.';
  } else if (form.password !== form.confirmPassword) {
    newErrors.confirmPassword = 'Mật khẩu xác nhận không khớp.';
  }

  return newErrors;
}
