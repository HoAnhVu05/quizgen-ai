import { UserProfile } from '../../types';

export interface SupportCenterScreenProps {
  currentUser?: UserProfile | null;
  onNavigateHome?: () => void;
}

export interface FAQCategory {
  id: string;
  name: string;
  slug: string;
  description: string;
  icon: string;
  articles_count: number;
}

export interface FAQArticle {
  id: string;
  category_id: string;
  title: string;
  slug: string;
  content_markdown: string;
  tags?: string;
  view_count: number;
  helpful_count: number;
}

export interface TicketAttachment {
  id: string;
  file_name: string;
  file_size_bytes: number;
  mime_type: string;
  file_path: string;
  file_url?: string;
  created_at: string;
}

export interface TicketMessage {
  id: string;
  sender_id?: string;
  sender_name: string;
  sender_role: string;
  message_body: string;
  created_at: string;
  attachments?: TicketAttachment[];
}

export interface SupportTicket {
  id: string;
  ticket_code: string;
  subject: string;
  description: string;
  category: string;
  priority: string;
  status: string;
  sla_first_response_due: string;
  sla_resolution_due: string;
  created_at: string;
  updated_at?: string;
  error_context_json?: string;
  messages?: TicketMessage[];
  attachments?: TicketAttachment[];
  feedback?: {
    id?: string;
    rating_stars: number;
    feedback_text?: string;
    resolved_efficiently?: boolean;
    created_at?: string;
  };
}

export interface AttachmentPreview {
  url: string;
  name: string;
  size: string;
  isImage: boolean;
}

export const formatVnDateTime = (dtStr?: string): string => {
  if (!dtStr) return '';
  const iso = dtStr.includes('Z') || dtStr.includes('+') ? dtStr : `${dtStr}Z`;
  try {
    const d = new Date(iso);
    const time = d.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' });
    const date = d.toLocaleDateString('vi-VN', { day: '2-digit', month: '2-digit' });
    return `${time} • ${date}`;
  } catch {
    return dtStr;
  }
};

export const playNotificationChime = (): void => {
  try {
    const AudioCtx = window.AudioContext || (window as any).webkitAudioContext;
    if (!AudioCtx) return;
    const ctx = new AudioCtx();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.type = 'sine';
    osc.frequency.setValueAtTime(587.33, ctx.currentTime);
    osc.frequency.exponentialRampToValueAtTime(880, ctx.currentTime + 0.15);
    gain.gain.setValueAtTime(0.08, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.35);
    osc.start();
    osc.stop(ctx.currentTime + 0.35);
  } catch {}
};

export const withSupportToken = (rawUrl: string): string => {
  try {
    const tok =
      sessionStorage.getItem('quizgen_token') ||
      localStorage.getItem('quizgen_token') ||
      '';
    if (!tok || rawUrl.startsWith('data:')) return rawUrl;
    const u = new URL(rawUrl, window.location.origin);
    if (!u.searchParams.has('token')) u.searchParams.set('token', tok);
    return u.toString();
  } catch {
    return rawUrl;
  }
};

export const formatApiErrorMessage = (detail: any): string => {
  if (!detail) return 'Không thể tạo phiếu hỗ trợ, vui lòng thử lại.';
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        if (typeof item === 'string') return item;
        if (item && typeof item === 'object') {
          const field = Array.isArray(item.loc) ? item.loc[item.loc.length - 1] : '';
          const msg = item.msg || item.message || JSON.stringify(item);
          return field ? `${field}: ${msg}` : msg;
        }
        return String(item);
      })
      .join('; ');
  }
  if (typeof detail === 'object') {
    return detail.msg || detail.message || JSON.stringify(detail);
  }
  return String(detail);
};
