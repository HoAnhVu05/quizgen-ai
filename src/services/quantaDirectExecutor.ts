/**
 * Quanta Direct Executor - Thực thi Ngầm Tốc Hành (Khi TẮT nút Cánh tay Robot)
 *
 * Nguyên lý:
 * - Không chuyển trang, không mở menu 3 chấm, không đụng DOM modal.
 * - Gọi thẳng API nội bộ của QuizGen AI và đồng bộ ngay state/localStorage,
 *   cập nhật Live Card hoàn thành 100% trong tích tắc!
 */

import apiClient, { API_BASE } from './apiClient';
import { QuantaDOMOperator } from './quantaDOMOperator';
import { WorkflowLiveStep } from './quantaWorkflowRegistry';

export type DirectStepCallback = (steps: WorkflowLiveStep[]) => void;

function getCurrentUserFromStorage(): { email: string; fullName: string; academicTitle: string; avatarUrl: string; department: string } {
  try {
    const raw = sessionStorage.getItem('quizgen_user') || localStorage.getItem('quizgen_user');
    if (raw) {
      const u = JSON.parse(raw);
      return {
        email: String(u.email || '').trim().toLowerCase(),
        fullName: u.fullName || 'Giảng viên',
        academicTitle: u.academicTitle || 'TS.',
        avatarUrl: u.avatarUrl || '',
        department: u.department || 'Khoa Công nghệ Thông tin',
      };
    }
  } catch {}
  return { email: '', fullName: 'Giảng viên', academicTitle: 'TS.', avatarUrl: '', department: 'Khoa Công nghệ Thông tin' };
}

async function resolveQGroupTarget(targetId?: string, targetName?: string, targetEmail?: string): Promise<any | null> {
  const user = getCurrentUserFromStorage();
  let groups: any[] = [];
  try {
    const res = await apiClient.fetch(
      user.email ? `${API_BASE}/documents/qgroups?email=${encodeURIComponent(user.email)}` : `${API_BASE}/documents/qgroups`,
      { headers: { 'X-Quanta-Silent': '1' } }
    );
    if (res.ok) {
      const data = await res.json();
      if (Array.isArray(data)) groups = data;
    }
  } catch {}

  if (groups.length === 0) {
    try {
      const cached = localStorage.getItem('quizgen_qgroups');
      if (cached) groups = JSON.parse(cached) || [];
    } catch {}
  }

  if (targetId) {
    const found = groups.find((g) => g.id === targetId || g.code === targetId);
    if (found) return found;
  }
  if (targetEmail) {
    const cleanEm = targetEmail.trim().toLowerCase();
    const found = groups.find(
      (g) =>
        (g.isDirect || g.type === 'direct') &&
        ((g.directPartnerEmail || '').toLowerCase() === cleanEm ||
          (g.ownerEmail || '').toLowerCase() === cleanEm ||
          (g.members || []).some((m: string) => m.toLowerCase() === cleanEm))
    );
    if (found) return found;
  }
  if (targetName) {
    let best: any = null;
    let bestScore = -1;
    for (const g of groups) {
      const label = g.directPartnerName || g.name || '';
      const m = QuantaDOMOperator.matchTokenSet(targetName, label);
      if (m.matched && m.score > bestScore) {
        bestScore = m.score;
        best = g;
      }
    }
    if (best) return best;
  }
  return null;
}

async function resolveForumPostTarget(postId?: string, postTitle?: string): Promise<any | null> {
  let posts: any[] = [];
  try {
    const res = await apiClient.fetch(`${API_BASE}/documents/forum/posts`);
    if (res.ok) {
      const data = await res.json();
      if (Array.isArray(data)) posts = data;
    }
  } catch {}

  if (posts.length === 0) {
    try {
      const cached = localStorage.getItem('quizgen_academic_forum_posts_v3');
      if (cached) posts = JSON.parse(cached) || [];
    } catch {}
  }

  if (posts.length === 0) return null;
  posts.sort((a, b) => new Date(b.createdAt || b.timestamp || 0).getTime() - new Date(a.createdAt || a.timestamp || 0).getTime());

  if (postId) {
    const byId = posts.find((p) => p.id === postId);
    if (byId) return byId;
  }
  if (postTitle) {
    const q = postTitle.trim();
    const match = posts.find(
      (p) =>
        (p.title || '').toLowerCase().includes(q.toLowerCase()) ||
        QuantaDOMOperator.matchTokenSet(q, p.title || '').matched
    );
    if (match) return match;
  }
  return posts[0];
}

export class QuantaDirectExecutor {
  public static async unfriend(
    params: { targetId?: string; targetName?: string; targetEmail?: string },
    onUpdate?: DirectStepCallback
  ): Promise<boolean> {
    const user = getCurrentUserFromStorage();
    const labelName = params.targetName || params.targetEmail || 'bạn bè';
    const steps: WorkflowLiveStep[] = [
      { id: '1', label: `Xác định kết nối với "${labelName}"`, status: 'running' },
      { id: '2', label: 'Gửi lệnh hủy kết bạn trực tiếp tới hệ thống', status: 'pending' },
    ];
    onUpdate?.([...steps]);

    let targetEmail = (params.targetEmail || '').trim().toLowerCase();
    if (!targetEmail) {
      const grp = await resolveQGroupTarget(params.targetId, params.targetName, params.targetEmail);
      if (grp) {
        const cleanOwner = (grp.ownerEmail || '').toLowerCase();
        const cleanPartner = (grp.directPartnerEmail || '').toLowerCase();
        targetEmail = cleanPartner && cleanPartner !== user.email ? cleanPartner : cleanOwner;
      }
    }

    if (!user.email || !targetEmail) {
      steps[0].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }

    steps[0].status = 'done';
    steps[1].status = 'running';
    onUpdate?.([...steps]);

    try {
      const res = await apiClient.fetch(`${API_BASE}/documents/friends/unfriend`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ myEmail: user.email, targetEmail }),
      });
      if (!res.ok) {
        steps[1].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
      steps[1].status = 'done';
      onUpdate?.([...steps]);
      if (typeof window !== 'undefined') {
        window.dispatchEvent(new CustomEvent('quanta:qgroup-sync', { detail: { action: 'unfriend', targetEmail } }));
      }
      return true;
    } catch {
      steps[1].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
  }

  public static async postForum(
    params: { title: string; content: string; category?: string },
    onUpdate?: DirectStepCallback
  ): Promise<boolean> {
    const user = getCurrentUserFromStorage();
    const steps: WorkflowLiveStep[] = [
      { id: '1', label: `Đăng trực tiếp bài "${params.title.slice(0, 32)}..." lên Diễn đàn`, status: 'running' },
    ];
    onUpdate?.([...steps]);

    const newPost = {
      id: `post-${Date.now()}`,
      authorEmail: user.email,
      authorName: user.fullName,
      authorTitle: user.academicTitle,
      authorAvatarUrl: user.avatarUrl,
      department: user.department,
      category: params.category || 'qa',
      tags: ['Thảo luận'],
      title: params.title,
      content: params.content,
      createdAt: new Date().toISOString(),
      likes: 0,
      likedBy: [],
      comments: [],
    };

    try {
      const res = await apiClient.fetch(`${API_BASE}/documents/forum/posts`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(newPost),
      });
      if (!res.ok) {
        steps[0].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
      window.dispatchEvent(new CustomEvent('quanta:forum-sync'));
      steps[0].status = 'done';
      onUpdate?.([...steps]);
      return true;
    } catch {
      steps[0].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
  }

  public static async editPost(
    params: { postId?: string; postTitle?: string; title?: string; content: string; mode?: 'replace' | 'append' },
    onUpdate?: DirectStepCallback
  ): Promise<boolean> {
    const steps: WorkflowLiveStep[] = [
      { id: '1', label: 'Tìm bài viết mục tiêu trên Diễn đàn', status: 'running' },
      { id: '2', label: 'Cập nhật nội dung bài viết lên hệ thống', status: 'pending' },
    ];
    onUpdate?.([...steps]);

    const post = await resolveForumPostTarget(params.postId, params.postTitle);
    if (!post) {
      steps[0].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    steps[0].status = 'done';
    steps[1].status = 'running';
    onUpdate?.([...steps]);

    const nextContent =
      params.mode === 'append' && (post.content || '').trim()
        ? `${post.content.trimEnd()}\n\n${params.content.trim()}`
        : params.content;

    const payload = {
      ...post,
      title: params.title || post.title,
      content: nextContent,
    };

    try {
      const res = await apiClient.fetch(`${API_BASE}/documents/forum/posts/${encodeURIComponent(post.id)}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (!res.ok) {
        steps[1].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
      window.dispatchEvent(new CustomEvent('quanta:forum-sync'));
      steps[1].status = 'done';
      onUpdate?.([...steps]);
      return true;
    } catch {
      steps[1].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
  }

  public static async deletePost(
    params: { postId?: string; postTitle?: string },
    onUpdate?: DirectStepCallback
  ): Promise<boolean> {
    const steps: WorkflowLiveStep[] = [
      { id: '1', label: 'Xác định bài viết cần xóa', status: 'running' },
      { id: '2', label: 'Gỡ bỏ bài viết khỏi Diễn đàn', status: 'pending' },
    ];
    onUpdate?.([...steps]);

    const post = await resolveForumPostTarget(params.postId, params.postTitle);
    if (!post) {
      steps[0].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    steps[0].status = 'done';
    steps[1].status = 'running';
    onUpdate?.([...steps]);

    try {
      const res = await apiClient.fetch(`${API_BASE}/documents/forum/posts/${encodeURIComponent(post.id)}`, {
        method: 'DELETE',
      });
      if (!res.ok) {
        steps[1].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
      try {
        const cached = localStorage.getItem('quizgen_academic_forum_posts_v3');
        if (cached) {
          const arr = JSON.parse(cached).filter((p: any) => p.id !== post.id);
          localStorage.setItem('quizgen_academic_forum_posts_v3', JSON.stringify(arr));
        }
      } catch {}
      window.dispatchEvent(new CustomEvent('quanta:forum-sync', { detail: { deletedPostId: post.id } }));
      steps[1].status = 'done';
      onUpdate?.([...steps]);
      return true;
    } catch {
      steps[1].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
  }

  public static async likeAndCommentPost(
    params: { postId?: string; postTitle?: string; doLike?: boolean; commentText?: string },
    onUpdate?: DirectStepCallback
  ): Promise<boolean> {
    const user = getCurrentUserFromStorage();
    const steps: WorkflowLiveStep[] = [
      { id: '1', label: 'Xác định bài viết Diễn đàn', status: 'running' },
      { id: '2', label: 'Thực hiện thả tim & gửi bình luận trực tiếp', status: 'pending' },
    ];
    onUpdate?.([...steps]);

    const post = await resolveForumPostTarget(params.postId, params.postTitle);
    if (!post) {
      steps[0].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    steps[0].status = 'done';
    steps[1].status = 'running';
    onUpdate?.([...steps]);

    try {
      if (params.doLike !== false) {
        const alreadyLiked = Array.isArray(post.likedBy) && user.email
          ? post.likedBy.some((e: string) => e.toLowerCase() === user.email)
          : false;
        if (!alreadyLiked) {
          await apiClient.fetch(`${API_BASE}/documents/forum/posts/${encodeURIComponent(post.id)}/like`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ userEmail: user.email }),
          });
        }
      }

      if (params.commentText && params.commentText.trim()) {
        await apiClient.fetch(`${API_BASE}/documents/forum/posts/${encodeURIComponent(post.id)}/comments`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            authorEmail: user.email,
            authorName: user.fullName,
            authorTitle: user.academicTitle,
            content: params.commentText.trim(),
          }),
        });
      }

      window.dispatchEvent(new CustomEvent('quanta:forum-sync'));
      steps[1].status = 'done';
      onUpdate?.([...steps]);
      return true;
    } catch {
      steps[1].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
  }

  public static async sharePost(
    params: { postId?: string; postTitle?: string; recipientId?: string; recipientName?: string; recipientEmail?: string; note?: string },
    onUpdate?: DirectStepCallback
  ): Promise<boolean> {
    const user = getCurrentUserFromStorage();
    const steps: WorkflowLiveStep[] = [
      { id: '1', label: 'Xác định bài viết & người nhận Q-Group', status: 'running' },
      { id: '2', label: 'Gửi thẻ chia sẻ bài viết vào Q-Group', status: 'pending' },
    ];
    onUpdate?.([...steps]);

    const [post, grp] = await Promise.all([
      resolveForumPostTarget(params.postId, params.postTitle),
      resolveQGroupTarget(params.recipientId, params.recipientName, params.recipientEmail),
    ]);
    if (!post || !grp) {
      steps[0].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }

    steps[0].status = 'done';
    steps[1].status = 'running';
    onUpdate?.([...steps]);

    const msg = {
      id: `msg-share-${Date.now()}`,
      senderEmail: user.email,
      senderName: user.fullName,
      senderTitle: user.academicTitle,
      avatarColor: 'bg-slate-700',
      text: params.note?.trim() || undefined,
      timestamp: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }),
      sharedPost: {
        id: post.id,
        tag: (post.tags && post.tags[0]) || 'Chuyên môn',
        title: post.title,
        authorName: post.authorName || user.fullName,
        department: post.department || user.department,
        content: String(post.content || '').slice(0, 150) + '...',
        fullContent: post.content,
        timestamp: 'Vừa xong',
        note: params.note?.trim() || undefined,
      },
    };

    try {
      const targetId = grp.id || grp.code;
      const res = await apiClient.fetch(`${API_BASE}/documents/qgroups/${encodeURIComponent(targetId)}/messages`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(msg),
      });
      if (!res.ok) {
        steps[1].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
      steps[1].status = 'done';
      onUpdate?.([...steps]);
      if (typeof window !== 'undefined') {
        window.dispatchEvent(new CustomEvent('quanta:qgroup-sync', { detail: { action: 'share_post', targetId } }));
      }
      return true;
    } catch {
      steps[1].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
  }
}
