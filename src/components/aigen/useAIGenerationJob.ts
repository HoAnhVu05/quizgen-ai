import { useCallback, useEffect, useRef, useState } from 'react';
import { Question, ScreenId, UserProfile } from '../../types';
import { BloomRatioPct, ExamBlueprint } from '../../types/examBlueprint';
import apiClient from '../../services/apiClient';
import { runCommand } from '../../services/quantaCommandRegistry';
import { normalizeGeneratedQuestion } from '../../utils/questionNormalizer';
import { partitionExamQuestions } from '../../utils/examPartitionUtils';
import { evaluateGenerationCountOutcome, normalizeExamGenerateConfig } from '../../utils/examGenerationCounts';
import { BloomDistribution, DocumentItem, GenerationHistoryRecord, GenerationPreset } from './aigenTypes';
import { buildCustomBlueprintFromSpec } from './blueprintSpecBuilder';
import { generateDraftQuestions } from './fallbackDraftGenerator';
import {
  extractGenHttpError, fetchDocumentChaptersFallback, fetchResumableJobStatus,
  normalizeResumedJobQuestions, persistActiveExamMeta, pollAsyncGenerationJob,
  resolveEffectiveBloomRatioPct, scaleBloomToTotal,
} from './aigenJobHelpers';

interface PendingQuantaGenConfig {
  bookId?: string; bookName?: string; chapter?: string; bloomDistribution?: BloomDistribution;
  pedagogicalPrompt?: string; blueprint?: ExamBlueprint; domain?: string; expiresAt: number;
}

interface UseAIGenerationJobParams {
  apiBase: string; currentUser?: UserProfile | null;
  selectedBook: string; selectedBooks: string[]; selectedDocument: DocumentItem | null;
  documents: DocumentItem[]; myDocuments: DocumentItem[]; sharedDocuments: DocumentItem[];
  selectedChapters: string[]; setSelectedChapters: React.Dispatch<React.SetStateAction<string[]>>;
  chaptersByDocument: Record<string, string[]>; setChaptersByDocument: React.Dispatch<React.SetStateAction<Record<string, string[]>>>;
  bloomDistribution: BloomDistribution; setBloomDistribution: React.Dispatch<React.SetStateAction<BloomDistribution>>;
  defaultBloomRatio: BloomRatioPct; pedagogicalPrompt: string; selectedDomain: string; activePreset: GenerationPreset;
  blueprint: ExamBlueprint; isCustomBlueprint: boolean; setIsCustomBlueprint: React.Dispatch<React.SetStateAction<boolean>>;
  pendingQuantaGenConfigRef: React.MutableRefObject<PendingQuantaGenConfig | null>;
  saveHistoryRecord: (record: GenerationHistoryRecord) => void;
  onGenerateSuccess: (newQuestions?: Question[], targetScreen?: ScreenId, opts?: { append?: boolean }) => void;
  onNavigate: (screen: ScreenId) => void;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
}

export function useAIGenerationJob(p: UseAIGenerationJobParams) {
  const activeJobStorageKey = `quizgen_aigen_active_job_${p.currentUser?.id || 'guest'}`;
  const activeAbortRef = useRef<AbortController | null>(null);
  const abortReasonRef = useRef<'user_cancelled' | 'unmounted' | 'timeout' | null>(null);
  const activeJobIdRef = useRef<string | null>(null);
  const isGeneratingRef = useRef(false);
  const generationRunSeqRef = useRef<number>(0);
  const activeTimersRef = useRef<{ timeoutId?: any; progressTimer?: any; stepTimer2?: any; stepTimer3?: any; navTimer?: any }>({});
  const readStoredJob = (key: string) => {
    try { const parsed = JSON.parse(sessionStorage.getItem(key) || 'null'); return parsed?.jobId ? parsed : null; } catch { return null; }
  };

  const [isGenerating, setIsGenerating] = useState(false);
  const [generationStep, setGenerationStep] = useState('');
  const [generationProgress, setGenerationProgress] = useState(0);
  const [generationError, setGenerationError] = useState<string | null>(null);
  const [resumableJob, setResumableJob] = useState<{ jobId: string; bookName: string; totalQuestions: number } | null>(() => readStoredJob(activeJobStorageKey));

  const clearActiveGenTimers = useCallback(() => {
    const t = activeTimersRef.current;
    if (t.timeoutId) clearTimeout(t.timeoutId);
    if (t.progressTimer) clearInterval(t.progressTimer);
    if (t.stepTimer2) clearTimeout(t.stepTimer2);
    if (t.stepTimer3) clearTimeout(t.stepTimer3);
    if (t.navTimer) clearTimeout(t.navTimer);
    activeTimersRef.current = {};
  }, []);

  useEffect(() => { setResumableJob(readStoredJob(activeJobStorageKey)); }, [activeJobStorageKey]);
  useEffect(() => () => {
    abortReasonRef.current = 'unmounted';
    isGeneratingRef.current = false;
    activeAbortRef.current?.abort('unmounted');
    clearActiveGenTimers();
  }, [clearActiveGenTimers]);

  const handleStartGenerate = async (quantaOverride?: any) => {
    if (isGeneratingRef.current) return;
    const pendingCfg =
      p.pendingQuantaGenConfigRef.current && p.pendingQuantaGenConfigRef.current.expiresAt > Date.now()
        ? p.pendingQuantaGenConfigRef.current
        : null;
    p.pendingQuantaGenConfigRef.current = null;
    const overrideObj = quantaOverride && typeof quantaOverride === 'object' ? quantaOverride : null;
    const effBookId = String(overrideObj?.bookId || pendingCfg?.bookId || p.selectedBook || '').trim();
    const effBookIds = effBookId ? [effBookId, ...p.selectedBooks.filter((b) => b !== effBookId)] : p.selectedBooks;

    const overrideNormCounts = overrideObj
      ? normalizeExamGenerateConfig({
          questionCount: overrideObj.questionCount, mcqCount: overrideObj.mcqCount, essayCount: overrideObj.essayCount,
          trueFalseCount: overrideObj.trueFalseCount, shortAnswerCount: overrideObj.shortAnswerCount, matchingCount: overrideObj.matchingCount,
          sections: overrideObj.sections, bloomRatio: overrideObj.bloomRatio,
          staleCustomBlueprintTotal: p.isCustomBlueprint ? (p.blueprint.sections || []).reduce((acc, s) => acc + Number(s?.totalQuestions || 0), 0) : 0,
        })
      : null;

    const rawBloomIn: BloomDistribution =
      overrideObj?.bloomDistribution ||
      pendingCfg?.bloomDistribution ||
      (overrideNormCounts?.hasExplicitCount ? overrideNormCounts.bloomDistribution : p.bloomDistribution);
    const rawBloomSum = (rawBloomIn.nhanBiet || 0) + (rawBloomIn.thongHieu || 0) + (rawBloomIn.vanDung || 0) + (rawBloomIn.phanTich || 0);
    const shouldAppend = Boolean(overrideObj?.appendMode);
    const effBloomRatioPct = resolveEffectiveBloomRatioPct(overrideObj?.bloomRatio, rawBloomIn, rawBloomSum, p.defaultBloomRatio);

    const effOverrideSpec =
      overrideObj && overrideNormCounts?.hasExplicitCount
        ? { ...overrideObj, mcqCount: overrideNormCounts.mcqCount, questionCount: overrideNormCounts.questionCount }
        : overrideObj;
    const effBlueprint =
      overrideObj?.blueprint ||
      pendingCfg?.blueprint ||
      buildCustomBlueprintFromSpec(
        effOverrideSpec,
        p.blueprint,
        effBloomRatioPct,
        Number(overrideNormCounts?.hasExplicitCount ? overrideNormCounts.questionCount : rawBloomSum || 0)
      ) ||
      (!overrideNormCounts?.shouldOverrideStaleBlueprint && p.isCustomBlueprint
        ? { ...p.blueprint, defaultBloomRatio: effBloomRatioPct }
        : undefined);

    if (overrideNormCounts?.hasExplicitCount && overrideNormCounts.shouldOverrideStaleBlueprint) {
      p.setIsCustomBlueprint(Boolean(effBlueprint?.isCustom));
      p.setBloomDistribution(rawBloomIn);
    }

    const bpSectionTotal = Array.isArray(effBlueprint?.sections)
      ? effBlueprint.sections.reduce((acc: number, s: any) => acc + Number(s?.totalQuestions || 0), 0)
      : 0;
    const effIsCustomBlueprint = Boolean(effBlueprint?.isCustom || (p.isCustomBlueprint && !overrideNormCounts?.shouldOverrideStaleBlueprint));
    const hasExplicitBloomOverride = Boolean(overrideObj?.bloomDistribution || pendingCfg?.bloomDistribution);
    const effBloom: BloomDistribution =
      effIsCustomBlueprint && bpSectionTotal > 0 && !hasExplicitBloomOverride
        ? scaleBloomToTotal(bpSectionTotal, effBlueprint?.defaultBloomRatio || effBloomRatioPct)
        : rawBloomSum > 0 ? rawBloomIn
        : bpSectionTotal > 0 ? scaleBloomToTotal(bpSectionTotal, effBlueprint?.defaultBloomRatio || p.defaultBloomRatio)
        : rawBloomIn;
    const effTotal = (effBloom.nhanBiet || 0) + (effBloom.thongHieu || 0) + (effBloom.vanDung || 0) + (effBloom.phanTich || 0);
    const expectedTotal = effIsCustomBlueprint && bpSectionTotal > 0 ? bpSectionTotal : effTotal;
    const effPrompt = String(overrideObj?.pedagogicalPrompt ?? pendingCfg?.pedagogicalPrompt ?? p.pedagogicalPrompt ?? '').trim();

    if (effTotal === 0) {
      setGenerationError('Tổng số lượng câu hỏi trong ma trận phải lớn hơn 0.');
      p.onShowToast('warning', 'Chưa cấu hình ma trận Bloom', 'Tổng số lượng câu hỏi trong ma trận phải lớn hơn 0.');
      return;
    }
    if (!effBookId) {
      setGenerationError('Vui lòng chọn ít nhất một giáo trình trước khi sinh câu hỏi.');
      p.onShowToast('warning', 'Chưa chọn giáo trình', 'Vui lòng chọn ít nhất một giáo trình trước khi sinh câu hỏi.');
      return;
    }

    let effChapters = Boolean(effBookId && p.selectedBook && effBookId !== p.selectedBook)
      ? [...(p.chaptersByDocument[effBookId] || [])]
      : [...p.selectedChapters];
    const overrideChap = String(overrideObj?.chapterTitle || pendingCfg?.chapter || '').trim();
    if (overrideChap && overrideChap !== 'Toàn bộ giáo trình') effChapters = [overrideChap];

    isGeneratingRef.current = true;
    generationRunSeqRef.current += 1;
    setIsGenerating(true);
    setGenerationError(null);
    setGenerationProgress(12);
    setGenerationStep('Đang đọc hiểu và trích xuất nội dung từ giáo trình môn học...');

    if (effChapters.length === 0 && effBookId) {
      const cachedCh = p.chaptersByDocument[effBookId];
      if (cachedCh?.length) effChapters = [...cachedCh];
      else {
        effChapters = await fetchDocumentChaptersFallback(p.apiBase, effBookId);
        p.setChaptersByDocument((prev) => ({ ...prev, [effBookId]: effChapters }));
      }
      p.setSelectedChapters(effChapters);
    }

    if (effChapters.length === 0) {
      isGeneratingRef.current = false;
      setIsGenerating(false);
      setGenerationError('Chưa chọn chương mục để sinh câu hỏi.');
      p.onShowToast('warning', 'Chưa chọn chương mục', 'Vui lòng chọn ít nhất 1 chương giáo trình để sinh câu hỏi.');
      return;
    }

    const matchedOverrideDoc = [...p.documents, ...p.myDocuments, ...p.sharedDocuments].find((d) => d.id === effBookId);
    const bookName = matchedOverrideDoc?.name || overrideObj?.bookName || pendingCfg?.bookName || p.selectedDocument?.name || 'Tài liệu đã chọn';
    const defaultChapter = effChapters[0] || 'Chương tổng hợp';

    const controller = new AbortController();
    abortReasonRef.current = null;
    activeAbortRef.current = controller;
    const timeoutId = setTimeout(() => { abortReasonRef.current = 'timeout'; controller.abort('timeout'); }, 300000);
    const progressTimer = setInterval(() => {
      setGenerationProgress((prev) => (prev < 30 ? prev + 4 : prev < 65 ? prev + 2 : prev < 88 ? prev + 1 : prev < 95 ? prev + 0.5 : prev));
    }, 1200);
    const stepTimer2 = setTimeout(() => setGenerationStep('Mô hình Quanta AI đang tổng hợp kiến thức và sinh câu hỏi theo Thang đo Bloom...'), 2500);
    const stepTimer3 = setTimeout(() => setGenerationStep('Kiểm tra minh chứng trích dẫn và đối soát phương án trả lời...'), 8000);
    activeTimersRef.current = { timeoutId, progressTimer, stepTimer2, stepTimer3 };

    try {
      const effDomain = String(overrideObj?.domain || pendingCfg?.domain || p.selectedDomain || 'auto').trim();
      const headers: Record<string, string> = { 'Content-Type': 'application/json' };
      const genCmdRes = await runCommand('exam.generate', {
        mode: 'api',
        action: 'generate_api',
        payload: {
          documentId: effBookId, document_id: effBookId,
          documentIds: effBookIds.length > 0 ? effBookIds : [effBookId],
          document_ids: effBookIds.length > 0 ? effBookIds : [effBookId],
          document_name: bookName, documentName: bookName,
          chapters: effChapters, bloomMatrix: effBloom, bloom_matrix: effBloom,
          pedagogicalPrompt: effPrompt, pedagogical_prompt: effPrompt,
          domain: effDomain || 'auto', blueprint: effBlueprint,
        },
        headers, signal: controller.signal, skipVisual: true, skipNavigate: true, silentSync: true,
      });

      if (!genCmdRes.ok) {
        if (genCmdRes.data?.isAborted || genCmdRes.status === 'aborted') throw new DOMException('Aborted', 'AbortError');
        if (genCmdRes.status === 'network_error') throw new TypeError(genCmdRes.error || 'Failed to fetch');
        clearActiveGenTimers();
        throw extractGenHttpError(genCmdRes);
      }

      let data = genCmdRes.data?.payload;
      if (data?.jobId && data?.status === 'processing' && !Array.isArray(data?.questions)) {
        const jobId = String(data.jobId);
        activeJobIdRef.current = jobId;
        try { sessionStorage.setItem(activeJobStorageKey, JSON.stringify({ jobId, bookName, totalQuestions: expectedTotal })); } catch {}
        setResumableJob({ jobId, bookName, totalQuestions: expectedTotal });
        data = await pollAsyncGenerationJob(p.apiBase, jobId, controller.signal, () => { abortReasonRef.current = 'user_cancelled'; });
      }

      clearActiveGenTimers();
      activeJobIdRef.current = null;
      activeAbortRef.current = null;
      try { sessionStorage.removeItem(activeJobStorageKey); } catch {}
      setResumableJob(null);
      setGenerationProgress(98);
      setGenerationStep('Hoàn tất! Đang chuyển dữ liệu câu hỏi sang Không gian Kiểm duyệt...');
      const rawQuestions: any[] = Array.isArray(data) ? data : Array.isArray(data?.questions) ? data.questions : [];
      if (rawQuestions.length === 0) throw new Error('Mô hình Gemini không trả về câu hỏi nào phù hợp.');

      const rawMapped = (expectedTotal > 0 && rawQuestions.length > expectedTotal ? rawQuestions.slice(0, expectedTotal) : rawQuestions).map((item, idx) => normalizeGeneratedQuestion(item, bookName, defaultChapter, idx));
      const mappedQuestions: Question[] = effIsCustomBlueprint ? partitionExamQuestions(rawMapped, effBlueprint?.examStandard || 'UNIVERSITY_ABCD').orderedQuestions : rawMapped;
      const countOutcome = evaluateGenerationCountOutcome(expectedTotal, mappedQuestions.length);

      try {
        const auditToStore = data?.generationAudit && typeof data.generationAudit === 'object' ? { ...data.generationAudit, ...(countOutcome.matched ? {} : { countMismatch: countOutcome }) } : !countOutcome.matched ? { countMismatch: countOutcome } : null;
        if (auditToStore) sessionStorage.setItem('quizgen_last_gen_audit', JSON.stringify(auditToStore));
        else sessionStorage.removeItem('quizgen_last_gen_audit');
        sessionStorage.setItem('quizgen_last_gen_request', JSON.stringify({ documentId: effBookId, documentIds: effBookIds.length > 0 ? effBookIds : [effBookId], documentName: bookName, chapters: effChapters, domain: data?.generationAudit?.effectiveDomain || effDomain || 'auto', pedagogicalPrompt: effPrompt.trim(), defaultChapter }));
      } catch {}

      p.saveHistoryRecord({
        id: `gen-${Date.now()}`, jobId: data?.jobId, documentId: effBookId, documentName: bookName, chapters: [...effChapters],
        bloomDistribution: { ...effBloom }, blueprint: effIsCustomBlueprint && effBlueprint ? { ...effBlueprint, defaultBloomRatio: effBlueprint.defaultBloomRatio || p.defaultBloomRatio } : undefined,
        isCustomBlueprint: effIsCustomBlueprint, domain: data?.generationAudit?.effectiveDomain || effDomain, pedagogicalPrompt: effPrompt.trim() || undefined,
        totalQuestions: mappedQuestions.length, questions: mappedQuestions, createdAt: new Date().toLocaleString('vi-VN'), status: 'success',
      });
      persistActiveExamMeta(p.currentUser?.id, bookName, p.activePreset, effIsCustomBlueprint, effBlueprint);

      setGenerationProgress(100);
      activeTimersRef.current.navTimer = setTimeout(() => {
        activeTimersRef.current.navTimer = undefined;
        isGeneratingRef.current = false;
        setIsGenerating(false);
        const fbCnt = Number(data?.generationAudit?.fallbackCount || 0);
        const flagCnt = Number(data?.generationAudit?.criticFlaggedCount || 0);
        if (!countOutcome.matched) p.onShowToast('warning', `Số câu lệch yêu cầu (${countOutcome.actual}/${countOutcome.requested} câu)`, countOutcome.warningMessage);
        else if (fbCnt > 0 || flagCnt > 0) p.onShowToast('warning', `Đã sinh ${mappedQuestions.length} câu — Có ${flagCnt} câu cần rà soát`, fbCnt > 0 ? `Phát hiện ${fbCnt} câu mẫu Fallback.` : `Bộ kiểm tra gắn cờ ${flagCnt} câu cần rà soát.`);
        else p.onShowToast('success', 'Sinh câu hỏi AI hoàn tất!', `Đã khởi tạo xong ${mappedQuestions.length} câu hỏi từ Quanta AI.`);
        if (effBookId) void runCommand('exam.generate', { action: 'increment_usage', documentId: effBookId, skipVisual: true, skipNavigate: true, silentSync: true }).catch(() => {});
        p.onGenerateSuccess(mappedQuestions, undefined, shouldAppend ? { append: true } : undefined);
        p.onNavigate('review');
      }, 500);
    } catch (err: any) {
      clearActiveGenTimers();
      isGeneratingRef.current = false;
      const abortReason = abortReasonRef.current;
      activeAbortRef.current = null;
      abortReasonRef.current = null;
      const isCancelledAbort =
        abortReason === 'user_cancelled' ||
        abortReason === 'unmounted' ||
        (err?.name === 'AbortError' && abortReason !== 'timeout');
      if (isCancelledAbort) {
        setIsGenerating(false);
        return;
      }
      const isNetworkErr = err.name === 'TypeError' || /fetch|network/i.test(String(err.message || ''));
      const msg = err.name === 'AbortError' && abortReason === 'timeout'
        ? 'Yêu cầu sinh câu hỏi quá thời gian chờ (Timeout > 5 phút). Vui lòng thử giảm số lượng câu.'
        : isNetworkErr ? 'Không thể kết nối đến máy chủ AI Gateway.' : err.message || 'Lỗi không xác định khi gọi AI Service.';
      setIsGenerating(false);
      setGenerationError(msg);
      p.onShowToast(isNetworkErr ? 'warning' : 'error', isNetworkErr ? 'Backend AI Gateway đang ngoại tuyến' : err?.isQuotaExceeded ? 'Đã hết hạn mức Token AI' : 'Sinh câu hỏi AI thất bại', msg);
    }
  };

  const handleCancelJob = () => {
    const jid = activeJobIdRef.current || resumableJob?.jobId;
    abortReasonRef.current = 'user_cancelled';
    activeAbortRef.current?.abort('user_cancelled');
    clearActiveGenTimers();
    isGeneratingRef.current = false;
    activeJobIdRef.current = null;
    setResumableJob(null);
    try { sessionStorage.removeItem(activeJobStorageKey); } catch {}
    if (jid) void apiClient.fetch(`${p.apiBase}/ai/jobs/${encodeURIComponent(jid)}/cancel`, { method: 'POST' }).catch(() => {});
    setIsGenerating(false);
    setGenerationError(null);
    p.onShowToast('info', 'Đã hủy sinh đề', 'Đã dừng theo dõi và gửi yêu cầu hủy tác vụ sinh câu hỏi.');
  };

  const handleCloseModal = () => {
    abortReasonRef.current = 'user_cancelled';
    activeAbortRef.current?.abort('user_cancelled');
    clearActiveGenTimers();
    isGeneratingRef.current = false;
    activeJobIdRef.current = null;
    setIsGenerating(false);
    setGenerationError(null);
  };

  const handleResumeJob = async () => {
    if (!resumableJob || isGeneratingRef.current) return;
    isGeneratingRef.current = true;
    setIsGenerating(true);
    setGenerationError(null);
    setGenerationStep('Đang khôi phục tiến trình sinh đề...');
    setGenerationProgress(60);
    try {
      const status = await fetchResumableJobStatus(p.apiBase, resumableJob.jobId);
      if (status.kind === 'completed') {
        const normalized = normalizeResumedJobQuestions(status.questions, resumableJob.bookName, p.selectedChapters[0] || 'Chương tổng hợp');
        try { sessionStorage.removeItem(activeJobStorageKey); } catch {}
        if (normalized.length > 0) {
          p.saveHistoryRecord({
            id: `gen-${Date.now()}`, jobId: resumableJob.jobId, documentId: p.selectedBook, documentName: resumableJob.bookName,
            chapters: [...p.selectedChapters], bloomDistribution: { ...p.bloomDistribution }, totalQuestions: normalized.length,
            questions: normalized, createdAt: new Date().toLocaleString('vi-VN'), status: 'success',
          });
        }
        setResumableJob(null);
        isGeneratingRef.current = false;
        setIsGenerating(false);
        p.onGenerateSuccess(normalized);
        p.onNavigate('review');
        return;
      }
      if (status.kind === 'ended') {
        try { sessionStorage.removeItem(activeJobStorageKey); } catch {}
        setResumableJob(null);
        isGeneratingRef.current = false;
        setIsGenerating(false);
        setGenerationError(status.errorMessage);
        return;
      }
      setGenerationStep('Tác vụ vẫn đang xử lý trên máy chủ — bấm lại sau ít giây...');
      isGeneratingRef.current = false;
      setIsGenerating(false);
    } catch (e: any) {
      isGeneratingRef.current = false;
      setIsGenerating(false);
      p.onShowToast('error', 'Không thể khôi phục tiến trình', e?.message || 'Vui lòng thử lại.');
    }
  };

  const handleUseFallbackQuestions = () => {
    setIsGenerating(false);
    setGenerationError(null);
    const bookName = p.selectedDocument?.name || 'Tài liệu đã chọn';
    const fallbackQuestions = generateDraftQuestions(bookName, p.selectedChapters, p.bloomDistribution, p.isCustomBlueprint ? p.blueprint : null);
    p.saveHistoryRecord({
      id: `gen-fb-${Date.now()}`, documentId: p.selectedBook, documentName: bookName, chapters: [...p.selectedChapters],
      bloomDistribution: { ...p.bloomDistribution }, totalQuestions: fallbackQuestions.length, questions: fallbackQuestions,
      createdAt: new Date().toLocaleString('vi-VN'), status: 'success',
    });
    p.onShowToast('warning', 'Đã nạp dữ liệu mẫu [DEMO]', `Đã nạp ${fallbackQuestions.length} câu hỏi mẫu dự phòng để trải nghiệm giao diện.`);
    p.onGenerateSuccess(fallbackQuestions);
    p.onNavigate('review');
  };

  return {
    isGenerating, generationStep, generationProgress, generationError, resumableJob,
    generationRunSeq: generationRunSeqRef.current,
    handleStartGenerate, handleCancelJob, handleCloseModal, handleResumeJob, handleUseFallbackQuestions,
  };
}
