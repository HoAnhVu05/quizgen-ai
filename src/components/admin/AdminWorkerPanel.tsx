import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  Cpu,
  Download,
  Eye,
  KeyRound,
  Loader2,
  RefreshCw,
  Save,
  Server,
  ShieldCheck,
  ShieldOff,
  Sliders,
  Sparkles,
  Trash2,
} from 'lucide-react';
import apiClient, { API_BASE, buildApiUrl, resolveApiUrl } from '../../services/apiClient';
import { TextbookFile } from '../../types';
import { downloadFileSafely } from '../../utils/fileDownloadHelper';
import { normalizeVietnameseLegacyFont } from '../../utils/vietnameseFontUtils';
import {
  broadcastSystemConfig,
  DEFAULT_UPLOAD_POLICY,
  fetchPublicSystemConfig,
  getCachedSystemConfig,
  SYSTEM_CONFIG_EVENT,
  SystemOperationalConfig,
  UploadPolicyConfig,
} from '../../utils/systemConfig';
import { DocumentPreviewModal } from '../DocumentPreviewModal';
import { ChunkReaderItem, InspectChunksModal } from '../textbook/InspectChunksModal';
import { formatWorkerDateTime, parseDocumentChunksPayload } from '../textbook/WorkerStatusBadge';
import { AdminWorkerJobsTable, WorkerRecentJobItem } from './AdminWorkerJobsTable';

type WorkerModerationFields = UploadPolicyConfig['moderation'] & {
  worker_dispatch_enabled?: boolean;
  worker_lease_ttl_seconds?: number;
  worker_max_attempts?: number;
  worker_auto_retry_on_fail?: boolean;
};

const WORKER_CFG_DEFAULTS = {
  worker_dispatch_enabled: true,
  worker_lease_ttl_seconds: 300,
  worker_max_attempts: 3,
  worker_auto_retry_on_fail: true,
};

function clampInt(raw: string | number, min: number, max: number, fallback: number): number {
  const num = typeof raw === 'number' ? raw : parseInt(String(raw).trim(), 10);
  if (!Number.isFinite(num)) return fallback;
  return Math.max(min, Math.min(max, Math.round(num)));
}

interface WorkerNodeItem {
  id: string;
  hostname?: string | null;
  deviceType: string;
  gpuName?: string | null;
  vramMb: number;
  cpuCores: number;
  status: 'online' | 'offline';
  tokenId?: string | null;
  currentJobId?: string | null;
  currentDocId?: string | null;
  currentDocName?: string | null;
  currentProgress: number;
  processedCount: number;
  lastHeartbeatAt?: string | null;
}

interface WorkerTokenItem {
  id: string;
  name: string;
  tokenPrefix: string;
  isActive: boolean;
  createdBy?: string | null;
  createdAt?: string | null;
  lastUsedAt?: string | null;
  activeNodesCount?: number;
}

interface WorkerClusterResponse {
  onlineWorkers: number;
  offlineWorkers?: number;
  queueSummary: {
    pending: number;
    processing: number;
    completed: number;
    failed?: number;
  };
  nodes: WorkerNodeItem[];
  tokens: WorkerTokenItem[];
  recentJobs?: WorkerRecentJobItem[];
}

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

  // Reader modal state (xem trực tiếp nội dung mới cập nhật ngay từ Admin Worker)
  const [inspectingBook, setInspectingBook] = useState<TextbookFile | null>(null);
  const [isFetchingChunks, setIsFetchingChunks] = useState(false);
  const [inspectingChunks, setInspectingChunks] = useState<string[]>([]);
  const [inspectingChunkItems, setInspectingChunkItems] = useState<ChunkReaderItem[]>([]);
  const [originalPreviewFile, setOriginalPreviewFile] = useState<{
    url: string;
    name: string;
    size?: string;
    type: string;
  } | null>(null);

  // Distributed Worker Config state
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
    const timer = window.setInterval(() => {
      void loadStatus(true);
    }, 4000);
    return () => {
      window.clearInterval(timer);
    };
  }, [loadStatus]);

  useEffect(() => {
    let active = true;
    void fetchPublicSystemConfig().then((cfg) => {
      if (active) applyWorkerModFromConfig(cfg);
    });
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
      const workerModerationPayload = {
        worker_dispatch_enabled: workerDispatchEnabled,
        worker_lease_ttl_seconds: committedLease,
        worker_max_attempts: committedAttempts,
        worker_auto_retry_on_fail: workerAutoRetry,
      };
      const res = await apiClient.fetch(`${API_BASE}/admin/system-config`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          upload_policy: {
            moderation: workerModerationPayload,
          },
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        const errMsg = data?.detail || 'Không thể lưu cấu hình Worker.';
        setCfgFeedback({ text: `Lỗi: ${errMsg}`, isError: true });
        onShowToast?.('error', 'Lỗi lưu cấu hình Worker', errMsg);
        return;
      }

      if (data?.config) {
        const synced = broadcastSystemConfig(data.config);
        applyWorkerModFromConfig(synced);
      } else {
        const basePolicy = getCachedSystemConfig().upload_policy || DEFAULT_UPLOAD_POLICY;
        broadcastSystemConfig({
          upload_policy: {
            tiers: basePolicy.tiers,
            moderation: {
              ...basePolicy.moderation,
              ...workerModerationPayload,
            },
          },
        });
      }
      const okMsg = 'Đã lưu cấu hình Luồng Worker & Xử lý Phân tán toàn hệ thống.';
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
      const tokenName = tokenNameInput.trim() || 'Máy trạm GPU Worker';
      const downloadUrl = buildApiUrl('/documents/worker/admin/download-kit/download', {
        token_name: tokenName,
      });
      const res = await apiClient.fetch(downloadUrl, { method: 'GET' });
      if (!res.ok) {
        throw new Error(`HTTP ${res.status}`);
      }
      const blob = await res.blob();
      const blobUrl = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = blobUrl;
      link.download = 'quizgen-worker-kit.zip';
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      setTimeout(() => URL.revokeObjectURL(blobUrl), 30_000);
      onShowToast?.(
        'success',
        'Đã tải gói GPU/CPU Worker (.zip)',
        'Nên giải nén sang ổ trống rộng (VD: D:\\QuizGenWorker, cần ~6–8 GB) rồi chạy start_worker.bat — thư viện & cache tự gom vào .venv tại đó, không tốn ổ C:.'
      );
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
      onShowToast?.('success', 'Đã thu hồi Token Worker', 'Máy trạm dùng token này sẽ tự động ngắt kết nối.');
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
    docId: string,
    fallbackName: string,
    fallbackPages = 0,
    fallbackChapters = 0,
    fallbackWorkerStatus = 'none',
    fallbackCompletedAt?: string | null,
    fallbackProgress?: number
  ) => {
    const initialBook: TextbookFile = {
      id: docId,
      name: normalizeVietnameseLegacyFont(fallbackName || docId),
      size: '—',
      totalPages: fallbackPages,
      chaptersCount: fallbackChapters,
      status: 'ready',
      progress: 100,
      uploadedAt: '',
      workerStatus: fallbackWorkerStatus,
      workerProgress: fallbackProgress,
      workerCompletedAt: fallbackCompletedAt || undefined,
    };
    setInspectingBook(initialBook);
    setIsFetchingChunks(true);
    setInspectingChunks([]);
    setInspectingChunkItems([]);
    try {
      const res = await apiClient.get<any>(`/documents/${docId}/chunks?limit=200`);
      const parsed = parseDocumentChunksPayload(res);
      setInspectingChunkItems(parsed.items);
      setInspectingChunks(parsed.items.map((it) => it.text));
      if (Object.keys(parsed.patchedMeta).length > 0) {
        setInspectingBook((prev) => (prev && prev.id === docId ? { ...prev, ...parsed.patchedMeta } : prev));
      }
    } catch (err: any) {
      onShowToast?.(
        'warning',
        'Chưa mở được nội dung sách',
        err?.message || 'Giáo trình này chưa có đoạn trích hoặc vừa bị thu hồi.'
      );
    } finally {
      setIsFetchingChunks(false);
    }
  };

  const handleCancelJob = async (job: WorkerRecentJobItem) => {
    setBusyJobId(job.id);
    try {
      const res = await apiClient.post<{ message?: string }>(`/documents/worker/admin/jobs/${job.id}/cancel`, {});
      onShowToast?.('info', 'Đã hủy tác vụ Worker', res?.message || `Đã hủy job ${job.documentName}.`);
      await loadStatus(true);
    } catch (err: any) {
      onShowToast?.('error', 'Không hủy được tác vụ', err?.message || 'Lỗi khi hủy tác vụ Worker.');
    } finally {
      setBusyJobId(null);
    }
  };

  const handleRetryJob = async (job: WorkerRecentJobItem) => {
    setBusyJobId(job.id);
    try {
      const res = await apiClient.post<{ message?: string }>(`/documents/worker/admin/jobs/${job.id}/retry`, {});
      onShowToast?.('success', 'Đã đưa vào hàng đợi', res?.message || `Đã xếp lại ${job.documentName} cho Worker.`);
      await loadStatus(true);
    } catch (err: any) {
      onShowToast?.('error', 'Không chạy lại được', err?.message || 'Lỗi khi đưa job trở lại hàng đợi.');
    } finally {
      setBusyJobId(null);
    }
  };

  const nodes = cluster?.nodes || [];
  const offlineNodesCount = nodes.filter((n) => n.status === 'offline').length;
  const tokens = (cluster?.tokens || []).filter((t) => t.isActive);
  const recentJobs = cluster?.recentJobs || [];
  const qSum = cluster?.queueSummary || { pending: 0, processing: 0, completed: 0, failed: 0 };

  return (
    <div
      data-testid="admin-worker-panel"
      className="bg-white rounded-2xl border border-slate-200 p-5 shadow-2xs space-y-4"
    >
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 border-b border-slate-100 pb-4">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <div className="w-8 h-8 rounded-xl bg-teal-50 border border-[#008689]/25 text-[#008689] flex items-center justify-center">
              <Cpu className="w-4 h-4" />
            </div>
            <h3 className="text-sm font-extrabold text-slate-900">
              Cụm GPU / OCR Worker Phân tán (Nâng cấp LaTeX, Bảng &amp; Scan)
            </h3>
          </div>
          <p className="text-xs text-slate-500">
            Tải bộ Script Worker chạy trên nhiều máy trạm song song (GPU CUDA hoặc CPU); Server Azure tự chia việc không trùng lặp và nâng cấp RAG không gián đoạn.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <input
            type="text"
            data-testid="admin-worker-token-name-input"
            value={tokenNameInput}
            onChange={(e) => setTokenNameInput(e.target.value)}
            placeholder="Tên máy trạm..."
            className="px-3 py-2 rounded-xl border border-slate-200 bg-slate-50 text-xs font-semibold text-slate-800 outline-none focus:border-[#008689] w-44"
          />
          <button
            type="button"
            data-testid="admin-worker-download-kit-btn"
            disabled={downloadingKit}
            onClick={() => void handleDownloadKit()}
            className="px-3.5 py-2 rounded-xl bg-[#008689] hover:bg-[#006f72] text-white text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer disabled:opacity-60 shadow-xs"
          >
            {downloadingKit ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Download className="w-3.5 h-3.5" />}
            <span>{downloadingKit ? 'Đang đóng gói...' : 'Tải gói Worker (.zip)'}</span>
          </button>
          <button
            type="button"
            data-testid="admin-worker-refresh-btn"
            disabled={loading}
            onClick={() => void loadStatus()}
            className="px-3 py-2 rounded-xl border border-slate-200 bg-slate-50 hover:bg-slate-100 text-xs font-bold text-slate-700 inline-flex items-center gap-1.5 cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin text-[#008689]' : ''}`} />
            <span>Làm mới</span>
          </button>
        </div>
      </div>

      {/* Hướng dẫn cài đặt & di chuyển ổ đĩa nhanh */}
      <div className="rounded-xl bg-teal-50/50 border border-[#008689]/20 p-3.5 text-xs text-slate-700 space-y-1">
        <p className="font-bold text-[#008689]">Hướng dẫn cài đặt &amp; tối ưu dung lượng ổ đĩa:</p>
        <ul className="list-disc pl-4 space-y-0.5 text-[11px] leading-relaxed text-slate-600">
          <li>
            <strong>Đặt thư mục:</strong> Nên giải nén sang ổ còn rộng (VD: <code className="px-1 py-0.5 rounded bg-white border border-slate-200 font-mono text-[10px]">D:\QuizGenWorker</code>, cần ~6–8 GB cho gói CUDA &amp; model OCR), tránh đặt ở ổ <code className="px-1 py-0.5 rounded bg-white border border-slate-200 font-mono text-[10px]">C:\</code> nếu sắp đầy.
          </li>
          <li>
            <strong>Chạy 1 chạm:</strong> Bấm đúp <code className="px-1 py-0.5 rounded bg-white border border-slate-200 font-mono text-[10px]">start_worker.bat</code> (Windows) hoặc <code className="px-1 py-0.5 rounded bg-white border border-slate-200 font-mono text-[10px]">./start_worker.sh</code> (Linux/Mac). Script tự tạo <code className="px-1 py-0.5 rounded bg-white border border-slate-200 font-mono text-[10px]">.venv</code> + <code className="px-1 py-0.5 rounded bg-white border border-slate-200 font-mono text-[10px]">.cache</code> ngay bên trong thư mục giải nén (không ghi vào ổ C: nếu đặt ở ổ D:).
          </li>
          <li>
            <strong>Chuyển sang ổ khác:</strong> Chuyển trước khi chạy thì không mất gì. Nếu đã cài xong <code className="px-1 py-0.5 rounded bg-white border border-slate-200 font-mono text-[10px]">.venv</code> mới chuyển ổ, chỉ cần xóa thư mục <code className="px-1 py-0.5 rounded bg-white border border-slate-200 font-mono text-[10px]">.venv</code> rồi chạy lại <code className="px-1 py-0.5 rounded bg-white border border-slate-200 font-mono text-[10px]">start_worker.bat</code> (cấu hình &amp; token trong <code className="px-1 py-0.5 rounded bg-white border border-slate-200 font-mono text-[10px]">worker_config.json</code> vẫn giữ nguyên).
          </li>
        </ul>
      </div>

      {/* Hàng đợi tóm tắt */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
        <div className="p-3 rounded-xl bg-emerald-50/70 border border-emerald-200">
          <p className="text-[11px] font-bold text-emerald-700">Worker đang Online</p>
          <p className="text-xl font-black text-emerald-900 mt-0.5 tabular-nums">{cluster?.onlineWorkers ?? 0}</p>
        </div>
        <div className="p-3 rounded-xl bg-amber-50/70 border border-amber-200">
          <p className="text-[11px] font-bold text-amber-700">Đang chờ trong hàng đợi</p>
          <p className="text-xl font-black text-amber-900 mt-0.5 tabular-nums">{qSum.pending}</p>
        </div>
        <div className="p-3 rounded-xl bg-blue-50/70 border border-blue-200">
          <p className="text-[11px] font-bold text-blue-700">Đang nâng cấp GPU</p>
          <p className="text-xl font-black text-blue-900 mt-0.5 tabular-nums">{qSum.processing}</p>
        </div>
        <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
          <p className="text-[11px] font-bold text-slate-600">Đã nâng cấp xong</p>
          <p className="text-xl font-black text-slate-900 mt-0.5 tabular-nums">{qSum.completed}</p>
        </div>
      </div>

      {/* Danh sách máy trạm */}
      <div className="space-y-2">
        <div className="flex items-center justify-between gap-2">
          <h4 className="text-xs font-bold text-slate-700 flex items-center gap-1.5">
            <Server className="w-3.5 h-3.5 text-[#008689]" />
            <span>Máy trạm kết nối ({nodes.length})</span>
          </h4>
          {offlineNodesCount > 0 && (
            <button
              type="button"
              data-testid="admin-worker-clear-offline-btn"
              disabled={clearingOffline}
              onClick={() => void handleClearOfflineNodes()}
              className="px-2.5 py-1 rounded-lg border border-slate-200 bg-white hover:bg-rose-50 hover:border-rose-200 text-[11px] font-semibold text-slate-600 hover:text-rose-700 inline-flex items-center gap-1 cursor-pointer disabled:opacity-50"
              title="Xóa các thẻ máy trạm cũ đã ngắt kết nối"
            >
              <Trash2 className="w-3 h-3" />
              <span>Dọn máy Offline ({offlineNodesCount})</span>
            </button>
          )}
        </div>
        {nodes.length === 0 ? (
          <div className="p-4 rounded-xl border border-dashed border-slate-200 text-center text-xs text-slate-400">
            Chưa có máy trạm Worker nào kết nối. Bấm &ldquo;Tải gói Worker (.zip)&rdquo; phía trên để chạy trên máy cá nhân hoặc GPU workstation.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {nodes.map((node) => (
              <div
                key={node.id}
                className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/60 flex items-center justify-between gap-3"
              >
                <div className="space-y-1.5 min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span
                      className={`w-2 h-2 rounded-full shrink-0 ${
                        node.status === 'online' ? 'bg-emerald-500' : 'bg-slate-300'
                      }`}
                    />
                    <span className="text-xs font-bold text-slate-900 truncate">{node.hostname || node.id}</span>
                    <span className="px-1.5 py-0.5 rounded bg-white border border-slate-200 text-[10px] font-mono font-bold text-[#008689]">
                      {node.deviceType.toUpperCase()}
                    </span>
                    <span className="text-[10px] text-slate-400 font-mono truncate">{node.id}</span>
                  </div>
                  <p className="text-[11px] text-slate-600 truncate">
                    {node.gpuName
                      ? `${node.gpuName} (${node.vramMb} MB VRAM)`
                      : `${node.cpuCores} nhân CPU`}{' '}
                    • Đã xử lý {node.processedCount} cuốn
                    {node.status === 'offline' && node.lastHeartbeatAt
                      ? ` • Tắt lúc ${formatWorkerDateTime(node.lastHeartbeatAt)}`
                      : ''}
                  </p>
                  {node.currentDocName && (
                    <div className="space-y-1 pt-0.5">
                      <div className="flex items-center justify-between gap-2 text-[11px] font-semibold text-blue-700">
                        <span className="inline-flex items-center gap-1 min-w-0 truncate">
                          <Sparkles className="w-3 h-3 shrink-0" />
                          <span className="truncate">
                            Đang chạy: {node.currentDocName} ({node.currentProgress}%)
                          </span>
                        </span>
                        {node.currentDocId && (
                          <button
                            type="button"
                            data-testid={`admin-worker-node-preview-btn-${node.id}`}
                            onClick={() =>
                              void openDocumentPreview(
                                node.currentDocId!,
                                node.currentDocName!,
                                0,
                                0,
                                'processing',
                                null,
                                node.currentProgress
                              )
                            }
                            className="shrink-0 text-[10.5px] font-bold text-[#008689] hover:underline inline-flex items-center gap-0.5 cursor-pointer"
                          >
                            <Eye className="w-3 h-3" />
                            <span>Xem</span>
                          </button>
                        )}
                      </div>
                      <div className="w-full bg-slate-200/70 h-1.5 rounded-full overflow-hidden">
                        <div
                          className="bg-blue-600 h-1.5 rounded-full transition-all duration-300"
                          style={{ width: `${Math.max(5, Math.min(100, node.currentProgress || 5))}%` }}
                        />
                      </div>
                    </div>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Token đang hoạt động */}
      {tokens.length > 0 && (
        <div className="pt-2 border-t border-slate-100 space-y-2">
          <h4 className="text-xs font-bold text-slate-700 flex items-center gap-1.5">
            <KeyRound className="w-3.5 h-3.5 text-amber-600" />
            <span>Token xác thực đang bật ({tokens.length})</span>
          </h4>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
            {tokens.map((t) => {
              const isBusyTok = (t.activeNodesCount || 0) > 0;
              return (
                <div
                  key={t.id}
                  className="flex items-center justify-between gap-2 px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 text-[11px]"
                >
                  <div className="min-w-0 space-y-0.5">
                    <div className="flex items-center gap-1.5">
                      <span
                        className={`w-2 h-2 rounded-full shrink-0 ${
                          isBusyTok ? 'bg-emerald-500' : 'bg-slate-300'
                        }`}
                      />
                      <span className="font-bold text-slate-800 truncate">{t.name}</span>
                      <span className="font-mono text-slate-400 text-[10px]">{t.tokenPrefix}</span>
                    </div>
                    <p className="text-[10px] text-slate-500 truncate">
                      {isBusyTok
                        ? `Đang kết nối (${t.activeNodesCount} máy)`
                        : t.lastUsedAt
                          ? `Rảnh • Dùng cuối: ${formatWorkerDateTime(t.lastUsedAt)}`
                          : 'Chưa từng kết nối • Có thể thu hồi'}
                    </p>
                    <p className="text-[9.5px] text-slate-400">Tạo lúc: {formatWorkerDateTime(t.createdAt)}</p>
                  </div>
                  <button
                    type="button"
                    data-testid={`admin-worker-revoke-token-btn-${t.id}`}
                    disabled={revokingId === t.id}
                    onClick={() => void handleRevokeToken(t.id)}
                    className="shrink-0 px-2 py-1 rounded-lg border border-rose-200 bg-white hover:bg-rose-50 text-rose-600 hover:text-rose-700 font-bold inline-flex items-center gap-1 cursor-pointer disabled:opacity-50"
                    title="Thu hồi Token này để ngắt kết nối máy trạm"
                  >
                    <ShieldOff className="w-3 h-3" />
                    <span>Thu hồi</span>
                  </button>
                </div>
              );
            })}
          </div>
        </div>
      )}

      <AdminWorkerJobsTable
        jobs={recentJobs}
        busyJobId={busyJobId}
        onPreviewDocument={(job) =>
          void openDocumentPreview(
            job.documentId,
            job.documentName,
            job.documentTotalPages || 0,
            job.documentChaptersCount || 0,
            job.workerStatus || (job.status === 'completed' ? 'completed' : 'none'),
            job.completedAt,
            job.progress
          )
        }
        onCancelJob={(job) => void handleCancelJob(job)}
        onRetryJob={(job) => void handleRetryJob(job)}
      />

      {/* Cấu hình Luồng Worker & Xử lý Phân tán */}
      <div className="pt-3 border-t border-slate-100 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h4 className="text-xs font-extrabold text-slate-900 flex items-center gap-1.5">
              <Sliders className="w-3.5 h-3.5 text-[#008689]" />
              <span>Cấu hình Luồng Worker &amp; Xử lý Phân tán</span>
            </h4>
            <p className="text-[11px] text-slate-500 mt-0.5">
              Điều phối tác vụ tách ảnh/công thức scan nặng sang cụm Worker GPU/CPU, thời hạn giữ khóa và tự động thử lại.
            </p>
          </div>
          <button
            type="button"
            data-testid="admin-worker-config-save-btn"
            disabled={savingWorkerCfg}
            onClick={() => void handleSaveWorkerConfig()}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-[#008689] hover:bg-[#006f72] text-white text-xs font-bold shadow-xs cursor-pointer disabled:opacity-60"
          >
            {savingWorkerCfg ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />}
            <span>Lưu cấu hình Worker</span>
          </button>
        </div>

        {cfgFeedback && (
          <div
            className={`px-3.5 py-2 rounded-xl border text-xs font-semibold flex items-center gap-2 ${
              cfgFeedback.isError
                ? 'bg-rose-50 border-rose-200 text-rose-800'
                : 'bg-teal-50 border-teal-200 text-teal-800'
            }`}
          >
            {cfgFeedback.isError ? (
              <AlertTriangle className="w-4 h-4 shrink-0" />
            ) : (
              <ShieldCheck className="w-4 h-4 shrink-0" />
            )}
            <span>{cfgFeedback.text}</span>
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <label className="flex items-start gap-2.5 p-3 rounded-xl bg-slate-50 border border-slate-200 cursor-pointer">
            <input
              type="checkbox"
              data-testid="admin-worker-dispatch-enabled-checkbox"
              checked={workerDispatchEnabled}
              onChange={(e) => setWorkerDispatchEnabled(e.target.checked)}
              className="mt-0.5 w-4 h-4 rounded border-slate-300 text-[#008689] focus:ring-[#008689]"
            />
            <span className="text-xs leading-snug">
              <strong className="block text-slate-800">Tự động tách tác vụ sang Worker GPU/CPU</strong>
              <span className="text-[10px] text-slate-500">Đẩy phần ảnh, bảng biểu và công thức khó vào hàng đợi Worker</span>
            </span>
          </label>

          <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
            <label htmlFor="admin-worker-lease-ttl-input" className="block text-[11px] text-slate-700 font-bold mb-1">
              Thời gian giữ khóa (lease TTL, giây)
            </label>
            <input
              id="admin-worker-lease-ttl-input"
              type="number"
              min={60}
              max={1800}
              data-testid="admin-worker-lease-ttl-input"
              value={leaseDraft ?? String(workerLeaseTtl)}
              onChange={(e) => {
                const v = e.target.value;
                if (v === '' || /^\d+$/.test(v)) setLeaseDraft(v);
              }}
              onBlur={() => {
                const next = clampInt(leaseDraft ?? workerLeaseTtl, 60, 1800, workerLeaseTtl);
                setWorkerLeaseTtl(next);
                setLeaseDraft(null);
              }}
              className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-bold text-slate-900"
            />
            <span className="text-[10px] text-slate-500 mt-0.5 block">60 – 1800 giây (mặc định 300s)</span>
          </div>

          <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
            <label htmlFor="admin-worker-max-attempts-input" className="block text-[11px] text-slate-700 font-bold mb-1">
              Số lần thử lại tối đa khi lỗi
            </label>
            <input
              id="admin-worker-max-attempts-input"
              type="number"
              min={1}
              max={10}
              data-testid="admin-worker-max-attempts-input"
              value={attemptsDraft ?? String(workerMaxAttempts)}
              onChange={(e) => {
                const v = e.target.value;
                if (v === '' || /^\d+$/.test(v)) setAttemptsDraft(v);
              }}
              onBlur={() => {
                const next = clampInt(attemptsDraft ?? workerMaxAttempts, 1, 10, workerMaxAttempts);
                setWorkerMaxAttempts(next);
                setAttemptsDraft(null);
              }}
              className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-bold text-slate-900"
            />
            <span className="text-[10px] text-slate-500 mt-0.5 block">1 – 10 lần (mặc định 3 lần)</span>
          </div>

          <label className="flex items-start gap-2.5 p-3 rounded-xl bg-slate-50 border border-slate-200 cursor-pointer">
            <input
              type="checkbox"
              data-testid="admin-worker-auto-retry-checkbox"
              checked={workerAutoRetry}
              onChange={(e) => setWorkerAutoRetry(e.target.checked)}
              className="mt-0.5 w-4 h-4 rounded border-slate-300 text-[#008689] focus:ring-[#008689]"
            />
            <span className="text-xs leading-snug">
              <strong className="block text-slate-800">Tự động trả job về hàng đợi khi rớt kết nối</strong>
              <span className="text-[10px] text-slate-500">Thu hồi job hết hạn lease để máy trạm khác nhận tiếp</span>
            </span>
          </label>
        </div>
      </div>

      {inspectingBook && (
        <InspectChunksModal
          inspectingBook={inspectingBook}
          onClose={() => setInspectingBook(null)}
          isFetchingChunks={isFetchingChunks}
          inspectingChunks={inspectingChunks}
          inspectingChunkItems={inspectingChunkItems}
          onRefresh={() =>
            void openDocumentPreview(
              inspectingBook.id,
              inspectingBook.name,
              inspectingBook.totalPages,
              inspectingBook.chaptersCount,
              inspectingBook.workerStatus || 'none',
              inspectingBook.workerCompletedAt,
              inspectingBook.workerProgress
            )
          }
          onViewOriginal={(doc) => {
            const lower = (doc.name || '').toLowerCase();
            setOriginalPreviewFile({
              url: resolveApiUrl(`/api/v1/documents/${doc.id}/download?inline=true`),
              name: doc.name,
              size: doc.totalPages ? `${doc.totalPages} trang` : undefined,
              type: lower.endsWith('.pdf') ? 'pdf' : lower.endsWith('.docx') || lower.endsWith('.doc') ? 'docx' : 'file',
            });
          }}
        />
      )}

      {originalPreviewFile && (
        <DocumentPreviewModal
          isOpen={Boolean(originalPreviewFile)}
          fileUrl={originalPreviewFile.url}
          fileName={originalPreviewFile.name}
          fileSize={originalPreviewFile.size}
          fileType={originalPreviewFile.type}
          onClose={() => setOriginalPreviewFile(null)}
          onDownload={() => {
            void downloadFileSafely(originalPreviewFile.name, originalPreviewFile.url, onShowToast);
          }}
        />
      )}
    </div>
  );
};

export default AdminWorkerPanel;
