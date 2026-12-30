import { useCallback, useEffect, useState } from 'react';
import { BloomLevel, Question, QuestionStatus, ScreenId, UserProfile } from '../../types';
import { isOmrScannableQuestion, partitionExamQuestions } from '../../utils/examPartitionUtils';
import apiClient, { API_BASE } from '../../services/apiClient';
import { runCommand } from '../../services/quantaCommandRegistry';
import { canDownloadTextbookDoc, isDocumentStaffRole } from '../../utils/docDownloadPolicy';
import { normalizeVietnameseLegacyFont } from '../../utils/vietnameseFontUtils';
import { normalizeGeneratedQuestion } from '../../utils/questionNormalizer';
import { applyNormalizedQuestionPatch } from '../../utils/questionPatchNormalizer';
import { useQuantaAction } from '../../hooks/useQuantaAction';
import { GenAuditState } from './reviewConstants';

interface UseReviewWorkspaceStateParams {
  questions: Question[];
  onUpdateQuestion: (updated: Question) => void;
  onNavigate: (screen: ScreenId) => void;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
  currentUser?: UserProfile | null;
  onLoadQuestions?: (questions: Question[]) => void;
  isEditing: boolean;
  isEditingRef?: React.MutableRefObject<boolean>;
  setIsEditing: (v: boolean) => void;
}

export function useReviewWorkspaceState({
  questions, onUpdateQuestion, onNavigate, onShowToast, currentUser, onLoadQuestions, isEditing, isEditingRef, setIsEditing,
}: UseReviewWorkspaceStateParams) {
  const [selectedId, setSelectedId] = useState<string>(questions[0]?.id || '');
  const [filterStatus, setFilterStatus] = useState<'all' | 'flagged' | QuestionStatus>('all');
  const [filterPart, setFilterPart] = useState<'all' | 'omr' | 'written'>('all');
  const [filterBloom, setFilterBloom] = useState<'all' | BloomLevel>('all');
  const [isDocSplitExpanded, setIsDocSplitExpanded] = useState(false);
  const [isFullscreenSplit, setIsFullscreenSplit] = useState(false);
  const [resolvedDocIdsByName, setResolvedDocIdsByName] = useState<Record<string, string>>({});
  const [isGeneratingMissing, setIsGeneratingMissing] = useState(false);
  const [evidenceCache, setEvidenceCache] = useState<Record<string, { text: string; pageNumber?: number | string; documentId?: string; chapter?: string }>>({});
  const [evidenceLoading, setEvidenceLoading] = useState(false);
  const [docPreviewModal, setDocPreviewModal] = useState<{
    isOpen: boolean;
    fileUrl: string;
    fileName: string;
    initialPage?: number;
    allowDownload?: boolean;
  }>({ isOpen: false, fileUrl: '', fileName: '' });
  const [genAudit, setGenAudit] = useState<GenAuditState | null>(() => {
    try {
      const raw = sessionStorage.getItem('quizgen_last_gen_audit');
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  });

  useEffect(() => {
    if ((!questions || questions.length === 0) && onLoadQuestions && currentUser?.id) {
      try {
        const uid = currentUser.id;
        const raw = localStorage.getItem(`quizgen_pending_review_questions_${uid}`) || sessionStorage.getItem(`quizgen_pending_review_questions_${uid}`) || localStorage.getItem(`quizgen_questions_${uid}`);
        const loaded = raw ? JSON.parse(raw) : null;
        if (Array.isArray(loaded) && loaded.length > 0) onLoadQuestions(loaded);
      } catch {}
    }
  }, [questions?.length, onLoadQuestions, currentUser?.id]);

  const partitionedAll = partitionExamQuestions(questions);
  const filteredQuestions = partitionedAll.orderedQuestions.filter((q) => {
    const matchStatus = filterStatus === 'all' ? true
      : filterStatus === 'flagged' ? Boolean(q.isFallback || q.needsReview || q.criticStatus === 'warning' || q.criticStatus === 'fallback_warning')
      : q.status === filterStatus;
    const matchBloom = filterBloom === 'all' || q.bloomLevel === filterBloom;
    const isOmr = isOmrScannableQuestion(q);
    return matchStatus && matchBloom && (filterPart === 'all' ? true : filterPart === 'omr' ? isOmr : !isOmr);
  });

  const activeQuestion =
    filteredQuestions.find((q) => q.id === selectedId) ||
    filteredQuestions[0] ||
    questions.find((q) => q.id === selectedId) ||
    questions[0];

  useEffect(() => {
    const cid = activeQuestion?.sourceChunkId?.trim();
    const cidLower = (cid || '').toLowerCase();
    const isSynthetic =
      !cid ||
      ['none', 'null', 'undefined', 'manual-studio', 'manual', 'local', 'chunk-1', 'chunk-2', 'chunk-3', 'chunk-nlp-215', 'chunk-micro-42', 'chunk-rag-218', 'chunk-cobb-78', 'chunk-opt-94'].includes(cidLower) ||
      cidLower.startsWith('chunk-quanta-');
    const needsCheck = Boolean(activeQuestion && cid && !isSynthetic && !evidenceCache[cid]?.documentId);
    if (!activeQuestion || isSynthetic || (!needsCheck && (activeQuestion.sourceEvidence || evidenceCache[cid]))) return;

    let cancelled = false;
    setEvidenceLoading(true);
    void (async () => {
      try {
        let res = await apiClient.fetch(`${API_BASE}/rag/chunks/${encodeURIComponent(cid)}`, { headers: { 'X-Quanta-Silent': '1' } });
        if (!res.ok) res = await apiClient.fetch(`${API_BASE}/chunks/${encodeURIComponent(cid)}`, { headers: { 'X-Quanta-Silent': '1' } });
        if (res.ok) {
          const data = await res.json();
          const txt = data?.text || data?.textSnippet || data?.text_snippet || '';
          const docIdVal = data?.documentId ?? data?.document_id;
          const pageVal = data?.pageNumber ?? data?.page_number;
          if (!cancelled && (txt || docIdVal || pageVal !== undefined)) {
            setEvidenceCache((prev) => ({
              ...prev,
              [cid]: { text: String(txt), pageNumber: pageVal, documentId: docIdVal, chapter: data?.chapter },
            }));
          }
        }
      } catch {
      } finally {
        if (!cancelled) setEvidenceLoading(false);
      }
    })();
    return () => { cancelled = true; };
  }, [activeQuestion?.id, activeQuestion?.sourceChunkId, activeQuestion?.sourceEvidence, evidenceCache]);

  useEffect(() => {
    if (!isFullscreenSplit) return;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const onKeyDown = (ev: KeyboardEvent) => { if (ev.key === 'Escape') setIsFullscreenSplit(false); };
    window.addEventListener('keydown', onKeyDown);
    return () => { document.body.style.overflow = prevOverflow; window.removeEventListener('keydown', onKeyDown); };
  }, [isFullscreenSplit]);

  useEffect(() => {
    if ((!isDocSplitExpanded && !isFullscreenSplit) || !activeQuestion) return;
    const cachedDocId = activeQuestion.documentId || evidenceCache[activeQuestion.sourceChunkId]?.documentId;
    const tName = normalizeVietnameseLegacyFont(activeQuestion.textbookName || '').toLowerCase().trim();
    if (cachedDocId || !tName || resolvedDocIdsByName[tName]) return;
    let cancelled = false;
    apiClient.fetch(`${API_BASE}/documents/documents`)
      .then((res) => (res.ok ? res.json() : null))
      .then((list) => {
        if (cancelled || !list) return;
        const docs = Array.isArray(list) ? list : list?.documents || [];
        const found = docs.find((d: any) => {
          const dn = normalizeVietnameseLegacyFont(String(d?.name || d?.fileName || '')).toLowerCase().trim();
          return dn === tName || (tName && (dn.includes(tName) || tName.includes(dn)));
        });
        if (found?.id) setResolvedDocIdsByName((prev) => ({ ...prev, [tName]: String(found.id) }));
      })
      .catch(() => {});
    return () => { cancelled = true; };
  }, [isDocSplitExpanded, isFullscreenSplit, activeQuestion, evidenceCache, resolvedDocIdsByName]);

  const handleOpenSourceDocument = async () => {
    if (!activeQuestion) return;
    const cached = evidenceCache[activeQuestion.sourceChunkId];
    let targetDocId = cached?.documentId || activeQuestion.documentId || '';
    let resolvedFileName = activeQuestion.textbookName || 'Giaotrinh.pdf';
    const targetPage = Number(cached?.pageNumber || activeQuestion.pageNumber || 1) || 1;
    let docMeta: { isOwner?: boolean; userId?: string } | null = null;
    if (!targetDocId) {
      try {
        const res = await apiClient.fetch(`${API_BASE}/documents/documents`);
        if (res.ok) {
          const list = await res.json();
          const docs = Array.isArray(list) ? list : list?.documents || [];
          const tName = normalizeVietnameseLegacyFont(activeQuestion.textbookName || '').toLowerCase().trim();
          const found = docs.find((d: any) => {
            const dn = normalizeVietnameseLegacyFont(String(d?.name || d?.fileName || '')).toLowerCase().trim();
            return dn === tName || (tName && (dn.includes(tName) || tName.includes(dn)));
          });
          if (found?.id) {
            targetDocId = String(found.id);
            if (found.name || found.fileName) {
              resolvedFileName = String(found.name || found.fileName);
            }
            docMeta = {
              isOwner: typeof found.isOwner === 'boolean' ? found.isOwner : undefined,
              userId: found.userId || found.user_id,
            };
          }
        }
      } catch {}
    }
    if (!targetDocId) {
      onShowToast('warning', 'Chưa liên kết được tệp gốc', `Không tìm thấy ID giáo trình "${activeQuestion.textbookName}" trong kho tài liệu để mở tự động.`);
      return;
    }
    let allowDownload = isDocumentStaffRole(currentUser?.role);
    if (!docMeta || !resolvedFileName.includes('.')) {
      try {
        const dRes = await apiClient.fetch(`${API_BASE}/documents/documents/${encodeURIComponent(targetDocId)}`);
        if (dRes.ok) {
          const dJson = await dRes.json();
          if (dJson?.name) {
            resolvedFileName = String(dJson.name);
          }
          if (!docMeta) {
            docMeta = {
              isOwner: typeof dJson?.isOwner === 'boolean' ? dJson.isOwner : undefined,
              userId: dJson?.userId || dJson?.user_id,
            };
          }
        }
      } catch {}
    }
    if (!allowDownload) {
      allowDownload = canDownloadTextbookDoc(docMeta, currentUser);
    }
    setDocPreviewModal({
      isOpen: true,
      fileUrl: `${API_BASE}/documents/documents/${encodeURIComponent(targetDocId)}/stream`,
      fileName: resolvedFileName,
      initialPage: targetPage,
      allowDownload,
    });
  };

  const handleStatusChange = useCallback((status: QuestionStatus) => {
    if (!activeQuestion) return;
    const isLastPending = status === 'approved' && activeQuestion.status === 'pending' && questions.filter((q) => q.id !== activeQuestion.id && q.status === 'pending').length === 0;
    onUpdateQuestion({ ...activeQuestion, status });
    if (isLastPending) {
      onShowToast('success', 'Hoàn tất kiểm duyệt câu cuối cùng', 'Toàn bộ câu hỏi đã được chốt. Đang chuyển sang Bước 4 để xuất đề.');
      onNavigate('bank');
      return;
    }
    if (status === 'approved') onShowToast('success', 'Đã chốt câu hỏi vào Ngân hàng Đề', `Câu hỏi thuộc "${activeQuestion.chapter}" đã sẵn sàng để đóng gói đề thi.`);
    else if (status === 'rejected') onShowToast('warning', 'Đã đánh dấu loại bỏ câu hỏi', `Câu hỏi thuộc "${activeQuestion.chapter}" đã được loại khỏi bộ đề.`);

    const currentIndex = filteredQuestions.findIndex((q) => q.id === activeQuestion.id);
    if (currentIndex >= 0 && currentIndex < filteredQuestions.length - 1) setSelectedId(filteredQuestions[currentIndex + 1].id);
    else {
      const nextPending = filteredQuestions.find((q) => q.id !== activeQuestion.id && q.status === 'pending');
      if (nextPending) setSelectedId(nextPending.id);
    }
  }, [activeQuestion, filteredQuestions, questions, onUpdateQuestion, onShowToast, onNavigate]);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      const targetEl = e.target as HTMLElement | null;
      const tag = targetEl?.tagName;
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || targetEl?.isContentEditable || isEditing || isEditingRef?.current) return;
      if (e.key === 'a' || e.key === 'A') { e.preventDefault(); handleStatusChange('approved'); }
      else if (e.key === 'r' || e.key === 'R') { e.preventDefault(); handleStatusChange('rejected'); }
      else if (e.key === 'e' || e.key === 'E') { e.preventDefault(); setIsEditing(true); }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [handleStatusChange, isEditing, isEditingRef, setIsEditing]);

  useQuantaAction('FILTER_QUESTIONS', (payload) => {
    if (!payload) return;
    if (payload.status) setFilterStatus(payload.status);
    if (payload.bloomLevel) setFilterBloom(payload.bloomLevel);
    onShowToast('info', 'Quanta Bàn tay ảo', `Đã lọc danh sách câu hỏi: Bloom ${payload.bloomLevel || 'Tất cả'}, Trạng thái ${payload.status || 'Tất cả'}`);
  }, [onShowToast]);

  useQuantaAction('SELECT_QUESTION', (payload) => {
    const qId = typeof payload === 'string' ? payload : payload?.id || payload?.questionId;
    if (qId && questions.some((q) => q.id === qId)) {
      setSelectedId(qId);
      onShowToast('info', 'Quanta Bàn tay ảo', `Đã chuyển vùng chọn sang câu hỏi [${qId}].`);
    }
  }, [questions, onShowToast]);

  useQuantaAction('UPDATE_QUESTION', (payload) => {
    if (!payload) return;
    const targetId = payload.id || payload.questionId || activeQuestion?.id;
    const current = questions.find((q) => q.id === targetId);
    if (current) {
      onUpdateQuestion(applyNormalizedQuestionPatch(current, payload));
      onShowToast('success', 'Quanta Bàn tay ảo', `Đã cập nhật nội dung câu hỏi [${targetId}] trên giao diện.`);
    }
  }, [questions, activeQuestion, onUpdateQuestion, onShowToast]);

  const handleGenerateMissingQuestions = async () => {
    if (!genAudit || isGeneratingMissing || !onLoadQuestions) return;
    const missing = Math.max(0, (genAudit.requestedCount || 0) - questions.length);
    if (missing <= 0) return;
    let lastReq: any = null;
    try { const rawReq = sessionStorage.getItem('quizgen_last_gen_request'); if (rawReq) lastReq = JSON.parse(rawReq); } catch {}
    const refBookName = lastReq?.documentName || questions[0]?.textbookName || '';
    const normalizedRefName = normalizeVietnameseLegacyFont(refBookName).toLowerCase().trim();
    const refDocId = lastReq?.documentId || questions.find((q) => q.documentId)?.documentId || (normalizedRefName ? resolvedDocIdsByName[normalizedRefName] : '') || '';
    if (!refDocId) {
      onShowToast('warning', 'Thiếu thông tin giáo trình', 'Đang chuyển về Bước 2 để Thầy/Cô chọn lại giáo trình sinh bổ sung.');
      onNavigate('generate');
      return;
    }
    setIsGeneratingMissing(true);
    try {
      const half = Math.floor(missing / 2);
      const bloomMatrix = { nhanBiet: half, thongHieu: missing - half, vanDung: 0, phanTich: 0 };
      const chapters = Array.isArray(lastReq?.chapters) && lastReq.chapters.length > 0 ? lastReq.chapters : Array.from(new Set(questions.map((q) => q.chapter).filter(Boolean)));
      const genRes = await runCommand('exam.generate', {
        mode: 'api', action: 'regenerate_question',
        payload: {
          documentId: refDocId, document_id: refDocId,
          documentIds: Array.isArray(lastReq?.documentIds) && lastReq.documentIds.length > 0 ? lastReq.documentIds : [refDocId],
          document_name: refBookName, documentName: refBookName, chapters,
          bloomMatrix, bloom_matrix: bloomMatrix, domain: lastReq?.domain || genAudit.effectiveDomain || 'auto',
          pedagogicalPrompt: lastReq?.pedagogicalPrompt || `Sinh bổ sung ${missing} câu mới không trùng các câu đã có.`,
        },
        skipVisual: true, skipNavigate: true, silentSync: true,
      });
      if (!genRes.ok) throw new Error(genRes.data?.errorText || genRes.error || `HTTP ${genRes.data?.httpStatus || 500}`);
      const data = genRes.data?.payload;
      const rawNew: any[] = Array.isArray(data) ? data : Array.isArray(data?.questions) ? data.questions : [];
      if (rawNew.length === 0) throw new Error('Không sinh thêm được câu hỏi mới từ ngữ cảnh này.');
      const existingIds = new Set(questions.map((q) => String(q.id || '')));
      const stamp = Date.now().toString(36);
      const mappedExtra = rawNew.slice(0, missing).map((item, idx) => {
        const normalized = normalizeGeneratedQuestion(item, refBookName, lastReq?.defaultChapter || chapters[0] || 'Chương tổng hợp', questions.length + idx);
        const rawId = String(normalized.id || `q-${stamp}-${idx}`);
        const uniqueId = existingIds.has(rawId) ? `${rawId}-ext-${stamp}-${idx}` : rawId;
        existingIds.add(uniqueId);
        return { ...normalized, id: uniqueId, documentId: normalized.documentId || refDocId };
      });
      const merged = [...questions, ...mappedExtra];
      onLoadQuestions(merged);
      const nextAudit = { ...genAudit, generatedCount: merged.length };
      setGenAudit(nextAudit);
      try { sessionStorage.setItem('quizgen_last_gen_audit', JSON.stringify(nextAudit)); } catch {}
      onShowToast('success', 'Đã sinh bổ sung câu hỏi', `Đã thêm ${mappedExtra.length} câu mới (Tổng: ${merged.length}/${genAudit.requestedCount} câu).`);
    } catch (err: any) {
      onShowToast('error', 'Sinh bổ sung thất bại', err?.message || 'Không thể gọi AI sinh thêm câu hỏi.');
    } finally {
      setIsGeneratingMissing(false);
    }
  };

  const resetFilters = () => { setFilterStatus('all'); setFilterBloom('all'); setFilterPart('all'); };

  return {
    selectedId, setSelectedId, filterStatus, setFilterStatus, filterPart, setFilterPart,
    filterBloom, setFilterBloom, isDocSplitExpanded, setIsDocSplitExpanded,
    isFullscreenSplit, setIsFullscreenSplit, resolvedDocIdsByName, isGeneratingMissing,
    evidenceCache, evidenceLoading, docPreviewModal, setDocPreviewModal,
    genAudit, setGenAudit, partitionedAll, filteredQuestions, activeQuestion,
    handleOpenSourceDocument, handleStatusChange, handleGenerateMissingQuestions, resetFilters,
  };
}
