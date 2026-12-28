import React, { Suspense } from 'react';
import { ScreenFallbackSkeleton } from '../common/Skeleton';
import { ModuleMaintenanceNotice } from '../common/ModuleMaintenanceNotice';
import { QGroup, Question, ScreenId, UserProfile, UserSubscriptionInfo } from '../../types';
import type { TargetHuddleSession } from '../../utils/huddleRoomId';
import { SystemOperationalConfig } from '../../utils/systemConfig';

const AdminPortalScreen = React.lazy(() =>
  import('../AdminPortalScreen').then((m) => ({ default: m.AdminPortalScreen }))
);
const StudentPortalScreen = React.lazy(() =>
  import('../student/StudentPortalScreen').then((m) => ({ default: m.StudentPortalScreen }))
);
const QGroupScreen = React.lazy(() =>
  import('../QGroupScreen').then((m) => ({ default: m.QGroupScreen }))
);
const ReviewWorkspaceScreen = React.lazy(() =>
  import('../ReviewWorkspaceScreen').then((m) => ({ default: m.ReviewWorkspaceScreen }))
);
const AIGenerationScreen = React.lazy(() =>
  import('../AIGenerationScreen').then((m) => ({ default: m.AIGenerationScreen }))
);
const QuestionBankScreen = React.lazy(() =>
  import('../QuestionBankScreen').then((m) => ({ default: m.QuestionBankScreen }))
);
const ForumScreen = React.lazy(() =>
  import('../ForumScreen').then((m) => ({ default: m.ForumScreen }))
);
const SupportCenterScreen = React.lazy(() =>
  import('../SupportCenterScreen').then((m) => ({ default: m.SupportCenterScreen }))
);
const TextbookUploadScreen = React.lazy(() =>
  import('../TextbookUploadScreen').then((m) => ({ default: m.TextbookUploadScreen }))
);
const DashboardScreen = React.lazy(() =>
  import('../DashboardScreen').then((m) => ({ default: m.DashboardScreen }))
);

export const LazyHuddleCallModal = React.lazy(() =>
  import('../qgroup/HuddleAndAiModals').then((m) => ({ default: m.HuddleCallModal }))
);

export interface AppScreenRouterProps {
  currentScreen: ScreenId;
  currentUser: UserProfile | null;
  studentTab: 'overview' | 'groups' | 'history' | 'support';
  onStudentTabChange: (tab: 'overview' | 'groups' | 'history' | 'support') => void;
  adminTab: any;
  onAdminTabChange: (tab: any) => void;
  onNavigate: (screen: ScreenId) => void;
  onLogout: () => void;
  onShowToast: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
  onCurrentUserChange: (u: UserProfile) => void;
  systemConfig: SystemOperationalConfig;
  subscriptionInfo: UserSubscriptionInfo | null;
  questions: Question[];
  pendingCount: number;
  approvedCount: number;
  workspaceSyncEpoch: number;
  activeHuddleRoomId: string | null;
  onOpenPricingModal: () => void;
  onOpenMobileMenu: () => void;
  onStartGlobalHuddle: (session: TargetHuddleSession, group?: QGroup | null) => void;
  onGenerateSuccess: (newQuestions?: Question[], targetScreen?: ScreenId, opts?: { append?: boolean }) => void;
  onUpdateQuestion: (q: Question) => void;
  onBatchApprove: () => void;
  onSelectQuestion: (q: Question | null) => void;
  onLoadReviewQuestions: (qs: Question[]) => void;
  onLoadBankQuestions: (qs: Question[]) => void;
}

export const AppScreenRouter: React.FC<AppScreenRouterProps> = ({
  currentScreen,
  currentUser,
  studentTab,
  onStudentTabChange,
  adminTab,
  onAdminTabChange,
  onNavigate,
  onLogout,
  onShowToast,
  onCurrentUserChange,
  systemConfig,
  subscriptionInfo,
  questions,
  pendingCount,
  approvedCount,
  workspaceSyncEpoch,
  activeHuddleRoomId,
  onOpenPricingModal,
  onOpenMobileMenu,
  onStartGlobalHuddle,
  onGenerateSuccess,
  onUpdateQuestion,
  onBatchApprove,
  onSelectQuestion,
  onLoadReviewQuestions,
  onLoadBankQuestions,
}) => {
  return (
    <Suspense fallback={<ScreenFallbackSkeleton screen={currentUser?.role === 'student' ? 'student' : currentScreen} />}>
      {currentUser?.role === 'student' ? (
        <StudentPortalScreen
          currentUser={currentUser}
          activeTab={currentScreen === 'support' ? 'support' : studentTab}
          onTabChange={onStudentTabChange}
          onLogout={onLogout}
          onShowToast={onShowToast}
        />
      ) : (
        <>
          {currentScreen === 'admin_portal' && (
            <AdminPortalScreen
              currentUser={currentUser}
              onNavigate={onNavigate}
              onShowToast={onShowToast}
              activeTab={adminTab}
              onTabChange={onAdminTabChange}
              onCurrentUserChange={onCurrentUserChange}
            />
          )}

          {currentScreen === 'dashboard' && (
            <DashboardScreen
              onNavigate={onNavigate}
              pendingReviewCount={pendingCount}
              approvedCount={approvedCount}
              currentUser={currentUser}
              questions={questions}
            />
          )}

          {currentScreen === 'forum' &&
            (systemConfig.feature_flags.forum_enabled === false && currentUser?.role !== 'admin' ? (
              <div className="flex-1 flex items-center justify-center p-6 sm:p-8 bg-[#f7f9fb]">
                <div className="max-w-lg w-full bg-white border border-slate-200/80 rounded-3xl shadow-sm">
                  <ModuleMaintenanceNotice
                    moduleName="Diễn đàn học thuật"
                    actionSlot={
                      <button
                        type="button"
                        data-testid="maintenance-forum-back-btn"
                        onClick={() => onNavigate('dashboard')}
                        className="px-5 py-2.5 rounded-xl bg-[#008689] hover:bg-[#007073] text-white text-xs font-bold shadow-sm transition-colors cursor-pointer"
                      >
                        Quay về Tổng quan
                      </button>
                    }
                  />
                </div>
              </div>
            ) : (
              <ForumScreen
                currentUser={currentUser}
                onNavigate={onNavigate}
                onShowToast={onShowToast}
              />
            ))}

          {currentScreen === 'upload' && (
            <TextbookUploadScreen
              onNavigate={onNavigate}
              onShowToast={onShowToast}
              subscriptionInfo={subscriptionInfo}
              currentUser={currentUser}
              initialTab="my"
              onOpenPricingModal={onOpenPricingModal}
            />
          )}

          {currentScreen === 'qgroup' &&
            (systemConfig.feature_flags.qgroup_enabled === false && currentUser?.role !== 'admin' ? (
              <div className="flex-1 flex items-center justify-center p-6 sm:p-8 bg-[#f7f9fb]">
                <div className="max-w-lg w-full bg-white border border-slate-200/80 rounded-3xl shadow-sm">
                  <ModuleMaintenanceNotice
                    moduleName="Nhóm Q-Group"
                    actionSlot={
                      <button
                        type="button"
                        data-testid="maintenance-qgroup-back-btn"
                        onClick={() => onNavigate('dashboard')}
                        className="px-5 py-2.5 rounded-xl bg-[#008689] hover:bg-[#007073] text-white text-xs font-bold shadow-sm transition-colors cursor-pointer"
                      >
                        Quay về Tổng quan
                      </button>
                    }
                  />
                </div>
              </div>
            ) : (
              <QGroupScreen
                onNavigate={onNavigate}
                onShowToast={onShowToast}
                subscriptionInfo={subscriptionInfo}
                currentUser={currentUser}
                onOpenMobileMenu={onOpenMobileMenu}
                activeHuddleRoomId={activeHuddleRoomId}
                onStartHuddle={onStartGlobalHuddle}
              />
            ))}

          {currentScreen === 'generate' && (
            <AIGenerationScreen
              onNavigate={onNavigate}
              onGenerateSuccess={onGenerateSuccess}
              onShowToast={onShowToast}
              currentUser={currentUser}
              subscriptionInfo={subscriptionInfo}
            />
          )}

          {currentScreen === 'review' && (
            <ReviewWorkspaceScreen
              questions={questions}
              onUpdateQuestion={onUpdateQuestion}
              onBatchApprove={onBatchApprove}
              onNavigate={onNavigate}
              onShowToast={onShowToast}
              currentUser={currentUser}
              onSelectQuestion={onSelectQuestion}
              onLoadQuestions={onLoadReviewQuestions}
            />
          )}

          {currentScreen === 'bank' && (
            <QuestionBankScreen
              questions={questions}
              onShowToast={onShowToast}
              currentUser={currentUser}
              onNavigate={onNavigate}
              syncEpoch={workspaceSyncEpoch}
              onLoadQuestions={onLoadBankQuestions}
            />
          )}

          {currentScreen === 'support' && (
            <SupportCenterScreen
              currentUser={currentUser}
              onNavigateHome={() => onNavigate('dashboard')}
            />
          )}
        </>
      )}
    </Suspense>
  );
};
