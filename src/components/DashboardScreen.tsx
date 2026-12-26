import React from 'react';
import { AlertCircle, RefreshCw } from 'lucide-react';
import { ScreenId, UserProfile, Question } from '../types';
import { SkeletonCard, SkeletonTable } from './common/Skeleton';
import { Button } from './common/Button';
import { useDashboardStats } from './dashboard/useDashboardStats';
import { DashboardHeroBanner } from './dashboard/DashboardHeroBanner';
import { DashboardKpiGrid } from './dashboard/DashboardKpiGrid';
import { DashboardLibraryShortcuts } from './dashboard/DashboardLibraryShortcuts';
import { DashboardActivityPanel } from './dashboard/DashboardActivityPanel';
import { DashboardBloomDonutCard } from './dashboard/DashboardBloomDonutCard';

interface DashboardScreenProps {
  onNavigate: (screen: ScreenId) => void;
  pendingReviewCount: number;
  approvedCount: number;
  currentUser?: UserProfile | null;
  questions?: Question[];
}

export const DashboardScreen: React.FC<DashboardScreenProps> = ({
  onNavigate,
  pendingReviewCount,
  approvedCount,
  currentUser,
  questions,
}) => {
  const {
    role,
    isLoading,
    loadError,
    retry,
    recentActivity,
    serverSharedBooks,
    libraryShortcutBooks,
    pendingDocs,
    savedExamsCount,
    computedBloomData,
    kpiCards,
  } = useDashboardStats(currentUser, questions, pendingReviewCount, approvedCount);

  const handleQuickUseBook = (bookId: string, bookName: string) => {
    try {
      localStorage.setItem('quizgen_selected_book_id', bookId);
      localStorage.setItem('quizgen_selected_book_name', bookName);
    } catch {
      // ignore storage errors
    }
    onNavigate('generate');
  };

  const handleOpenLibrary = () => {
    try {
      localStorage.setItem('quizgen_textbook_tab', 'library');
    } catch {
      // ignore storage errors
    }
    onNavigate('upload');
  };

  return (
    <div className="flex-1 overflow-y-auto overflow-x-hidden p-4 sm:p-5 lg:p-6 space-y-5 w-full max-w-full">
      <DashboardHeroBanner
        role={role}
        pendingReviewCount={pendingReviewCount}
        onNavigate={onNavigate}
      />

      {loadError && (
        <div
          role="alert"
          className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 flex flex-wrap items-center justify-between gap-2 text-xs text-rose-800"
        >
          <span className="flex items-center gap-2 font-medium">
            <AlertCircle className="w-4 h-4 shrink-0 text-rose-600" />
            {loadError}
          </span>
          <Button
            variant="secondary"
            size="sm"
            data-testid="dashboard-retry-sync-btn"
            leftIcon={<RefreshCw className="w-3.5 h-3.5" />}
            onClick={retry}
          >
            Thử lại
          </Button>
        </div>
      )}

      {isLoading && kpiCards.every((k) => k.value === '0') ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <SkeletonCard lines={2} />
          <SkeletonCard lines={2} />
          <SkeletonCard lines={2} />
          <SkeletonCard lines={2} />
        </div>
      ) : (
        <DashboardKpiGrid items={kpiCards} onNavigate={onNavigate} />
      )}

      {role === 'lecturer' && (
        isLoading && libraryShortcutBooks.length === 0 ? (
          <SkeletonTable rows={2} cols={4} />
        ) : (
          <DashboardLibraryShortcuts
            books={libraryShortcutBooks}
            totalSharedCount={serverSharedBooks.length}
            onOpenLibrary={handleOpenLibrary}
            onQuickUseBook={handleQuickUseBook}
          />
        )
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 sm:gap-5">
        <DashboardActivityPanel
          role={role}
          pendingReviewCount={pendingReviewCount}
          approvedCount={approvedCount}
          savedExamsCount={savedExamsCount}
          pendingDocs={pendingDocs}
          recentActivity={recentActivity}
          onNavigate={onNavigate}
        />
        <DashboardBloomDonutCard
          total={computedBloomData.total}
          items={computedBloomData.items}
        />
      </div>
    </div>
  );
};
