import apiClient from '../../services/apiClient';
import { Question } from '../../types';
import { normalizeGeneratedQuestion } from '../../utils/questionNormalizer';
import { normalizeVietnameseLegacyFont } from '../../utils/vietnameseFontUtils';
import { BloomRatioPct, ExamBlueprint } from '../../types/examBlueprint';
import { BloomDistribution, GenerationPreset } from './aigenTypes';

export function allocateBloomByRatio(total: number, weights: BloomDistribution): BloomDistribution {
  const safeTotal = Math.max(0, Math.round(Number(total) || 0));
  if (safeTotal === 0) return { nhanBiet: 0, thongHieu: 0, vanDung: 0, phanTich: 0 };
  const keys: (keyof BloomDistribution)[] = ['nhanBiet', 'thongHieu', 'vanDung', 'phanTich'];
  const cleanWeights: Record<keyof BloomDistribution, number> = {
    nhanBiet: Math.max(0, Number(weights?.nhanBiet || 0)),
    thongHieu: Math.max(0, Number(weights?.thongHieu || 0)),
    vanDung: Math.max(0, Number(weights?.vanDung || 0)),
    phanTich: Math.max(0, Number(weights?.phanTich || 0)),
  };
  const nonZero = keys.filter((k) => cleanWeights[k] > 0);
  const activeKeys = nonZero.length > 0 ? nonZero : keys;
  const effWeights: Record<keyof BloomDistribution, number> =
    nonZero.length > 0 ? cleanWeights : { nhanBiet: 1, thongHieu: 1, vanDung: 1, phanTich: 1 };
  const weightSum = activeKeys.reduce((acc, k) => acc + effWeights[k], 0) || activeKeys.length;
  const exact: Record<keyof BloomDistribution, number> = { nhanBiet: 0, thongHieu: 0, vanDung: 0, phanTich: 0 };
  const floored: BloomDistribution = { nhanBiet: 0, thongHieu: 0, vanDung: 0, phanTich: 0 };
  for (const k of activeKeys) {
    exact[k] = (effWeights[k] / weightSum) * safeTotal;
    floored[k] = Math.floor(exact[k]);
  }
  let rem = safeTotal - (floored.nhanBiet + floored.thongHieu + floored.vanDung + floored.phanTich);
  const ranked = [...activeKeys].sort((a, b) => (exact[b] - floored[b]) - (exact[a] - floored[a]));
  for (let i = 0; i < ranked.length && rem > 0; i += 1) {
    floored[ranked[i]] += 1;
    rem -= 1;
  }
  return floored;
}

export function normalizeResumedJobQuestions(
  rawQuestions: any[],
  bookName: string,
  defaultChapter: string
): Question[] {
  return (Array.isArray(rawQuestions) ? rawQuestions : []).map((item, idx) => {
    const q = normalizeGeneratedQuestion(item, bookName, defaultChapter, idx);
    if (q.answerMode === 'MCQ_OMR' && Array.isArray(q.options) && q.options.length > 0) {
      const correctIds = new Set(
        Array.isArray(q.correctAnswerIds) && q.correctAnswerIds.length > 0
          ? q.correctAnswerIds
          : q.correctAnswerId
          ? [q.correctAnswerId]
          : []
      );
      if (correctIds.size > 0) {
        return { ...q, options: q.options.map((o) => ({ ...o, isCorrect: correctIds.has(o.id) })) };
      }
    }
    return q;
  });
}

export function extractGenHttpError(genCmdRes: any): Error {
  const httpStatus = Number(genCmdRes.data?.httpStatus || 500);
  const errorData = genCmdRes.data?.errorBody;
  const errorDetail =
    typeof errorData?.detail === 'object'
      ? errorData.detail.message || ''
      : errorData?.detail || errorData?.message || genCmdRes.data?.errorText || genCmdRes.error || '';
  const errorTip = typeof errorData?.detail === 'object' ? errorData.detail.tip || '' : '';
  const errorCode = typeof errorData?.detail === 'object' ? String(errorData.detail.code || '') : '';
  if (httpStatus === 429) {
    const err = new Error(
      errorTip ? `${errorDetail} (${errorTip})` : errorDetail || 'Đã vượt quá hạn mức gọi AI.'
    ) as Error & { isQuotaExceeded?: boolean };
    err.isQuotaExceeded = errorCode === 'TOKEN_QUOTA_EXCEEDED';
    return err;
  }
  if (httpStatus === 401 || httpStatus === 403) {
    return new Error(errorDetail || 'Phiên làm việc hết hạn hoặc không có quyền truy cập.');
  }
  if (httpStatus === 503) {
    return new Error(errorDetail || 'AI Service hiện đang bận / ngoại tuyến. Vui lòng thử lại sau.');
  }
  return new Error(errorDetail || `AI Service báo lỗi (HTTP ${httpStatus})`);
}

export async function pollAsyncGenerationJob(
  apiBase: string,
  jobId: string,
  signal: AbortSignal,
  onCancelled: () => void
): Promise<any> {
  const pollStartedAt = Date.now();
  while (true) {
    if (signal.aborted) throw new DOMException('Aborted', 'AbortError');
    if (Date.now() - pollStartedAt > 295000) throw new Error('Quá thời gian chờ sinh đề AI (300 giây).');
    await new Promise<void>((resolve, reject) => {
      if (signal.aborted) {
        reject(new DOMException('Aborted', 'AbortError'));
        return;
      }
      const onAbort = () => {
        clearTimeout(sleepId);
        reject(new DOMException('Aborted', 'AbortError'));
      };
      const sleepId = setTimeout(() => {
        signal.removeEventListener('abort', onAbort);
        resolve();
      }, 2500);
      signal.addEventListener('abort', onAbort, { once: true });
    });
    const jobRes = await apiClient.fetch(`${apiBase}/ai/jobs/${encodeURIComponent(jobId)}`, {
      method: 'GET',
      headers: { 'X-Quanta-Silent': '1' },
      signal,
    });
    if (!jobRes.ok) {
      if (jobRes.status >= 400 && jobRes.status < 500) throw new Error(`HTTP ${jobRes.status}`);
      continue;
    }
    const jobData = await jobRes.json();
    if (jobData?.status === 'cancelled') {
      onCancelled();
      throw new DOMException('Aborted', 'AbortError');
    }
    if (jobData?.status === 'completed') {
      if (jobData?.result) return jobData.result;
      const qRes = await apiClient.fetch(`${apiBase}/ai/jobs/${encodeURIComponent(jobId)}/questions`, {
        method: 'GET',
        headers: { 'X-Quanta-Silent': '1' },
        signal,
      });
      if (qRes.ok) {
        const qJson = await qRes.json();
        if (Array.isArray(qJson?.questions)) {
          return { success: true, jobId, questions: qJson.questions, totalGenerated: qJson.questions.length };
        }
      }
      throw new Error('Tác vụ sinh đề hoàn tất nhưng không tìm thấy dữ liệu câu hỏi.');
    }
    if (jobData?.status === 'failed') {
      throw new Error(
        typeof jobData?.errorMessage === 'object'
          ? jobData.errorMessage?.message || JSON.stringify(jobData.errorMessage)
          : jobData?.errorMessage || 'Lỗi khi sinh câu hỏi AI.'
      );
    }
  }
}

export function persistActiveExamMeta(
  userId: string | undefined,
  bookName: string,
  activePreset: GenerationPreset,
  effIsCustomBlueprint: boolean,
  effBlueprint?: ExamBlueprint
) {
  try {
    localStorage.setItem(
      `quizgen_active_exam_meta_${userId || 'guest'}`,
      JSON.stringify({
        examTitle: effIsCustomBlueprint && effBlueprint?.title ? effBlueprint.title : 'ĐỀ KIỂM TRA GIỮA KỲ / KẾT THÚC HỌC PHẦN',
        subjectName: effIsCustomBlueprint && effBlueprint?.subject && effBlueprint.subject !== 'Môn học'
          ? effBlueprint.subject
          : bookName.replace(/\.[^/.]+$/, ''),
        examDuration: effIsCustomBlueprint && effBlueprint?.durationMinutes
          ? effBlueprint.durationMinutes
          : activePreset === 'quiz15p'
          ? 15
          : 60,
        examStandard: effIsCustomBlueprint ? (effBlueprint?.examStandard || 'UNIVERSITY_ABCD') : 'UNIVERSITY_ABCD',
        partNumberingMode: effIsCustomBlueprint ? (effBlueprint?.partNumberingMode || 'restart') : 'restart',
        includeOmrDefault: effIsCustomBlueprint && effBlueprint?.includeOmrDefault !== undefined
          ? effBlueprint.includeOmrDefault
          : effBlueprint?.examStandard !== 'GENERAL_PAPER',
      })
    );
  } catch {}
}

export function resolveEffectiveBloomRatioPct(
  overrideRatio: any,
  rawBloomIn: BloomDistribution,
  rawBloomSum: number,
  defaultBloomRatio: BloomRatioPct
): BloomRatioPct {
  if (overrideRatio && typeof overrideRatio === 'object') {
    const k = Math.max(0, Number(overrideRatio.nhanBiet ?? overrideRatio.know ?? 0));
    const u = Math.max(0, Number(overrideRatio.thongHieu ?? overrideRatio.understand ?? 0));
    const a = Math.max(0, Number(overrideRatio.vanDung ?? overrideRatio.apply ?? 0));
    const z = Math.max(0, Number(overrideRatio.phanTich ?? overrideRatio.analyze ?? 0));
    if (k + u + a + z > 0) return allocateBloomByRatio(100, { nhanBiet: k, thongHieu: u, vanDung: a, phanTich: z });
  }
  if (rawBloomSum > 0) {
    return allocateBloomByRatio(100, rawBloomIn);
  }
  return defaultBloomRatio;
}

export async function fetchResumableJobStatus(
  apiBase: string,
  jobId: string
): Promise<{ kind: 'completed'; questions: any[] } | { kind: 'ended'; errorMessage: string } | { kind: 'running' }> {
  const res = await apiClient.fetch(`${apiBase}/ai/jobs/${encodeURIComponent(jobId)}`, { method: 'GET' });
  if (!res.ok) throw new Error(`Không tìm thấy tiến trình (HTTP ${res.status}).`);
  const jData = await res.json();
  if (jData?.status === 'completed') {
    let qs = jData?.result?.questions || [];
    if (!Array.isArray(qs) || qs.length === 0) {
      const qRes = await apiClient.fetch(`${apiBase}/ai/jobs/${encodeURIComponent(jobId)}/questions`);
      if (qRes.ok) qs = (await qRes.json())?.questions || [];
    }
    if (Array.isArray(qs) && qs.length > 0) return { kind: 'completed', questions: qs };
  }
  if (jData?.status === 'failed' || jData?.status === 'cancelled') {
    return { kind: 'ended', errorMessage: jData?.errorMessage || 'Tác vụ đã kết thúc hoặc bị hủy.' };
  }
  return { kind: 'running' };
}

export function scaleBloomToTotal(total: number, r: BloomRatioPct): BloomDistribution {
  return allocateBloomByRatio(total, r);
}

export async function fetchDocumentChaptersFallback(apiBase: string, docId: string): Promise<string[]> {
  try {
    const safeId = encodeURIComponent(docId);
    let chRes = await apiClient.fetch(`${apiBase}/documents/documents/${safeId}`);
    if (!chRes.ok) chRes = await apiClient.fetch(`${apiBase}/documents/${safeId}`);
    const detail = chRes.ok ? await chRes.json() : null;
    const rawChs = Array.isArray(detail?.chapters) ? detail.chapters.filter(Boolean) : [];
    return rawChs.length > 0 ? rawChs.map((c: string) => normalizeVietnameseLegacyFont(c)) : ['Toàn bộ nội dung tài liệu'];
  } catch {
    return ['Toàn bộ nội dung tài liệu'];
  }
}
