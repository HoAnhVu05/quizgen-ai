import { Question } from '../types';
import apiClient from '../services/apiClient';

export interface ExamMetaDraft {
  examTitle?: string;
  subjectName?: string;
  facultyName?: string;
  universityName?: string;
  examDuration?: number;
  examCodeCount?: number;
}

export interface WorkspaceSyncSnapshot {
  questions: Question[];
  examMeta: ExamMetaDraft | null;
  updatedAtMs: number;
  source: string;
}

export const getWorkspaceUpdatedAtKey = (uid?: string) =>
  uid ? `quizgen_workspace_updated_at_${uid}` : 'quizgen_workspace_updated_at';

export const getExamMetaStorageKey = (uid?: string) =>
  `quizgen_active_exam_meta_${uid || 'guest'}`;

export const filterCleanQuestions = (items: any[]): Question[] => {
  if (!Array.isArray(items)) return [];
  return items.filter(
    (q: any) =>
      q &&
      !q.id?.startsWith('q-init-') &&
      q.id !== 'q-1' &&
      q.id !== 'q-2' &&
      q.id !== 'q-3' &&
      q.id !== 'q-4' &&
      q.textbookName !== 'GiaoTrinh_Chung.pdf' &&
      q.textbookName !== 'GiaoTrinh_KinhTeViMo_2025.pdf'
  );
};

export const readLocalUpdatedAt = (uid?: string): number => {
  try {
    const raw =
      localStorage.getItem(getWorkspaceUpdatedAtKey(uid)) ||
      localStorage.getItem('quizgen_questions_last_saved');
    const parsed = raw ? Number(raw) : 0;
    return Number.isFinite(parsed) ? parsed : 0;
  } catch {
    return 0;
  }
};

export const writeLocalUpdatedAt = (uid: string | undefined, ms: number): void => {
  try {
    localStorage.setItem(getWorkspaceUpdatedAtKey(uid), String(ms));
    localStorage.setItem('quizgen_questions_last_saved', String(ms));
  } catch {}
};

export const readLocalExamMeta = (uid?: string): ExamMetaDraft | null => {
  try {
    const raw = localStorage.getItem(getExamMetaStorageKey(uid));
    return raw ? (JSON.parse(raw) as ExamMetaDraft) : null;
  } catch {
    return null;
  }
};

export const writeLocalExamMeta = (uid: string | undefined, meta: ExamMetaDraft): void => {
  try {
    localStorage.setItem(getExamMetaStorageKey(uid), JSON.stringify(meta));
  } catch {}
};

export const pullWorkspaceFromServer = async (
  apiBase: string,
  uid: string
): Promise<WorkspaceSyncSnapshot | null> => {
  if (!uid) return null;
  try {
    const res = await apiClient.fetch(
      `${apiBase}/exams/workspace/sync?user_id=${encodeURIComponent(uid)}`,
      { headers: { 'X-User-Id': uid } }
    );
    if (!res.ok) return null;
    const data = await res.json();
    const qs = filterCleanQuestions(data?.questions || []);
    return {
      questions: qs,
      examMeta: data?.examMeta || null,
      updatedAtMs: Number(data?.updatedAtMs || 0),
      source: String(data?.source || 'empty'),
    };
  } catch {
    return null;
  }
};

export const pushWorkspaceToServer = async (
  apiBase: string,
  uid: string,
  questions: Question[],
  examMeta: ExamMetaDraft | null,
  updatedAtMs: number
): Promise<number | null> => {
  if (!uid) return null;
  try {
    const res = await apiClient.fetch(
      `${apiBase}/exams/workspace/sync?user_id=${encodeURIComponent(uid)}`,
      {
        method: 'PUT',
        headers: {
          'Content-Type': 'application/json',
          'X-User-Id': uid,
        },
        body: JSON.stringify({
          questions,
          examMeta,
          clientUpdatedAt: updatedAtMs,
        }),
      }
    );
    if (!res.ok) return null;
    const data = await res.json();
    return Number(data?.updatedAtMs || updatedAtMs);
  } catch {
    return null;
  }
};
