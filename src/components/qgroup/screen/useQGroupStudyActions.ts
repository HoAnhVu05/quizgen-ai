import React, { useCallback } from 'react';
import type { QGroup, QGroupMessage, UserProfile } from '../../../types';
import apiClient, { API_BASE } from '../../../services/apiClient';
import type { StudyGroupSummary } from '../studyGroupTypes';
import type { SebAttemptPayload } from '../../student/SebExamRunnerModal';
import type { ConfirmDialogState } from './useQGroupStudyGroups';

interface UseQGroupStudyActionsArgs {
  isStudent: boolean;
  currentUser?: UserProfile | null;
  selectedGroupIdRef: React.MutableRefObject<string>;
  selectedStudyGroupIdRef: React.MutableRefObject<string>;
  qgroupsRef: React.MutableRefObject<QGroup[]>;
  setStudyGroups: React.Dispatch<React.SetStateAction<StudyGroupSummary[]>>;
  setStudyChannelMessagesByGroupId: React.Dispatch<React.SetStateAction<Record<string, QGroupMessage[]>>>;
  setQgroups: React.Dispatch<React.SetStateAction<QGroup[]>>;
  setSelectedStudyGroupId: (id: string) => void;
  setSelectedGroupId: (id: string) => void;
  setShowMobileChat: (show: boolean) => void;
  setMenuGroupId: (id: string | null) => void;
  setConfirmDialog: React.Dispatch<React.SetStateAction<ConfirmDialogState | null>>;
  setSebAttempt: React.Dispatch<React.SetStateAction<SebAttemptPayload | null>>;
  onTogglePinConversation: (g: QGroup) => void;
  onShowToast: (
    type: 'success' | 'info' | 'warning' | 'error',
    title: string,
    message: string,
    onClick?: () => void
  ) => void;
}

export function useQGroupStudyActions({
  isStudent,
  currentUser,
  selectedGroupIdRef,
  selectedStudyGroupIdRef,
  qgroupsRef,
  setStudyGroups,
  setStudyChannelMessagesByGroupId,
  setQgroups,
  setSelectedStudyGroupId,
  setSelectedGroupId,
  setShowMobileChat,
  setMenuGroupId,
  setConfirmDialog,
  setSebAttempt,
  onTogglePinConversation,
  onShowToast,
}: UseQGroupStudyActionsArgs) {
  const handleStartSebAssignment = useCallback(
    async (assignmentId: string) => {
      if (!currentUser?.email) return;
      try {
        const res = await apiClient.fetch(
          `${API_BASE}/student/assignments/${encodeURIComponent(assignmentId)}/start`,
          {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              student_id: currentUser.id,
              student_email: currentUser.email,
              student_name: currentUser.fullName,
            }),
          }
        );
        const data = await res.json().catch(() => ({}));
        if (!res.ok || !data?.attempt) {
          onShowToast('warning', 'Chưa thể làm bài', data?.detail || 'Vui lòng thử lại sau.');
          return;
        }
        setSebAttempt(data.attempt as SebAttemptPayload);
      } catch {
        onShowToast('error', 'Lỗi kết nối', 'Không thể khởi tạo phiên làm bài thi.');
      }
    },
    [currentUser, onShowToast, setSebAttempt]
  );

  const handleTogglePinStudyMessage = useCallback(
    async (groupId: string, msgId: string) => {
      try {
        const res = await apiClient.fetch(
          `${API_BASE}/student/groups/${encodeURIComponent(groupId)}/messages/${encodeURIComponent(msgId)}/pin`,
          { method: 'POST' }
        );
        if (res.ok) {
          const data = await res.json().catch(() => ({}));
          const nextPinned = Boolean(data?.isPinned);
          setStudyChannelMessagesByGroupId((prev) => ({
            ...prev,
            [groupId]: (prev[groupId] || []).map((m) => (m.id === msgId ? { ...m, isPinned: nextPinned } : m)),
          }));
          onShowToast('success', nextPinned ? 'Đã ghim tin nhắn' : 'Đã bỏ ghim', nextPinned ? 'Tin nhắn đã được ghim lên đầu kênh học tập.' : 'Đã gỡ ghim tin nhắn.');
        } else {
          const err = await res.json().catch(() => ({}));
          onShowToast('error', 'Không thể ghim', err?.detail || 'Lỗi ghim tin nhắn trong kênh học tập.');
        }
      } catch {
        onShowToast('error', 'Lỗi kết nối', 'Không thể cập nhật trạng thái ghim.');
      }
    },
    [onShowToast, setStudyChannelMessagesByGroupId]
  );

  const handlePatchStudyGroup = useCallback(
    async (sg: StudyGroupSummary, patch: Record<string, any>, successMsg: string) => {
      try {
        const res = await apiClient.fetch(`${API_BASE}/student/groups/${encodeURIComponent(sg.id)}`, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(patch),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok || !data?.group) {
          onShowToast('error', 'Không thể cập nhật lớp', data?.detail || 'Vui lòng thử lại.');
          return;
        }
        setStudyGroups((prev) => [data.group, ...prev.filter((item) => item.id !== data.group.id)]);
        window.dispatchEvent(new CustomEvent('quanta:study-groups-sync', { detail: { action: 'update', group: data.group, select: false } }));
        onShowToast('success', 'Đã cập nhật lớp học tập', successMsg);
        setMenuGroupId(null);
      } catch {
        onShowToast('error', 'Lỗi kết nối', 'Không thể cập nhật lớp học tập.');
      }
    },
    [onShowToast, setMenuGroupId, setStudyGroups]
  );

  const confirmRemoveStudyGroup = useCallback(
    (sg: StudyGroupSummary, mode: 'delete' | 'leave') => {
      setMenuGroupId(null);
      const isDel = mode === 'delete';
      setConfirmDialog({
        isOpen: true,
        title: isDel ? 'Xóa lớp học tập' : 'Rời khỏi lớp học tập',
        message: isDel
          ? `Thầy/Cô có chắc chắn muốn xóa lớp "${sg.name}"? Toàn bộ bài ôn tập, điểm số và tin nhắn trong lớp này sẽ bị xóa vĩnh viễn.`
          : `Bạn có chắc muốn rời khỏi lớp "${sg.name}"? Bạn có thể tham gia lại bằng mã lớp bất cứ lúc nào.`,
        confirmText: isDel ? 'Xóa lớp học tập' : 'Rời khỏi lớp',
        variant: 'danger',
        onConfirm: async () => {
          setConfirmDialog(null);
          try {
            const res = await apiClient.fetch(
              isDel ? `${API_BASE}/student/groups/${encodeURIComponent(sg.id)}` : `${API_BASE}/student/groups/${encodeURIComponent(sg.id)}/leave`,
              { method: isDel ? 'DELETE' : 'POST' }
            );
            const data = await res.json().catch(() => ({}));
            if (!res.ok) {
              onShowToast('error', isDel ? 'Không thể xóa lớp' : 'Không thể rời lớp', data?.detail || (isDel ? 'Chỉ Giảng viên tạo lớp mới được xóa.' : 'Vui lòng thử lại.'));
              return;
            }
            setStudyGroups((prev) => prev.filter((item) => item.id !== sg.id));
            setQgroups((prev) => prev.filter((g) => g.id !== sg.id));
            if (selectedStudyGroupIdRef.current === sg.id) setSelectedStudyGroupId('');
            if (selectedGroupIdRef.current === sg.id) {
              setSelectedGroupId('');
              setShowMobileChat(false);
            }
            window.dispatchEvent(new CustomEvent('quanta:study-groups-sync', { detail: { action: isDel ? 'delete' : 'leave_group', deletedGroupId: sg.id } }));
            onShowToast(isDel ? 'success' : 'info', isDel ? 'Đã xóa lớp học tập' : 'Đã rời khỏi lớp', sg.name);
          } catch {
            onShowToast('error', 'Lỗi kết nối', isDel ? 'Không thể xóa lớp học tập.' : 'Không thể rời lớp học tập.');
          }
        },
      });
    },
    [onShowToast, selectedGroupIdRef, selectedStudyGroupIdRef, setConfirmDialog, setMenuGroupId, setQgroups, setSelectedGroupId, setSelectedStudyGroupId, setShowMobileChat, setStudyGroups]
  );

  const handleDeleteStudyGroup = useCallback((sg: StudyGroupSummary) => confirmRemoveStudyGroup(sg, 'delete'), [confirmRemoveStudyGroup]);
  const handleLeaveStudyGroup = useCallback((sg: StudyGroupSummary) => confirmRemoveStudyGroup(sg, 'leave'), [confirmRemoveStudyGroup]);

  const handlePinStudyGroupMessageOrConversation = useCallback(
    (sg: StudyGroupSummary) => {
      if (!isStudent) {
        void handlePatchStudyGroup(sg, { is_pinned: !sg.isPinned }, sg.isPinned ? 'Đã bỏ ghim lớp.' : 'Đã ghim lớp lên đầu.');
        return;
      }
      const qg = qgroupsRef.current.find((g) => g.id === sg.id);
      if (qg) onTogglePinConversation(qg);
      setMenuGroupId(null);
    },
    [isStudent, handlePatchStudyGroup, qgroupsRef, onTogglePinConversation, setMenuGroupId]
  );

  return {
    handleStartSebAssignment,
    handleTogglePinStudyMessage,
    handlePatchStudyGroup,
    handleDeleteStudyGroup,
    handleLeaveStudyGroup,
    handlePinStudyGroupMessageOrConversation,
  };
}
