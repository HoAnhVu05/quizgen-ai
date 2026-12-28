import React, { useEffect, useState } from 'react';
import { CheckCircle2, Lock, Pin, ThumbsDown, ThumbsUp, Wrench, X } from 'lucide-react';
import { QuantaTraceItem } from './types';
import {
  formatCompactTokens,
  formatDomainLabel,
  formatLatencySec,
  formatRouterMode,
  getResolutionBadgeClass,
  getVerdictBadgeClass,
  RESOLUTION_STATUS_VI,
  VERDICT_LABELS_VI,
} from './quantaLabels';

interface QuantaTraceDetailDrawerProps {
  trace: QuantaTraceItem | null;
  defaultFixedVersion: string;
  onClose: () => void;
  onFreeze: (traceId: string) => Promise<void>;
  onResolve: (traceId: string, status: string, fixedVersion: string) => Promise<void>;
}

export const QuantaTraceDetailDrawer: React.FC<QuantaTraceDetailDrawerProps> = ({
  trace,
  defaultFixedVersion,
  onClose,
  onFreeze,
  onResolve,
}) => {
  const [fixedVerInput, setFixedVerInput] = useState(defaultFixedVersion);
  const [busyAction, setBusyAction] = useState(false);

  useEffect(() => {
    setFixedVerInput(trace?.fixedVersion || defaultFixedVersion);
  }, [trace?.id, trace?.fixedVersion, defaultFixedVersion]);

  useEffect(() => {
    if (!trace) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [trace, onClose]);

  if (!trace) return null;

  const handleFreeze = async () => {
    setBusyAction(true);
    try {
      await onFreeze(trace.id);
    } finally {
      setBusyAction(false);
    }
  };

  const handleResolve = async () => {
    setBusyAction(true);
    try {
      await onResolve(trace.id, 'FIXED', fixedVerInput.trim() || defaultFixedVersion);
    } finally {
      setBusyAction(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 bg-slate-900/35 backdrop-blur-[1px] flex justify-end"
      onClick={onClose}
    >
      <div
        data-testid="admin-obs-trace-modal"
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-2xl h-full bg-white border-l border-slate-200 shadow-2xl flex flex-col"
      >
        {/* Header */}
        <div className="px-5 py-4 border-b border-slate-200 flex items-start justify-between gap-3 shrink-0">
          <div className="min-w-0 space-y-1.5">
            <div className="flex flex-wrap items-center gap-2">
              <span className={`px-2 py-0.5 rounded-full border text-[10px] font-extrabold ${getVerdictBadgeClass(trace.verdict)}`}>
                {VERDICT_LABELS_VI[trace.verdict] || trace.verdict} ({trace.autoScore}/100)
              </span>
              <span className={`px-2 py-0.5 rounded-full border text-[10px] font-bold ${getResolutionBadgeClass(trace.resolutionStatus)}`}>
                {RESOLUTION_STATUS_VI[trace.resolutionStatus] || trace.resolutionStatus}
                {trace.fixedVersion ? ` (${trace.fixedVersion})` : ''}
              </span>
              {trace.userFeedback === 'up' && <ThumbsUp className="w-3.5 h-3.5 text-[#008689]" />}
              {trace.userFeedback === 'down' && <ThumbsDown className="w-3.5 h-3.5 text-rose-600" />}
            </div>
            <p className="text-[11px] text-slate-500 truncate">
              {trace.userEmail || trace.userId} · Màn hình: {trace.screen || '—'} · {formatLatencySec(trace.latencyMs)} · {formatCompactTokens(trace.promptTokens + trace.completionTokens)} token
            </p>
          </div>
          <button
            type="button"
            data-testid="admin-obs-trace-modal-close-btn"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 cursor-pointer shrink-0"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-5 space-y-4 text-xs">
          <section className="rounded-xl border border-slate-200 bg-slate-50/70 p-3.5 space-y-1">
            <div className="text-[11px] font-bold text-slate-500 uppercase tracking-wide">Câu hỏi người dùng</div>
            <p className="text-slate-900 whitespace-pre-wrap leading-relaxed">{trace.userQuery}</p>
          </section>

          <section className="rounded-xl border border-slate-200 bg-white p-3.5 space-y-2">
            <div className="text-[11px] font-bold text-slate-500 uppercase tracking-wide">Phản hồi của Quanta</div>
            <p className="text-slate-800 whitespace-pre-wrap leading-relaxed">{trace.assistantReply || '—'}</p>
            {trace.diagnosisNote && (
              <div className="rounded-lg border border-amber-200 bg-amber-50/80 px-3 py-2 text-[11px] text-amber-900">
                <strong>Chẩn đoán:</strong> {trace.diagnosisNote}
              </div>
            )}
          </section>

          <section className="rounded-xl border border-slate-200 bg-white p-3.5 space-y-2">
            <div className="text-[11px] font-bold text-slate-500 uppercase tracking-wide">Định tuyến & Mô hình</div>
            <div className="flex flex-wrap gap-1.5">
              {(trace.domains || []).map((d) => (
                <span key={d} className="px-2 py-0.5 rounded-full bg-teal-50 text-[#008689] border border-teal-200 text-[10px] font-semibold">
                  {formatDomainLabel(d)}
                </span>
              ))}
              <span className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 text-[10px] font-semibold">
                {formatRouterMode(trace.routeMode)}
              </span>
              {trace.modelName && (
                <span className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-600 font-mono text-[10px]">
                  {trace.modelName}
                </span>
              )}
            </div>
            <div className="text-[11px] text-slate-500 tabular-nums">
              Đã nạp {trace.toolCount} công cụ · Gọi {(trace.calledTools || []).length} lượt · Prompt {trace.promptTokens.toLocaleString('vi-VN')} / Phản hồi {trace.completionTokens.toLocaleString('vi-VN')} token
            </div>
          </section>

          <section className="rounded-xl border border-slate-200 bg-white p-3.5 space-y-2">
            <div className="text-[11px] font-bold text-slate-500 uppercase tracking-wide">Công cụ đã thực thi</div>
            {(trace.calledTools || []).length === 0 ? (
              <p className="text-slate-400">Không gọi công cụ nào trong lượt này.</p>
            ) : (
              <div className="space-y-1.5">
                {trace.calledTools.map((ct, idx) => (
                  <div key={`${ct.name}-${idx}`} className="rounded-lg border border-slate-100 bg-slate-50 px-3 py-2 space-y-1">
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2 min-w-0">
                        <span className="font-mono font-semibold text-slate-800 truncate">{idx + 1}. {ct.name}</span>
                        {!ct.ok && (
                          <span className="px-1.5 py-0.5 rounded bg-rose-50 text-rose-700 border border-rose-200 text-[10px] font-bold">
                            {ct.errorCode || 'Lỗi'}
                          </span>
                        )}
                      </div>
                      <span className="text-[11px] text-slate-400 tabular-nums shrink-0">{ct.latencyMs || 0} ms</span>
                    </div>
                    {ct.argsSig && (
                      <pre className="text-[10px] font-mono text-slate-600 bg-white border border-slate-200 rounded px-2 py-1 overflow-x-auto max-h-20 whitespace-pre-wrap break-all">
                        {ct.argsSig}
                      </pre>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>

        {/* Footer actions */}
        <div className="px-5 py-3.5 border-t border-slate-200 bg-slate-50/70 flex flex-wrap items-center justify-between gap-2.5 shrink-0">
          <button
            type="button"
            disabled={busyAction || trace.frozenInGate}
            data-testid="admin-obs-trace-freeze-btn"
            onClick={() => void handleFreeze()}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-slate-300 bg-white hover:bg-slate-100 disabled:opacity-50 text-slate-700 text-xs font-bold cursor-pointer"
          >
            {trace.frozenInGate ? <Lock className="w-3.5 h-3.5" /> : <Pin className="w-3.5 h-3.5" />}
            {trace.frozenInGate ? 'Đã đưa vào bộ kiểm thử' : 'Đưa vào bộ kiểm thử'}
          </button>

          <div className="flex items-center gap-2">
            <input
              type="text"
              data-testid="admin-obs-trace-fixed-version-input"
              value={fixedVerInput}
              onChange={(e) => setFixedVerInput(e.target.value)}
              placeholder={defaultFixedVersion}
              className="w-24 px-2.5 py-1.5 text-xs border border-slate-200 rounded-xl bg-white"
            />
            <button
              type="button"
              disabled={busyAction}
              data-testid="admin-obs-trace-resolve-btn"
              onClick={() => void handleResolve()}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-[#008689] hover:bg-[#007073] disabled:opacity-50 text-white text-xs font-bold cursor-pointer"
            >
              {trace.resolutionStatus === 'FIXED' ? <CheckCircle2 className="w-3.5 h-3.5" /> : <Wrench className="w-3.5 h-3.5" />}
              Đánh dấu đã sửa
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
