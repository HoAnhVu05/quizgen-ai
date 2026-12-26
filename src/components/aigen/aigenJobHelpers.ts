import apiClient from '../../services/apiClient';
import { normalizeVietnameseLegacyFont } from '../../utils/vietnameseFontUtils';
import { BloomRatioPct, ExamBlueprint } from '../../types/examBlueprint';
import { BloomDistribution, GenerationPreset } from './aigenTypes';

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
    const k = Number(overrideRatio.nhanBiet ?? overrideRatio.know ?? 0);
    const u = Number(overrideRatio.thongHieu ?? overrideRatio.understand ?? 0);
    const a = Number(overrideRatio.vanDung ?? overrideRatio.apply ?? 0);
    const z = Number(overrideRatio.phanTich ?? overrideRatio.analyze ?? 0);
    if (k + u + a + z > 0) return { nhanBiet: k, thongHieu: u, vanDung: a, phanTich: z };
  }
  if (rawBloomSum > 0) {
    const nb = Math.round(((rawBloomIn.nhanBiet || 0) * 100) / rawBloomSum);
    const th = Math.round(((rawBloomIn.thongHieu || 0) * 100) / rawBloomSum);
    const vd = Math.round(((rawBloomIn.vanDung || 0) * 100) / rawBloomSum);
    return { nhanBiet: nb, thongHieu: th, vanDung: vd, phanTich: Math.max(0, 100 - nb - th - vd) };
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
  const sum = (r.nhanBiet || 0) + (r.thongHieu || 0) + (r.vanDung || 0) + (r.phanTich || 0) || 100;
  const nb = Math.round((total * (r.nhanBiet || 0)) / sum);
  const th = Math.round((total * (r.thongHieu || 0)) / sum);
  const vd = Math.round((total * (r.vanDung || 0)) / sum);
  return { nhanBiet: nb, thongHieu: th, vanDung: vd, phanTich: Math.max(0, total - nb - th - vd) };
}

export async function fetchDocumentChaptersFallback(apiBase: string, docId: string): Promise<string[]> {
  try {
    let chRes = await apiClient.fetch(`${apiBase}/documents/documents/${docId}`);
    if (!chRes.ok) chRes = await apiClient.fetch(`${apiBase}/documents/${docId}`);
    const detail = chRes.ok ? await chRes.json() : null;
    const rawChs = Array.isArray(detail?.chapters) ? detail.chapters.filter(Boolean) : [];
    return rawChs.length > 0 ? rawChs.map((c: string) => normalizeVietnameseLegacyFont(c)) : ['Toàn bộ nội dung tài liệu'];
  } catch {
    return ['Toàn bộ nội dung tài liệu'];
  }
}
