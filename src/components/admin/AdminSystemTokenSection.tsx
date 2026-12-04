import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Cpu,
  Eye,
  Loader2,
  RefreshCw,
  Save,
  Sliders,
  Sparkles,
} from 'lucide-react';
import { apiClient, API_BASE } from '../../services/apiClient';
import {
  AreaTrendChartCard,
  DonutChartCard,
  HorizontalBarChartCard,
} from './AdminMiniCharts';

interface AdminSystemTokenSectionProps {
  actorEmail?: string;
  onInspectUser?: (userIdOrEmail: string) => void;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

const TIER_COLORS: Record<string, string> = {
  FREE: '#94a3b8',
  PRO_MONTH: '#008689',
  PRO_YEAR: '#f59e0b',
  ENTERPRISE: '#6366f1',
};

export const AdminSystemTokenSection: React.FC<AdminSystemTokenSectionProps> = ({
  actorEmail = 'admin@quizgen.ai',
  onInspectUser,
  onShowToast,
}) => {
  const [data, setData] = useState<any | null>(null);
  const [loading, setLoading] = useState(true);
  const [savingPolicy, setSavingPolicy] = useState(false);
  const [policyDraft, setPolicyDraft] = useState<Record<string, number>>({
    FREE: 200000,
    PRO_MONTH: 2000000,
    PRO_YEAR: 3000000,
    ENTERPRISE: 15000000,
  });

  const loadOverview = async () => {
    setLoading(true);
    try {
      const res = await apiClient.get('/admin/tokens/system-overview');
      setData(res);
      if (res?.tierPolicies) {
        setPolicyDraft(res.tierPolicies);
      }
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi tải thống kê Token hệ thống', err?.detail || err?.message || 'Không thể kết nối máy chủ.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadOverview();
  }, []);

  const handleSaveTierPolicies = async () => {
    setSavingPolicy(true);
    try {
      const resp = await apiClient.fetch(`${API_BASE}/admin/tokens/tier-policies`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          policies: policyDraft,
          actor_email: actorEmail,
        }),
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(res?.detail || 'Không thể lưu chính sách.');
      onShowToast?.('success', 'Đã lưu định mức Token', res?.message || 'Cập nhật thành công.');
      await loadOverview();
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi lưu định mức', err?.detail || err?.message || 'Không thể lưu chính sách.');
    } finally {
      setSavingPolicy(false);
    }
  };

  if (loading && !data) {
    return (
      <div className="py-16 flex items-center justify-center gap-2 text-xs text-slate-500">
        <Loader2 className="w-4 h-4 animate-spin text-[#008689]" />
        <span>Đang tổng hợp dữ liệu Token thực tế từ toàn hệ thống...</span>
      </div>
    );
  }

  const summary = data?.summary || {};
  const byTier: any[] = data?.byTier || [];
  const topUsers: any[] = data?.topUsers || [];
  const dailyActivity: any[] = data?.dailyActivity || [];

  return (
    <div className="space-y-5">
      {/* Header Bar */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-white rounded-2xl border border-slate-200 p-4">
        <div>
          <h3 className="text-sm font-extrabold text-slate-800 flex items-center gap-2">
            <Cpu className="w-4 h-4 text-[#008689]" />
            Quản Lý Token Đã Sử Dụng Toàn Hệ Thống
          </h3>
          <p className="text-xs text-slate-500 mt-0.5">
            Tổng hợp trực tiếp 100% dữ liệu thực từ <code className="font-mono text-[11px]">rag.db</code>,{' '}
            <code className="font-mono text-[11px]">ai.db</code>, <code className="font-mono text-[11px]">payment.db</code> và{' '}
            <code className="font-mono text-[11px]">auth.db</code>.
          </p>
        </div>
        <button
          type="button"
          data-testid="admin-tokens-refresh-btn"
          onClick={loadOverview}
          disabled={loading}
          className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-slate-50 hover:bg-teal-50 text-slate-700 hover:text-[#008689] border border-slate-200 text-xs font-bold transition-colors shrink-0"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          <span>Cập nhật số liệu</span>
        </button>
      </div>

      {/* 4 System Token KPIs */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
        <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-2xs">
          <div className="text-[11px] font-bold text-slate-400 uppercase">Token Đang Tính (Chu Kỳ)</div>
          <div className="text-2xl font-black text-slate-900 mt-1 tabular-nums">
            {(summary.totalEffectiveTokensUsed ?? summary.totalSystemTokensUsed ?? 0).toLocaleString('vi-VN')}
          </div>
          <div className="text-[11px] text-slate-500 mt-1">
            RAG: {(summary.totalRagTokens || 0).toLocaleString('vi-VN')} • LLM: {(summary.totalLlmTokens || 0).toLocaleString('vi-VN')}
          </div>
          {(summary.totalSystemTokensUsed || 0) !== (summary.totalEffectiveTokensUsed || 0) && (
            <div className="text-[10px] text-slate-400 mt-0.5">
              Tổng tích lũy gốc: {(summary.totalSystemTokensUsed || 0).toLocaleString('vi-VN')}
            </div>
          )}
        </div>
        <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-2xs">
          <div className="text-[11px] font-bold text-slate-400 uppercase">Tổng Hạn Mức Cấp Phát</div>
          <div className="text-2xl font-black text-[#008689] mt-1 tabular-nums">
            {(summary.totalAllocatedQuota || 0).toLocaleString('vi-VN')}
          </div>
          <div className="text-[11px] text-slate-500 mt-1">
            Mức sử dụng chung: <strong>{summary.systemUsagePercent || 0}%</strong> ({summary.totalUsersTracked || 0} tài khoản)
          </div>
        </div>
        <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-2xs">
          <div className="text-[11px] font-bold text-slate-400 uppercase">Lượt AI & Vector RAG</div>
          <div className="text-2xl font-black text-indigo-700 mt-1 tabular-nums">
            {summary.totalAiJobs || 0} <span className="text-sm font-bold text-slate-400">jobs</span>
          </div>
          <div className="text-[11px] text-slate-500 mt-1">
            {(summary.totalEmbeddings || 0).toLocaleString('vi-VN')} embeddings • {summary.totalCopilotMessages || 0} chat AI
          </div>
        </div>
        <div className="bg-white rounded-2xl border border-slate-200 p-4 shadow-2xs">
          <div className="text-[11px] font-bold text-slate-400 uppercase">Cảnh Báo Hạn Mức</div>
          <div className={`text-2xl font-black mt-1 tabular-nums ${(summary.overQuotaUsers || 0) > 0 ? 'text-rose-600' : 'text-emerald-600'}`}>
            {summary.overQuotaUsers || 0}
          </div>
          <div className="text-[11px] text-slate-500 mt-1 flex items-center gap-1">
            {(summary.overQuotaUsers || 0) > 0 ? (
              <><AlertTriangle className="w-3.5 h-3.5 text-rose-500" /> Tài khoản vượt định mức gói</>
            ) : (
              <><Sparkles className="w-3.5 h-3.5 text-emerald-500" /> Tất cả nằm trong hạn mức</>
            )}
          </div>
        </div>
      </div>

      {/* 3 Real-Data Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <DonutChartCard
          title="Tiêu Thụ Token Theo Gói Cước"
          subtitle="Tỷ trọng token thực tế theo từng hạng gói"
          centerLabel="Tổng dùng"
          data={byTier.map((t) => ({
            label: t.tierCode,
            value: t.tokensUsed,
            color: TIER_COLORS[t.tierCode] || '#0ea5e9',
          }))}
        />

        <HorizontalBarChartCard
          title="Top Tài Khoản Tiêu Thụ Token"
          subtitle="Nhấp vào dòng để mở chi tiết & điều chỉnh token"
          data={topUsers.slice(0, 5).map((u) => ({
            id: u.userId,
            label: u.fullName || u.email,
            sublabel: `[${u.planCode}]`,
            value: u.effectiveTokensUsed,
            color: u.isOverQuota ? '#ef4444' : TIER_COLORS[u.planCode] || '#008689',
          }))}
          onItemClick={(item) => {
            if (item.id && onInspectUser) onInspectUser(item.id);
          }}
        />

        <AreaTrendChartCard
          title="Xu Hướng Hoạt Động AI & RAG"
          subtitle="Số lượt sinh đề & truy vấn ngữ nghĩa theo ngày"
          primaryLabel="Sinh đề AI"
          secondaryLabel="Truy xuất RAG"
          points={dailyActivity.map((d) => ({
            label: String(d.date).slice(5),
            value: d.jobs || 0,
            secondaryValue: d.retrievals || 0,
          }))}
        />
      </div>

      {/* Tier Default Token Policy Editor */}
      <div className="bg-white rounded-2xl border border-slate-200 p-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 mb-3">
          <div>
            <h4 className="text-xs font-extrabold uppercase tracking-wide text-slate-800 flex items-center gap-1.5">
              <Sliders className="w-3.5 h-3.5 text-[#008689]" />
              Định Mức Token Mặc Định Theo Gói Cước
            </h4>
            <p className="text-[11px] text-slate-500 mt-0.5">
              Tự động áp dụng cho tài khoản theo gói đăng ký (trừ các tài khoản được đặt hạn mức riêng).
            </p>
          </div>
          <button
            type="button"
            data-testid="admin-tokens-save-policy-btn"
            disabled={savingPolicy}
            onClick={handleSaveTierPolicies}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-[#008689] hover:bg-[#006f72] text-white text-xs font-bold transition-colors shrink-0"
          >
            <Save className="w-3.5 h-3.5" />
            <span>{savingPolicy ? 'Đang lưu...' : 'Lưu định mức gói'}</span>
          </button>
        </div>

        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          {(['FREE', 'PRO_MONTH', 'PRO_YEAR', 'ENTERPRISE'] as const).map((tier) => (
            <div key={tier} className="p-3 rounded-xl bg-slate-50 border border-slate-200/80">
              <div className="text-[11px] font-extrabold text-slate-700 mb-1.5 flex items-center justify-between">
                <span>{tier}</span>
                <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: TIER_COLORS[tier] }} />
              </div>
              <input
                type="number"
                min={0}
                step={50000}
                value={policyDraft[tier] ?? 0}
                onChange={(e) =>
                  setPolicyDraft((prev) => ({
                    ...prev,
                    [tier]: Math.max(0, parseInt(e.target.value, 10) || 0),
                  }))
                }
                className="w-full px-2.5 py-1.5 rounded-lg bg-white border border-slate-200 text-xs font-bold text-slate-800 focus:outline-none focus:border-[#008689]"
              />
            </div>
          ))}
        </div>
      </div>

      {/* Per-User System Token Table */}
      <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-100 flex items-center justify-between">
          <h4 className="text-xs font-extrabold uppercase tracking-wide text-slate-800">
            Bảng Theo Dõi Token Từng Tài Khoản ({topUsers.length})
          </h4>
          <span className="text-[11px] text-slate-400">Bấm biểu tượng con mắt để cấp thêm hoặc đặt lại chu kỳ</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-slate-50/80 border-b border-slate-100 text-[10px] font-bold uppercase text-slate-500">
                <th className="py-2.5 px-4">Người dùng</th>
                <th className="py-2.5 px-3">Gói sử dụng</th>
                <th className="py-2.5 px-3 text-right">Đã dùng</th>
                <th className="py-2.5 px-3 text-right">Hạn mức</th>
                <th className="py-2.5 px-3">Tỷ lệ</th>
                <th className="py-2.5 px-4 text-right">Quản lý</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-xs">
              {topUsers.map((u) => (
                <tr key={u.userId} className="hover:bg-slate-50/70 transition-colors">
                  <td className="py-2.5 px-4">
                    <div className="font-bold text-slate-800">{u.fullName}</div>
                    <div className="text-[11px] text-slate-400">{u.email}</div>
                  </td>
                  <td className="py-2.5 px-3">
                    <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-slate-100 text-slate-700">
                      {u.planCode}
                    </span>
                  </td>
                  <td className="py-2.5 px-3 text-right font-bold text-slate-800 tabular-nums">
                    {u.effectiveTokensUsed.toLocaleString('vi-VN')}
                  </td>
                  <td className="py-2.5 px-3 text-right font-semibold text-slate-600 tabular-nums">
                    {u.effectiveLimit.toLocaleString('vi-VN')}
                  </td>
                  <td className="py-2.5 px-3 w-36">
                    <div className="flex items-center gap-2">
                      <div className="flex-1 h-2 bg-slate-100 rounded-full overflow-hidden">
                        <div
                          className={`h-full rounded-full ${u.isOverQuota ? 'bg-rose-500' : 'bg-[#008689]'}`}
                          style={{ width: `${Math.min(100, Math.max(u.usagePercent > 0 ? 4 : 0, u.usagePercent))}%` }}
                        />
                      </div>
                      <span className="text-[10px] font-bold text-slate-600 w-9 text-right tabular-nums">
                        {u.usagePercent}%
                      </span>
                    </div>
                  </td>
                  <td className="py-2.5 px-4 text-right">
                    {onInspectUser && (
                      <button
                        type="button"
                        onClick={() => onInspectUser(u.userId)}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-teal-50 hover:bg-teal-100 text-[#008689] text-[11px] font-bold transition-colors"
                      >
                        <Eye className="w-3.5 h-3.5" /> Chi tiết
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
