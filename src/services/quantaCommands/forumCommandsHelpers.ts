import apiClient, { API_BASE } from '../apiClient';
import { ForumPost, serializeForServer } from '../../components/forum/forumTypesAndData';
import type { CommandHandler } from '../quantaCommandRegistry';
import { getCurrentUserFromStorage } from './helpers';

export type RegisterFn = (id: string, handler: CommandHandler) => () => void;

export interface ForumActionCtx {
  user: ReturnType<typeof getCurrentUserFromStorage>;
  params: any;
  rawAction: string;
  action: string;
  alreadyExecuted: boolean;
  skipVisual: boolean;
  skipNavigate: boolean;
  silentSync: boolean;
  draftOnly: boolean;
  delta: any;
}

export function cleanForumMarkup(raw?: string): string {
  return String(raw || '')
    .replace(/!\[[^\]]*\]\(\$IMAGE_\d+\$\)|\$IMAGE_\d+\$/g, '')
    .trim();
}

export function deriveConciseForumTitle(rawTitle: string, rawContent: string): string {
  const cleanTitle = cleanForumMarkup(rawTitle);
  const cleanContent = cleanForumMarkup(rawContent);
  if (cleanTitle && cleanTitle.toLowerCase() !== cleanContent.toLowerCase()) {
    return cleanTitle;
  }
  const source = cleanTitle || cleanContent;
  if (!source) return 'Chia sẻ phương pháp học thuật & Khảo thí';
  const firstSentence = source.split(/[\n.!?]/)[0].trim();
  const base = firstSentence || source;
  if (base.length <= 72) return base;
  const sliced = base.slice(0, 72);
  const lastSpace = sliced.lastIndexOf(' ');
  return (lastSpace > 24 ? sliced.slice(0, lastSpace) : sliced).trim();
}

export function extractForumMediaFields(params: any): Partial<ForumPost> {
  const att = params?.attachments;
  const firstAtt = Array.isArray(att) ? att[0] : att && typeof att === 'object' ? att : null;
  const rawImageUrl = params?.imageUrl ?? firstAtt?.imageUrl;
  const attachmentFileName =
    params?.attachmentFileName ?? firstAtt?.attachmentFileName ?? firstAtt?.fileName ?? firstAtt?.name;
  const attachmentFileSize =
    params?.attachmentFileSize ?? firstAtt?.attachmentFileSize ?? firstAtt?.fileSize ?? firstAtt?.size;
  const attachmentUrl =
    params?.attachmentUrl ?? firstAtt?.attachmentUrl ?? firstAtt?.fileUrl ?? firstAtt?.url;
  const linkUrl = params?.linkUrl ?? firstAtt?.linkUrl;
  const linkLabel = params?.linkLabel ?? firstAtt?.linkLabel;

  const out: Partial<ForumPost> = {};
  if (rawImageUrl && !String(rawImageUrl).includes('$IMAGE_')) {
    out.imageUrl = String(rawImageUrl).trim();
  }
  if (attachmentFileName) out.attachmentFileName = String(attachmentFileName).trim();
  if (attachmentFileSize) out.attachmentFileSize = String(attachmentFileSize).trim();
  if (attachmentUrl) out.attachmentUrl = String(attachmentUrl).trim();
  const docId = params?.documentId ?? firstAtt?.documentId;
  const lineageId = params?.lineageId ?? firstAtt?.lineageId;
  const verNum = params?.versionNumber ?? firstAtt?.versionNumber;
  if (docId) out.documentId = String(docId).trim();
  if (lineageId) out.lineageId = String(lineageId).trim();
  if (verNum !== undefined && verNum !== null && Number.isFinite(Number(verNum))) out.versionNumber = Number(verNum);
  if (linkUrl) out.linkUrl = String(linkUrl).trim();
  if (linkLabel) out.linkLabel = String(linkLabel).trim();
  return out;
}

export async function ensureForumPostOnServer(post: any): Promise<void> {
  if (!post || !post.id || (!post.title && !post.content)) return;
  try {
    await apiClient.fetch(`${API_BASE}/documents/forum/posts`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(serializeForServer(post as ForumPost)),
    });
  } catch {}
}

export function patchForumPostsCache(updater: (posts: any[]) => any[]): void {
  if (typeof localStorage === 'undefined') return;
  try {
    const raw = localStorage.getItem('quizgen_academic_forum_posts_v3');
    if (!raw) return;
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return;
    localStorage.setItem('quizgen_academic_forum_posts_v3', JSON.stringify(updater(parsed)));
  } catch {}
}
