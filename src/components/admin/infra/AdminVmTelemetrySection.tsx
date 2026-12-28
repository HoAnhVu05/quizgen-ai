import React, { useState } from 'react';
import { Activity, Cpu, HardDrive, MemoryStick } from 'lucide-react';
import { VmHardwareMetrics } from '../adminTypes';

const fmtGbFromMb = (mb: number): string => {
  if (!Number.isFinite(mb) || mb <= 0) return '0 GB';
  return mb >= 1024 ? `${(mb / 1024).toFixed(2)} GB` : `${Math.round(mb)} MB`;
};

const barTone = (pct: number): string => {
  if (pct >= 85) return 'bg-rose-500';
  if (pct >= 65) return 'bg-amber-500';
  return 'bg-[#008689]';
};

export interface AdminVmTelemetrySectionProps {
  vmMetrics: VmHardwareMetrics | null;
}

export const AdminVmTelemetrySection: React.FC<AdminVmTelemetrySectionProps> = ({ vmMetrics }) => {
  const [vmHoverIdx, setVmHoverIdx] = useState<number | null>(null);
  const history = vmMetrics?.history || [];
  const chartW = 640;
  const chartH = 148;
  const padX = 28;
  const padY = 12;
  const plotW = chartW - padX * 2;
  const plotH = chartH - padY * 2;

  const toPoints = (vals: number[]): Array<{ x: number; y: number }> => {
    if (vals.length === 0) return [];
    if (vals.length === 1) {
      const y = padY + plotH - (Math.min(100, Math.max(0, vals[0])) / 100) * plotH;
      return [{ x: padX, y }, { x: padX + plotW, y }];
    }
    return vals.map((v, idx) => ({
      x: padX + (idx / (vals.length - 1)) * plotW,
      y: padY + plotH - (Math.min(100, Math.max(0, v)) / 100) * plotH,
    }));
  };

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

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-stretch">
      <div className="lg:col-span-5 grid grid-cols-1 sm:grid-cols-3 lg:grid-cols-1 gap-2.5">
        <div className="bg-white border border-slate-200 rounded-2xl p-3.5 shadow-sm space-y-1.5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-slate-700 inline-flex items-center gap-1.5">
              <Cpu className="w-4 h-4 text-[#008689]" /> CPU
            </span>
            <span className="text-sm font-extrabold text-slate-900 tabular-nums">
              {vmMetrics ? `${vmMetrics.cpuPercent}%` : '--'}
            </span>
          </div>
          <div className="w-full h-1.5 rounded-full bg-slate-100 overflow-hidden">
            <div className={`h-full rounded-full transition-all duration-300 ${barTone(vmMetrics?.cpuPercent || 0)}`} style={{ width: `${Math.min(100, Math.max(2, vmMetrics?.cpuPercent || 0))}%` }} />
          </div>
          <div className="flex items-center justify-between text-[10.5px] text-slate-500">
            <span>{vmMetrics ? `${vmMetrics.cpuCores} vCPU • ${vmMetrics.architecture}` : 'Đang đọc...'}</span>
            {vmMetrics?.loadAvg && vmMetrics.loadAvg.length > 0 && <span className="font-mono">Load {vmMetrics.loadAvg.join('/')}</span>}
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-2xl p-3.5 shadow-sm space-y-1.5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-slate-700 inline-flex items-center gap-1.5">
              <MemoryStick className="w-4 h-4 text-indigo-600" /> RAM
            </span>
            <span className="text-sm font-extrabold text-slate-900 tabular-nums">
              {vmMetrics ? `${vmMetrics.memory.percent}%` : '--'}
            </span>
          </div>
          <div className="w-full h-1.5 rounded-full bg-slate-100 overflow-hidden">
            <div className={`h-full rounded-full transition-all duration-300 ${(vmMetrics?.memory.percent || 0) >= 85 ? 'bg-rose-500' : 'bg-indigo-500'}`} style={{ width: `${Math.min(100, Math.max(2, vmMetrics?.memory.percent || 0))}%` }} />
          </div>
          <div className="flex items-center justify-between text-[10.5px] text-slate-500">
            <span>{vmMetrics ? `${fmtGbFromMb(vmMetrics.memory.usedMb)} / ${fmtGbFromMb(vmMetrics.memory.totalMb)}` : 'Đang đọc...'}</span>
            {vmMetrics && <span>Trống {fmtGbFromMb(vmMetrics.memory.availableMb)}</span>}
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-2xl p-3.5 shadow-sm space-y-1.5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-slate-700 inline-flex items-center gap-1.5">
              <HardDrive className="w-4 h-4 text-amber-600" /> Ổ đĩa &amp; Uptime
            </span>
            <span className="text-sm font-extrabold text-slate-900 tabular-nums">
              {vmMetrics ? `${vmMetrics.disk.percent}%` : '--'}
            </span>
          </div>
          <div className="w-full h-1.5 rounded-full bg-slate-100 overflow-hidden">
            <div className={`h-full rounded-full transition-all duration-300 ${(vmMetrics?.disk.percent || 0) >= 85 ? 'bg-rose-500' : 'bg-amber-500'}`} style={{ width: `${Math.min(100, Math.max(2, vmMetrics?.disk.percent || 0))}%` }} />
          </div>
          <div className="flex items-center justify-between text-[10.5px] text-slate-500">
            <span>{vmMetrics ? `${vmMetrics.disk.usedGb} / ${vmMetrics.disk.totalGb} GB` : 'Đang kiểm tra...'}</span>
            <span>Uptime: {vmMetrics?.uptimeFormatted || '--'}</span>
          </div>
        </div>
      </div>

      <div className="lg:col-span-7 bg-white border border-slate-200 rounded-2xl p-4 shadow-sm flex flex-col justify-between space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h4 className="text-xs font-extrabold text-slate-900 flex items-center gap-1.5">
              <Activity className="w-4 h-4 text-[#008689]" />
              Biểu đồ tải CPU &amp; RAM thời gian thực
            </h4>
            <p className="text-[10.5px] text-slate-500">
              {vmMetrics ? `${vmMetrics.hostname} • ${vmMetrics.platform} • ${history.length} mẫu` : 'Đang thu thập dữ liệu...'}
            </p>
          </div>
          <div className="flex items-center gap-3 text-[11px] font-bold">
            <span className="inline-flex items-center gap-1 text-[#008689]"><span className="w-2.5 h-0.5 bg-[#008689] inline-block" /> CPU (%)</span>
            <span className="inline-flex items-center gap-1 text-indigo-600"><span className="w-2.5 h-0.5 bg-indigo-500 inline-block" /> RAM (%)</span>
          </div>
        </div>

        <div className="w-full overflow-hidden">
          <svg viewBox={`0 0 ${chartW} ${chartH}`} className="w-full h-40 select-none">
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
                  <line x1={padX} y1={y} x2={padX + plotW} y2={y} stroke="#e2e8f0" strokeDasharray="3 3" strokeWidth={1} />
                  <text x={padX - 4} y={y + 3} textAnchor="end" fontSize="9" fill="#94a3b8">{tick}%</text>
                </g>
              );
            })}
            {memArea && <path d={memArea} fill="url(#vmMemAreaGrad)" />}
            {cpuArea && <path d={cpuArea} fill="url(#vmCpuAreaGrad)" />}
            {memPath && <path d={memPath} fill="none" stroke="#6366f1" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />}
            {cpuPath && <path d={cpuPath} fill="none" stroke="#008689" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />}
            {lastMemPt && <circle cx={lastMemPt.x} cy={lastMemPt.y} r="3.5" fill="#6366f1" stroke="#ffffff" strokeWidth="1.5" />}
            {lastCpuPt && <circle cx={lastCpuPt.x} cy={lastCpuPt.y} r="4" fill="#008689" stroke="#ffffff" strokeWidth="1.5" />}
            {vmHoverIdx !== null && cpuPts[vmHoverIdx] && memPts[vmHoverIdx] && history[vmHoverIdx] && (
              <g className="pointer-events-none">
                <line x1={cpuPts[vmHoverIdx].x} y1={padY} x2={cpuPts[vmHoverIdx].x} y2={padY + plotH} stroke="#008689" strokeOpacity="0.4" strokeWidth="1.2" strokeDasharray="3 3" />
                <circle cx={memPts[vmHoverIdx].x} cy={memPts[vmHoverIdx].y} r="4" fill="#ffffff" stroke="#6366f1" strokeWidth="2.2" />
                <circle cx={cpuPts[vmHoverIdx].x} cy={cpuPts[vmHoverIdx].y} r="4.5" fill="#ffffff" stroke="#008689" strokeWidth="2.4" />
                <g transform={`translate(${Math.min(chartW - 166, Math.max(padX + 4, cpuPts[vmHoverIdx].x - 80))}, ${Math.max(2, Math.min(cpuPts[vmHoverIdx].y, memPts[vmHoverIdx].y) - 28)})`}>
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
                <text x={padX} y={chartH - 1} textAnchor="start" fontSize="9" fill="#64748b">{history[0].timeLabel}</text>
                <text x={padX + plotW} y={chartH - 1} textAnchor="end" fontSize="9" fill="#64748b">{history[history.length - 1].timeLabel}</text>
              </>
            )}
          </svg>
        </div>
      </div>
    </div>
  );
};

export default AdminVmTelemetrySection;
