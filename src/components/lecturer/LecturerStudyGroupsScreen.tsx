import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Archive,
  BarChart3,
  BookOpen,
  CalendarClock,
  Check,
  CheckCircle2,
  Clock,
  Copy,
  FileCheck2,
  FolderArchive,
  Headphones,
  Loader2,
  Megaphone,
  Monitor,
  Pin,
  PinOff,
  Plus,
  RefreshCw,
  Search,
  Send,
  Trash2,
  Users,
  XCircle,
} from 'lucide-react';
import { apiClient, API_BASE } from '../../services/apiClient';
import { QGroup, Question, UserProfile } from '../../types';
import { formatOpenCountdown } from '../../utils/countdownUtils';
import { getCanonicalHuddleRoomId } from '../../utils/huddleRoomId';
import { ActiveHuddleBanner } from '../qgroup/ActiveHuddleBanner';
import { HuddleCallModal } from '../qgroup/HuddleAndAiModals';
import { useQGroupHuddle } from '../qgroup/useQGroupHuddle';
import { AssignmentLiveMonitorModal } from './AssignmentLiveMonitorModal';
import { StudyGroupChatPanel } from '../student/StudyGroupChatPanel';

export interface StudyExamOption {
  id: string;
  title: string;
  subject?: string;
  durationMinutes?: number;
  createdAt?: string;
  questions: Question[];
}

export interface StudyGroupItem {
  id: string;
  lecturerEmail: string;
  lecturerName: string;
  name: string;
  subject: string;
  semester: string;
  description: string;
  joinCode: string;
  joinPolicy: 'auto' | 'approval' | 'closed';
  isPublic: boolean;
  isPinned: boolean;
  isArchived: boolean;
  memberCount: number;
  coLecturerCount?: number;
  pendingCount: number;
  myMemberRole?: 'owner' | 'co_lecturer' | 'student' | null;
  createdAt?: string;
}

interface StudyGroupMember {
  id: string;
  studentEmail: string;
  studentName: string;
  studentCode: string;
  memberRole?: 'student' | 'co_lecturer';
  status: 'pending' | 'approved' | 'rejected' | 'removed';
  joinedAt?: string;
}

interface StudyAssignment {
  id: string;
  groupId: string;
  title: string;
  mode: 'practice' | 'mock_exam';
  questionCount: number;
  openAt?: string | null;
  closeAt?: string | null;
  windowStatus: 'upcoming' | 'open' | 'closed';
  durationMinutes: number;
  maxAttempts: number;
  resultPolicy: 'after_submit' | 'after_close' | 'score_only';
}

interface LecturerStudyGroupsScreenProps {
  currentUser: UserProfile;
  savedExams?: StudyExamOption[];
  questions?: Question[];
  embeddedGroupId?: string;
  externalOpenCreate?: boolean;
  onExternalCreateClose?: () => void;
  onGroupsLoaded?: (groups: StudyGroupItem[]) => void;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const LecturerStudyGroupsScreen: React.FC<LecturerStudyGroupsScreenProps> = ({
  currentUser,
  savedExams = [],
  questions = [],
  embeddedGroupId,
  externalOpenCreate = false,
  onExternalCreateClose,
  onGroupsLoaded,
  onShowToast,
}) => {
  const isEmbedded = Boolean(embeddedGroupId);
  const validEmbeddedGroupId = embeddedGroupId && embeddedGroupId !== '__new__' ? embeddedGroupId : '';
  const [groups, setGroups] = useState<StudyGroupItem[]>([]);
  const [loadingGroups, setLoadingGroups] = useState(false);
  const [showArchived, setShowArchived] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [sortBy, setSortBy] = useState<'pinned_updated' | 'name_asc' | 'member_count' | 'pending_first'>('pinned_updated');
  const [selectedGroupId, setSelectedGroupId] = useState<string>(validEmbeddedGroupId);
  const [nowMs, setNowMs] = useState<number>(() => Date.now());
  const [monitorTarget, setMonitorTarget] = useState<{ id: string; title: string } | null>(null);

  useEffect(() => {
    const timer = window.setInterval(() => setNowMs(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    setSelectedGroupId(validEmbeddedGroupId);
  }, [validEmbeddedGroupId]);
  const [innerTab, setInnerTab] = useState<'assignments' | 'chat' | 'members' | 'announcements'>('assignments');
  const [inviteEmail, setInviteEmail] = useState('');
  const [invitingLecturer, setInvitingLecturer] = useState(false);
  const [joinCoCode, setJoinCoCode] = useState('');
  const [joiningCo, setJoiningCo] = useState(false);

  // Create modal
  const [showCreateModal, setShowCreateModal] = useState(false);

  useEffect(() => {
    if (externalOpenCreate) {
      setShowCreateModal(true);
    }
  }, [externalOpenCreate]);

  const closeCreateModal = () => {
    setShowCreateModal(false);
    onExternalCreateClose?.();
  };
  const [newName, setNewName] = useState('');
  const [newSubject, setNewSubject] = useState('');
  const [newSemester, setNewSemester] = useState('HK1 2026-2027');
  const [newDesc, setNewDesc] = useState('');
  const [newPolicy, setNewPolicy] = useState<'auto' | 'approval' | 'closed'>('auto');
  const [newPublic, setNewPublic] = useState(false);
  const [creating, setCreating] = useState(false);

  // Selected group details
  const [members, setMembers] = useState<StudyGroupMember[]>([]);
  const [assignments, setAssignments] = useState<StudyAssignment[]>([]);
  const [announcements, setAnnouncements] = useState<any[]>([]);

  // Assign exam modal
  const [showAssignModal, setShowAssignModal] = useState(false);
  const [selectedExamId, setSelectedExamId] = useState<string>('');
  const [asgTitle, setAsgTitle] = useState('');
  const [asgMode, setAsgMode] = useState<'practice' | 'mock_exam'>('practice');
  const [asgOpenAt, setAsgOpenAt] = useState('');
  const [asgCloseAt, setAsgCloseAt] = useState('');
  const [asgDuration, setAsgDuration] = useState(30);
  const [asgMaxAttempts, setAsgMaxAttempts] = useState(0);
  const [asgShuffleQ, setAsgShuffleQ] = useState(true);
  const [asgShuffleOpt, setAsgShuffleOpt] = useState(false);
  const [asgResultPolicy, setAsgResultPolicy] = useState<'after_submit' | 'after_close' | 'score_only'>('after_submit');
  const [assigning, setAssigning] = useState(false);

  // Analytics modal
  const [analyticsData, setAnalyticsData] = useState<any | null>(null);

  // Announcement form
  const [annTitle, setAnnTitle] = useState('');
  const [annContent, setAnnContent] = useState('');

  const loadGroups = useCallback(async () => {
    if (!currentUser?.email) return;
    setLoadingGroups(true);
    try {
      const url = new URL(`${API_BASE}/student/groups/lecturer`, window.location.origin);
      url.searchParams.set('lecturer_email', currentUser.email);
      url.searchParams.set('archived', String(showArchived));
      url.searchParams.set('search', searchQuery);
      url.searchParams.set('sort', sortBy);
      const res = await apiClient.fetch(url.toString());
      if (res.ok) {
        const data = await res.json();
        const list: StudyGroupItem[] = Array.isArray(data?.groups) ? data.groups : [];
        setGroups(list);
        onGroupsLoaded?.(list);
        if (validEmbeddedGroupId) {
          setSelectedGroupId(validEmbeddedGroupId);
        } else if (list.length > 0 && (!selectedGroupId || !list.some((g) => g.id === selectedGroupId))) {
          setSelectedGroupId(list[0].id);
        } else if (list.length === 0) {
          setSelectedGroupId('');
        }
      }
    } catch {
      onShowToast?.('error', 'Lỗi kết nối', 'Không thể tải danh sách nhóm học tập.');
    } finally {
      setLoadingGroups(false);
    }
  }, [currentUser?.email, showArchived, searchQuery, sortBy, selectedGroupId, validEmbeddedGroupId, onShowToast]);

  useEffect(() => {
    void loadGroups();
  }, [loadGroups]);

  const loadGroupDetails = useCallback(async (gid: string) => {
    if (!gid || gid === '__new__') {
      setMembers([]);
      setAssignments([]);
      setAnnouncements([]);
      return;
    }
    try {
      const [mRes, aRes, annRes] = await Promise.all([
        apiClient.fetch(`${API_BASE}/student/groups/${encodeURIComponent(gid)}/members`),
        apiClient.fetch(`${API_BASE}/student/assignments/group/${encodeURIComponent(gid)}`),
        apiClient.fetch(`${API_BASE}/student/groups/${encodeURIComponent(gid)}/announcements`),
      ]);
      if (mRes.ok) setMembers((await mRes.json())?.members || []);
      if (aRes.ok) setAssignments((await aRes.json())?.assignments || []);
      if (annRes.ok) setAnnouncements((await annRes.json())?.announcements || []);
    } catch {}
  }, []);

  useEffect(() => {
    if (selectedGroupId) void loadGroupDetails(selectedGroupId);
  }, [selectedGroupId, loadGroupDetails]);

  const [fetchedExams, setFetchedExams] = useState<StudyExamOption[]>([]);

  useEffect(() => {
    void apiClient
      .fetch(`${API_BASE}/exams`)
      .then(async (res) => {
        if (res.ok) {
          const data = await res.json();
          const list = Array.isArray(data) ? data : Array.isArray(data?.exams) ? data.exams : [];
          setFetchedExams(list);
        }
      })
      .catch(() => {});
  }, []);

  const availableExamOptions: StudyExamOption[] = React.useMemo(() => {
    const merged = [...savedExams, ...fetchedExams];
    if (merged.length > 0) return merged;
    if (questions.length > 0) {
      return [
        {
          id: 'bank-current-questions',
          title: `Bộ câu hỏi Ngân hàng đề (${questions.length} câu)`,
          subject: 'Ngân hàng đề',
          durationMinutes: 30,
          createdAt: new Date().toISOString(),
          questions,
        },
      ];
    }
    return [];
  }, [savedExams, fetchedExams, questions]);

  const selectedGroup = groups.find((g) => g.id === selectedGroupId) || null;
  const dummyContainerRef = useRef<HTMLDivElement>(null);
  const dummyEndRef = useRef<HTMLDivElement>(null);

  const huddleQGroups: QGroup[] = useMemo(() => {
    return groups.map((g) => {
      const approvedEmails =
        g.id === selectedGroup?.id
          ? members.filter((m) => m.status === 'approved').map((m) => m.studentEmail.toLowerCase())
          : [];
      return {
        id: g.id,
        code: g.joinCode,
        name: g.name,
        department: g.subject || 'Kênh học tập',
        description: g.description || '',
        ownerEmail: (g.lecturerEmail || currentUser.email || '').toLowerCase(),
        ownerName: g.lecturerName || currentUser.fullName || 'Giảng viên',
        joinPolicy: 'open',
        memberCount: g.memberCount || approvedEmails.length,
        members: Array.from(
          new Set([(g.lecturerEmail || currentUser.email || '').toLowerCase(), ...approvedEmails].filter(Boolean))
        ),
        pendingRequests: [],
        messages: [],
        isDirect: false,
        type: 'channel',
      };
    });
  }, [currentUser.email, currentUser.fullName, groups, members, selectedGroup?.id]);

  const activeStudyHuddleGroup = useMemo(
    () => huddleQGroups.find((q) => q.id === selectedGroup?.id) || null,
    [huddleQGroups, selectedGroup?.id]
  );

  const huddle = useQGroupHuddle({
    myEmail: (currentUser.email || '').trim().toLowerCase(),
    qgroups: huddleQGroups,
    selectedGroupId,
    setSelectedGroupId,
    setShowMobileChat: () => {},
    chatContainerRef: dummyContainerRef,
    chatEndRef: dummyEndRef,
    setFilterTab: () => {},
  });

  const activeStudyHuddleRoomId = activeStudyHuddleGroup
    ? getCanonicalHuddleRoomId(activeStudyHuddleGroup)
    : '';
  const activeStudyHuddleInfo = activeStudyHuddleRoomId
    ? huddle.activeHuddleRooms[activeStudyHuddleRoomId] || null
    : null;

  const handleCreateGroup = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newName.trim()) return;
    setCreating(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/student/groups`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          lecturer_id: currentUser.id,
          lecturer_email: currentUser.email,
          lecturer_name: currentUser.fullName,
          name: newName.trim(),
          subject: newSubject.trim() || 'Chung',
          semester: newSemester.trim() || 'HK1 2026-2027',
          description: newDesc.trim(),
          join_policy: newPolicy,
          is_public: newPublic,
        }),
      });
      if (res.ok) {
        const data = await res.json();
        setNewName('');
        setNewSubject('');
        setNewDesc('');
        await loadGroups();
        if (data?.group?.id) setSelectedGroupId(data.group.id);
        window.dispatchEvent(
          new CustomEvent('quizgen:study-groups-refresh', {
            detail: { group: data?.group },
          })
        );
        closeCreateModal();
        onShowToast?.('success', 'Đã tạo nhóm học tập', `Mã lớp: ${data?.group?.joinCode || ''}`);
      } else {
        const err = await res.json().catch(() => ({}));
        onShowToast?.('error', 'Không thể tạo nhóm', err?.detail || 'Vui lòng thử lại.');
      }
    } finally {
      setCreating(false);
    }
  };

  const handleUpdateGroup = async (gid: string, patch: Record<string, any>, toastMsg?: string) => {
    const res = await apiClient.fetch(`${API_BASE}/student/groups/${encodeURIComponent(gid)}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(patch),
    });
    if (res.ok) {
      if (toastMsg) onShowToast?.('success', 'Cập nhật nhóm', toastMsg);
      await loadGroups();
    }
  };

  const handleMemberAction = async (memberId: string, action: 'approve' | 'reject' | 'remove' | 'approve_all') => {
    if (!selectedGroupId) return;
    const res = await apiClient.fetch(
      `${API_BASE}/student/groups/${encodeURIComponent(selectedGroupId)}/members/${encodeURIComponent(memberId)}/action`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action }),
      }
    );
    if (res.ok) {
      onShowToast?.('success', 'Đã cập nhật thành viên', action === 'approve_all' ? 'Đã duyệt toàn bộ yêu cầu.' : 'Thành công.');
      await Promise.all([loadGroupDetails(selectedGroupId), loadGroups()]);
    }
  };

  const handleInviteCoLecturer = async (e: React.FormEvent) => {
    e.preventDefault();
    const email = inviteEmail.trim().toLowerCase();
    if (!selectedGroupId || !email) return;
    setInvitingLecturer(true);
    try {
      const res = await apiClient.fetch(
        `${API_BASE}/student/groups/${encodeURIComponent(selectedGroupId)}/invite-lecturer`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ lecturer_email: email }),
        }
      );
      const data = await res.json().catch(() => ({}));
      if (res.ok) {
        setInviteEmail('');
        onShowToast?.('success', 'Đã mời Giảng viên đồng giảng dạy', data?.message || `Đã thêm ${email} vào lớp.`);
        await Promise.all([loadGroupDetails(selectedGroupId), loadGroups()]);
      } else {
        onShowToast?.('warning', 'Không thể mời giảng viên', data?.detail || 'Vui lòng kiểm tra lại email.');
      }
    } finally {
      setInvitingLecturer(false);
    }
  };

  const handleJoinAsCoLecturer = async () => {
    const code = joinCoCode.trim();
    if (!code) return;
    setJoiningCo(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/student/groups/join-as-lecturer`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          join_code: code,
          lecturer_id: currentUser.id,
          lecturer_email: currentUser.email,
          lecturer_name: currentUser.fullName,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok) {
        setJoinCoCode('');
        closeCreateModal();
        onShowToast?.('success', 'Tham gia nhóm đồng giảng dạy', data?.message || 'Đã vào lớp với quyền Giảng viên.');
        await loadGroups();
        if (data?.group?.id) setSelectedGroupId(data.group.id);
      } else {
        onShowToast?.('warning', 'Không thể tham gia lớp', data?.detail || 'Mã lớp không hợp lệ.');
      }
    } finally {
      setJoiningCo(false);
    }
  };

  const handleAssignExam = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedGroupId) return;
    const exam = availableExamOptions.find((ex) => ex.id === selectedExamId) || availableExamOptions[0];
    if (!exam || !Array.isArray(exam.questions) || exam.questions.length === 0) {
      onShowToast?.('warning', 'Chưa có đề thi', 'Vui lòng tạo đề thi trong Ngân hàng đề trước khi giao cho lớp.');
      return;
    }
    setAssigning(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/student/assignments`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          group_ids: [selectedGroupId],
          lecturer_email: currentUser.email,
          exam_id: exam.id,
          title: asgTitle.trim() || exam.title,
          mode: asgMode,
          questions: exam.questions,
          open_at: asgOpenAt ? new Date(asgOpenAt).toISOString() : null,
          close_at: asgCloseAt ? new Date(asgCloseAt).toISOString() : null,
          duration_minutes: asgDuration,
          max_attempts: asgMaxAttempts,
          shuffle_questions: asgShuffleQ,
          shuffle_options: asgShuffleOpt,
          result_policy: asgResultPolicy,
          allow_ai_hint: true,
        }),
      });
      if (res.ok) {
        const createdData = await res.json().catch(() => ({}));
        const createdAsg = createdData?.assignments?.[0];
        const openAtIso = asgOpenAt ? new Date(asgOpenAt).toISOString() : null;
        const closeAtIso = asgCloseAt ? new Date(asgCloseAt).toISOString() : null;
        const openText = asgOpenAt
          ? `Giờ mở đề: ${new Date(asgOpenAt).toLocaleString('vi-VN')}.`
          : 'Đề đã mở ngay để làm bài.';
        if (createdAsg?.id) {
          void apiClient
            .fetch(`${API_BASE}/documents/qgroups/${encodeURIComponent(selectedGroupId)}/messages`, {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({
                id: `msg-asg-${createdAsg.id}`,
                senderEmail: (currentUser.email || '').toLowerCase(),
                senderName: currentUser.fullName || 'Giảng viên',
                senderTitle: currentUser.academicTitle || '',
                text: `Đã giao bài ${asgMode === 'mock_exam' ? 'Thi thử' : 'Ôn tập'}: ${asgTitle.trim() || exam.title} (${exam.questions.length} câu · ${asgDuration} phút). ${openText}`,
                timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
                studyAssignment: {
                  assignmentId: createdAsg.id,
                  groupId: selectedGroupId,
                  title: asgTitle.trim() || exam.title,
                  mode: asgMode,
                  questionCount: exam.questions.length,
                  durationMinutes: asgDuration,
                  openAt: openAtIso,
                  closeAt: closeAtIso,
                },
              }),
            })
            .catch(() => {});
        }
        window.dispatchEvent(new CustomEvent('quizgen:study-groups-refresh'));
        setShowAssignModal(false);
        setAsgTitle('');
        onShowToast?.('success', 'Đã giao bài cho nhóm', 'Sinh viên trong nhóm sẽ thấy bài theo lịch đã đặt.');
        await loadGroupDetails(selectedGroupId);
      } else {
        const err = await res.json().catch(() => ({}));
        onShowToast?.('error', 'Lỗi giao bài', err?.detail || 'Không thể giao bài.');
      }
    } finally {
      setAssigning(false);
    }
  };

  const handleViewAnalytics = async (asgId: string) => {
    const res = await apiClient.fetch(`${API_BASE}/student/assignments/${encodeURIComponent(asgId)}/analytics`);
    if (res.ok) {
      setAnalyticsData(await res.json());
    }
  };

  const handlePostAnnouncement = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedGroupId || !annTitle.trim()) return;
    const res = await apiClient.fetch(`${API_BASE}/student/groups/${encodeURIComponent(selectedGroupId)}/announcements`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        author_email: currentUser.email,
        author_name: currentUser.fullName,
        title: annTitle.trim(),
        content: annContent.trim(),
        is_pinned: true,
      }),
    });
    if (res.ok) {
      setAnnTitle('');
      setAnnContent('');
      onShowToast?.('success', 'Đã đăng thông báo lớp', 'Thông báo đã hiển thị cho học sinh/sinh viên.');
      await loadGroupDetails(selectedGroupId);
    }
  };

  return (
    <div className="flex-1 overflow-y-auto p-4 sm:p-6 bg-[#f7f9fb] space-y-5">
      {/* Header & Filters (hidden when embedded inside Q-Group right pane) */}
      {!isEmbedded && (
        <>
          <div className="bg-white border border-slate-200 rounded-2xl p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-3 shadow-xs">
        <div>
          <h2 className="text-base sm:text-lg font-extrabold text-slate-900 flex items-center gap-2">
            <BookOpen className="w-5 h-5 text-[#008689]" />
            <span>Quản Lý Lớp &amp; Nhóm Học Tập / Thi Thử</span>
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Tạo mã lớp cho Học sinh/Sinh viên tham gia miễn phí, hẹn giờ tự mở bài ôn tập/thi thử và thống kê câu sai nhiều nhất.
          </p>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <button
            type="button"
            data-testid="lecturer-sg-refresh-btn"
            onClick={() => void loadGroups()}
            className="p-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-600 cursor-pointer"
            title="Làm mới"
          >
            <RefreshCw className={`w-4 h-4 ${loadingGroups ? 'animate-spin' : ''}`} />
          </button>
          <button
            type="button"
            data-testid="lecturer-sg-create-open-btn"
            onClick={() => setShowCreateModal(true)}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#008689] hover:bg-[#007375] text-white text-xs font-bold shadow-xs cursor-pointer"
          >
            <Plus className="w-4 h-4" />
            <span>Tạo nhóm học tập</span>
          </button>
        </div>
      </div>

      {/* Filters & Sorting Bar */}
      <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-2.5">
        <div className="relative flex-1 max-w-md">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            data-testid="lecturer-sg-search-input"
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Tìm theo tên nhóm, môn học hoặc mã lớp..."
            className="w-full pl-9 pr-3 py-2 rounded-xl border border-slate-200 bg-white text-xs text-slate-800 outline-none focus:border-[#008689]"
          />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            data-testid="lecturer-sg-toggle-archive-btn"
            onClick={() => setShowArchived((p) => !p)}
            className={`inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-xs font-bold border cursor-pointer ${
              showArchived ? 'bg-amber-50 border-amber-200 text-amber-800' : 'bg-white border-slate-200 text-slate-700'
            }`}
          >
            <FolderArchive className="w-3.5 h-3.5" />
            <span>{showArchived ? 'Đang xem: Đã lưu trữ' : 'Đang dạy'}</span>
          </button>

          <select
            data-testid="lecturer-sg-sort-select"
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as any)}
            className="px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs font-semibold text-slate-700 outline-none"
          >
            <option value="pinned_updated">Ghim &amp; Mới nhất</option>
            <option value="pending_first">Chờ duyệt thành viên trước</option>
            <option value="member_count">Đông thành viên nhất</option>
            <option value="name_asc">Tên lớp A → Z</option>
          </select>
        </div>
      </div>
        </>
      )}

      {/* Main Split View */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* Left: Group Cards */}
        {!isEmbedded && (
        <div className="lg:col-span-4 space-y-2.5">
          {groups.length === 0 ? (
            <div className="bg-white border border-dashed border-slate-300 rounded-2xl p-6 text-center text-xs text-slate-500">
              Chưa có nhóm học tập nào. Hãy bấm <strong>Tạo nhóm học tập</strong> để bắt đầu.
            </div>
          ) : (
            groups.map((g) => {
              const active = g.id === selectedGroupId;
              return (
                <button
                  key={g.id}
                  type="button"
                  data-testid="lecturer-sg-select-card-btn"
                  onClick={() => setSelectedGroupId(g.id)}
                  className={`w-full text-left p-4 rounded-2xl border transition-all cursor-pointer ${
                    active
                      ? 'bg-teal-50/70 border-[#008689] shadow-sm'
                      : 'bg-white border-slate-200 hover:border-slate-300'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5">
                        {g.isPinned && <Pin className="w-3.5 h-3.5 text-amber-500 shrink-0" />}
                        <span className="text-sm font-extrabold text-slate-900 truncate">{g.name}</span>
                      </div>
                      <p className="text-[11px] text-slate-500 mt-0.5 truncate">
                        {g.subject} · {g.semester}
                      </p>
                    </div>
                    <span className="px-2 py-0.5 rounded-lg bg-slate-100 text-slate-800 font-mono text-[11px] font-bold shrink-0">
                      {g.joinCode}
                    </span>
                  </div>

                  <div className="mt-2.5 flex items-center justify-between text-[11px] text-slate-600">
                    <span className="inline-flex items-center gap-1">
                      <Users className="w-3.5 h-3.5 text-[#008689]" />
                      <span>{g.memberCount} HS/SV</span>
                    </span>
                    {g.pendingCount > 0 && (
                      <span className="px-2 py-0.5 rounded-full bg-rose-100 text-rose-700 font-bold text-[10px]">
                        {g.pendingCount} chờ duyệt
                      </span>
                    )}
                  </div>
                </button>
              );
            })
          )}
        </div>
        )}

        {/* Right: Selected Group Workspace */}
        <div className={isEmbedded ? 'lg:col-span-12' : 'lg:col-span-8'}>
          {!selectedGroup ? (
            <div className="bg-white border border-slate-200 rounded-2xl p-10 text-center text-xs text-slate-400">
              Chọn một nhóm học tập bên trái để quản lý bài giao, thành viên và bảng điểm.
            </div>
          ) : (
            <div className="bg-white border border-slate-200 rounded-2xl overflow-hidden shadow-xs">
              {/* Group Banner */}
              <div className="p-4 sm:p-5 border-b border-slate-100 bg-slate-50/70 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-base font-extrabold text-slate-900">{selectedGroup.name}</h3>
                    <span className="px-2.5 py-0.5 rounded-lg bg-[#008689]/10 text-[#008689] font-mono text-xs font-extrabold">
                      Mã lớp: {selectedGroup.joinCode}
                    </span>
                    {selectedGroup.myMemberRole === 'co_lecturer' && (
                      <span className="px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700 border border-indigo-200 text-[10px] font-bold">
                        Đồng giảng viên
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-slate-500 mt-0.5">
                    {selectedGroup.subject} · {selectedGroup.semester} · Chế độ vào:{' '}
                    <strong>
                      {selectedGroup.joinPolicy === 'auto'
                        ? 'Tự động vào bằng mã'
                        : selectedGroup.joinPolicy === 'approval'
                        ? 'Cần duyệt'
                        : 'Đang khóa'}
                    </strong>
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-1.5">
                  {activeStudyHuddleGroup && (
                    <button
                      type="button"
                      data-testid="lecturer-sg-huddle-btn"
                      onClick={() => huddle.handleOpenHuddleWithAudioPrime(activeStudyHuddleGroup)}
                      title="Gọi thoại Huddle cho cả lớp học tập"
                      className={`inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl text-xs font-bold cursor-pointer shadow-2xs transition-all ${
                        activeStudyHuddleInfo && activeStudyHuddleInfo.count > 0
                          ? 'bg-emerald-600 hover:bg-emerald-700 text-white ring-2 ring-emerald-300 animate-pulse'
                          : 'bg-[#008689] hover:bg-[#007375] text-white'
                      }`}
                    >
                      <Headphones className="w-3.5 h-3.5" />
                      <span>
                        {activeStudyHuddleInfo && activeStudyHuddleInfo.count > 0
                          ? `Huddle (${activeStudyHuddleInfo.count})`
                          : 'Gọi Huddle lớp'}
                      </span>
                    </button>
                  )}
                  <button
                    type="button"
                    data-testid="lecturer-sg-copy-code-btn"
                    onClick={() => {
                      void navigator.clipboard?.writeText(selectedGroup.joinCode);
                      onShowToast?.('success', 'Đã sao chép mã lớp', selectedGroup.joinCode);
                    }}
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-white border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer"
                  >
                    <Copy className="w-3.5 h-3.5" />
                    <span>Copy Mã</span>
                  </button>
                  <button
                    type="button"
                    data-testid="lecturer-sg-pin-btn"
                    onClick={() =>
                      void handleUpdateGroup(
                        selectedGroup.id,
                        { is_pinned: !selectedGroup.isPinned },
                        selectedGroup.isPinned ? 'Đã bỏ ghim nhóm.' : 'Đã ghim nhóm lên đầu.'
                      )
                    }
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-white border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer"
                  >
                    {selectedGroup.isPinned ? <PinOff className="w-3.5 h-3.5" /> : <Pin className="w-3.5 h-3.5" />}
                    <span>{selectedGroup.isPinned ? 'Bỏ ghim' : 'Ghim'}</span>
                  </button>
                  <button
                    type="button"
                    data-testid="lecturer-sg-archive-btn"
                    onClick={() =>
                      void handleUpdateGroup(
                        selectedGroup.id,
                        { is_archived: !selectedGroup.isArchived },
                        selectedGroup.isArchived ? 'Đã khôi phục nhóm.' : 'Đã lưu trữ nhóm.'
                      )
                    }
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-white border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer"
                  >
                    <Archive className="w-3.5 h-3.5" />
                    <span>{selectedGroup.isArchived ? 'Khôi phục' : 'Lưu trữ'}</span>
                  </button>
                </div>
              </div>

              {/* Inner Sub-tabs */}
              {activeStudyHuddleGroup && (
                <ActiveHuddleBanner
                  activeHuddle={activeStudyHuddleInfo}
                  isCurrentUserInHuddle={huddle.isHuddleOpen}
                  onJoinHuddle={() => huddle.handleOpenHuddleWithAudioPrime(activeStudyHuddleGroup)}
                />
              )}
              <div className="px-4 sm:px-5 py-2.5 border-b border-slate-100 flex items-center gap-2 overflow-x-auto">
                <button
                  type="button"
                  data-testid="lecturer-sg-tab-assignments-btn"
                  onClick={() => setInnerTab('assignments')}
                  className={`px-3 py-1.5 rounded-xl text-xs font-bold cursor-pointer whitespace-nowrap ${
                    innerTab === 'assignments' ? 'bg-[#008689] text-white' : 'text-slate-600 hover:bg-slate-100'
                  }`}
                >
                  Bài Ôn tập &amp; Thi thử ({assignments.length})
                </button>
                <button
                  type="button"
                  data-testid="lecturer-sg-tab-chat-btn"
                  onClick={() => setInnerTab('chat')}
                  className={`px-3 py-1.5 rounded-xl text-xs font-bold cursor-pointer whitespace-nowrap ${
                    innerTab === 'chat' ? 'bg-[#008689] text-white' : 'text-slate-600 hover:bg-slate-100'
                  }`}
                >
                  Thảo luận lớp
                </button>
                <button
                  type="button"
                  data-testid="lecturer-sg-tab-members-btn"
                  onClick={() => setInnerTab('members')}
                  className={`px-3 py-1.5 rounded-xl text-xs font-bold cursor-pointer whitespace-nowrap ${
                    innerTab === 'members' ? 'bg-[#008689] text-white' : 'text-slate-600 hover:bg-slate-100'
                  }`}
                >
                  Thành viên ({selectedGroup.memberCount})
                </button>
                <button
                  type="button"
                  data-testid="lecturer-sg-tab-announcements-btn"
                  onClick={() => setInnerTab('announcements')}
                  className={`px-3 py-1.5 rounded-xl text-xs font-bold cursor-pointer whitespace-nowrap ${
                    innerTab === 'announcements' ? 'bg-[#008689] text-white' : 'text-slate-600 hover:bg-slate-100'
                  }`}
                >
                  Thông báo lớp ({announcements.length})
                </button>
              </div>

              {/* Tab Content */}
              <div className="p-4 sm:p-5">
                {innerTab === 'chat' && (
                  <StudyGroupChatPanel
                    groupId={selectedGroup.id}
                    groupName={selectedGroup.name}
                    currentUser={currentUser}
                    isStaff
                    onSelectAssignment={() => setInnerTab('assignments')}
                    onShowToast={onShowToast}
                  />
                )}

                {innerTab === 'assignments' && (
                  <div className="space-y-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-bold text-slate-700">
                        Danh sách đề ôn tập / thi thử đã giao
                      </span>
                      <button
                        type="button"
                        data-testid="lecturer-sg-open-assign-modal-btn"
                        onClick={() => {
                          if (availableExamOptions.length > 0) {
                            setSelectedExamId(availableExamOptions[0].id);
                            setAsgTitle(availableExamOptions[0].title);
                          }
                          setShowAssignModal(true);
                        }}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-[#008689] text-white text-xs font-bold cursor-pointer"
                      >
                        <Plus className="w-3.5 h-3.5" />
                        <span>Giao bài từ Ngân hàng đề</span>
                      </button>
                    </div>

                    {assignments.length === 0 ? (
                      <div className="p-6 rounded-xl bg-slate-50 border border-slate-200 text-center text-xs text-slate-500">
                        Chưa giao bài nào cho nhóm này. Bấm <strong>Giao bài từ Ngân hàng đề</strong> để chọn đề và hẹn giờ tự mở.
                      </div>
                    ) : (
                      <div className="space-y-2.5">
                        {assignments.map((a) => {
                          const countdown = formatOpenCountdown(a.openAt, nowMs);
                          const effectiveStatus =
                            a.windowStatus === 'closed'
                              ? 'closed'
                              : countdown.isUpcoming
                              ? 'upcoming'
                              : 'open';
                          return (
                            <div
                              key={a.id}
                              className="p-3.5 rounded-xl border border-slate-200 bg-white space-y-2.5"
                            >
                              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                                <div className="space-y-1">
                                  <div className="flex flex-wrap items-center gap-2">
                                    <span className="text-xs font-extrabold text-slate-900">{a.title}</span>
                                    <span
                                      className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                                        effectiveStatus === 'open'
                                          ? 'bg-emerald-100 text-emerald-700'
                                          : effectiveStatus === 'upcoming'
                                          ? 'bg-amber-100 text-amber-800'
                                          : 'bg-slate-200 text-slate-600'
                                      }`}
                                    >
                                      {effectiveStatus === 'open'
                                        ? 'Đang mở'
                                        : effectiveStatus === 'upcoming'
                                        ? 'Sắp mở'
                                        : 'Đã đóng'}
                                    </span>
                                    <span className="px-2 py-0.5 rounded-full bg-teal-50 text-[#008689] text-[10px] font-bold">
                                      {a.mode === 'mock_exam' ? 'Thi thử' : 'Ôn tập'}
                                    </span>
                                  </div>
                                  <div className="text-[11px] text-slate-500 flex flex-wrap items-center gap-3">
                                    <span>{a.questionCount} câu · {a.durationMinutes} phút</span>
                                    {a.openAt && (
                                      <span className="inline-flex items-center gap-1">
                                        <CalendarClock className="w-3 h-3" />
                                        Mở: {new Date(a.openAt).toLocaleString('vi-VN')}
                                      </span>
                                    )}
                                  </div>
                                </div>

                                <div className="flex items-center gap-1 shrink-0">
                                  <button
                                    type="button"
                                    data-testid="lecturer-sg-live-monitor-btn"
                                    onClick={() => setMonitorTarget({ id: a.id, title: a.title })}
                                    title="Giám sát sinh viên đang làm bài & cảnh báo out web"
                                    className="w-8 h-8 rounded-lg bg-amber-50 hover:bg-amber-100 text-amber-700 inline-flex items-center justify-center cursor-pointer"
                                  >
                                    <Monitor className="w-4 h-4" />
                                  </button>
                                  <button
                                    type="button"
                                    data-testid="lecturer-sg-view-analytics-btn"
                                    onClick={() => void handleViewAnalytics(a.id)}
                                    title="Xem bảng điểm & thống kê câu sai"
                                    className="w-8 h-8 rounded-lg bg-indigo-50 hover:bg-indigo-100 text-indigo-700 inline-flex items-center justify-center cursor-pointer"
                                  >
                                    <BarChart3 className="w-4 h-4" />
                                  </button>
                                </div>
                              </div>

                              {effectiveStatus === 'upcoming' && a.openAt && (
                                <div className="px-3 py-2 rounded-xl bg-amber-50 border border-amber-200/80 flex flex-wrap items-center justify-between gap-2 text-[11px] text-amber-900">
                                  <div className="flex items-center gap-1.5 font-semibold">
                                    <Clock className="w-3.5 h-3.5 text-amber-600 shrink-0" />
                                    <span>Thông báo trong nhóm: Đề sắp mở làm bài kiểm tra</span>
                                  </div>
                                  <span className="font-mono font-black text-amber-800 bg-white px-2.5 py-0.5 rounded-lg border border-amber-200">
                                    Đếm ngược: {countdown.countdownText}
                                  </span>
                                </div>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>
                )}

                {innerTab === 'members' && (
                  <div className="space-y-3">
                    <form onSubmit={handleInviteCoLecturer} className="p-3 rounded-xl bg-teal-50/50 border border-teal-200/80 flex flex-col sm:flex-row items-stretch sm:items-center gap-2">
                      <input
                        type="email"
                        data-testid="lecturer-sg-invite-email-input"
                        value={inviteEmail}
                        onChange={(e) => setInviteEmail(e.target.value)}
                        placeholder="Mời Giảng viên B đồng giảng dạy (nhập email GV)..."
                        className="flex-1 px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs outline-none focus:border-[#008689]"
                      />
                      <button
                        type="submit"
                        data-testid="lecturer-sg-invite-submit-btn"
                        disabled={invitingLecturer || !inviteEmail.trim()}
                        className="px-3.5 py-2 rounded-xl bg-[#008689] hover:bg-[#007375] text-white text-xs font-bold cursor-pointer disabled:opacity-50 whitespace-nowrap"
                      >
                        {invitingLecturer ? 'Đang thêm...' : 'Mời Đồng Giảng Viên'}
                      </button>
                    </form>

                    {selectedGroup.pendingCount > 0 && (
                      <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 flex items-center justify-between gap-2">
                        <span className="text-xs font-bold text-amber-900">
                          Có {selectedGroup.pendingCount} học sinh/sinh viên đang chờ duyệt vào nhóm.
                        </span>
                        <button
                          type="button"
                          data-testid="lecturer-sg-approve-all-btn"
                          onClick={() => void handleMemberAction('all', 'approve_all')}
                          className="px-3 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-bold cursor-pointer"
                        >
                          Duyệt tất cả
                        </button>
                      </div>
                    )}

                    {members.length === 0 ? (
                      <div className="p-6 rounded-xl bg-slate-50 border border-slate-200 text-center text-xs text-slate-500">
                        Chưa có học sinh/sinh viên nào tham gia. Hãy gửi mã lớp <strong>{selectedGroup.joinCode}</strong> cho sinh viên.
                      </div>
                    ) : (
                      <div className="divide-y divide-slate-100 border border-slate-200 rounded-xl overflow-hidden">
                        {members.map((m) => (
                          <div key={m.id} className="p-3 flex items-center justify-between gap-2 bg-white text-xs">
                            <div>
                              <div className="font-bold text-slate-900 flex items-center gap-1.5 flex-wrap">
                                <span>{m.studentName} {m.studentCode && m.memberRole !== 'co_lecturer' ? `(${m.studentCode})` : ''}</span>
                                {m.memberRole === 'co_lecturer' && (
                                  <span className="px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-700 border border-indigo-200 text-[10px] font-bold">
                                    Đồng giảng viên
                                  </span>
                                )}
                              </div>
                              <div className="text-[11px] text-slate-500">{m.studentEmail}</div>
                            </div>
                            <div className="flex items-center gap-1.5">
                              {m.status === 'pending' ? (
                                <>
                                  <button
                                    type="button"
                                    data-testid="lecturer-sg-member-approve-btn"
                                    onClick={() => void handleMemberAction(m.id, 'approve')}
                                    className="p-1.5 rounded-lg bg-emerald-50 text-emerald-700 hover:bg-emerald-100 cursor-pointer"
                                    title="Duyệt"
                                  >
                                    <Check className="w-3.5 h-3.5" />
                                  </button>
                                  <button
                                    type="button"
                                    data-testid="lecturer-sg-member-reject-btn"
                                    onClick={() => void handleMemberAction(m.id, 'reject')}
                                    className="p-1.5 rounded-lg bg-rose-50 text-rose-700 hover:bg-rose-100 cursor-pointer"
                                    title="Từ chối"
                                  >
                                    <XCircle className="w-3.5 h-3.5" />
                                  </button>
                                </>
                              ) : (
                                <span className="px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 text-[10px] font-bold">
                                  {m.status === 'approved' ? 'Đã vào lớp' : m.status}
                                </span>
                              )}
                              {m.status === 'approved' && (
                                <button
                                  type="button"
                                  data-testid="lecturer-sg-member-remove-btn"
                                  onClick={() => void handleMemberAction(m.id, 'remove')}
                                  className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 cursor-pointer"
                                  title="Xóa khỏi nhóm"
                                >
                                  <Trash2 className="w-3.5 h-3.5" />
                                </button>
                              )}
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                {innerTab === 'announcements' && (
                  <div className="space-y-4">
                    <form onSubmit={handlePostAnnouncement} className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 space-y-2.5">
                      <input
                        data-testid="lecturer-sg-ann-title-input"
                        type="text"
                        value={annTitle}
                        onChange={(e) => setAnnTitle(e.target.value)}
                        placeholder="Tiêu đề thông báo cho lớp..."
                        className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs outline-none focus:border-[#008689]"
                      />
                      <textarea
                        data-testid="lecturer-sg-ann-content-textarea"
                        rows={2}
                        value={annContent}
                        onChange={(e) => setAnnContent(e.target.value)}
                        placeholder="Nội dung dặn dò ôn tập, lịch thi thử..."
                        className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs outline-none focus:border-[#008689]"
                      />
                      <div className="flex justify-end">
                        <button
                          type="submit"
                          data-testid="lecturer-sg-ann-submit-btn"
                          className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-[#008689] text-white text-xs font-bold cursor-pointer"
                        >
                          <Send className="w-3.5 h-3.5" />
                          <span>Đăng thông báo</span>
                        </button>
                      </div>
                    </form>

                    <div className="space-y-2">
                      {announcements.map((ann) => (
                        <div key={ann.id} className="p-3 rounded-xl border border-slate-200 bg-white text-xs">
                          <div className="flex items-center gap-1.5 font-bold text-slate-900">
                            <Megaphone className="w-3.5 h-3.5 text-[#008689]" />
                            <span>{ann.title}</span>
                          </div>
                          {ann.content && <p className="text-slate-600 mt-1 whitespace-pre-wrap">{ann.content}</p>}
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Create Group Modal */}
      {showCreateModal && (
        <div
          onClick={() => setShowCreateModal(false)}
          className="fixed inset-0 z-[120] bg-slate-950/60 backdrop-blur-sm flex items-center justify-center p-4"
        >
          <form
            onClick={(e) => e.stopPropagation()}
            onSubmit={handleCreateGroup}
            className="bg-white rounded-2xl border border-slate-200 shadow-2xl w-full max-w-md p-5 space-y-3"
          >
            <h3 className="text-sm font-extrabold text-slate-900">Tạo Nhóm Học Tập / Thi Thử Mới</h3>
            <input
              data-testid="lecturer-sg-new-name-input"
              required
              type="text"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              placeholder="Tên nhóm (VD: Cấu trúc Dữ liệu - K24A)"
              className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs outline-none focus:border-[#008689]"
            />
            <div className="grid grid-cols-2 gap-2">
              <input
                data-testid="lecturer-sg-new-subject-input"
                type="text"
                value={newSubject}
                onChange={(e) => setNewSubject(e.target.value)}
                placeholder="Môn học"
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs outline-none focus:border-[#008689]"
              />
              <input
                data-testid="lecturer-sg-new-semester-input"
                type="text"
                value={newSemester}
                onChange={(e) => setNewSemester(e.target.value)}
                placeholder="Học kỳ"
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs outline-none focus:border-[#008689]"
              />
            </div>
            <select
              data-testid="lecturer-sg-new-policy-select"
              value={newPolicy}
              onChange={(e) => setNewPolicy(e.target.value as any)}
              className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs bg-white outline-none"
            >
              <option value="auto">Sinh viên nhập mã vào thẳng lớp (Tự động duyệt)</option>
              <option value="approval">Sinh viên xin vào, Giảng viên duyệt thủ công</option>
              <option value="closed">Tạm khóa nhận thêm sinh viên</option>
            </select>
            <label className="flex items-center gap-2 text-xs text-slate-700 cursor-pointer">
              <input
                data-testid="lecturer-sg-new-public-checkbox"
                type="checkbox"
                checked={newPublic}
                onChange={(e) => setNewPublic(e.target.checked)}
              />
              <span>Hiển thị trong danh sách nhóm công khai để HS/SV tìm kiếm</span>
            </label>
            <textarea
              data-testid="lecturer-sg-new-desc-textarea"
              rows={2}
              value={newDesc}
              onChange={(e) => setNewDesc(e.target.value)}
              placeholder="Mô tả lớp học..."
              className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs outline-none focus:border-[#008689]"
            />
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                data-testid="lecturer-sg-create-cancel-btn"
                onClick={closeCreateModal}
                className="px-3.5 py-2 rounded-xl border border-slate-200 text-xs font-semibold text-slate-600 cursor-pointer"
              >
                Hủy
              </button>
              <button
                type="submit"
                data-testid="lecturer-sg-create-submit-btn"
                disabled={creating}
                className="px-4 py-2 rounded-xl bg-[#008689] text-white text-xs font-bold cursor-pointer disabled:opacity-50"
              >
                {creating ? <Loader2 className="w-3.5 h-3.5 animate-spin inline mr-1" /> : null}
                Tạo nhóm
              </button>
            </div>
            <div className="pt-3 border-t border-slate-100 space-y-2">
              <div className="text-[11px] font-bold text-slate-600">
                Hoặc nhập mã lớp / link mời để đồng giảng dạy cùng Giảng viên khác:
              </div>
              <div className="flex gap-2">
                <input
                  type="text"
                  data-testid="lecturer-sg-join-co-code-input"
                  value={joinCoCode}
                  onChange={(e) => setJoinCoCode(e.target.value)}
                  placeholder="Nhập mã lớp (VD: 9X79NP)..."
                  className="flex-1 px-3 py-2 rounded-xl border border-slate-200 font-mono text-xs outline-none focus:border-[#008689]"
                />
                <button
                  type="button"
                  data-testid="lecturer-sg-join-co-submit-btn"
                  disabled={joiningCo || !joinCoCode.trim()}
                  onClick={() => void handleJoinAsCoLecturer()}
                  className="px-3.5 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-bold cursor-pointer disabled:opacity-50 whitespace-nowrap"
                >
                  {joiningCo ? 'Đang vào...' : 'Tham gia GV'}
                </button>
              </div>
            </div>
          </form>
        </div>
      )}

      {/* Assign Exam Modal */}
      {showAssignModal && (
        <div
          onClick={() => setShowAssignModal(false)}
          className="fixed inset-0 z-[120] bg-slate-950/60 backdrop-blur-sm flex items-center justify-center p-4"
        >
          <form
            onClick={(e) => e.stopPropagation()}
            onSubmit={handleAssignExam}
            className="bg-white rounded-2xl border border-slate-200 shadow-2xl w-full max-w-lg p-5 space-y-3 max-h-[90vh] overflow-y-auto"
          >
            <h3 className="text-sm font-extrabold text-slate-900 flex items-center gap-2">
              <FileCheck2 className="w-4 h-4 text-[#008689]" />
              <span>Giao Bài Ôn Tập / Thi Thử Cho Nhóm</span>
            </h3>

            <div>
              <label className="block text-[11px] font-bold text-slate-600 mb-1">Chọn đề từ Ngân hàng đề</label>
              <select
                data-testid="lecturer-sg-assign-exam-select"
                value={selectedExamId}
                onChange={(e) => {
                  setSelectedExamId(e.target.value);
                  const found = availableExamOptions.find((ex) => ex.id === e.target.value);
                  if (found) setAsgTitle(found.title);
                }}
                className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs bg-white outline-none"
              >
                {availableExamOptions.length === 0 ? (
                  <option value="">(Chưa có đề nào trong Ngân hàng đề)</option>
                ) : (
                  availableExamOptions.map((ex) => (
                    <option key={ex.id} value={ex.id}>
                      {ex.title} ({ex.questions?.length || 0} câu)
                    </option>
                  ))
                )}
              </select>
            </div>

            <input
              data-testid="lecturer-sg-assign-title-input"
              type="text"
              value={asgTitle}
              onChange={(e) => setAsgTitle(e.target.value)}
              placeholder="Tên bài giao hiển thị cho HS/SV"
              className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs outline-none focus:border-[#008689]"
            />

            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <label className="block text-[11px] font-bold text-slate-600 mb-1">Chế độ</label>
                <select
                  data-testid="lecturer-sg-assign-mode-select"
                  value={asgMode}
                  onChange={(e) => setAsgMode(e.target.value as any)}
                  className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs bg-white outline-none"
                >
                  <option value="practice">Ôn tập (Practice)</option>
                  <option value="mock_exam">Thi thử (Mock Exam)</option>
                </select>
              </div>
              <div>
                <label className="block text-[11px] font-bold text-slate-600 mb-1">Công bố điểm &amp; câu sai</label>
                <select
                  data-testid="lecturer-sg-assign-result-policy-select"
                  value={asgResultPolicy}
                  onChange={(e) => setAsgResultPolicy(e.target.value as any)}
                  className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs bg-white outline-none"
                >
                  <option value="after_submit">Hiện điểm &amp; xem câu sai ngay khi nộp</option>
                  <option value="after_close">Chỉ xem câu sai sau khi hết giờ đóng bài</option>
                  <option value="score_only">Chỉ hiện điểm số, ẩn đáp án</option>
                </select>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <label className="block text-[11px] font-bold text-slate-600 mb-1">Tự động mở từ (tùy chọn)</label>
                <input
                  data-testid="lecturer-sg-assign-open-at-input"
                  type="datetime-local"
                  value={asgOpenAt}
                  onChange={(e) => setAsgOpenAt(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs outline-none"
                />
              </div>
              <div>
                <label className="block text-[11px] font-bold text-slate-600 mb-1">Tự động đóng lúc (tùy chọn)</label>
                <input
                  data-testid="lecturer-sg-assign-close-at-input"
                  type="datetime-local"
                  value={asgCloseAt}
                  onChange={(e) => setAsgCloseAt(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs outline-none"
                />
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <label className="block text-[11px] font-bold text-slate-600 mb-1">Thời lượng (phút)</label>
                <input
                  data-testid="lecturer-sg-assign-duration-input"
                  type="number"
                  min={1}
                  max={300}
                  value={asgDuration}
                  onChange={(e) => setAsgDuration(Number(e.target.value) || 30)}
                  className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs outline-none"
                />
              </div>
              <div>
                <label className="block text-[11px] font-bold text-slate-600 mb-1">Số lần làm (0 = không giới hạn)</label>
                <input
                  data-testid="lecturer-sg-assign-max-attempts-input"
                  type="number"
                  min={0}
                  max={50}
                  value={asgMaxAttempts}
                  onChange={(e) => setAsgMaxAttempts(Number(e.target.value) || 0)}
                  className="w-full px-3 py-2 rounded-xl border border-slate-200 text-xs outline-none"
                />
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-4 text-xs text-slate-700 pt-1">
              <label className="flex items-center gap-1.5 cursor-pointer">
                <input
                  data-testid="lecturer-sg-assign-shuffle-q-checkbox"
                  type="checkbox"
                  checked={asgShuffleQ}
                  onChange={(e) => setAsgShuffleQ(e.target.checked)}
                />
                <span>Trộn thứ tự câu hỏi</span>
              </label>
              <label className="flex items-center gap-1.5 cursor-pointer">
                <input
                  data-testid="lecturer-sg-assign-shuffle-opt-checkbox"
                  type="checkbox"
                  checked={asgShuffleOpt}
                  onChange={(e) => setAsgShuffleOpt(e.target.checked)}
                />
                <span>Trộn đáp án A/B/C/D</span>
              </label>
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                data-testid="lecturer-sg-assign-cancel-btn"
                onClick={() => setShowAssignModal(false)}
                className="px-3.5 py-2 rounded-xl border border-slate-200 text-xs font-semibold text-slate-600 cursor-pointer"
              >
                Hủy
              </button>
              <button
                type="submit"
                data-testid="lecturer-sg-assign-submit-btn"
                disabled={assigning || availableExamOptions.length === 0}
                className="px-4 py-2 rounded-xl bg-[#008689] text-white text-xs font-bold cursor-pointer disabled:opacity-50"
              >
                {assigning ? 'Đang giao...' : 'Xác nhận giao bài'}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Analytics Modal */}
      {analyticsData && (
        <div
          onClick={() => setAnalyticsData(null)}
          className="fixed inset-0 z-[130] bg-slate-950/60 backdrop-blur-sm flex items-center justify-center p-4"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="bg-white rounded-2xl border border-slate-200 shadow-2xl w-full max-w-2xl p-5 space-y-4 max-h-[88vh] overflow-y-auto"
          >
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-extrabold text-slate-900">
                Thống kê kết quả: {analyticsData?.assignment?.title}
              </h3>
              <button
                type="button"
                data-testid="lecturer-sg-analytics-close-btn"
                onClick={() => setAnalyticsData(null)}
                className="px-3 py-1 rounded-lg bg-slate-100 text-xs font-bold text-slate-700 cursor-pointer"
              >
                Đóng
              </button>
            </div>

            <div className="grid grid-cols-4 gap-2 text-center text-xs">
              <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200">
                <div className="text-[10px] text-slate-500">Lượt nộp</div>
                <div className="text-base font-extrabold text-slate-900">{analyticsData?.summary?.totalAttempts || 0}</div>
              </div>
              <div className="p-2.5 rounded-xl bg-teal-50 border border-teal-200">
                <div className="text-[10px] text-teal-700">Điểm TB</div>
                <div className="text-base font-extrabold text-[#008689]">{analyticsData?.summary?.avgScore ?? 0}</div>
              </div>
              <div className="p-2.5 rounded-xl bg-emerald-50 border border-emerald-200">
                <div className="text-[10px] text-emerald-700">Cao nhất</div>
                <div className="text-base font-extrabold text-emerald-700">{analyticsData?.summary?.maxScore ?? 0}</div>
              </div>
              <div className="p-2.5 rounded-xl bg-rose-50 border border-rose-200">
                <div className="text-[10px] text-rose-700">Thấp nhất</div>
                <div className="text-base font-extrabold text-rose-700">{analyticsData?.summary?.minScore ?? 0}</div>
              </div>
            </div>

            {Array.isArray(analyticsData?.topWrongQuestions) && analyticsData.topWrongQuestions.length > 0 && (
              <div className="space-y-1.5">
                <h4 className="text-xs font-bold text-rose-700">Câu hỏi sai nhiều nhất trong lớp:</h4>
                {analyticsData.topWrongQuestions.map((wq: any) => (
                  <div key={wq.questionId} className="p-2.5 rounded-xl bg-rose-50/70 border border-rose-200 text-xs flex items-center justify-between gap-2">
                    <span className="text-slate-800 line-clamp-2">{wq.content}</span>
                    <span className="px-2 py-0.5 rounded-full bg-rose-100 text-rose-800 font-bold shrink-0">
                      Sai {wq.wrongCount} ({wq.wrongRate}%)
                    </span>
                  </div>
                ))}
              </div>
            )}

            <div className="space-y-1.5">
              <h4 className="text-xs font-bold text-slate-700">Bảng điểm sinh viên:</h4>
              {(analyticsData?.submissions || []).length === 0 ? (
                <p className="text-xs text-slate-400">Chưa có sinh viên nào nộp bài.</p>
              ) : (
                <div className="divide-y divide-slate-100 border border-slate-200 rounded-xl overflow-hidden text-xs">
                  {(analyticsData.submissions || []).map((s: any) => (
                    <div key={s.attemptId} className="p-2.5 flex items-center justify-between bg-white">
                      <div>
                        <span className="font-bold text-slate-900">{s.studentName}</span>{' '}
                        <span className="text-slate-400">({s.studentEmail})</span>
                      </div>
                      <div className="flex items-center gap-3">
                        <span className="text-slate-500">
                          {s.correctCount}/{s.totalQuestions} câu
                        </span>
                        <span className="font-extrabold text-[#008689]">{s.score} đ</span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      <AssignmentLiveMonitorModal
        assignmentId={monitorTarget?.id || null}
        assignmentTitle={monitorTarget?.title}
        onClose={() => setMonitorTarget(null)}
      />

      {huddle.isHuddleOpen && (huddle.targetSession || activeStudyHuddleGroup) && (
        <HuddleCallModal
          group={activeStudyHuddleGroup}
          session={huddle.targetSession}
          currentUser={currentUser}
          onClose={() => {
            huddle.closeHuddle();
            void huddle.fetchActiveHuddles();
          }}
        />
      )}
    </div>
  );
};
