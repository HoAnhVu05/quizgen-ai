import React, { useCallback, useEffect, useRef, useState } from 'react';
import { UserProfile } from '../../types';
import { runCommand } from '../../services/quantaCommandRegistry';

export const ACADEMIC_TITLES = [
  { value: '', label: 'Không có' },
  { value: 'CN.', label: 'CN. (Cử nhân)' },
  { value: 'KS.', label: 'KS. (Kỹ sư)' },
  { value: 'ThS.', label: 'ThS. (Thạc sĩ)' },
  { value: 'TS.', label: 'TS. (Tiến sĩ)' },
  { value: 'PGS. TS.', label: 'PGS. TS. (Phó Giáo sư)' },
  { value: 'GS. TS.', label: 'GS. TS. (Giáo sư)' },
];

export const STUDENT_TITLES = [
  { value: '', label: 'Không có' },
  { value: 'Sinh viên', label: 'Sinh viên (Đại học / CĐ)' },
  { value: 'Học sinh', label: 'Học sinh (THPT / THCS)' },
  { value: 'Học viên', label: 'Học viên (Cao học / Khóa học)' },
];

export function useUserProfileState(params: {
  isOpen: boolean;
  onClose: () => void;
  currentUser: UserProfile | null;
  onUpdateProfile: (updates: Partial<UserProfile>) => void;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
  initialTab?: 'profile' | 'academic' | 'security';
}) {
  const { isOpen, onClose, currentUser, onUpdateProfile, onShowToast, initialTab } = params;
  const isStudent = currentUser?.role === 'student';
  const titleOptions = isStudent ? STUDENT_TITLES : ACADEMIC_TITLES;

  const [activeTab, setActiveTab] = useState<'profile' | 'academic' | 'security'>('profile');
  const [draftTitle, setDraftTitle] = useState('');
  const [draftName, setDraftName] = useState('');
  const [draftStaffId, setDraftStaffId] = useState('');
  const [draftPosition, setDraftPosition] = useState('');
  const [draftFaculty, setDraftFaculty] = useState('');
  const [draftDept, setDraftDept] = useState('');
  const [draftUniversity, setDraftUniversity] = useState('');
  const [draftPhone, setDraftPhone] = useState('');
  const [draftOffice, setDraftOffice] = useState('');
  const [draftSubjects, setDraftSubjects] = useState('');
  const [draftResearch, setDraftResearch] = useState('');
  const [draftBio, setDraftBio] = useState('');
  const [draftAvatarUrl, setDraftAvatarUrl] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isRevokingSessions, setIsRevokingSessions] = useState(false);
  const [showRevokeConfirmModal, setShowRevokeConfirmModal] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const wasOpenRef = useRef(false);
  const lastUserEmailRef = useRef('');

  const handleRevokeOtherSessions = () => setShowRevokeConfirmModal(true);

  const confirmRevokeOtherSessions = async () => {
    setShowRevokeConfirmModal(false);
    setIsRevokingSessions(true);
    try {
      const res = await runCommand('account.manage', {
        action: 'revoke_sessions',
        skipVisual: true,
        skipNavigate: true,
      });
      if (!res.ok) {
        onShowToast('error', 'Lỗi đăng xuất từ xa', res.error || 'Không thể đăng xuất các thiết bị khác.');
        return;
      }
      onShowToast(
        'success',
        'Đã đăng xuất các thiết bị khác',
        res.data?.message || 'Toàn bộ phiên làm việc khác đã được thu hồi an toàn.'
      );
    } catch (err: any) {
      onShowToast('error', 'Lỗi đăng xuất từ xa', err.message || 'Không thể đăng xuất các thiết bị khác.');
    } finally {
      setIsRevokingSessions(false);
    }
  };

  const syncDraftsFromUser = useCallback((user: UserProfile) => {
    setDraftTitle(user.academicTitle || '');
    setDraftName(user.fullName || '');
    setDraftStaffId(user.staffId || '');
    setDraftPosition(user.academicPosition || '');
    setDraftFaculty(user.faculty || user.department || '');
    setDraftDept(user.department || '');
    setDraftUniversity(user.university || '');
    setDraftPhone(user.phoneNumber || '');
    setDraftOffice(user.officeRoom || '');
    setDraftSubjects(user.primarySubjects || '');
    setDraftResearch(user.researchInterests || '');
    setDraftBio(user.bio || '');
    setDraftAvatarUrl(user.avatarUrl || '');
  }, []);

  useEffect(() => {
    const curEmail = String(currentUser?.email || '').trim().toLowerCase();
    const openedNow = isOpen && (!wasOpenRef.current || curEmail !== lastUserEmailRef.current);
    wasOpenRef.current = isOpen;
    if (currentUser && openedNow) {
      lastUserEmailRef.current = curEmail;
      syncDraftsFromUser(currentUser);
    }
  }, [currentUser, isOpen, syncDraftsFromUser]);

  useEffect(() => {
    const onReplayReset = (e: Event) => {
      const targetDomain = (e as CustomEvent)?.detail?.targetDomain;
      if (targetDomain && targetDomain !== 'profile') return;
      if (currentUser) syncDraftsFromUser(currentUser);
    };
    window.addEventListener('quanta:replay-reset', onReplayReset);
    return () => window.removeEventListener('quanta:replay-reset', onReplayReset);
  }, [currentUser, syncDraftsFromUser]);

  useEffect(() => {
    if (isOpen && (initialTab === 'profile' || initialTab === 'academic' || initialTab === 'security')) {
      setActiveTab(initialTab);
    }
  }, [isOpen, initialTab]);

  useEffect(() => {
    const onOpenProfile = (e: Event) => {
      const tab = (e as CustomEvent)?.detail?.tab;
      if (tab === 'profile' || tab === 'academic' || tab === 'security') {
        setActiveTab(tab);
      }
    };
    window.addEventListener('quanta:open-profile', onOpenProfile);
    return () => window.removeEventListener('quanta:open-profile', onOpenProfile);
  }, []);

  const handleAvatarFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (!file.type.startsWith('image/')) {
      onShowToast('error', 'Định dạng không hợp lệ', 'Vui lòng chọn tệp hình ảnh (PNG, JPG, WEBP, GIF).');
      return;
    }
    if (file.size > 5 * 1024 * 1024) {
      onShowToast('warning', 'Tệp quá lớn', 'Kích thước ảnh đại diện tối đa là 5MB.');
      return;
    }
    const reader = new FileReader();
    reader.onload = (event) => {
      const rawDataUrl = event.target?.result as string;
      const img = new Image();
      img.onload = () => {
        const canvas = document.createElement('canvas');
        const maxDim = 400;
        let w = img.width;
        let h = img.height;
        if (w > maxDim || h > maxDim) {
          if (w > h) {
            h = Math.round((h * maxDim) / w);
            w = maxDim;
          } else {
            w = Math.round((w * maxDim) / h);
            h = maxDim;
          }
        }
        canvas.width = w;
        canvas.height = h;
        const ctx = canvas.getContext('2d');
        if (ctx) {
          ctx.drawImage(img, 0, 0, w, h);
          setDraftAvatarUrl(canvas.toDataURL('image/jpeg', 0.88));
          onShowToast('info', 'Đã tải ảnh lên', 'Ảnh đã sẵn sàng. Nhấn "Lưu thay đổi" để đồng bộ toàn hệ thống.');
        }
      };
      img.src = rawDataUrl;
    };
    reader.readAsDataURL(file);
    e.target.value = '';
  };

  const handleReverseName = () => {
    const parts = draftName.trim().split(/\s+/);
    if (parts.length > 1) {
      setDraftName(parts.reverse().join(' '));
      onShowToast('info', 'Đã đảo thứ tự Tên', 'Đã hoán đổi vị trí Họ và Tên phù hợp với format Việt Nam.');
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!draftName.trim()) {
      onShowToast('warning', 'Thiếu thông tin', 'Họ và tên giảng viên không được để trống.');
      return;
    }
    const updates: Partial<UserProfile> = {
      fullName: draftName.trim(),
      academicTitle: draftTitle.trim(),
      staffId: draftStaffId.trim(),
      academicPosition: draftPosition.trim(),
      department: draftDept.trim(),
      faculty: draftFaculty.trim(),
      university: draftUniversity.trim(),
      phoneNumber: draftPhone.trim(),
      officeRoom: draftOffice.trim(),
      primarySubjects: draftSubjects.trim(),
      researchInterests: draftResearch.trim(),
      bio: draftBio.trim(),
      avatarUrl: draftAvatarUrl.trim(),
    };
    setIsSubmitting(true);
    try {
      const res = await runCommand('account.manage', {
        action: 'update_profile',
        email: currentUser?.email,
        ...updates,
        skipVisual: true,
        skipNavigate: true,
      });
      if (res.status === 'not_found') {
        onUpdateProfile(updates);
      } else if (!res.ok) {
        if (res.data?.httpStatus === 401 || res.data?.httpStatus === 403) {
          onShowToast(
            'warning',
            'Phiên tab khác tài khoản',
            res.error || 'Trình duyệt vừa đăng nhập tài khoản khác ở tab khác. Hãy tải lại tab này để đồng bộ đúng phiên trước khi lưu hồ sơ.'
          );
        } else {
          onShowToast('error', 'Không thể cập nhật hồ sơ', res.error || 'Không thể lưu hồ sơ Giảng viên lên máy chủ.');
        }
        return;
      }
      onShowToast('success', 'Cập nhật thành công', 'Hồ sơ Giảng viên và thông tin học thuật đã được lưu an toàn.');
      onClose();
    } finally {
      setIsSubmitting(false);
    }
  };

  return {
    isStudent, titleOptions, activeTab, setActiveTab,
    draftTitle, setDraftTitle, draftName, setDraftName,
    draftStaffId, setDraftStaffId, draftPosition, setDraftPosition,
    draftFaculty, setDraftFaculty, draftDept, setDraftDept,
    draftUniversity, setDraftUniversity, draftPhone, setDraftPhone,
    draftOffice, setDraftOffice, draftSubjects, setDraftSubjects,
    draftResearch, setDraftResearch, draftBio, setDraftBio,
    draftAvatarUrl, setDraftAvatarUrl, isSubmitting,
    isRevokingSessions, showRevokeConfirmModal, setShowRevokeConfirmModal,
    fileInputRef, handleRevokeOtherSessions, confirmRevokeOtherSessions,
    handleAvatarFileChange, handleReverseName, handleSubmit,
  };
}
