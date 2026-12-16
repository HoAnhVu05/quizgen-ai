import React, { useState, useEffect } from 'react';
import {
  X,
  User,
  GraduationCap,
  Building2,
  BookOpen,
  MessageSquare,
  UserPlus,
  UserCheck,
  UserMinus,
  UserX,
  Send,
  Lock,
  Globe,
  Share2,
  Calendar,
  Sparkles,
  Heart,
  FileText,
  MapPin,
  ExternalLink,
  Clock,
} from 'lucide-react';
import { PublicUserProfile, UserProfile } from '../types';
import { UserAvatar } from './common/UserAvatar';
import { getUserAvatarUrl, saveUserAvatarSync } from '../utils/avatarHelper';
import apiClient, { API_BASE } from '../services/apiClient';

interface PublicProfileModalProps {
  userEmail: string | null;
  userName?: string;
  isOpen: boolean;
  onClose: () => void;
  currentUser?: UserProfile | null;
  onStartDirectChat?: (targetEmail: string, targetName?: string) => void;
  onSendFriendRequest?: (targetEmail: string, targetName?: string, targetRole?: string) => void;
  onUnfriend?: (targetEmail: string, targetName?: string) => void;
  onCancelFriendRequest?: (targetEmail: string) => void;
  isFriend?: boolean;
  hasSentRequest?: boolean;
}

export const PublicProfileModal: React.FC<PublicProfileModalProps> = ({
  userEmail,
  userName,
  isOpen,
  onClose,
  currentUser,
  onStartDirectChat,
  onSendFriendRequest,
  onUnfriend,
  onCancelFriendRequest,
  isFriend: initialIsFriend,
  hasSentRequest: initialHasSentRequest,
}) => {
  const [profile, setProfile] = useState<PublicUserProfile | null>(null);
  const [activeTab, setActiveTab] = useState<'info' | 'textbooks' | 'posts'>('info');
  const [isFriend, setIsFriend] = useState(initialIsFriend || false);
  const [hasSentRequest, setHasSentRequest] = useState(initialHasSentRequest || false);

  useEffect(() => {
    setIsFriend(initialIsFriend || false);
  }, [initialIsFriend]);

  useEffect(() => {
    setHasSentRequest(initialHasSentRequest || false);
  }, [initialHasSentRequest]);

  useEffect(() => {
    if (!isOpen || (!userEmail && !userName)) return;

    let email = (userEmail || '').trim().toLowerCase();
    const cleanUName = (userName || '').toLowerCase().trim();

    // Nếu chưa có email nhưng có userName, tìm kiếm hoặc ánh xạ chuẩn xác
    if (!email && userName) {
      if (cleanUName.includes('vũ') || cleanUName.includes('anh vũ')) {
        email = 'avanimechannel@gmail.com';
      } else if (cleanUName.includes('hậu') || cleanUName.includes('liêu')) {
        email = 'lieuthanhau@gmail.com';
      } else if (cleanUName.includes('tân')) {
        email = 'nguyentann0804@gmail.com';
      } else if (cleanUName.includes('hân')) {
        email = 'hanbich1506@gmail.com';
      } else {
        email = `${userName.toLowerCase().replace(/[^a-z0-9]/g, '')}@uth.edu.vn`;
      }
    }

    const isMe = Boolean(
      email
        ? currentUser?.email && currentUser.email.toLowerCase() === email
        : currentUser?.fullName && userName && currentUser.fullName.toLowerCase() === cleanUName
    );

    // Load public shared textbooks
    let publicBooks: any[] = [];
    try {
      // 1. Get from shared books
      const sharedDocs = [
        {
          id: 'tb-001',
          name: 'BAI GIANG Tu tuong HCM - LLCT.pdf',
          totalPages: 102,
          chaptersCount: 12,
          subject: 'Lý Luận Chính Trị',
          authorEmail: 'hanbich1506@gmail.com',
          authorName: 'ThS. Hân Bích',
        },
        {
          id: 'tb-002',
          name: '2018-Operating System Concepts-10th.pdf',
          totalPages: 1278,
          chaptersCount: 20,
          subject: 'Hệ Điều Hành & Mạng',
          authorEmail: 'vuha3608@ut.edu.vn',
          authorName: 'TS. Hồ Anh Vũ',
        },
      ];

      // Add any custom shared books matching email
      const localBooks = JSON.parse(localStorage.getItem('quizgen_uploaded_documents') || '[]');
      const userBooks = localBooks
        .filter((b: any) => b && (b.isShared || b.is_shared) && b.authorEmail && b.authorEmail.toLowerCase() === email)
        .map((b: any) => ({
          id: b.id,
          name: b.name,
          totalPages: b.totalPages || 120,
          chaptersCount: b.chaptersCount || 5,
          subject: b.subject || 'Khoa Chuyên Ngành',
        }));

      publicBooks = [...sharedDocs.filter((b) => b.authorEmail?.toLowerCase() === email), ...userBooks];
    } catch {}

    // Load forum posts created by this user
    let userPosts: any[] = [];
    try {
      const savedPosts = JSON.parse(localStorage.getItem('quizgen_forum_posts') || '[]');
      userPosts = savedPosts
        .filter((p: any) => p && (p.authorEmail?.toLowerCase() === email || p.authorName === userName))
        .map((p: any) => ({
          id: p.id,
          title: p.title || 'Bài chia sẻ học thuật',
          content: p.content || '',
          createdAt: p.createdAt || 'Gần đây',
          likesCount: p.likes || 0,
          commentsCount: Array.isArray(p.comments) ? p.comments.length : 0,
        }));
    } catch {}

    // Fallback info based on known users or synthesized academic profile
    let academicTitle = 'ThS.';
    let faculty = 'Khoa Công nghệ Thông tin';
    let department = 'Bộ môn Kỹ thuật Phần mềm';
    let office = 'P. A2-304, Tòa nhà Trung tâm UTH';
    let subjects = 'Hệ điều hành, Kiến trúc Máy tính, An toàn Mạng';
    let researchFocus = 'Trí tuệ Nhân tạo, Hệ thống Nhúng & Cloud Computing';
    let bio = 'Giảng viên chuyên môn tại Đại học Giao thông Vận tải TP.HCM (UTH). Quan tâm đến nghiên cứu ứng dụng AI trong khảo thí và biên soạn ngân hàng câu hỏi chuẩn đầu ra.';

    if (email.includes('vuha') || email.includes('avanime') || (userName && userName.includes('Vũ'))) {
      academicTitle = 'TS.';
      department = 'Bộ Môn Mạng & Hệ Điều Hành';
      subjects = 'Hệ Điều Hành, Mạng Máy Tính, Điện toán Đám mây';
      researchFocus = 'Phân tích Dữ liệu Lớn, Khảo thí Tự động Hóa với AI';
    } else if (email.includes('hanbich') || (userName && userName.includes('Hân'))) {
      academicTitle = 'ThS.';
      faculty = 'Khoa Lý luận Chính trị';
      department = 'Tổ Bộ Môn Lý Luận Chính Trị';
      subjects = 'Triết học Mác - Lênin, Tư tưởng Hồ Chí Minh';
      researchFocus = 'Đổi mới Phương pháp Giảng dạy Học phần Đại cương';
    } else if (email === 'nguyentann0804@gmail.com') {
      academicTitle = 'ThS.';
      department = 'Bộ môn Khoa học Dữ liệu & AI';
      subjects = 'Cơ sở Dữ liệu Phân tán, Machine Learning, RAG Pipeline';
    }

    if (isMe && currentUser) {
      academicTitle = currentUser.academicTitle || academicTitle;
      faculty = currentUser.faculty || faculty;
      department = currentUser.department || department;
      office = currentUser.office || office;
      subjects = currentUser.subjects || subjects;
      researchFocus = currentUser.researchFocus || researchFocus;
      bio = currentUser.bio || bio;
    }

    const initialIsStudent = isMe && currentUser?.role === 'student';
    setActiveTab('info');
    setProfile({
      id: `usr-${email}`,
      email,
      fullName: isMe ? (currentUser?.fullName || userName || (initialIsStudent ? 'Sinh viên' : 'Giảng viên')) : (userName || email.split('@')[0]),
      academicTitle: initialIsStudent ? 'Sinh viên' : academicTitle,
      role: isMe ? (currentUser?.role || 'lecturer') : 'lecturer',
      faculty: initialIsStudent ? (currentUser?.faculty || currentUser?.university || '') : faculty,
      department: initialIsStudent ? (currentUser?.department || '') : department,
      office: initialIsStudent ? '' : office,
      subjects: initialIsStudent ? '' : subjects,
      researchFocus: initialIsStudent ? '' : researchFocus,
      bio: initialIsStudent
        ? (currentUser?.bio || 'Học sinh / Sinh viên tham gia học tập, ôn luyện và thi thử trên QuizGen AI.')
        : bio,
      avatarUrl: isMe ? (currentUser?.avatarUrl || '') : (getUserAvatarUrl(email, userName) || ''),
      avatarColor: 'bg-gradient-to-tr from-purple-600 to-indigo-600',
      isFriend: isFriend,
      hasPendingRequest: hasSentRequest,
      sharedTextbooks: initialIsStudent ? [] : publicBooks,
      forumPosts: userPosts,
    });

    // Khi xem tài khoản người khác, gọi trực tiếp API backend để đồng bộ ảnh đại diện thực tế (Google/upload)
    let isMounted = true;
    if (!isMe && email && email.includes('@')) {
      apiClient
        .fetch(`${API_BASE}/auth/users/lookup?email=${encodeURIComponent(email)}&for_profile=1`)
        .then((res) => (res.ok ? res.json() : null))
        .then((data) => {
          if (!isMounted || !data?.exists || !data?.user) return;
          const u = data.user;
          const serverAvatar = (u.avatarUrl || u.avatar_url || '').trim();
          if (serverAvatar) {
            saveUserAvatarSync(email, serverAvatar);
          }
          setProfile((prev) => {
            if (!prev || prev.email.toLowerCase() !== email) return prev;
            const resolvedRole = String(u.role || prev.role || 'lecturer').toLowerCase();
            if (resolvedRole === 'student') {
              return {
                ...prev,
                fullName: u.fullName || prev.fullName,
                role: 'student',
                academicTitle: u.academicTitle || 'Sinh viên',
                faculty: u.faculty || u.department || '',
                department: u.department || '',
                university: u.university || prev.university || '',
                office: u.officeRoom || u.office || '',
                subjects: u.primarySubjects || u.subjects || '',
                researchFocus: u.researchInterests || u.researchFocus || '',
                bio: u.bio || 'Học sinh / Sinh viên tham gia học tập, ôn luyện và thi thử trên QuizGen AI.',
                avatarUrl: serverAvatar || prev.avatarUrl,
                sharedTextbooks: [],
              };
            }
            return {
              ...prev,
              fullName: u.fullName || prev.fullName,
              role: resolvedRole as any,
              academicTitle: u.academicTitle !== undefined ? u.academicTitle : prev.academicTitle,
              faculty: u.faculty || prev.faculty,
              department: u.department || prev.department,
              university: u.university || prev.university,
              office: u.officeRoom || u.office || prev.office,
              subjects: u.primarySubjects || u.subjects || prev.subjects,
              researchFocus: u.researchInterests || u.researchFocus || prev.researchFocus,
              bio: u.bio || prev.bio,
              avatarUrl: serverAvatar || prev.avatarUrl,
            };
          });
        })
        .catch(() => {});

      // Đồng bộ trạng thái kết bạn thực tế từ CẢ student-service LẪN document-service (Q-Group giảng viên)
      if (currentUser?.email) {
        const myLower = currentUser.email.trim().toLowerCase();
        apiClient
          .fetch(`${API_BASE}/student/social/overview`)
          .then((res) => (res.ok ? res.json() : null))
          .then((sData) => {
            if (!isMounted || !sData) return;
            const contacts: any[] = Array.isArray(sData.contacts) ? sData.contacts : [];
            const sentReqs: any[] = Array.isArray(sData.sentRequests)
              ? sData.sentRequests
              : Array.isArray(sData.sentFriendRequests)
              ? sData.sentFriendRequests
              : [];
            if (contacts.some((c) => String(c.partnerEmail || '').trim().toLowerCase() === email)) {
              setIsFriend(true);
              setHasSentRequest(false);
            } else if (
              sentReqs.some(
                (r) =>
                  String(r.receiverEmail || r.targetEmail || '').trim().toLowerCase() === email &&
                  (!r.status || r.status === 'pending')
              )
            ) {
              setHasSentRequest(true);
            }
          })
          .catch(() => {});

        if (currentUser.role !== 'student') {
          apiClient
            .fetch(`${API_BASE}/documents/qgroups?email=${encodeURIComponent(myLower)}`)
            .then((res) => (res.ok ? res.json() : null))
            .then((groups) => {
              if (!isMounted || !Array.isArray(groups)) return;
              const matchedDm = groups.some((g: any) => {
                if ((!g?.isDirect && g?.type !== 'direct') || g?.isUnfriended) return false;
                const members = (g.members || []).map((m: any) => String(m).trim().toLowerCase());
                const owner = String(g.ownerEmail || '').trim().toLowerCase();
                const partner = String(g.directPartnerEmail || '').trim().toLowerCase();
                return (
                  (owner === email && partner === myLower) ||
                  (partner === email && owner === myLower) ||
                  (members.includes(email) && members.includes(myLower))
                );
              });
              if (matchedDm) {
                setIsFriend(true);
                setHasSentRequest(false);
              }
            })
            .catch(() => {});

          apiClient
            .fetch(`${API_BASE}/documents/friend-requests?email=${encodeURIComponent(myLower)}&type=sent`)
            .then((res) => (res.ok ? res.json() : null))
            .then((reqs) => {
              if (!isMounted || !Array.isArray(reqs)) return;
              const pendingSent = reqs.some(
                (r: any) =>
                  String(r?.targetEmail || r?.recipientEmail || '').trim().toLowerCase() === email &&
                  (!r?.status || r?.status === 'pending')
              );
              if (pendingSent) {
                setIsFriend((prevFr) => {
                  if (!prevFr) setHasSentRequest(true);
                  return prevFr;
                });
              }
            })
            .catch(() => {});
        }
      }
    }

    return () => {
      isMounted = false;
    };
  }, [isOpen, userEmail, userName, currentUser, initialIsFriend, initialHasSentRequest]);

  if (!isOpen || !profile) return null;

  const isMe = currentUser?.email?.toLowerCase() === profile.email.toLowerCase();

  const handleSendFriendAction = () => {
    if (onSendFriendRequest && profile) {
      onSendFriendRequest(profile.email, profile.fullName, profile.role);
      setHasSentRequest(true);
      setIsFriend(false);
    }
  };

  const handleCancelFriendRequestAction = () => {
    if (onCancelFriendRequest && profile) {
      onCancelFriendRequest(profile.email);
      setHasSentRequest(false);
    }
  };

  const handleUnfriendAction = () => {
    if (onUnfriend && profile) {
      onUnfriend(profile.email, profile.fullName);
      setIsFriend(false);
      setHasSentRequest(false);
    }
  };

  const handleStartChatAction = () => {
    if (onStartDirectChat && profile) {
      onStartDirectChat(profile.email, profile.fullName);
      onClose();
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center backdrop-blur-sm bg-slate-900/55 p-3 sm:p-4 animate-fade-in"
      onClick={onClose}
    >
      <div
        className="bg-white rounded-3xl max-w-2xl w-full border border-slate-200/90 shadow-2xl overflow-hidden flex flex-col max-h-[90vh]"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Cover Banner */}
        <div className="h-24 sm:h-28 bg-gradient-to-br from-[#008689] via-[#0d6e7a] to-[#142B45] relative shrink-0 overflow-hidden">
          <svg
            viewBox="0 0 600 140"
            preserveAspectRatio="none"
            className="absolute inset-0 w-full h-full opacity-20 pointer-events-none"
            aria-hidden="true"
          >
            <path
              d="M0,96 C150,140 280,35 440,86 C520,112 568,85 600,68 L600,140 L0,140 Z"
              fill="#ffffff"
            />
            <circle cx="520" cy="24" r="70" fill="#ffffff" fillOpacity="0.22" />
            <circle cx="95" cy="18" r="46" fill="#ffffff" fillOpacity="0.14" />
          </svg>
          <button
            type="button"
            data-testid="public-profile-close-btn"
            onClick={onClose}
            className="absolute top-3.5 right-3.5 w-8 h-8 rounded-full bg-white/15 hover:bg-white/25 backdrop-blur-md text-white flex items-center justify-center transition-colors cursor-pointer border border-white/20"
            title="Đóng"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Header with Avatar & Basic Info */}
        <div className="px-5 sm:px-6 pb-4 border-b border-slate-100 relative bg-white shrink-0">
          {/* Row 1: Overlapping Avatar on left + Action Buttons cleanly on right */}
          <div className="flex flex-wrap items-end justify-between gap-3 -mt-10 sm:-mt-12">
            <div className="w-20 h-20 sm:w-24 sm:h-24 rounded-2xl bg-white p-1 shadow-lg ring-1 ring-slate-200/80 shrink-0">
              <UserAvatar
                avatarUrl={isMe ? currentUser?.avatarUrl : profile.avatarUrl}
                name={profile.fullName}
                email={profile.email}
                size="2xl"
                rounded="rounded-xl"
                className="w-full h-full"
              />
            </div>

            {/* Actions for other users */}
            {!isMe && (
              <div className="flex items-center gap-2 shrink-0 flex-wrap pt-2">
                {isFriend ? (
                  <>
                    <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-emerald-50 text-emerald-700 font-bold text-xs border border-emerald-200">
                      <UserCheck className="w-3.5 h-3.5 text-emerald-600" />
                      {currentUser?.role === 'student'
                        ? profile.role === 'student'
                          ? 'Bạn bè'
                          : 'Giảng viên'
                        : profile.role === 'student'
                        ? 'Sinh viên'
                        : 'Đồng nghiệp'}
                    </span>
                    <button
                      type="button"
                      data-testid="public-profile-unfriend-btn"
                      onClick={handleUnfriendAction}
                      className="px-3 py-1.5 rounded-xl bg-rose-50 hover:bg-rose-100 text-rose-700 text-xs font-bold flex items-center gap-1.5 border border-rose-200 transition-colors cursor-pointer"
                      title="Hủy kết bạn với người này"
                    >
                      <UserMinus className="w-3.5 h-3.5 text-rose-600" />
                      Hủy kết bạn
                    </button>
                  </>
                ) : hasSentRequest ? (
                  <>
                    <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-amber-50 text-amber-800 font-semibold text-xs border border-amber-200">
                      <Clock className="w-3.5 h-3.5 text-amber-600" />
                      Đã gửi lời mời
                    </span>
                    <button
                      type="button"
                      data-testid="public-profile-cancel-request-btn"
                      onClick={handleCancelFriendRequestAction}
                      className="px-3 py-1.5 rounded-xl bg-slate-100 hover:bg-rose-50 hover:text-rose-700 text-slate-700 text-xs font-bold flex items-center gap-1.5 border border-slate-200 hover:border-rose-200 transition-colors cursor-pointer"
                      title="Thu hồi lời mời kết bạn"
                    >
                      <UserX className="w-3.5 h-3.5" />
                      Hủy lời mời
                    </button>
                  </>
                ) : (
                  <button
                    type="button"
                    data-testid="public-profile-add-friend-btn"
                    onClick={handleSendFriendAction}
                    className="px-3.5 py-1.5 rounded-xl bg-[#008689] hover:bg-[#006d70] text-white text-xs font-bold flex items-center gap-1.5 shadow-xs transition-colors cursor-pointer"
                    title="Gửi lời mời kết bạn"
                  >
                    <UserPlus className="w-3.5 h-3.5" />
                    Kết bạn
                  </button>
                )}

                <button
                  type="button"
                  data-testid="public-profile-chat-btn"
                  onClick={handleStartChatAction}
                  className="px-3.5 py-1.5 rounded-xl bg-[#142B45] hover:bg-slate-800 text-white text-xs font-bold flex items-center gap-1.5 shadow-xs transition-colors cursor-pointer"
                >
                  <Send className="w-3.5 h-3.5 text-teal-300" />
                  Nhắn tin
                </button>
              </div>
            )}
          </div>

          {/* Row 2: Full-width Name, Role Badge, Email & Department (100% on white background, no overlap) */}
          <div className="mt-3 mb-3.5 space-y-1">
            <div className="flex items-center gap-2 flex-wrap">
              <h3 className="text-base sm:text-lg font-extrabold text-slate-900 tracking-tight break-words">
                {profile.role !== 'student' && profile.academicTitle ? `${profile.academicTitle} ` : ''}
                {profile.fullName}
              </h3>
              <span
                className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold border shrink-0 ${
                  profile.role === 'student'
                    ? 'bg-indigo-50 text-indigo-700 border-indigo-200'
                    : 'bg-teal-50 text-[#008689] border-teal-200/80'
                }`}
              >
                {profile.role === 'student'
                  ? 'Học sinh / Sinh viên'
                  : profile.role === 'head_of_department'
                  ? 'Trưởng bộ môn'
                  : profile.role === 'admin'
                  ? 'Quản trị viên'
                  : 'Giảng viên'}
              </span>
            </div>
            <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-slate-500">
              <span className="font-mono break-all">{profile.email}</span>
              {profile.department && (
                <>
                  <span className="text-slate-300">•</span>
                  <span className="text-slate-600 font-medium">{profile.department}</span>
                </>
              )}
            </div>
          </div>

          {/* Bio snippet */}
          {profile.bio && (
            <p className="text-xs text-slate-600 leading-relaxed bg-slate-50/80 px-3.5 py-2.5 rounded-xl border border-slate-100 border-l-3 border-l-[#008689]">
              {profile.bio}
            </p>
          )}

          {/* Segmented Navigation Tabs */}
          <div className={`grid ${profile.role === 'student' ? 'grid-cols-2' : 'grid-cols-3'} gap-1 bg-slate-100/90 p-1 rounded-xl mt-3.5`}>
            <button
              type="button"
              data-testid="public-profile-tab-info-btn"
              onClick={() => setActiveTab('info')}
              className={`px-2.5 py-1.5 rounded-lg text-xs font-bold transition-all cursor-pointer truncate ${
                activeTab === 'info'
                  ? 'bg-white text-[#008689] shadow-xs'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              Hồ sơ công khai
            </button>
            {profile.role !== 'student' && (
              <button
                type="button"
                data-testid="public-profile-tab-textbooks-btn"
                onClick={() => setActiveTab('textbooks')}
                className={`px-2.5 py-1.5 rounded-lg text-xs font-bold transition-all flex items-center justify-center gap-1.5 cursor-pointer truncate ${
                  activeTab === 'textbooks'
                    ? 'bg-white text-[#008689] shadow-xs'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                <BookOpen className="w-3.5 h-3.5 shrink-0" />
                <span className="truncate">Giáo trình ({profile.sharedTextbooks.length})</span>
              </button>
            )}
            <button
              type="button"
              data-testid="public-profile-tab-posts-btn"
              onClick={() => setActiveTab('posts')}
              className={`px-2.5 py-1.5 rounded-lg text-xs font-bold transition-all flex items-center justify-center gap-1.5 cursor-pointer truncate ${
                activeTab === 'posts'
                  ? 'bg-white text-[#008689] shadow-xs'
                  : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <MessageSquare className="w-3.5 h-3.5 shrink-0" />
              <span className="truncate">Bài viết ({profile.forumPosts.length})</span>
            </button>
          </div>
        </div>

        {/* Tab Body Content */}
        <div className="p-5 sm:p-6 overflow-y-auto space-y-3.5 flex-1 min-h-[260px] bg-slate-50/40">
          {activeTab === 'info' && (
            <div className="space-y-3.5">
              {profile.role === 'student' ? (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div className="p-3.5 rounded-2xl bg-white border border-slate-200/80 shadow-2xs flex items-start gap-3">
                    <div className="w-8 h-8 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center shrink-0">
                      <GraduationCap className="w-4 h-4" />
                    </div>
                    <div className="min-w-0 space-y-0.5">
                      <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                        Trường / Đơn vị học tập
                      </span>
                      <p className="text-xs font-bold text-slate-800 leading-snug">
                        {profile.university || profile.faculty || 'Thành viên QuizGen AI'}
                      </p>
                      {profile.department && (
                        <p className="text-[11px] text-slate-500 leading-snug">{profile.department}</p>
                      )}
                    </div>
                  </div>

                  <div className="p-3.5 rounded-2xl bg-white border border-slate-200/80 shadow-2xs flex items-start gap-3">
                    <div className="w-8 h-8 rounded-xl bg-teal-50 text-[#008689] flex items-center justify-center shrink-0">
                      <User className="w-4 h-4" />
                    </div>
                    <div className="min-w-0 space-y-0.5">
                      <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                        Vai trò tài khoản
                      </span>
                      <p className="text-xs font-bold text-slate-800 leading-snug">Học sinh / Sinh viên</p>
                      <p className="text-[11px] text-slate-500 leading-snug">Tham gia kênh học tập, ôn luyện &amp; thi thử</p>
                    </div>
                  </div>
                </div>
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div className="p-3.5 rounded-2xl bg-white border border-slate-200/80 shadow-2xs flex items-start gap-3">
                    <div className="w-8 h-8 rounded-xl bg-teal-50 text-[#008689] flex items-center justify-center shrink-0">
                      <Building2 className="w-4 h-4" />
                    </div>
                    <div className="min-w-0 space-y-0.5">
                      <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                        Đơn vị công tác
                      </span>
                      <p className="text-xs font-bold text-slate-800 leading-snug">
                        {profile.faculty || 'Đại học Giao thông Vận tải TP.HCM'}
                      </p>
                      <p className="text-[11px] text-slate-500 leading-snug">{profile.department}</p>
                    </div>
                  </div>

                  <div className="p-3.5 rounded-2xl bg-white border border-slate-200/80 shadow-2xs flex items-start gap-3">
                    <div className="w-8 h-8 rounded-xl bg-sky-50 text-sky-600 flex items-center justify-center shrink-0">
                      <MapPin className="w-4 h-4" />
                    </div>
                    <div className="min-w-0 space-y-0.5">
                      <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                        Phòng làm việc / Lab
                      </span>
                      <p className="text-xs font-bold text-slate-800 leading-snug">{profile.office || 'P. A2-304'}</p>
                      <p className="text-[11px] text-slate-500 leading-snug">Cơ sở 1 (Số 2, Võ Oanh, P.25, Bình Thạnh)</p>
                    </div>
                  </div>
                </div>
              )}

              {profile.subjects && (
                <div className="p-3.5 rounded-2xl bg-white border border-slate-200/80 shadow-2xs space-y-2">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
                    <BookOpen className="w-3.5 h-3.5 text-[#008689]" />
                    Học phần &amp; Môn học phụ trách chính
                  </span>
                  <div className="flex flex-wrap gap-1.5">
                    {profile.subjects
                      .split(',')
                      .map((subj) => subj.trim())
                      .filter(Boolean)
                      .map((subj) => (
                        <span
                          key={subj}
                          className="px-2.5 py-1 rounded-lg bg-teal-50/70 text-[#006d70] border border-teal-200/60 text-[11px] font-semibold"
                        >
                          {subj}
                        </span>
                      ))}
                  </div>
                </div>
              )}

              {profile.researchFocus && (
                <div className="p-3.5 rounded-2xl bg-white border border-slate-200/80 shadow-2xs space-y-1.5">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
                    <Sparkles className="w-3.5 h-3.5 text-amber-500" />
                    Hướng nghiên cứu chuyên sâu
                  </span>
                  <p className="text-xs text-slate-700 leading-relaxed font-medium">
                    {profile.researchFocus}
                  </p>
                </div>
              )}

              <div className="px-3.5 py-2.5 rounded-xl bg-slate-100/80 border border-slate-200/70 text-[11px] text-slate-500 flex items-center gap-2">
                <Lock className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                <span>
                  Tài liệu, đề thi và thông tin ở chế độ Riêng tư (Private) luôn được ẩn khỏi hồ sơ công khai.
                </span>
              </div>
            </div>
          )}

          {activeTab === 'textbooks' && (
            <div className="space-y-2.5">
              {profile.sharedTextbooks.length === 0 ? (
                <div className="p-10 text-center text-slate-400 space-y-2 bg-white rounded-2xl border border-dashed border-slate-200">
                  <BookOpen className="w-9 h-9 mx-auto text-slate-300" />
                  <p className="text-xs font-bold text-slate-600">Chưa có giáo trình công khai nào</p>
                  <p className="text-[11px]">Giảng viên này chưa chia sẻ tài liệu lên Thư viện dùng chung.</p>
                </div>
              ) : (
                profile.sharedTextbooks.map((book) => (
                  <div
                    key={book.id}
                    className="p-3.5 rounded-2xl border border-slate-200/80 bg-white hover:border-[#008689]/40 hover:shadow-xs transition-all flex items-center justify-between gap-3"
                  >
                    <div className="flex items-center gap-3 min-w-0">
                      <div className="w-9 h-9 rounded-xl bg-teal-50 text-[#008689] flex items-center justify-center shrink-0">
                        <FileText className="w-4 h-4" />
                      </div>
                      <div className="min-w-0">
                        <h4 className="text-xs font-bold text-slate-900 truncate">{book.name}</h4>
                        <p className="text-[10px] text-slate-500 mt-0.5">
                          {book.subject || 'Khoa Chuyên ngành'} • {book.totalPages} trang • {book.chaptersCount} chương mục
                        </p>
                      </div>
                    </div>

                    <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[10px] font-bold bg-teal-50 text-[#008689] border border-teal-200/80 shrink-0">
                      <Globe className="w-3 h-3" />
                      Công khai
                    </span>
                  </div>
                ))
              )}
            </div>
          )}

          {activeTab === 'posts' && (
            <div className="space-y-2.5">
              {profile.forumPosts.length === 0 ? (
                <div className="p-10 text-center text-slate-400 space-y-2 bg-white rounded-2xl border border-dashed border-slate-200">
                  <MessageSquare className="w-9 h-9 mx-auto text-slate-300" />
                  <p className="text-xs font-bold text-slate-600">Chưa có bài viết thảo luận nào</p>
                  <p className="text-[11px]">Giảng viên này chưa đăng bài viết nào trên Diễn đàn Học thuật.</p>
                </div>
              ) : (
                profile.forumPosts.map((post) => (
                  <div
                    key={post.id}
                    className="p-4 rounded-2xl border border-slate-200/80 bg-white hover:border-[#008689]/40 hover:shadow-xs transition-all space-y-2"
                  >
                    <h4 className="text-xs font-bold text-slate-900 leading-snug">{post.title}</h4>
                    <p className="text-xs text-slate-600 line-clamp-2 leading-relaxed">{post.content}</p>
                    <div className="flex items-center gap-4 text-[11px] text-slate-400 pt-1.5 border-t border-slate-100">
                      <span>{post.createdAt}</span>
                      <span className="flex items-center gap-1 text-rose-500">
                        <Heart className="w-3 h-3 fill-rose-500" /> {post.likesCount}
                      </span>
                      <span className="flex items-center gap-1 text-slate-500">
                        <MessageSquare className="w-3 h-3" /> {post.commentsCount} bình luận
                      </span>
                    </div>
                  </div>
                ))
              )}
            </div>
          )}
        </div>

        {/* Modal Footer */}
        <div className="px-5 sm:px-6 py-3.5 bg-white border-t border-slate-100 flex items-center justify-between shrink-0">
          <span className="text-[11px] text-slate-400">
            Hồ sơ học thuật chuẩn hóa QuizGen AI
          </span>
          <button
            type="button"
            data-testid="public-profile-footer-close-btn"
            onClick={onClose}
            className="px-4 py-1.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-bold transition-colors cursor-pointer"
          >
            Đóng
          </button>
        </div>
      </div>
    </div>
  );
};
