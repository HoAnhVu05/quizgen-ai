import React, { useEffect, useState } from 'react';
import { Mail, X, FileText, Send, Users, MessageSquare, ShieldCheck, Loader2 } from 'lucide-react';
import { TextbookFile, UserProfile } from '../../types';
import apiClient from '../../services/apiClient';
import { serializeForServer, ForumPost } from '../forum/forumTypesAndData';
import { normalizeVietnameseLegacyFont } from '../../utils/vietnameseFontUtils';

export interface ShareEmailModalProps {
  isOpen: boolean;
  selectedBook: TextbookFile | null;
  onClose: () => void;
  targetColleagueEmail: string;
  setTargetColleagueEmail: (email: string) => void;
  shareEmailMessage: string;
  setShareEmailMessage: (msg: string) => void;
  onSubmit: (e: React.FormEvent, opts?: { attachFile?: boolean }) => void | Promise<void>;
  currentUser?: UserProfile | null;
  onShowToast?: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
}

export const ShareEmailModal: React.FC<ShareEmailModalProps> = ({
  isOpen,
  selectedBook,
  onClose,
  targetColleagueEmail,
  setTargetColleagueEmail,
  shareEmailMessage,
  setShareEmailMessage,
  onSubmit,
  currentUser,
  onShowToast,
}) => {
  const [shareChannel, setShareChannel] = useState<'email' | 'qgroup' | 'forum'>('email');
  const [attachFile, setAttachFile] = useState(false);
  const [isSending, setIsSending] = useState(false);

  // Q-Group state
  const [qgroups, setQgroups] = useState<Array<{ id: string; name: string; department?: string }>>([]);
  const [selectedGroupId, setSelectedGroupId] = useState('');
  const [qgroupNote, setQgroupNote] = useState('');

  // Forum state
  const [forumTitle, setForumTitle] = useState('');
  const [forumContent, setForumContent] = useState('');

  const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api/v1';

  useEffect(() => {
    if (!isOpen || !selectedBook) return;
    setShareChannel('email');
    setAttachFile(false);
    setForumTitle(`Chia sẻ giáo trình: ${normalizeVietnameseLegacyFont(selectedBook.name)}`);
    setForumContent(
      `Thân gửi Quý Thầy/Cô tài liệu "${normalizeVietnameseLegacyFont(selectedBook.name)}" (${selectedBook.totalPages} trang, ${selectedBook.chaptersCount} chương) để tham khảo giảng dạy và biên soạn đề thi.`
    );
    setQgroupNote(`Chia sẻ tài liệu giáo trình: ${normalizeVietnameseLegacyFont(selectedBook.name)}`);

    const emailQuery = currentUser?.email ? `?email=${encodeURIComponent(currentUser.email)}` : '';
    apiClient
      .fetch(`${API_BASE}/documents/qgroups${emailQuery}`)
      .then((r) => (r.ok ? r.json() : []))
      .then((list) => {
        if (Array.isArray(list)) {
          setQgroups(list.map((g: any) => ({ id: String(g.id), name: String(g.name || 'Nhóm'), department: g.department })));
          if (list[0]?.id) setSelectedGroupId(String(list[0].id));
        }
      })
      .catch(() => {});
  }, [isOpen, selectedBook, currentUser?.email, API_BASE]);

  if (!isOpen || !selectedBook) return null;

  const handleChannelSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (isSending) return;

    if (shareChannel === 'email') {
      setIsSending(true);
      try {
        await onSubmit(e, { attachFile: !selectedBook.isShared && attachFile });
      } finally {
        setIsSending(false);
      }
      return;
    }

    if (shareChannel === 'qgroup') {
      if (!selectedGroupId) {
        onShowToast?.('warning', 'Chưa chọn nhóm Q-Group', 'Vui lòng chọn hội nhóm hoặc cuộc trò chuyện Q-Group.');
        return;
      }
      setIsSending(true);
      try {
        const now = new Date();
        const timeStr = `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`;
        const msgPayload = {
          id: `msg-${Date.now()}`,
          senderEmail: currentUser?.email || 'lecturer@quizgen.ai',
          senderName: currentUser?.fullName || 'Giảng viên',
          senderTitle: currentUser?.department || currentUser?.academicTitle || 'Giảng viên',
          avatarColor: 'bg-teal-600',
          text: qgroupNote.trim() || `Chia sẻ giáo trình: ${selectedBook.name}`,
          timestamp: timeStr,
          attachment: {
            type: 'textbook',
            id: selectedBook.id,
            name: selectedBook.name,
            size: selectedBook.size,
            totalPages: selectedBook.totalPages,
            authorName: selectedBook.authorName || currentUser?.fullName || 'Giảng viên',
          },
        };
        const res = await apiClient.fetch(`${API_BASE}/documents/qgroups/${encodeURIComponent(selectedGroupId)}/messages`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(msgPayload),
        });
        if (!res.ok) throw new Error('Không gửi được tin nhắn vào Q-Group.');
        const targetGroup = qgroups.find((g) => g.id === selectedGroupId);
        onShowToast?.('success', 'Đã gửi vào Q-Group', `Giáo trình "${selectedBook.name}" đã được gửi vào "${targetGroup?.name || 'nhóm Q-Group'}".`);
        onClose();
      } catch (err: any) {
        onShowToast?.('error', 'Lỗi chia sẻ Q-Group', err?.message || 'Vui lòng thử lại.');
      } finally {
        setIsSending(false);
      }
      return;
    }

    if (shareChannel === 'forum') {
      setIsSending(true);
      try {
        const newPost: ForumPost = {
          id: `post-tb-${Date.now()}`,
          title: forumTitle.trim() || `Chia sẻ giáo trình: ${selectedBook.name}`,
          authorEmail: currentUser?.email || '',
          authorName: currentUser?.fullName || 'Giảng viên UTH',
          authorAvatarUrl: currentUser?.avatarUrl || '',
          authorTitle: currentUser?.academicTitle || 'TS.',
          authorRole: currentUser?.role || 'Giảng viên',
          department: currentUser?.department || 'Khoa Công nghệ Thông tin',
          createdAt: new Date().toISOString(),
          category: 'textbook',
          tags: ['Giáo trình', 'Học liệu'],
          content: forumContent.trim(),
          attachmentFileName: selectedBook.name,
          attachmentFileSize: selectedBook.size,
          attachmentUrl: `${API_BASE}/documents/documents/${selectedBook.id}/download`,
          likes: 0,
          comments: [],
        };
        const res = await apiClient.fetch(`${API_BASE}/documents/forum/posts`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(serializeForServer(newPost)),
        });
        if (!res.ok) throw new Error('Không thể đăng bài lên Diễn đàn.');
        onShowToast?.('success', 'Đã đăng lên Diễn đàn', `Giáo trình "${selectedBook.name}" đã được chia sẻ trong mục Học liệu của Diễn đàn.`);
        onClose();
      } catch (err: any) {
        onShowToast?.('error', 'Lỗi đăng Diễn đàn', err?.message || 'Vui lòng thử lại.');
      } finally {
        setIsSending(false);
      }
    }
  };

  return (
    <div data-testid="textbook-share-email-modal" data-doc-id={selectedBook.id} className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="bg-white w-full max-w-lg rounded-3xl shadow-2xl border border-slate-200 overflow-hidden flex flex-col p-6 space-y-4">
        <div className="flex items-center justify-between pb-2 border-b border-slate-100">
          <div className="flex items-center gap-2">
            <Send className="w-5 h-5 text-[#008689]" />
            <h3 className="font-extrabold text-slate-900 text-sm">Chia Sẻ Giáo Trình Đa Kênh</h3>
          </div>
          <button data-testid="textbook-share-email-close-btn" onClick={onClose} className="text-slate-400 hover:text-slate-700 cursor-pointer">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-3 bg-teal-50/60 rounded-2xl border border-teal-100 text-xs flex items-center gap-2.5">
          <FileText className="w-4 h-4 text-[#008689] shrink-0" />
          <div className="truncate flex-1">
            <strong className="text-slate-900 block truncate">{normalizeVietnameseLegacyFont(selectedBook.name)}</strong>
            <span className="text-[10px] text-slate-500 font-mono">
              {selectedBook.size} • {selectedBook.totalPages} trang • {selectedBook.isShared ? 'Thư viện dùng chung' : 'Giáo trình cá nhân'}
            </span>
          </div>
        </div>

        {/* Channel Tabs */}
        <div className="grid grid-cols-3 gap-1.5 bg-slate-100 p-1 rounded-xl border border-slate-200 text-xs">
          <button
            data-testid="textbook-share-tab-email-btn"
            type="button"
            onClick={() => setShareChannel('email')}
            className={`py-1.5 px-2 rounded-lg font-bold flex items-center justify-center gap-1.5 transition-all cursor-pointer ${
              shareChannel === 'email' ? 'bg-white text-[#008689] shadow-xs' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <Mail className="w-3.5 h-3.5" />
            <span>Email SMTP</span>
          </button>
          <button
            data-testid="textbook-share-tab-qgroup-btn"
            type="button"
            onClick={() => setShareChannel('qgroup')}
            className={`py-1.5 px-2 rounded-lg font-bold flex items-center justify-center gap-1.5 transition-all cursor-pointer ${
              shareChannel === 'qgroup' ? 'bg-white text-[#008689] shadow-xs' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <Users className="w-3.5 h-3.5" />
            <span>Q-Group</span>
          </button>
          <button
            data-testid="textbook-share-tab-forum-btn"
            type="button"
            onClick={() => setShareChannel('forum')}
            className={`py-1.5 px-2 rounded-lg font-bold flex items-center justify-center gap-1.5 transition-all cursor-pointer ${
              shareChannel === 'forum' ? 'bg-white text-[#008689] shadow-xs' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <MessageSquare className="w-3.5 h-3.5" />
            <span>Diễn đàn</span>
          </button>
        </div>

        <form onSubmit={handleChannelSubmit} className="space-y-3 text-xs">
          {shareChannel === 'email' && (
            <>
              <div>
                <label className="block font-bold text-slate-700 mb-1">Email giảng viên đồng nghiệp *</label>
                <input
                  data-testid="textbook-share-email-input"
                  type="email"
                  required
                  value={targetColleagueEmail}
                  onChange={(e) => setTargetColleagueEmail(e.target.value)}
                  placeholder="Ví dụ: colleague@ut.edu.vn..."
                  className="w-full p-2.5 bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:bg-white focus:border-[#008689]"
                />
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1">Lời nhắn gửi kèm (Tùy chọn)</label>
                <textarea
                  data-testid="textbook-share-email-message-input"
                  value={shareEmailMessage}
                  onChange={(e) => setShareEmailMessage(e.target.value)}
                  placeholder="Gửi Thầy/Cô giáo trình để tham khảo sinh đề thi giữa kỳ..."
                  rows={2}
                  className="w-full p-2.5 bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:bg-white focus:border-[#008689] resize-none"
                />
              </div>

              {selectedBook.isShared ? (
                <div className="p-2.5 rounded-xl bg-amber-50 border border-amber-200 text-[11px] text-amber-900 flex items-start gap-2">
                  <ShieldCheck className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                  <span>
                    <strong>Bảo mật học liệu Thư viện:</strong> Email chỉ gửi thông báo và liên kết đăng nhập nội bộ (không đính kèm tệp thô ra email ngoài).
                  </span>
                </div>
              ) : (
                <label className="flex items-center gap-2 text-[11px] text-slate-600 cursor-pointer select-none">
                  <input
                    data-testid="textbook-share-attach-checkbox"
                    type="checkbox"
                    checked={attachFile}
                    onChange={(e) => setAttachFile(e.target.checked)}
                    className="rounded border-slate-300 text-[#008689]"
                  />
                  <span>Đính kèm tệp giáo trình gốc (chỉ áp dụng cho file cá nhân ≤ 10 MB)</span>
                </label>
              )}
            </>
          )}

          {shareChannel === 'qgroup' && (
            <>
              <div>
                <label className="block font-bold text-slate-700 mb-1">Chọn Hội nhóm / Chat Q-Group *</label>
                <select
                  data-testid="textbook-share-qgroup-select"
                  value={selectedGroupId}
                  onChange={(e) => setSelectedGroupId(e.target.value)}
                  className="w-full p-2.5 bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:bg-white focus:border-[#008689]"
                >
                  {qgroups.length === 0 && <option value="">Chưa có nhóm Q-Group nào</option>}
                  {qgroups.map((g) => (
                    <option key={g.id} value={g.id}>
                      {g.name} {g.department ? `(${g.department})` : ''}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block font-bold text-slate-700 mb-1">Lời nhắn gửi nhóm</label>
                <textarea
                  data-testid="textbook-share-qgroup-message-input"
                  value={qgroupNote}
                  onChange={(e) => setQgroupNote(e.target.value)}
                  rows={2}
                  className="w-full p-2.5 bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:bg-white focus:border-[#008689] resize-none"
                />
              </div>
            </>
          )}

          {shareChannel === 'forum' && (
            <>
              <div>
                <label className="block font-bold text-slate-700 mb-1">Tiêu đề bài đăng Diễn đàn *</label>
                <input
                  data-testid="textbook-share-forum-title-input"
                  type="text"
                  required
                  value={forumTitle}
                  onChange={(e) => setForumTitle(e.target.value)}
                  className="w-full p-2.5 bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:bg-white focus:border-[#008689]"
                />
              </div>
              <div>
                <label className="block font-bold text-slate-700 mb-1">Nội dung giới thiệu học liệu</label>
                <textarea
                  data-testid="textbook-share-forum-content-input"
                  value={forumContent}
                  onChange={(e) => setForumContent(e.target.value)}
                  rows={3}
                  className="w-full p-2.5 bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:bg-white focus:border-[#008689] resize-none"
                />
              </div>
            </>
          )}

          <div className="pt-2 flex justify-end gap-2">
            <button
              data-testid="textbook-share-email-cancel-btn"
              type="button"
              onClick={onClose}
              className="px-4 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 font-bold text-slate-600 cursor-pointer"
            >
              Hủy
            </button>
            <button
              data-testid="textbook-share-email-submit-btn"
              type="submit"
              disabled={isSending}
              className="px-4 py-2 rounded-xl bg-[#008689] hover:bg-[#006f72] text-white font-bold shadow-xs flex items-center gap-1.5 disabled:opacity-60 cursor-pointer"
            >
              {isSending ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />}
              <span>
                {shareChannel === 'email'
                  ? 'Gửi Email Ngay'
                  : shareChannel === 'qgroup'
                  ? 'Gửi vào Q-Group'
                  : 'Đăng lên Diễn đàn'}
              </span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};

export default ShareEmailModal;
