import React, { useCallback, useEffect, useState } from 'react';
import { Gift, Loader2, Save } from 'lucide-react';
import apiClient, { resolveApiUrl } from '../../services/apiClient';

interface SpringGiftConfig {
  enabled: boolean;
  campaignId: string;
  title: string;
  message: string;
  bonusTokens: number;
  voucherCode: string;
}

interface AdminSpringGiftSettingsCardProps {
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

const DEFAULT_GIFT: SpringGiftConfig = {
  enabled: true,
  campaignId: 'tet-2027',
  title: 'Lì Xì Khai Xuân Như Ý',
  message: 'Kính chúc Quý Thầy Cô năm mới Vạn Sự Khởi Sắc - Giảng Đường Hân Hoan - Thi Cử Thắng Lợi!',
  bonusTokens: 50000,
  voucherCode: '',
};

export const AdminSpringGiftSettingsCard: React.FC<AdminSpringGiftSettingsCardProps> = ({
  onShowToast,
}) => {
  const [config, setConfig] = useState<SpringGiftConfig>(DEFAULT_GIFT);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const loadConfig = useCallback(async () => {
    setLoading(true);
    try {
      const data = await apiClient.get<Partial<SpringGiftConfig>>('/theme/spring-gift/status');
      if (data) {
        setConfig({
          enabled: data.enabled !== false,
          campaignId: String(data.campaignId || 'tet-2027'),
          title: String(data.title || DEFAULT_GIFT.title),
          message: String(data.message || DEFAULT_GIFT.message),
          bonusTokens: Math.max(0, Number(data.bonusTokens ?? 50000)),
          voucherCode: String(data.voucherCode || ''),
        });
      }
    } catch {
      // keep defaults if endpoint unavailable on cold start
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadConfig();
  }, [loadConfig]);

  const handleSave = async () => {
    setSaving(true);
    setStatusMsg(null);
    try {
      const resp = await apiClient.fetch(resolveApiUrl('/api/v1/admin/theme/spring-gift'), {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(config),
      });
      if (!resp.ok) {
        const errBody = await resp.json().catch(() => ({}));
        throw new Error(String(errBody?.detail || `HTTP ${resp.status}`));
      }
      setStatusMsg('Đã lưu cài đặt Lì Xì Tết.');
      onShowToast?.('success', 'Đã lưu Lì Xì Tết', 'Cấu hình popup và quà tặng Token đã được cập nhật.');
    } catch (err: any) {
      const msg = err?.message || 'Không thể lưu cấu hình Lì Xì Tết.';
      setStatusMsg(msg);
      onShowToast?.('error', 'Lưu thất bại', msg);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="bg-white border border-rose-200/80 rounded-2xl p-4 shadow-sm space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <div className="w-8 h-8 rounded-xl bg-rose-50 text-rose-600 flex items-center justify-center">
            <Gift className="w-4 h-4" />
          </div>
          <div>
            <h4 className="text-xs font-extrabold text-slate-900">Cài đặt Popup Lì Xì Tết &amp; Quà Token thật</h4>
            <p className="text-[11px] text-slate-500">Mỗi tài khoản chỉ nhận 1 lần theo Mã đợt chiến dịch.</p>
          </div>
        </div>

        <button
          type="button"
          data-testid="admin-spring-gift-toggle-btn"
          onClick={() => setConfig((prev) => ({ ...prev, enabled: !prev.enabled }))}
          className={`px-3 py-1 rounded-full text-[11px] font-bold border cursor-pointer ${
            config.enabled
              ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
              : 'bg-slate-100 text-slate-500 border-slate-200'
          }`}
        >
          {config.enabled ? 'Đang bật' : 'Đã tắt'}
        </button>
      </div>

      {loading ? (
        <div className="py-4 flex items-center justify-center gap-2 text-xs text-slate-400">
          <Loader2 className="w-4 h-4 animate-spin text-rose-500" />
          <span>Đang tải cài đặt Lì Xì...</span>
        </div>
      ) : (
        <div className="space-y-2.5">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
            <label className="space-y-1 text-[11px] font-semibold text-slate-600">
              <span>Mã đợt chiến dịch</span>
              <input
                type="text"
                data-testid="admin-spring-gift-campaign-input"
                value={config.campaignId}
                onChange={(e) => setConfig((prev) => ({ ...prev, campaignId: e.target.value }))}
                placeholder="tet-2027"
                className="w-full px-2.5 py-1.5 text-xs font-mono border border-slate-200 rounded-xl focus:outline-none focus:border-[#008689]"
              />
            </label>
            <label className="space-y-1 text-[11px] font-semibold text-slate-600">
              <span>Token AI tặng thật</span>
              <input
                type="number"
                min={0}
                step={5000}
                data-testid="admin-spring-gift-tokens-input"
                value={config.bonusTokens}
                onChange={(e) => setConfig((prev) => ({ ...prev, bonusTokens: Math.max(0, Number(e.target.value) || 0) }))}
                className="w-full px-2.5 py-1.5 text-xs font-mono border border-slate-200 rounded-xl focus:outline-none focus:border-[#008689]"
              />
            </label>
            <label className="space-y-1 text-[11px] font-semibold text-slate-600">
              <span>Mã voucher (tùy chọn)</span>
              <input
                type="text"
                data-testid="admin-spring-gift-voucher-input"
                value={config.voucherCode}
                onChange={(e) => setConfig((prev) => ({ ...prev, voucherCode: e.target.value }))}
                placeholder="TET2027"
                className="w-full px-2.5 py-1.5 text-xs font-mono border border-slate-200 rounded-xl focus:outline-none focus:border-[#008689]"
              />
            </label>
          </div>

          <label className="block space-y-1 text-[11px] font-semibold text-slate-600">
            <span>Tiêu đề popup</span>
            <input
              type="text"
              data-testid="admin-spring-gift-title-input"
              value={config.title}
              onChange={(e) => setConfig((prev) => ({ ...prev, title: e.target.value }))}
              className="w-full px-2.5 py-1.5 text-xs border border-slate-200 rounded-xl focus:outline-none focus:border-[#008689]"
            />
          </label>

          <label className="block space-y-1 text-[11px] font-semibold text-slate-600">
            <span>Lời chúc đầu xuân</span>
            <textarea
              rows={2}
              data-testid="admin-spring-gift-message-input"
              value={config.message}
              onChange={(e) => setConfig((prev) => ({ ...prev, message: e.target.value }))}
              className="w-full px-2.5 py-1.5 text-xs border border-slate-200 rounded-xl focus:outline-none focus:border-[#008689] resize-none"
            />
          </label>

          <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
            <span className="text-[11px] text-slate-500">{statusMsg || ''}</span>
            <button
              type="button"
              data-testid="admin-spring-gift-save-btn"
              disabled={saving}
              onClick={() => void handleSave()}
              className="inline-flex items-center gap-1.5 h-8 px-3.5 rounded-xl bg-[#008689] hover:bg-[#006f72] text-white text-xs font-bold cursor-pointer disabled:opacity-50"
            >
              {saving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />}
              <span>Lưu cài đặt Lì Xì</span>
            </button>
          </div>
        </div>
      )}
    </div>
  );
};

export default AdminSpringGiftSettingsCard;
