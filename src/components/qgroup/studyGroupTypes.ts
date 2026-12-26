export type StudySortBy = 'pinned_updated' | 'pending_first' | 'member_count' | 'name_asc';

export interface StudyGroupSummary {
  id: string;
  name: string;
  subject?: string;
  semester?: string;
  description?: string;
  lecturerEmail?: string;
  lecturerName?: string;
  joinCode?: string;
  joinPolicy?: 'auto' | 'approval' | 'closed' | string;
  isPublic?: boolean;
  isPinned?: boolean;
  isArchived?: boolean;
  memberCount?: number;
  coLecturerCount?: number;
  pendingCount?: number;
  myMemberRole?: 'owner' | 'co_lecturer' | 'student' | null | string;
  myStatus?: string;
  muted?: boolean;
  updatedAt?: string;
}

export interface StudyGroupMemberItem {
  id: string;
  studentEmail: string;
  studentName: string;
  studentCode?: string;
  memberRole?: 'student' | 'co_lecturer' | string;
  status: 'pending' | 'approved' | 'rejected' | 'removed' | string;
  joinedAt?: string;
}

export interface StudyGroupAssignmentItem {
  id: string;
  groupId: string;
  title: string;
  mode: 'practice' | 'mock_exam' | string;
  questionCount: number;
  openAt?: string | null;
  closeAt?: string | null;
  windowStatus: 'upcoming' | 'open' | 'closed' | string;
  durationMinutes: number;
  maxAttempts?: number;
  resultPolicy?: 'after_submit' | 'after_close' | 'score_only' | 'hidden' | string;
  myAttempts?: Array<{
    id: string;
    score?: number | null;
    status?: string;
    pendingManualGrading?: boolean;
    canViewScore?: boolean;
  }>;
}

export interface StudyGroupAnnouncementItem {
  id: string;
  title: string;
  content?: string;
  authorEmail?: string;
  authorName?: string;
  isPinned?: boolean;
  createdAt?: string;
}
