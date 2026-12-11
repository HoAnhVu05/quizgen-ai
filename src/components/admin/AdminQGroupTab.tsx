import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  BarChart3,
  BookOpen,
  Check,
  Clock,
  Crown,
  Loader2,
  Lock,
  MessageSquare,
  Monitor,
  Pin,
  Plus,
  Power,
  RefreshCw,
  Search,
  Send,
  Settings,
  Shield,
  Trash2,
  Unlock,
  UserPlus,
  Users,
  X,
} from 'lucide-react';
import apiClient, { API_BASE } from '../../services/apiClient';
import { broadcastSystemConfig, getCachedSystemConfig } from '../../utils/systemConfig';

export interface AdminQGroupTabProps {
  actorEmail?: string;
  actorName?: string;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const AdminQGroupTab: React.FC<AdminQGroupTabProps> = ({
  actorEmail = 'quizgen.ai.team@gmail.com',
  actorName = 'Ban Quản Trị QuizGen AI',
  onShowToast,
}) => {
  const [groups, setGroups] = useState<any[]>([]);
  const [studyGroups, setStudyGroups] = useState<any[]>([]);
  const [qgroupEnabled, setQgroupEnabled] = useState(true);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState<'all' | 'groups' | 'study' | 'direct' | 'locked'>('all');
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [selectedStudyId, setSelectedStudyId] = useState<string | null>(null);
  const [confirmDeleteStudyId, setConfirmDeleteStudyId] = useState<string | null>(null);
  const [studyAssignments, setStudyAssignments] = useState<any[]>([]);
  const [loadingStudyAssignments, setLoadingStudyAssignments] = useState(false);
  const [confirmDeleteAssignmentId, setConfirmDeleteAssignmentId] = useState<string | null>(null);
  const [studyAnalytics, setStudyAnalytics] = useState<any | null>(null);
  const [studyMonitor, setStudyMonitor] = useState<any | null>(null);
  const [workspaceTab, setWorkspaceTab] = useState<'messages' | 'members' | 'settings'>('messages');
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [busyKey, setBusyKey] = useState<string | null>(null);

  // Create group modal
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [newName, setNewName] = useState('');
  const [newDept, setNewDept] = useState('Ban Quản Trị Hệ Thống');
  const [newDesc, setNewDesc] = useState('');
  const [newMembersRaw, setNewMembersRaw] = useState('');

  // Messaging & Member forms
  const [msgText, setMsgText] = useState('');
  const [pinNewMsg, setPinNewMsg] = useState(false);
  const [addMemberEmail, setAddMemberEmail] = useState('');

  // Settings form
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
        if (data.systemFlags && typeof data.systemFlags.qgroup_enabled === 'boolean') {
          setQgroupEnabled(data.systemFlags.qgroup_enabled);
        }
        if (list.length > 0 && (!selectedId || !list.some((g: any) => g.id === selectedId))) {
          setSelectedId(list[0].id);
        }
        if (sList.length > 0 && (!selectedStudyId || !sList.some((sg: any) => sg.id === selectedStudyId))) {
          setSelectedStudyId(sList[0].id);
        }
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

  const selectedGroup = useMemo(
    () => groups.find((g) => g.id === selectedId) || null,
    [groups, selectedId]
  );

  const selectedStudyGroup = useMemo(
    () => studyGroups.find((sg) => sg.id === selectedStudyId) || null,
    [studyGroups, selectedStudyId]
  );

  const filteredStudyGroups = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return studyGroups;
    return studyGroups.filter(
      (sg) =>
        String(sg.name || '').toLowerCase().includes(q) ||
        String(sg.joinCode || '').toLowerCase().includes(q) ||
        String(sg.lecturerName || '').toLowerCase().includes(q) ||
        String(sg.lecturerEmail || '').toLowerCase().includes(q) ||
        String(sg.subject || '').toLowerCase().includes(q)
    );
  }, [studyGroups, search]);

  const handleStudyGroupPolicy = async (groupId: string, joinPolicy: string) => {
    setBusyKey(`study-policy-${groupId}`);
    try {
      const res = await apiClient.fetch(`${API_BASE}/student/groups/${encodeURIComponent(groupId)}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ join_policy: joinPolicy }),
      });
      if (res.ok) {
        onShowToast?.('success', 'Đã cập nhật nhóm học tập', `Chính sách tham gia đã chuyển sang "${joinPolicy}".`);
        await loadData();
      } else {
        const d = await res.json().catch(() => ({}));
        onShowToast?.('error', 'Không thể cập nhật', d?.detail || 'Lỗi cập nhật chính sách nhóm học tập.');
      }
    } finally {
      setBusyKey(null);
    }
  };

  const handleDeleteStudyGroup = async (groupId: string) => {
    setBusyKey(`study-delete-${groupId}`);
    try {
      const res = await apiClient.fetch(`${API_BASE}/student/groups/${encodeURIComponent(groupId)}`, {
        method: 'DELETE',
      });
      if (res.ok) {
        onShowToast?.('success', 'Đã xóa nhóm học tập', 'Nhóm học tập và dữ liệu liên quan đã được xóa.');
        setConfirmDeleteStudyId(null);
        await loadData();
      } else {
        const d = await res.json().catch(() => ({}));
        onShowToast?.('error', 'Không thể xóa nhóm', d?.detail || 'Lỗi xóa nhóm học tập.');
      }
    } finally {
      setBusyKey(null);
    }
  };

  const loadStudyGroupAssignments = async (groupId: string) => {
    if (!groupId) return;
    setLoadingStudyAssignments(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/student/assignments/group/${encodeURIComponent(groupId)}`);
      if (res.ok) {
        const d = await res.json();
        setStudyAssignments(Array.isArray(d?.assignments) ? d.assignments : []);
      } else {
        setStudyAssignments([]);
      }
    } catch {
      setStudyAssignments([]);
    } finally {
      setLoadingStudyAssignments(false);
    }
  };

  useEffect(() => {
    if (filter === 'study' && selectedStudyId) {
      setStudyAnalytics(null);
      setStudyMonitor(null);
      setConfirmDeleteAssignmentId(null);
      void loadStudyGroupAssignments(selectedStudyId);
    }
  }, [filter, selectedStudyId]);

  const handleViewStudyAnalytics = async (assignmentId: string) => {
    setBusyKey(`study-asg-analytics-${assignmentId}`);
    try {
      const res = await apiClient.fetch(`${API_BASE}/student/assignments/${encodeURIComponent(assignmentId)}/analytics`);
      if (res.ok) {
        setStudyAnalytics(await res.json());
        setStudyMonitor(null);
      } else {
        onShowToast?.('error', 'Lỗi', 'Không thể tải bảng điểm bài thi.');
      }
    } finally {
      setBusyKey(null);
    }
  };

  const handleViewStudyMonitor = async (assignmentId: string) => {
    setBusyKey(`study-asg-monitor-${assignmentId}`);
    try {
      const res = await apiClient.fetch(`${API_BASE}/student/assignments/${encodeURIComponent(assignmentId)}/live-monitor`);
      if (res.ok) {
        setStudyMonitor(await res.json());
        setStudyAnalytics(null);
      } else {
        onShowToast?.('error', 'Lỗi', 'Không thể tải dữ liệu giám sát SEB.');
      }
    } finally {
      setBusyKey(null);
    }
  };

  const handleDeleteStudyAssignment = async (assignmentId: string) => {
    setBusyKey(`study-asg-delete-${assignmentId}`);
    try {
      const res = await apiClient.fetch(`${API_BASE}/student/assignments/${encodeURIComponent(assignmentId)}`, {
        method: 'DELETE',
      });
      if (res.ok) {
        onShowToast?.('success', 'Đã xóa bài thi', 'Bài ôn tập / thi thử đã được gỡ khỏi nhóm.');
        setConfirmDeleteAssignmentId(null);
        if (selectedStudyId) await loadStudyGroupAssignments(selectedStudyId);
        await loadData();
      } else {
        const d = await res.json().catch(() => ({}));
        onShowToast?.('error', 'Không thể xóa bài thi', d?.detail || 'Lỗi xóa bài thi.');
      }
    } finally {
      setBusyKey(null);
    }
  };

  useEffect(() => {
    if (selectedGroup) {
      setEditName(String(selectedGroup.name || ''));
      setEditDept(String(selectedGroup.department || ''));
      setEditDesc(String(selectedGroup.description || ''));
      setEditPolicy(String(selectedGroup.joinPolicy || 'open'));
      setEditOwner(String(selectedGroup.ownerEmail || ''));
    }
  }, [selectedGroup?.id]);

  const filteredGroups = useMemo(() => {
    const q = search.trim().toLowerCase();
    return groups.filter((g) => {
      if (filter === 'groups' && g.isDirect) return false;
      if (filter === 'direct' && !g.isDirect) return false;
      if (filter === 'locked' && !g.isLocked) return false;
      if (!q) return true;
      return (
        String(g.name || '').toLowerCase().includes(q) ||
        String(g.code || '').toLowerCase().includes(q) ||
        String(g.ownerEmail || '').toLowerCase().includes(q) ||
        String(g.department || '').toLowerCase().includes(q)
      );
    });
  }, [groups, search, filter]);

  const handleToggleFeature = async () => {
    setBusyKey('toggle-qgroup-feature');
    try {
      const cur = getCachedSystemConfig();
      const nextVal = !qgroupEnabled;
      const nextCfg = {
        ...cur,
        feature_flags: { ...(cur.feature_flags || {}), qgroup_enabled: nextVal },
      };
      const res = await apiClient.fetch(`${API_BASE}/admin/system-config`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ feature_flags: nextCfg.feature_flags, actor_email: actorEmail }),
      });
      if (!res.ok) throw new Error('Không thể cập nhật phân hệ Q-Group.');
      setQgroupEnabled(nextVal);
      broadcastSystemConfig(nextCfg);
      onShowToast?.(
        nextVal ? 'success' : 'warning',
        nextVal ? 'Đã mở Q-Group' : 'Đã tạm đóng Q-Group',
        nextVal ? 'Giảng viên có thể nhắn tin và họp nhóm bình thường.' : 'Phân hệ Q-Group đã tạm ngưng bảo trì.'
      );
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi cập nhật', err?.message || 'Lỗi server.');
    } finally {
      setBusyKey(null);
    }
  };

  const runGroupAction = async (groupId: string, action: string) => {
    setBusyKey(`act-${action}`);
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/community/qgroups/${encodeURIComponent(groupId)}/action`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action, actor_email: actorEmail }),
      });
      const json = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(json?.detail || 'Thao tác thất bại.');
      setConfirmDeleteId(null);
      onShowToast?.('success', 'Cập nhật Q-Group', json.message || 'Thành công.');
      await loadData();
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi thao tác nhóm', err?.message || 'Lỗi server.');
    } finally {
      setBusyKey(null);
    }
  };

  const handleCreateGroup = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newName.trim()) return;
    setBusyKey('create-group');
    try {
      const members = newMembersRaw.split(/[,;\n]/).map((s) => s.trim()).filter(Boolean);
      const res = await apiClient.fetch(`${API_BASE}/admin/community/qgroups`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: newName.trim(),
          department: newDept.trim(),
          description: newDesc.trim(),
          members,
          ownerEmail: actorEmail,
          ownerName: actorName,
          actor_email: actorEmail,
        }),
      });
      const json = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(json?.detail || 'Không thể tạo nhóm.');
      setShowCreateModal(false);
      setNewName('');
      setNewDesc('');
      setNewMembersRaw('');
      onShowToast?.('success', 'Đã tạo nhóm Q-Group', `Nhóm ${json.group?.name} đã sẵn sàng.`);
      await loadData();
      if (json.group?.id) setSelectedId(json.group.id);
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi tạo nhóm', err?.message || 'Lỗi server.');
    } finally {
      setBusyKey(null);
    }
  };

  const handleSendAdminMessage = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedGroup || !msgText.trim()) return;
    setBusyKey('send-msg');
    try {
      const res = await apiClient.fetch(
        `${API_BASE}/admin/community/qgroups/${encodeURIComponent(selectedGroup.id)}/messages`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            content: msgText.trim(),
            isPinned: pinNewMsg,
            actor_email: actorEmail,
            actor_name: actorName,
          }),
        }
      );
      if (!res.ok) throw new Error('Không thể gửi tin nhắn.');
      setMsgText('');
      setPinNewMsg(false);
      onShowToast?.('success', 'Đã gửi thông báo vào nhóm', 'Tin nhắn quản trị đã được đồng bộ.');
      await loadData();
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi gửi tin nhắn', err?.message || 'Lỗi server.');
    } finally {
      setBusyKey(null);
    }
  };

  const runMsgAction = async (msgId: string, action: 'pin' | 'unpin' | 'delete') => {
    if (!selectedGroup) return;
    setBusyKey(`msg-${msgId}-${action}`);
    try {
      const res = await apiClient.fetch(
        `${API_BASE}/admin/community/qgroups/${encodeURIComponent(selectedGroup.id)}/messages/${encodeURIComponent(msgId)}/action`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ action, actor_email: actorEmail }),
        }
      );
      if (!res.ok) throw new Error('Không thể xử lý tin nhắn.');
      await loadData();
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi tin nhắn', err?.message || 'Lỗi server.');
    } finally {
      setBusyKey(null);
    }
  };

  const runMemberAction = async (action: string, email: string) => {
    if (!selectedGroup || !email.trim()) return;
    setBusyKey(`mem-${action}-${email}`);
    try {
      const res = await apiClient.fetch(
        `${API_BASE}/admin/community/qgroups/${encodeURIComponent(selectedGroup.id)}/members`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ action, email: email.trim(), actor_email: actorEmail }),
        }
      );
      const json = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(json?.detail || 'Không thể cập nhật thành viên.');
      if (action === 'add') setAddMemberEmail('');
      onShowToast?.('success', 'Cập nhật thành viên', `Đã thực hiện '${action}' cho ${email}.`);
      await loadData();
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi quản lý thành viên', err?.message || 'Lỗi server.');
    } finally {
      setBusyKey(null);
    }
  };

  const handleSaveSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedGroup || !editName.trim()) return;
    setBusyKey('save-settings');
    try {
      const res = await apiClient.fetch(
        `${API_BASE}/admin/community/qgroups/${encodeURIComponent(selectedGroup.id)}`,
        {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            name: editName.trim(),
            department: editDept.trim(),
            description: editDesc.trim(),
            joinPolicy: editPolicy,
            ownerEmail: editOwner.trim(),
            actor_email: actorEmail,
          }),
        }
      );
      if (!res.ok) throw new Error('Không thể lưu cấu hình nhóm.');
      onShowToast?.('success', 'Đã lưu cài đặt nhóm', 'Thông tin nhóm Q-Group đã được cập nhật.');
      await loadData();
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi cập nhật nhóm', err?.message || 'Lỗi server.');
    } finally {
      setBusyKey(null);
    }
  };

  return (
    <div className="space-y-4 animate-fade-in">
      {/* Top Bar */}
      <div className="bg-white border border-slate-200 rounded-2xl p-4 flex flex-col lg:flex-row lg:items-center justify-between gap-3 shadow-2xs">
        <div>
          <h3 className="text-sm font-extrabold text-slate-900 flex items-center gap-2">
            <Users className="w-4 h-4 text-[#008689]" />
            <span>Quản Lý Hội Nhóm Q-Group & Tin Nhắn (Toàn Quyền Admin)</span>
          </h3>
          <p className="text-xs text-slate-500 mt-0.5">
            Tạo/sửa/xóa nhóm, khóa nhắn tin, điều hành thành viên, duyệt yêu cầu, gửi thông báo chính thức hoặc bật/tắt phân hệ Q-Group.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            data-testid="admin-qgroup-feature-toggle-btn"
            disabled={busyKey === 'toggle-qgroup-feature'}
            onClick={handleToggleFeature}
            className={`inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-xs font-bold border transition-colors cursor-pointer ${
              qgroupEnabled
                ? 'bg-emerald-50 text-emerald-700 border-emerald-200 hover:bg-emerald-100'
                : 'bg-rose-50 text-rose-700 border-rose-200 hover:bg-rose-100'
            }`}
          >
            <Power className="w-3.5 h-3.5" />
            <span>{qgroupEnabled ? 'Q-Group: Đang Mở' : 'Q-Group: Đang Đóng'}</span>
          </button>

          <button
            type="button"
            data-testid="admin-qgroup-refresh-btn"
            onClick={loadData}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-slate-50 hover:bg-slate-100 border border-slate-200 text-xs font-bold text-slate-700 cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>Làm mới</span>
          </button>

          <button
            type="button"
            data-testid="admin-qgroup-new-btn"
            onClick={() => setShowCreateModal(true)}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#008689] hover:bg-[#006e70] text-white text-xs font-bold shadow-xs cursor-pointer"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>Tạo nhóm mới</span>
          </button>
        </div>
      </div>

      {/* Main Split Workspace */}
      <div className="bg-white border border-slate-200 rounded-2xl overflow-hidden grid grid-cols-1 lg:grid-cols-12 min-h-[620px]">
        {/* Left Queue */}
        <div className="lg:col-span-4 border-b lg:border-b-0 lg:border-r border-slate-200 flex flex-col bg-slate-50/40">
          <div className="p-3 bg-white border-b border-slate-100 space-y-2">
            <div className="relative">
              <Search className="w-3.5 h-3.5 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400 pointer-events-none" />
              <input
                type="text"
                data-testid="admin-qgroup-search-input"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Tìm tên nhóm, mã QG, email..."
                className="w-full pl-9 pr-8 py-1.5 rounded-xl bg-slate-50 border border-slate-200 text-xs focus:outline-none focus:bg-white focus:border-[#008689]"
              />
              {search && (
                <button
                  data-testid="admin-qgroup-search-clear-btn"
                  type="button"
                  onClick={() => setSearch('')}
                  title="Xóa nhanh từ khóa tìm kiếm"
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 p-0.5 rounded-md text-slate-400 hover:text-slate-700 hover:bg-slate-200/70 transition-colors cursor-pointer"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              )}
            </div>
            <div className="flex flex-wrap gap-1 bg-slate-100 p-0.5 rounded-xl text-[11px]">
              {[
                { id: 'all' as const, label: `Tất cả (${groups.length})` },
                { id: 'groups' as const, label: 'Nhóm' },
                { id: 'study' as const, label: `Học tập (${studyGroups.length})` },
                { id: 'direct' as const, label: '1-1' },
                { id: 'locked' as const, label: 'Đã khóa' },
              ].map((t) => (
                <button
                  key={t.id}
                  type="button"
                  data-testid={`admin-qgroup-filter-${t.id}-btn`}
                  onClick={() => setFilter(t.id)}
                  className={`flex-1 min-w-[54px] py-1 px-1.5 rounded-lg font-bold transition-all cursor-pointer whitespace-nowrap ${
                    filter === t.id ? 'bg-white text-[#008689] shadow-2xs' : 'text-slate-600'
                  }`}
                >
                  {t.label}
                </button>
              ))}
            </div>
          </div>

          <div className="flex-1 overflow-y-auto divide-y divide-slate-100 max-h-[560px]">
            {loading && groups.length === 0 ? (
              <div className="py-16 flex items-center justify-center gap-2 text-xs text-slate-500">
                <Loader2 className="w-4 h-4 animate-spin text-[#008689]" />
                <span>Đang tải Q-Group...</span>
              </div>
            ) : filter === 'study' ? (
              filteredStudyGroups.length === 0 ? (
                <p className="py-12 text-center text-xs text-slate-400">Chưa có kênh học tập HS/SV nào phù hợp.</p>
              ) : (
                filteredStudyGroups.map((sg) => {
                  const isSel = selectedStudyId === sg.id;
                  return (
                    <div
                      key={sg.id}
                      data-group-id={sg.id}
                      onClick={() => setSelectedStudyId(sg.id)}
                      className={`p-3.5 transition-colors cursor-pointer border-l-[3px] ${
                        isSel ? 'bg-teal-50/60 border-l-[#008689]' : 'bg-white hover:bg-slate-50 border-l-transparent'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-bold text-slate-900 truncate flex items-center gap-1.5">
                          <BookOpen className="w-3.5 h-3.5 text-[#008689] shrink-0" />
                          <span className="truncate">{sg.name}</span>
                        </span>
                        <span className="text-[10px] font-mono text-slate-500 shrink-0">{sg.joinCode}</span>
                      </div>
                      <p className="text-[11px] text-slate-500 truncate mt-0.5">
                        GV: {sg.lecturerName || sg.lecturerEmail || '—'}
                      </p>
                      <div className="flex items-center justify-between gap-2 mt-2 text-[10px]">
                        <div className="flex items-center gap-1">
                          <span className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-700 font-bold">
                            {sg.joinPolicy === 'auto' ? 'Tự động vào' : sg.joinPolicy === 'approval' ? 'Cần duyệt' : 'Đã đóng'}
                          </span>
                          {Number(sg.warningCount || 0) > 0 && (
                            <span className="px-1.5 py-0.5 rounded bg-rose-100 text-rose-700 font-bold inline-flex items-center gap-0.5">
                              <AlertTriangle className="w-2.5 h-2.5" />
                              {sg.warningCount} SEB
                            </span>
                          )}
                        </div>
                        <span className="text-slate-500">
                          {sg.memberCount || 0} SV • {sg.assignmentCount || 0} đề
                        </span>
                      </div>
                    </div>
                  );
                })
              )
            ) : filteredGroups.length === 0 ? (
              <p className="py-12 text-center text-xs text-slate-400">Không có nhóm Q-Group nào phù hợp.</p>
            ) : (
              filteredGroups.map((g) => {
                const isSel = selectedId === g.id;
                const reqCnt = (g.pendingRequests || []).length;
                return (
                  <div
                    key={g.id}
                    data-group-id={g.id}
                    onClick={() => setSelectedId(g.id)}
                    className={`p-3.5 transition-colors cursor-pointer border-l-[3px] ${
                      isSel ? 'bg-teal-50/60 border-l-[#008689]' : 'bg-white hover:bg-slate-50 border-l-transparent'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-bold text-slate-900 truncate">{g.name || g.directPartnerName || g.id}</span>
                      <span className="text-[10px] font-mono text-slate-400 shrink-0">{g.code || 'DM'}</span>
                    </div>
                    <p className="text-[11px] text-slate-500 truncate mt-0.5">
                      Trưởng nhóm: {g.ownerEmail || '—'}
                    </p>
                    <div className="flex items-center justify-between gap-2 mt-2 text-[10px]">
                      <div className="flex items-center gap-1">
                        {g.isLocked && <span className="px-1.5 py-0.5 rounded bg-rose-100 text-rose-700 font-bold">Đã khóa</span>}
                        {reqCnt > 0 && <span className="px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 font-bold">{reqCnt} chờ duyệt</span>}
                      </div>
                      <span className="text-slate-500">{(g.members || []).length} TV • {(g.messages || []).length} TN</span>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>

        {/* Right Control Workspace */}
        <div className="lg:col-span-8 flex flex-col bg-white">
          {filter === 'study' ? (
            !selectedStudyGroup ? (
              <div className="flex-1 flex flex-col items-center justify-center p-10 text-center text-slate-400 text-xs">
                <BookOpen className="w-8 h-8 mb-2 text-slate-300" />
                <p>Chọn một kênh học tập HS/SV bên trái để giám sát thi thử, cảnh báo SEB và cấu hình tham gia.</p>
              </div>
            ) : (
              <div className="flex flex-col flex-1">
                <div className="px-5 py-3.5 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <h4 className="text-sm font-extrabold text-slate-900 truncate">{selectedStudyGroup.name}</h4>
                      <span className="px-2 py-0.5 rounded bg-teal-50 text-[#008689] text-[10px] font-mono font-bold">
                        {selectedStudyGroup.joinCode}
                      </span>
                    </div>
                    <p className="text-[11px] text-slate-500 mt-0.5">
                      Giảng viên: <strong>{selectedStudyGroup.lecturerName || selectedStudyGroup.lecturerEmail || '—'}</strong>
                      {selectedStudyGroup.subject ? ` • Môn: ${selectedStudyGroup.subject}` : ''}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <select
                      data-testid="admin-study-group-policy-select"
                      value={selectedStudyGroup.joinPolicy || 'auto'}
                      disabled={busyKey === `study-policy-${selectedStudyGroup.id}`}
                      onChange={(e) => void handleStudyGroupPolicy(selectedStudyGroup.id, e.target.value)}
                      className="px-2.5 py-1.5 rounded-xl border border-slate-200 text-xs font-bold text-slate-700 bg-white cursor-pointer"
                    >
                      <option value="auto">Tự động vào (Auto)</option>
                      <option value="approval">Cần duyệt</option>
                      <option value="closed">Đóng tham gia</option>
                    </select>
                    {confirmDeleteStudyId === selectedStudyGroup.id ? (
                      <div className="inline-flex items-center gap-1 bg-rose-50 px-2 py-1 rounded-xl border border-rose-200">
                        <button
                          type="button"
                          data-testid="admin-study-group-delete-confirm-btn"
                          disabled={busyKey === `study-delete-${selectedStudyGroup.id}`}
                          onClick={() => void handleDeleteStudyGroup(selectedStudyGroup.id)}
                          className="px-2 py-0.5 rounded-lg bg-rose-600 text-white text-[10px] font-bold cursor-pointer"
                        >
                          Xác nhận xóa
                        </button>
                        <button
                          type="button"
                          data-testid="admin-study-group-delete-cancel-btn"
                          onClick={() => setConfirmDeleteStudyId(null)}
                          className="px-2 py-0.5 rounded-lg bg-white text-slate-600 text-[10px] font-bold border border-slate-200 cursor-pointer"
                        >
                          Hủy
                        </button>
                      </div>
                    ) : (
                      <button
                        type="button"
                        data-testid="admin-study-group-delete-btn"
                        onClick={() => setConfirmDeleteStudyId(selectedStudyGroup.id)}
                        title="Xóa kênh học tập"
                        className="p-2 rounded-xl border border-rose-200 bg-rose-50 text-rose-700 hover:bg-rose-100 cursor-pointer"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    )}
                  </div>
                </div>

                <div className="p-5 space-y-4">
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                    <div className="p-3.5 rounded-2xl border border-slate-200 bg-slate-50/70">
                      <div className="text-[11px] font-semibold text-slate-500">Sinh viên tham gia</div>
                      <div className="text-xl font-black text-slate-900 mt-1">{selectedStudyGroup.memberCount || 0}</div>
                    </div>
                    <div className="p-3.5 rounded-2xl border border-slate-200 bg-slate-50/70">
                      <div className="text-[11px] font-semibold text-slate-500">Đề ôn tập / thi thử</div>
                      <div className="text-xl font-black text-[#008689] mt-1">{selectedStudyGroup.assignmentCount || 0}</div>
                    </div>
                    <div className="p-3.5 rounded-2xl border border-slate-200 bg-slate-50/70">
                      <div className="text-[11px] font-semibold text-slate-500">Lượt làm bài</div>
                      <div className="text-xl font-black text-indigo-700 mt-1">{selectedStudyGroup.attemptCount || 0}</div>
                    </div>
                    <div className="p-3.5 rounded-2xl border border-rose-200 bg-rose-50/70">
                      <div className="text-[11px] font-semibold text-rose-700">Cảnh báo SEB</div>
                      <div className="text-xl font-black text-rose-700 mt-1">{selectedStudyGroup.warningCount || 0}</div>
                    </div>
                  </div>
                  <div className="p-4 rounded-2xl border border-slate-200 bg-slate-50/50 text-xs text-slate-600 space-y-1">
                    <div>
                      <strong>Mã phòng tham gia:</strong> <span className="font-mono">{selectedStudyGroup.joinCode}</span>
                    </div>
                    <div>
                      <strong>Mô tả:</strong> {selectedStudyGroup.description || 'Chưa có mô tả cho kênh học tập này.'}
                    </div>
                    <div>
                      <strong>Trạng thái giám sát SEB:</strong>{' '}
                      {Number(selectedStudyGroup.warningCount || 0) > 0
                        ? `Có ${selectedStudyGroup.warningCount} lượt thí sinh chuyển tab / thoát toàn màn hình trong lúc làm bài.`
                        : 'Chưa ghi nhận vi phạm chuyển tab hoặc thoát toàn màn hình.'}
                    </div>
                  </div>

                  {/* Quản lý bài thi & ôn tập trong nhóm */}
                  <div className="border border-slate-200 rounded-2xl overflow-hidden bg-white">
                    <div className="px-4 py-3 bg-slate-50 border-b border-slate-200 flex items-center justify-between gap-2">
                      <div className="text-xs font-extrabold text-slate-900">
                        Bài thi & Ôn tập trong nhóm ({studyAssignments.length})
                      </div>
                      {(studyAnalytics || studyMonitor) && (
                        <button
                          type="button"
                          data-testid="admin-study-assignment-back-btn"
                          onClick={() => {
                            setStudyAnalytics(null);
                            setStudyMonitor(null);
                          }}
                          className="px-2.5 py-1 rounded-lg bg-white border border-slate-200 text-[11px] font-bold text-slate-700 hover:bg-slate-100 cursor-pointer"
                        >
                          Quay lại danh sách đề
                        </button>
                      )}
                    </div>

                    {studyAnalytics ? (
                      <div className="p-4 space-y-3 text-xs">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="font-extrabold text-slate-900">
                            Bảng điểm: {studyAnalytics.assignment?.title}
                          </div>
                          <div className="text-[11px] text-slate-600">
                            Đã nộp: <strong>{studyAnalytics.summary?.totalAttempts ?? studyAnalytics.submissionCount ?? 0}</strong> •
                            Điểm TB: <strong className="text-[#008689]">{studyAnalytics.summary?.avgScore ?? studyAnalytics.averageScore ?? 0}</strong>
                          </div>
                        </div>
                        <div className="border border-slate-200 rounded-xl overflow-hidden">
                          <table className="w-full text-left border-collapse">
                            <thead>
                              <tr className="bg-slate-50 border-b border-slate-200 text-[10px] font-bold uppercase text-slate-500">
                                <th className="py-2 px-3">Thí sinh</th>
                                <th className="py-2 px-3">Đúng</th>
                                <th className="py-2 px-3">Điểm</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-100">
                              {(studyAnalytics.submissions || studyAnalytics.studentScores || []).length === 0 ? (
                                <tr>
                                  <td colSpan={3} className="py-4 text-center text-slate-400">
                                    Chưa có bài nộp nào.
                                  </td>
                                </tr>
                              ) : (
                                (studyAnalytics.submissions || studyAnalytics.studentScores || []).map((st: any) => (
                                  <tr key={st.attemptId} className="hover:bg-slate-50">
                                    <td className="py-2 px-3">
                                      <div className="font-bold text-slate-900">{st.studentName || st.studentEmail}</div>
                                      <div className="text-[10px] text-slate-500 font-mono">{st.studentEmail}</div>
                                    </td>
                                    <td className="py-2 px-3 font-mono text-slate-700">
                                      {st.correctCount}/{st.totalQuestions}
                                    </td>
                                    <td className="py-2 px-3 font-black text-[#008689]">{st.score} đ</td>
                                  </tr>
                                ))
                              )}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    ) : studyMonitor ? (
                      <div className="p-4 space-y-3 text-xs">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="font-extrabold text-slate-900">
                            Giám sát SEB: {studyMonitor.assignment?.title}
                          </div>
                          <div className="text-[11px] text-slate-600">
                            Đang thi: <strong>{studyMonitor.summary?.activeCount || 0}</strong> • Đã nộp:{' '}
                            <strong>{studyMonitor.summary?.submittedCount || 0}</strong> • Cảnh báo:{' '}
                            <strong className="text-rose-600">{studyMonitor.summary?.warningCount || 0}</strong>
                          </div>
                        </div>
                        <div className="border border-slate-200 rounded-xl overflow-hidden">
                          <table className="w-full text-left border-collapse">
                            <thead>
                              <tr className="bg-slate-50 border-b border-slate-200 text-[10px] font-bold uppercase text-slate-500">
                                <th className="py-2 px-3">Thí sinh</th>
                                <th className="py-2 px-3">Trạng thái</th>
                                <th className="py-2 px-3">Tiến độ</th>
                                <th className="py-2 px-3">Out SEB</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-100">
                              {(studyMonitor.students || []).length === 0 ? (
                                <tr>
                                  <td colSpan={4} className="py-4 text-center text-slate-400">
                                    Chưa có thí sinh nào mở đề thi này.
                                  </td>
                                </tr>
                              ) : (
                                (studyMonitor.students || []).map((st: any) => (
                                  <tr key={st.attemptId} className={st.hasWarning ? 'bg-rose-50/50' : ''}>
                                    <td className="py-2 px-3">
                                      <div className="font-bold text-slate-900">{st.studentName}</div>
                                      <div className="text-[10px] text-slate-500 font-mono">{st.studentEmail}</div>
                                    </td>
                                    <td className="py-2 px-3">
                                      <span
                                        className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                                          st.status === 'in_progress'
                                            ? 'bg-amber-100 text-amber-800'
                                            : 'bg-emerald-100 text-emerald-700'
                                        }`}
                                      >
                                        {st.status === 'in_progress' ? 'Đang làm' : `Đã nộp (${st.score ?? 0}đ)`}
                                      </span>
                                    </td>
                                    <td className="py-2 px-3 font-mono text-slate-700">
                                      Câu {st.currentQuestionIndex}/{st.totalQuestions} ({st.answeredCount} đã chọn)
                                    </td>
                                    <td className="py-2 px-3">
                                      <span className={`font-black ${st.outCount > 0 ? 'text-rose-600' : 'text-slate-400'}`}>
                                        {st.outCount} lần
                                      </span>
                                    </td>
                                  </tr>
                                ))
                              )}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    ) : loadingStudyAssignments ? (
                      <div className="py-8 flex items-center justify-center gap-2 text-xs text-slate-500">
                        <Loader2 className="w-4 h-4 animate-spin text-[#008689]" />
                        <span>Đang tải danh sách bài thi...</span>
                      </div>
                    ) : studyAssignments.length === 0 ? (
                      <div className="py-8 text-center text-xs text-slate-400">
                        Nhóm này chưa có bài ôn tập hoặc thi thử nào.
                      </div>
                    ) : (
                      <div className="divide-y divide-slate-100 max-h-64 overflow-y-auto">
                        {studyAssignments.map((asg: any) => (
                          <div key={asg.id} className="px-4 py-3 flex items-center justify-between gap-3 hover:bg-slate-50/70">
                            <div className="min-w-0">
                              <div className="flex items-center gap-1.5 flex-wrap">
                                <span
                                  className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                                    asg.mode === 'mock_exam'
                                      ? 'bg-indigo-100 text-indigo-700'
                                      : 'bg-teal-100 text-[#008689]'
                                  }`}
                                >
                                  {asg.mode === 'mock_exam' ? 'Thi thử' : 'Ôn tập'}
                                </span>
                                <span
                                  className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                                    asg.windowStatus === 'open'
                                      ? 'bg-emerald-100 text-emerald-700'
                                      : asg.windowStatus === 'upcoming'
                                      ? 'bg-amber-100 text-amber-800'
                                      : 'bg-slate-100 text-slate-600'
                                  }`}
                                >
                                  {asg.windowStatus === 'open'
                                    ? 'Đang mở'
                                    : asg.windowStatus === 'upcoming'
                                    ? 'Sắp mở'
                                    : 'Đã đóng'}
                                </span>
                                <span className="text-xs font-bold text-slate-900 truncate">{asg.title}</span>
                              </div>
                              <div className="text-[11px] text-slate-500 mt-0.5 flex items-center gap-2">
                                <span>{asg.questionCount || 0} câu</span>
                                <span>•</span>
                                <span className="inline-flex items-center gap-1">
                                  <Clock className="w-3 h-3" /> {asg.durationMinutes || 30} phút
                                </span>
                              </div>
                            </div>

                            <div className="flex items-center gap-1 shrink-0">
                              <button
                                type="button"
                                data-testid="admin-study-assignment-analytics-btn"
                                onClick={() => void handleViewStudyAnalytics(asg.id)}
                                title="Xem bảng điểm & bài nộp"
                                className="w-8 h-8 rounded-lg border border-indigo-200 bg-indigo-50 text-indigo-700 hover:bg-indigo-100 inline-flex items-center justify-center cursor-pointer"
                              >
                                <BarChart3 className="w-3.5 h-3.5" />
                              </button>
                              <button
                                type="button"
                                data-testid="admin-study-assignment-monitor-btn"
                                onClick={() => void handleViewStudyMonitor(asg.id)}
                                title="Giám sát thi SEB"
                                className="w-8 h-8 rounded-lg border border-amber-200 bg-amber-50 text-amber-700 hover:bg-amber-100 inline-flex items-center justify-center cursor-pointer"
                              >
                                <Monitor className="w-3.5 h-3.5" />
                              </button>
                              {confirmDeleteAssignmentId === asg.id ? (
                                <div className="inline-flex items-center gap-1 bg-rose-50 px-1.5 py-0.5 rounded-lg border border-rose-200">
                                  <button
                                    type="button"
                                    data-testid="admin-study-assignment-delete-confirm-btn"
                                    onClick={() => void handleDeleteStudyAssignment(asg.id)}
                                    className="px-2 py-0.5 rounded bg-rose-600 text-white text-[10px] font-bold cursor-pointer"
                                  >
                                    Xóa
                                  </button>
                                  <button
                                    type="button"
                                    data-testid="admin-study-assignment-delete-cancel-btn"
                                    onClick={() => setConfirmDeleteAssignmentId(null)}
                                    className="px-1.5 py-0.5 rounded bg-white text-slate-600 text-[10px] font-bold border border-slate-200 cursor-pointer"
                                  >
                                    Hủy
                                  </button>
                                </div>
                              ) : (
                                <button
                                  type="button"
                                  data-testid="admin-study-assignment-delete-btn"
                                  onClick={() => setConfirmDeleteAssignmentId(asg.id)}
                                  title="Xóa bài thi khỏi nhóm"
                                  className="w-8 h-8 rounded-lg border border-rose-200 bg-rose-50 text-rose-600 hover:bg-rose-100 inline-flex items-center justify-center cursor-pointer"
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
                </div>
              </div>
            )
          ) : !selectedGroup ? (
            <div className="flex-1 flex flex-col items-center justify-center p-10 text-center text-slate-400 text-xs">
              <Users className="w-8 h-8 mb-2 text-slate-300" />
              <p>Chọn một nhóm Q-Group bên trái để quản lý tin nhắn, thành viên và phân quyền.</p>
            </div>
          ) : (
            <>
              <div className="px-5 py-3.5 border-b border-slate-100 flex flex-wrap items-center justify-between gap-2">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <h4 className="text-sm font-extrabold text-slate-900 truncate">{selectedGroup.name}</h4>
                    <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-600 text-[10px] font-mono">{selectedGroup.code || 'DM'}</span>
                    {selectedGroup.isLocked && (
                      <span className="px-2 py-0.5 rounded bg-rose-100 text-rose-700 text-[10px] font-bold">Đang khóa chat</span>
                    )}
                  </div>
                  <p className="text-[11px] text-slate-500 mt-0.5 truncate">
                    Trưởng nhóm: <strong>{selectedGroup.ownerEmail}</strong> • {(selectedGroup.members || []).length} thành viên
                  </p>
                </div>

                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    data-testid="admin-qgroup-lock-btn"
                    onClick={() => runGroupAction(selectedGroup.id, selectedGroup.isLocked ? 'unlock' : 'lock')}
                    className="px-2.5 py-1.5 rounded-lg bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-200 text-[11px] font-bold inline-flex items-center gap-1 cursor-pointer"
                  >
                    {selectedGroup.isLocked ? <Unlock className="w-3 h-3" /> : <Lock className="w-3 h-3" />}
                    <span>{selectedGroup.isLocked ? 'Mở khóa nhóm' : 'Khóa nhóm'}</span>
                  </button>

                  {confirmDeleteId === selectedGroup.id ? (
                    <div className="inline-flex items-center gap-1 bg-rose-50 border border-rose-200 rounded-lg px-2 py-1">
                      <button
                        type="button"
                        data-testid="admin-qgroup-confirm-del-btn"
                        onClick={() => runGroupAction(selectedGroup.id, 'delete')}
                        className="text-[11px] font-extrabold text-rose-700 hover:underline cursor-pointer"
                      >
                        Xác nhận giải tán
                      </button>
                      <button
                        type="button"
                        data-testid="admin-qgroup-cancel-del-btn"
                        onClick={() => setConfirmDeleteId(null)}
                        className="text-[11px] text-slate-500 ml-1 cursor-pointer"
                      >
                        Hủy
                      </button>
                    </div>
                  ) : (
                    <button
                      type="button"
                      data-testid="admin-qgroup-delete-btn"
                      onClick={() => setConfirmDeleteId(selectedGroup.id)}
                      className="p-1.5 rounded-lg bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 cursor-pointer"
                      title="Giải tán nhóm vĩnh viễn"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  )}
                </div>
              </div>

              {/* Sub-tabs */}
              <div className="px-5 py-2 border-b border-slate-100 flex items-center gap-2 bg-slate-50/50 text-xs">
                {[
                  { id: 'messages' as const, label: `Tin nhắn (${(selectedGroup.messages || []).length})`, icon: MessageSquare },
                  { id: 'members' as const, label: `Thành viên (${(selectedGroup.members || []).length})`, icon: Users },
                  { id: 'settings' as const, label: 'Cài đặt nhóm', icon: Settings },
                ].map((tab) => {
                  const Icon = tab.icon;
                  return (
                    <button
                      key={tab.id}
                      type="button"
                      data-testid={`admin-qgroup-tab-${tab.id}-btn`}
                      onClick={() => setWorkspaceTab(tab.id)}
                      className={`px-3 py-1.5 rounded-xl font-bold inline-flex items-center gap-1.5 transition-all cursor-pointer ${
                        workspaceTab === tab.id ? 'bg-white text-[#008689] shadow-2xs border border-slate-200/80' : 'text-slate-600 hover:text-slate-900'
                      }`}
                    >
                      <Icon className="w-3.5 h-3.5" />
                      <span>{tab.label}</span>
                    </button>
                  );
                })}
              </div>

              {workspaceTab === 'messages' && (
                <>
                  <div className="flex-1 overflow-y-auto p-5 space-y-2.5 max-h-[400px]">
                    {(selectedGroup.messages || []).length === 0 ? (
                      <p className="text-center text-xs text-slate-400 py-10">Chưa có tin nhắn nào trong nhóm.</p>
                    ) : (
                      (selectedGroup.messages || []).map((m: any) => (
                        <div key={m.id} className="p-3 rounded-xl bg-slate-50 border border-slate-100 flex items-start justify-between gap-2">
                          <div className="min-w-0">
                            <div className="flex items-center gap-1.5 text-[11px]">
                              <span className="font-bold text-slate-800">{m.senderName || m.senderEmail}</span>
                              {m.senderRole === 'ADMIN' && (
                                <span className="px-1.5 py-0.2 rounded bg-teal-100 text-[#008689] text-[9px] font-bold">Ban Quản Trị</span>
                              )}
                              {m.isPinned && (
                                <span className="px-1.5 py-0.2 rounded bg-amber-100 text-amber-800 text-[9px] font-bold">Đã ghim</span>
                              )}
                              <span className="text-slate-400">• {m.timestamp || ''}</span>
                            </div>
                            <p className="text-xs text-slate-700 mt-1 whitespace-pre-line">{m.content || m.text || '(Tệp đính kèm)'}</p>
                          </div>
                          <div className="flex items-center gap-1 shrink-0">
                            <button
                              type="button"
                              data-testid="admin-qgroup-msg-pin-btn"
                              onClick={() => runMsgAction(m.id, m.isPinned ? 'unpin' : 'pin')}
                              className="p-1.5 rounded-lg hover:bg-amber-100 text-amber-700 cursor-pointer"
                              title={m.isPinned ? 'Bỏ ghim tin nhắn' : 'Ghim tin nhắn'}
                            >
                              <Pin className="w-3.5 h-3.5" />
                            </button>
                            <button
                              type="button"
                              data-testid="admin-qgroup-msg-del-btn"
                              onClick={() => runMsgAction(m.id, 'delete')}
                              className="p-1.5 rounded-lg hover:bg-rose-100 text-rose-600 cursor-pointer"
                              title="Xóa tin nhắn"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                            </button>
                          </div>
                        </div>
                      ))
                    )}
                  </div>

                  <form onSubmit={handleSendAdminMessage} className="p-3.5 border-t border-slate-100 space-y-2">
                    <div className="flex items-center gap-2">
                      <input
                        type="text"
                        data-testid="admin-qgroup-msg-input"
                        value={msgText}
                        onChange={(e) => setMsgText(e.target.value)}
                        placeholder="Gửi tin nhắn hoặc thông báo chính thức vào nhóm..."
                        className="flex-1 px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 text-xs focus:outline-none focus:bg-white focus:border-[#008689]"
                      />
                      <button
                        type="submit"
                        data-testid="admin-qgroup-msg-send-btn"
                        disabled={!msgText.trim() || busyKey === 'send-msg'}
                        className="px-3.5 py-2 rounded-xl bg-[#008689] hover:bg-[#007072] disabled:opacity-40 text-white text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer"
                      >
                        <Send className="w-3.5 h-3.5" />
                        <span>Gửi</span>
                      </button>
                    </div>
                    <label className="inline-flex items-center gap-1.5 text-[11px] text-slate-600 cursor-pointer">
                      <input
                        type="checkbox"
                        data-testid="admin-qgroup-msg-pin-new-checkbox"
                        checked={pinNewMsg}
                        onChange={(e) => setPinNewMsg(e.target.checked)}
                      />
                      <span>Ghim thông báo này trong nhóm</span>
                    </label>
                  </form>
                </>
              )}

              {workspaceTab === 'members' && (
                <div className="flex-1 overflow-y-auto p-5 space-y-4 max-h-[480px]">
                  <div className="flex items-center gap-2">
                    <input
                      type="email"
                      data-testid="admin-qgroup-add-member-input"
                      value={addMemberEmail}
                      onChange={(e) => setAddMemberEmail(e.target.value)}
                      placeholder="Nhập email giảng viên để thêm trực tiếp vào nhóm..."
                      className="flex-1 px-3 py-2 rounded-xl border border-slate-200 text-xs focus:outline-none focus:border-[#008689]"
                    />
                    <button
                      type="button"
                      data-testid="admin-qgroup-add-member-btn"
                      disabled={!addMemberEmail.trim()}
                      onClick={() => runMemberAction('add', addMemberEmail)}
                      className="px-3.5 py-2 rounded-xl bg-[#008689] disabled:opacity-40 text-white text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer"
                    >
                      <UserPlus className="w-3.5 h-3.5" />
                      <span>Thêm thành viên</span>
                    </button>
                  </div>

                  {(selectedGroup.pendingRequests || []).length > 0 && (
                    <div className="p-3.5 rounded-xl bg-amber-50/70 border border-amber-200 space-y-2">
                      <div className="text-[11px] font-extrabold text-amber-900">
                        Yêu cầu chờ duyệt ({selectedGroup.pendingRequests.length})
                      </div>
                      {selectedGroup.pendingRequests.map((req: any, idx: number) => {
                        const email = typeof req === 'string' ? req : req.email;
                        return (
                          <div key={email || idx} className="flex items-center justify-between gap-2 text-xs bg-white px-3 py-2 rounded-lg border border-amber-100">
                            <span className="font-semibold text-slate-800">{email}</span>
                            <div className="flex items-center gap-1.5">
                              <button
                                type="button"
                                data-testid="admin-qgroup-req-approve-btn"
                                onClick={() => runMemberAction('approve_request', email)}
                                className="px-2.5 py-1 rounded-lg bg-emerald-600 text-white text-[11px] font-bold cursor-pointer"
                              >
                                Duyệt
                              </button>
                              <button
                                type="button"
                                data-testid="admin-qgroup-req-reject-btn"
                                onClick={() => runMemberAction('reject_request', email)}
                                className="px-2.5 py-1 rounded-lg bg-slate-200 text-slate-700 text-[11px] font-bold cursor-pointer"
                              >
                                Từ chối
                              </button>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}

                  <div className="divide-y divide-slate-100 border border-slate-200 rounded-xl">
                    {(selectedGroup.members || []).map((email: string) => {
                      const clean = String(email).toLowerCase();
                      const isOwner = clean === String(selectedGroup.ownerEmail || '').toLowerCase();
                      const isAdm = (selectedGroup.admins || []).some((a: string) => a.toLowerCase() === clean);
                      return (
                        <div key={clean} className="px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs">
                          <div className="flex items-center gap-2 min-w-0">
                            <span className="font-semibold text-slate-800 truncate">{clean}</span>
                            {isOwner && <span className="px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 text-[10px] font-bold">Trưởng nhóm</span>}
                            {!isOwner && isAdm && <span className="px-1.5 py-0.5 rounded bg-teal-100 text-[#008689] text-[10px] font-bold">Phó nhóm</span>}
                          </div>
                          {!isOwner && (
                            <div className="flex items-center gap-1">
                              <button
                                type="button"
                                data-testid="admin-qgroup-member-admin-btn"
                                onClick={() => runMemberAction(isAdm ? 'remove_admin' : 'make_admin', clean)}
                                className="px-2 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-[10px] font-bold text-slate-700 inline-flex items-center gap-1 cursor-pointer"
                              >
                                <Shield className="w-3 h-3" />
                                <span>{isAdm ? 'Hạ phó' : 'Phó nhóm'}</span>
                              </button>
                              <button
                                type="button"
                                data-testid="admin-qgroup-member-owner-btn"
                                onClick={() => runMemberAction('transfer_owner', clean)}
                                className="px-2 py-1 rounded-lg bg-amber-50 hover:bg-amber-100 text-[10px] font-bold text-amber-800 inline-flex items-center gap-1 cursor-pointer"
                              >
                                <Crown className="w-3 h-3" />
                                <span>Chuyển chủ</span>
                              </button>
                              <button
                                type="button"
                                data-testid="admin-qgroup-member-remove-btn"
                                onClick={() => runMemberAction('remove', clean)}
                                className="px-2 py-1 rounded-lg bg-rose-50 hover:bg-rose-100 text-[10px] font-bold text-rose-700 cursor-pointer"
                              >
                                Kích
                              </button>
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}

              {workspaceTab === 'settings' && (
                <form onSubmit={handleSaveSettings} className="p-5 space-y-3 text-xs">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                      <label className="block font-bold text-slate-700 mb-1">Tên nhóm Q-Group</label>
                      <input
                        type="text"
                        data-testid="admin-qgroup-edit-name-input"
                        value={editName}
                        onChange={(e) => setEditName(e.target.value)}
                        className="w-full px-3 py-2 rounded-xl border border-slate-200"
                        required
                      />
                    </div>
                    <div>
                      <label className="block font-bold text-slate-700 mb-1">Khoa / Bộ môn</label>
                      <input
                        type="text"
                        data-testid="admin-qgroup-edit-dept-input"
                        value={editDept}
                        onChange={(e) => setEditDept(e.target.value)}
                        className="w-full px-3 py-2 rounded-xl border border-slate-200"
                      />
                    </div>
                    <div>
                      <label className="block font-bold text-slate-700 mb-1">Chính sách gia nhập</label>
                      <select
                        data-testid="admin-qgroup-edit-policy-select"
                        value={editPolicy}
                        onChange={(e) => setEditPolicy(e.target.value)}
                        className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white"
                      >
                        <option value="open">Tự do tham gia (Open)</option>
                        <option value="approval">Cần duyệt yêu cầu (Approval)</option>
                        <option value="invite_only">Chỉ theo lời mời (Invite Only)</option>
                      </select>
                    </div>
                    <div>
                      <label className="block font-bold text-slate-700 mb-1">Email Trưởng nhóm</label>
                      <input
                        type="email"
                        data-testid="admin-qgroup-edit-owner-input"
                        value={editOwner}
                        onChange={(e) => setEditOwner(e.target.value)}
                        className="w-full px-3 py-2 rounded-xl border border-slate-200"
                      />
                    </div>
                  </div>
                  <div>
                    <label className="block font-bold text-slate-700 mb-1">Mô tả nhóm</label>
                    <textarea
                      data-testid="admin-qgroup-edit-desc-input"
                      rows={3}
                      value={editDesc}
                      onChange={(e) => setEditDesc(e.target.value)}
                      className="w-full px-3 py-2 rounded-xl border border-slate-200"
                    />
                  </div>
                  <div className="flex justify-end">
                    <button
                      type="submit"
                      data-testid="admin-qgroup-edit-save-btn"
                      disabled={busyKey === 'save-settings'}
                      className="px-4 py-2 rounded-xl bg-[#008689] text-white font-bold inline-flex items-center gap-1.5 cursor-pointer"
                    >
                      <Check className="w-3.5 h-3.5" />
                      <span>Lưu cài đặt nhóm</span>
                    </button>
                  </div>
                </form>
              )}
            </>
          )}
        </div>
      </div>

      {/* Create Group Modal */}
      {showCreateModal && (
        <div
          data-testid="admin-qgroup-create-modal"
          className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4"
        >
          <form onSubmit={handleCreateGroup} className="w-full max-w-lg bg-white rounded-2xl shadow-2xl border border-slate-200 overflow-hidden">
            <div className="px-5 py-3.5 bg-[#008689] text-white flex items-center justify-between">
              <span className="text-sm font-extrabold">Tạo Hội Nhóm Q-Group Mới (Admin)</span>
              <button
                type="button"
                data-testid="admin-qgroup-create-close-btn"
                onClick={() => setShowCreateModal(false)}
                className="p-1 rounded-lg hover:bg-white/15 cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="p-5 space-y-3 text-xs">
              <div>
                <label className="block font-bold text-slate-700 mb-1">Tên nhóm</label>
                <input
                  type="text"
                  data-testid="admin-qgroup-create-name-input"
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  placeholder="VD: Hội đồng Thẩm định Đề thi CNTT"
                  className="w-full px-3 py-2 rounded-xl border border-slate-200"
                  required
                />
              </div>
              <div>
                <label className="block font-bold text-slate-700 mb-1">Khoa / Bộ môn</label>
                <input
                  type="text"
                  data-testid="admin-qgroup-create-dept-input"
                  value={newDept}
                  onChange={(e) => setNewDept(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl border border-slate-200"
                />
              </div>
              <div>
                <label className="block font-bold text-slate-700 mb-1">Mô tả</label>
                <textarea
                  data-testid="admin-qgroup-create-desc-input"
                  rows={2}
                  value={newDesc}
                  onChange={(e) => setNewDesc(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl border border-slate-200"
                />
              </div>
              <div>
                <label className="block font-bold text-slate-700 mb-1">Danh sách email thành viên (phân tách bằng dấu phẩy)</label>
                <input
                  type="text"
                  data-testid="admin-qgroup-create-members-input"
                  value={newMembersRaw}
                  onChange={(e) => setNewMembersRaw(e.target.value)}
                  placeholder="nguyentann0804@gmail.com, tannv2615@uut.edu.vn"
                  className="w-full px-3 py-2 rounded-xl border border-slate-200"
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  data-testid="admin-qgroup-create-cancel-btn"
                  onClick={() => setShowCreateModal(false)}
                  className="px-3.5 py-2 rounded-xl border border-slate-200 text-slate-600 font-bold cursor-pointer"
                >
                  Hủy
                </button>
                <button
                  type="submit"
                  data-testid="admin-qgroup-create-submit-btn"
                  disabled={!newName.trim() || busyKey === 'create-group'}
                  className="px-4 py-2 rounded-xl bg-[#008689] text-white font-bold cursor-pointer"
                >
                  Tạo nhóm ngay
                </button>
              </div>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
