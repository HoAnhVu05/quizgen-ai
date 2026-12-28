import React, { useCallback, useEffect, useState } from 'react';
import { Cpu, Download, Loader2, RefreshCw } from 'lucide-react';
import apiClient, { API_BASE, buildApiUrl, resolveApiUrl } from '../../../services/apiClient';
import { TextbookFile } from '../../../types';
import { downloadFileSafely } from '../../../utils/fileDownloadHelper';
import { normalizeVietnameseLegacyFont } from '../../../utils/vietnameseFontUtils';
import {
  broadcastSystemConfig,
  DEFAULT_UPLOAD_POLICY,
  fetchPublicSystemConfig,
  getCachedSystemConfig,
  SYSTEM_CONFIG_EVENT,
  SystemOperationalConfig,
} from '../../../utils/systemConfig';
import { DocumentPreviewModal } from '../../DocumentPreviewModal';
import { ChunkReaderItem, InspectChunksModal } from '../../textbook/InspectChunksModal';
import { parseDocumentChunksPayload } from '../../textbook/WorkerStatusBadge';
import { AdminWorkerJobsTable, WorkerRecentJobItem } from '../AdminWorkerJobsTable';
import { AdminWorkerConfigSection } from './AdminWorkerConfigSection';
import { AdminWorkerNodesAndTokens } from './AdminWorkerNodesAndTokens';
import {
  clampInt,
  WORKER_CFG_DEFAULTS,
  WorkerClusterResponse,
  WorkerModerationFields,
} from './workerPanelTypes';

export interface AdminWorkerPanelProps {
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const AdminWorkerPanel: React.FC<AdminWorkerPanelProps> = ({ onShowToast }) => {
  const [cluster, setCluster] = useState<WorkerClusterResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [downloadingKit, setDownloadingKit] = useState(false);
  const [tokenNameInput, setTokenNameInput] = useState('Máy trạm GPU Worker');
  const [revokingId, setRevokingId] = useState<string | null>(null);
  const [clearingOffline, setClearingOffline] = useState(false);
  const [busyJobId, setBusyJobId] = useState<string | null>(null);

  const [inspectingBook, setInspectingBook] = useState<TextbookFile | null>(null);
  const [isFetchingChunks, setIsFetchingChunks] = useState(false);
  const [inspectingChunks, setInspectingChunks] = useState<string[]>([]);
  const [inspectingChunkItems, setInspectingChunkItems] = useState<ChunkReaderItem[]>([]);
  const [originalPreviewFile, setOriginalPreviewFile] = useState<{ url: string; name: string; size?: string; type: string } | null>(null);

  const [workerDispatchEnabled, setWorkerDispatchEnabled] = useState<boolean>(() => {
    const mod = getCachedSystemConfig().upload_policy?.moderation as Partial<WorkerModerationFields> | undefined;
    return mod?.worker_dispatch_enabled !== false;
  });
  const [workerLeaseTtl, setWorkerLeaseTtl] = useState<number>(() => {
    const mod = getCachedSystemConfig().upload_policy?.moderation as Partial<WorkerModerationFields> | undefined;
    return clampInt(mod?.worker_lease_ttl_seconds ?? WORKER_CFG_DEFAULTS.worker_lease_ttl_seconds, 60, 1800, 300);
  });
  const [workerMaxAttempts, setWorkerMaxAttempts] = useState<number>(() => {
    const mod = getCachedSystemConfig().upload_policy?.moderation as Partial<WorkerModerationFields> | undefined;
    return clampInt(mod?.worker_max_attempts ?? WORKER_CFG_DEFAULTS.worker_max_attempts, 1, 10, 3);
  });
  const [workerAutoRetry, setWorkerAutoRetry] = useState<boolean>(() => {
    const mod = getCachedSystemConfig().upload_policy?.moderation as Partial<WorkerModerationFields> | undefined;
    return mod?.worker_auto_retry_on_fail !== false;
  });
  const [leaseDraft, setLeaseDraft] = useState<string | null>(null);
  const [attemptsDraft, setAttemptsDraft] = useState<string | null>(null);
  const [savingWorkerCfg, setSavingWorkerCfg] = useState(false);
  const [cfgFeedback, setCfgFeedback] = useState<{ text: string; isError?: boolean } | null>(null);

  const applyWorkerModFromConfig = useCallback((cfg?: SystemOperationalConfig | null) => {
    const mod = cfg?.upload_policy?.moderation as Partial<WorkerModerationFields> | undefined;
    if (!mod) return;
    setWorkerDispatchEnabled(mod.worker_dispatch_enabled !== false);
    setWorkerLeaseTtl(clampInt(mod.worker_lease_ttl_seconds ?? 300, 60, 1800, 300));
    setWorkerMaxAttempts(clampInt(mod.worker_max_attempts ?? 3, 1, 10, 3));
    setWorkerAutoRetry(mod.worker_auto_retry_on_fail !== false);
    setLeaseDraft(null);
    setAttemptsDraft(null);
  }, []);

  const loadStatus = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      const data = await apiClient.get<WorkerClusterResponse>('/documents/worker/admin/status');
      setCluster(data);
    } catch {
      // Quietly handle initial load if gateway doesn't expose yet in offline test
    } finally {
      if (!silent) setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadStatus();
    const timer = window.setInterval(() => { void loadStatus(true); }, 4000);
    return () => { window.clearInterval(timer); };
  }, [loadStatus]);

  useEffect(() => {
    let active = true;
    void fetchPublicSystemConfig().then((cfg) => { if (active) applyWorkerModFromConfig(cfg); });
    const onCfgSync = (ev: Event) => {
      const detail = (ev as CustomEvent<SystemOperationalConfig>)?.detail;
      if (detail) applyWorkerModFromConfig(detail);
    };
    window.addEventListener(SYSTEM_CONFIG_EVENT, onCfgSync);
    return () => {
      active = false;
      window.removeEventListener(SYSTEM_CONFIG_EVENT, onCfgSync);
    };
  }, [applyWorkerModFromConfig]);

  const handleSaveWorkerConfig = async () => {
    const committedLease = clampInt(leaseDraft ?? workerLeaseTtl, 60, 1800, workerLeaseTtl);
    const committedAttempts = clampInt(attemptsDraft ?? workerMaxAttempts, 1, 10, workerMaxAttempts);
    setWorkerLeaseTtl(committedLease);
    setWorkerMaxAttempts(committedAttempts);
    setLeaseDraft(null);
    setAttemptsDraft(null);
    setSavingWorkerCfg(true);
    setCfgFeedback(null);
    try {
      const payload = {
        worker_dispatch_enabled: workerDispatchEnabled,
        worker_lease_ttl_seconds: committedLease,
        worker_max_attempts: committedAttempts,
        worker_auto_retry_on_fail: workerAutoRetry,
      };
      const res = await apiClient.fetch(`${API_BASE}/admin/system-config`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ upload_policy: { moderation: payload } }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        const errMsg = data?.detail || 'Không thể lưu cấu hình Worker.';
        setCfgFeedback({ text: `Lỗi: ${errMsg}`, isError: true });
        onShowToast?.('error', 'Lỗi lưu cấu hình Worker', errMsg);
        return;
      }
      if (data?.config) applyWorkerModFromConfig(broadcastSystemConfig(data.config));
      else {
        const basePolicy = getCachedSystemConfig().upload_policy || DEFAULT_UPLOAD_POLICY;
        broadcastSystemConfig({ upload_policy: { tiers: basePolicy.tiers, moderation: { ...basePolicy.moderation, ...payload } } });
      }
      const okMsg = 'Đã lưu cấu hình Luồng Worker & Xử lý Phân tán.';
      setCfgFeedback({ text: okMsg, isError: false });
      onShowToast?.('success', 'Đã lưu cấu hình Worker', okMsg);
    } catch {
      const netErr = 'Không thể kết nối máy chủ để lưu cấu hình Worker.';
      setCfgFeedback({ text: netErr, isError: true });
      onShowToast?.('error', 'Lỗi kết nối', netErr);
    } finally {
      setSavingWorkerCfg(false);
    }
  };

  const handleDownloadKit = async () => {
    setDownloadingKit(true);
    try {
      const url = buildApiUrl('/documents/worker/admin/download-kit/download', { token_name: tokenNameInput.trim() || 'Máy trạm GPU Worker' });
      const res = await apiClient.fetch(url, { method: 'GET' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const blobUrl = URL.createObjectURL(await res.blob());
      const link = document.createElement('a');
      link.href = blobUrl;
      link.download = 'quizgen-worker-kit.zip';
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      setTimeout(() => URL.revokeObjectURL(blobUrl), 30_000);
      onShowToast?.('success', 'Đã tải gói GPU/CPU Worker (.zip)', 'Giải nén sang ổ rộng rồi chạy start_worker.bat.');
      void loadStatus();
    } catch (err: any) {
      onShowToast?.('error', 'Không tải được gói Worker', err?.message || 'Vui lòng thử lại.');
    } finally {
      setDownloadingKit(false);
    }
  };

  const handleRevokeToken = async (tokenId: string) => {
    setRevokingId(tokenId);
    try {
      await apiClient.post(`/documents/worker/admin/tokens/${tokenId}/revoke`, {});
      onShowToast?.('success', 'Đã thu hồi Token Worker', 'Máy trạm dùng token này sẽ tự ngắt kết nối.');
      await loadStatus();
    } catch (err: any) {
      onShowToast?.('error', 'Thu hồi thất bại', err?.message || 'Không thể thu hồi token.');
    } finally {
      setRevokingId(null);
    }
  };

  const handleClearOfflineNodes = async () => {
    setClearingOffline(true);
    try {
      const res = await apiClient.delete<{ removedCount?: number; message?: string }>('/documents/worker/admin/nodes/offline');
      onShowToast?.('success', 'Đã dọn máy Offline', res?.message || `Đã xóa ${res?.removedCount ?? 0} máy trạm offline cũ.`);
      await loadStatus(true);
    } catch (err: any) {
      onShowToast?.('error', 'Dọn máy thất bại', err?.message || 'Không thể xóa danh sách máy offline.');
    } finally {
      setClearingOffline(false);
    }
  };

  const openDocumentPreview = async (
    docId: string, fallbackName: string, fallbackPages = 0, fallbackChapters = 0,
    fallbackWorkerStatus = 'none', fallbackCompletedAt?: string | null, fallbackProgress?: number
  ) => {
    setInspectingBook({
      id: docId, name: normalizeVietnameseLegacyFont(fallbackName || docId), size: '—',
      totalPages: fallbackPages, chaptersCount: fallbackChapters, status: 'ready', progress: 100,
      uploadedAt: '', workerStatus: fallbackWorkerStatus, workerProgress: fallbackProgress,
      workerCompletedAt: fallbackCompletedAt || undefined,
    });
    setIsFetchingChunks(true);
    setInspectingChunks([]);
    setInspectingChunkItems([]);
    try {
      const parsed = parseDocumentChunksPayload(await apiClient.get<any>(`/documents/${docId}/chunks?limit=200`));
      setInspectingChunkItems(parsed.items);
      setInspectingChunks(parsed.items.map((it) => it.text));
      if (Object.keys(parsed.patchedMeta).length > 0) {
        setInspectingBook((prev) => (prev && prev.id === docId ? { ...prev, ...parsed.patchedMeta } : prev));
      }
    } catch (err: any) {
      onShowToast?.('warning', 'Chưa mở được nội dung sách', err?.message || 'Giáo trình chưa có đoạn trích.');
    } finally {
      setIsFetchingChunks(false);
    }
  };

  const handleJobAction = async (job: WorkerRecentJobItem, action: 'cancel' | 'retry') => {
    setBusyJobId(job.id);
    try {
      const res = await apiClient.post<{ message?: string }>(`/documents/worker/admin/jobs/${job.id}/${action}`, {});
      onShowToast?.(action === 'retry' ? 'success' : 'info', action === 'retry' ? 'Đã đưa vào hàng đợi' : 'Đã hủy tác vụ Worker', res?.message || job.documentName);
      await loadStatus(true);
    } catch (err: any) {
      onShowToast?.('error', 'Thao tác thất bại', err?.message || 'Lỗi xử lý job Worker.');
    } finally {
      setBusyJobId(null);
    }
  };

  const nodes = cluster?.nodes || [];
  const offlineNodesCount = nodes.filter((n) => n.status === 'offline').length;
  const tokens = (cluster?.tokens || []).filter((t) => t.isActive);
  const qSum = cluster?.queueSummary || { pending: 0, processing: 0, completed: 0, failed: 0 };

  return (
    <div data-testid="admin-worker-panel" className="bg-white rounded-2xl border border-slate-200 p-5 shadow-sm space-y-4">
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 border-b border-slate-100 pb-4">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-xl bg-teal-50 border border-[#008689]/25 text-[#008689] flex items-center justify-center shrink-0">
            <Cpu className="w-4 h-4" />
          </div>
          <div>
            <h3 className="text-sm font-extrabold text-slate-900">Cụm GPU / OCR Worker phân tán</h3>
            <p className="text-[11px] text-slate-500">Giải nén gói `.zip` sang ổ rộng (VD: `D:\QuizGenWorker`) và chạy `start_worker.bat`.</p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <input type="text" data-testid="admin-worker-token-name-input" value={tokenNameInput} onChange={(e) => setTokenNameInput(e.target.value)} placeholder="Tên máy trạm..." className="px-3 py-1.5 rounded-xl border border-slate-200 bg-slate-50 text-xs font-semibold text-slate-800 outline-none focus:border-[#008689] w-44" />
          <button type="button" data-testid="admin-worker-download-kit-btn" disabled={downloadingKit} onClick={() => void handleDownloadKit()} className="px-3.5 py-1.5 rounded-xl bg-[#008689] hover:bg-[#006f72] text-white text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer disabled:opacity-60 shadow-sm">
            {downloadingKit ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Download className="w-3.5 h-3.5" />}
            <span>{downloadingKit ? 'Đang đóng gói...' : 'Tải gói Worker (.zip)'}</span>
          </button>
          <button type="button" data-testid="admin-worker-refresh-btn" disabled={loading} onClick={() => void loadStatus()} className="px-3 py-1.5 rounded-xl border border-slate-200 bg-slate-50 hover:bg-slate-100 text-xs font-bold text-slate-700 inline-flex items-center gap-1.5 cursor-pointer">
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin text-[#008689]' : ''}`} />
            <span>Làm mới</span>
          </button>
        </div>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
        <div className="p-3 rounded-xl bg-emerald-50/70 border border-emerald-200"><p className="text-[11px] font-bold text-emerald-700">Worker Online</p><p className="text-xl font-black text-emerald-900 mt-0.5 tabular-nums">{cluster?.onlineWorkers ?? 0}</p></div>
        <div className="p-3 rounded-xl bg-amber-50/70 border border-amber-200"><p className="text-[11px] font-bold text-amber-700">Chờ hàng đợi</p><p className="text-xl font-black text-amber-900 mt-0.5 tabular-nums">{qSum.pending}</p></div>
        <div className="p-3 rounded-xl bg-blue-50/70 border border-blue-200"><p className="text-[11px] font-bold text-blue-700">Đang xử lý GPU</p><p className="text-xl font-black text-blue-900 mt-0.5 tabular-nums">{qSum.processing}</p></div>
        <div className="p-3 rounded-xl bg-slate-50 border border-slate-200"><p className="text-[11px] font-bold text-slate-600">Đã nâng cấp</p><p className="text-xl font-black text-slate-900 mt-0.5 tabular-nums">{qSum.completed}</p></div>
      </div>

      <AdminWorkerNodesAndTokens
        nodes={nodes} tokens={tokens} offlineNodesCount={offlineNodesCount}
        clearingOffline={clearingOffline} revokingId={revokingId}
        onClearOfflineNodes={() => void handleClearOfflineNodes()}
        onRevokeToken={(id) => void handleRevokeToken(id)}
        onPreviewNodeDoc={(node) => { if (node.currentDocId) void openDocumentPreview(node.currentDocId, node.currentDocName || node.currentDocId, 0, 0, 'processing', null, node.currentProgress); }}
      />

      <AdminWorkerJobsTable
        jobs={cluster?.recentJobs || []} busyJobId={busyJobId}
        onPreviewDocument={(job) => void openDocumentPreview(job.documentId, job.documentName, job.documentTotalPages || 0, job.documentChaptersCount || 0, job.workerStatus || (job.status === 'completed' ? 'completed' : 'none'), job.completedAt, job.progress)}
        onCancelJob={(job) => void handleJobAction(job, 'cancel')}
        onRetryJob={(job) => void handleJobAction(job, 'retry')}
      />

      <AdminWorkerConfigSection
        workerDispatchEnabled={workerDispatchEnabled} setWorkerDispatchEnabled={setWorkerDispatchEnabled}
        workerLeaseTtl={workerLeaseTtl} setWorkerLeaseTtl={setWorkerLeaseTtl} leaseDraft={leaseDraft} setLeaseDraft={setLeaseDraft}
        workerMaxAttempts={workerMaxAttempts} setWorkerMaxAttempts={setWorkerMaxAttempts} attemptsDraft={attemptsDraft} setAttemptsDraft={setAttemptsDraft}
        workerAutoRetry={workerAutoRetry} setWorkerAutoRetry={setWorkerAutoRetry}
        savingWorkerCfg={savingWorkerCfg} cfgFeedback={cfgFeedback} onSaveWorkerConfig={() => void handleSaveWorkerConfig()}
      />

      {inspectingBook && (
        <InspectChunksModal
          inspectingBook={inspectingBook} onClose={() => setInspectingBook(null)}
          isFetchingChunks={isFetchingChunks} inspectingChunks={inspectingChunks} inspectingChunkItems={inspectingChunkItems}
          onRefresh={() => void openDocumentPreview(inspectingBook.id, inspectingBook.name, inspectingBook.totalPages, inspectingBook.chaptersCount, inspectingBook.workerStatus || 'none', inspectingBook.workerCompletedAt, inspectingBook.workerProgress)}
          onViewOriginal={(doc) => {
            const lower = (doc.name || '').toLowerCase();
            setOriginalPreviewFile({ url: resolveApiUrl(`/api/v1/documents/${doc.id}/download?inline=true`), name: doc.name, size: doc.totalPages ? `${doc.totalPages} trang` : undefined, type: lower.endsWith('.pdf') ? 'pdf' : lower.endsWith('.docx') || lower.endsWith('.doc') ? 'docx' : 'file' });
          }}
        />
      )}

      {originalPreviewFile && (
        <DocumentPreviewModal
          isOpen={Boolean(originalPreviewFile)} fileUrl={originalPreviewFile.url} fileName={originalPreviewFile.name}
          fileSize={originalPreviewFile.size} fileType={originalPreviewFile.type}
          onClose={() => setOriginalPreviewFile(null)}
          onDownload={() => { void downloadFileSafely(originalPreviewFile.name, originalPreviewFile.url, onShowToast); }}
        />
      )}
    </div>
  );
};

export default AdminWorkerPanel;
