import React, { useEffect, useMemo, useRef, useState } from 'react';
import { UserProfile } from '../../types';
import { evaluatePasswordCriteria } from '../../utils/passwordValidation';
import { apiClient } from '../../services/apiClient';
import {
  sanitizeStorageText,
  sanitizeTokenString,
  sanitizeUserProfileForStorage,
} from '../../utils/securitySanitizer';
import { normalizeAllowlistedAscii } from '../../utils/safeStorageValue';
import {
  fetchPublicSystemConfig,
  getCachedSystemConfig,
  SYSTEM_CONFIG_EVENT,
  SystemOperationalConfig,
} from '../../utils/systemConfig';
import {
  VIETNAMESE_UNIVERSITIES,
  getFacultiesForUniversity,
} from '../../data/academicInstitutions';
import {
  FormErrors,
  getRegisterRoleLabel,
  RegisterForm,
  validateRegisterStep1,
} from './registerHelpers';

export function useRegisterFlow(onRegister: (user: UserProfile) => void) {
  const [form, setForm] = useState<RegisterForm>({
    fullName: '',
    academicTitle: 'Sinh viên',
    email: '',
    role: 'student',
    university: '',
    faculty: '',
    password: '',
    confirmPassword: '',
  });

  const [isUnivDropdownOpen, setIsUnivDropdownOpen] = useState(false);
  const [isCustomFaculty, setIsCustomFaculty] = useState(false);
  const [customFacultyText, setCustomFacultyText] = useState('');
  const univDropdownRef = useRef<HTMLDivElement>(null);
  const [allowRegistration, setAllowRegistration] = useState<boolean>(
    () => getCachedSystemConfig().allow_registration
  );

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

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (univDropdownRef.current && !univDropdownRef.current.contains(e.target as Node)) {
        setIsUnivDropdownOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const filteredUniversities = useMemo(() => {
    const q = form.university.trim().toLowerCase();
    if (!q) return VIETNAMESE_UNIVERSITIES;
    return VIETNAMESE_UNIVERSITIES.filter(
      (u) => u.name.toLowerCase().includes(q) || u.shortName.toLowerCase().includes(q)
    );
  }, [form.university]);

  const currentFaculties = useMemo(() => getFacultiesForUniversity(form.university), [form.university]);

  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [errors, setErrors] = useState<FormErrors>({});
  const [agreedToTerms, setAgreedToTerms] = useState(false);
  const [registerStep, setRegisterStep] = useState<1 | 2 | 3 | 4>(1);
  const [registerOtp, setRegisterOtp] = useState('');
  const [registerOtpInfo, setRegisterOtpInfo] = useState('');
  const [registerResendTimer, setRegisterResendTimer] = useState(0);
  const [studentCode, setStudentCode] = useState('');
  const [proofFileName, setProofFileName] = useState('');
  const [proofFileData, setProofFileData] = useState('');
  const [proofNote, setProofNote] = useState('');
  const [pendingReason, setPendingReason] = useState('');
  const proofInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (registerResendTimer <= 0) return;
    const t = setTimeout(() => setRegisterResendTimer((v) => Math.max(0, v - 1)), 1000);
    return () => clearTimeout(t);
  }, [registerResendTimer]);

  const passwordCriteria = useMemo(() => evaluatePasswordCriteria(form.password), [form.password]);
  const passwordScore = useMemo(() => {
    let score = 0;
    if (passwordCriteria.minLength) score++;
    if (passwordCriteria.hasUpper) score++;
    if (passwordCriteria.hasNumber) score++;
    if (passwordCriteria.hasSpecial) score++;
    return score;
  }, [passwordCriteria]);
  const isPasswordSecure = passwordScore === 4;

  const setField = (field: keyof RegisterForm, value: any) => {
    setForm((p) => ({ ...p, [field]: value }));
    setErrors((p) => ({ ...p, [field]: undefined, general: undefined }));
  };

  const validate = (): boolean => {
    const newErrors = validateRegisterStep1(form, passwordCriteria, isPasswordSecure);
    setErrors(newErrors);
    return Object.keys(newErrors).length === 0;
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
        body: JSON.stringify({ email: normalizedEmail, full_name: form.fullName.trim() }),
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

  const handleVerifyOtpStep = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleanOtp = registerOtp.trim();
    if (!/^\d{6}$/.test(cleanOtp)) {
      setErrors({ general: 'Vui lòng nhập đầy đủ mã xác nhận OTP gồm 6 chữ số đã gửi về email.' });
      return;
    }
    setIsLoading(true);
    setErrors({});
    try {
      const API_BASE = (import.meta as any).env?.VITE_API_BASE_URL || '/api/v1';
      const res = await fetch(`${API_BASE}/auth/register/verify-otp`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: form.email.trim().toLowerCase(), otp: cleanOtp }),
      });
      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        setErrors({ general: errData.detail || 'Mã OTP không đúng hoặc đã hết hạn.' });
        setIsLoading(false);
        return;
      }
      setIsLoading(false);
      setRegisterStep(3);
    } catch {
      setIsLoading(false);
      setErrors({ general: 'Không thể kết nối máy chủ để xác minh OTP.' });
    }
  };

  const handleProofFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    if (file.size > 5 * 1024 * 1024) {
      setErrors({ general: 'Tệp minh chứng tối đa 5MB (PNG, JPG, WebP hoặc PDF).' });
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === 'string') {
        setProofFileData(reader.result);
        setProofFileName(file.name);
        setErrors((p) => ({ ...p, general: undefined }));
      }
    };
    reader.readAsDataURL(file);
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
      setErrors({ general: 'Mã OTP chưa hợp lệ. Vui lòng xác minh lại.' });
      return;
    }
    if (form.role === 'lecturer') {
      if (!form.university.trim() || !form.faculty.trim()) {
        setErrors({ general: 'Với vai trò Giảng viên, vui lòng chọn Trường đại học và Khoa / Đơn vị công tác.' });
        return;
      }
      if (!proofFileData && proofNote.trim().length < 5) {
        setErrors({ general: 'Với vai trò Giảng viên, vui lòng tải lên ảnh/PDF minh chứng công tác hoặc nhập thông tin xác minh.' });
        return;
      }
    }

    setIsLoading(true);
    setErrors({});
    const normalizedEmail = form.email.trim().toLowerCase();
    const effectiveTitle = form.role === 'student' ? 'Sinh viên' : (form.academicTitle || 'TS.');
    const newUser: UserProfile = {
      id: `usr-${form.role}-${Date.now().toString().slice(-4)}`,
      fullName: form.fullName.trim(),
      email: normalizedEmail,
      academicTitle: effectiveTitle,
      department: form.faculty,
      faculty: form.faculty,
      university: form.university,
      role: form.role,
      roleLabel: getRegisterRoleLabel(form.role),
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
          academic_title: effectiveTitle,
          university: newUser.university,
          department: newUser.department,
          role: newUser.role,
          otp: cleanOtp,
          student_code: studentCode.trim(),
          proof_file_data: form.role === 'lecturer' ? proofFileData : undefined,
          proof_file_name: form.role === 'lecturer' ? proofFileName : undefined,
          proof_note: form.role === 'lecturer' ? proofNote.trim() : undefined,
        }),
      });
      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        setErrors({ general: errData.detail || 'Mã OTP không đúng hoặc không thể tạo tài khoản.' });
        setIsLoading(false);
        return;
      }
      const data = await res.json();
      if (data.pending_approval || data.status === 'pending_approval') {
        setPendingReason(String(data?.ai_review?.reason || data?.message || ''));
        setIsLoading(false);
        setRegisterStep(4);
        return;
      }
      if (data.id) newUser.id = sanitizeStorageText(String(data.id), 128) || newUser.id;
      const safeUser = sanitizeUserProfileForStorage({
        ...newUser,
        role: form.role,
        roleLabel: getRegisterRoleLabel(form.role),
        status: 'active',
      });
      if (data.access_token) {
        const safeAccessToken = normalizeAllowlistedAscii(sanitizeTokenString(data.access_token), 4096);
        const safeRefreshToken = data.refresh_token ? normalizeAllowlistedAscii(sanitizeTokenString(data.refresh_token), 4096) : '';
        if (safeAccessToken) apiClient.setTokens(safeAccessToken, safeRefreshToken || null);
        else apiClient.clearAuth();
      } else {
        apiClient.clearAuth();
      }
      try {
        const existingUsers: Array<UserProfile> = JSON.parse(localStorage.getItem('quizgen_registered_users') || '[]');
        const filtered = existingUsers.filter((u) => u.email.toLowerCase() !== normalizedEmail);
        filtered.push(safeUser);
        localStorage.setItem('quizgen_registered_users', JSON.stringify(filtered));
      } catch {}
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

  return {
    form, setField,
    isUnivDropdownOpen, setIsUnivDropdownOpen,
    isCustomFaculty, setIsCustomFaculty,
    customFacultyText, setCustomFacultyText,
    univDropdownRef, allowRegistration,
    filteredUniversities, currentFaculties,
    showPassword, setShowPassword,
    showConfirmPassword, setShowConfirmPassword,
    isLoading, errors, setErrors,
    agreedToTerms, setAgreedToTerms,
    registerStep, setRegisterStep,
    registerOtp, setRegisterOtp,
    registerOtpInfo, registerResendTimer,
    studentCode, setStudentCode,
    proofFileName, proofNote, setProofNote,
    pendingReason, proofInputRef,
    passwordCriteria, isPasswordSecure,
    sendRegistrationOtp, handleRequestOtpStep, handleVerifyOtpStep,
    handleProofFileChange, handleVerifyOtpAndRegister,
  };
}
