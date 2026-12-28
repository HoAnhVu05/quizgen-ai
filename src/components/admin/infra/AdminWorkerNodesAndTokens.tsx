import React from 'react';
import { Eye, KeyRound, Server, ShieldOff, Sparkles, Trash2 } from 'lucide-react';
import { formatWorkerDateTime } from '../../textbook/WorkerStatusBadge';
import { WorkerNodeItem, WorkerTokenItem } from './workerPanelTypes';

export interface AdminWorkerNodesAndTokensProps {
  nodes: WorkerNodeItem[];
  tokens: WorkerTokenItem[];
  offlineNodesCount: number;
  clearingOffline: boolean;
  revokingId: string | null;
  onClearOfflineNodes: () => void;
  onRevokeToken: (tokenId: string) => void;
  onPreviewNodeDoc: (node: WorkerNodeItem) => void;
}

export const AdminWorkerNodesAndTokens: React.FC<AdminWorkerNodesAndTokensProps> = ({
  nodes,
  tokens,
  offlineNodesCount,
  clearingOffline,
  revokingId,
  onClearOfflineNodes,
  onRevokeToken,
  onPreviewNodeDoc,
}) => (
  <>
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
            onClick={onClearOfflineNodes}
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
            <div key={node.id} className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/60 flex items-center justify-between gap-3">
              <div className="space-y-1.5 min-w-0 flex-1">
                <div className="flex items-center gap-2">
                  <span className={`w-2 h-2 rounded-full shrink-0 ${node.status === 'online' ? 'bg-emerald-500' : 'bg-slate-300'}`} />
                  <span className="text-xs font-bold text-slate-900 truncate">{node.hostname || node.id}</span>
                  <span className="px-1.5 py-0.5 rounded bg-white border border-slate-200 text-[10px] font-mono font-bold text-[#008689]">
                    {node.deviceType.toUpperCase()}
                  </span>
                  <span className="text-[10px] text-slate-400 font-mono truncate">{node.id}</span>
                </div>
                <p className="text-[11px] text-slate-600 truncate">
                  {node.gpuName ? `${node.gpuName} (${node.vramMb} MB VRAM)` : `${node.cpuCores} nhân CPU`}{' '}
                  • Đã xử lý {node.processedCount} cuốn
                  {node.status === 'offline' && node.lastHeartbeatAt ? ` • Tắt lúc ${formatWorkerDateTime(node.lastHeartbeatAt)}` : ''}
                </p>
                {node.currentDocName && (
                  <div className="space-y-1 pt-0.5">
                    <div className="flex items-center justify-between gap-2 text-[11px] font-semibold text-blue-700">
                      <span className="inline-flex items-center gap-1 min-w-0 truncate">
                        <Sparkles className="w-3 h-3 shrink-0" />
                        <span className="truncate">Đang chạy: {node.currentDocName} ({node.currentProgress}%)</span>
                      </span>
                      {node.currentDocId && (
                        <button
                          type="button"
                          data-testid={`admin-worker-node-preview-btn-${node.id}`}
                          onClick={() => onPreviewNodeDoc(node)}
                          className="shrink-0 text-[10.5px] font-bold text-[#008689] hover:underline inline-flex items-center gap-0.5 cursor-pointer"
                        >
                          <Eye className="w-3 h-3" />
                          <span>Xem</span>
                        </button>
                      )}
                    </div>
                    <div className="w-full bg-slate-200/70 h-1.5 rounded-full overflow-hidden">
                      <div className="bg-blue-600 h-1.5 rounded-full transition-all duration-300" style={{ width: `${Math.max(5, Math.min(100, node.currentProgress || 5))}%` }} />
                    </div>
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>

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
              <div key={t.id} className="flex items-center justify-between gap-2 px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 text-[11px]">
                <div className="min-w-0 space-y-0.5">
                  <div className="flex items-center gap-1.5">
                    <span className={`w-2 h-2 rounded-full shrink-0 ${isBusyTok ? 'bg-emerald-500' : 'bg-slate-300'}`} />
                    <span className="font-bold text-slate-800 truncate">{t.name}</span>
                    <span className="font-mono text-slate-400 text-[10px]">{t.tokenPrefix}</span>
                  </div>
                  <p className="text-[10px] text-slate-500 truncate">
                    {isBusyTok ? `Đang kết nối (${t.activeNodesCount} máy)` : t.lastUsedAt ? `Rảnh • Dùng cuối: ${formatWorkerDateTime(t.lastUsedAt)}` : 'Chưa từng kết nối'}
                  </p>
                  <p className="text-[9.5px] text-slate-400">Tạo lúc: {formatWorkerDateTime(t.createdAt)}</p>
                </div>
                <button
                  type="button"
                  data-testid={`admin-worker-revoke-token-btn-${t.id}`}
                  disabled={revokingId === t.id}
                  onClick={() => onRevokeToken(t.id)}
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
  </>
);

export default AdminWorkerNodesAndTokens;
