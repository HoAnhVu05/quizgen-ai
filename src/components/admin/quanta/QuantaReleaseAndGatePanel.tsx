import React, { useMemo, useState } from 'react';
import {
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Plus,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react';
import { VerticalBarChartCard } from '../AdminMiniCharts';
import { EvolutionReleaseItem, ReleaseGateData } from './types';
import { QuantaReleaseDetailDrawer } from './QuantaReleaseDetailDrawer';
import { QuantaAddReleaseModal } from './QuantaAddReleaseModal';
import { formatReleaseDate, GATE_STATUS_VI } from './quantaLabels';

interface QuantaReleaseAndGatePanelProps {
  gate: ReleaseGateData | null;
  releases: EvolutionReleaseItem[];
  onAddRelease: (payload: { version: string; title: string; summary: string; fixedIssues: string[] }) => Promise<void>;
}

function getAccuracyPoint(rel: EvolutionReleaseItem): { value: number; sublabel: string } | null {
  const m = rel.metrics || {};
  if (m.overallPassRatePct !== undefined) {
    return { value: Number(m.overallPassRatePct), sublabel: 'Tỉ lệ đạt toàn bài' };
  }
  if (m.routerModeAccPct !== undefined) {
    return { value: Number(m.routerModeAccPct), sublabel: 'Độ chính xác định tuyến Unseen' };
  }
  if (m.postEscalationToolRecallPct !== undefined) {
    return { value: Number(m.postEscalationToolRecallPct), sublabel: 'Độ phủ công cụ' };
  }
  if (m.frozenCasesPassed !== undefined && m.frozenCasesCount !== undefined && Number(m.frozenCasesCount) > 0) {
    return {
      value: Math.round((1000 * Number(m.frozenCasesPassed)) / Number(m.frozenCasesCount)) / 10,
      sublabel: 'Tỉ lệ ca đóng băng đạt',
    };
  }
  return null;
}

function getToolCountPoint(rel: EvolutionReleaseItem): { value: number; sublabel: string } | null {
  const m = rel.metrics || {};
  if (m.avgRoutedToolCount !== undefined) {
    return { value: Number(m.avgRoutedToolCount), sublabel: 'Công cụ nạp TB/lượt' };
  }
  if (m.toolCount !== undefined) {
    return { value: Number(m.toolCount), sublabel: 'Tổng công cụ nạp' };
  }
  return null;
}

function getHighlightChips(rel: EvolutionReleaseItem): string[] {
  const m = rel.metrics || {};
  const chips: string[] = [];
  if (m.overallPassRatePct !== undefined) chips.push(`Đạt ${m.overallPassRatePct}%`);
  else if (m.routerModeAccPct !== undefined) chips.push(`Router ${m.routerModeAccPct}%`);
  else if (m.a1VerifiedElements !== undefined) chips.push(`A1 ${m.a1VerifiedElements}`);
  else if (m.frozenCasesPassed !== undefined && m.frozenCasesCount !== undefined) chips.push(`Đóng băng ${m.frozenCasesPassed}/${m.frozenCasesCount}`);
  if (m.avgRoutedToolCount !== undefined) chips.push(`${m.avgRoutedToolCount} công cụ/lượt`);
  else if (m.contractTestsPassed !== undefined) chips.push(`${m.contractTestsPassed} contract đạt`);
  else if (m.ragHybridR5Pct !== undefined) chips.push(`RAG ${m.ragHybridR5Pct}%`);
  return chips.slice(0, 2);
}

export const QuantaReleaseAndGatePanel: React.FC<QuantaReleaseAndGatePanelProps> = ({
  gate,
  releases,
  onAddRelease,
}) => {
  const [showStale, setShowStale] = useState(false);
  const [selectedRelease, setSelectedRelease] = useState<EvolutionReleaseItem | null>(null);
  const [addModalOpen, setAddModalOpen] = useState(false);

  const checks = gate?.checks || [];
  const autoChecks = checks.filter((c) => c.status !== 'STALE' && c.status !== 'NOT_RUN');
  const staleChecks = checks.filter((c) => c.status === 'STALE' || c.status === 'NOT_RUN');
  const passedAutoCount = autoChecks.filter((c) => c.status === 'PASSED').length;
  const uiMapCheck = checks.find((c) => c.id === 'ui_address_map');
  const frozenCheck = checks.find((c) => c.id === 'frozen_regression');

  const status = gate?.overallStatus || 'UNKNOWN';
  const bannerCls =
    status === 'PASSED'
      ? 'border-teal-200 bg-teal-50/60'
      : status === 'PASSED_WITH_STALE'
      ? 'border-amber-200 bg-amber-50/60'
      : status === 'BLOCKED'
      ? 'border-rose-200 bg-rose-50/60'
      : 'border-slate-200 bg-slate-50';
  const statusTitle =
    status === 'PASSED'
      ? 'Đạt chuẩn phát hành'
      : status === 'PASSED_WITH_STALE'
      ? `Đạt kiểm tra nhanh (còn ${staleChecks.length} bài hiệu năng nặng dùng số cũ)`
      : status === 'BLOCKED'
      ? 'Chưa đạt chuẩn phát hành'
      : 'Chưa có báo cáo kiểm định';

  const accuracySeries = useMemo(() => {
    const raw = releases
      .map((r) => ({ ver: r.version, pt: getAccuracyPoint(r) }))
      .filter((x): x is { ver: string; pt: { value: number; sublabel: string } } => x.pt !== null);
    return raw.map((x, idx, arr) => ({
      label: x.ver,
      value: x.pt.value,
      sublabel: x.pt.sublabel,
      color: idx === arr.length - 1 ? '#008689' : '#94a3b8',
    }));
  }, [releases]);

  const accuracySummary = useMemo(() => {
    if (accuracySeries.length === 0) return undefined;
    const first = accuracySeries[0].value;
    const latest = accuracySeries[accuracySeries.length - 1].value;
    const delta = +(latest - first).toFixed(1);
    return `${latest.toFixed(1)}% (${delta >= 0 ? '+' : ''}${delta.toFixed(1)}%)`;
  }, [accuracySeries]);

  const toolSeries = useMemo(() => {
    const raw = releases
      .map((r) => ({ ver: r.version, pt: getToolCountPoint(r) }))
      .filter((x): x is { ver: string; pt: { value: number; sublabel: string } } => x.pt !== null);
    return raw.map((x, idx, arr) => ({
      label: x.ver,
      value: x.pt.value,
      sublabel: x.pt.sublabel,
      color: idx === arr.length - 1 ? '#008689' : '#94a3b8',
    }));
  }, [releases]);

  const toolSummary = useMemo(() => {
    if (toolSeries.length === 0) return undefined;
    const first = toolSeries[0].value;
    const latest = toolSeries[toolSeries.length - 1].value;
    const pctDelta = first > 0 ? +(((latest - first) / first) * 100).toFixed(1) : 0;
    return `${latest} (${pctDelta >= 0 ? '+' : ''}${pctDelta.toFixed(1)}%)`;
  }, [toolSeries]);

  const frozenLabel = frozenCheck?.value
    ? frozenCheck.value.replace('passed', 'ca đóng băng đạt')
    : `${gate?.frozenCasesCount || 0}/${gate?.frozenCasesCount || 0} ca đóng băng đạt`;

  return (
    <div className="space-y-4">
      {/* Tier 1: Gate status card */}
      <div className="bg-white rounded-2xl border border-slate-200/80 overflow-hidden">
        <div className={`px-5 py-4 border-b border-slate-100 flex flex-wrap items-center justify-between gap-3 ${bannerCls}`}>
          <div className="flex items-center gap-3 min-w-0">
            {status === 'PASSED' ? (
              <ShieldCheck className="w-6 h-6 text-[#008689] shrink-0" />
            ) : (
              <ShieldAlert className={`w-6 h-6 shrink-0 ${status === 'BLOCKED' ? 'text-rose-600' : 'text-amber-600'}`} />
            )}
            <div className="min-w-0">
              <h3 className="text-sm font-extrabold text-slate-900">
                Cổng kiểm định ({gate?.gateVersion || '—'}): {statusTitle}
              </h3>
              <p className="text-[11px] text-slate-600 mt-0.5">
                Cập nhật: {formatReleaseDate(gate?.executedAt)}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-[11px] font-bold">
            <span className="px-2.5 py-1 rounded-full bg-white border border-slate-200 text-slate-800 tabular-nums">
              {passedAutoCount}/{autoChecks.length} bài tự động đạt
            </span>
            <span className="px-2.5 py-1 rounded-full bg-white border border-slate-200 text-slate-800 tabular-nums">
              {frozenLabel}
            </span>
            <span className="px-2.5 py-1 rounded-full bg-white border border-slate-200 text-[#008689]">
              {uiMapCheck?.status === 'PASSED' ? '0 lỗi UI Map' : uiMapCheck ? 'UI Map cần kiểm tra' : 'UI Map —'}
            </span>
          </div>
        </div>

        {/* Auto checks list */}
        <div className="divide-y divide-slate-100">
          {autoChecks.map((chk) => {
            const ok = chk.status === 'PASSED';
            return (
              <div key={chk.id} className="px-5 py-2.5 flex items-center justify-between gap-3 text-xs">
                <div className="flex items-center gap-2 min-w-0">
                  <CheckCircle2 className={`w-4 h-4 shrink-0 ${ok ? 'text-[#008689]' : 'text-rose-600'}`} />
                  <span className="font-semibold text-slate-800 truncate">{chk.name}</span>
                </div>
                <div className="flex items-center gap-3 shrink-0">
                  <span className="text-[11px] text-slate-500 hidden sm:inline">{chk.value}</span>
                  <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${
                    ok ? 'bg-teal-50 text-[#008689] border-teal-200' : 'bg-rose-50 text-rose-700 border-rose-200'
                  }`}>
                    {ok ? 'Đạt' : 'Lỗi'}
                  </span>
                </div>
              </div>
            );
          })}
        </div>

        {/* Collapsed stale checks accordion */}
        {staleChecks.length > 0 && (
          <div className="border-t border-slate-100 bg-slate-50/50">
            <button
              type="button"
              data-testid="admin-obs-gate-stale-toggle-btn"
              onClick={() => setShowStale((prev) => !prev)}
              className="w-full px-5 py-2.5 flex items-center justify-between text-xs font-semibold text-amber-800 hover:bg-amber-50/60 cursor-pointer"
            >
              <span>Xem {staleChecks.length} bài hiệu năng định kỳ</span>
              {showStale ? <ChevronDown className="w-4 h-4" /> : <ChevronRight className="w-4 h-4" />}
            </button>
            {showStale && (
              <div className="divide-y divide-slate-100 border-t border-slate-100 bg-white">
                {staleChecks.map((chk) => (
                  <div key={chk.id} className="px-5 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs">
                    <div className="min-w-0">
                      <div className="font-semibold text-slate-700">{chk.name}</div>
                      {chk.staleReason && <div className="text-[11px] text-amber-700">{chk.staleReason}</div>}
                    </div>
                    <span className="px-2 py-0.5 rounded-full bg-amber-50 text-amber-700 border border-amber-200 text-[10px] font-bold shrink-0">
                      Số cũ {chk.staleFromVersion || ''}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Tier 2: 2 Evolution charts across full history (summaryMode="latest") */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <VerticalBarChartCard
          title="Độ chính xác Quanta (%)"
          subtitle="Chuẩn hóa theo chỉ số chính của từng phiên bản"
          data={accuracySeries}
          valueFormatter={(v) => `${v}%`}
          summaryMode="latest"
          summaryText={accuracySummary}
        />
        <VerticalBarChartCard
          title="Độ tinh gọn ngữ cảnh (Công cụ TB/lượt)"
          subtitle="Càng thấp càng nhanh và tiết kiệm token"
          data={toolSeries}
          valueFormatter={(v) => `${v}`}
          summaryMode="latest"
          summaryText={toolSummary}
        />
      </div>

      {/* Tier 3: Compact release history table */}
      <div className="bg-white rounded-2xl border border-slate-200/80 overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-100 flex items-center justify-between gap-3">
          <h4 className="text-xs font-extrabold text-slate-900">
            Lịch sử phiên bản ({releases.length} mốc)
          </h4>
          <button
            type="button"
            data-testid="admin-obs-evo-open-add-btn"
            onClick={() => setAddModalOpen(true)}
            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-[#008689] hover:bg-[#007073] text-white text-xs font-bold cursor-pointer"
          >
            <Plus className="w-3.5 h-3.5" />
            Ghi nhận mốc
          </button>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50/80 border-b border-slate-200/80 text-slate-500 font-bold">
              <tr>
                <th className="px-4 py-2.5">Phiên bản</th>
                <th className="px-4 py-2.5">Ngày</th>
                <th className="px-4 py-2.5">Tiêu đề</th>
                <th className="px-4 py-2.5">Chỉ số nổi bật</th>
                <th className="px-4 py-2.5">Trạng thái</th>
                <th className="px-4 py-2.5 text-right">Chi tiết</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {[...releases].reverse().map((rel) => {
                const chips = getHighlightChips(rel);
                const statusCls =
                  rel.gateStatus === 'PASSED'
                    ? 'bg-teal-50 text-[#008689] border-teal-200'
                    : rel.gateStatus === 'PASSED_WITH_STALE'
                    ? 'bg-amber-50 text-amber-700 border-amber-200'
                    : rel.gateStatus === 'BLOCKED'
                    ? 'bg-rose-50 text-rose-700 border-rose-200'
                    : 'bg-slate-100 text-slate-600 border-slate-200';
                return (
                  <tr
                    key={rel.id || rel.version}
                    onClick={() => setSelectedRelease(rel)}
                    className="hover:bg-slate-50/80 transition-colors cursor-pointer"
                  >
                    <td className="px-4 py-2.5 whitespace-nowrap">
                      <span className="px-2 py-0.5 rounded-full bg-slate-900 text-white text-[10px] font-extrabold">
                        {rel.version}
                      </span>
                    </td>
                    <td className="px-4 py-2.5 whitespace-nowrap text-[11px] text-slate-500 tabular-nums">
                      {formatReleaseDate(rel.createdAt)}
                    </td>
                    <td className="px-4 py-2.5 font-semibold text-slate-800 max-w-sm truncate" title={rel.title}>
                      {rel.title}
                    </td>
                    <td className="px-4 py-2.5 whitespace-nowrap">
                      <div className="flex flex-wrap gap-1">
                        {chips.map((ch) => (
                          <span key={ch} className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 text-[10px] font-semibold tabular-nums">
                            {ch}
                          </span>
                        ))}
                      </div>
                    </td>
                    <td className="px-4 py-2.5 whitespace-nowrap">
                      <span className={`px-2 py-0.5 rounded-full border text-[10px] font-bold ${statusCls}`}>
                        {GATE_STATUS_VI[rel.gateStatus] || rel.gateStatus}
                      </span>
                    </td>
                    <td className="px-4 py-2.5 text-right whitespace-nowrap">
                      <button
                        type="button"
                        data-testid={`admin-obs-evo-detail-btn-${rel.version}`}
                        onClick={(e) => {
                          e.stopPropagation();
                          setSelectedRelease(rel);
                        }}
                        className="inline-flex items-center gap-0.5 text-[11px] font-bold text-[#008689] hover:underline cursor-pointer"
                      >
                        Chi tiết <ChevronRight className="w-3.5 h-3.5" />
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      <QuantaReleaseDetailDrawer release={selectedRelease} onClose={() => setSelectedRelease(null)} />
      <QuantaAddReleaseModal open={addModalOpen} onClose={() => setAddModalOpen(false)} onSave={onAddRelease} />
    </div>
  );
};
