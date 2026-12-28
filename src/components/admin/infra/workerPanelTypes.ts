import { UploadPolicyConfig } from '../../../utils/systemConfig';
import { WorkerRecentJobItem } from '../AdminWorkerJobsTable';

export type WorkerModerationFields = UploadPolicyConfig['moderation'] & {
  worker_dispatch_enabled?: boolean;
  worker_lease_ttl_seconds?: number;
  worker_max_attempts?: number;
  worker_auto_retry_on_fail?: boolean;
};

export const WORKER_CFG_DEFAULTS = {
  worker_dispatch_enabled: true,
  worker_lease_ttl_seconds: 300,
  worker_max_attempts: 3,
  worker_auto_retry_on_fail: true,
};

export function clampInt(raw: string | number, min: number, max: number, fallback: number): number {
  const num = typeof raw === 'number' ? raw : parseInt(String(raw).trim(), 10);
  if (!Number.isFinite(num)) return fallback;
  return Math.max(min, Math.min(max, Math.round(num)));
}

export interface WorkerNodeItem {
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

export interface WorkerTokenItem {
  id: string;
  name: string;
  tokenPrefix: string;
  isActive: boolean;
  createdBy?: string | null;
  createdAt?: string | null;
  lastUsedAt?: string | null;
  activeNodesCount?: number;
}

export interface WorkerClusterResponse {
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
