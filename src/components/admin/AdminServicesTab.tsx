import React, { useState } from 'react';
import { Activity, AlertTriangle, CheckCircle2, Cpu, HardDrive, MemoryStick, RefreshCw, Server, Workflow, Zap } from 'lucide-react';
import { MicroserviceStatus, VmHardwareMetrics } from './adminTypes';
import { AdminWorkerPanel } from './AdminWorkerPanel';
import { AdminMoodleInstitutionsPanel } from './AdminMoodleInstitutionsPanel';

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
  pipelineSummary = null,
  pipelineTasks = [],
  onShowToast,
}) => {
  const [vmHoverIdx, setVmHoverIdx] = useState<number | null>(null);
  const history = vmMetrics?.history || [];
  const chartW = 640;
  const chartH = 155;
  const padX = 28;
  const padY = 14;
  const plotW = chartW - padX * 2;
  const plotH = chartH - padY * 2;

  const toPoints = (vals: number[]): Array<{ x: number; y: number }> => {
    if (vals.length === 0) return [];
    if (vals.length === 1) {
      const y = padY + plotH - (Math.min(100, Math.max(0, vals[0])) / 100) * plotH;
      return [
        { x: padX, y },
        { x: padX + plotW, y },
      ];
    }
    return vals.map((v, idx) => ({
      x: padX + (idx / (vals.length - 1)) * plotW,
      y: padY + plotH - (Math.min(100, Math.max(0, v)) / 100) * plotH,
    }));
  };

  /** Tạo đường cong Catmull-Rom cubic Bezier mượt mà từ chuỗi tọa độ thực tế. */
  const toSmoothPath = (pts: Array<{ x: number; y: number }>): string => {
    if (pts.length === 0) return '';
    if (pts.length === 1) return `M ${pts[0].x.toFixed(1)} ${pts[0].y.toFixed(1)}`;
    let d = `M ${pts[0].x.toFixed(1)} ${pts[0].y.toFixed(1)}`;
    for (let i = 0; i < pts.length - 1; i++) {
      const p0 = pts[Math.max(0, i - 1)];
      const p1 = pts[i];
      const p2 = pts[i + 1];
      const p3 = pts[Math.min(pts.length - 1, i + 2)];
      const cp1x = p1.x + (p2.x - p0.x) / 6;
      const cp1y = Math.max(padY, Math.min(padY + plotH, p1.y + (p2.y - p0.y) / 6));
      const cp2x = p2.x - (p3.x - p1.x) / 6;
      const cp2y = Math.max(padY, Math.min(padY + plotH, p2.y - (p3.y - p1.y) / 6));
      d += ` C ${cp1x.toFixed(1)} ${cp1y.toFixed(1)}, ${cp2x.toFixed(1)} ${cp2y.toFixed(1)}, ${p2.x.toFixed(1)} ${p2.y.toFixed(1)}`;
    }
    return d;
  };

  const toAreaPath = (pts: Array<{ x: number; y: number }>, linePath: string): string => {
    if (!linePath || pts.length < 2) return '';
    const baseY = (padY + plotH).toFixed(1);
    return `${linePath} L ${pts[pts.length - 1].x.toFixed(1)} ${baseY} L ${pts[0].x.toFixed(1)} ${baseY} Z`;
  };

  const cpuPts = toPoints(history.map((h) => h.cpuPercent));
  const memPts = toPoints(history.map((h) => h.memoryPercent));
  const cpuPath = toSmoothPath(cpuPts);
  const memPath = toSmoothPath(memPts);
  const cpuArea = toAreaPath(cpuPts, cpuPath);
  const memArea = toAreaPath(memPts, memPath);
  const lastCpuPt = cpuPts[cpuPts.length - 1];
  const lastMemPt = memPts[memPts.length - 1];

  const runningTasks = (pipelineTasks || []).filter((t) =>
    ['uploading', 'extracting', 'embedding', 'generating'].includes(String(t?.status || '').toLowerCase())
  );
  const docOcrCount =
    pipelineSummary?.activeByType?.documentOcr ??
    runningTasks.filter((t) => t.type === 'document' && (t.status === 'uploading' || t.status === 'extracting')).length;
  const ragVecCount =
    pipelineSummary?.activeByType?.ragVector ??
    runningTasks.filter((t) => t.type === 'rag_batch' || (t.type === 'document' && t.status === 'embedding')).length;
  const examGenCount =
    pipelineSummary?.activeByType?.examAi ??
    runningTasks.filter((t) => t.type === 'exam' && t.status === 'generating').length;

  return (
        <div className="space-y-4">
          <div className="bg-white border border-slate-200 rounded-2xl px-4 py-3 flex flex-wrap items-center justify-between gap-3 shadow-sm">
            <div className="flex flex-wrap items-center gap-2.5">
              <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                <Server className="w-4 h-4 text-[#008689]" />
                <span>Hạ tầng VM &amp; {servicesStatus.length} Microservices</span>
              </h3>
              <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-emerald-50 border border-emerald-200 text-[11px] font-semibold text-emerald-700 whitespace-nowrap tabular-nums">
                <span className="relative flex h-2 w-2 shrink-0">
                  <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75" />
                  <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-500" />
                </span>
                <span>Thời gian thực{servicesLastUpdated ? ` • ${servicesLastUpdated}` : ''}</span>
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
                  <span>Làm mới VM</span>
                </button>
              )}
              <button
                type="button"
                data-testid="admin-services-ping-all-btn"
                onClick={handlePingServices}
                disabled={isCheckingServices}
                className="flex items-center gap-1.5 px-3.5 py-1.5 bg-[#008689] hover:bg-[#006f72] text-white font-bold text-xs rounded-xl transition-all shadow-sm shrink-0 cursor-pointer"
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
              <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-sm space-y-2">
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
              <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-sm space-y-2">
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
              <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-sm space-y-2">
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
            <div className="lg:col-span-7 bg-white border border-slate-200 rounded-2xl p-5 shadow-sm flex flex-col justify-between space-y-3">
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
                  <defs>
                    <linearGradient id="vmCpuAreaGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#008689" stopOpacity="0.22" />
                      <stop offset="100%" stopColor="#008689" stopOpacity="0.01" />
                    </linearGradient>
                    <linearGradient id="vmMemAreaGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#6366f1" stopOpacity="0.18" />
                      <stop offset="100%" stopColor="#6366f1" stopOpacity="0.01" />
                    </linearGradient>
                  </defs>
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

                  {memArea && <path d={memArea} fill="url(#vmMemAreaGrad)" />}
                  {cpuArea && <path d={cpuArea} fill="url(#vmCpuAreaGrad)" />}

                  {memPath && (
                    <path
                      d={memPath}
                      fill="none"
                      stroke="#6366f1"
                      strokeWidth="2.2"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      className="transition-all duration-500 ease-out"
                    />
                  )}
                  {cpuPath && (
                    <path
                      d={cpuPath}
                      fill="none"
                      stroke="#008689"
                      strokeWidth="2.6"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      className="transition-all duration-500 ease-out"
                    />
                  )}
                  {lastMemPt && (
                    <circle cx={lastMemPt.x} cy={lastMemPt.y} r="3.5" fill="#6366f1" stroke="#ffffff" strokeWidth="1.5" />
                  )}
                  {lastCpuPt && (
                    <circle cx={lastCpuPt.x} cy={lastCpuPt.y} r="4" fill="#008689" stroke="#ffffff" strokeWidth="1.5" />
                  )}

                  {vmHoverIdx !== null && cpuPts[vmHoverIdx] && memPts[vmHoverIdx] && history[vmHoverIdx] && (
                    <g className="pointer-events-none">
                      <line
                        x1={cpuPts[vmHoverIdx].x}
                        y1={padY}
                        x2={cpuPts[vmHoverIdx].x}
                        y2={padY + plotH}
                        stroke="#008689"
                        strokeOpacity="0.4"
                        strokeWidth="1.2"
                        strokeDasharray="3 3"
                      />
                      <circle cx={memPts[vmHoverIdx].x} cy={memPts[vmHoverIdx].y} r="7.5" fill="#6366f1" fillOpacity="0.2" />
                      <circle cx={memPts[vmHoverIdx].x} cy={memPts[vmHoverIdx].y} r="4" fill="#ffffff" stroke="#6366f1" strokeWidth="2.2" />
                      <circle cx={cpuPts[vmHoverIdx].x} cy={cpuPts[vmHoverIdx].y} r="8.5" fill="#008689" fillOpacity="0.22" />
                      <circle cx={cpuPts[vmHoverIdx].x} cy={cpuPts[vmHoverIdx].y} r="4.5" fill="#ffffff" stroke="#008689" strokeWidth="2.4" />
                      <g
                        transform={`translate(${Math.min(
                          chartW - 166,
                          Math.max(padX + 4, cpuPts[vmHoverIdx].x - 80)
                        )}, ${Math.max(2, Math.min(cpuPts[vmHoverIdx].y, memPts[vmHoverIdx].y) - 30)})`}
                      >
                        <rect width="160" height="22" rx="6" fill="#0f172a" fillOpacity="0.93" />
                        <text x="80" y="14.5" textAnchor="middle" fill="#ffffff" fontSize="9.5" fontWeight="700">
                          {`${history[vmHoverIdx].timeLabel} · CPU ${history[vmHoverIdx].cpuPercent.toFixed(0)}% · RAM ${history[vmHoverIdx].memoryPercent.toFixed(0)}%`}
                        </text>
                      </g>
                    </g>
                  )}

                  {history.length > 0 && cpuPts.map((pt, idx) => {
                    const hitW = Math.max(12, plotW / Math.max(history.length, 1));
                    return (
                      <rect
                        key={`vm-hit-${idx}`}
                        x={Math.max(padX, pt.x - hitW / 2)}
                        y={padY}
                        width={hitW}
                        height={plotH}
                        fill="transparent"
                        onMouseEnter={() => setVmHoverIdx(idx)}
                        onMouseLeave={() => setVmHoverIdx(null)}
                      />
                    );
                  })}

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

          {/* Tóm tắt các loại tiến trình đang chạy trực tiếp trên VM */}
          <div className="bg-white border border-slate-200 rounded-2xl p-4 sm:p-5 shadow-sm space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Workflow className="w-4 h-4 text-[#008689]" />
                <h4 className="text-xs font-extrabold text-slate-900">
                  Các loại tiến trình đang chạy trên VM ({docOcrCount + ragVecCount + examGenCount} luồng hoạt động)
                </h4>
              </div>
              {onOpenPipelineMonitor && (
                <button
                  type="button"
                  data-testid="admin-services-active-tasks-link-btn"
                  onClick={onOpenPipelineMonitor}
                  className="text-[11px] font-bold text-[#008689] hover:underline cursor-pointer"
                >
                  Xem hàng đợi chi tiết →
                </button>
              )}
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
              <div className="p-3 rounded-xl bg-amber-50/70 border border-amber-200/80 flex items-center justify-between">
                <div>
                  <div className="text-[11px] font-bold text-amber-900">Bóc tách PDF &amp; OCR</div>
                  <div className="text-[10px] text-amber-700/80">PyMuPDF / Tesseract / Vision</div>
                </div>
                <span className="text-base font-black text-amber-700 tabular-nums">{docOcrCount}</span>
              </div>
              <div className="p-3 rounded-xl bg-teal-50/70 border border-teal-200/80 flex items-center justify-between">
                <div>
                  <div className="text-[11px] font-bold text-[#006d70]">Vector RAG &amp; Sửa Font</div>
                  <div className="text-[10px] text-teal-700/80">ONNX MiniLM · ChromaDB</div>
                </div>
                <span className="text-base font-black text-[#008689] tabular-nums">{ragVecCount}</span>
              </div>
              <div className="p-3 rounded-xl bg-indigo-50/70 border border-indigo-200/80 flex items-center justify-between">
                <div>
                  <div className="text-[11px] font-bold text-indigo-900">AI Sinh Câu hỏi &amp; Đề thi</div>
                  <div className="text-[10px] text-indigo-700/80">LLM Streaming · Bloom</div>
                </div>
                <span className="text-base font-black text-indigo-700 tabular-nums">{examGenCount}</span>
              </div>
            </div>

            {runningTasks.length > 0 && (
              <div className="space-y-1.5 pt-1">
                {runningTasks.slice(0, 4).map((t) => (
                  <div key={t.id} className="flex items-center justify-between gap-3 text-[11px] px-3 py-1.5 rounded-lg bg-slate-50 border border-slate-100">
                    <span className="font-semibold text-slate-800 truncate">{t.title}</span>
                    <div className="flex items-center gap-2 shrink-0">
                      <span className="text-[10px] text-slate-500 max-w-[160px] truncate">{t.stage}</span>
                      <span className="font-mono font-bold text-[#008689] tabular-nums">{t.progress}%</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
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
                className="bg-white border border-slate-200 rounded-2xl p-5 space-y-3.5 flex flex-col justify-between shadow-sm hover:border-[#008689]/40 transition-all"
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

          <AdminWorkerPanel onShowToast={onShowToast} />
          <AdminMoodleInstitutionsPanel onShowToast={onShowToast} />
        </div>

  );
};
