import { useCallback, useEffect, useState } from 'react';
import { UserProfile } from '../../types';
import apiClient from '../../services/apiClient';
import { GenerationHistoryRecord } from './aigenTypes';

const getHistoryStorageKey = (uid?: string) => `quizgen_generation_history_${uid || 'guest'}`;

export function useGenerationHistory(
  apiBase: string,
  currentUser: UserProfile | null | undefined,
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void
) {
  const [generationHistory, setGenerationHistory] = useState<GenerationHistoryRecord[]>(() => {
    try {
      const saved = localStorage.getItem(getHistoryStorageKey(currentUser?.id));
      return saved ? JSON.parse(saved) : [];
    } catch {
      return [];
    }
  });

  const saveHistoryRecord = useCallback(
    (record: GenerationHistoryRecord) => {
      setGenerationHistory((prev) => {
        const next = [record, ...prev.filter((r) => r.id !== record.id)].slice(0, 50);
        try {
          localStorage.setItem(getHistoryStorageKey(currentUser?.id), JSON.stringify(next));
        } catch {}
        return next;
      });
    },
    [currentUser?.id]
  );

  const deleteHistoryRecord = useCallback(
    (id: string) => {
      setGenerationHistory((prev) => {
        const next = prev.filter((r) => r.id !== id);
        try {
          localStorage.setItem(getHistoryStorageKey(currentUser?.id), JSON.stringify(next));
        } catch {}
        return next;
      });
      const headers: Record<string, string> = {};
      if (currentUser?.id) headers['X-User-Id'] = currentUser.id;
      void apiClient
        .fetch(`${apiBase}/ai/history/${encodeURIComponent(id)}`, { method: 'DELETE', headers })
        .catch(() => {});
      onShowToast('info', 'Đã xóa bản ghi', 'Đã xóa bản ghi khỏi lịch sử sinh câu hỏi.');
    },
    [apiBase, currentUser?.id, onShowToast]
  );

  const loadHistoryFromApi = useCallback(async () => {
    const uid = currentUser?.id;
    try {
      const queryParam = uid ? `?user_id=${encodeURIComponent(uid)}` : '';
      const headers: Record<string, string> = {};
      if (uid) headers['X-User-Id'] = uid;
      const res = await apiClient.fetch(`${apiBase}/ai/history${queryParam}`, { headers });
      if (!res.ok) return;
      const jobs = await res.json();
      if (!Array.isArray(jobs) || jobs.length === 0) return;
      setGenerationHistory((prev) => {
        const map = new Map<string, GenerationHistoryRecord>();
        const existingJobIds = new Set<string>();
        prev.forEach((r) => {
          map.set(r.id, r);
          if (r.jobId) existingJobIds.add(r.jobId);
        });
        jobs.forEach((j: any) => {
          const jid = j.id || j.jobId;
          if (jid && !map.has(jid) && !existingJobIds.has(jid)) {
            map.set(jid, {
              id: jid,
              jobId: jid,
              documentId: j.documentId || '',
              documentName: j.documentName || `Tài liệu #${j.documentId}`,
              chapters: j.chapters || [],
              bloomDistribution: j.bloomMatrix || { nhanBiet: 0, thongHieu: 0, vanDung: 0, phanTich: 0 },
              pedagogicalPrompt: j.pedagogicalPrompt || '',
              domain: j.domain || 'auto',
              blueprint: j.blueprint || undefined,
              isCustomBlueprint: Boolean(j.blueprint?.isCustom),
              totalQuestions: j.totalGenerated || j.totalRequested || 0,
              questions: [],
              createdAt: j.createdAt ? new Date(j.createdAt).toLocaleString('vi-VN') : 'Gần đây',
              status: j.status === 'completed' ? 'success' : j.status || 'success',
            });
          }
        });
        return Array.from(map.values()).sort((a, b) => String(b.id || '').localeCompare(String(a.id || '')));
      });
    } catch {}
  }, [apiBase, currentUser?.id]);

  useEffect(() => {
    try {
      const saved = localStorage.getItem(getHistoryStorageKey(currentUser?.id));
      setGenerationHistory(saved ? JSON.parse(saved) : []);
    } catch {
      setGenerationHistory([]);
    }
    void loadHistoryFromApi();
  }, [currentUser?.id, loadHistoryFromApi]);

  return {
    generationHistory,
    saveHistoryRecord,
    deleteHistoryRecord,
  };
}
