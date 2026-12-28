import React from 'react';
import { AlertCircle } from 'lucide-react';
import { UserProfile } from '../types';
import { useTheme } from '../context/ThemeContext';
import { AuthSeasonalCardWave, AuthShowcasePanel } from './auth/AuthShowcasePanel';
import { useRegisterFlow } from './auth/useRegisterFlow';
import { RegisterStep1Form } from './auth/RegisterStep1Form';
import { RegisterOtpAndProfileStep } from './auth/RegisterOtpAndProfileStep';

interface RegisterScreenProps {
  onRegister: (user: UserProfile) => void;
  onNavigateLogin: () => void;
}

export const RegisterScreen: React.FC<RegisterScreenProps> = ({ onRegister, onNavigateLogin }) => {
  const { currentTheme, activeThemeId, brandLogoUrl } = useTheme();
  const flow = useRegisterFlow(onRegister);

  return (
    <div data-testid="register-main-screen" className="w-full min-h-full bg-[#f4f7f9] text-slate-800 flex flex-col justify-between selection:bg-[#008689]/20 selection:text-[#006d70] relative overflow-x-hidden">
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

      <div className="flex-1 flex items-center justify-center px-3 sm:px-6 py-4 sm:py-8 relative z-10">
        <div className="w-full max-w-6xl grid grid-cols-1 lg:grid-cols-12 gap-4 lg:gap-6 items-stretch">
          <div className="lg:col-span-7 flex order-2 lg:order-1">
            <AuthShowcasePanel
              accentColor={currentTheme.colors.primary}
              secondaryColor={currentTheme.colors.accent}
              seasonLabel={activeThemeId !== 'default' ? currentTheme.seasonLabel : undefined}
            />
          </div>

          <div className="lg:col-span-5 flex flex-col order-1 lg:order-2">
            {/* Card */}
            <div
              className="relative overflow-hidden w-full h-full flex-1 flex flex-col justify-start lg:justify-between rounded-2xl border bg-white/90 backdrop-blur-md px-4 py-5 sm:p-7 space-y-4 transition-all duration-500 [&>*:not([aria-hidden='true'])]:relative [&>*:not([aria-hidden='true'])]:z-10"
              style={{
                borderColor: `${currentTheme.colors.primary}30`,
                boxShadow: `0 12px 34px -14px ${currentTheme.colors.primary}35`,
              }}
            >
              <AuthSeasonalCardWave
                primaryColor={currentTheme.colors.primary}
                accentColor={currentTheme.colors.accent}
              />
              <div className="relative z-10 text-center pb-1 space-y-2">
                <div className="flex items-center justify-center gap-2.5">
                  <img
                    src={brandLogoUrl || '/logo.png'}
                    alt="QuizGen AI Logo"
                    className="w-10 h-10 object-contain shrink-0"
                  />
                  <span
                    className="text-lg font-extrabold tracking-tight uppercase"
                    style={{ color: currentTheme.colors.primary }}
                  >
                    QuizGen AI
                  </span>
                </div>
                <h2 className="text-base font-extrabold uppercase tracking-wide text-[#da1c2d]">
                  Tạo tài khoản mới
                </h2>
                <p className="text-[11px] text-slate-500">
                  Đăng ký tài khoản Học sinh / Sinh viên &amp; Giảng viên
                </p>
              </div>

              {!flow.allowRegistration && (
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

              {flow.errors.general && (
                <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-[#da1c2d] text-xs flex items-center gap-2">
                  <AlertCircle className="w-4 h-4 shrink-0 text-[#da1c2d]" />
                  <span>{flow.errors.general}</span>
                </div>
              )}

              {flow.registerStep === 1 ? (
                <RegisterStep1Form
                  form={flow.form}
                  setField={flow.setField}
                  errors={flow.errors}
                  primaryColor={currentTheme.colors.primary}
                  showPassword={flow.showPassword}
                  setShowPassword={flow.setShowPassword}
                  showConfirmPassword={flow.showConfirmPassword}
                  setShowConfirmPassword={flow.setShowConfirmPassword}
                  passwordCriteria={flow.passwordCriteria}
                  agreedToTerms={flow.agreedToTerms}
                  setAgreedToTerms={flow.setAgreedToTerms}
                  allowRegistration={flow.allowRegistration}
                  isLoading={flow.isLoading}
                  isPasswordSecure={flow.isPasswordSecure}
                  onSubmit={flow.handleRequestOtpStep}
                />
              ) : (
                <RegisterOtpAndProfileStep
                  registerStep={flow.registerStep}
                  setRegisterStep={flow.setRegisterStep}
                  form={flow.form}
                  setField={flow.setField}
                  setErrors={flow.setErrors}
                  primaryColor={currentTheme.colors.primary}
                  allowRegistration={flow.allowRegistration}
                  isLoading={flow.isLoading}
                  registerOtp={flow.registerOtp}
                  setRegisterOtp={flow.setRegisterOtp}
                  registerOtpInfo={flow.registerOtpInfo}
                  registerResendTimer={flow.registerResendTimer}
                  studentCode={flow.studentCode}
                  setStudentCode={flow.setStudentCode}
                  isUnivDropdownOpen={flow.isUnivDropdownOpen}
                  setIsUnivDropdownOpen={flow.setIsUnivDropdownOpen}
                  isCustomFaculty={flow.isCustomFaculty}
                  setIsCustomFaculty={flow.setIsCustomFaculty}
                  customFacultyText={flow.customFacultyText}
                  setCustomFacultyText={flow.setCustomFacultyText}
                  univDropdownRef={flow.univDropdownRef}
                  filteredUniversities={flow.filteredUniversities}
                  currentFaculties={flow.currentFaculties}
                  proofInputRef={flow.proofInputRef}
                  proofFileName={flow.proofFileName}
                  proofNote={flow.proofNote}
                  setProofNote={flow.setProofNote}
                  pendingReason={flow.pendingReason}
                  onResendOtp={() => { void flow.sendRegistrationOtp(); }}
                  onVerifyOtpStep={flow.handleVerifyOtpStep}
                  onProofFileChange={flow.handleProofFileChange}
                  onVerifyOtpAndRegister={flow.handleVerifyOtpAndRegister}
                  onNavigateLogin={onNavigateLogin}
                />
              )}

              <div className="text-center text-xs text-slate-500 pt-2 border-t border-slate-100">
                Đã có tài khoản?{' '}
                <button
                  type="button"
                  id="go-to-login-btn"
                  data-testid="register-go-login-btn"
                  onClick={onNavigateLogin}
                  style={{ color: currentTheme.colors.primary }}
                  className="font-bold hover:underline"
                >
                  Đăng nhập
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
