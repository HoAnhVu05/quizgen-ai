import React, { useEffect } from 'react';
import { GitCommit, X } from 'lucide-react';
import { EvolutionReleaseItem } from './types';
import { formatReleaseDate, GATE_STATUS_VI, METRIC_LABELS_VI } from './quantaLabels';

interface QuantaReleaseDetailDrawerProps {
  release: EvolutionReleaseItem | null;
  onClose: () => void;
}

export const QuantaReleaseDetailDrawer: React.FC<QuantaReleaseDetailDrawerProps> = ({
  release,
  onClose,
}) => {
  useEffect(() => {
    if (!release) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [release, onClose]);

  if (!release) return null;

  const metricEntries = Object.entries(release.metrics || {}).sort(([a], [b]) => a.localeCompare(b));
  const statusCls =
    release.gateStatus === 'PASSED'
      ? 'bg-teal-50 text-[#008689] border-teal-200'
      : release.gateStatus === 'PASSED_WITH_STALE'
      ? 'bg-amber-50 text-amber-700 border-amber-200'
      : release.gateStatus === 'BLOCKED'
      ? 'bg-rose-50 text-rose-700 border-rose-200'
      : 'bg-slate-100 text-slate-700 border-slate-200';

  return (
    <div
      className="fixed inset-0 z-50 bg-slate-900/35 backdrop-blur-[1px] flex justify-end"
      onClick={onClose}
    >
      <div
        data-testid="admin-obs-release-drawer"
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-xl h-full bg-white border-l border-slate-200 shadow-2xl flex flex-col"
      >
        <div className="px-5 py-4 border-b border-slate-200 flex items-start justify-between gap-3 shrink-0">
          <div className="space-y-1.5 min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className="px-2.5 py-0.5 rounded-full bg-[#008689] text-white text-xs font-extrabold">
                {release.version}
              </span>
              <span className={`px-2 py-0.5 rounded-full border text-[10px] font-bold ${statusCls}`}>
                {GATE_STATUS_VI[release.gateStatus] || release.gateStatus}
              </span>
              <span className="text-[11px] text-slate-400">{formatReleaseDate(release.createdAt)}</span>
            </div>
            <h3 className="text-sm font-extrabold text-slate-900">{release.title}</h3>
          </div>
          <button
            type="button"
            data-testid="admin-obs-release-drawer-close-btn"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 cursor-pointer shrink-0"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-5 text-xs">
          {release.summary && (
            <section className="space-y-1.5">
              <h4 className="text-[11px] font-bold uppercase tracking-wide text-slate-500">Tóm tắt kiến trúc</h4>
              <p className="text-slate-700 leading-relaxed whitespace-pre-wrap">{release.summary}</p>
            </section>
          )}

          {(release.commitRef || (release.jiraRefs || []).length > 0) && (
            <section className="flex flex-wrap items-center gap-2">
              {release.commitRef && (
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md border border-slate-200 bg-slate-50 font-mono text-[11px] text-slate-700">
                  <GitCommit className="w-3 h-3 text-slate-400" />
                  {release.commitRef}
                </span>
              )}
              {(release.jiraRefs || []).map((jr) => (
                <span key={jr} className="px-2 py-0.5 rounded-md border border-teal-200 bg-teal-50 text-[11px] font-bold text-[#008689]">
                  {jr}
                </span>
              ))}
            </section>
          )}

          {(release.fixedIssues || []).length > 0 && (
            <section className="space-y-1.5">
              <h4 className="text-[11px] font-bold uppercase tracking-wide text-slate-500">
                Danh sách thay đổi ({release.fixedIssues.length})
              </h4>
              <ul className="list-disc pl-5 space-y-1 text-slate-700 leading-relaxed">
                {release.fixedIssues.map((iss, idx) => (
                  <li key={idx}>{iss}</li>
                ))}
              </ul>
            </section>
          )}

          <section className="space-y-2">
            <h4 className="text-[11px] font-bold uppercase tracking-wide text-slate-500">
              Toàn bộ chỉ số đo đạc ({metricEntries.length})
            </h4>
            {metricEntries.length === 0 ? (
              <p className="text-slate-400">Phiên bản này chưa ghi nhận bảng chỉ số chi tiết.</p>
            ) : (
              <div className="rounded-xl border border-slate-200 overflow-hidden">
                <table className="w-full text-left text-[11px]">
                  <tbody className="divide-y divide-slate-100">
                    {metricEntries.map(([k, v]) => (
                      <tr key={k} className="hover:bg-slate-50/60">
                        <td className="px-3 py-2 text-slate-600 font-medium">{METRIC_LABELS_VI[k] || k}</td>
                        <td className="px-3 py-2 text-right font-mono font-bold text-slate-900 tabular-nums">
                          {typeof v === 'number' ? v.toLocaleString('vi-VN') : String(v)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </div>
      </div>
    </div>
  );
};
