import { useState, useEffect, useRef } from 'react';
import { ScreenId, TextbookFile, UserProfile } from '../../types';
import apiClient from '../../services/apiClient';
import { runCommand } from '../../services/quantaCommandRegistry';
import { canDownloadTextbookDoc } from '../../utils/docDownloadPolicy';
import { normalizeVietnameseLegacyFont } from '../../utils/vietnameseFontUtils';
import { parseDocumentChunksPayload } from './WorkerStatusBadge';
import { API_BASE, parseErrorMessage, PreviewDocumentState } from './textbookDocHelpers';

interface UseTextbookSharingAndChunksParams {
  currentUser?: UserProfile | null;
  onNavigate: (screen: ScreenId) => void;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
  fetchDocuments: (silent?: boolean) => Promise<void>;
  setTextbooks: React.Dispatch<React.SetStateAction<TextbookFile[]>>;
  patchBookAcrossLists: (docId: string, patch: Partial<TextbookFile>) => void;
  setLineageRefreshTick: React.Dispatch<React.SetStateAction<number>>;
  pendingPollCountRef: React.MutableRefObject<number>;
}

export function useTextbookSharingAndChunks({
  currentUser,
  onNavigate,
  onShowToast,
  fetchDocuments,
  setTextbooks,
  patchBookAcrossLists,
  setLineageRefreshTick,
  pendingPollCountRef,
}: UseTextbookSharingAndChunksParams) {
  const [inspectingBook, setInspectingBook] = useState<TextbookFile | null>(null);
  const [inspectingChunks, setInspectingChunks] = useState<string[]>([]);
  const [inspectingChunkItems, setInspectingChunkItems] = useState<
    Array<{
      chunkId?: string;
      pageNumber: number;
      chapter: string;
      text: string;
      images?: Array<{ id?: string; url?: string; caption?: string }>;
    }>
  >([]);
  const [isFetchingChunks, setIsFetchingChunks] = useState(false);
  const [isReprocessingFont, setIsReprocessingFont] = useState(false);
  const [reprocessProgress, setReprocessProgress] = useState<number>(0);
  const [previewDocumentFile, setPreviewDocumentFile] = useState<PreviewDocumentState | null>(null);

  const [isShareEmailModalOpen, setIsShareEmailModalOpen] = useState(false);
  const [selectedBookForEmail, setSelectedBookForEmail] = useState<TextbookFile | null>(null);
  const [targetColleagueEmail, setTargetColleagueEmail] = useState('');
  const [shareEmailMessage, setShareEmailMessage] = useState('');

  const isMountedRef = useRef(true);
  const inspectSeqRef = useRef(0);
  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
    };
  }, []);

  const handleToggleShare = async (book: TextbookFile, applyScope: 'lineage' | 'version' = 'lineage') => {
    try {
      const readyCnt = Number(book.readyVersionCount ?? book.versionCount ?? 1);
      const sharedCnt = Number(book.sharedVersionCount ?? (book.isShared ? readyCnt : 0));
      const targetState =
        applyScope === 'lineage' && readyCnt > 1 && sharedCnt > 0 && sharedCnt < readyCnt ? true : !book.isShared;
      const cmdRes = await runCommand('doc.manage', {
        action: 'toggle_share',
        documentId: book.id,
        documentName: book.name,
        isShared: targetState,
        sharingScope: targetState ? 'department' : 'private',
        applyScope,
        authorName: currentUser?.fullName || 'Giảng viên',
        userId: currentUser?.id,
        userEmail: currentUser?.email,
        userRole: currentUser?.role,
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });
      if (!cmdRes.ok) throw new Error(cmdRes.data?.detail || cmdRes.error || 'Không thể thay đổi quyền chia sẻ.');
      onShowToast('success', targetState ? 'Đã Chia Sẻ Lên Thư Viện' : 'Đã Chuyển Về Riêng Tư', cmdRes.data?.message || 'Cập nhật thành công.');
      await fetchDocuments(true);
      setLineageRefreshTick((t) => t + 1);
    } catch (err: any) {
      onShowToast('error', 'Lỗi chia sẻ', err.message || 'Không thể thay đổi quyền chia sẻ.');
    }
  };

  const handleUseBook = (book: TextbookFile) => {
    try {
      localStorage.setItem('quizgen_selected_book_id', book.id);
      localStorage.setItem('quizgen_selected_book_name', book.name);
    } catch {}
    onShowToast('success', 'Đã Chọn Giáo Trình', `Đã chọn "${book.name}". Đang chuyển đến Bước 2 sinh đề AI...`);
    onNavigate('generate');
  };

  const handleInspectChunks = async (book: TextbookFile) => {
    const reqSeq = ++inspectSeqRef.current;
    setInspectingBook(book);
    setIsFetchingChunks(true);
    setInspectingChunks([]);
    setInspectingChunkItems([]);
    try {
      const res = await apiClient.fetch(`${API_BASE}/documents/documents/${encodeURIComponent(book.id)}/chunks?limit=200`);
      if (!isMountedRef.current || reqSeq !== inspectSeqRef.current) return;
      if (!res.ok) {
        onShowToast('warning', 'Không thể mở bản đọc tài liệu', await parseErrorMessage(res));
        return;
      }
      const parsed = parseDocumentChunksPayload(await res.json());
      if (!isMountedRef.current || reqSeq !== inspectSeqRef.current) return;
      setInspectingChunkItems(parsed.items);
      setInspectingChunks(parsed.items.map((it) => `[Trang ${it.pageNumber}] ${it.chapter}: ${it.text}`));
      if (Object.keys(parsed.patchedMeta).length > 0) patchBookAcrossLists(book.id, parsed.patchedMeta);
    } catch {
      if (!isMountedRef.current || reqSeq !== inspectSeqRef.current) return;
      setInspectingChunkItems([]);
      setInspectingChunks([]);
    } finally {
      if (isMountedRef.current && reqSeq === inspectSeqRef.current) {
        setIsFetchingChunks(false);
      }
    }
  };

  const handleReprocessFont = async (book: TextbookFile) => {
    if (!book?.id || isReprocessingFont) return;
    setIsReprocessingFont(true);
    setReprocessProgress(15);
    pendingPollCountRef.current = 0;
    try {
      const cmdRes = await runCommand('doc.manage', {
        action: 'reprocess',
        documentId: book.id,
        documentName: book.name,
        mode: 'unified',
        forceReparse: true,
        background: true,
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });
      if (!cmdRes.ok) throw new Error(cmdRes.data?.detail || cmdRes.error || 'Không thể phục hồi font giáo trình.');
      let stats: any = cmdRes.data || {};
      let reachedReady = stats?.status !== 'started';
      let pausedForConfirm: string | null = null;
      if (stats?.status === 'started') {
        setReprocessProgress(Number(stats?.progress || 15));
        setTextbooks((prev) =>
          prev.map((item) =>
            item.id === book.id ? { ...item, status: 'extracting', progress: Number(stats?.progress || 15), errorMessage: undefined } : item
          )
        );
        const deadline = Date.now() + 15 * 60 * 1000;
        while (isMountedRef.current && Date.now() < deadline) {
          await new Promise((resolve) => setTimeout(resolve, 2000));
          if (!isMountedRef.current) return;
          const progRes = await apiClient.fetch(`${API_BASE}/documents/documents/${encodeURIComponent(book.id)}/progress`);
          if (!progRes.ok) continue;
          const progData = await progRes.json().catch(() => ({}));
          const progStatus = String(progData?.status || '').toLowerCase();
          const progPct = Number(progData?.progress ?? 0);
          if (Number.isFinite(progPct) && progPct > 0) setReprocessProgress(Math.min(99, progPct));
          if (progStatus === 'ready') {
            setReprocessProgress(100);
            stats = { ...stats, ...progData };
            reachedReady = true;
            break;
          }
          if (progStatus === 'awaiting_ocr_confirm' || progStatus === 'awaiting_lineage_confirm') {
            pausedForConfirm = progStatus;
            break;
          }
          if (['error', 'cancelled', 'quarantined', 'rejected_final'].includes(progStatus)) {
            throw new Error(progData?.errorMessage || progData?.error_message || 'Quá trình phục hồi font giáo trình gặp sự cố.');
          }
        }
      }
      if (!isMountedRef.current) return;
      if (pausedForConfirm) {
        await fetchDocuments(true);
        onShowToast(
          'info',
          'Cần xác nhận để tiếp tục xử lý',
          pausedForConfirm === 'awaiting_ocr_confirm'
            ? `Giáo trình "${book.name}" đang chờ xác nhận OCR trước khi tiếp tục.`
            : `Giáo trình "${book.name}" đang chờ xác nhận trùng lặp / Đời sách.`
        );
        return;
      }
      if (!reachedReady) {
        await fetchDocuments(true);
        throw new Error('Quá thời gian chờ phục hồi giáo trình (15 phút). Hệ thống vẫn có thể đang xử lý nền, vui lòng bấm Làm mới sau ít phút.');
      }
      await Promise.all([handleInspectChunks(book), fetchDocuments(true)]);
      const isDeep = ['full_file_reparse_and_ocr', 'deep_unified_reprocess', 'vision_ai_reprocess', 'unified'].includes(stats?.mode);
      onShowToast(
        'success',
        'Đã phục hồi & quét lại giáo trình',
        `Xử lý lại ${stats?.chaptersCount || book.chaptersCount || 0} chương (${isDeep ? 'OCR & bóc tách file gốc' : 'chuẩn hóa dữ liệu chữ'}) và cập nhật dữ liệu tìm kiếm.`
      );
    } catch (err: any) {
      if (isMountedRef.current) {
        onShowToast('error', 'Không thể phục hồi font giáo trình', err?.message || 'Vui lòng thử lại.');
      }
    } finally {
      if (isMountedRef.current) {
        setIsReprocessingFont(false);
        setReprocessProgress(0);
      }
    }
  };

  const handleViewOriginalDocument = (book: TextbookFile, initialPage?: number) => {
    if (!book?.id) return;
    const docName = normalizeVietnameseLegacyFont(book.name || 'Tai_lieu_giao_trinh.pdf');
    const lower = docName.toLowerCase();
    const isWord = lower.endsWith('.docx') || lower.endsWith('.doc');
    const isPdf = lower.endsWith('.pdf');
    setPreviewDocumentFile({
      url: `${API_BASE}/documents/documents/${encodeURIComponent(book.id)}/download?inline=true`,
      name: docName,
      size: book.size || (book.totalPages ? `${book.totalPages} trang` : undefined),
      type: isPdf ? 'pdf' : isWord ? 'docx' : 'file',
      initialPage: typeof initialPage === 'number' && Number.isFinite(initialPage) && initialPage > 0 ? Math.floor(initialPage) : undefined,
      allowDownload: canDownloadTextbookDoc(book, currentUser),
    });
  };

  const handleSendDirectEmailShare = async (
    e: React.FormEvent,
    opts?: { attachFile?: boolean; recipientEmails?: string[]; targetBook?: TextbookFile }
  ) => {
    e.preventDefault();
    const effBook = opts?.targetBook || selectedBookForEmail;
    const parsedEmails = (opts?.recipientEmails && opts.recipientEmails.length > 0 ? opts.recipientEmails : targetColleagueEmail.split(/[,;\s]+/))
      .map((s) => s.trim())
      .filter(Boolean);
    const uniqueEmails = Array.from(new Set(parsedEmails.map((s) => s.toLowerCase())));
    if (uniqueEmails.length === 0 || !effBook) return;
    try {
      const cmdRes = await runCommand('doc.manage', {
        action: 'share_email',
        documentId: effBook.id,
        documentName: effBook.name,
        recipientEmail: uniqueEmails[0],
        recipientEmails: uniqueEmails,
        message: shareEmailMessage.trim(),
        attachFile: Boolean(opts?.attachFile),
        skipVisual: true,
        skipNavigate: true,
        silentSync: true,
      });
      if (!cmdRes.ok) throw new Error(cmdRes.data?.detail || cmdRes.error || 'Không thể gửi email qua SMTP.');
      const payload = cmdRes.data;
      const sentList: string[] = Array.isArray(payload?.sent) ? payload.sent : uniqueEmails;
      const failedList: any[] = Array.isArray(payload?.failed) ? payload.failed : [];
      const verTag = effBook.versionNumber ? ` (v${effBook.versionNumber})` : '';
      const summaryMsg =
        sentList.length === 1
          ? `Đã gửi "${effBook.name}"${verTag} đến ${sentList[0]}. ${payload?.note || ''}`.trim()
          : `Đã gửi "${effBook.name}"${verTag} tới ${sentList.length}/${uniqueEmails.length} email.${failedList.length > 0 ? ` (${failedList.length} email lỗi)` : ''}`;
      onShowToast('success', 'Đã gửi email thành công', summaryMsg);
      setIsShareEmailModalOpen(false);
      setTargetColleagueEmail('');
      setShareEmailMessage('');
      setSelectedBookForEmail(null);
    } catch (err: any) {
      onShowToast('error', 'Gửi email thất bại', err?.message || 'Không thể gửi email qua SMTP.');
    }
  };

  return {
    inspectingBook,
    setInspectingBook,
    inspectingChunks,
    inspectingChunkItems,
    isFetchingChunks,
    isReprocessingFont,
    reprocessProgress,
    previewDocumentFile,
    setPreviewDocumentFile,
    isShareEmailModalOpen,
    setIsShareEmailModalOpen,
    selectedBookForEmail,
    setSelectedBookForEmail,
    targetColleagueEmail,
    setTargetColleagueEmail,
    shareEmailMessage,
    setShareEmailMessage,
    handleToggleShare,
    handleUseBook,
    handleInspectChunks,
    handleReprocessFont,
    handleViewOriginalDocument,
    handleSendDirectEmailShare,
  };
}
