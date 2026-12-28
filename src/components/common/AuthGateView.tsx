import React, { useCallback, useEffect, useState } from 'react';
import { ToastMessage, UserProfile } from '../../types';
import { ParticleType, SystemThemeId } from '../../types/theme';
import { LockedAccountModal } from '../shell/LockedAccountModal';
import { ThemeParticleOverlay } from '../ThemeParticleOverlay';
import { ToastContainer } from '../ToastContainer';
import { AuthIntroWaterOverlay, shouldShowAuthIntro } from './AuthIntroWaterOverlay';
import { AuthSplashFallback } from './AuthSplashFallback';

const LoginScreen = React.lazy(() =>
  import('../LoginScreen').then((m) => ({ default: m.LoginScreen }))
);
const RegisterScreen = React.lazy(() =>
  import('../RegisterScreen').then((m) => ({ default: m.RegisterScreen }))
);

const AuthReadyBeacon: React.FC<{ onReady: () => void }> = ({ onReady }) => {
  useEffect(() => {
    onReady();
  }, [onReady]);
  return null;
};

interface AuthGateViewProps {
  authScreen: 'login' | 'register';
  onLogin: (user: UserProfile) => void;
  onRegister: (user: UserProfile) => void;
  onNavigateAuth: (screen: 'login' | 'register') => void;
  toasts: ToastMessage[];
  onDismissToast: (id: string) => void;
  lockedAlert: { isOpen: boolean; message: string } | null;
  onDismissLockedAlert: () => void;
  activeThemeId: SystemThemeId;
  particleType: ParticleType;
  showParticles: boolean;
  onToggleParticles: () => void;
}

export const AuthGateView: React.FC<AuthGateViewProps> = ({
  authScreen,
  onLogin,
  onRegister,
  onNavigateAuth,
  toasts,
  onDismissToast,
  lockedAlert,
  onDismissLockedAlert,
  activeThemeId,
  particleType,
  showParticles,
  onToggleParticles,
}) => {
  const [showIntro, setShowIntro] = useState<boolean>(() => shouldShowAuthIntro());
  const [isAuthViewReady, setIsAuthViewReady] = useState(false);

  const handleReady = useCallback(() => setIsAuthViewReady(true), []);
  const handleIntroFinish = useCallback(() => setShowIntro(false), []);

  return (
    <div className="fixed inset-0 h-full w-full overflow-y-auto overflow-x-hidden bg-[#f3f7f8] text-slate-800 font-sans">
      <ThemeParticleOverlay
        themeId={activeThemeId}
        particleType={particleType}
        showParticles={showParticles}
        onToggleParticles={onToggleParticles}
      />
      <ToastContainer toasts={toasts} onDismiss={onDismissToast} />
      <LockedAccountModal lockedAlert={lockedAlert} onDismiss={onDismissLockedAlert} />
      <React.Suspense fallback={<AuthSplashFallback />}>
        <AuthReadyBeacon onReady={handleReady} />
        {authScreen === 'login' ? (
          <LoginScreen onLogin={onLogin} onNavigateRegister={() => onNavigateAuth('register')} />
        ) : (
          <RegisterScreen onRegister={onRegister} onNavigateLogin={() => onNavigateAuth('login')} />
        )}
      </React.Suspense>
      {showIntro && (
        <AuthIntroWaterOverlay
          isTargetReady={isAuthViewReady}
          onFinish={handleIntroFinish}
        />
      )}
    </div>
  );
};
