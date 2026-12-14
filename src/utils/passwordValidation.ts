export interface PasswordCriteriaResult {
  minLength: boolean;
  hasUpper: boolean;
  hasNumber: boolean;
  hasSpecial: boolean;
}

export const PASSWORD_CRITERIA_LABELS: Array<{ key: keyof PasswordCriteriaResult; label: string }> = [
  { key: 'minLength', label: '≥ 8 ký tự' },
  { key: 'hasUpper', label: 'Chữ hoa (A-Z)' },
  { key: 'hasNumber', label: 'Chữ số (0-9)' },
  { key: 'hasSpecial', label: 'Ký tự đặc biệt' },
];

export const PASSWORD_COMPLEXITY_ERROR =
  'Mật khẩu phải có tối thiểu 8 ký tự, gồm chữ hoa (A-Z), chữ số (0-9) và ký tự đặc biệt.';

/**
 * Đánh giá 4 tiêu chí bảo mật mật khẩu dùng chung cho Đăng ký và Khôi phục mật khẩu.
 */
export function evaluatePasswordCriteria(password: string): PasswordCriteriaResult {
  const pw = password || '';
  return {
    minLength: pw.length >= 8,
    hasUpper: /[A-Z]/.test(pw),
    hasNumber: /[0-9]/.test(pw),
    hasSpecial: /[!@#$%^&*()_+\-=[\]{};':"\\|,.<>/?]/.test(pw),
  };
}

export function isPasswordStrong(password: string): boolean {
  const c = evaluatePasswordCriteria(password);
  return c.minLength && c.hasUpper && c.hasNumber && c.hasSpecial;
}
