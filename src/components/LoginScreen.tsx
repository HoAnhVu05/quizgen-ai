import React from 'react';
import { UserProfile } from '../types';
import { useTheme } from '../context/ThemeContext';
import { AuthShowcasePanel } from './auth/AuthShowcasePanel';
import { LockedAccountSupportModal } from './auth/LockedAccountSupportModal';
import { LoginFormPanel } from './auth/LoginFormPanel';
import { LoginForgotPasswordModal } from './auth/LoginForgotPasswordModal';
import { LoginAdmin2FAModal } from './auth/LoginAdmin2FAModal';
import { LoginGoogleOnboardingModal } from './auth/LoginGoogleOnboardingModal';
import { useLoginFlow } from './auth/useLoginFlow';
import { navigateToLegalPage } from './legal/legalRoute';

declare global {
  interface Window {
    google?: {
      accounts?: {
        oauth2?: {
          initTokenClient: (config: {
            client_id: string;
            scope: string;
            prompt?: string;
            callback: (response: {
              access_token?: string;
              error?: string;
              error_description?: string;
              expires_in?: number;
              scope?: string;
              token_type?: string;
            }) => void;
            error_callback?: (error: { type?: string; message?: string }) => void;
          }) => {
            requestAccessToken: (overrideConfig?: { prompt?: string }) => void;
          };
        };
      };
    };
  }
}

interface LoginScreenProps {
  onLogin: (user: UserProfile) => void;
  onNavigateRegister: () => void;
}

export const LoginScreen: React.FC<LoginScreenProps> = ({ onLogin, onNavigateRegister }) => {
  const { currentTheme, activeThemeId } = useTheme();
  const flow = useLoginFlow(onLogin);
  const { forgotAnd2FA, googleOAuth } = flow;

  return (
    <div className="w-full min-h-full bg-[#f4f7f9] text-slate-800 flex flex-col justify-between selection:bg-[#008689]/20 selection:text-[#006d70] relative overflow-x-hidden">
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

      {/* Two-Column Equal-Height Container: Showcase Left + Login Card Right */}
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
            <LoginFormPanel
              email={flow.email}
              setEmail={flow.setEmail}
              password={flow.password}
              setPassword={flow.setPassword}
              showPassword={flow.showPassword}
              setShowPassword={flow.setShowPassword}
              rememberMe={flow.rememberMe}
              setRememberMe={flow.setRememberMe}
              isLoading={flow.isLoading}
              isLocked={flow.isLocked}
              lockoutSeconds={flow.lockoutSeconds}
              failedAttempts={flow.failedAttempts}
              errors={flow.errors}
              setErrors={flow.setErrors}
              lockedAccountReason={flow.lockedAccountReason}
              onOpenUnlockSupport={() => flow.setShowUnlockSupportModal(true)}
              onOpenForgotPassword={() => forgotAnd2FA.openForgotPasswordModal(flow.email)}
              onSubmit={flow.handleSubmit}
              googleLoading={googleOAuth.googleLoading}
              googleError={googleOAuth.googleError}
              googlePopupBlocked={googleOAuth.googlePopupBlocked}
              activeGoogleClientId={googleOAuth.activeGoogleClientId}
              onStartGoogleOAuth={() => void googleOAuth.startGoogleOAuthFlow()}
              onRedirectGoogleOAuth={() => googleOAuth.redirectToGoogleOAuthPage()}
              onNavigateRegister={onNavigateRegister}
            />
          </div>
        </div>
      </div>

      <footer className="relative z-10 px-4 pb-3 pt-1 text-center text-[11px] text-slate-500">
        <div className="inline-flex flex-wrap items-center justify-center gap-x-3 gap-y-1">
          <a
            href="/terms"
            data-testid="login-legal-terms-link"
            onClick={(e) => { e.preventDefault(); navigateToLegalPage('terms'); }}
            className="hover:text-[#008689] font-medium transition-colors"
          >
            Điều khoản
          </a>
          <span className="text-slate-300" aria-hidden="true">·</span>
          <a
            href="/privacy"
            data-testid="login-legal-privacy-link"
            onClick={(e) => { e.preventDefault(); navigateToLegalPage('privacy'); }}
            className="hover:text-[#008689] font-medium transition-colors"
          >
            Bảo mật
          </a>
          <span className="text-slate-300" aria-hidden="true">·</span>
          <a
            href="/refund"
            data-testid="login-legal-refund-link"
            onClick={(e) => { e.preventDefault(); navigateToLegalPage('refund'); }}
            className="hover:text-[#008689] font-medium transition-colors"
          >
            Hoàn tiền
          </a>
          <span className="text-slate-300" aria-hidden="true">·</span>
          <span>Hỗ trợ: quizgen.ai.team@gmail.com</span>
        </div>
      </footer>

      <LoginForgotPasswordModal
        show={forgotAnd2FA.showForgotModal}
        forgotStep={forgotAnd2FA.forgotStep}
        setForgotStep={forgotAnd2FA.setForgotStep}
        forgotEmail={forgotAnd2FA.forgotEmail}
        setForgotEmail={forgotAnd2FA.setForgotEmail}
        forgotOtp={forgotAnd2FA.forgotOtp}
        setForgotOtp={forgotAnd2FA.setForgotOtp}
        forgotNewPass={forgotAnd2FA.forgotNewPass}
        setForgotNewPass={forgotAnd2FA.setForgotNewPass}
        forgotConfirmPass={forgotAnd2FA.forgotConfirmPass}
        setForgotConfirmPass={forgotAnd2FA.setForgotConfirmPass}
        showForgotNewPass={forgotAnd2FA.showForgotNewPass}
        setShowForgotNewPass={forgotAnd2FA.setShowForgotNewPass}
        forgotError={forgotAnd2FA.forgotError}
        setForgotError={forgotAnd2FA.setForgotError}
        forgotLoading={forgotAnd2FA.forgotLoading}
        isResendingOtp={forgotAnd2FA.isResendingOtp}
        isSubmittingReset={forgotAnd2FA.isSubmittingReset}
        forgotResendTimer={forgotAnd2FA.forgotResendTimer}
        onClose={forgotAnd2FA.closeForgotPasswordModal}
        onRequestResetOtp={forgotAnd2FA.handleRequestResetOtp}
        onConfirmResetPassword={forgotAnd2FA.handleConfirmResetPassword}
      />

      <LoginAdmin2FAModal
        show={forgotAnd2FA.showAdmin2FAModal}
        pendingAdminUser={forgotAnd2FA.pendingAdminUser}
        admin2FAPersonalEmail={forgotAnd2FA.admin2FAPersonalEmail}
        setAdmin2FAPersonalEmail={forgotAnd2FA.setAdmin2FAPersonalEmail}
        admin2FAStep={forgotAnd2FA.admin2FAStep}
        setAdmin2FAStep={forgotAnd2FA.setAdmin2FAStep}
        admin2FAPin={forgotAnd2FA.admin2FAPin}
        setAdmin2FAPin={forgotAnd2FA.setAdmin2FAPin}
        admin2FAError={forgotAnd2FA.admin2FAError}
        setAdmin2FAError={forgotAnd2FA.setAdmin2FAError}
        admin2FAInfo={forgotAnd2FA.admin2FAInfo}
        setAdmin2FAInfo={forgotAnd2FA.setAdmin2FAInfo}
        admin2FAFailedCount={forgotAnd2FA.admin2FAFailedCount}
        admin2FASendingOtp={forgotAnd2FA.admin2FASendingOtp}
        admin2FAVerifying={forgotAnd2FA.admin2FAVerifying}
        admin2FAResendTimer={forgotAnd2FA.admin2FAResendTimer}
        onClose={forgotAnd2FA.closeAdmin2FAModal}
        onSendOtp={forgotAnd2FA.handleSendAdmin2FAOtp}
        onVerifyOtp={forgotAnd2FA.handleVerifyAdmin2FA}
      />

      <LoginGoogleOnboardingModal
        show={googleOAuth.showGoogleOnboardingModal}
        pendingGoogleUser={googleOAuth.pendingGoogleUser}
        googleNeedsRoleSelection={googleOAuth.googleNeedsRoleSelection}
        googleRoleDraft={googleOAuth.googleRoleDraft}
        setGoogleRoleDraft={googleOAuth.setGoogleRoleDraft}
        googleStudentCodeDraft={googleOAuth.googleStudentCodeDraft}
        setGoogleStudentCodeDraft={googleOAuth.setGoogleStudentCodeDraft}
        googleUniversityDraft={googleOAuth.googleUniversityDraft}
        setGoogleUniversityDraft={googleOAuth.setGoogleUniversityDraft}
        googleProofFileName={googleOAuth.googleProofFileName}
        setGoogleProofFileName={googleOAuth.setGoogleProofFileName}
        setGoogleProofFileData={googleOAuth.setGoogleProofFileData}
        googleProofNote={googleOAuth.googleProofNote}
        setGoogleProofNote={googleOAuth.setGoogleProofNote}
        googleOnboardingSubmitting={googleOAuth.googleOnboardingSubmitting}
        googleProofInputRef={googleOAuth.googleProofInputRef}
        googleFullNameDraft={googleOAuth.googleFullNameDraft}
        setGoogleFullNameDraft={googleOAuth.setGoogleFullNameDraft}
        googleAcademicTitleDraft={googleOAuth.googleAcademicTitleDraft}
        setGoogleAcademicTitleDraft={googleOAuth.setGoogleAcademicTitleDraft}
        googleDepartmentDraft={googleOAuth.googleDepartmentDraft}
        setGoogleDepartmentDraft={googleOAuth.setGoogleDepartmentDraft}
        googleOnboardingError={googleOAuth.googleOnboardingError}
        setGoogleOnboardingError={googleOAuth.setGoogleOnboardingError}
        onConfirm={(skipTitle) => void googleOAuth.handleConfirmGoogleOnboarding(skipTitle)}
      />

      <LockedAccountSupportModal
        isOpen={flow.showUnlockSupportModal}
        initialEmail={flow.lockedAccountEmail || flow.email}
        lockReason={flow.lockedAccountReason || flow.errors.general}
        onClose={() => flow.setShowUnlockSupportModal(false)}
      />
    </div>
  );
};
