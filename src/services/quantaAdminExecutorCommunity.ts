import apiClient, { API_BASE } from './apiClient';
import { QuantaDOMOperator } from './quantaDOMOperator';
import { quantaUIDispatcher } from './quantaUIDispatcher';
import { normalizeAllowlistedAscii } from '../utils/safeStorageValue';
import { delay, switchAdminTabAndWait } from './quantaAdminExecutorHelpers';

export async function runCommunityModerationAction(ctx: {
  actionType: string;
  p: any;
  vh: any;
  admin: { id: string; email: string; fullName: string };
  notify?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
  finishOk: (msg?: string) => boolean;
  finishFail: () => boolean;
}): Promise<boolean> {
  const { actionType, p, vh, admin, notify, finishOk, finishFail } = ctx;
  const isQGroup = ['create_qgroup', 'moderate_qgroup', 'qgroup_member', 'qgroup_message'].includes(actionType);
  const isForum = ['create_forum_post', 'moderate_forum', 'forum_comment'].includes(actionType);
  if (isForum) {
    await switchAdminTabAndWait('forum');
    const forumSubBtn = document.querySelector<HTMLElement>('[data-testid="admin-community-tab-forum-btn"]');
    if (forumSubBtn) await QuantaDOMOperator.click(forumSubBtn);
  } else if (isQGroup) {
    await switchAdminTabAndWait('qgroup');
    const qgSubBtn = document.querySelector<HTMLElement>('[data-testid="admin-community-tab-qgroup-btn"]');
    if (qgSubBtn) await QuantaDOMOperator.click(qgSubBtn);
  }

  const rawSubAct = String(
    p.action ||
      (actionType === 'create_qgroup' || actionType === 'create_forum_post'
        ? 'create'
        : actionType === 'qgroup_member'
        ? 'add_member'
        : actionType === 'qgroup_message'
        ? 'send_message'
        : actionType === 'forum_comment'
        ? 'comment'
        : 'hide')
  )
    .trim()
    .toLowerCase();
  const forumSubActAliases: Record<string, string> = {
    pin_post: 'pin',
    ghim: 'pin',
    unpin_post: 'unpin',
    'bỏ ghim': 'unpin',
    'bo ghim': 'unpin',
    hide_post: 'hide',
    ẩn: 'hide',
    an: 'hide',
    unhide_post: 'unhide',
    hiện: 'unhide',
    hien: 'unhide',
    lock: 'lock_comments',
    unlock: 'unlock_comments',
    delete_post: 'delete',
    remove: 'delete',
    xóa: 'delete',
    xoa: 'delete',
    edit_post: 'update',
    update_post: 'update',
  };
  const subAct = isForum ? forumSubActAliases[rawSubAct] || rawSubAct : rawSubAct;

  let targetGroupId = String(p.groupId || p.groupIdOrName || p.name || vh.targetName || '').trim();
  let targetPostId = String(p.postId || p.postIdOrTitle || vh.targetName || '').trim();

  if (!p.alreadyExecuted) {
    if (isQGroup) {
      let res: Response;
      if (subAct === 'create' || subAct === 'create_group') {
        res = await apiClient.fetch(`${API_BASE}/admin/community/qgroups`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            name: String(p.name || p.groupName || vh.targetName || 'Nhóm Q-Group mới'),
            department: String(p.department || 'Ban Quản Trị Hệ Thống'),
            description: String(p.description || ''),
            joinPolicy: String(p.joinPolicy || 'open'),
            members: Array.isArray(p.members) ? p.members : [],
            ownerEmail: p.ownerEmail || admin.email,
            actor_email: admin.email,
          }),
        });
      } else if (subAct === 'update' || subAct === 'edit') {
        res = await apiClient.fetch(`${API_BASE}/admin/community/qgroups/${encodeURIComponent(targetGroupId)}`, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ ...p, actor_email: admin.email }),
        });
      } else if (['add_member', 'remove_member', 'make_admin', 'remove_admin', 'transfer_owner', 'approve_request', 'reject_request'].includes(subAct)) {
        const memberAct = subAct === 'add_member' ? 'add' : subAct === 'remove_member' ? 'remove' : subAct;
        res = await apiClient.fetch(`${API_BASE}/admin/community/qgroups/${encodeURIComponent(targetGroupId)}/members`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ action: memberAct, email: String(p.email || ''), actor_email: admin.email }),
        });
      } else if (subAct === 'send_message' || subAct === 'post_message') {
        res = await apiClient.fetch(`${API_BASE}/admin/community/qgroups/${encodeURIComponent(targetGroupId)}/messages`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ content: String(p.content || ''), isPinned: Boolean(p.isPinned), actor_email: admin.email }),
        });
      } else if (['pin_message', 'unpin_message', 'delete_message'].includes(subAct)) {
        res = await apiClient.fetch(
          `${API_BASE}/admin/community/qgroups/${encodeURIComponent(targetGroupId)}/messages/${encodeURIComponent(String(p.messageId || ''))}/action`,
          {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ action: subAct.replace('_message', ''), actor_email: admin.email }),
          }
        );
      } else {
        res = await apiClient.fetch(`${API_BASE}/admin/community/qgroups/${encodeURIComponent(targetGroupId)}/action`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ action: subAct, reason: String(p.reason || ''), actor_email: admin.email }),
        });
      }
      if (!res.ok) {
        const errJson = await res.json().catch(() => ({}));
        notify?.('error', 'Lỗi thao tác Q-Group', String(errJson?.detail || `HTTP ${res.status}`));
        return finishFail();
      }
      const okJson = await res.json().catch(() => ({}));
      if (okJson?.group?.id) targetGroupId = okJson.group.id;
    } else if (isForum) {
      let res: Response;
      if (subAct === 'create' || subAct === 'create_post') {
        res = await apiClient.fetch(`${API_BASE}/admin/community/forum/posts`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            content: String(p.content || ''),
            tag: String(p.tag || 'Thông báo Quản trị'),
            isPinned: p.isPinned ?? true,
            isAnnouncement: p.isAnnouncement ?? true,
            actor_email: admin.email,
          }),
        });
      } else if (subAct === 'update' || subAct === 'edit') {
        res = await apiClient.fetch(`${API_BASE}/admin/community/forum/posts/${encodeURIComponent(targetPostId)}`, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ content: p.content, tag: p.tag, privacy: p.privacy, actor_email: admin.email }),
        });
      } else if (subAct === 'comment' || subAct === 'add_comment') {
        res = await apiClient.fetch(`${API_BASE}/admin/community/forum/posts/${encodeURIComponent(targetPostId)}/comments`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ content: String(p.content || ''), actor_email: admin.email }),
        });
      } else if (subAct === 'delete_comment') {
        const safePostId = normalizeAllowlistedAscii(targetPostId, 128);
        const safeCommentId = normalizeAllowlistedAscii(String(p.commentId || ''), 128);
        const safeActor = normalizeAllowlistedAscii(admin.email, 256);
        const delUrl = new URL(
          `${API_BASE}/admin/community/forum/posts/${encodeURIComponent(safePostId)}/comments/${encodeURIComponent(safeCommentId)}`,
          window.location.origin
        );
        delUrl.searchParams.set('actor_email', safeActor);
        res = await apiClient.fetch(delUrl.toString(), { method: 'DELETE' });
      } else {
        res = await apiClient.fetch(`${API_BASE}/admin/community/forum/posts/${encodeURIComponent(targetPostId)}/action`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ action: subAct, reason: String(p.reason || ''), actor_email: admin.email }),
        });
      }
      if (!res.ok) {
        const errJson = await res.json().catch(() => ({}));
        notify?.('error', 'Lỗi thao tác Diễn đàn', String(errJson?.detail || `HTTP ${res.status}`));
        return finishFail();
      }
      const okJson = await res.json().catch(() => ({}));
      if (okJson?.post?.id) targetPostId = okJson.post.id;
    } else {
      const docId = encodeURIComponent(String(p.docIdOrName || vh.targetName || ''));
      const res = await apiClient.fetch(`${API_BASE}/admin/moderation/documents/${docId}/action`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action: subAct, reason: String(p.reason || ''), actor_email: admin.email }),
      });
      if (!res.ok) return finishFail();
    }
  }

  await quantaUIDispatcher.dispatch({ type: 'ADMIN_RELOAD_DATA', payload: {} });
  await delay(250);

  if (QuantaDOMOperator.isVisualMode() && subAct !== 'delete') {
    const cardSel = isQGroup && targetGroupId
      ? `[data-group-id="${targetGroupId}"]`
      : isForum && targetPostId
      ? `[data-post-id="${targetPostId}"]`
      : '';
    if (cardSel) {
      const cardEl = await QuantaDOMOperator.waitForElement(cardSel, { timeoutMs: 2200, preferModal: false });
      if (cardEl) await QuantaDOMOperator.click(cardEl);
    }
  }

  return finishOk(vh.intentSummary || `Đã cập nhật ${isForum ? 'Diễn đàn' : isQGroup ? 'Q-Group' : 'Giáo trình'}`);
}
