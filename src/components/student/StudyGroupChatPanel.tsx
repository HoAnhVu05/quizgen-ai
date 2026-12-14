import React, { useCallback, useEffect, useRef, useState } from 'react';
import { BookOpen, Loader2, MessageSquare, Pin, RefreshCw, Send, Trash2 } from 'lucide-react';
import { apiClient, API_BASE } from '../../services/apiClient';
import { UserProfile } from '../../types';
import { UserAvatar } from '../common/UserAvatar';

export interface StudyChatMessage {
  id: string;
  groupId: string;
  senderId?: string;
  senderEmail: string;
  senderName: string;
  senderTitle?: string;
  senderRole?: 'owner_lecturer' | 'co_lecturer' | 'student' | 'admin' | string;
  senderAvatarUrl?: string;
  text: string;
  attachment?: {
    type?: string;
    id?: string;
    name?: string;
    mode?: string;
    durationMinutes?: number;
    questionCount?: number;
  } | null;
  isPinned?: boolean;
  timestamp?: string;
  createdAt?: string;
}

interface StudyGroupChatPanelProps {
  groupId: string;
  groupName?: string;
  currentUser: UserProfile;
  isStaff?: boolean;
  onSelectAssignment?: (assignmentId: string) => void;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const StudyGroupChatPanel: React.FC<StudyGroupChatPanelProps> = ({
  groupId,
  groupName,
  currentUser,
  isStaff = false,
  onSelectAssignment,
  onShowToast,
}) => {
  const [messages, setMessages] = useState<StudyChatMessage[]>([]);
  const [loading, setLoading] = useState(false);
  const [sending, setSending] = useState(false);
  const [draft, setDraft] = useState('');
  const endRef = useRef<HTMLDivElement>(null);

  const loadMessages = useCallback(async () => {
    if (!groupId || groupId.startsWith('__')) return;
    setLoading(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/student/groups/${encodeURIComponent(groupId)}/messages`);
      if (res.ok) {
        const data = await res.json();
        setMessages(Array.isArray(data?.messages) ? data.messages : []);
      }
    } catch {
    } finally {
      setLoading(false);
    }
  }, [groupId]);

  useEffect(() => {
    void loadMessages();
  }, [loadMessages]);

  useEffect(() => {
    const onStudyRefresh = (ev: Event) => {
      const detail = (ev as CustomEvent)?.detail;
      if (!detail?.group?.id || detail.group.id === groupId) {
        void loadMessages();
      }
    };
    window.addEventListener('quizgen:study-groups-refresh', onStudyRefresh);
    return () => window.removeEventListener('quizgen:study-groups-refresh', onStudyRefresh);
  }, [groupId, loadMessages]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'auto', block: 'end' });
  }, [groupId, messages.length]);

  const handleSend = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    const text = draft.trim();
    if (!text || sending || !groupId) return;
    setSending(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/student/groups/${encodeURIComponent(groupId)}/messages`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          text,
          sender_name: currentUser.fullName || currentUser.email,
          sender_title: isStaff ? currentUser.academicTitle || 'Giảng viên' : 'Sinh viên',
          sender_avatar_url: currentUser.avatarUrl || '',
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok && data?.message) {
        setDraft('');
        setMessages((prev) => [...prev, data.message]);
      } else {
        onShowToast?.('error', 'Không gửi được tin nhắn', data?.detail || 'Vui lòng thử lại.');
      }
    } finally {
      setSending(false);
    }
  };

  const handleTogglePin = async (msgId: string) => {
    if (!isStaff || msgId.startsWith('sgm-asg-')) return;
    const res = await apiClient.fetch(
      `${API_BASE}/student/groups/${encodeURIComponent(groupId)}/messages/${encodeURIComponent(msgId)}/pin`,
      { method: 'POST' }
    );
    if (res.ok) {
      const data = await res.json().catch(() => ({}));
      setMessages((prev) => prev.map((m) => (m.id === msgId ? { ...m, isPinned: Boolean(data?.isPinned) } : m)));
    }
  };

  const handleDelete = async (msgId: string) => {
    if (msgId.startsWith('sgm-asg-')) return;
    const res = await apiClient.fetch(
      `${API_BASE}/student/groups/${encodeURIComponent(groupId)}/messages/${encodeURIComponent(msgId)}`,
      { method: 'DELETE' }
    );
    if (res.ok) {
      setMessages((prev) => prev.filter((m) => m.id !== msgId));
    } else {
      onShowToast?.('warning', 'Không thể xóa tin nhắn', 'Bạn không có quyền thu hồi tin nhắn này.');
    }
  };

  const myEmail = (currentUser.email || '').trim().toLowerCase();
  const pinnedList = messages.filter((m) => m.isPinned);

  return (
    <div className="flex flex-col border border-slate-200 rounded-2xl bg-white overflow-hidden">
      <div className="px-4 py-2.5 border-b border-slate-100 bg-slate-50/70 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-xs font-bold text-slate-700 min-w-0">
          <MessageSquare className="w-3.5 h-3.5 text-[#008689] shrink-0" />
          <span className="truncate">Thảo luận lớp{groupName ? `: ${groupName}` : ''}</span>
        </div>
        <button
          type="button"
          data-testid="study-chat-refresh-btn"
          onClick={() => void loadMessages()}
          className="p-1.5 rounded-lg text-slate-500 hover:text-[#008689] hover:bg-teal-50 cursor-pointer"
          title="Làm mới tin nhắn lớp học"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
        </button>
      </div>

      {pinnedList.length > 0 && (
        <div className="px-4 py-2 bg-amber-50/80 border-b border-amber-200/70 text-[11px] text-amber-900 flex items-center gap-1.5">
          <Pin className="w-3 h-3 text-amber-600 shrink-0" />
          <span className="font-bold">Ghim:</span>
          <span className="truncate">{pinnedList[pinnedList.length - 1].text}</span>
        </div>
      )}

      <div className="h-80 overflow-y-auto p-4 space-y-3 bg-[#f7f9fb]">
        {loading && messages.length === 0 ? (
          <div className="py-16 text-center text-xs text-slate-400">
            <Loader2 className="w-4 h-4 animate-spin inline mr-1.5" />
            Đang tải thảo luận lớp học...
          </div>
        ) : messages.length === 0 ? (
          <div className="py-16 text-center text-xs text-slate-400 space-y-1">
            <MessageSquare className="w-7 h-7 text-slate-300 mx-auto" />
            <p className="font-semibold text-slate-600">Chưa có tin nhắn nào trong lớp học tập</p>
            <p>Trao đổi bài tập, dặn dò lịch thi hoặc giải đáp câu hỏi ngay tại đây.</p>
          </div>
        ) : (
          messages.map((m) => {
            const isMine = (m.senderEmail || '').trim().toLowerCase() === myEmail;
            const isLec = m.senderRole === 'owner_lecturer' || m.senderRole === 'co_lecturer' || m.senderRole === 'admin';
            const isSynthetic = m.id.startsWith('sgm-asg-');
            return (
              <div key={m.id} className={`flex items-start gap-2.5 group ${isMine ? 'flex-row-reverse' : ''}`}>
                <UserAvatar
                  avatarUrl={m.senderAvatarUrl}
                  name={m.senderName}
                  email={m.senderEmail}
                  size="sm"
                  className="w-7 h-7 shrink-0 mt-0.5"
                />
                <div className={`max-w-[80%] space-y-1 ${isMine ? 'items-end flex flex-col' : ''}`}>
                  <div className="flex items-center gap-1.5 text-[10px] text-slate-500">
                    <span className="font-bold text-slate-700">{m.senderName}</span>
                    {isLec && (
                      <span className="px-1.5 py-0.5 rounded bg-teal-50 text-[#008689] border border-teal-200 font-bold text-[9px]">
                        {m.senderRole === 'co_lecturer' ? 'Đồng GV' : 'Giảng viên'}
                      </span>
                    )}
                    {m.timestamp && <span>{m.timestamp}</span>}
                  </div>
                  <div
                    className={`px-3.5 py-2 rounded-2xl text-xs whitespace-pre-wrap shadow-2xs ${
                      isMine
                        ? 'bg-[#008689] text-white rounded-tr-sm'
                        : isLec
                        ? 'bg-white border border-teal-200/80 text-slate-800 rounded-tl-sm'
                        : 'bg-white border border-slate-200 text-slate-800 rounded-tl-sm'
                    }`}
                  >
                    {m.text}
                    {m.attachment?.type === 'study_assignment' && m.attachment.id && onSelectAssignment && (
                      <button
                        type="button"
                        data-testid="study-chat-assignment-open-btn"
                        onClick={() => onSelectAssignment(m.attachment!.id!)}
                        className={`mt-2 w-full flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl text-[11px] font-bold cursor-pointer ${
                          isMine
                            ? 'bg-white/15 hover:bg-white/25 text-white'
                            : 'bg-teal-50 hover:bg-teal-100 text-[#008689] border border-teal-200'
                        }`}
                      >
                        <BookOpen className="w-3.5 h-3.5 shrink-0" />
                        <span className="truncate">Mở bài: {m.attachment.name}</span>
                      </button>
                    )}
                  </div>
                  {!isSynthetic && (isStaff || isMine) && (
                    <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
                      {isStaff && (
                        <button
                          type="button"
                          data-testid="study-chat-pin-btn"
                          onClick={() => void handleTogglePin(m.id)}
                          className="p-1 rounded text-slate-400 hover:text-amber-600 cursor-pointer"
                          title={m.isPinned ? 'Bỏ ghim' : 'Ghim tin nhắn'}
                        >
                          <Pin className="w-3 h-3" />
                        </button>
                      )}
                      <button
                        type="button"
                        data-testid="study-chat-delete-btn"
                        onClick={() => void handleDelete(m.id)}
                        className="p-1 rounded text-slate-400 hover:text-rose-600 cursor-pointer"
                        title="Xóa tin nhắn"
                      >
                        <Trash2 className="w-3 h-3" />
                      </button>
                    </div>
                  )}
                </div>
              </div>
            );
          })
        )}
        <div ref={endRef} />
      </div>

      <form onSubmit={handleSend} className="p-2.5 border-t border-slate-100 bg-white flex items-center gap-2">
        <input
          type="text"
          data-testid="study-chat-input"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="Nhắn tin thảo luận trong lớp học tập..."
          className="flex-1 px-3 py-2 rounded-xl border border-slate-200 text-xs text-slate-800 outline-none focus:border-[#008689]"
        />
        <button
          type="submit"
          data-testid="study-chat-send-btn"
          disabled={sending || !draft.trim()}
          className="inline-flex items-center gap-1 px-3.5 py-2 rounded-xl bg-[#008689] hover:bg-[#007375] text-white text-xs font-bold cursor-pointer disabled:opacity-50"
        >
          <Send className="w-3.5 h-3.5" />
          <span>Gửi</span>
        </button>
      </form>
    </div>
  );
};
