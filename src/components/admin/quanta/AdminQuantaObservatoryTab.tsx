import React, { useCallback, useEffect, useRef, useState } from 'react';
import { RefreshCw, Sparkles } from 'lucide-react';
import { apiClient, API_BASE } from '../../../services/apiClient';
import { QuantaOverviewPanel } from './QuantaOverviewPanel';
import { QuantaTraceList } from './QuantaTraceList';
import { QuantaEpisodicView } from './QuantaEpisodicView';
import { QuantaReleaseAndGatePanel } from './QuantaReleaseAndGatePanel';
import {
  EvolutionReleaseItem,
  ObservatoryOverviewData,
  QuantaEpisodicItem,
  QuantaTraceItem,
  ReleaseGateData,
} from './types';

interface AdminQuantaObservatoryTabProps {
  onShowToast?: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
}

export const AdminQuantaObservatoryTab: React.FC<AdminQuantaObservatoryTabProps> = ({ onShowToast }) => {
  const [activeTab, setActiveTab] = useState<'overview' | 'activity' | 'releases'>('overview');
  const [tab2Mode, setTab2Mode] = useState<'traces' | 'episodic'>('traces');
  const [days, setDays] = useState<number>(30);
  const [includeBackfill, setIncludeBackfill] = useState<boolean>(false);
  const [loading, setLoading] = useState(false);

  const [overview, setOverview] = useState<ObservatoryOverviewData | null>(null);
  const [traces, setTraces] = useState<QuantaTraceItem[]>([]);
  const [tracesTotal, setTracesTotal] = useState(0);
  const [tracesOffset, setTracesOffset] = useState(0);
  const [verdictFilter, setVerdictFilter] = useState('ISSUES');
  const [domainFilter, setDomainFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [feedbackFilter, setFeedbackFilter] = useState('');
  const [failCategoryFilter, setFailCategoryFilter] = useState('');
  const [incidentOnly, setIncidentOnly] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [debouncedSearch, setDebouncedSearch] = useState('');

  const [episodes, setEpisodes] = useState<QuantaEpisodicItem[]>([]);
  const [episodesTotal, setEpisodesTotal] = useState(0);
  const [epOffset, setEpOffset] = useState(0);
  const [epActiveCount, setEpActiveCount] = useState(0);
  const [epRevokedCount, setEpRevokedCount] = useState(0);
  const [epStatusFilter, setEpStatusFilter] = useState('');
  const [epDomainFilter, setEpDomainFilter] = useState('');
  const [epSearchQuery, setEpSearchQuery] = useState('');
  const [debouncedEpSearch, setDebouncedEpSearch] = useState('');

  const [gate, setGate] = useState<ReleaseGateData | null>(null);
  const [releases, setReleases] = useState<EvolutionReleaseItem[]>([]);
  const abortRef = useRef<AbortController | null>(null);
  const PAGE_SIZE = 50;

  useEffect(() => {
    const t = window.setTimeout(() => { setDebouncedSearch(searchQuery); setTracesOffset(0); }, 300);
    return () => window.clearTimeout(t);
  }, [searchQuery]);

  useEffect(() => {
    const t = window.setTimeout(() => { setDebouncedEpSearch(epSearchQuery); setEpOffset(0); }, 300);
    return () => window.clearTimeout(t);
  }, [epSearchQuery]);

  const buildTraceParams = useCallback((limitVal: number, offsetVal = 0) => {
    const p = new URLSearchParams();
    if (verdictFilter) p.set('verdict', verdictFilter);
    if (domainFilter) p.set('domain', domainFilter);
    if (statusFilter) p.set('status', statusFilter);
    if (feedbackFilter) p.set('feedback', feedbackFilter);
    if (failCategoryFilter) p.set('fail_category', failCategoryFilter);
    if (incidentOnly) p.set('incident_only', 'true');
    if (debouncedSearch.trim()) p.set('search', debouncedSearch.trim());
    if (days > 0) p.set('days', String(days));
    p.set('limit', String(limitVal));
    if (offsetVal > 0) p.set('offset', String(offsetVal));
    return p;
  }, [verdictFilter, domainFilter, statusFilter, feedbackFilter, failCategoryFilter, incidentOnly, debouncedSearch, days]);

  const fetchOverview = useCallback(async (signal?: AbortSignal) => {
    const qs = new URLSearchParams({ days: String(days), include_backfill: includeBackfill ? 'true' : 'false' });
    const res = await apiClient.fetch(`${API_BASE}/ai/observatory/overview?${qs.toString()}`, { signal });
    if (res.ok) setOverview(await res.json());
  }, [days, includeBackfill]);

  const fetchTraces = useCallback(async (signal?: AbortSignal) => {
    const res = await apiClient.fetch(`${API_BASE}/ai/observatory/traces?${buildTraceParams(PAGE_SIZE, tracesOffset).toString()}`, { signal });
    if (res.ok) {
      const d = await res.json();
      setTraces(d.items || []);
      setTracesTotal(Number(d.total || 0));
    }
  }, [buildTraceParams, tracesOffset]);

  const fetchEpisodes = useCallback(async (signal?: AbortSignal) => {
    const p = new URLSearchParams();
    if (epStatusFilter) p.set('status', epStatusFilter);
    if (epDomainFilter) p.set('domain', epDomainFilter);
    if (debouncedEpSearch.trim()) p.set('search', debouncedEpSearch.trim());
    p.set('limit', String(PAGE_SIZE));
    if (epOffset > 0) p.set('offset', String(epOffset));
    const res = await apiClient.fetch(`${API_BASE}/ai/observatory/episodes?${p.toString()}`, { signal });
    if (res.ok) {
      const d = await res.json();
      setEpisodes(d.items || []);
      setEpisodesTotal(Number(d.total || 0));
      setEpActiveCount(Number(d.activeCount || 0));
      setEpRevokedCount(Number(d.revokedCount || 0));
    }
  }, [epStatusFilter, epDomainFilter, debouncedEpSearch, epOffset]);

  const fetchGateAndReleases = useCallback(async (signal?: AbortSignal) => {
    const [gRes, eRes] = await Promise.all([
      apiClient.fetch(`${API_BASE}/ai/observatory/gate`, { signal }),
      apiClient.fetch(`${API_BASE}/ai/observatory/evolution`, { signal }),
    ]);
    if (gRes.ok) setGate((await gRes.json()).gate || null);
    if (eRes.ok) setReleases((await eRes.json()).releases || []);
  }, []);

  const fetchCurrentTab = useCallback(async () => {
    if (abortRef.current) abortRef.current.abort();
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    setLoading(true);
    try {
      if (activeTab === 'overview') {
        await fetchOverview(ctrl.signal);
      } else if (activeTab === 'activity') {
        if (tab2Mode === 'traces') await fetchTraces(ctrl.signal);
        else await fetchEpisodes(ctrl.signal);
      } else {
        await fetchGateAndReleases(ctrl.signal);
      }
    } catch (err: any) {
      if (err?.name === 'AbortError') return;
      onShowToast?.('warning', 'Không tải được dữ liệu', err?.message || 'Vui lòng thử lại sau.');
    } finally {
      if (abortRef.current === ctrl) setLoading(false);
    }
  }, [activeTab, tab2Mode, fetchOverview, fetchTraces, fetchEpisodes, fetchGateAndReleases, onShowToast]);

  useEffect(() => {
    void fetchCurrentTab();
    return () => { if (abortRef.current) abortRef.current.abort(); };
  }, [fetchCurrentTab]);

  const assertMutationOk = async (res: Response, label: string) => {
    if (res.ok) return;
    const errData = await res.json().catch(() => ({}));
    const msg = typeof errData?.detail === 'string' ? errData.detail : `HTTP ${res.status}`;
    onShowToast?.('error', `${label} thất bại`, msg);
    throw new Error(msg);
  };
  const triggerBlobDownload = (blob: Blob, filename: string) => {
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url; a.download = filename; document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(url);
  };
  const handleFreezeTrace = async (traceId: string) => {
    const res = await apiClient.fetch(`${API_BASE}/ai/observatory/traces/${traceId}/freeze`, { method: 'POST' });
    await assertMutationOk(res, 'Đưa vào bộ kiểm thử');
    onShowToast?.('success', 'Đã đưa vào bộ kiểm thử', 'Ca lỗi đã được đóng băng để kiểm định hồi quy.');
    await fetchTraces();
  };
  const handleResolveTrace = async (traceId: string, resolutionStatus: string, fixedVersion: string) => {
    const res = await apiClient.fetch(`${API_BASE}/ai/observatory/traces/${traceId}/resolve`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ resolutionStatus, fixedVersion }),
    });
    await assertMutationOk(res, 'Cập nhật tình trạng');
    onShowToast?.('success', 'Đã cập nhật tình trạng', `Đã đánh dấu đã khắc phục (${fixedVersion}).`);
    await fetchTraces();
  };
  const handleExportTraces = async () => {
    const p = buildTraceParams(1000); p.set('format', 'jsonl');
    const res = await apiClient.fetch(`${API_BASE}/ai/observatory/traces/export?${p.toString()}`);
    if (res.ok) { triggerBlobDownload(await res.blob(), `quanta_traces_${new Date().toISOString().slice(0, 10)}.jsonl`); onShowToast?.('success', 'Đã xuất nhật ký', 'Đã tải xuống tệp JSONL.'); }
    else onShowToast?.('error', 'Xuất nhật ký thất bại', `HTTP ${res.status}`);
  };
  const handleRevokeEpisode = async (episodeId: string) => {
    const res = await apiClient.fetch(`${API_BASE}/ai/observatory/episodes/${encodeURIComponent(episodeId)}/revoke`, { method: 'POST' });
    await assertMutationOk(res, 'Tạm tắt mẫu học');
    onShowToast?.('success', 'Đã tạm tắt mẫu học', 'Quanta sẽ không dùng lại mẫu này cho tới khi khôi phục.');
    await fetchEpisodes();
  };
  const handleRestoreEpisode = async (episodeId: string) => {
    const res = await apiClient.fetch(`${API_BASE}/ai/observatory/episodes/${encodeURIComponent(episodeId)}/restore`, { method: 'POST' });
    await assertMutationOk(res, 'Khôi phục mẫu học');
    onShowToast?.('success', 'Đã khôi phục mẫu học', 'Mẫu học đã hoạt động trở lại.');
    await fetchEpisodes();
  };
  const handleExportEpisodes = async () => {
    const p = new URLSearchParams({ status: epStatusFilter || 'ACTIVE' });
    if (epDomainFilter) p.set('domain', epDomainFilter);
    if (debouncedEpSearch.trim()) p.set('search', debouncedEpSearch.trim());
    const res = await apiClient.fetch(`${API_BASE}/ai/observatory/episodes/export?${p.toString()}`);
    if (res.ok) { triggerBlobDownload(await res.blob(), `quanta_episodes_${new Date().toISOString().slice(0, 10)}.jsonl`); onShowToast?.('success', 'Đã xuất bộ nhớ học mẫu', 'Đã tải xuống tệp JSONL.'); }
    else onShowToast?.('error', 'Xuất dữ liệu thất bại', `HTTP ${res.status}`);
  };
  const handleAddRelease = async (payload: { version: string; title: string; summary: string; fixedIssues: string[] }) => {
    const res = await apiClient.fetch(`${API_BASE}/ai/observatory/evolution`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
    });
    await assertMutationOk(res, 'Lưu mốc phiên bản');
    onShowToast?.('success', 'Đã lưu mốc phiên bản', `Đã ghi nhận ${payload.version} vào lịch sử.`);
    await fetchGateAndReleases();
  };

  const eh = overview?.engineHealth;
  const activeEpisodesDisplay = eh?.activeEpisodesCount ?? epActiveCount;
  const engineVersion = eh?.version || 'v3.4';
  const openIssues = overview?.kpis?.openIssuesCount || 0;

  return (
    <div data-testid="admin-quanta-observatory-panel" className="space-y-4">
      {/* Single-row header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="text-base font-extrabold text-slate-900 flex items-center gap-2">
            <Sparkles className="w-4 h-4 text-[#008689]" />
            Quanta AI & Kiểm định
          </h2>

          <div className="inline-flex items-center p-1 rounded-xl bg-slate-100 border border-slate-200/80 gap-0.5">
            <button
              type="button"
              data-testid="admin-obs-subtab-overview-btn"
              onClick={() => setActiveTab('overview')}
              className={`px-3 py-1.5 rounded-lg text-xs font-bold transition-colors cursor-pointer ${
                activeTab === 'overview' ? 'bg-white text-[#008689] shadow-sm' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              Tổng quan
            </button>
            <button
              type="button"
              data-testid="admin-obs-subtab-traces-btn"
              onClick={() => setActiveTab('activity')}
              className={`px-3 py-1.5 rounded-lg text-xs font-bold transition-colors cursor-pointer inline-flex items-center gap-1.5 ${
                activeTab === 'activity' ? 'bg-white text-[#008689] shadow-sm' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <span>Hội thoại & Học mẫu</span>
              {openIssues > 0 && (
                <span className="px-1.5 py-0 rounded-full bg-rose-500 text-white text-[10px] font-extrabold tabular-nums">
                  {openIssues}
                </span>
              )}
            </button>
            <button
              type="button"
              data-testid="admin-obs-subtab-gate-btn"
              onClick={() => setActiveTab('releases')}
              className={`px-3 py-1.5 rounded-lg text-xs font-bold transition-colors cursor-pointer ${
                activeTab === 'releases' ? 'bg-white text-[#008689] shadow-sm' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              Kiểm định & Phiên bản
            </button>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            data-testid="admin-obs-days-select"
            value={days}
            onChange={(e) => setDays(Number(e.target.value))}
            className="px-2.5 py-1.5 text-xs font-bold border border-slate-200 rounded-xl bg-white text-slate-700"
          >
            <option value={7}>7 ngày</option>
            <option value={14}>14 ngày</option>
            <option value={30}>30 ngày</option>
            <option value={90}>90 ngày</option>
          </select>

          <label className="inline-flex items-center gap-1.5 px-2.5 py-1.5 text-[11px] font-semibold text-slate-600 border border-slate-200 rounded-xl bg-white cursor-pointer">
            <input
              type="checkbox"
              data-testid="admin-obs-include-backfill-toggle"
              checked={includeBackfill}
              onChange={(e) => setIncludeBackfill(e.target.checked)}
              className="rounded border-slate-300 text-[#008689]"
            />
            Gồm lịch sử cũ
          </label>

          <button
            type="button"
            disabled={loading}
            data-testid="admin-obs-refresh-btn"
            onClick={() => void fetchCurrentTab()}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-xs font-bold text-slate-700 cursor-pointer disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            Làm mới
          </button>
        </div>
      </div>

      {/* Live capability strip */}
      <div className="px-4 py-2 rounded-xl border border-slate-200/80 bg-white text-[11px] text-slate-600 flex flex-wrap items-center gap-x-2 gap-y-1">
        {eh ? (
          <>
            <span className="font-extrabold text-[#008689]">Quanta {eh.version}</span>
            <span className="text-slate-300">·</span>
            <span className="tabular-nums">{eh.toolsCount} Công cụ</span>
            <span className="text-slate-300">·</span>
            <span className="tabular-nums">{eh.uiElementsCount.toLocaleString('vi-VN')} phần tử UI ({eh.uiZonesCount} vùng)</span>
            <span className="text-slate-300">·</span>
            <span className="tabular-nums">{eh.activeEpisodesCount} mẫu học ({eh.episodeTotalReuses} lượt dùng)</span>
            <span className="text-slate-300">·</span>
            <span className="tabular-nums">{eh.userMemoryProfilesCount} hồ sơ GV</span>
          </>
        ) : (
          <div className="h-3.5 w-2/3 rounded bg-slate-100 animate-pulse" />
        )}
      </div>

      {/* Tab 1 */}
      {activeTab === 'overview' && (
        <QuantaOverviewPanel
          overview={overview} includeBackfill={includeBackfill}
          onJumpToIssues={() => { setVerdictFilter('ISSUES'); setStatusFilter('OPEN'); setFailCategoryFilter(''); setTracesOffset(0); setTab2Mode('traces'); setActiveTab('activity'); }}
          onJumpToFailCategory={(cat) => { setVerdictFilter(''); setStatusFilter(''); setFailCategoryFilter(cat); setTracesOffset(0); setTab2Mode('traces'); setActiveTab('activity'); }}
        />
      )}

      {/* Tab 2 */}
      {activeTab === 'activity' && (
        <div className="space-y-3">
          <div className="inline-flex items-center p-1 rounded-xl bg-slate-100 border border-slate-200/80 gap-0.5">
            <button type="button" data-testid="admin-obs-tab2-traces-btn" onClick={() => setTab2Mode('traces')} className={`px-3 py-1.5 rounded-lg text-xs font-bold transition-colors cursor-pointer ${tab2Mode === 'traces' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-600 hover:text-slate-900'}`}>
              Nhật ký hội thoại
            </button>
            <button type="button" data-testid="admin-obs-subtab-episodic-btn" onClick={() => setTab2Mode('episodic')} className={`px-3 py-1.5 rounded-lg text-xs font-bold transition-colors cursor-pointer ${tab2Mode === 'episodic' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-600 hover:text-slate-900'}`}>
              Bộ nhớ học mẫu ({activeEpisodesDisplay})
            </button>
          </div>
          {tab2Mode === 'traces' ? (
            <QuantaTraceList
              traces={traces} total={tracesTotal} offset={tracesOffset} pageSize={PAGE_SIZE} defaultFixedVersion={engineVersion} onPageChange={setTracesOffset}
              verdictFilter={verdictFilter} domainFilter={domainFilter} statusFilter={statusFilter} feedbackFilter={feedbackFilter} failCategoryFilter={failCategoryFilter} incidentOnly={incidentOnly} searchQuery={searchQuery}
              onVerdictChange={(v) => { setTracesOffset(0); setVerdictFilter(v); }} onDomainChange={(v) => { setTracesOffset(0); setDomainFilter(v); }}
              onStatusChange={(v) => { setTracesOffset(0); setStatusFilter(v); }} onFeedbackChange={(v) => { setTracesOffset(0); setFeedbackFilter(v); }}
              onFailCategoryChange={(v) => { setTracesOffset(0); setFailCategoryFilter(v); }} onIncidentOnlyChange={(v) => { setTracesOffset(0); setIncidentOnly(v); }}
              onSearchChange={setSearchQuery} onExportTraces={handleExportTraces} onFreezeTrace={handleFreezeTrace} onResolveTrace={handleResolveTrace}
            />
          ) : (
            <QuantaEpisodicView
              episodes={episodes} total={episodesTotal} offset={epOffset} pageSize={PAGE_SIZE} onPageChange={setEpOffset}
              activeCount={epActiveCount} revokedCount={epRevokedCount} statusFilter={epStatusFilter} domainFilter={epDomainFilter} searchQuery={epSearchQuery}
              onStatusChange={(v) => { setEpOffset(0); setEpStatusFilter(v); }} onDomainChange={(v) => { setEpOffset(0); setEpDomainFilter(v); }}
              onSearchChange={setEpSearchQuery} onRevoke={handleRevokeEpisode} onRestore={handleRestoreEpisode} onExportJsonl={handleExportEpisodes}
            />
          )}
        </div>
      )}

      {/* Tab 3 */}
      {activeTab === 'releases' && (
        <QuantaReleaseAndGatePanel
          gate={gate}
          releases={releases}
          onAddRelease={handleAddRelease}
        />
      )}
    </div>
  );
};
