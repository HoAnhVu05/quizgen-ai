import React from 'react';
import { ScreenId, UserProfile, Question } from '../types';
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
    <div className="flex-1 overflow-y-auto overflow-x-hidden p-3 sm:p-5 lg:p-6 space-y-4 sm:space-y-6 w-full max-w-full">
      <DashboardHeroBanner
        role={role}
        pendingReviewCount={pendingReviewCount}
        onNavigate={onNavigate}
      />

      <DashboardKpiGrid items={kpiCards} onNavigate={onNavigate} />

      {role === 'lecturer' && (
        <DashboardLibraryShortcuts
          books={libraryShortcutBooks}
          totalSharedCount={serverSharedBooks.length}
          onOpenLibrary={handleOpenLibrary}
          onQuickUseBook={handleQuickUseBook}
        />
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 sm:gap-6">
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
