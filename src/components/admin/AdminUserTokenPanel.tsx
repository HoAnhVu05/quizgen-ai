import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Cpu,
  Crown,
  History,
  Loader2,
  PlusCircle,
  RefreshCw,
  RotateCcw,
  Sliders,
  Sparkles,
} from 'lucide-react';
import { apiClient } from '../../services/apiClient';
import { DonutChartCard } from './AdminMiniCharts';

interface AdminUserTokenPanelProps {
  userId: string;
  userEmail: string;
  actorEmail?: string;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

const TIER_BADGE_STYLES: Record<string, string> = {
  FREE: 'bg-slate-100 text-slate-700 border-slate-200',
  PRO_MONTH: 'bg-teal-50 text-[#008689] border-teal-200',
  PRO_YEAR: 'bg-amber-50 text-amber-800 border-amber-200',
  ENTERPRISE: 'bg-indigo-50 text-indigo-700 border-indigo-200',
};

export const AdminUserTokenPanel: React.FC<AdminUserTokenPanelProps> = ({
  userId,
  userEmail,
  actorEmail = 'admin@quizgen.ai',
  onShowToast,
}) => {
  const [data, setData] = useState<any | null>(null);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [customAmount, setCustomAmount] = useState('200000');
  const [customLimitInput, setCustomLimitInput] = useState('');
  const [note, setNote] = useState('');

  const fetchTokenDetail = async () => {
    setLoading(true);
    try {
      const res = await apiClient.get(`/admin/tokens/users/${encodeURIComponent(userId || userEmail)}`);
      setData(res);
      if (res?.tokenProfile?.customLimit !== null && res?.tokenProfile?.customLimit !== undefined) {
        setCustomLimitInput(String(res.tokenProfile.customLimit));
      } else {
        setCustomLimitInput('');
      }
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi tải dữ liệu Token', err?.detail || err?.message || 'Không thể lấy thông tin token.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void fetchTokenDetail();
  }, [userId, userEmail]);

  const runAdjust = async (action: string, amount = 0) => {
    setSubmitting(true);
    try {
      const res = await apiClient.post(
        `/admin/tokens/users/${encodeURIComponent(userId || userEmail)}/adjust`,
        { action, amount, note, actor_email: actorEmail }
      );
      setData(res);
      setNote('');
      onShowToast?.('success', 'Cập nhật Token thành công', res?.message || 'Đã lưu điều chỉnh hạn mức token.');
    } catch (err: any) {
      onShowToast?.('error', 'Không thể cập nhật Token', err?.detail || err?.message || 'Vui lòng thử lại.');
    } finally {
      setSubmitting(false);
    }
  };

  if (loading && !data) {
    return (
      <div className="py-12 flex items-center justify-center gap-2 text-xs text-slate-500">
        <Loader2 className="w-4 h-4 animate-spin text-[#008689]" />
        <span>Đang tải dữ liệu Token thực tế theo gói cước...</span>
      </div>
    );
  }

  const profile = data?.tokenProfile;
  if (!profile) {
    return <div className="py-10 text-center text-xs text-slate-400">Không có dữ liệu token cho tài khoản này.</div>;
  }

  const pct = Math.min(100, Number(profile.usagePercent || 0));
  const tierBadge = TIER_BADGE_STYLES[profile.planCode] || TIER_BADGE_STYLES.FREE;

  return (
    <div className="space-y-4">
      {/* Subscription Plan & Quota Context Banner */}
      <div className="rounded-2xl border border-slate-200 bg-gradient-to-r from-slate-50 via-white to-teal-50/40 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2 flex-wrap">
            <Crown className="w-4 h-4 text-amber-500" />
            <span className="text-sm font-extrabold text-slate-800">{profile.planName}</span>
            <span className={`px-2 py-0.5 text-[10px] font-bold rounded-full border ${tierBadge}`}>
              {profile.planCode}
            </span>
            {profile.isOverQuota && (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 text-[10px] font-bold rounded-full bg-rose-50 text-rose-700 border border-rose-200">
                <AlertTriangle className="w-3 h-3" /> Vượt hạn mức gói
              </span>
            )}
          </div>
          <p className="text-[11px] text-slate-500 mt-1">
            Định mức mặc định gói: <strong className="text-slate-700">{profile.tierDefaultLimit.toLocaleString('vi-VN')}</strong> tokens
            {profile.customLimit !== null && (
              <> • Hạn mức riêng: <strong className="text-indigo-700">{Number(profile.customLimit).toLocaleString('vi-VN')}</strong></>
            )}
            {profile.bonusTokens > 0 && (
              <> • Token thưởng: <strong className="text-emerald-700">+{profile.bonusTokens.toLocaleString('vi-VN')}</strong></>
            )}
            {profile.planExpiresAt && <> • Hạn gói: {String(profile.planExpiresAt).slice(0, 10)}</>}
          </p>
        </div>
        <button
          type="button"
          data-testid="admin-user-token-refresh-btn"
          onClick={fetchTokenDetail}
          disabled={loading}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-white border border-slate-200 text-xs font-semibold text-slate-600 hover:text-[#008689] hover:border-[#008689]/40 transition-colors shrink-0"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          <span>Làm mới</span>
        </button>
      </div>

      {/* 4 Real KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <div className="p-3.5 rounded-xl bg-white border border-slate-200">
          <div className="text-[10px] font-bold uppercase text-slate-400">Token Đã Dùng (Chu Kỳ)</div>
          <div className="text-lg font-black text-slate-800 mt-1 tabular-nums">
            {profile.effectiveTokensUsed.toLocaleString('vi-VN')}
          </div>
          <div className="text-[10px] text-slate-500 mt-0.5">
            Tổng tích lũy: {profile.rawTotalTokensUsed.toLocaleString('vi-VN')}
          </div>
        </div>
        <div className="p-3.5 rounded-xl bg-white border border-slate-200">
          <div className="text-[10px] font-bold uppercase text-slate-400">Hạn Mức Hiệu Lực</div>
          <div className="text-lg font-black text-[#008689] mt-1 tabular-nums">
            {profile.effectiveLimit.toLocaleString('vi-VN')}
          </div>
          <div className="text-[10px] text-slate-500 mt-0.5">Theo gói {profile.planCode}</div>
        </div>
        <div className="p-3.5 rounded-xl bg-white border border-slate-200">
          <div className="text-[10px] font-bold uppercase text-slate-400">Token Còn Lại</div>
          <div className={`text-lg font-black mt-1 tabular-nums ${profile.isOverQuota ? 'text-rose-600' : 'text-emerald-700'}`}>
            {profile.remainingTokens.toLocaleString('vi-VN')}
          </div>
          <div className="text-[10px] text-slate-500 mt-0.5">Đã dùng {profile.usagePercent}% hạn mức</div>
        </div>
        <div className="p-3.5 rounded-xl bg-white border border-slate-200">
          <div className="text-[10px] font-bold uppercase text-slate-400">Hoạt Động AI & RAG</div>
          <div className="text-lg font-black text-indigo-700 mt-1 tabular-nums">
            {profile.aiJobsCount} lượt sinh đề
          </div>
          <div className="text-[10px] text-slate-500 mt-0.5">
            {profile.embeddingsCount.toLocaleString('vi-VN')} vectors • {profile.copilotMessagesCount} chat AI
          </div>
        </div>
      </div>

      {/* Progress Bar + Donut Breakdown + Admin Adjustment Controls */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="space-y-3">
          <div className="bg-white rounded-2xl border border-slate-200 p-4">
            <div className="flex items-center justify-between text-xs font-bold text-slate-700 mb-2">
              <span className="flex items-center gap-1.5">
                <Cpu className="w-3.5 h-3.5 text-[#008689]" /> Mức tiêu thụ hạn mức Token
              </span>
              <span className={profile.isOverQuota ? 'text-rose-600' : 'text-[#008689]'}>{profile.usagePercent}%</span>
            </div>
            <div className="w-full h-3 rounded-full bg-slate-100 overflow-hidden">
              <div
                className={`h-full rounded-full transition-all duration-300 ${
                  profile.isOverQuota ? 'bg-rose-500' : pct >= 80 ? 'bg-amber-500' : 'bg-[#008689]'
                }`}
                style={{ width: `${Math.max(pct > 0 ? 3 : 0, pct)}%` }}
              />
            </div>
            <div className="grid grid-cols-2 gap-2 mt-3 text-[11px] text-slate-600">
              <div className="p-2 rounded-lg bg-slate-50 border border-slate-100">
                <div className="text-[10px] text-slate-400">RAG / Embeddings</div>
                <div className="font-bold text-slate-800">{profile.ragTokensUsed.toLocaleString('vi-VN')}</div>
              </div>
              <div className="p-2 rounded-lg bg-slate-50 border border-slate-100">
                <div className="text-[10px] text-slate-400">LLM Prompt + Output</div>
                <div className="font-bold text-slate-800">{profile.llmTokensUsed.toLocaleString('vi-VN')}</div>
              </div>
            </div>
          </div>

          <DonutChartCard
            title="Cơ Cấu Hạn Mức Token"
            subtitle="So sánh tỷ lệ đã tiêu thụ và phần còn lại theo gói"
            centerLabel="Hạn mức"
            data={[
              { label: 'RAG & Embedding', value: profile.ragTokensUsed, color: '#008689' },
              { label: 'LLM Sinh đề', value: profile.llmTokensUsed, color: '#6366f1' },
              { label: 'Token còn lại', value: profile.remainingTokens, color: '#cbd5e1' },
            ]}
          />
        </div>

        {/* Admin Token Controls */}
        <div className="bg-white rounded-2xl border border-slate-200 p-4 space-y-3.5">
          <div className="flex items-center gap-2">
            <Sliders className="w-4 h-4 text-[#008689]" />
            <h4 className="text-xs font-extrabold uppercase tracking-wide text-slate-800">
              Điều Chỉnh Token & Hạn Mức Cá Nhân
            </h4>
          </div>

          <div>
            <label className="block text-[11px] font-bold text-slate-600 mb-1.5">Cấp nhanh Token thưởng</label>
            <div className="flex flex-wrap gap-1.5 mb-2">
              {[50_000, 200_000, 500_000, 1_000_000].map((amt) => (
                <button
                  key={amt}
                  type="button"
                  data-testid={`admin-user-token-quick-topup-${amt}-btn`}
                  disabled={submitting}
                  onClick={() => runAdjust('topup', amt)}
                  className="px-2.5 py-1 rounded-lg bg-emerald-50 hover:bg-emerald-100 text-emerald-700 border border-emerald-200 text-[11px] font-bold transition-colors"
                >
                  +{(amt / 1000).toLocaleString('vi-VN')}K
                </button>
              ))}
            </div>
            <div className="flex items-center gap-2">
              <input
                type="number"
                data-testid="admin-user-token-custom-amount-input"
                min={1000}
                step={10000}
                value={customAmount}
                onChange={(e) => setCustomAmount(e.target.value)}
                className="flex-1 px-3 py-1.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-800 focus:outline-none focus:border-[#008689]"
                placeholder="Nhập số token..."
              />
              <button
                type="button"
                data-testid="admin-user-token-topup-submit-btn"
                disabled={submitting}
                onClick={() => runAdjust('topup', parseInt(customAmount, 10) || 0)}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-[#008689] hover:bg-[#006f72] text-white text-xs font-bold transition-colors"
              >
                <PlusCircle className="w-3.5 h-3.5" /> Cấp thêm
              </button>
            </div>
          </div>

          <div className="pt-2 border-t border-slate-100">
            <label className="block text-[11px] font-bold text-slate-600 mb-1.5">
              Đặt hạn mức riêng (ghi đè mặc định gói {profile.planCode})
            </label>
            <div className="flex items-center gap-2">
              <input
                type="number"
                data-testid="admin-user-token-custom-limit-input"
                min={0}
                step={50000}
                value={customLimitInput}
                onChange={(e) => setCustomLimitInput(e.target.value)}
                className="flex-1 px-3 py-1.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-800 focus:outline-none focus:border-[#008689]"
                placeholder={`Mặc định: ${profile.tierDefaultLimit.toLocaleString('vi-VN')}`}
              />
              <button
                type="button"
                data-testid="admin-user-token-save-limit-btn"
                disabled={submitting || customLimitInput.trim() === ''}
                onClick={() => runAdjust('set_limit', parseInt(customLimitInput, 10) || 0)}
                className="px-3 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-900 disabled:opacity-40 text-white text-xs font-bold transition-colors"
              >
                Lưu hạn mức
              </button>
            </div>
          </div>

          <div>
            <input
              type="text"
              data-testid="admin-user-token-note-input"
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="Ghi chú lý do điều chỉnh (tùy chọn, lưu vào Nhật ký an ninh)..."
              className="w-full px-3 py-1.5 rounded-xl border border-slate-200 text-xs text-slate-700 focus:outline-none focus:border-[#008689]"
            />
          </div>

          <div className="flex flex-wrap items-center gap-2 pt-1">
            <button
              type="button"
              data-testid="admin-user-token-reset-cycle-btn"
              disabled={submitting}
              onClick={() => runAdjust('reset_cycle', 0)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-200 text-xs font-bold transition-colors"
            >
              <RotateCcw className="w-3.5 h-3.5" /> Đặt lại chu kỳ về 0
            </button>
            {(profile.customLimit !== null || profile.bonusTokens > 0) && (
              <button
                type="button"
                data-testid="admin-user-token-clear-override-btn"
                disabled={submitting}
                onClick={() => runAdjust('clear_override', 0)}
                className="px-3 py-1.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-semibold transition-colors"
              >
                Khôi phục mặc định gói
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Recent Real AI Jobs & Adjustment Logs */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-white rounded-2xl border border-slate-200 p-4">
          <h5 className="text-xs font-extrabold text-slate-800 flex items-center gap-1.5 mb-2.5">
            <Sparkles className="w-3.5 h-3.5 text-[#008689]" />
            Lượt Sinh Đề AI Gần Đây ({data?.recentJobs?.length || 0})
          </h5>
          {!data?.recentJobs?.length ? (
            <p className="text-xs text-slate-400 py-4 text-center">Người dùng chưa có lượt sinh đề AI nào.</p>
          ) : (
            <div className="space-y-1.5 max-h-44 overflow-y-auto pr-1">
              {data.recentJobs.map((j: any) => (
                <div key={j.id} className="flex items-center justify-between text-[11px] px-2.5 py-1.5 rounded-lg bg-slate-50 border border-slate-100">
                  <div className="min-w-0">
                    <span className="font-bold text-slate-700">{j.model_version || 'Gemini'}</span>
                    <span className="text-slate-400 ml-1.5">• {j.total_generated || 0} câu</span>
                  </div>
                  <span className="font-mono text-[10px] text-slate-500 shrink-0">
                    {String(j.created_at || '').slice(0, 16)}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="bg-white rounded-2xl border border-slate-200 p-4">
          <h5 className="text-xs font-extrabold text-slate-800 flex items-center gap-1.5 mb-2.5">
            <History className="w-3.5 h-3.5 text-indigo-600" />
            Lịch Sử Điều Chỉnh Token ({data?.adjustmentHistory?.length || 0})
          </h5>
          {!data?.adjustmentHistory?.length ? (
            <p className="text-xs text-slate-400 py-4 text-center">Chưa có lịch sử điều chỉnh token thủ công.</p>
          ) : (
            <div className="space-y-1.5 max-h-44 overflow-y-auto pr-1">
              {data.adjustmentHistory.map((h: any) => (
                <div key={h.id} className="px-2.5 py-1.5 rounded-lg bg-slate-50 border border-slate-100 text-[11px]">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold text-slate-800">{h.action}</span>
                    <span className="font-mono text-[10px] text-slate-400">{String(h.created_at || '').slice(0, 16)}</span>
                  </div>
                  <p className="text-slate-600 truncate mt-0.5">{h.note}</p>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
