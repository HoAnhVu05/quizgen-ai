import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  Brain,
  History,
  ListChecks,
  RefreshCw,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import { apiClient, API_BASE } from '../../../services/apiClient';
import { AdminSubTabBar } from '../AdminSubTabBar';
import { QuantaOverviewCharts } from './QuantaOverviewCharts';
import { QuantaTraceList } from './QuantaTraceList';
import { QuantaEpisodicView } from './QuantaEpisodicView';
import { QuantaEvolutionLedgerView, QuantaReleaseGateView } from './QuantaGateAndEvolutionView';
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
  const [subTab, setSubTab] = useState<'overview' | 'traces' | 'episodic' | 'gate' | 'evolution'>('overview');
  const [days, setDays] = useState<number>(30);
  const [loading, setLoading] = useState(false);

  const [overview, setOverview] = useState<ObservatoryOverviewData | null>(null);
  const [traces, setTraces] = useState<QuantaTraceItem[]>([]);
  const [tracesTotal, setTracesTotal] = useState(0);
  const [verdictFilter, setVerdictFilter] = useState('ISSUES');
  const [domainFilter, setDomainFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [feedbackFilter, setFeedbackFilter] = useState('');
  const [incidentOnly, setIncidentOnly] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');

  const [episodes, setEpisodes] = useState<QuantaEpisodicItem[]>([]);
  const [episodesTotal, setEpisodesTotal] = useState(0);
  const [epActiveCount, setEpActiveCount] = useState(0);
  const [epRevokedCount, setEpRevokedCount] = useState(0);
  const [epStatusFilter, setEpStatusFilter] = useState('');
  const [epDomainFilter, setEpDomainFilter] = useState('');
  const [epSearchQuery, setEpSearchQuery] = useState('');

  const [gate, setGate] = useState<ReleaseGateData | null>(null);
  const [releases, setReleases] = useState<EvolutionReleaseItem[]>([]);

  const buildTraceParams = useCallback((limitVal: number) => {
    const traceParams = new URLSearchParams();
    if (verdictFilter) traceParams.set('verdict', verdictFilter);
    if (domainFilter) traceParams.set('domain', domainFilter);
    if (statusFilter) traceParams.set('status', statusFilter);
    if (feedbackFilter) traceParams.set('feedback', feedbackFilter);
    if (incidentOnly) traceParams.set('incident_only', 'true');
    if (searchQuery.trim()) traceParams.set('search', searchQuery.trim());
    if (days > 0) traceParams.set('days', String(days));
    traceParams.set('limit', String(limitVal));
    return traceParams;
  }, [verdictFilter, domainFilter, statusFilter, feedbackFilter, incidentOnly, searchQuery, days]);

  const fetchAllObservatoryData = useCallback(async () => {
    setLoading(true);
    try {
      const traceParams = buildTraceParams(50);
      const epParams = new URLSearchParams();
      if (epStatusFilter) epParams.set('status', epStatusFilter);
      if (epDomainFilter) epParams.set('domain', epDomainFilter);
      if (epSearchQuery.trim()) epParams.set('search', epSearchQuery.trim());
      epParams.set('limit', '50');

      const [ovRes, trRes, epRes, gtRes, evRes] = await Promise.all([
        apiClient.fetch(`${API_BASE}/ai/observatory/overview?days=${days}`),
        apiClient.fetch(`${API_BASE}/ai/observatory/traces?${traceParams.toString()}`),
        apiClient.fetch(`${API_BASE}/ai/observatory/episodes?${epParams.toString()}`),
        apiClient.fetch(`${API_BASE}/ai/observatory/gate`),
        apiClient.fetch(`${API_BASE}/ai/observatory/evolution`),
      ]);

      if (ovRes.ok) {
        const d = await ovRes.json();
        setOverview(d);
      }
      if (trRes.ok) {
        const d = await trRes.json();
        setTraces(d.items || []);
        setTracesTotal(Number(d.total || 0));
      }
      if (epRes.ok) {
        const d = await epRes.json();
        setEpisodes(d.items || []);
        setEpisodesTotal(Number(d.total || 0));
        setEpActiveCount(Number(d.activeCount || 0));
        setEpRevokedCount(Number(d.revokedCount || 0));
      }
      if (gtRes.ok) {
        const d = await gtRes.json();
        setGate(d.gate || null);
      }
      if (evRes.ok) {
        const d = await evRes.json();
        setReleases(d.releases || []);
      }
    } catch (err: any) {
      onShowToast?.('warning', 'Không tải được Quanta Observatory', err?.message || 'Vui lòng kiểm tra kết nối ai-service.');
    } finally {
      setLoading(false);
    }
  }, [days, buildTraceParams, epStatusFilter, epDomainFilter, epSearchQuery, onShowToast]);

  useEffect(() => {
    void fetchAllObservatoryData();
  }, [fetchAllObservatoryData]);

  const handleFreezeTrace = async (traceId: string) => {
    const res = await apiClient.fetch(`${API_BASE}/ai/observatory/traces/${traceId}/freeze`, { method: 'POST' });
    if (res.ok) {
      onShowToast?.('success', 'Đã ghim vào Gate', 'Ca lỗi đã được đóng băng làm bài test kiểm duyệt cho các lần update sau.');
      await fetchAllObservatoryData();
    }
  };

  const handleResolveTrace = async (traceId: string, resolutionStatus: string, fixedVersion: string) => {
    const res = await apiClient.fetch(`${API_BASE}/ai/observatory/traces/${traceId}/resolve`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ resolutionStatus, fixedVersion }),
    });
    if (res.ok) {
      onShowToast?.('success', 'Đã cập nhật tiến độ', `Đã đánh dấu ${resolutionStatus} (${fixedVersion}).`);
      await fetchAllObservatoryData();
    }
  };

  const triggerBlobDownload = (blob: Blob, filename: string) => {
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  };

  const handleExportTraces = async () => {
    const params = buildTraceParams(1000);
    params.set('format', 'jsonl');
    const res = await apiClient.fetch(`${API_BASE}/ai/observatory/traces/export?${params.toString()}`);
    if (res.ok) {
      const blob = await res.blob();
      triggerBlobDownload(blob, `quanta_traces_${new Date().toISOString().slice(0, 10)}.jsonl`);
      onShowToast?.('success', 'Đã xuất Log Chẩn đoán', 'Đã tải xuống file .jsonl theo đúng bộ lọc hiện tại.');
    } else {
      onShowToast?.('error', 'Xuất Log thất bại', `HTTP ${res.status}`);
    }
  };

  const handleRevokeEpisode = async (episodeId: string) => {
    const res = await apiClient.fetch(`${API_BASE}/ai/observatory/episodes/${encodeURIComponent(episodeId)}/revoke`, { method: 'POST' });
    if (res.ok) {
      onShowToast?.('success', 'Đã thu hồi ca mẫu', 'Quanta sẽ không học lại ca này ở các lượt tiếp theo.');
      await fetchAllObservatoryData();
    }
  };

  const handleRestoreEpisode = async (episodeId: string) => {
    const res = await apiClient.fetch(`${API_BASE}/ai/observatory/episodes/${encodeURIComponent(episodeId)}/restore`, { method: 'POST' });
    if (res.ok) {
      onShowToast?.('success', 'Đã khôi phục ca mẫu', 'Ca học mẫu đã quay trở lại trạng thái ACTIVE.');
      await fetchAllObservatoryData();
    }
  };

  const handleExportEpisodes = async () => {
    const params = new URLSearchParams();
    params.set('status', epStatusFilter || 'ACTIVE');
    if (epDomainFilter) params.set('domain', epDomainFilter);
    const res = await apiClient.fetch(`${API_BASE}/ai/observatory/episodes/export?${params.toString()}`);
    if (res.ok) {
      const blob = await res.blob();
      triggerBlobDownload(blob, `quanta_episodes_${new Date().toISOString().slice(0, 10)}.jsonl`);
      onShowToast?.('success', 'Đã xuất tập Episodic', 'File JSONL sạch sẵn sàng dùng tái huấn luyện ONNX Router.');
    } else {
      onShowToast?.('error', 'Xuất Episodic thất bại', `HTTP ${res.status}`);
    }
  };

  const handleAddRelease = async (payload: { version: string; title: string; summary: string; fixedIssues: string[] }) => {
    const res = await apiClient.fetch(`${API_BASE}/ai/observatory/evolution`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (res.ok) {
      onShowToast?.('success', 'Đã lưu mốc nâng cấp', `Phiên bản ${payload.version} đã được ghi vào Sổ Tiến Hóa Quanta.`);
      await fetchAllObservatoryData();
    }
  };

  return (
    <div data-testid="admin-quanta-observatory-panel" className="space-y-5">
      {/* Header & Controls */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-extrabold text-slate-900 flex items-center gap-2">
            <Sparkles className="w-5 h-5 text-[#008689]" />
            Quanta AI Observatory & Kiểm định
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Theo dõi Đạt/Gãy theo 4 tín hiệu, soi vết từng tool ReAct, kiểm duyệt trước Deploy và nhật ký tiến hóa Quanta.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <select
            data-testid="admin-obs-days-select"
            value={days}
            onChange={(e) => setDays(Number(e.target.value))}
            className="px-3 py-1.5 text-xs font-bold border border-slate-200 rounded-xl bg-white text-slate-700"
          >
            <option value={7}>7 ngày gần nhất</option>
            <option value={14}>14 ngày gần nhất</option>
            <option value={30}>30 ngày gần nhất</option>
          </select>

          <button
            type="button"
            disabled={loading}
            data-testid="admin-obs-refresh-btn"
            onClick={() => void fetchAllObservatoryData()}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-xs font-bold text-slate-700 cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            Làm mới
          </button>
        </div>
      </div>

      {/* Sub-tab bar */}
      <AdminSubTabBar
        items={[
          {
            id: 'overview',
            label: 'Tổng quan & Biểu đồ',
            testId: 'admin-obs-subtab-overview-btn',
            icon: Activity,
            active: subTab === 'overview',
            onClick: () => setSubTab('overview'),
          },
          {
            id: 'traces',
            label: 'Soi Ca Gãy (Traces)',
            testId: 'admin-obs-subtab-traces-btn',
            icon: ListChecks,
            badge: overview?.kpis?.openIssuesCount || 0,
            active: subTab === 'traces',
            onClick: () => setSubTab('traces'),
          },
          {
            id: 'episodic',
            label: 'Bộ nhớ Học mẫu (Episodic)',
            testId: 'admin-obs-subtab-episodic-btn',
            icon: Brain,
            badge: epActiveCount,
            active: subTab === 'episodic',
            onClick: () => setSubTab('episodic'),
          },
          {
            id: 'gate',
            label: 'Bài Test Kiểm Duyệt',
            testId: 'admin-obs-subtab-gate-btn',
            icon: ShieldCheck,
            active: subTab === 'gate',
            onClick: () => setSubTab('gate'),
          },
          {
            id: 'evolution',
            label: 'Lịch sử Tiến hóa',
            testId: 'admin-obs-subtab-evolution-btn',
            icon: History,
            badge: releases.length,
            active: subTab === 'evolution',
            onClick: () => setSubTab('evolution'),
          },
        ]}
      />

      {subTab === 'overview' && (
        <QuantaOverviewCharts
          overview={overview}
          onJumpToTraces={(v) => {
            if (v) setVerdictFilter(v);
            setSubTab('traces');
          }}
        />
      )}

      {subTab === 'traces' && (
        <QuantaTraceList
          traces={traces}
          total={tracesTotal}
          verdictFilter={verdictFilter}
          domainFilter={domainFilter}
          statusFilter={statusFilter}
          feedbackFilter={feedbackFilter}
          incidentOnly={incidentOnly}
          searchQuery={searchQuery}
          onVerdictChange={setVerdictFilter}
          onDomainChange={setDomainFilter}
          onStatusChange={setStatusFilter}
          onFeedbackChange={setFeedbackFilter}
          onIncidentOnlyChange={setIncidentOnly}
          onSearchChange={setSearchQuery}
          onExportTraces={handleExportTraces}
          onFreezeTrace={handleFreezeTrace}
          onResolveTrace={handleResolveTrace}
        />
      )}

      {subTab === 'episodic' && (
        <QuantaEpisodicView
          episodes={episodes}
          total={episodesTotal}
          activeCount={epActiveCount}
          revokedCount={epRevokedCount}
          statusFilter={epStatusFilter}
          domainFilter={epDomainFilter}
          searchQuery={epSearchQuery}
          onStatusChange={setEpStatusFilter}
          onDomainChange={setEpDomainFilter}
          onSearchChange={setEpSearchQuery}
          onRevoke={handleRevokeEpisode}
          onRestore={handleRestoreEpisode}
          onExportJsonl={handleExportEpisodes}
        />
      )}

      {subTab === 'gate' && <QuantaReleaseGateView gate={gate} />}

      {subTab === 'evolution' && (
        <QuantaEvolutionLedgerView releases={releases} onAddRelease={handleAddRelease} />
      )}
    </div>
  );
};
