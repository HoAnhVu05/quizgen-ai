import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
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
import { QuantaEvolutionLedgerView, QuantaReleaseGateView } from './QuantaGateAndEvolutionView';
import {
  EvolutionReleaseItem,
  ObservatoryOverviewData,
  QuantaTraceItem,
  ReleaseGateData,
} from './types';

interface AdminQuantaObservatoryTabProps {
  onShowToast?: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
}

export const AdminQuantaObservatoryTab: React.FC<AdminQuantaObservatoryTabProps> = ({ onShowToast }) => {
  const [subTab, setSubTab] = useState<'overview' | 'traces' | 'gate' | 'evolution'>('overview');
  const [days, setDays] = useState<number>(30);
  const [loading, setLoading] = useState(false);

  const [overview, setOverview] = useState<ObservatoryOverviewData | null>(null);
  const [traces, setTraces] = useState<QuantaTraceItem[]>([]);
  const [tracesTotal, setTracesTotal] = useState(0);
  const [verdictFilter, setVerdictFilter] = useState('ISSUES');
  const [domainFilter, setDomainFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [searchQuery, setSearchQuery] = useState('');

  const [gate, setGate] = useState<ReleaseGateData | null>(null);
  const [releases, setReleases] = useState<EvolutionReleaseItem[]>([]);

  const fetchAllObservatoryData = useCallback(async () => {
    setLoading(true);
    try {
      const traceParams = new URLSearchParams();
      if (verdictFilter) traceParams.set('verdict', verdictFilter);
      if (domainFilter) traceParams.set('domain', domainFilter);
      if (statusFilter) traceParams.set('status', statusFilter);
      if (searchQuery.trim()) traceParams.set('search', searchQuery.trim());
      traceParams.set('limit', '50');

      const [ovRes, trRes, gtRes, evRes] = await Promise.all([
        apiClient.fetch(`${API_BASE}/ai/observatory/overview?days=${days}`),
        apiClient.fetch(`${API_BASE}/ai/observatory/traces?${traceParams.toString()}`),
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
  }, [days, verdictFilter, domainFilter, statusFilter, searchQuery, onShowToast]);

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
          searchQuery={searchQuery}
          onVerdictChange={setVerdictFilter}
          onDomainChange={setDomainFilter}
          onStatusChange={setStatusFilter}
          onSearchChange={setSearchQuery}
          onFreezeTrace={handleFreezeTrace}
          onResolveTrace={handleResolveTrace}
        />
      )}

      {subTab === 'gate' && <QuantaReleaseGateView gate={gate} />}

      {subTab === 'evolution' && (
        <QuantaEvolutionLedgerView releases={releases} onAddRelease={handleAddRelease} />
      )}
    </div>
  );
};
