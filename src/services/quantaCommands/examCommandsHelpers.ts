import apiClient, { API_BASE } from '../apiClient';
import type { CommandHandler } from '../quantaCommandRegistry';

export type RegisterFn = (id: string, handler: CommandHandler) => () => void;

export function getStoredQuestions(userId?: string): any[] {
  if (typeof localStorage === 'undefined') return [];
  const keys = [
    userId ? `quizgen_questions_${userId}` : '',
    userId ? `quizgen_pending_review_questions_${userId}` : '',
    userId ? `quizgen_pending_questions_${userId}` : '',
    'quizgen_questions',
    'quizgen_pending_review_questions',
    'quizgen_pending_questions',
  ].filter(Boolean);
  for (const k of keys) {
    try {
      const raw = localStorage.getItem(k);
      if (raw) {
        const arr = JSON.parse(raw);
        if (Array.isArray(arr) && arr.length > 0) return arr;
      }
    } catch {}
  }
  return [];
}

export function saveStoredQuestions(userId: string | undefined, next: any[]): void {
  if (typeof localStorage === 'undefined') return;
  const keys = [
    userId ? `quizgen_questions_${userId}` : 'quizgen_questions',
    userId ? `quizgen_pending_review_questions_${userId}` : 'quizgen_pending_review_questions',
    userId ? `quizgen_pending_questions_${userId}` : 'quizgen_pending_questions',
  ];
  for (const k of keys) {
    try {
      localStorage.setItem(k, JSON.stringify(next));
    } catch {}
  }
}

export function parseBloomRatio(
  rawRatio: any
): { know: number; understand: number; apply: number; analyze: number } | undefined {
  if (!rawRatio) return undefined;
  try {
    const obj = typeof rawRatio === 'string' ? JSON.parse(rawRatio) : rawRatio;
    if (obj && typeof obj === 'object') {
      let know = Number(obj.nhanBiet ?? obj.know ?? obj.remember ?? obj.k ?? 0) || 0;
      let understand = Number(obj.thongHieu ?? obj.understand ?? obj.comprehension ?? obj.u ?? obj.c ?? 0) || 0;
      let apply = Number(obj.vanDung ?? obj.apply ?? obj.ap ?? obj.v ?? 0) || 0;
      let analyze = Number(obj.phanTich ?? obj.analyze ?? obj.vanDungCao ?? obj.an ?? obj.a ?? 0) || 0;
      const sum = know + understand + apply + analyze;
      if (sum > 0) {
        if (sum <= 1.05) {
          know = Math.round(know * 100);
          understand = Math.round(understand * 100);
          apply = Math.round(apply * 100);
          analyze = Math.max(0, 100 - know - understand - apply);
        }
        return { know, understand, apply, analyze };
      }
    }
  } catch {
    if (typeof rawRatio === 'string') {
      const parts = rawRatio.split(/[\/,|\s-]+/).map((n) => Number(n.trim()));
      if (parts.length === 4 && parts.every((n) => !Number.isNaN(n)) && parts.reduce((a, b) => a + b, 0) > 0) {
        return { know: parts[0], understand: parts[1], apply: parts[2], analyze: parts[3] };
      }
    }
  }
  return undefined;
}

function dataUrlToBlob(dataUrl: string): Blob {
  const byteString = atob(dataUrl.split(',')[1] || '');
  const mimePart = dataUrl.split(',')[0]?.split(':')[1]?.split(';')[0] || 'image/png';
  const ab = new ArrayBuffer(byteString.length);
  const ia = new Uint8Array(ab);
  for (let i = 0; i < byteString.length; i++) {
    ia[i] = byteString.charCodeAt(i);
  }
  return new Blob([ab], { type: mimePart });
}

export async function uploadQuestionImage(params: any): Promise<{ ok: boolean; status: string; data?: any; error?: string }> {
  let formData: FormData | null = params?.formData instanceof FormData ? params.formData : null;
  if (!formData) {
    formData = new FormData();
    if (params?.file instanceof Blob) {
      const filename =
        params?.filename ||
        (params.file instanceof File ? params.file.name : `upload-${Date.now()}.png`);
      formData.append('file', params.file, filename);
    } else if (typeof params?.dataUrl === 'string' && params.dataUrl.startsWith('data:')) {
      const blob = dataUrlToBlob(params.dataUrl);
      formData.append('file', blob, params?.filename || `image-${Date.now()}.png`);
    } else {
      return { ok: false, status: 'invalid_params', error: 'Thiếu tệp hoặc dữ liệu ảnh để tải lên.' };
    }
  }

  const res = await apiClient.fetch(`${API_BASE}/documents/questions/upload-image`, {
    method: 'POST',
    body: formData,
  });
  if (!res.ok) {
    return {
      ok: false,
      status: 'failed',
      error: `Tải ảnh câu hỏi thất bại (${res.status}).`,
      data: { httpStatus: res.status },
    };
  }
  const payload = await res.json().catch(() => ({}));
  return {
    ok: true,
    status: 'uploaded',
    data: { ...payload, imageUrl: payload?.imageUrl },
  };
}
