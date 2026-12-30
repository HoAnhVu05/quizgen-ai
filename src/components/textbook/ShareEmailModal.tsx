import React, { useEffect, useState, useMemo } from 'react';
import {
  Mail, X, FileText, Send, Users, MessageSquare, ShieldCheck,
  Loader2, Search, Check, Plus, BookOpen, HelpCircle, Tag,
} from 'lucide-react';
import { TextbookFile, UserProfile } from '../../types';
import apiClient from '../../services/apiClient';
import { runCommand } from '../../services/quantaCommandRegistry';
import { normalizeAllowlistedAscii } from '../../utils/safeStorageValue';
import {
  getCleanChatName,
  removeVietnameseTones,
} from '../forum/forumTypesAndData';
import { normalizeVietnameseLegacyFont } from '../../utils/vietnameseFontUtils';
import { UserAvatar } from '../common/UserAvatar';
import { resolveChatDisplayInfo } from '../qgroup/chatUtils';

export interface ShareEmailModalProps {
  isOpen: boolean;
  selectedBook: TextbookFile | null;
  onClose: () => void;
  targetColleagueEmail: string;
  setTargetColleagueEmail: (email: string) => void;
  shareEmailMessage: string;
  setShareEmailMessage: (msg: string) => void;
  onSubmit: (
    e: React.FormEvent,
    opts?: { attachFile?: boolean; recipientEmails?: string[]; targetBook?: TextbookFile }
  ) => void | Promise<void>;
  currentUser?: UserProfile | null;
  onShowToast?: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
}

const SHARE_EMAIL_REGEX = /^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$/;

export const parseShareEmailInput = (raw: string) => {
  const tokens = raw
    .split(/[,;\s]+/)
    .map((t) => t.trim())
    .filter(Boolean);
  const seen = new Set<string>();
  const valid: string[] = [];
  const invalid: string[] = [];
  for (const t of tokens) {
    const lower = t.toLowerCase();
    if (seen.has(lower)) continue;
    seen.add(lower);
    if (SHARE_EMAIL_REGEX.test(t) && t.length <= 254) {
      valid.push(t);
    } else {
      invalid.push(t);
    }
  }
  return { valid, invalid };
};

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
  const [versionOptions, setVersionOptions] = useState<TextbookFile[]>([]);
  const [activeShareDoc, setActiveShareDoc] = useState<TextbookFile | null>(null);
  const [autoShareVersion, setAutoShareVersion] = useState(false);

  // Q-Group / Bạn bè picker state (hỗ trợ chọn nhiều nhóm / đồng nghiệp cùng lúc)
  const [qgroups, setQgroups] = useState<any[]>([]);
  const [selectedGroupIds, setSelectedGroupIds] = useState<string[]>([]);
  const [qgroupSearch, setQgroupSearch] = useState('');
  const [qgroupFilter, setQgroupFilter] = useState<'all' | 'groups' | 'direct'>('all');
  const [qgroupNote, setQgroupNote] = useState('');

  // Forum composer state
  const [forumCategory, setForumCategory] = useState<'textbook' | 'qa' | 'exam'>('textbook');
  const [forumTitle, setForumTitle] = useState('');
  const [forumContent, setForumContent] = useState('');
  const [forumTags, setForumTags] = useState<string[]>(['Giáo trình', 'Học liệu']);
  const [forumTagInput, setForumTagInput] = useState('');

  const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api/v1';
  const myName = currentUser?.fullName || 'Giảng viên';
  const myEmail = (currentUser?.email || '').trim().toLowerCase();

  useEffect(() => {
    if (!isOpen || !selectedBook) return;
    const cleanName = normalizeVietnameseLegacyFont(selectedBook.name);
    setShareChannel('email');
    setAttachFile(false);
    setQgroupSearch('');
    setQgroupFilter('all');
    setForumCategory('textbook');
    setForumTitle(`Chia sẻ giáo trình: ${cleanName}`);
    setForumContent(
      `Thân gửi Quý Thầy/Cô giáo trình "${cleanName}" (${selectedBook.totalPages} trang, ${selectedBook.chaptersCount} chương) để tham khảo giảng dạy và biên soạn đề thi.`
    );
    setForumTags(['Giáo trình', 'Học liệu']);
    setForumTagInput('');
    setQgroupNote(`Chia sẻ tài liệu giáo trình: ${cleanName}`);
    setActiveShareDoc(selectedBook);
    setVersionOptions([]);
    setAutoShareVersion(false);

    let cancelled = false;
    // Tải các phiên bản ready cùng Đời sách để người dùng chọn chính xác v1/v2 khi chia sẻ
    void apiClient
      .fetch(`${API_BASE}/documents/documents/${encodeURIComponent(selectedBook.id)}/versions`)
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (cancelled) return;
        const list = Array.isArray(data?.versions) ? data.versions : [];
        const readyList: TextbookFile[] = list
          .filter((v: any) => String(v?.status || '').toLowerCase() === 'ready')
          .map((v: any) => ({
            ...selectedBook, id: String(v.id), name: String(v.name || selectedBook.name),
            size: String(v.size || selectedBook.size),
            totalPages: Number(v.totalPages ?? selectedBook.totalPages ?? 0),
            chaptersCount: Number(v.chaptersCount ?? selectedBook.chaptersCount ?? 0),
            status: 'ready' as const,
            lineageId: String(v.lineageId || selectedBook.lineageId || selectedBook.id),
            versionNumber: Number(v.versionNumber ?? 1), isActiveVersion: Boolean(v.isActiveVersion),
            versionNote: v.versionNote || '', isShared: Boolean(v.isShared),
            sharingScope: (v.sharingScope || 'private') as TextbookFile['sharingScope'],
          }));
        setVersionOptions(readyList);
        const matched = readyList.find((v) => v.id === selectedBook.id);
        if (matched) setActiveShareDoc(matched);
      })
      .catch(() => {});
    let localGroups: any[] = [];
    try {
      const storageKey = myEmail ? `quizgen_qgroups_${myEmail}` : 'quizgen_qgroups';
      const rawLocal = localStorage.getItem(storageKey) || localStorage.getItem('quizgen_qgroups');
      if (rawLocal) {
        const parsed = JSON.parse(rawLocal);
        if (Array.isArray(parsed) && parsed.length > 0) localGroups = parsed;
      }
    } catch {}
    if (localGroups.length > 0) {
      setQgroups(localGroups);
      setSelectedGroupIds(localGroups[0]?.id ? [String(localGroups[0].id)] : []);
    } else setSelectedGroupIds([]);
    const safeMyEmail = normalizeAllowlistedAscii(myEmail, 160);
    const qgroupsUrl = new URL(`${API_BASE}/documents/qgroups`, window.location.origin);
    if (safeMyEmail) qgroupsUrl.searchParams.set('email', safeMyEmail);
    void apiClient
      .fetch(qgroupsUrl.toString())
      .then((r) => (r.ok ? r.json() : null))
      .then((list) => {
        if (cancelled || list === null) return;
        const arr = Array.isArray(list) ? list : list?.groups;
        if (!Array.isArray(arr)) return;
        setQgroups(arr);
        const validIds = new Set(arr.map((g: any) => String(g?.id ?? '')).filter(Boolean));
        setSelectedGroupIds((prev) => {
          const kept = prev.filter((id) => validIds.has(id));
          return kept.length > 0 ? kept : arr[0]?.id ? [String(arr[0].id)] : [];
        });
      })
      .catch(() => {});
    return () => { cancelled = true; };
  }, [isOpen, selectedBook, myEmail, API_BASE]);

  useEffect(() => {
    if (!isOpen) return;
    const onKeyDown = (e: KeyboardEvent) => { if (e.key === 'Escape' && !isSending) onClose(); };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [isOpen, isSending, onClose]);

  const parsedEmailState = useMemo(() => parseShareEmailInput(targetColleagueEmail), [targetColleagueEmail]);

  const filteredRecipients = useMemo(() => {
    return qgroups.filter((g) => {
      const isDm = Boolean(g.isDirect || g.type === 'direct');
      if (qgroupFilter === 'groups' && isDm) return false;
      if (qgroupFilter === 'direct' && !isDm) return false;
      if (!qgroupSearch.trim()) return true;
      const cleanLabel = getCleanChatName(g, myName, myEmail);
      const emailHint = String(resolveChatDisplayInfo(g, myEmail).partnerEmail || g.directPartnerEmail || '');
      const qNorm = removeVietnameseTones(qgroupSearch);
      return (
        removeVietnameseTones(cleanLabel).includes(qNorm) ||
        emailHint.toLowerCase().includes(qgroupSearch.trim().toLowerCase())
      );
    });
  }, [qgroups, qgroupFilter, qgroupSearch, myName, myEmail]);

  if (!isOpen || !selectedBook) return null;

  const effDoc: TextbookFile = activeShareDoc || selectedBook;
  const effVerNum = Number(effDoc.versionNumber || 1);
  const effIsPublic =
    Boolean(effDoc.isShared) && String(effDoc.sharingScope || 'private').toLowerCase() !== 'private';

  const handleVersionChange = (nextDocId: string) => {
    const picked = versionOptions.find((v) => v.id === nextDocId);
    if (!picked) return;
    setActiveShareDoc(picked);
    setAutoShareVersion(false);
    const cleanName = normalizeVietnameseLegacyFont(picked.name);
    setForumTitle(`Chia sẻ giáo trình: ${cleanName} (v${picked.versionNumber || 1})`);
    setForumContent(
      `Thân gửi Quý Thầy/Cô giáo trình "${cleanName}" (phiên bản v${picked.versionNumber || 1}, ${picked.totalPages} trang, ${picked.chaptersCount} chương) để tham khảo giảng dạy và biên soạn đề thi.`
    );
    setQgroupNote(`Chia sẻ tài liệu giáo trình: ${cleanName} (v${picked.versionNumber || 1})`);
  };

  const ensureVersionSharedIfRequested = async (): Promise<TextbookFile> => {
    if (effIsPublic || !autoShareVersion) return effDoc;
    const res = await apiClient.fetch(`${API_BASE}/documents/documents/${encodeURIComponent(effDoc.id)}/share`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ is_shared: true, sharing_scope: 'department', apply_scope: 'version' }),
    });
    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      throw new Error(errData?.detail || `Không thể bật chia sẻ phiên bản v${effVerNum} lên Thư viện.`);
    }
    const updated: TextbookFile = { ...effDoc, isShared: true, sharingScope: 'department' };
    setActiveShareDoc(updated);
    setVersionOptions((prev) => prev.map((v) => (v.id === updated.id ? updated : v)));
    return updated;
  };

  const toggleGroupSelection = (gid: string) => {
    setSelectedGroupIds((prev) =>
      prev.includes(gid) ? prev.filter((id) => id !== gid) : [...prev, gid]
    );
  };

  const allFilteredSelected =
    filteredRecipients.length > 0 &&
    filteredRecipients.every((g) => selectedGroupIds.includes(String(g.id)));

  const handleToggleAllFiltered = () => {
    const visibleIds = filteredRecipients.map((g) => String(g.id));
    if (allFilteredSelected) {
      setSelectedGroupIds((prev) => prev.filter((id) => !visibleIds.includes(id)));
    } else {
      setSelectedGroupIds((prev) => Array.from(new Set([...prev, ...visibleIds])));
    }
  };

  const handleAddForumTag = () => {
    const clean = forumTagInput.trim().replace(/^#/, '').replace(/\s+/g, '_');
    if (clean && !forumTags.includes(clean)) {
      setForumTags([...forumTags, clean]);
      setForumTagInput('');
    }
  };

  const handleChannelSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (isSending) return;

    if (shareChannel === 'email') {
      if (parsedEmailState.invalid.length > 0) {
        onShowToast?.('warning', 'Email chưa hợp lệ', `Kiểm tra lại địa chỉ: ${parsedEmailState.invalid.slice(0, 3).join(', ')}`);
        return;
      }
      if (parsedEmailState.valid.length === 0) {
        onShowToast?.('warning', 'Thiếu người nhận', 'Vui lòng nhập ít nhất 1 email giảng viên.');
        return;
      }
      if (parsedEmailState.valid.length > 15) {
        onShowToast?.('warning', 'Vượt quá giới hạn', 'Mỗi lần chỉ gửi tối đa 15 địa chỉ email.');
        return;
      }
      setIsSending(true);
      try {
        await onSubmit(e, {
          attachFile: !effIsPublic && attachFile,
          recipientEmails: parsedEmailState.valid,
          targetBook: effDoc,
        });
      } finally {
        setIsSending(false);
      }
      return;
    }

    if (shareChannel === 'qgroup') {
      if (selectedGroupIds.length === 0) {
        onShowToast?.('warning', 'Chưa chọn người nhận', 'Vui lòng chọn ít nhất 1 hội nhóm hoặc đồng nghiệp để gửi.');
        return;
      }
      setIsSending(true);
      try {
        const docToSend = await ensureVersionSharedIfRequested();
        const verTag = `v${docToSend.versionNumber || 1}`;
        const results = await Promise.allSettled(
          selectedGroupIds.map(async (gid) => {
            const cmdRes = await runCommand('qgroup.sendMessage', {
              targetId: gid,
              message: qgroupNote.trim() || `Chia sẻ giáo trình: ${docToSend.name} (${verTag})`,
              attachment: {
                type: 'textbook',
                id: docToSend.id,
                name: docToSend.name,
                size: docToSend.size,
                totalPages: docToSend.totalPages,
                authorName: docToSend.authorName || currentUser?.fullName || 'Giảng viên',
                versionNumber: docToSend.versionNumber || 1,
                lineageId: docToSend.lineageId || docToSend.id, userId: docToSend.userId || (docToSend.isOwner ? currentUser?.id : undefined),
                versionNote: docToSend.versionNote || undefined,
                fileUrl: `${API_BASE}/documents/documents/${encodeURIComponent(docToSend.id)}/download?inline=true`,
              },
              senderEmail: currentUser?.email || 'lecturer@quizgen.ai',
              senderName: currentUser?.fullName || 'Giảng viên',
              senderTitle: currentUser?.department || currentUser?.academicTitle || 'Giảng viên',
              visualSteps: [],
              skipVisual: true,
              skipNavigate: true,
              silentSync: true,
            });
            if (!cmdRes.ok) throw new Error(cmdRes.error || `Lỗi gửi tới ${gid}`);
            return gid;
          })
        );
        const successCount = results.filter((r) => r.status === 'fulfilled').length;
        if (successCount === 0) {
          throw new Error('Không gửi được tin nhắn tới nhóm hoặc đồng nghiệp nào.');
        }
        if (selectedGroupIds.length === 1) {
          const targetGroup = qgroups.find((g) => String(g.id) === selectedGroupIds[0]);
          const targetName = targetGroup ? getCleanChatName(targetGroup, myName, myEmail) : 'nhóm Q-Group';
          onShowToast?.('success', 'Đã gửi thành công', `Giáo trình "${docToSend.name}" (${verTag}) đã được gửi tới "${targetName}".`);
        } else {
          onShowToast?.(
            successCount === selectedGroupIds.length ? 'success' : 'warning',
            'Đã gửi giáo trình đa kênh',
            `Đã gửi giáo trình "${docToSend.name}" (${verTag}) tới ${successCount}/${selectedGroupIds.length} hội nhóm & đồng nghiệp.`
          );
        }
        onClose();
      } catch (err: any) {
        onShowToast?.('error', 'Lỗi chia sẻ Q-Group', err?.message || 'Vui lòng thử lại.');
      } finally {
        setIsSending(false);
      }
      return;
    }

    if (shareChannel === 'forum') {
      if (!forumContent.trim()) {
        onShowToast?.('warning', 'Thiếu nội dung', 'Vui lòng nhập nội dung giới thiệu trước khi đăng bài.');
        return;
      }
      setIsSending(true);
      try {
        const docToSend = await ensureVersionSharedIfRequested();
        const verTag = `v${docToSend.versionNumber || 1}`;
        const postTitle = forumTitle.trim() || `Chia sẻ giáo trình: ${docToSend.name} (${verTag})`;
        const cmdRes = await runCommand('forum.managePost', {
          action: 'create',
          id: `post-tb-${Date.now()}`,
          title: postTitle,
          preserveTitle: true,
          authorEmail: currentUser?.email || '',
          authorName: currentUser?.fullName || 'Giảng viên UTH',
          authorAvatarUrl: currentUser?.avatarUrl || '',
          authorTitle: currentUser?.academicTitle || 'TS.',
          authorRole: currentUser?.role || 'Giảng viên',
          department: currentUser?.department || 'Khoa Công nghệ Thông tin',
          createdAt: new Date().toISOString(),
          category: forumCategory,
          tags: forumTags.length > 0 ? forumTags : ['Giáo trình'],
          content: forumContent.trim(),
          attachmentFileName: docToSend.name,
          attachmentFileSize: docToSend.size,
          attachmentUrl: `${API_BASE}/documents/documents/${encodeURIComponent(docToSend.id)}/download`,
          documentId: docToSend.id, ownerUserId: docToSend.userId || (docToSend.isOwner ? currentUser?.id : undefined),
          lineageId: docToSend.lineageId || docToSend.id,
          versionNumber: docToSend.versionNumber || 1,
          skipVisual: true,
          skipNavigate: true,
          silentSync: true,
        });
        if (!cmdRes.ok) throw new Error(cmdRes.error || 'Không thể đăng bài lên Diễn đàn.');
        onShowToast?.('success', 'Đã đăng lên Diễn đàn', `Bài viết "${postTitle}" kèm giáo trình đã được đăng tải.`);
        onClose();
      } catch (err: any) {
        onShowToast?.('error', 'Lỗi đăng Diễn đàn', err?.message || 'Vui lòng thử lại.');
      } finally {
        setIsSending(false);
      }
    }
  };

  return (
    <div
      data-testid="textbook-share-email-modal"
      data-doc-id={selectedBook.id}
      className="fixed inset-0 z-[65] bg-slate-900/50 backdrop-blur-sm flex items-center justify-center p-4"
      onClick={() => { if (!isSending) onClose(); }}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="bg-white w-full max-w-xl rounded-3xl shadow-2xl border border-slate-200 overflow-hidden flex flex-col max-h-[90vh]"
      >
        <div className="px-6 py-4 border-b border-slate-100 flex items-center justify-between bg-slate-50/70 shrink-0">
          <div className="flex items-center gap-2">
            <Send className="w-5 h-5 text-[#008689]" />
            <h3 className="font-extrabold text-slate-900 text-sm">Chia Sẻ Giáo Trình Đa Kênh</h3>
          </div>
          <button data-testid="textbook-share-email-close-btn" type="button" disabled={isSending} onClick={() => { if (!isSending) onClose(); }} className="p-1 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 cursor-pointer disabled:opacity-50">
            <X className="w-4 h-4" />
          </button>
        </div>

        <form onSubmit={handleChannelSubmit} className="p-6 space-y-4 overflow-y-auto flex-1 text-xs">
          {/* Selected Textbook Banner + Version Picker */}
          <div className="p-3 bg-teal-50/60 rounded-2xl border border-teal-100 flex items-center gap-2.5">
            <FileText className="w-4 h-4 text-[#008689] shrink-0" />
            <div className="truncate flex-1">
              <div className="flex items-center gap-1.5 min-w-0">
                <strong className="text-slate-900 truncate">{normalizeVietnameseLegacyFont(effDoc.name)}</strong>
                <span className="shrink-0 px-1.5 py-0.5 rounded bg-white border border-teal-200 text-[10px] font-bold text-[#008689] font-mono">
                  v{effVerNum}
                </span>
              </div>
              <span className="text-[10px] text-slate-500 font-mono">
                {effDoc.size} • {effDoc.totalPages} trang • {effIsPublic ? 'Thư viện dùng chung' : 'Riêng tư'}
              </span>
            </div>
            {versionOptions.length >= 2 && (
              <select
                data-testid="share-email-version-select"
                value={effDoc.id}
                onChange={(e) => handleVersionChange(e.target.value)}
                aria-label="Chọn phiên bản giáo trình để chia sẻ"
                className="shrink-0 px-2 py-1 rounded-lg bg-white border border-teal-200 text-[11px] font-bold text-slate-800 focus:outline-none focus:ring-2 focus:ring-[#008689] cursor-pointer"
              >
                {versionOptions.map((v) => (
                  <option key={v.id} value={v.id}>
                    v{v.versionNumber || 1} ({v.isShared ? 'Thư viện' : 'Riêng tư'})
                  </option>
                ))}
              </select>
            )}
          </div>

          {!effIsPublic && (shareChannel === 'qgroup' || shareChannel === 'forum') && (
            <div className="p-2.5 rounded-xl bg-amber-50 border border-amber-200 text-[11px] text-amber-900 space-y-1.5">
              <p>
                Phiên bản <strong>v{effVerNum}</strong> đang ở chế độ <strong>Riêng tư</strong> — đồng nghiệp sẽ không tải được tệp nếu chưa chia sẻ.
              </p>
              <label className="inline-flex items-center gap-2 font-semibold cursor-pointer">
                <input
                  type="checkbox"
                  data-testid="share-email-auto-share-checkbox"
                  checked={autoShareVersion}
                  onChange={(e) => setAutoShareVersion(e.target.checked)}
                  className="rounded border-amber-400 text-[#008689] focus:ring-[#008689]"
                />
                <span>Tự động bật chia sẻ bản v{effVerNum} lên Thư viện khi gửi</span>
              </label>
            </div>
          )}

          {/* Channel Switcher */}
          <div className="grid grid-cols-3 gap-1.5 bg-slate-100 p-1 rounded-xl border border-slate-200">
            <button
              data-testid="textbook-share-tab-email-btn"
              type="button"
              onClick={() => setShareChannel('email')}
              className={`py-2 px-2 rounded-lg font-bold flex items-center justify-center gap-1.5 transition-all cursor-pointer ${
                shareChannel === 'email' ? 'bg-white text-[#008689] shadow-sm' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <Mail className="w-3.5 h-3.5" />
              <span>Email SMTP</span>
            </button>
            <button
              data-testid="textbook-share-tab-qgroup-btn"
              type="button"
              onClick={() => setShareChannel('qgroup')}
              className={`py-2 px-2 rounded-lg font-bold flex items-center justify-center gap-1.5 transition-all cursor-pointer ${
                shareChannel === 'qgroup' ? 'bg-white text-[#008689] shadow-sm' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <Users className="w-3.5 h-3.5" />
              <span>Q-Group / Bạn bè</span>
            </button>
            <button
              data-testid="textbook-share-tab-forum-btn"
              type="button"
              onClick={() => setShareChannel('forum')}
              className={`py-2 px-2 rounded-lg font-bold flex items-center justify-center gap-1.5 transition-all cursor-pointer ${
                shareChannel === 'forum' ? 'bg-white text-[#008689] shadow-sm' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <MessageSquare className="w-3.5 h-3.5" />
              <span>Diễn đàn</span>
            </button>
          </div>

          {/* Kênh 1: Email SMTP (Hỗ trợ nhiều email đồng nghiệp cùng lúc) */}
          {shareChannel === 'email' && (
            <div className="space-y-3">
              <div>
                <div className="flex items-center justify-between mb-1">
                  <label className="block font-bold text-slate-700">Email giảng viên đồng nghiệp * (hỗ trợ nhiều email)</label>
                  {parsedEmailState.valid.length > 0 && (
                    <span className="text-[11px] font-bold text-[#008689]">
                      {parsedEmailState.valid.length}/15 hợp lệ
                    </span>
                  )}
                </div>
                <textarea
                  data-testid="textbook-share-email-input"
                  rows={2}
                  required
                  value={targetColleagueEmail}
                  onChange={(e) => setTargetColleagueEmail(e.target.value)}
                  placeholder="Nhập 1 hoặc nhiều email cách nhau bởi dấu phẩy, chấm phẩy hoặc xuống dòng (vd: a@ut.edu.vn, b@gmail.com)..."
                  className="w-full p-2.5 bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:bg-white focus:border-[#008689] resize-y"
                />
                {parsedEmailState.valid.length > 1 && (
                  <div className="flex flex-wrap gap-1.5 mt-1.5">
                    {parsedEmailState.valid.map((addr) => (
                      <span
                        key={addr}
                        className="px-2 py-0.5 rounded-full bg-teal-50 text-[#008689] border border-teal-200 text-[10px] font-semibold"
                      >
                        {addr}
                      </span>
                    ))}
                  </div>
                )}
                {parsedEmailState.invalid.length > 0 && (
                  <p className="mt-1 text-[11px] text-rose-600 font-medium">
                    Email chưa đúng định dạng: {parsedEmailState.invalid.join(', ')}
                  </p>
                )}
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1">Lời nhắn gửi kèm (Tùy chọn)</label>
                <textarea
                  data-testid="textbook-share-email-message-input"
                  value={shareEmailMessage}
                  onChange={(e) => setShareEmailMessage(e.target.value)}
                  placeholder="Gửi Thầy/Cô giáo trình để tham khảo sinh đề thi giữa kỳ..."
                  rows={3}
                  className="w-full p-2.5 bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:bg-white focus:border-[#008689] resize-y"
                />
              </div>

              {effIsPublic ? (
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
            </div>
          )}

          {/* Kênh 2: Q-Group / Bạn bè (System Card Picker + Search) */}
          {shareChannel === 'qgroup' && (
            <div className="space-y-2.5">
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <label className="font-bold text-slate-700">
                  Chọn nhiều Hội nhóm hoặc Bạn bè nhận giáo trình:
                  {selectedGroupIds.length > 0 && (
                    <span className="ml-1.5 text-[#008689]">(Đã chọn {selectedGroupIds.length})</span>
                  )}
                </label>
                <div className="flex items-center gap-2">
                  <span className="text-[11px] text-slate-400 font-mono">{filteredRecipients.length} cuộc trò chuyện</span>
                  {filteredRecipients.length > 0 && (
                    <button
                      data-testid="textbook-share-qgroup-toggle-all-btn"
                      type="button"
                      onClick={handleToggleAllFiltered}
                      className="text-[11px] font-bold text-[#008689] hover:underline cursor-pointer"
                    >
                      {allFilteredSelected ? 'Bỏ chọn hết' : 'Chọn tất cả đang lọc'}
                    </button>
                  )}
                </div>
              </div>

              {/* Filter tabs + Search */}
              <div className="flex flex-col sm:flex-row gap-2">
                <div className="flex bg-slate-100 p-0.5 rounded-xl border border-slate-200 text-[11px] font-bold shrink-0">
                  {[
                    { id: 'all' as const, label: 'Tất cả', testId: 'textbook-share-qgroup-filter-all-btn' },
                    { id: 'groups' as const, label: 'Hội nhóm', testId: 'textbook-share-qgroup-filter-groups-btn' },
                    { id: 'direct' as const, label: 'Bạn bè', testId: 'textbook-share-qgroup-filter-direct-btn' },
                  ].map((f) => (
                    <button
                      key={f.id}
                      data-testid={f.testId}
                      type="button"
                      onClick={() => setQgroupFilter(f.id)}
                      className={`px-2.5 py-1 rounded-lg transition-all cursor-pointer ${
                        qgroupFilter === f.id ? 'bg-white text-[#008689] shadow-sm' : 'text-slate-600 hover:text-slate-900'
                      }`}
                    >
                      {f.label}
                    </button>
                  ))}
                </div>

                <div className="relative flex-1">
                  <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    data-testid="textbook-share-qgroup-search-input"
                    type="text"
                    value={qgroupSearch}
                    onChange={(e) => setQgroupSearch(e.target.value)}
                    placeholder="Tìm tên đồng nghiệp, email hoặc tên nhóm..."
                    className="w-full pl-8 pr-3 py-1.5 bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:bg-white focus:border-[#008689] text-xs"
                  />
                </div>
              </div>

              {/* Custom Scrollable System List */}
              <div className="max-h-48 overflow-y-auto space-y-1.5 border border-slate-200 rounded-2xl p-2 bg-slate-50/50">
                {filteredRecipients.length === 0 ? (
                  <p className="text-center text-slate-400 py-4 text-[11px]">
                    Không tìm thấy nhóm hoặc đồng nghiệp phù hợp.
                  </p>
                ) : (
                  filteredRecipients.map((g) => {
                    const gid = String(g.id);
                    const isSel = selectedGroupIds.includes(gid);
                    const isDm = Boolean(g.isDirect || g.type === 'direct');
                    const chatInfo = resolveChatDisplayInfo(g, myEmail);
                    const cleanLabel = isDm
                      ? chatInfo.displayName || getCleanChatName(g, myName, myEmail)
                      : getCleanChatName(g, myName, myEmail);
                    const partnerEmail = (chatInfo.partnerEmail || g.directPartnerEmail || '').toLowerCase();

                    return (
                      <div
                        key={g.id}
                        data-testid="textbook-share-qgroup-recipient-item"
                        data-group-id={g.id}
                        data-partner-email={partnerEmail}
                        onClick={() => toggleGroupSelection(gid)}
                        className={`p-2.5 rounded-xl cursor-pointer flex items-center justify-between transition-all border ${
                          isSel
                            ? 'bg-teal-50/90 text-slate-900 border-[#008689] shadow-sm'
                            : 'bg-white border-slate-200/80 hover:border-teal-300 hover:bg-teal-50/40 text-slate-700'
                        }`}
                      >
                        <div className="flex items-center gap-2.5 min-w-0">
                          <span
                            className={`w-4 h-4 rounded-md border flex items-center justify-center shrink-0 transition-colors ${
                              isSel ? 'bg-[#008689] border-[#008689] text-white' : 'border-slate-300 bg-white'
                            }`}
                          >
                            {isSel && <Check className="w-3 h-3" />}
                          </span>
                          {isDm ? (
                            <UserAvatar
                              avatarUrl={chatInfo.avatarUrl}
                              name={cleanLabel}
                              email={partnerEmail}
                              size="sm"
                              rounded="rounded-lg"
                              className="w-7 h-7 text-[10px] shrink-0"
                            />
                          ) : (
                            <div
                              className={`w-7 h-7 rounded-lg font-bold text-[11px] flex items-center justify-center shrink-0 ${
                                isSel
                                  ? 'bg-[#008689] text-white'
                                  : 'bg-teal-100 text-[#008689]'
                              }`}
                            >
                              #
                            </div>
                          )}
                          <div className="min-w-0">
                            <span className="font-bold truncate block text-xs">{cleanLabel}</span>
                            <span className={`text-[10px] ${isSel ? 'text-[#008689]' : 'text-slate-400'}`}>
                              {isDm
                                ? `Tin nhắn riêng 1-1${partnerEmail ? ` • ${partnerEmail}` : ''}`
                                : `${g.memberCount || (Array.isArray(g.members) ? g.members.length : 2)} thành viên${g.department ? ` • ${g.department}` : ''}`}
                            </span>
                          </div>
                        </div>
                      </div>
                    );
                  })
                )}
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1">Lời nhắn gửi kèm</label>
                <textarea
                  data-testid="textbook-share-qgroup-message-input"
                  value={qgroupNote}
                  onChange={(e) => setQgroupNote(e.target.value)}
                  rows={2}
                  placeholder="Ghi chú kèm tài liệu gửi vào nhóm..."
                  className="w-full p-2.5 bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:bg-white focus:border-[#008689] resize-none"
                />
              </div>
            </div>
          )}

          {/* Kênh 3: Đăng lên Diễn đàn Học thuật (Rich Composer) */}
          {shareChannel === 'forum' && (
            <div className="space-y-3">
              <div>
                <label className="block font-bold text-slate-700 mb-1">Chuyên mục bài đăng:</label>
                <div className="grid grid-cols-3 gap-1.5">
                  {[
                    { id: 'textbook' as const, label: 'Học liệu / Giáo trình', icon: BookOpen },
                    { id: 'exam' as const, label: 'Đề thi & Ma trận', icon: FileText },
                    { id: 'qa' as const, label: 'Thảo luận & Hỏi đáp', icon: HelpCircle },
                  ].map((cat) => {
                    const IconC = cat.icon;
                    return (
                      <button
                        key={cat.id}
                        data-testid={`textbook-share-forum-cat-${cat.id}-btn`}
                        type="button"
                        onClick={() => setForumCategory(cat.id)}
                        className={`px-2.5 py-2 rounded-xl border text-[11px] font-bold flex items-center justify-center gap-1.5 transition-all cursor-pointer ${
                          forumCategory === cat.id
                            ? 'bg-teal-50 text-[#008689] border-[#008689] shadow-sm'
                            : 'bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100'
                        }`}
                      >
                        <IconC className="w-3.5 h-3.5 shrink-0" />
                        <span className="truncate">{cat.label}</span>
                      </button>
                    );
                  })}
                </div>
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1">Tiêu đề bài đăng Diễn đàn *</label>
                <input
                  data-testid="textbook-share-forum-title-input"
                  type="text"
                  required
                  value={forumTitle}
                  onChange={(e) => setForumTitle(e.target.value)}
                  placeholder="Nhập tiêu đề bài chia sẻ giáo trình..."
                  className="w-full p-2.5 bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:bg-white focus:border-[#008689] font-semibold"
                />
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1">Nội dung giới thiệu &amp; mô tả chi tiết *</label>
                <textarea
                  data-testid="textbook-share-forum-content-input"
                  required
                  value={forumContent}
                  onChange={(e) => setForumContent(e.target.value)}
                  rows={5}
                  placeholder="Giới thiệu phạm vi chương mục, đối tượng môn học, lưu ý khi sử dụng giáo trình để sinh đề..."
                  className="w-full p-3 bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:bg-white focus:border-[#008689] resize-y leading-relaxed"
                />
              </div>

              <div className="space-y-1.5">
                <label className="block font-bold text-slate-700">Thẻ gắn kèm (Tags):</label>
                <div className="flex flex-wrap items-center gap-1.5">
                  {forumTags.map((tg) => (
                    <span
                      key={tg}
                      className="inline-flex items-center gap-1 px-2 py-0.5 rounded-lg bg-teal-50 text-[#008689] border border-teal-200 text-[11px] font-semibold"
                    >
                      <Tag className="w-2.5 h-2.5" />
                      <span>#{tg}</span>
                      <button
                        type="button"
                        data-testid={`textbook-share-forum-tag-remove-${tg}-btn`}
                        onClick={() => setForumTags(forumTags.filter((t) => t !== tg))}
                        className="hover:text-rose-600 cursor-pointer"
                      >
                        <X className="w-3 h-3" />
                      </button>
                    </span>
                  ))}
                  <div className="flex items-center gap-1">
                    <input
                      data-testid="textbook-share-forum-tag-input"
                      type="text"
                      value={forumTagInput}
                      onChange={(e) => setForumTagInput(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter') {
                          e.preventDefault();
                          handleAddForumTag();
                        }
                      }}
                      placeholder="Thêm tag..."
                      className="w-28 px-2 py-1 rounded-lg border border-slate-200 bg-slate-50 text-[11px] focus:outline-none focus:border-[#008689]"
                    />
                    <button
                      data-testid="textbook-share-forum-tag-add-btn"
                      type="button"
                      onClick={handleAddForumTag}
                      className="p-1 rounded-lg bg-slate-100 hover:bg-teal-50 text-slate-600 hover:text-[#008689] border border-slate-200 cursor-pointer"
                      title="Thêm thẻ"
                    >
                      <Plus className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              </div>
            </div>
          )}

          <div className="pt-3 border-t border-slate-100 flex justify-end gap-2">
            <button
              data-testid="textbook-share-email-cancel-btn"
              type="button"
              disabled={isSending}
              onClick={() => { if (!isSending) onClose(); }}
              className="px-4 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 font-bold text-slate-600 cursor-pointer disabled:opacity-50"
            >
              Hủy
            </button>
            <button
              data-testid="textbook-share-email-submit-btn"
              type="submit"
              disabled={
                isSending ||
                (shareChannel === 'qgroup' && selectedGroupIds.length === 0) ||
                (shareChannel === 'email' && (parsedEmailState.valid.length === 0 || parsedEmailState.invalid.length > 0))
              }
              className="px-4 py-2 rounded-xl bg-[#008689] hover:bg-[#006f72] text-white font-bold shadow-sm flex items-center gap-1.5 disabled:opacity-60 cursor-pointer"
            >
              {isSending ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />}
              <span>
                {shareChannel === 'email'
                  ? parsedEmailState.valid.length > 1
                    ? `Gửi Email (${parsedEmailState.valid.length})`
                    : 'Gửi Email Ngay'
                  : shareChannel === 'qgroup'
                  ? selectedGroupIds.length > 1
                    ? `Gửi tới ${selectedGroupIds.length} nơi`
                    : 'Gửi tới người nhận'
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
