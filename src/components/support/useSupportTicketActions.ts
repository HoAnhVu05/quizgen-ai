import React from 'react';
import { UserProfile } from '../../types';
import apiClient, { API_BASE } from '../../services/apiClient';
import { runCommand } from '../../services/quantaCommandRegistry';
import { FAQArticle, formatApiErrorMessage, SupportTicket } from './supportTypes';

export function useSupportTicketActions(
  currentUser: UserProfile | null | undefined,
  state: {
    formSubject: string;
    formCategory: string;
    formPriority: string;
    formDescription: string;
    createFiles: File[];
    selectedTicket: SupportTicket | null;
    replyMessage: string;
    replyFiles: File[];
    csatRating: number;
    csatComment: string;
    selectedArticle: FAQArticle | null;
    helpfulVotedIds: Record<string, boolean>;
    helpfulVotingId: string | null;
    setIsSubmitting: (v: boolean) => void;
    setSubmitErrorMessage: (v: string | null) => void;
    setSubmitSuccess: (v: boolean) => void;
    setFormSubject: (v: string) => void;
    setFormDescription: (v: string) => void;
    setCreateFiles: (v: File[]) => void;
    setCreatePreviews: (v: any[]) => void;
    setTickets: React.Dispatch<React.SetStateAction<SupportTicket[]>>;
    setActiveTab: (tab: 'faq' | 'my_tickets' | 'create_ticket') => void;
    handleBackToList: () => void;
    fetchTickets: (silent?: boolean) => Promise<void>;
    setIsSendingReply: (v: boolean) => void;
    setSelectedTicket: React.Dispatch<React.SetStateAction<SupportTicket | null>>;
    setReplyMessage: (v: string) => void;
    setReplyFiles: (v: File[]) => void;
    setReplyPreviews: (v: any[]) => void;
    setIsSubmittingCsat: (v: boolean) => void;
    setCsatComment: (v: string) => void;
    setHelpfulVotingId: (v: string | null) => void;
    setHelpfulFeedback: (v: { id: string; text: string; isError?: boolean } | null) => void;
    setSelectedArticle: React.Dispatch<React.SetStateAction<FAQArticle | null>>;
    setArticles: React.Dispatch<React.SetStateAction<FAQArticle[]>>;
    setHelpfulVotedIds: React.Dispatch<React.SetStateAction<Record<string, boolean>>>;
  }
) {
  const getAutoErrorContext = () =>
    JSON.stringify({
      userAgent: typeof navigator !== 'undefined' ? navigator.userAgent : 'Unknown',
      screenResolution: typeof window !== 'undefined' ? `${window.innerWidth}x${window.innerHeight}` : 'Desktop',
      platform: typeof navigator !== 'undefined' ? navigator.platform : 'Win32',
      url: typeof window !== 'undefined' ? window.location.href : '',
      timestamp: new Date().toISOString(),
      userEmail: currentUser?.email || 'lecturer@uth.edu.vn',
      userRole: currentUser?.role || 'lecturer',
    });

  const handleCreateTicket = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!state.formSubject || !state.formDescription) return;
    state.setIsSubmitting(true);
    state.setSubmitErrorMessage(null);
    try {
      const cmdRes = await runCommand('support.ticket', {
        action: 'create',
        subject: state.formSubject,
        title: state.formSubject,
        description: state.formDescription,
        category: state.formCategory,
        priority: state.formPriority,
        userId: currentUser?.id || '',
        userEmail: currentUser?.email || '',
        userRole: (currentUser?.role || 'lecturer').toUpperCase(),
        userTier: currentUser?.planTier || 'FREE',
        errorContextJson: getAutoErrorContext(),
        attachments: state.createFiles,
        autoSubmit: true,
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });
      if (cmdRes.ok && cmdRes.data?.createdTicket) {
        const newTicket = cmdRes.data.createdTicket as SupportTicket;
        state.setSubmitSuccess(true);
        state.setFormSubject('');
        state.setFormDescription('');
        state.setCreateFiles([]);
        state.setCreatePreviews([]);
        state.setTickets((prev) => [newTicket, ...prev.filter((t) => t.id !== newTicket.id)]);
        state.setActiveTab('my_tickets');
        state.handleBackToList();
        void state.fetchTickets(false);
      } else {
        state.setSubmitErrorMessage(formatApiErrorMessage(cmdRes.data?.detail || cmdRes.error));
      }
    } catch (err: any) {
      state.setSubmitErrorMessage(err?.message || 'Lỗi kết nối máy chủ hỗ trợ.');
    } finally {
      state.setIsSubmitting(false);
    }
  };

  const handleSendReply = async () => {
    const sel = state.selectedTicket;
    if (!sel || (!state.replyMessage.trim() && state.replyFiles.length === 0)) return;
    state.setIsSendingReply(true);
    try {
      const msgBody = state.replyMessage.trim() || 'Đã gửi ảnh/tệp minh chứng bổ sung.';
      const cmdRes = await runCommand('support.ticket', {
        action: 'reply',
        ticketId: sel.id,
        messageBody: msgBody,
        attachments: state.replyFiles,
        userId: currentUser?.id || '',
        userEmail: currentUser?.email || '',
        userRole: (currentUser?.role || 'lecturer').toUpperCase(),
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });
      if (cmdRes.ok && cmdRes.data?.message) {
        state.setSelectedTicket({ ...sel, messages: [...(sel.messages || []), cmdRes.data.message] });
        state.setReplyMessage('');
        state.setReplyFiles([]);
        state.setReplyPreviews([]);
      }
    } catch {} finally {
      state.setIsSendingReply(false);
    }
  };

  const handleSubmitCsatFeedback = async () => {
    const sel = state.selectedTicket;
    if (!sel) return;
    state.setIsSubmittingCsat(true);
    try {
      const cmdRes = await runCommand('support.ticket', {
        action: 'feedback',
        ticketId: sel.id,
        ratingStars: state.csatRating,
        feedbackText: state.csatComment.trim() || 'Hài lòng với tốc độ và giải pháp của kỹ thuật viên QuizGen AI.',
        resolvedEfficiently: true,
        userId: currentUser?.id || '',
        userEmail: currentUser?.email || '',
        userRole: (currentUser?.role || 'lecturer').toUpperCase(),
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });
      if (cmdRes.ok && cmdRes.data?.feedback) {
        const fbData = cmdRes.data.feedback;
        state.setSelectedTicket((prev) => (prev ? { ...prev, feedback: fbData } : null));
        state.setTickets((prev) => prev.map((t) => (t.id === sel.id ? { ...t, feedback: fbData } : t)));
        state.setCsatComment('');
      }
    } catch (e) {
      console.error('Lỗi gửi đánh giá CSAT:', e);
    } finally {
      state.setIsSubmittingCsat(false);
    }
  };

  const handleVoteFaqHelpful = async () => {
    const art = state.selectedArticle;
    if (!art) return;
    const artId = art.id;
    if (state.helpfulVotedIds[artId] || state.helpfulVotingId === artId) return;
    state.setHelpfulVotingId(artId);
    state.setHelpfulFeedback(null);
    try {
      const res = await apiClient.fetch(`${API_BASE}/support/faq/articles/${encodeURIComponent(artId)}/vote`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ helpful: true }),
      });
      if (!res.ok) {
        state.setHelpfulFeedback({ id: artId, text: 'Không thể gửi đánh giá lúc này. Vui lòng thử lại.', isError: true });
        return;
      }
      const data = await res.json().catch(() => ({}));
      const nextCount = typeof data?.helpful_count === 'number' ? data.helpful_count : art.helpful_count + 1;
      state.setSelectedArticle((prev) => (prev && prev.id === artId ? { ...prev, helpful_count: nextCount } : prev));
      state.setArticles((prev) => prev.map((a) => (a.id === artId ? { ...a, helpful_count: nextCount } : a)));
      state.setHelpfulVotedIds((prev) => ({ ...prev, [artId]: true }));
      state.setHelpfulFeedback({ id: artId, text: 'Cảm ơn Thầy/Cô đã gửi đánh giá hữu ích!' });
    } catch {
      state.setHelpfulFeedback({ id: artId, text: 'Lỗi kết nối khi gửi đánh giá. Vui lòng thử lại.', isError: true });
    } finally {
      state.setHelpfulVotingId(null);
    }
  };

  return { handleCreateTicket, handleSendReply, handleSubmitCsatFeedback, handleVoteFaqHelpful };
}
