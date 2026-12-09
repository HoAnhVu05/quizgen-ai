import React, { useState, useMemo, useRef, useEffect } from 'react';
import {
  GraduationCap,
  Mail,
  Lock,
  Eye,
  EyeOff,
  User,
  Building2,
  Sparkles,
  ArrowRight,
  ShieldCheck,
  CheckCircle2,
  Award,
  UserCheck,
  AlertCircle,
  Check,
  School,
  FileCheck,
  ChevronDown,
  Search,
  Plus,
} from 'lucide-react';
import { UserProfile, UserRole } from '../types';
import { apiClient } from '../services/apiClient';
import {
  safeSerializeForStorage,
  sanitizeStorageText,
  sanitizeTokenString,
  sanitizeUserProfileForStorage,
} from '../utils/securitySanitizer';
import { normalizeAllowlistedAscii } from '../utils/safeStorageValue';
import { useTheme } from '../context/ThemeContext';
import { ThemeLogoBadge } from './ThemeStickers';
import { AuthShowcasePanel } from './auth/AuthShowcasePanel';
import {
  fetchPublicSystemConfig,
  getCachedSystemConfig,
  SYSTEM_CONFIG_EVENT,
  SystemOperationalConfig,
} from '../utils/systemConfig';
import {
  ACADEMIC_TITLES,
  VIETNAMESE_UNIVERSITIES,
  getFacultiesForUniversity,
} from '../data/academicInstitutions';

interface RegisterScreenProps {
  onRegister: (user: UserProfile) => void;
  onNavigateLogin: () => void;
}

interface RegisterForm {
  fullName: string;
  academicTitle: string;
  email: string;
  role: UserRole;
  faculty: string;
  university: string;
  password: string;
  confirmPassword: string;
}

interface FormErrors {
  fullName?: string;
  academicTitle?: string;
  email?: string;
  university?: string;
  faculty?: string;
  password?: string;
  confirmPassword?: string;
  general?: string;
}

const ROLES_OPTIONS: Array<{ id: UserRole; title: string; subtitle: string; icon: any }> = [
  { id: 'lecturer', title: 'Giảng viên', subtitle: 'Soạn đề & RAG tri thức', icon: GraduationCap },
  { id: 'head_of_department', title: 'Trưởng bộ môn', subtitle: 'Thẩm định & Duyệt ma trận đề thi', icon: Award },
];

const SYSTEM_DEFAULT_EMAILS = [
  'lecturer@vnu.edu.vn',
  'truongbomon@vnu.edu.vn',
  'admin.khaothi@vnu.edu.vn',
  'admin@ut.edu.vn',
];

// Regex kiểm tra tên tiếng Việt đầy đủ (chữ cái, dấu tiếng Việt, khoảng trắng, 3-50 ký tự)
const VIETNAMESE_NAME_REGEX =
  /^[a-zA-ZÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚĂĐĨŨƠàáâãèéêìíòóôõùúăđĩũơƯĂẠẢẤẦẨẪẬẮẰẲẴẶẸẺẼỀỀỂưăạảấầẩẫậắằẳẵặẹẻẽềềểỄỆỈỊỌỎỐỒỔỖỘỚỜỞỠỢỤỦỨỪễệỉịọỏốồổỗộớờởỡợụủứừỬỮỰỲỴÝỶỸửữựỳỵýỷỹ\s]{3,50}$/;

// Regex chuẩn RFC 5322 cho Email
const STRICT_EMAIL_REGEX =
  /^[a-zA-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)+$/;

export const RegisterScreen: React.FC<RegisterScreenProps> = ({ onRegister, onNavigateLogin }) => {
  const { currentTheme, activeThemeId } = useTheme();
  const [form, setForm] = useState<RegisterForm>({
    fullName: '',
    academicTitle: 'TS.',
    email: '',
    role: 'lecturer',
    university: '',
    faculty: '',
    password: '',
    confirmPassword: '',
  });

  const [isUnivDropdownOpen, setIsUnivDropdownOpen] = useState(false);
  const [isCustomFaculty, setIsCustomFaculty] = useState(false);
  const [customFacultyText, setCustomFacultyText] = useState('');
  const univDropdownRef = useRef<HTMLDivElement>(null);
  const [allowRegistration, setAllowRegistration] = useState<boolean>(() => {
    return getCachedSystemConfig().allow_registration;
  });

  useEffect(() => {
    let active = true;
    void fetchPublicSystemConfig().then((cfg) => {
      if (active) setAllowRegistration(cfg.allow_registration);
    });
    const onCfgUpdate = (e: Event) => {
      const detail = (e as CustomEvent<SystemOperationalConfig>).detail;
      if (detail && typeof detail.allow_registration === 'boolean') {
        setAllowRegistration(detail.allow_registration);
      }
    };
    window.addEventListener(SYSTEM_CONFIG_EVENT, onCfgUpdate);
    return () => {
      active = false;
      window.removeEventListener(SYSTEM_CONFIG_EVENT, onCfgUpdate);
    };
  }, []);

  // Đóng dropdown trường đại học khi click ngoài
  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (univDropdownRef.current && !univDropdownRef.current.contains(e.target as Node)) {
        setIsUnivDropdownOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  // Lọc danh sách trường đại học theo từ khóa nhập
  const filteredUniversities = useMemo(() => {
    const q = form.university.trim().toLowerCase();
    if (!q) return VIETNAMESE_UNIVERSITIES;
    return VIETNAMESE_UNIVERSITIES.filter(
      (u) =>
        u.name.toLowerCase().includes(q) ||
        u.shortName.toLowerCase().includes(q)
    );
  }, [form.university]);

  // Danh sách khoa hiện tại theo trường đại học đang chọn
  const currentFaculties = useMemo(() => {
    return getFacultiesForUniversity(form.university);
  }, [form.university]);

  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [errors, setErrors] = useState<FormErrors>({});
  const [agreedToTerms, setAgreedToTerms] = useState(false);
  const [registerStep, setRegisterStep] = useState<1 | 2>(1);
  const [registerOtp, setRegisterOtp] = useState('');
  const [registerOtpInfo, setRegisterOtpInfo] = useState('');
  const [registerResendTimer, setRegisterResendTimer] = useState(0);

  useEffect(() => {
    if (registerResendTimer <= 0) return;
    const t = setTimeout(() => setRegisterResendTimer((v) => Math.max(0, v - 1)), 1000);
    return () => clearTimeout(t);
  }, [registerResendTimer]);

  // ─── 4 Tiêu chí mật khẩu bảo mật học thuật ──────────────────────────────
  const passwordCriteria = useMemo(() => {
    const pw = form.password;
    return {
      minLength: pw.length >= 8,
      hasUpper: /[A-Z]/.test(pw),
      hasNumber: /[0-9]/.test(pw),
      hasSpecial: /[!@#$%^&*()_+\-=[\]{};':"\\|,.<>/?]/.test(pw),
    };
  }, [form.password]);

  const passwordScore = useMemo(() => {
    let score = 0;
    if (passwordCriteria.minLength) score++;
    if (passwordCriteria.hasUpper) score++;
    if (passwordCriteria.hasNumber) score++;
    if (passwordCriteria.hasSpecial) score++;
    return score;
  }, [passwordCriteria]);

  const isPasswordSecure = passwordScore === 4;

  const isAcademicEmail = useMemo(() => {
    return /\.(edu\.vn|edu|ac\.vn)$/i.test(form.email.trim());
  }, [form.email]);

  const setField = (field: keyof RegisterForm, value: any) => {
    setForm((p) => ({ ...p, [field]: value }));
    setErrors((p) => ({ ...p, [field]: undefined, general: undefined }));
  };

  // ─── Hàm kiểm tra trùng lặp Email trong Local Storage & Danh sách hệ thống ───
  const checkEmailAlreadyExists = (emailToCheck: string): boolean => {
    const normalized = emailToCheck.trim().toLowerCase();
    if (SYSTEM_DEFAULT_EMAILS.includes(normalized)) {
      return true;
    }
    try {
      const registered = JSON.parse(localStorage.getItem('quizgen_registered_users') || '[]');
      if (Array.isArray(registered)) {
        return registered.some((u: any) => (u.email || '').toLowerCase() === normalized);
      }
    } catch {
      // Ignored
    }
    return false;
  };

  const validate = (): boolean => {
    const newErrors: FormErrors = {};
    const trimmedName = form.fullName.trim();
    const trimmedEmail = form.email.trim().toLowerCase();

    // 1. Kiểm tra Họ và Tên
    if (!trimmedName) {
      newErrors.fullName = 'Vui lòng nhập họ và tên của bạn.';
    } else if (trimmedName.split(/\s+/).length < 2) {
      newErrors.fullName = 'Vui lòng nhập đầy đủ cả Họ và Tên (tối thiểu 2 từ).';
    } else if (!VIETNAMESE_NAME_REGEX.test(trimmedName)) {
      newErrors.fullName = 'Họ và tên chỉ bao gồm chữ cái hợp lệ, không chứa số hay ký tự đặc biệt.';
    }

    // 2. Kiểm tra Email
    if (!trimmedEmail) {
      newErrors.email = 'Vui lòng nhập email học thuật / công tác.';
    } else if (!STRICT_EMAIL_REGEX.test(trimmedEmail)) {
      newErrors.email = 'Định dạng email không hợp lệ (ví dụ: canbo@vnu.edu.vn).';
    } else if (checkEmailAlreadyExists(trimmedEmail)) {
      newErrors.email = 'Email này đã tồn tại trong hệ thống. Vui lòng chuyển sang Đăng nhập.';
    }

    // 3. Kiểm tra Trường & Khoa
    if (!form.university) {
      newErrors.university = 'Vui lòng chọn cơ sở đào tạo / trường đại học.';
    }
    if (!form.faculty) {
      newErrors.faculty = 'Vui lòng chọn khoa hoặc đơn vị công tác.';
    }

    // 4. Kiểm tra Mật khẩu chặt chẽ
    if (!form.password) {
      newErrors.password = 'Vui lòng thiết lập mật khẩu bảo mật.';
    } else if (!passwordCriteria.minLength) {
      newErrors.password = 'Mật khẩu phải có tối thiểu 8 ký tự.';
    } else if (!isPasswordSecure) {
      newErrors.password = 'Mật khẩu chưa đáp ứng đủ 4 tiêu chí bảo mật bên dưới.';
    }

    // 5. Kiểm tra Xác nhận Mật khẩu
    if (!form.confirmPassword) {
      newErrors.confirmPassword = 'Vui lòng nhập lại mật khẩu để xác nhận.';
    } else if (form.password !== form.confirmPassword) {
      newErrors.confirmPassword = 'Mật khẩu xác nhận không khớp.';
    }

    setErrors(newErrors);
    return Object.keys(newErrors).length === 0;
  };

  const getRoleLabel = (role: UserRole) => {
    switch (role) {
      case 'head_of_department':
        return 'Trưởng bộ môn';
      case 'admin':
        return 'Quản trị Khảo thi';
      default:
        return 'Giảng viên';
    }
  };

  const sendRegistrationOtp = async (): Promise<boolean> => {
    if (!allowRegistration) {
      setErrors({
        general: 'Cổng đăng ký tự do hiện đang tạm khóa bởi Quản trị viên. Vui lòng liên hệ Ban Quản trị để được cấp tài khoản.',
      });
      return false;
    }
    if (!validate()) return false;

    if (!agreedToTerms) {
      setErrors((p) => ({
        ...p,
        general: 'Vui lòng tích xác nhận cam kết tuân thủ Quy chế Khảo thí và Bảo mật đề thi.',
      }));
      return false;
    }

    setIsLoading(true);
    setErrors({});
    setRegisterOtpInfo('');

    const normalizedEmail = form.email.trim().toLowerCase();
    try {
      const API_BASE = (import.meta as any).env?.VITE_API_BASE_URL || '/api/v1';
      const res = await fetch(`${API_BASE}/auth/register/send-otp`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          email: normalizedEmail,
          full_name: form.fullName.trim(),
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setErrors({ general: data?.detail || 'Không thể gửi mã OTP xác nhận về email này.' });
        setIsLoading(false);
        return false;
      }

      setRegisterOtp('');
      setRegisterStep(2);
      setRegisterResendTimer(60);
      setRegisterOtpInfo(data?.message || `Đã gửi mã OTP 6 chữ số về email ${normalizedEmail}.`);
      setIsLoading(false);
      return true;
    } catch {
      setErrors({ general: 'Không thể kết nối máy chủ xác thực để gửi mã OTP.' });
      setIsLoading(false);
      return false;
    }
  };

  const handleRequestOtpStep = async (e: React.FormEvent) => {
    e.preventDefault();
    await sendRegistrationOtp();
  };

  const handleVerifyOtpAndRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!allowRegistration) {
      setErrors({
        general: 'Cổng đăng ký tự do hiện đang tạm khóa bởi Quản trị viên. Vui lòng liên hệ Ban Quản trị để được cấp tài khoản.',
      });
      return;
    }
    const cleanOtp = registerOtp.trim();
    if (!/^\d{6}$/.test(cleanOtp)) {
      setErrors({ general: 'Vui lòng nhập đầy đủ mã xác nhận OTP gồm 6 chữ số đã gửi về email.' });
      return;
    }

    setIsLoading(true);
    setErrors({});

    const normalizedEmail = form.email.trim().toLowerCase();
    const newUser: UserProfile = {
      id: `usr-${form.role}-${Date.now().toString().slice(-4)}`,
      fullName: form.fullName.trim(),
      email: normalizedEmail,
      academicTitle: form.academicTitle,
      department: form.faculty,
      faculty: form.faculty,
      university: form.university,
      role: form.role,
      roleLabel: getRoleLabel(form.role),
    };

    try {
      const API_BASE = (import.meta as any).env?.VITE_API_BASE_URL || '/api/v1';
      const res = await fetch(`${API_BASE}/auth/register`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          email: normalizedEmail,
          password: form.password,
          full_name: newUser.fullName,
          academic_title: newUser.academicTitle,
          university: newUser.university,
          department: newUser.department,
          role: newUser.role,
          otp: cleanOtp,
        }),
      });

      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        setErrors({ general: errData.detail || 'Mã OTP không đúng hoặc không thể tạo tài khoản.' });
        setIsLoading(false);
        return;
      }

      const data = await res.json();
      if (data.id) {
        newUser.id = sanitizeStorageText(String(data.id), 128) || newUser.id;
      }
      const safeUser = sanitizeUserProfileForStorage({
        ...newUser,
        role: form.role,
        roleLabel: getRoleLabel(form.role),
        status: 'active',
      });
      if (data.access_token) {
        const safeAccessToken = normalizeAllowlistedAscii(
          sanitizeTokenString(data.access_token),
          4096
        );
        const safeRefreshToken = data.refresh_token
          ? normalizeAllowlistedAscii(sanitizeTokenString(data.refresh_token), 4096)
          : '';
        if (safeAccessToken) {
          apiClient.setTokens(safeAccessToken, safeRefreshToken || null);
        } else {
          apiClient.clearAuth();
        }
      } else {
        apiClient.clearAuth();
      }

      // 2. Đồng bộ metadata tài khoản đã đăng ký (không lưu mật khẩu thô)
      try {
        const existingUsers: Array<UserProfile> = JSON.parse(
          localStorage.getItem('quizgen_registered_users') || '[]'
        );
        const filtered = existingUsers.filter((u) => u.email.toLowerCase() !== normalizedEmail);
        filtered.push(safeUser);
        localStorage.setItem('quizgen_registered_users', JSON.stringify(filtered));
      } catch {}

      // Ghi log đăng ký tài khoản mới cho Admin Portal
      try {
        const logs = JSON.parse(localStorage.getItem('quizgen_security_audit_logs') || '[]');
        logs.unshift({
          id: `audit-${Date.now()}`,
          timestamp: new Date().toLocaleString('vi-VN'),
          actorEmail: safeUser.email,
          action: 'REGISTER_LECTURER_ACCOUNT',
          detail: `Đăng ký tài khoản Giảng viên mới (đã xác thực OTP email): ${safeUser.academicTitle} ${safeUser.fullName} (${safeUser.faculty})`,
          severity: 'info',
          ipAddress: '127.0.0.1',
        });
        localStorage.setItem('quizgen_security_audit_logs', JSON.stringify(logs.slice(0, 100)));
      } catch {}

      localStorage.setItem('quizgen_user', JSON.stringify(safeUser));
      setIsLoading(false);
      onRegister(safeUser);
    } catch (err: any) {
      setIsLoading(false);
      setErrors({ general: err?.message || 'Lỗi kết nối khi khởi tạo tài khoản.' });
    }
  };

  return (
    <div className="w-full min-h-full bg-[#f4f7f9] text-slate-800 flex flex-col justify-between selection:bg-[#008689]/20 selection:text-[#006d70] relative overflow-hidden">
      {/* Crisp Seasonal Background */}
      {currentTheme?.cardImage && (
        <div className="fixed inset-0 pointer-events-none select-none z-0 overflow-hidden" aria-hidden="true">
          <img
            src={currentTheme.cardImage}
            alt=""
            className="w-full h-full object-cover object-center opacity-75"
          />
          <div
            className="absolute inset-0"
            style={{
              background: 'radial-gradient(circle at center, rgba(244,247,249,0.28) 0%, rgba(244,247,249,0.16) 65%, rgba(244,247,249,0.08) 100%)',
            }}
          />
        </div>
      )}

      {/* Dynamic Seasonal Top Accent Bar */}
      <div
        className="h-1.5 w-full shrink-0 transition-all duration-300"
        style={{
          background: `linear-gradient(90deg, ${currentTheme.colors.primary}, ${currentTheme.colors.accent}, ${currentTheme.colors.primary})`
        }}
      />

      <div className="flex-1 flex items-center justify-center px-4 sm:px-6 py-8 relative z-10">
        <div className="w-full max-w-6xl grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch">
          <div className="lg:col-span-7 flex order-2 lg:order-1">
            <AuthShowcasePanel
              accentColor={currentTheme.colors.primary}
              seasonLabel={activeThemeId !== 'default' ? currentTheme.seasonLabel : undefined}
            />
          </div>

          <div className="lg:col-span-5 flex flex-col order-1 lg:order-2">
            <div className="w-full h-full flex flex-col space-y-5">
              {/* Clean Brand Header with Seasonal Accessories */}
              <div className="text-center space-y-1.5 shrink-0">
                <div className="relative inline-block mx-auto mb-1">
                  <img
                    src="/logo.jpg"
                    alt="QuizGen AI Logo"
                    className="w-12 h-12 rounded-2xl shadow-md object-cover border border-[#008689]/20"
                  />
                  <ThemeLogoBadge themeId={activeThemeId} />
                </div>
                <h1 className="text-lg font-extrabold text-[#008689] tracking-tight uppercase">
                  QuizGen AI
                </h1>
                <p className="text-xs text-slate-500">
                  Đăng ký tài khoản Giảng viên & Cán bộ Khảo thí
                </p>

                {/* Festive Greeting Banner if not default theme */}
                {activeThemeId !== 'default' && (
                  <div
                    className="inline-flex items-center gap-2 px-3 py-1 rounded-full text-xs font-bold border shadow-xs animate-in fade-in duration-300 mt-1"
                    style={{
                      backgroundColor: `${currentTheme.colors.primary}15`,
                      borderColor: `${currentTheme.colors.primary}40`,
                      color: currentTheme.colors.primary
                    }}
                  >
                    <span>{currentTheme.seasonLabel}</span>
                  </div>
                )}
              </div>

              {/* Card */}
              <div
                className="flex-1 flex flex-col justify-between rounded-2xl border border-slate-200/90 border-t-4 bg-white shadow-md p-4 sm:p-7 space-y-4 transition-all duration-300"
                style={{ borderTopColor: currentTheme.colors.primary }}
              >
            <div className="text-center border-b border-slate-100 pb-3">
              <h2 className="text-base font-extrabold uppercase tracking-wide text-[#da1c2d]">
                Tạo tài khoản mới
              </h2>
            </div>

            {!allowRegistration && (
              <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-300 text-rose-800 text-xs font-semibold flex items-start gap-2.5">
                <AlertCircle className="w-4 h-4 shrink-0 text-rose-600 mt-0.5" />
                <div>
                  <p className="font-bold">Cổng đăng ký tự do đang TẠM KHÓA</p>
                  <p className="text-[11px] font-normal text-rose-700 mt-0.5">
                    Quản trị viên đã đóng tính năng tự đăng ký. Tài khoản mới chỉ được cấp bởi Ban Quản trị hệ thống.
                  </p>
                </div>
              </div>
            )}

            {errors.general && (
              <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-[#da1c2d] text-xs flex items-center gap-2">
                <AlertCircle className="w-4 h-4 shrink-0 text-[#da1c2d]" />
                <span>{errors.general}</span>
              </div>
            )}

            {registerStep === 1 ? (
            <form onSubmit={handleRequestOtpStep} className="space-y-3.5" noValidate>
              {/* Loại tài khoản: Giảng viên (Mặc định cho người dùng) */}
              <div className="p-3 rounded-xl bg-[#e6f4f4] border border-[#008689]/30 flex items-center justify-between text-[#006d70]">
                <div className="flex items-center gap-2.5">
                  <div className="w-7 h-7 rounded-lg bg-[#008689] text-white flex items-center justify-center shrink-0">
                    <GraduationCap className="w-4 h-4" />
                  </div>
                  <div>
                    <p className="font-bold text-xs">Tài khoản Giảng viên Biên soạn & Xuất bản Đề thi</p>
                  </div>
                </div>
                <span className="text-[10px] font-semibold bg-white/90 text-[#006d70] border border-[#008689]/20 px-2 py-0.5 rounded-md shrink-0">
                  Mặc định
                </span>
              </div>

              {/* 2. Học vị & Họ tên */}
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 sm:gap-2.5">
                <div className="space-y-1">
                  <label className="text-xs font-semibold text-slate-700">Học vị / Học hàm</label>
                  <select
                    data-testid="register-academic-title-select"
                    value={form.academicTitle}
                    onChange={(e) => setField('academicTitle', e.target.value)}
                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-2.5 py-2.5 text-xs text-slate-900 outline-none focus:bg-white focus:border-[#008689] cursor-pointer"
                  >
                    {ACADEMIC_TITLES.map((t) => (
                      <option key={t.value} value={t.value} className="bg-white text-slate-900">
                        {t.label}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="sm:col-span-2 space-y-1">
                  <label className="text-xs font-semibold text-slate-700">Họ và tên</label>
                  <div className="relative">
                    <User className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                    <input
                      data-testid="register-fullname-input"
                      type="text"
                      value={form.fullName}
                      onChange={(e) => setField('fullName', e.target.value)}
                      placeholder="Nguyễn Văn An"
                      className={`w-full bg-slate-50 border rounded-xl pl-9 pr-3 py-2.5 text-xs text-slate-900 placeholder-slate-400 outline-none transition-all focus:bg-white ${
                        errors.fullName ? 'border-[#da1c2d]' : 'border-slate-200 focus:border-[#008689]'
                      }`}
                    />
                  </div>
                  {errors.fullName && (
                    <p className="text-[11px] text-[#da1c2d]">{errors.fullName}</p>
                  )}
                </div>
              </div>

              {/* 3. Email */}
              <div className="space-y-1">
                <label className="text-xs font-semibold text-slate-700">Email công tác</label>
                <div className="relative">
                  <Mail className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    data-testid="register-email-input"
                    type="email"
                    value={form.email}
                    onChange={(e) => setField('email', e.target.value)}
                    placeholder="giangvien@ut.edu.vn"
                    className={`w-full bg-slate-50 border rounded-xl pl-9 pr-3 py-2.5 text-xs text-slate-900 placeholder-slate-400 outline-none transition-all focus:bg-white ${
                      errors.email ? 'border-[#da1c2d]' : 'border-slate-200 focus:border-[#008689]'
                    }`}
                  />
                </div>
                {errors.email && (
                  <p className="text-[11px] text-[#da1c2d]">{errors.email}</p>
                )}
              </div>

              {/* 4. Trường & Khoa - Tự động gợi ý & cập nhật theo khoa */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                {/* Trường đại học - Searchable Combobox */}
                <div className="space-y-1 relative" ref={univDropdownRef}>
                  <div className="flex items-center justify-between">
                    <label className="text-xs font-semibold text-slate-700">Trường đại học</label>
                    <span className="text-[10px] text-slate-400">Gõ tên để lọc</span>
                  </div>
                  <div className="relative">
                    <School className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 z-10" />
                    <input
                      data-testid="register-university-input"
                      type="text"
                      value={form.university}
                      onFocus={() => setIsUnivDropdownOpen(true)}
                      onChange={(e) => {
                        const val = e.target.value;
                        setField('university', val);
                        setIsUnivDropdownOpen(true);
                        const newFaculties = getFacultiesForUniversity(val);
                        if (!newFaculties.includes(form.faculty)) {
                          setField('faculty', newFaculties[0] || 'Khoa Công nghệ Thông tin');
                        }
                      }}
                      placeholder="Nhập hoặc tìm tên trường..."
                      className={`w-full bg-slate-50 border rounded-xl pl-9 pr-7 py-2.5 text-xs text-slate-900 placeholder-slate-400 outline-none transition-all focus:bg-white ${
                        errors.university ? 'border-[#da1c2d]' : 'border-slate-200 focus:border-[#008689]'
                      }`}
                    />
                    <button
                      type="button"
                      data-testid="register-univ-dropdown-btn"
                      onClick={() => setIsUnivDropdownOpen((prev) => !prev)}
                      className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 p-0.5 cursor-pointer"
                    >
                      <ChevronDown className="w-3.5 h-3.5" />
                    </button>
                  </div>
                  {errors.university && (
                    <p className="text-[11px] text-[#da1c2d]">{errors.university}</p>
                  )}

                  {/* Dropdown danh sách gợi ý trường đại học */}
                  {isUnivDropdownOpen && (
                    <div className="absolute left-0 right-0 top-full mt-1 bg-white border border-slate-200 rounded-xl shadow-xl max-h-52 overflow-y-auto z-50 py-1 divide-y divide-slate-50 animate-fadeIn">
                      {filteredUniversities.length > 0 ? (
                        filteredUniversities.map((u, uIdx) => {
                          const isSelected = form.university === u.name;
                          return (
                            <button
                              key={u.id}
                              type="button"
                              data-testid={`register-univ-opt-btn-${u.id || uIdx}`}
                              onClick={() => {
                                setField('university', u.name);
                                setIsUnivDropdownOpen(false);
                                const newFaculties = u.faculties;
                                setField('faculty', newFaculties[0] || 'Khoa Công nghệ Thông tin');
                                setIsCustomFaculty(false);
                              }}
                              className={`w-full px-3 py-2 text-left text-xs transition-colors flex items-center justify-between hover:bg-[#e6f4f4]/60 cursor-pointer ${
                                isSelected ? 'bg-[#e6f4f4] text-[#006d70] font-bold' : 'text-slate-800'
                              }`}
                            >
                              <div className="min-w-0 pr-2">
                                <p className="truncate font-semibold text-xs">{u.name}</p>
                                <p className="text-[10px] text-slate-400 font-normal">
                                  {u.faculties.length} khoa / đơn vị
                                </p>
                              </div>
                              <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 shrink-0">
                                {u.shortName}
                              </span>
                            </button>
                          );
                        })
                      ) : (
                        <div className="px-3 py-2.5 text-xs text-slate-500 text-center">
                          <p className="font-semibold text-slate-700">Dùng: "{form.university}"</p>
                          <p className="text-[10px] text-slate-400 mt-0.5">
                            Trường chưa có trong danh mục mẫu, bạn vẫn có thể tiếp tục.
                          </p>
                        </div>
                      )}
                    </div>
                  )}
                </div>

                {/* Khoa / Đơn vị theo trường */}
                <div className="space-y-1">
                  <div className="flex items-center justify-between">
                    <label className="text-xs font-semibold text-slate-700">Khoa / Đơn vị</label>
                    <button
                      type="button"
                      data-testid="register-custom-faculty-toggle-btn"
                      onClick={() => {
                        setIsCustomFaculty(!isCustomFaculty);
                        if (!isCustomFaculty) {
                          setCustomFacultyText('');
                        }
                      }}
                      className="text-[10px] text-[#008689] hover:underline font-medium cursor-pointer"
                    >
                      {isCustomFaculty ? '← Chọn từ danh sách' : '+ Nhập khoa khác'}
                    </button>
                  </div>

                  {isCustomFaculty ? (
                    <div className="relative">
                      <Building2 className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                      <input
                        data-testid="register-custom-faculty-input"
                        type="text"
                        value={customFacultyText}
                        onChange={(e) => {
                          setCustomFacultyText(e.target.value);
                          setField('faculty', e.target.value);
                        }}
                        placeholder="Nhập tên Khoa / Viện / Bộ môn..."
                        className="w-full bg-slate-50 border border-slate-200 rounded-xl pl-9 pr-3 py-2.5 text-xs text-slate-900 placeholder-slate-400 outline-none focus:bg-white focus:border-[#008689]"
                        autoFocus
                      />
                    </div>
                  ) : (
                    <div className="relative">
                      <Building2 className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
                      <select
                        data-testid="register-faculty-select"
                        value={form.faculty}
                        onChange={(e) => {
                          const val = e.target.value;
                          if (val === '__custom__') {
                            setIsCustomFaculty(true);
                            setCustomFacultyText('');
                          } else {
                            setField('faculty', val);
                          }
                        }}
                        className="w-full bg-slate-50 border border-slate-200 rounded-xl pl-9 pr-3 py-2.5 text-xs text-slate-900 outline-none focus:bg-white focus:border-[#008689] cursor-pointer truncate"
                      >
                        {!form.faculty && (
                          <option value="" disabled className="text-slate-400">
                            -- Chọn Khoa / Đơn vị --
                          </option>
                        )}
                        {currentFaculties.map((f) => (
                          <option key={f} value={f} className="bg-white text-slate-900">
                            {f}
                          </option>
                        ))}
                        <option value="__custom__" className="text-[#008689] font-bold">
                          + Nhập Khoa / Đơn vị khác...
                        </option>
                      </select>
                    </div>
                  )}
                  {errors.faculty && (
                    <p className="text-[11px] text-[#da1c2d]">{errors.faculty}</p>
                  )}
                </div>
              </div>

              {/* 5. Mật khẩu & Xác nhận */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                <div className="space-y-1">
                  <label className="text-xs font-semibold text-slate-700">Mật khẩu</label>
                  <div className="relative">
                    <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                    <input
                      data-testid="register-password-input"
                      type={showPassword ? 'text' : 'password'}
                      value={form.password}
                      onChange={(e) => setField('password', e.target.value)}
                      placeholder="Tối thiểu 8 ký tự"
                      className={`w-full bg-slate-50 border rounded-xl pl-9 pr-9 py-2.5 text-xs text-slate-900 placeholder-slate-400 outline-none transition-all focus:bg-white ${
                        errors.password ? 'border-[#da1c2d]' : 'border-slate-200 focus:border-[#008689]'
                      }`}
                    />
                    <button
                      type="button"
                      data-testid="register-toggle-password-btn"
                      onClick={() => setShowPassword(!showPassword)}
                      className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
                    >
                      {showPassword ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
                    </button>
                  </div>
                </div>

                <div className="space-y-1">
                  <label className="text-xs font-semibold text-slate-700">Xác nhận mật khẩu</label>
                  <div className="relative">
                    <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                    <input
                      data-testid="register-confirm-password-input"
                      type={showConfirmPassword ? 'text' : 'password'}
                      value={form.confirmPassword}
                      onChange={(e) => setField('confirmPassword', e.target.value)}
                      placeholder="Nhập lại mật khẩu"
                      className={`w-full bg-slate-50 border rounded-xl pl-9 pr-9 py-2.5 text-xs text-slate-900 placeholder-slate-400 outline-none transition-all focus:bg-white ${
                        errors.confirmPassword
                          ? 'border-[#da1c2d]'
                          : form.confirmPassword && form.password === form.confirmPassword
                          ? 'border-emerald-500'
                          : 'border-slate-200 focus:border-[#008689]'
                      }`}
                    />
                    <button
                      type="button"
                      data-testid="register-toggle-confirm-password-btn"
                      onClick={() => setShowConfirmPassword(!showConfirmPassword)}
                      className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
                    >
                      {showConfirmPassword ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
                    </button>
                  </div>
                </div>
              </div>

              {/* Compact Password Criteria Pills */}
              <div className="flex flex-wrap items-center gap-1.5">
                {[
                  { ok: passwordCriteria.minLength, label: '≥ 8 ký tự' },
                  { ok: passwordCriteria.hasUpper, label: 'Chữ hoa (A-Z)' },
                  { ok: passwordCriteria.hasNumber, label: 'Chữ số (0-9)' },
                  { ok: passwordCriteria.hasSpecial, label: 'Ký tự đặc biệt' },
                ].map((item) => (
                  <span
                    key={item.label}
                    className={`px-2 py-0.5 rounded-md text-[10px] font-medium border transition-colors ${
                      item.ok
                        ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                        : 'bg-slate-50 text-slate-400 border-slate-200'
                    }`}
                  >
                    {item.ok ? '✓ ' : ''}
                    {item.label}
                  </span>
                ))}
              </div>

              {(errors.password || errors.confirmPassword) && (
                <p className="text-[11px] text-[#da1c2d]">
                  {errors.password || errors.confirmPassword}
                </p>
              )}

              {/* 6. Terms */}
              <label className="flex items-center gap-2 cursor-pointer pt-1">
                <input
                  data-testid="register-terms-checkbox"
                  type="checkbox"
                  checked={agreedToTerms}
                  onChange={(e) => setAgreedToTerms(e.target.checked)}
                  className="w-4 h-4 rounded border-slate-300 text-[#008689] accent-[#008689] cursor-pointer shrink-0"
                />
                <span className="text-xs text-slate-600">
                  Tôi đồng ý tuân thủ <strong className="text-[#008689]">Quy chế Khảo thí & Bảo mật Đề thi</strong>.
                </span>
              </label>

              {/* Submit Button */}
              <button
                id="register-submit-btn"
                data-testid="register-submit-btn"
                type="submit"
                disabled={!allowRegistration || isLoading || !agreedToTerms || !isPasswordSecure}
                className="w-full flex items-center justify-center gap-2 py-2.5 rounded-xl font-bold text-sm text-white bg-[#008689] hover:bg-[#006d70] transition-colors shadow-sm disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
              >
                {isLoading ? (
                  <>
                    <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                    <span>Đang gửi mã OTP...</span>
                  </>
                ) : (
                  <>
                    <span>Gửi mã OTP xác nhận &amp; Tiếp tục</span>
                    <ArrowRight className="w-4 h-4" />
                  </>
                )}
              </button>
            </form>
            ) : (
            <form onSubmit={handleVerifyOtpAndRegister} className="space-y-4" noValidate>
              <div className="p-3.5 rounded-xl bg-teal-50/90 border border-teal-200 flex items-start gap-2.5 text-teal-900">
                <Mail className="w-4 h-4 text-[#008689] shrink-0 mt-0.5" />
                <div className="text-xs leading-relaxed">
                  <p className="font-bold">Xác minh Email Đăng ký</p>
                  <p className="text-[11px] text-teal-800 mt-0.5">
                    {registerOtpInfo || `Mã OTP 6 chữ số đã được gửi tới ${form.email.trim().toLowerCase()}.`}{' '}
                    Vui lòng kiểm tra cả mục <strong>Hộp thư đến</strong>, <strong>Quảng cáo</strong> hoặc <strong>Thư rác (Spam)</strong>.
                  </p>
                </div>
              </div>

              <div className="space-y-1.5">
                <label className="text-xs font-bold text-slate-700">Mã xác nhận OTP (6 chữ số)</label>
                <input
                  data-testid="register-otp-input"
                  type="text"
                  inputMode="numeric"
                  autoFocus
                  maxLength={6}
                  value={registerOtp}
                  onChange={(e) => {
                    setRegisterOtp(e.target.value.replace(/\D/g, ''));
                    setErrors((p) => ({ ...p, general: undefined }));
                  }}
                  placeholder="• • • • • •"
                  className="w-full bg-slate-50 border-2 border-slate-200 rounded-xl px-4 py-3 text-center text-lg font-mono font-bold tracking-[0.5em] text-slate-900 outline-none focus:bg-white focus:border-[#008689]"
                />
                <div className="flex items-center justify-between text-[11px] pt-1">
                  <button
                    type="button"
                    data-testid="register-back-step-btn"
                    onClick={() => {
                      setRegisterStep(1);
                      setErrors({});
                    }}
                    className="text-slate-500 hover:text-slate-800 underline cursor-pointer"
                  >
                    Quay lại sửa thông tin
                  </button>
                  <button
                    type="button"
                    data-testid="register-resend-otp-btn"
                    disabled={registerResendTimer > 0 || isLoading}
                    onClick={() => { void sendRegistrationOtp(); }}
                    className="text-[#008689] font-semibold hover:underline disabled:opacity-50 cursor-pointer"
                  >
                    {registerResendTimer > 0 ? `Gửi lại OTP (${registerResendTimer}s)` : 'Gửi lại mã OTP'}
                  </button>
                </div>
              </div>

              <button
                data-testid="register-verify-submit-btn"
                type="submit"
                disabled={!allowRegistration || isLoading || registerOtp.trim().length !== 6}
                className="w-full flex items-center justify-center gap-2 py-2.5 rounded-xl font-bold text-sm text-white bg-[#008689] hover:bg-[#006d70] transition-colors shadow-sm disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
              >
                {isLoading ? (
                  <>
                    <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                    <span>Đang xác nhận &amp; tạo tài khoản...</span>
                  </>
                ) : (
                  <>
                    <ShieldCheck className="w-4 h-4" />
                    <span>Xác nhận OTP &amp; Tạo tài khoản</span>
                  </>
                )}
              </button>
            </form>
            )}

            <div className="text-center text-xs text-slate-500 pt-2 border-t border-slate-100">
              Đã có tài khoản?{' '}
              <button
                type="button"
                id="go-to-login-btn"
                data-testid="register-go-login-btn"
                onClick={onNavigateLogin}
                className="text-[#008689] font-bold hover:underline"
              >
                Đăng nhập
              </button>
            </div>
          </div>
            </div>
          </div>
        </div>
      </div>

      <footer className="py-3 text-center text-[11px] text-slate-400">
        © 2026 QuizGen AI
      </footer>
    </div>
  );
};
