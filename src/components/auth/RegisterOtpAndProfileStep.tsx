import React from 'react';
import { BookOpen, CheckCircle2, Clock, GraduationCap, Mail, ShieldCheck } from 'lucide-react';
import { VIETNAMESE_UNIVERSITIES } from '../../data/academicInstitutions';
import { FormErrors, RegisterForm } from './registerHelpers';
import { RegisterInstitutionFields } from './RegisterInstitutionFields';

type UniversityOption = (typeof VIETNAMESE_UNIVERSITIES)[number];

export interface RegisterOtpAndProfileStepProps {
  registerStep: 2 | 3 | 4;
  setRegisterStep: (s: 1 | 2 | 3 | 4) => void;
  form: RegisterForm;
  setField: (field: keyof RegisterForm, value: any) => void;
  setErrors: React.Dispatch<React.SetStateAction<FormErrors>>;
  primaryColor: string;
  allowRegistration: boolean;
  isLoading: boolean;
  registerOtp: string;
  setRegisterOtp: (v: string) => void;
  registerOtpInfo: string;
  registerResendTimer: number;
  studentCode: string;
  setStudentCode: (v: string) => void;
  isUnivDropdownOpen: boolean;
  setIsUnivDropdownOpen: React.Dispatch<React.SetStateAction<boolean>>;
  isCustomFaculty: boolean;
  setIsCustomFaculty: (v: boolean) => void;
  customFacultyText: string;
  setCustomFacultyText: (v: string) => void;
  univDropdownRef: React.RefObject<HTMLDivElement>;
  filteredUniversities: UniversityOption[];
  currentFaculties: string[];
  proofInputRef: React.RefObject<HTMLInputElement>;
  proofFileName: string;
  proofNote: string;
  setProofNote: (v: string) => void;
  pendingReason: string;
  onResendOtp: () => void;
  onVerifyOtpStep: (e: React.FormEvent) => void;
  onProofFileChange: (e: React.ChangeEvent<HTMLInputElement>) => void;
  onVerifyOtpAndRegister: (e: React.FormEvent) => void;
  onNavigateLogin: () => void;
}

export const RegisterOtpAndProfileStep: React.FC<RegisterOtpAndProfileStepProps> = ({
  registerStep,
  setRegisterStep,
  form,
  setField,
  setErrors,
  primaryColor,
  allowRegistration,
  isLoading,
  registerOtp,
  setRegisterOtp,
  registerOtpInfo,
  registerResendTimer,
  studentCode,
  setStudentCode,
  isUnivDropdownOpen,
  setIsUnivDropdownOpen,
  isCustomFaculty,
  setIsCustomFaculty,
  customFacultyText,
  setCustomFacultyText,
  univDropdownRef,
  filteredUniversities,
  currentFaculties,
  proofInputRef,
  proofFileName,
  proofNote,
  setProofNote,
  pendingReason,
  onResendOtp,
  onVerifyOtpStep,
  onProofFileChange,
  onVerifyOtpAndRegister,
  onNavigateLogin,
}) => {
  if (registerStep === 2) {
    return (
      <form onSubmit={onVerifyOtpStep} className="space-y-4" noValidate>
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
              onClick={onResendOtp}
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
          style={{ backgroundColor: primaryColor }}
          className="w-full flex items-center justify-center gap-2 py-2.5 rounded-xl font-bold text-sm text-white hover:brightness-95 transition-all shadow-sm disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
        >
          {isLoading ? (
            <>
              <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
              <span>Đang xác minh OTP...</span>
            </>
          ) : (
            <>
              <ShieldCheck className="w-4 h-4" />
              <span>Xác nhận OTP &amp; Chọn vai trò</span>
            </>
          )}
        </button>
      </form>
    );
  }

  if (registerStep === 3) {
    return (
      <form onSubmit={onVerifyOtpAndRegister} className="space-y-4" noValidate>
        <div className="space-y-2">
          <p className="text-xs font-bold text-slate-700">Chọn vai trò tài khoản của bạn:</p>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            <button
              type="button"
              data-testid="register-role-student-btn"
              onClick={() => {
                setField('role', 'student');
                setErrors({});
              }}
              className={`p-3 rounded-xl border-2 text-left transition-all cursor-pointer ${
                form.role === 'student'
                  ? 'border-[#008689] bg-teal-50/70 shadow-sm'
                  : 'border-slate-200 bg-white hover:border-slate-300'
              }`}
            >
              <div className="flex items-center justify-between gap-1.5">
                <BookOpen className="w-4 h-4 text-[#008689]" />
                <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-700 text-[10px] font-bold">
                  100% Free
                </span>
              </div>
              <div className="text-xs font-extrabold text-slate-900 mt-1.5">Học sinh / Sinh viên</div>
              <div className="text-[11px] text-slate-500 mt-0.5 leading-snug">
                Vào lớp ôn tập, thi thử, xem điểm &amp; hỏi Quanta Student AI.
              </div>
            </button>

            <button
              type="button"
              data-testid="register-role-lecturer-btn"
              onClick={() => {
                setField('role', 'lecturer');
                setErrors({});
              }}
              className={`p-3 rounded-xl border-2 text-left transition-all cursor-pointer ${
                form.role === 'lecturer'
                  ? 'border-[#008689] bg-teal-50/70 shadow-sm'
                  : 'border-slate-200 bg-white hover:border-slate-300'
              }`}
            >
              <div className="flex items-center justify-between gap-1.5">
                <GraduationCap className="w-4 h-4 text-[#008689]" />
                <span className="px-2 py-0.5 rounded-full bg-amber-100 text-amber-800 text-[10px] font-bold">
                  Duyệt minh chứng
                </span>
              </div>
              <div className="text-xs font-extrabold text-slate-900 mt-1.5">Giảng viên</div>
              <div className="text-[11px] text-slate-500 mt-0.5 leading-snug">
                Soạn đề AI, tạo nhóm thi thử (cần Admin duyệt minh chứng).
              </div>
            </button>
          </div>
        </div>

        {form.role === 'student' ? (
          <div className="p-3 rounded-xl bg-emerald-50/60 border border-emerald-200/80 space-y-2">
            <label className="block text-[11px] font-bold text-slate-700">
              Mã Học sinh / Sinh viên (tùy chọn)
            </label>
            <input
              data-testid="register-student-code-input"
              type="text"
              value={studentCode}
              onChange={(e) => setStudentCode(e.target.value)}
              placeholder="VD: 2251120001 (có thể bổ sung sau)"
              className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs text-slate-800 outline-none focus:border-[#008689]"
            />
            <p className="text-[11px] text-emerald-700">
              Tài khoản Học sinh / Sinh viên được kích hoạt ngay và sử dụng hoàn toàn miễn phí.
            </p>
          </div>
        ) : (
          <RegisterInstitutionFields
            form={form}
            setField={setField}
            isUnivDropdownOpen={isUnivDropdownOpen}
            setIsUnivDropdownOpen={setIsUnivDropdownOpen}
            isCustomFaculty={isCustomFaculty}
            setIsCustomFaculty={setIsCustomFaculty}
            customFacultyText={customFacultyText}
            setCustomFacultyText={setCustomFacultyText}
            univDropdownRef={univDropdownRef}
            filteredUniversities={filteredUniversities}
            currentFaculties={currentFaculties}
            proofInputRef={proofInputRef}
            proofFileName={proofFileName}
            proofNote={proofNote}
            setProofNote={setProofNote}
            onProofFileChange={onProofFileChange}
          />
        )}

        <button
          data-testid="register-final-submit-btn"
          type="submit"
          disabled={isLoading}
          style={{ backgroundColor: primaryColor }}
          className="w-full flex items-center justify-center gap-2 py-2.5 rounded-xl font-bold text-sm text-white hover:brightness-95 transition-all shadow-sm disabled:opacity-50 cursor-pointer"
        >
          {isLoading ? (
            <>
              <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
              <span>Đang khởi tạo tài khoản...</span>
            </>
          ) : (
            <>
              <CheckCircle2 className="w-4 h-4" />
              <span>
                {form.role === 'student'
                  ? 'Hoàn tất Đăng ký (HS/SV)'
                  : 'Gửi minh chứng & Đăng ký Giảng viên'}
              </span>
            </>
          )}
        </button>
      </form>
    );
  }

  return (
    <div className="p-4 rounded-2xl bg-amber-50/80 border border-amber-200 space-y-3 text-center">
      <div className="w-12 h-12 rounded-2xl bg-amber-100 text-amber-700 flex items-center justify-center mx-auto">
        <Clock className="w-6 h-6" />
      </div>
      <h3 className="text-sm font-extrabold text-slate-900">
        Hồ sơ Giảng viên đang chờ Admin phê duyệt
      </h3>
      <p className="text-xs text-slate-600 leading-relaxed">
        Hệ thống đã tiếp nhận minh chứng cho email <strong>{form.email.trim().toLowerCase()}</strong>.{' '}
        {pendingReason ? (
          <span className="block mt-1 text-amber-800 font-medium">{pendingReason}</span>
        ) : (
          'Bạn sẽ đăng nhập được ngay sau khi Ban Quản Trị duyệt hồ sơ.'
        )}
      </p>
      <button
        type="button"
        data-testid="register-pending-login-btn"
        onClick={onNavigateLogin}
        style={{ backgroundColor: primaryColor }}
        className="w-full py-2.5 rounded-xl text-white text-xs font-bold shadow-sm hover:brightness-95 cursor-pointer"
      >
        Quay về trang Đăng nhập
      </button>
    </div>
  );
};
