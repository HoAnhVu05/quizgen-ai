import React, { useState } from 'react';
import {
  CheckCircle2,
  GitCommit,
  History,
  Plus,
  ShieldAlert,
  ShieldCheck,
  TrendingUp,
} from 'lucide-react';
import { VerticalBarChartCard } from '../AdminMiniCharts';
import { EvolutionReleaseItem, ReleaseGateData } from './types';

interface QuantaGateViewProps {
  gate: ReleaseGateData | null;
}

export const QuantaReleaseGateView: React.FC<QuantaGateViewProps> = ({ gate }) => {
  const status = gate?.overallStatus || 'UNKNOWN';
  const isPassed = status === 'PASSED';
  const isPassedWithStale = status === 'PASSED_WITH_STALE';
  const isUnknown = status === 'UNKNOWN';
  const bannerClasses = isPassed
    ? 'bg-emerald-50/70 border-emerald-200'
    : isPassedWithStale
    ? 'bg-amber-50/70 border-amber-200'
    : isUnknown
    ? 'bg-slate-50 border-slate-200'
    : 'bg-rose-50/70 border-rose-200';
  const badgeClasses = isPassed
    ? 'bg-emerald-600 text-white border-emerald-700'
    : isPassedWithStale
    ? 'bg-amber-500 text-white border-amber-600'
    : isUnknown
    ? 'bg-slate-500 text-white border-slate-600'
    : 'bg-rose-600 text-white border-rose-700';
  const headingLabel = isPassed
    ? 'ĐẠT CHUẨN PHÁT HÀNH'
    : isPassedWithStale
    ? `ĐẠT CỔNG TỰ ĐỘNG (CÒN ${gate?.staleChecksCount ?? 0} MỤC CŨ STALE)`
    : isUnknown
    ? 'CHƯA CÓ DỮ LIỆU CỔNG PHÁT HÀNH'
    : 'BỊ CHẶN';
  return (
    <div className="space-y-4">
      <div className={`rounded-2xl border p-5 flex flex-wrap items-center justify-between gap-4 ${bannerClasses}`}>
        <div className="flex items-center gap-3">
          {isPassed ? (
            <ShieldCheck className="w-8 h-8 text-emerald-600 shrink-0" />
          ) : isPassedWithStale ? (
            <ShieldAlert className="w-8 h-8 text-amber-600 shrink-0" />
          ) : isUnknown ? (
            <ShieldAlert className="w-8 h-8 text-slate-500 shrink-0" />
          ) : (
            <ShieldAlert className="w-8 h-8 text-rose-600 shrink-0" />
          )}
          <div>
            <h3 className="text-sm font-extrabold text-slate-900">
              Bài Test Kiểm Duyệt Trước Deploy ({gate?.gateVersion || 'v2.0'}): {headingLabel}
            </h3>
            <p className="text-xs text-slate-600 mt-0.5">
              Lần kiểm định gần nhất: {gate?.executedAt || 'N/A'} • Cổng tự động đã chạy: <strong>{gate?.executedChecksCount ?? 0}</strong> • Cổng cũ STALE: <strong>{gate?.staleChecksCount ?? 0}</strong> • Số ca đóng băng (Frozen Gate): <strong>{gate?.frozenCasesCount || 0}</strong>
            </p>
            {isPassedWithStale && (
              <p className="text-[11px] font-semibold text-amber-800 mt-1">
                Minh bạch dữ liệu: các mục đánh dấu STALE giữ nguyên số liệu lịch sử cũ và chưa được chạy lại ở phiên bản này (thường do cần Live Gemini key hoặc corpus VM).
              </p>
            )}
          </div>
        </div>
        <span className={`px-3 py-1 rounded-full text-xs font-extrabold border ${badgeClasses}`}>
          {status}
        </span>
      </div>

      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-2xs overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-100 flex items-center justify-between">
          <h4 className="text-xs font-extrabold text-slate-800 uppercase tracking-wider">
            Bảng kiểm tra 7 cổng tiêu chuẩn (python scripts/quanta_release_gate.py)
          </h4>
        </div>
        <div className="divide-y divide-slate-100">
          {(gate?.checks || []).map((chk) => {
            const ok = chk.status === 'PASSED';
            const isStale = chk.status === 'STALE' || chk.status === 'NOT_RUN';
            return (
              <div key={chk.id} className="px-5 py-3 flex flex-wrap items-center justify-between gap-3 text-xs">
                <div className="flex items-center gap-2.5">
                  <CheckCircle2 className={`w-4 h-4 shrink-0 ${ok ? 'text-emerald-600' : isStale ? 'text-amber-500' : 'text-rose-600'}`} />
                  <div>
                    <div className="font-bold text-slate-800">{chk.name}</div>
                    <div className="text-[11px] text-slate-400">Ngưỡng yêu cầu: {chk.target}</div>
                    {isStale && chk.staleReason && (
                      <div className="text-[11px] text-amber-700 mt-0.5">Lý do STALE: {chk.staleReason}</div>
                    )}
                  </div>
                </div>
                <div className="flex items-center gap-3">
                  <span className="font-semibold text-slate-700">{chk.value}</span>
                  <span className={`px-2 py-0.5 rounded-full text-[10px] font-extrabold ${
                    ok
                      ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                      : isStale
                      ? 'bg-amber-50 text-amber-700 border border-amber-200'
                      : 'bg-rose-50 text-rose-700 border border-rose-200'
                  }`}>
                    {chk.status}
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};

interface QuantaEvolutionViewProps {
  releases: EvolutionReleaseItem[];
  onAddRelease: (payload: { version: string; title: string; summary: string; fixedIssues: string[] }) => Promise<void>;
}

export const QuantaEvolutionLedgerView: React.FC<QuantaEvolutionViewProps> = ({ releases, onAddRelease }) => {
  const [ver, setVer] = useState('');
  const [title, setTitle] = useState('');
  const [summary, setSummary] = useState('');
  const [saving, setSaving] = useState(false);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ver.trim() || !title.trim()) return;
    setSaving(true);
    try {
      await onAddRelease({
        version: ver.trim(),
        title: title.trim(),
        summary: summary.trim(),
        fixedIssues: summary.trim() ? [summary.trim()] : [],
      });
      setVer('');
      setTitle('');
      setSummary('');
    } finally {
      setSaving(false);
    }
  };

  const passRateChart = releases
    .filter((r) => r.metrics?.overallPassRatePct !== undefined)
    .map((r, i, arr) => ({
      label: r.version,
      value: Number(r.metrics.overallPassRatePct),
      color: i === arr.length - 1 ? '#008689' : '#94a3b8',
    }));

  const ragChart = releases
    .filter((r) => r.metrics?.ragHybridR5Pct !== undefined)
    .map((r, i, arr) => ({
      label: r.version,
      value: Number(r.metrics.ragHybridR5Pct),
      color: i === arr.length - 1 ? '#059669' : '#94a3b8',
    }));

  const promptChart = releases
    .filter((r) => (r.metrics?.avgRoutedSystemPromptChars ?? r.metrics?.baseSystemPromptChars) !== undefined)
    .map((r, i, arr) => ({
      label: r.version,
      value: Math.round(Number(r.metrics.avgRoutedSystemPromptChars ?? r.metrics.baseSystemPromptChars)),
      color: i === arr.length - 1 ? '#6366f1' : '#cbd5e1',
    }));

  return (
    <div className="space-y-5">
      {/* Multi-version Evolution Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <VerticalBarChartCard
          title="Agent Pass Rate qua từng phiên bản (%)"
          subtitle="Tỉ lệ đạt toàn bài trên tập chuẩn"
          data={passRateChart}
          valueFormatter={(v) => `${v}%`}
        />
        <VerticalBarChartCard
          title="Độ phủ RAG Giáo trình Recall@5 (%)"
          subtitle="Đo trên 153 chunks thật & xuyên ngữ"
          data={ragChart}
          valueFormatter={(v) => `${v}%`}
        />
        <VerticalBarChartCard
          title="Kích thước Prompt TB/lượt (Ký tự)"
          subtitle="Càng nhỏ càng tiết kiệm token & nhanh"
          data={promptChart}
        />
      </div>

      {/* Release Timeline */}
      <div className="bg-white rounded-2xl border border-slate-200/80 p-5 shadow-2xs space-y-4">
        <div className="flex items-center gap-2 text-sm font-extrabold text-slate-900">
          <History className="w-4 h-4 text-[#008689]" />
          <span>Nhật ký các bản nâng cấp Quanta ({releases.length} phiên bản)</span>
        </div>

        <div className="space-y-4">
          {[...releases].reverse().map((rel) => (
            <div key={rel.id || rel.version} className="rounded-xl border border-slate-200 p-4 bg-slate-50/50 space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="px-2.5 py-0.5 rounded-full bg-[#008689] text-white text-xs font-extrabold">
                    {rel.version}
                  </span>
                  <h4 className="text-sm font-bold text-slate-900">{rel.title}</h4>
                </div>
                <div className="flex items-center gap-2 text-[11px] text-slate-500">
                  {rel.commitRef && (
                    <span className="inline-flex items-center gap-1 font-mono bg-white px-2 py-0.5 rounded border border-slate-200">
                      <GitCommit className="w-3 h-3" /> {rel.commitRef}
                    </span>
                  )}
                  <span className="px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 font-bold">
                    {rel.gateStatus}
                  </span>
                </div>
              </div>

              {rel.summary && <p className="text-xs text-slate-600">{rel.summary}</p>}

              {rel.metrics && Object.keys(rel.metrics).length > 0 && (
                <div className="flex flex-wrap gap-2 pt-1 text-[11px]">
                  {rel.metrics.overallPassRatePct !== undefined && (
                    <span className="px-2 py-0.5 rounded bg-white border border-slate-200 font-semibold text-slate-700">
                      Pass: {rel.metrics.overallPassRatePct}%
                    </span>
                  )}
                  {rel.metrics.ragHybridR5Pct !== undefined && (
                    <span className="px-2 py-0.5 rounded bg-white border border-slate-200 font-semibold text-slate-700">
                      RAG R@5: {rel.metrics.ragHybridR5Pct}%
                    </span>
                  )}
                  {rel.metrics.routerModeAccPct !== undefined && (
                    <span className="px-2 py-0.5 rounded bg-teal-50 border border-teal-200 font-semibold text-[#008689]">
                      Unseen Mode Acc: {rel.metrics.routerModeAccPct}%
                    </span>
                  )}
                  {rel.metrics.postEscalationToolRecallPct !== undefined && (
                    <span className="px-2 py-0.5 rounded bg-emerald-50 border border-emerald-200 font-semibold text-emerald-700">
                      Tool Recall: {rel.metrics.postEscalationToolRecallPct}%
                    </span>
                  )}
                  {rel.metrics.a1VerifiedElements !== undefined && (
                    <span className="px-2 py-0.5 rounded bg-indigo-50 border border-indigo-200 font-semibold text-indigo-700">
                      A1 Xác nhận: {rel.metrics.a1VerifiedElements}/{rel.metrics.lecturerElementsTotal ?? rel.metrics.a1VerifiedElements}
                    </span>
                  )}
                  {rel.metrics.contractTestsPassed !== undefined && (
                    <span className="px-2 py-0.5 rounded bg-white border border-slate-200 font-semibold text-slate-700">
                      Contracts: {rel.metrics.contractTestsPassed} PASS
                    </span>
                  )}
                  {rel.metrics.avgRoutedSystemPromptChars !== undefined && (
                    <span className="px-2 py-0.5 rounded bg-white border border-slate-200 font-semibold text-slate-700">
                      Prompt TB: {rel.metrics.avgRoutedSystemPromptChars} chars
                    </span>
                  )}
                  {rel.metrics.ramPeak300ChunksMb !== undefined && (
                    <span className="px-2 py-0.5 rounded bg-white border border-slate-200 font-semibold text-slate-700">
                      RAM Peak: {rel.metrics.ramPeak300ChunksMb} MB
                    </span>
                  )}
                </div>
              )}

              {(rel.fixedIssues || []).length > 0 && (
                <ul className="list-disc pl-5 text-[11px] text-slate-600 space-y-0.5 pt-1">
                  {rel.fixedIssues.map((iss, idx) => (
                    <li key={idx}>{iss}</li>
                  ))}
                </ul>
              )}
            </div>
          ))}
        </div>

        {/* Add Release Snapshot Form */}
        <form onSubmit={(e) => void handleSave(e)} className="pt-3 border-t border-slate-200 grid grid-cols-1 md:grid-cols-12 gap-2.5">
          <div className="md:col-span-2">
            <input
              type="text"
              data-testid="admin-obs-evo-version-input"
              value={ver}
              onChange={(e) => setVer(e.target.value)}
              placeholder="Phiên bản (vd v2.1)"
              className="w-full px-3 py-1.5 text-xs border border-slate-200 rounded-xl"
            />
          </div>
          <div className="md:col-span-4">
            <input
              type="text"
              data-testid="admin-obs-evo-title-input"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Tiêu đề đợt nâng cấp..."
              className="w-full px-3 py-1.5 text-xs border border-slate-200 rounded-xl"
            />
          </div>
          <div className="md:col-span-4">
            <input
              type="text"
              data-testid="admin-obs-evo-summary-input"
              value={summary}
              onChange={(e) => setSummary(e.target.value)}
              placeholder="Tóm tắt các lỗi đã vá / hiệu năng đạt được..."
              className="w-full px-3 py-1.5 text-xs border border-slate-200 rounded-xl"
            />
          </div>
          <div className="md:col-span-2">
            <button
              type="submit"
              disabled={saving || !ver.trim() || !title.trim()}
              data-testid="admin-obs-evo-save-btn"
              className="w-full inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-xl bg-[#008689] hover:bg-[#007073] disabled:opacity-50 text-white text-xs font-bold cursor-pointer"
            >
              <Plus className="w-3.5 h-3.5" />
              Lưu mốc
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
