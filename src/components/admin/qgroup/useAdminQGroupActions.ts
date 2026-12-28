import React, { useEffect, useMemo, useState } from 'react';
import apiClient, { API_BASE } from '../../../services/apiClient';
import { broadcastSystemConfig, getCachedSystemConfig } from '../../../utils/systemConfig';
import { StudyInspectTab } from '../../common/StudyAssignmentInspectPanel';

interface UseAdminQGroupActionsParams {
  actorEmail: string;
  actorName: string;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export function useAdminQGroupActions({ actorEmail, actorName, onShowToast }: UseAdminQGroupActionsParams) {
  const [groups, setGroups] = useState<any[]>([]);
  const [studyGroups, setStudyGroups] = useState<any[]>([]);
  const [qgroupEnabled, setQgroupEnabled] = useState(true);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState<'all' | 'groups' | 'study' | 'direct' | 'locked'>('all');
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [selectedStudyId, setSelectedStudyId] = useState<string | null>(null);
  const [confirmDeleteStudyId, setConfirmDeleteStudyId] = useState<string | null>(null);
  const [studyAssignments, setStudyAssignments] = useState<any[]>([]);
  const [loadingStudyAssignments, setLoadingStudyAssignments] = useState(false);
  const [confirmDeleteAssignmentId, setConfirmDeleteAssignmentId] = useState<string | null>(null);
  const [inspectAssignment, setInspectAssignment] = useState<{ id: string; title: string; tab: StudyInspectTab } | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [busyKey, setBusyKey] = useState<string | null>(null);

  const [showCreateModal, setShowCreateModal] = useState(false);
  const [newName, setNewName] = useState('');
  const [newDept, setNewDept] = useState('Ban Quản Trị Hệ Thống');
  const [newDesc, setNewDesc] = useState('');
  const [newMembersRaw, setNewMembersRaw] = useState('');

  const [msgText, setMsgText] = useState('');
  const [pinNewMsg, setPinNewMsg] = useState(false);
  const [addMemberEmail, setAddMemberEmail] = useState('');

  const [editName, setEditName] = useState('');
  const [editDept, setEditDept] = useState('');
  const [editDesc, setEditDesc] = useState('');
  const [editPolicy, setEditPolicy] = useState('open');
  const [editOwner, setEditOwner] = useState('');

  const loadData = async () => {
    setLoading(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/community/overview`);
      if (res.ok) {
        const data = await res.json();
        const list = Array.isArray(data.qgroups) ? data.qgroups : [];
        const sList = Array.isArray(data.studyGroups) ? data.studyGroups : [];
        setGroups(list);
        setStudyGroups(sList);
        if (data.systemFlags && typeof data.systemFlags.qgroup_enabled === 'boolean') setQgroupEnabled(data.systemFlags.qgroup_enabled);
        if (list.length > 0 && (!selectedId || !list.some((g: any) => g.id === selectedId))) setSelectedId(list[0].id);
        if (sList.length > 0 && (!selectedStudyId || !sList.some((sg: any) => sg.id === selectedStudyId))) setSelectedStudyId(sList[0].id);
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
    const onReload = () => void loadData();
    window.addEventListener('admin:reload-charts', onReload);
    return () => window.removeEventListener('admin:reload-charts', onReload);
  }, []);

  const selectedGroup = useMemo(() => groups.find((g) => g.id === selectedId) || null, [groups, selectedId]);
  const selectedStudyGroup = useMemo(() => studyGroups.find((sg) => sg.id === selectedStudyId) || null, [studyGroups, selectedStudyId]);

  useEffect(() => {
    if (selectedGroup) {
      setEditName(String(selectedGroup.name || ''));
      setEditDept(String(selectedGroup.department || ''));
      setEditDesc(String(selectedGroup.description || ''));
      setEditPolicy(String(selectedGroup.joinPolicy || 'open'));
      setEditOwner(String(selectedGroup.ownerEmail || ''));
    }
  }, [selectedGroup?.id]);

  const loadStudyGroupAssignments = async (groupId: string) => {
    if (!groupId) return;
    setLoadingStudyAssignments(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/student/assignments/group/${encodeURIComponent(groupId)}`);
      if (res.ok) {
        const d = await res.json();
        setStudyAssignments(Array.isArray(d?.assignments) ? d.assignments : []);
      } else setStudyAssignments([]);
    } catch {
      setStudyAssignments([]);
    } finally {
      setLoadingStudyAssignments(false);
    }
  };

  useEffect(() => {
    if (filter === 'study' && selectedStudyId) {
      setInspectAssignment(null);
      setConfirmDeleteAssignmentId(null);
      void loadStudyGroupAssignments(selectedStudyId);
    }
  }, [filter, selectedStudyId]);

  const handleStudyGroupPolicy = async (groupId: string, joinPolicy: string) => {
    setBusyKey(`study-policy-${groupId}`);
    try {
      const res = await apiClient.fetch(`${API_BASE}/student/groups/${encodeURIComponent(groupId)}`, {
        method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ join_policy: joinPolicy }),
      });
      if (res.ok) {
        onShowToast?.('success', 'Đã cập nhật nhóm học tập', `Chính sách tham gia đã chuyển sang "${joinPolicy}".`);
        await loadData();
      } else {
        const d = await res.json().catch(() => ({}));
        onShowToast?.('error', 'Không thể cập nhật', d?.detail || 'Lỗi cập nhật chính sách nhóm học tập.');
      }
    } finally { setBusyKey(null); }
  };

  const handleDeleteStudyGroup = async (groupId: string) => {
    setBusyKey(`study-delete-${groupId}`);
    try {
      const res = await apiClient.fetch(`${API_BASE}/student/groups/${encodeURIComponent(groupId)}`, { method: 'DELETE' });
      if (res.ok) {
        onShowToast?.('success', 'Đã xóa nhóm học tập', 'Nhóm học tập và dữ liệu liên quan đã được xóa.');
        setConfirmDeleteStudyId(null);
        await loadData();
      } else {
        const d = await res.json().catch(() => ({}));
        onShowToast?.('error', 'Không thể xóa nhóm', d?.detail || 'Lỗi xóa nhóm học tập.');
      }
    } finally { setBusyKey(null); }
  };

  const handleDeleteStudyAssignment = async (assignmentId: string) => {
    setBusyKey(`study-asg-delete-${assignmentId}`);
    try {
      const res = await apiClient.fetch(`${API_BASE}/student/assignments/${encodeURIComponent(assignmentId)}`, { method: 'DELETE' });
      if (res.ok) {
        onShowToast?.('success', 'Đã xóa bài thi', 'Bài ôn tập / thi thử đã được gỡ khỏi nhóm.');
        setConfirmDeleteAssignmentId(null);
        if (selectedStudyId) await loadStudyGroupAssignments(selectedStudyId);
        await loadData();
      } else {
        const d = await res.json().catch(() => ({}));
        onShowToast?.('error', 'Không thể xóa bài thi', d?.detail || 'Lỗi xóa bài thi.');
      }
    } finally { setBusyKey(null); }
  };

  const handleToggleCloseStudyAssignment = async (assignmentId: string, isClosed: boolean) => {
    setBusyKey(`study-asg-close-${assignmentId}`);
    try {
      const res = await apiClient.fetch(`${API_BASE}/student/assignments/${encodeURIComponent(assignmentId)}/toggle-close`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action: isClosed ? 'reopen' : 'close' }),
      });
      if (res.ok) {
        onShowToast?.('success', isClosed ? 'Đã mở lại đề' : 'Đã đóng đề', isClosed ? 'Thí sinh có thể tiếp tục làm bài.' : 'Đã khóa đề không nhận bài làm mới.');
        if (selectedStudyId) await loadStudyGroupAssignments(selectedStudyId);
      }
    } finally { setBusyKey(null); }
  };

  const handleToggleFeature = async () => {
    setBusyKey('toggle-qgroup-feature');
    try {
      const cur = getCachedSystemConfig();
      const nextVal = !qgroupEnabled;
      const nextCfg = { ...cur, feature_flags: { ...(cur.feature_flags || {}), qgroup_enabled: nextVal } };
      const res = await apiClient.fetch(`${API_BASE}/admin/system-config`, {
        method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ feature_flags: nextCfg.feature_flags, actor_email: actorEmail }),
      });
      if (!res.ok) throw new Error('Không thể cập nhật phân hệ Q-Group.');
      setQgroupEnabled(nextVal);
      broadcastSystemConfig(nextCfg);
      onShowToast?.(nextVal ? 'success' : 'warning', nextVal ? 'Đã mở Q-Group' : 'Đã tạm đóng Q-Group', nextVal ? 'Giảng viên có thể nhắn tin và họp nhóm bình thường.' : 'Phân hệ Q-Group đã tạm ngưng bảo trì.');
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi cập nhật', err?.message || 'Lỗi server.');
    } finally { setBusyKey(null); }
  };

  const runGroupAction = async (groupId: string, action: string) => {
    setBusyKey(`act-${action}`);
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/community/qgroups/${encodeURIComponent(groupId)}/action`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action, actor_email: actorEmail }),
      });
      const json = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(json?.detail || 'Thao tác thất bại.');
      setConfirmDeleteId(null);
      onShowToast?.('success', 'Cập nhật Q-Group', json.message || 'Thành công.');
      await loadData();
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi thao tác nhóm', err?.message || 'Lỗi server.');
    } finally { setBusyKey(null); }
  };

  const handleCreateGroup = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newName.trim()) return;
    setBusyKey('create-group');
    try {
      const members = newMembersRaw.split(/[,;\n]/).map((s) => s.trim()).filter(Boolean);
      const res = await apiClient.fetch(`${API_BASE}/admin/community/qgroups`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: newName.trim(), department: newDept.trim(), description: newDesc.trim(), members, ownerEmail: actorEmail, ownerName: actorName, actor_email: actorEmail }),
      });
      const json = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(json?.detail || 'Không thể tạo nhóm.');
      setShowCreateModal(false); setNewName(''); setNewDesc(''); setNewMembersRaw('');
      onShowToast?.('success', 'Đã tạo nhóm Q-Group', `Nhóm ${json.group?.name} đã sẵn sàng.`);
      await loadData();
      if (json.group?.id) setSelectedId(json.group.id);
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi tạo nhóm', err?.message || 'Lỗi server.');
    } finally { setBusyKey(null); }
  };

  const handleSendAdminMessage = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedGroup || !msgText.trim()) return;
    setBusyKey('send-msg');
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/community/qgroups/${encodeURIComponent(selectedGroup.id)}/messages`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ content: msgText.trim(), isPinned: pinNewMsg, actor_email: actorEmail, actor_name: actorName }),
      });
      if (!res.ok) throw new Error('Không thể gửi tin nhắn.');
      setMsgText(''); setPinNewMsg(false);
      onShowToast?.('success', 'Đã gửi thông báo vào nhóm', 'Tin nhắn quản trị đã được đồng bộ.');
      await loadData();
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi gửi tin nhắn', err?.message || 'Lỗi server.');
    } finally { setBusyKey(null); }
  };

  const runMsgAction = async (msgId: string, action: 'pin' | 'unpin' | 'delete') => {
    if (!selectedGroup) return;
    setBusyKey(`msg-${msgId}-${action}`);
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/community/qgroups/${encodeURIComponent(selectedGroup.id)}/messages/${encodeURIComponent(msgId)}/action`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action, actor_email: actorEmail }),
      });
      if (!res.ok) throw new Error('Không thể xử lý tin nhắn.');
      await loadData();
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi tin nhắn', err?.message || 'Lỗi server.');
    } finally { setBusyKey(null); }
  };

  const runMemberAction = async (action: string, email: string) => {
    if (!selectedGroup || !email.trim()) return;
    setBusyKey(`mem-${action}-${email}`);
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/community/qgroups/${encodeURIComponent(selectedGroup.id)}/members`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action, email: email.trim(), actor_email: actorEmail }),
      });
      const json = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(json?.detail || 'Không thể cập nhật thành viên.');
      if (action === 'add') setAddMemberEmail('');
      onShowToast?.('success', 'Cập nhật thành viên', `Đã thực hiện '${action}' cho ${email}.`);
      await loadData();
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi quản lý thành viên', err?.message || 'Lỗi server.');
    } finally { setBusyKey(null); }
  };

  const handleSaveSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedGroup || !editName.trim()) return;
    setBusyKey('save-settings');
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/community/qgroups/${encodeURIComponent(selectedGroup.id)}`, {
        method: 'PUT', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: editName.trim(), department: editDept.trim(), description: editDesc.trim(), joinPolicy: editPolicy, ownerEmail: editOwner.trim(), actor_email: actorEmail }),
      });
      if (!res.ok) throw new Error('Không thể lưu cấu hình nhóm.');
      onShowToast?.('success', 'Đã lưu cài đặt nhóm', 'Thông tin nhóm Q-Group đã được cập nhật.');
      await loadData();
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi cập nhật nhóm', err?.message || 'Lỗi server.');
    } finally { setBusyKey(null); }
  };

  return {
    groups, studyGroups, qgroupEnabled, loading, filter, setFilter,
    selectedId, setSelectedId, selectedStudyId, setSelectedStudyId,
    selectedGroup, selectedStudyGroup,
    confirmDeleteStudyId, setConfirmDeleteStudyId, studyAssignments, loadingStudyAssignments,
    confirmDeleteAssignmentId, setConfirmDeleteAssignmentId, inspectAssignment, setInspectAssignment,
    confirmDeleteId, setConfirmDeleteId, busyKey,
    showCreateModal, setShowCreateModal, newName, setNewName, newDept, setNewDept, newDesc, setNewDesc, newMembersRaw, setNewMembersRaw,
    msgText, setMsgText, pinNewMsg, setPinNewMsg, addMemberEmail, setAddMemberEmail,
    editName, setEditName, editDept, setEditDept, editDesc, setEditDesc, editPolicy, setEditPolicy, editOwner, setEditOwner,
    loadData, handleStudyGroupPolicy, handleDeleteStudyGroup, handleDeleteStudyAssignment, handleToggleCloseStudyAssignment,
    handleToggleFeature, runGroupAction, handleCreateGroup, handleSendAdminMessage, runMsgAction, runMemberAction, handleSaveSettings,
  };
}
