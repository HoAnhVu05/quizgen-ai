import React from 'react';
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Cpu,
  HardDrive,
  MemoryStick,
  RefreshCw,
  Server,
  Workflow,
  Zap,
} from 'lucide-react';
import { MicroserviceStatus, VmHardwareMetrics } from './adminTypes';

export interface AdminServicesTabProps {
  servicesStatus: MicroserviceStatus[];
  servicesLastUpdated?: string | null;
  isCheckingServices: boolean;
  handlePingServices: () => void;
  vmMetrics?: VmHardwareMetrics | null;
  isFetchingVmMetrics?: boolean;
  onRefreshVmMetrics?: () => void;
  onOpenPipelineMonitor?: () => void;
}

const fmtGbFromMb = (mb: number): string => {
  if (!Number.isFinite(mb) || mb <= 0) return '0 GB';
  return mb >= 1024 ? `${(mb / 1024).toFixed(2)} GB` : `${Math.round(mb)} MB`;
};

const barTone = (pct: number): string => {
  if (pct >= 85) return 'bg-rose-500';
  if (pct >= 65) return 'bg-amber-500';
  return 'bg-[#008689]';
};

export const AdminServicesTab: React.FC<AdminServicesTabProps> = ({
  servicesStatus,
  servicesLastUpdated,
  isCheckingServices,
  handlePingServices,
  vmMetrics = null,
  isFetchingVmMetrics = false,
  onRefreshVmMetrics,
  onOpenPipelineMonitor,
}) => {
  const history = vmMetrics?.history || [];
  const chartW = 640;
  const chartH = 150;
  const padX = 28;
  const padY = 14;
  const plotW = chartW - padX * 2;
  const plotH = chartH - padY * 2;

  const toPolyline = (vals: number[]): string => {
    if (vals.length === 0) return '';
    if (vals.length === 1) {
      const y = padY + plotH - (Math.min(100, Math.max(0, vals[0])) / 100) * plotH;
      return `${padX},${y} ${padX + plotW},${y}`;
    }
    return vals
      .map((v, idx) => {
        const x = padX + (idx / (vals.length - 1)) * plotW;
        const y = padY + plotH - (Math.min(100, Math.max(0, v)) / 100) * plotH;
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(' ');
  };

  const cpuPolyline = toPolyline(history.map((h) => h.cpuPercent));
  const memPolyline = toPolyline(history.map((h) => h.memoryPercent));

  return (
        <div className="space-y-5">
          <div className="bg-white border border-slate-200 rounded-2xl p-6 flex flex-col lg:flex-row lg:items-center justify-between gap-4 shadow-xs">
            <div>
              <div className="flex flex-wrap items-center gap-2.5">
                <h3 className="text-base font-bold text-slate-900 flex items-center gap-2">
                  <Server className="w-4 h-4 text-[#008689]" />
                  <span>Hạ tầng VM &amp; Cụm {servicesStatus.length} Microservices</span>
                </h3>
                <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-emerald-50 border border-emerald-200 text-[11px] font-semibold text-emerald-700 whitespace-nowrap tabular-nums">
                  <span className="relative flex h-2 w-2 shrink-0">
                    <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75" />
                    <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-500" />
                  </span>
                  <span>Thời gian thực{servicesLastUpdated ? ` • ${servicesLastUpdated}` : ''}</span>
                </span>
              </div>
              <p className="text-xs text-slate-500 mt-1">
                Theo dõi trực tiếp tài nguyên máy chủ (CPU, RAM, Ổ đĩa) cùng độ trễ API Gateway &amp; cụm dịch vụ cổng 8000–8008.
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2 shrink-0">
              {onOpenPipelineMonitor && (
                <button
                  type="button"
                  data-testid="admin-services-open-pipeline-btn"
                  onClick={onOpenPipelineMonitor}
                  className="flex items-center gap-1.5 px-3 py-2 bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold text-xs rounded-xl transition-colors cursor-pointer"
                >
                  <Workflow className="w-3.5 h-3.5 text-[#008689]" />
                  <span>Tiến trình nền (OCR/AI)</span>
                </button>
              )}
              {onRefreshVmMetrics && (
                <button
                  type="button"
                  data-testid="admin-services-vm-refresh-btn"
                  onClick={onRefreshVmMetrics}
                  disabled={isFetchingVmMetrics}
                  className="flex items-center gap-1.5 px-3 py-2 bg-white hover:bg-slate-50 border border-slate-200 text-slate-700 font-bold text-xs rounded-xl transition-colors cursor-pointer disabled:opacity-50"
                >
                  <RefreshCw className={`w-3.5 h-3.5 text-[#008689] ${isFetchingVmMetrics ? 'animate-spin' : ''}`} />
                  <span>Làm mới VM</span>
                </button>
              )}
              <button
                type="button"
                data-testid="admin-services-ping-all-btn"
                onClick={handlePingServices}
                disabled={isCheckingServices}
                className="flex items-center gap-2 px-4 py-2 bg-[#008689] hover:bg-[#006f72] text-white font-bold text-xs rounded-xl transition-all shadow-xs shrink-0 cursor-pointer"
              >
                <Zap className="w-3.5 h-3.5" />
                <span>Ping Kiểm tra {servicesStatus.length} Cổng</span>
              </button>
            </div>
          </div>

          {/* VM Hardware Telemetry Cards + Live CPU/RAM History Chart */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-stretch">
            <div className="lg:col-span-5 grid grid-cols-1 sm:grid-cols-3 lg:grid-cols-1 gap-3">
              {/* CPU Card */}
              <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-2xs space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-slate-700 flex items-center gap-1.5">
                    <Cpu className="w-4 h-4 text-[#008689]" />
                    CPU Hệ thống
                  </span>
                  <span className="text-sm font-extrabold text-slate-900 tabular-nums">
                    {vmMetrics ? `${vmMetrics.cpuPercent}%` : '--'}
                  </span>
                </div>
                <div className="w-full h-2 rounded-full bg-slate-100 overflow-hidden">
                  <div
                    className={`h-full rounded-full transition-all duration-300 ${barTone(vmMetrics?.cpuPercent || 0)}`}
                    style={{ width: `${Math.min(100, Math.max(2, vmMetrics?.cpuPercent || 0))}%` }}
                  />
                </div>
                <div className="flex items-center justify-between text-[11px] text-slate-500">
                  <span>{vmMetrics ? `${vmMetrics.cpuCores} vCPU • ${vmMetrics.architecture}` : 'Đang đọc /proc/stat...'}</span>
                  {vmMetrics?.loadAvg && vmMetrics.loadAvg.length > 0 && (
                    <span className="font-mono">Load: {vmMetrics.loadAvg.join(' / ')}</span>
                  )}
                </div>
              </div>

              {/* RAM Card */}
              <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-2xs space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-slate-700 flex items-center gap-1.5">
                    <MemoryStick className="w-4 h-4 text-indigo-600" />
                    Bộ nhớ RAM
                  </span>
                  <span className="text-sm font-extrabold text-slate-900 tabular-nums">
                    {vmMetrics ? `${vmMetrics.memory.percent}%` : '--'}
                  </span>
                </div>
                <div className="w-full h-2 rounded-full bg-slate-100 overflow-hidden">
                  <div
                    className={`h-full rounded-full transition-all duration-300 ${
                      (vmMetrics?.memory.percent || 0) >= 85 ? 'bg-rose-500' : 'bg-indigo-500'
                    }`}
                    style={{ width: `${Math.min(100, Math.max(2, vmMetrics?.memory.percent || 0))}%` }}
                  />
                </div>
                <div className="flex items-center justify-between text-[11px] text-slate-500">
                  <span>
                    {vmMetrics
                      ? `${fmtGbFromMb(vmMetrics.memory.usedMb)} / ${fmtGbFromMb(vmMetrics.memory.totalMb)}`
                      : 'Đang đọc /proc/meminfo...'}
                  </span>
                  {vmMetrics && (
                    <span>Khả dụng: {fmtGbFromMb(vmMetrics.memory.availableMb)}</span>
                  )}
                </div>
              </div>

              {/* Disk & Uptime Card */}
              <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-2xs space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-slate-700 flex items-center gap-1.5">
                    <HardDrive className="w-4 h-4 text-amber-600" />
                    Ổ đĩa &amp; Uptime
                  </span>
                  <span className="text-sm font-extrabold text-slate-900 tabular-nums">
                    {vmMetrics ? `${vmMetrics.disk.percent}%` : '--'}
                  </span>
                </div>
                <div className="w-full h-2 rounded-full bg-slate-100 overflow-hidden">
                  <div
                    className={`h-full rounded-full transition-all duration-300 ${
                      (vmMetrics?.disk.percent || 0) >= 85 ? 'bg-rose-500' : 'bg-amber-500'
                    }`}
                    style={{ width: `${Math.min(100, Math.max(2, vmMetrics?.disk.percent || 0))}%` }}
                  />
                </div>
                <div className="flex items-center justify-between text-[11px] text-slate-500">
                  <span>
                    {vmMetrics
                      ? `${vmMetrics.disk.usedGb} / ${vmMetrics.disk.totalGb} GB (${vmMetrics.disk.mountPath})`
                      : 'Đang kiểm tra dung lượng...'}
                  </span>
                  <span>Uptime: {vmMetrics?.uptimeFormatted || '--'}</span>
                </div>
              </div>
            </div>

            {/* Live Dual-Line SVG Time-Series Chart */}
            <div className="lg:col-span-7 bg-white border border-slate-200 rounded-2xl p-5 shadow-2xs flex flex-col justify-between space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h4 className="text-xs font-extrabold text-slate-900 flex items-center gap-1.5">
                    <Activity className="w-4 h-4 text-[#008689]" />
                    Biểu đồ Tải CPU &amp; RAM theo thời gian thực
                  </h4>
                  <p className="text-[11px] text-slate-500">
                    {vmMetrics
                      ? `Host: ${vmMetrics.hostname} • ${vmMetrics.platform} • ${history.length} mẫu gần nhất`
                      : 'Đang thu thập chuỗi dữ liệu từ Admin Service...'}
                  </p>
                </div>
                <div className="flex items-center gap-3 text-[11px] font-bold">
                  <span className="inline-flex items-center gap-1 text-[#008689]">
                    <span className="w-2.5 h-0.5 bg-[#008689] inline-block" /> CPU (%)
                  </span>
                  <span className="inline-flex items-center gap-1 text-indigo-600">
                    <span className="w-2.5 h-0.5 bg-indigo-500 inline-block" /> RAM (%)
                  </span>
                </div>
              </div>

              <div className="w-full overflow-hidden">
                <svg viewBox={`0 0 ${chartW} ${chartH}`} className="w-full h-44 select-none">
                  {[0, 25, 50, 75, 100].map((tick) => {
                    const y = padY + plotH - (tick / 100) * plotH;
                    return (
                      <g key={tick}>
                        <line
                          x1={padX}
                          y1={y}
                          x2={padX + plotW}
                          y2={y}
                          stroke="#e2e8f0"
                          strokeDasharray="3 3"
                          strokeWidth={1}
                        />
                        <text x={padX - 4} y={y + 3} textAnchor="end" fontSize="9" fill="#94a3b8">
                          {tick}%
                        </text>
                      </g>
                    );
                  })}

                  {memPolyline && (
                    <polyline
                      fill="none"
                      stroke="#6366f1"
                      strokeWidth="2.2"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      points={memPolyline}
                    />
                  )}
                  {cpuPolyline && (
                    <polyline
                      fill="none"
                      stroke="#008689"
                      strokeWidth="2.5"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      points={cpuPolyline}
                    />
                  )}

                  {history.length > 0 && (
                    <>
                      <text x={padX} y={chartH - 1} textAnchor="start" fontSize="9" fill="#64748b">
                        {history[0].timeLabel}
                      </text>
                      <text x={padX + plotW} y={chartH - 1} textAnchor="end" fontSize="9" fill="#64748b">
                        {history[history.length - 1].timeLabel}
                      </text>
                    </>
                  )}
                </svg>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {servicesStatus.map((svc) => {
              const isHealthy = svc.status === 'healthy';
              const isChecking = svc.status === 'checking';
              const latencyMs = svc.latencyMs ?? 0;
              const latencyTextColor = !isHealthy
                ? isChecking
                  ? 'text-slate-500'
                  : 'text-rose-600'
                : latencyMs >= 250
                  ? 'text-rose-600'
                  : latencyMs >= 80
                    ? 'text-amber-600'
                    : 'text-emerald-700';

              return (
              <div
                key={svc.port}
                className="bg-white border border-slate-200 rounded-2xl p-5 space-y-3.5 flex flex-col justify-between shadow-xs hover:border-[#008689]/40 transition-all"
              >
                <div className="space-y-2">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <span
                        className={`w-2.5 h-2.5 rounded-full ${
                          isHealthy
                            ? 'bg-emerald-500 animate-pulse'
                            : isChecking
                              ? 'bg-amber-400 animate-pulse'
                              : 'bg-rose-500'
                        }`}
                      />
                      <h4 className="font-bold text-sm text-slate-900">{svc.name}</h4>
                    </div>
                    <span className="text-xs font-mono font-bold px-2 py-0.5 rounded bg-slate-100 text-[#008689] border border-slate-200">
                      Port {svc.port}
                    </span>
                  </div>

                  <p className="text-xs text-slate-600 leading-relaxed">{svc.role}</p>

                  <div className="pt-2 border-t border-slate-100 space-y-1 text-[11px]">
                    <div className="flex items-center justify-between text-slate-500">
                      <span>Công nghệ:</span>
                      <span className="text-slate-800 font-mono font-medium">{svc.technology}</span>
                    </div>
                    <div className="flex items-center justify-between text-slate-500">
                      <span>Độ trễ phản hồi:</span>
                      <span className={`font-mono font-bold tabular-nums ${latencyTextColor}`}>
                        {isChecking ? '...' : isHealthy ? `${latencyMs} ms` : 'Offline'}
                      </span>
                    </div>
                    {svc.details && (
                      <div className="flex items-center justify-between text-slate-500 gap-2">
                        <span className="shrink-0">Thông số kỹ thuật:</span>
                        <span className="text-slate-700 font-mono text-[10px] truncate tabular-nums">{svc.details}</span>
                      </div>
                    )}
                  </div>
                </div>

                <div className="pt-2">
                  {isHealthy ? (
                    <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-emerald-700 bg-emerald-50 px-2.5 py-1 rounded-lg border border-emerald-200 w-full justify-center">
                      <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                      Sẵn sàng phục vụ (HTTP 200 OK)
                    </span>
                  ) : isChecking ? (
                    <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-amber-700 bg-amber-50 px-2.5 py-1 rounded-lg border border-amber-200 w-full justify-center">
                      Đang kiểm tra kết nối...
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-rose-700 bg-rose-50 px-2.5 py-1 rounded-lg border border-rose-200 w-full justify-center">
                      <AlertTriangle className="w-3.5 h-3.5 text-rose-600" />
                      Mất kết nối dịch vụ
                    </span>
                  )}
                </div>
              </div>
              );
            })}
          </div>
        </div>

  );
};
