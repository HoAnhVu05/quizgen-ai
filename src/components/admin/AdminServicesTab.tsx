import React from 'react';
import { AlertTriangle, CheckCircle2, RefreshCw, Server, Zap } from 'lucide-react';
import { MicroserviceStatus, VmHardwareMetrics } from './adminTypes';
import { AdminCoreInfraStrip } from './infra/AdminCoreInfraStrip';
import { AdminVmTelemetrySection } from './infra/AdminVmTelemetrySection';

export interface AdminServicesTabProps {
  servicesStatus: MicroserviceStatus[];
  servicesLastUpdated?: string | null;
  isCheckingServices: boolean;
  handlePingServices: () => void;
  vmMetrics?: VmHardwareMetrics | null;
  isFetchingVmMetrics?: boolean;
  onRefreshVmMetrics?: () => void;
  onOpenPipelineMonitor?: () => void;
  pipelineSummary?: any;
  pipelineTasks?: any[];
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

function normalizeTechLabel(tech: string): string {
  if (/minilm|legacy\s*vector/i.test(tech)) {
    return 'E5 Đa ngữ INT8 · PostgreSQL';
  }
  return tech.replace(/\bSQLite(?:\s+WAL)?\b/gi, 'PostgreSQL');
}

export const AdminServicesTab: React.FC<AdminServicesTabProps> = ({
  servicesStatus,
  servicesLastUpdated,
  isCheckingServices,
  handlePingServices,
  vmMetrics = null,
  isFetchingVmMetrics = false,
  onRefreshVmMetrics,
}) => {
  const onlineCount = servicesStatus.filter((s) => s.status === 'healthy').length;

  return (
    <div className="space-y-4">
      {/* Header 1 dòng gọn */}
      <div className="bg-white border border-slate-200 rounded-2xl px-4 py-3 flex flex-wrap items-center justify-between gap-3 shadow-sm">
        <div className="flex flex-wrap items-center gap-2.5">
          <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
            <Server className="w-4 h-4 text-[#008689]" />
            <span>Máy chủ &amp; {servicesStatus.length} Dịch vụ</span>
          </h3>
          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-emerald-50 border border-emerald-200 text-[11px] font-semibold text-emerald-700 whitespace-nowrap tabular-nums">
            <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
            <span>{onlineCount}/{servicesStatus.length} trực tuyến{servicesLastUpdated ? ` • ${servicesLastUpdated}` : ''}</span>
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          {onRefreshVmMetrics && (
            <button
              type="button"
              data-testid="admin-services-vm-refresh-btn"
              onClick={onRefreshVmMetrics}
              disabled={isFetchingVmMetrics}
              className="flex items-center gap-1.5 px-3 py-1.5 bg-white hover:bg-slate-50 border border-slate-200 text-slate-700 font-bold text-xs rounded-xl transition-colors cursor-pointer disabled:opacity-50"
            >
              <RefreshCw className={`w-3.5 h-3.5 text-[#008689] ${isFetchingVmMetrics ? 'animate-spin' : ''}`} />
              <span>Làm mới</span>
            </button>
          )}
          <button
            type="button"
            data-testid="admin-services-ping-all-btn"
            onClick={handlePingServices}
            disabled={isCheckingServices}
            className="flex items-center gap-1.5 px-3.5 py-1.5 bg-[#008689] hover:bg-[#006f72] text-white font-bold text-xs rounded-xl transition-all shadow-sm shrink-0 cursor-pointer disabled:opacity-60"
          >
            <Zap className="w-3.5 h-3.5" />
            <span>Kiểm tra cổng</span>
          </button>
        </div>
      </div>

      {/* Hàng 1: CPU / RAM / Ổ đĩa & Uptime + Biểu đồ tải CPU & RAM */}
      <AdminVmTelemetrySection vmMetrics={vmMetrics} />

      {/* Hàng 2: Dải trạng thái Hạ tầng lõi thật (PostgreSQL · Redis · R2 · Backup) */}
      <AdminCoreInfraStrip coreInfra={vmMetrics?.coreInfra} />

      {/* Hàng 3: Bảng Microservices siêu gọn (1 dòng / dịch vụ) */}
      <div className="bg-white border border-slate-200 rounded-2xl shadow-sm overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-100 flex items-center justify-between gap-2">
          <h4 className="text-xs font-extrabold text-slate-900">Danh mục Microservices (8000–8009)</h4>
          <span className="text-[11px] font-mono text-slate-500">E5 Đa ngữ INT8 · PostgreSQL</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs border-collapse">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 text-[10.5px] uppercase tracking-wider text-slate-500 font-bold">
                <th className="py-2.5 px-4">Dịch vụ</th>
                <th className="py-2.5 px-3">Cổng</th>
                <th className="py-2.5 px-3">Vai trò</th>
                <th className="py-2.5 px-3">Công nghệ</th>
                <th className="py-2.5 px-3 text-right">Độ trễ</th>
                <th className="py-2.5 px-4 text-right">Trạng thái</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {servicesStatus.map((svc) => {
                const isHealthy = svc.status === 'healthy';
                const isChecking = svc.status === 'checking';
                const latencyMs = svc.latencyMs ?? 0;
                const latCls = !isHealthy
                  ? isChecking ? 'text-slate-500' : 'text-rose-600'
                  : latencyMs >= 250 ? 'text-rose-600' : latencyMs >= 80 ? 'text-amber-600' : 'text-emerald-700';

                return (
                  <tr key={svc.port} className="hover:bg-slate-50/70 transition-colors">
                    <td className="py-2.5 px-4 font-bold text-slate-900 whitespace-nowrap">
                      <span className="inline-flex items-center gap-2">
                        <span className={`w-2 h-2 rounded-full shrink-0 ${isHealthy ? 'bg-emerald-500' : isChecking ? 'bg-amber-400 animate-pulse' : 'bg-rose-500'}`} />
                        {svc.name}
                      </span>
                    </td>
                    <td className="py-2.5 px-3 font-mono text-[11px] font-bold text-[#008689] whitespace-nowrap">:{svc.port}</td>
                    <td className="py-2.5 px-3 text-slate-600 max-w-xs truncate" title={svc.role}>{svc.role}</td>
                    <td className="py-2.5 px-3 font-mono text-[10.5px] text-slate-700 whitespace-nowrap">{normalizeTechLabel(svc.technology)}</td>
                    <td className={`py-2.5 px-3 font-mono font-bold text-right whitespace-nowrap tabular-nums ${latCls}`}>
                      {isChecking ? '...' : isHealthy ? `${latencyMs} ms` : '—'}
                    </td>
                    <td className="py-2.5 px-4 text-right whitespace-nowrap">
                      {isHealthy ? (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-700 text-[10.5px] font-bold">
                          <CheckCircle2 className="w-3 h-3" /> Sẵn sàng
                        </span>
                      ) : isChecking ? (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-amber-50 border border-amber-200 text-amber-700 text-[10.5px] font-bold">
                          Đang kiểm tra
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-rose-50 border border-rose-200 text-rose-700 text-[10.5px] font-bold">
                          <AlertTriangle className="w-3 h-3" /> Mất kết nối
                        </span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};

export default AdminServicesTab;
