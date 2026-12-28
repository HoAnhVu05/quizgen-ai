import { useEffect, useRef, useState } from 'react';
import { UserProfile } from '../../types';
import apiClient, { API_BASE } from '../../services/apiClient';
import {
  AttachmentPreview,
  FAQArticle,
  FAQCategory,
  playNotificationChime,
  SupportTicket,
} from './supportTypes';

export function useSupportCenterState(currentUser?: UserProfile | null) {
  const [activeTab, setActiveTab] = useState<'faq' | 'my_tickets' | 'create_ticket'>('faq');
  const activeTabRef = useRef(activeTab);
  activeTabRef.current = activeTab;
  const [categories, setCategories] = useState<FAQCategory[]>([]);
  const [articles, setArticles] = useState<FAQArticle[]>([]);
  const [selectedArticle, setSelectedArticle] = useState<FAQArticle | null>(null);
  const [helpfulVotedIds, setHelpfulVotedIds] = useState<Record<string, boolean>>({});
  const [helpfulVotingId, setHelpfulVotingId] = useState<string | null>(null);
  const [helpfulFeedback, setHelpfulFeedback] = useState<{ id: string; text: string; isError?: boolean } | null>(null);
  const [tickets, setTickets] = useState<SupportTicket[]>([]);
  const [selectedTicket, setSelectedTicket] = useState<SupportTicket | null>(null);
  const selectedTicketIdRef = useRef<string | null>(null);
  const isFetchingDetailRef = useRef<boolean>(false);
  const isFetchingTicketsRef = useRef<boolean>(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedCategoryId, setSelectedCategoryId] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [isRefreshingTickets, setIsRefreshingTickets] = useState(false);

  const [formSubject, setFormSubject] = useState('');
  const [formCategory, setFormCategory] = useState('EXAM_EXPORT_ERROR');
  const [formPriority, setFormPriority] = useState('MEDIUM');
  const [formDescription, setFormDescription] = useState('');
  const [aiTip, setAiTip] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submitSuccess, setSubmitSuccess] = useState(false);
  const [submitErrorMessage, setSubmitErrorMessage] = useState<string | null>(null);

  const [createFiles, setCreateFiles] = useState<File[]>([]);
  const [createPreviews, setCreatePreviews] = useState<AttachmentPreview[]>([]);
  const [isDraggingCreate, setIsDraggingCreate] = useState(false);
  const createFileInputRef = useRef<HTMLInputElement>(null);

  const [replyMessage, setReplyMessage] = useState('');
  const [replyFiles, setReplyFiles] = useState<File[]>([]);
  const [replyPreviews, setReplyPreviews] = useState<AttachmentPreview[]>([]);
  const replyFileInputRef = useRef<HTMLInputElement>(null);
  const [isSendingReply, setIsSendingReply] = useState(false);

  const [lightboxImageUrl, setLightboxImageUrl] = useState<string | null>(null);
  const [lightboxCaption, setLightboxCaption] = useState<string>('');

  const [csatRating, setCsatRating] = useState<number>(5);
  const [csatHover, setCsatHover] = useState<number>(0);
  const [csatComment, setCsatComment] = useState<string>('');
  const [isSubmittingCsat, setIsSubmittingCsat] = useState<boolean>(false);

  const appendCreateFiles = (newFiles: File[]) => {
    const combined = [...createFiles, ...newFiles].slice(0, 5);
    setCreateFiles(combined);
    setCreatePreviews(combined.map((f) => ({
      url: URL.createObjectURL(f),
      name: f.name,
      size: `${(f.size / 1024).toFixed(1)} KB`,
      isImage: f.type.startsWith('image/'),
    })));
  };

  const removeCreateFile = (index: number) => {
    setCreateFiles(createFiles.filter((_, i) => i !== index));
    setCreatePreviews(createPreviews.filter((_, i) => i !== index));
  };

  const appendReplyFiles = (newFiles: File[]) => {
    const combined = [...replyFiles, ...newFiles].slice(0, 5);
    setReplyFiles(combined);
    setReplyPreviews(combined.map((f) => ({
      url: URL.createObjectURL(f),
      name: f.name,
      size: `${(f.size / 1024).toFixed(1)} KB`,
      isImage: f.type.startsWith('image/'),
    })));
  };

  const removeReplyFile = (index: number) => {
    setReplyFiles(replyFiles.filter((_, i) => i !== index));
    setReplyPreviews(replyPreviews.filter((_, i) => i !== index));
  };

  useEffect(() => {
    const handlePaste = (e: ClipboardEvent) => {
      const items = e.clipboardData?.items;
      if (!items) return;
      const pastedImageFiles: File[] = [];
      for (let i = 0; i < items.length; i++) {
        if (items[i].type.indexOf('image') !== -1) {
          const blob = items[i].getAsFile();
          if (blob) {
            pastedImageFiles.push(new File([blob], `screenshot_error_${Date.now()}_${i + 1}.png`, { type: blob.type }));
          }
        }
      }
      if (pastedImageFiles.length > 0) {
        if (selectedTicket) appendReplyFiles(pastedImageFiles);
        else if (activeTab === 'create_ticket') appendCreateFiles(pastedImageFiles);
      }
    };
    window.addEventListener('paste', handlePaste);
    return () => window.removeEventListener('paste', handlePaste);
  }, [activeTab, selectedTicket]);

  const fetchFAQData = async () => {
    setIsLoading(true);
    try {
      const catRes = await fetch(`${API_BASE}/support/faq/categories`);
      setCategories(catRes.ok ? await catRes.json() : []);
      const artRes = await fetch(`${API_BASE}/support/faq/articles`);
      setArticles(artRes.ok ? await artRes.json() : []);
    } catch {
      setCategories([]);
      setArticles([]);
    } finally {
      setIsLoading(false);
    }
  };

  const fetchTickets = async (silent = false) => {
    if (isFetchingTicketsRef.current) return;
    isFetchingTicketsRef.current = true;
    if (!silent) setIsRefreshingTickets(true);
    try {
      const headers: Record<string, string> = {};
      if (currentUser?.id) headers['x-user-id'] = currentUser.id;
      if (currentUser?.email) headers['x-user-email'] = currentUser.email;
      if (currentUser?.role) headers['x-user-role'] = currentUser.role.toUpperCase();
      if (currentUser?.planTier) headers['x-user-tier'] = currentUser.planTier;
      const res = await apiClient.fetch(`${API_BASE}/support/tickets`, { headers });
      if (res.ok) {
        const data = await res.json();
        setTickets(Array.isArray(data) ? data : []);
      }
    } catch {
      // Giữ nguyên danh sách hiện tại nếu polling gặp lỗi tạm thời
    } finally {
      if (!silent) setIsRefreshingTickets(false);
      isFetchingTicketsRef.current = false;
    }
  };

  const fetchTicketDetail = async (ticketId: string, _silent = false) => {
    if (selectedTicketIdRef.current !== ticketId || isFetchingDetailRef.current) return;
    isFetchingDetailRef.current = true;
    try {
      const headers: Record<string, string> = {};
      if (currentUser?.id) headers['x-user-id'] = currentUser.id;
      if (currentUser?.email) headers['x-user-email'] = currentUser.email;
      if (currentUser?.role) headers['x-user-role'] = currentUser.role.toUpperCase();
      if (currentUser?.planTier) headers['x-user-tier'] = currentUser.planTier;
      const res = await apiClient.fetch(`${API_BASE}/support/tickets/${ticketId}`, { headers });
      if (res.ok && selectedTicketIdRef.current === ticketId) {
        const data: SupportTicket = await res.json();
        setSelectedTicket((prev) => {
          if (!prev || selectedTicketIdRef.current !== data.id) return prev;
          if ((data.messages?.length || 0) > (prev.messages?.length || 0)) playNotificationChime();
          return data;
        });
        setTickets((prevList) =>
          prevList.map((t) => (t.id === data.id ? { ...t, status: data.status, updated_at: data.updated_at } : t))
        );
      }
    } catch {} finally {
      isFetchingDetailRef.current = false;
    }
  };

  const handleSelectTicket = (t: SupportTicket) => {
    selectedTicketIdRef.current = t.id;
    setSelectedTicket(t);
    setCsatRating(5);
    setCsatHover(0);
    setCsatComment('');
    void fetchTicketDetail(t.id, false);
  };

  const handleBackToList = () => {
    selectedTicketIdRef.current = null;
    setSelectedTicket(null);
    setCsatRating(5);
    setCsatHover(0);
    setCsatComment('');
  };

  const handleUpdateTicketStatus = async (newStatus: 'CLOSED' | 'OPEN') => {
    if (!selectedTicket) return;
    try {
      const res = await apiClient.fetch(`${API_BASE}/support/tickets/${selectedTicket.id}/status`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          status: newStatus,
          note: newStatus === 'CLOSED' ? 'Người dùng xác nhận đóng phiếu hỗ trợ.' : 'Người dùng mở lại phiếu hỗ trợ.',
        }),
      });
      if (!res.ok) return;
      const updated = await res.json();
      setSelectedTicket((prev) => (prev ? { ...prev, status: updated.status || newStatus } : prev));
      setTickets((prev) =>
        prev.map((t) => (t.id === selectedTicket.id ? { ...t, status: updated.status || newStatus } : t))
      );
    } catch {}
  };

  useEffect(() => {
    const onOpenSupportTab = (e: Event) => {
      const detail = (e as CustomEvent)?.detail || {};
      const nextTab = detail.tab;
      if (nextTab === 'faq' || nextTab === 'my_tickets' || nextTab === 'create_ticket') setActiveTab(nextTab);
      if (typeof detail.keyword === 'string') setSearchQuery(detail.keyword);
      if (typeof detail.title === 'string') setFormSubject(detail.title);
      if (typeof detail.description === 'string') setFormDescription(detail.description);
      if (typeof detail.category === 'string' && detail.category) setFormCategory(detail.category);
      if (typeof detail.priority === 'string' && detail.priority) setFormPriority(detail.priority);
    };
    const onReplayReset = (e: Event) => {
      const targetDomain = (e as CustomEvent)?.detail?.targetDomain;
      if (targetDomain && targetDomain !== 'support') return;
      setFormSubject('');
      setFormDescription('');
    };
    const onSupportSync = (e: Event) => {
      const detail = (e as CustomEvent)?.detail || {};
      const created = detail.createdTicket as SupportTicket | undefined;
      if (created && typeof created === 'object') {
        setTickets((prev) => (created.id && prev.some((t) => t.id === created.id) ? prev : [created, ...prev]));
      } else if (activeTabRef.current === 'my_tickets') {
        void fetchTickets(true);
      }
    };
    window.addEventListener('quanta:open-support-tab', onOpenSupportTab);
    window.addEventListener('quanta:replay-reset', onReplayReset);
    window.addEventListener('quanta:support-sync', onSupportSync);
    return () => {
      window.removeEventListener('quanta:open-support-tab', onOpenSupportTab);
      window.removeEventListener('quanta:replay-reset', onReplayReset);
      window.removeEventListener('quanta:support-sync', onSupportSync);
    };
  }, []);

  useEffect(() => {
    void fetchFAQData();
    void fetchTickets();
  }, [currentUser?.email, currentUser?.id]);

  useEffect(() => {
    if (activeTab === 'my_tickets' && !selectedTicket) {
      void fetchTickets(true);
      const interval = setInterval(() => void fetchTickets(true), 5000);
      return () => clearInterval(interval);
    }
  }, [activeTab, !selectedTicket, currentUser?.email, currentUser?.id]);

  useEffect(() => {
    if (!selectedTicket?.id) {
      selectedTicketIdRef.current = null;
      return;
    }
    const ticketId = selectedTicket.id;
    selectedTicketIdRef.current = ticketId;
    void fetchTicketDetail(ticketId, true);
    const interval = setInterval(() => {
      if (selectedTicketIdRef.current === ticketId) void fetchTicketDetail(ticketId, true);
    }, 4000);
    return () => clearInterval(interval);
  }, [selectedTicket?.id]);

  useEffect(() => {
    if (formDescription.length > 15) {
      const lower = formDescription.toLowerCase();
      if (lower.includes('omr') || lower.includes('in') || lower.includes('a4') || lower.includes('lệch')) {
        setAiTip('💡 Mẹo in ấn OMR: Khi in file PDF trắc nghiệm, luôn chọn tỷ lệ Actual Size (100%) và khổ giấy A4 để máy in không làm lệch tọa độ ô tròn.');
      } else if (lower.includes('latex') || lower.includes('toán') || lower.includes('font') || lower.includes('vỡ')) {
        setAiTip('💡 Mẹo công thức LaTeX: QuizGen AI đã tích hợp bộ làm sạch Unicode học thuật tự động cho Word (.docx), bạn có thể xuất thử tệp PDF Vector để đảm bảo chuẩn mỹ thuật tuyệt đối.');
      } else if (lower.includes('vietqr') || lower.includes('tiền') || lower.includes('pro') || lower.includes('thanh toán')) {
        setAiTip('💡 Mẹo VietQR: Giao dịch được duyệt tự động trong 3 giây. Vui lòng đảm bảo giữ đúng cú pháp ORDER_xxxxxx trong nội dung chuyển khoản.');
      } else {
        setAiTip(null);
      }
    } else {
      setAiTip(null);
    }
  }, [formDescription]);

  return {
    activeTab, setActiveTab, categories, articles, setArticles,
    selectedArticle, setSelectedArticle, helpfulVotedIds, setHelpfulVotedIds,
    helpfulVotingId, setHelpfulVotingId, helpfulFeedback, setHelpfulFeedback,
    tickets, setTickets, selectedTicket, setSelectedTicket,
    searchQuery, setSearchQuery, selectedCategoryId, setSelectedCategoryId,
    isLoading, isRefreshingTickets,
    formSubject, setFormSubject, formCategory, setFormCategory,
    formPriority, setFormPriority, formDescription, setFormDescription,
    aiTip, isSubmitting, setIsSubmitting, submitSuccess, setSubmitSuccess,
    submitErrorMessage, setSubmitErrorMessage,
    createFiles, setCreateFiles, createPreviews, setCreatePreviews,
    isDraggingCreate, setIsDraggingCreate, createFileInputRef,
    appendCreateFiles, removeCreateFile,
    replyMessage, setReplyMessage, replyFiles, setReplyFiles,
    replyPreviews, setReplyPreviews, replyFileInputRef,
    appendReplyFiles, removeReplyFile,
    isSendingReply, setIsSendingReply,
    lightboxImageUrl, setLightboxImageUrl, lightboxCaption, setLightboxCaption,
    csatRating, setCsatRating, csatHover, setCsatHover,
    csatComment, setCsatComment, isSubmittingCsat, setIsSubmittingCsat,
    fetchTickets, handleSelectTicket, handleBackToList, handleUpdateTicketStatus,
  };
}
