import React, { useEffect, useState } from 'react';
import { Loader2, Save, ShieldCheck, Sliders } from 'lucide-react';
import apiClient, { API_BASE } from '../../services/apiClient';
import {
  broadcastSystemConfig,
  DEFAULT_UPLOAD_POLICY,
  UploadPolicyConfig,
} from '../../utils/systemConfig';

export interface AdminUploadPolicyPanelProps {
  initialPolicy?: UploadPolicyConfig;
  actorEmail?: string;
  onSaved?: (nextPolicy: UploadPolicyConfig) => void;
}

export const AdminUploadPolicyPanel: React.FC<AdminUploadPolicyPanelProps> = ({
  initialPolicy,
  actorEmail,
  onSaved,
}) => {
  const [policy, setPolicy] = useState<UploadPolicyConfig>(() => initialPolicy || DEFAULT_UPLOAD_POLICY);
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);

  useEffect(() => {
    if (initialPolicy) setPolicy(initialPolicy);
  }, [initialPolicy]);

  const updateTier = (
    tier: 'free' | 'pro' | 'enterprise',
    field: 'max_mb' | 'max_docs' | 'burst_2m' | 'hourly',
    val: string
  ) => {
    const num = Math.max(1, parseInt(val || '1', 10) || 1);
    setPolicy((prev) => ({
      ...prev,
      tiers: {
        ...prev.tiers,
        [tier]: {
          ...prev.tiers[tier],
          [field]: num,
        },
      },
    }));
  };

  const updateMod = (field: keyof UploadPolicyConfig['moderation'], val: string) => {
    const num = Math.max(1, parseInt(val || '1', 10) || 1);
    setPolicy((prev) => ({
      ...prev,
      moderation: {
        ...prev.moderation,
        [field]: num,
      },
    }));
  };

  const handleSave = async () => {
    setSaving(true);
    setFeedback(null);
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/system-config`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          upload_policy: policy,
          actor_email: actorEmail || 'quizgen.ai.team@gmail.com',
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setFeedback(`Lỗi: ${data?.detail || 'Không thể lưu cấu hình.'}`);
        return;
      }
      if (data?.config) {
        const synced = broadcastSystemConfig(data.config);
        if (synced.upload_policy) setPolicy(synced.upload_policy);
      }
      onSaved?.(policy);
      setFeedback('Đã lưu và áp dụng ngay chính sách Upload & Kiểm duyệt trên toàn máy chủ.');
    } catch {
      setFeedback('Không thể kết nối máy chủ để lưu chính sách.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      className="bg-white border border-slate-200 rounded-3xl p-6 shadow-2xs space-y-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h4 className="text-sm font-extrabold text-slate-900 flex items-center gap-2">
            <Sliders className="w-4 h-4 text-[#008689]" />
            <span>Chính sách Hạn mức Gói Upload &amp; Ngưỡng Kiểm duyệt Bảo vệ Tài nguyên</span>
          </h4>
          <p className="text-xs text-slate-500 mt-0.5">
            Mọi thông số cấu hình tại đây được áp dụng trực tiếp 100% ở cổng kiểm tra tải tài liệu &amp; khóa vi phạm.
          </p>
        </div>

        <button
          type="button"
          data-testid="admin-upload-policy-save-btn"
          disabled={saving}
          onClick={() => void handleSave()}
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#008689] hover:bg-[#006b6e] text-white text-xs font-bold shadow-xs cursor-pointer disabled:opacity-60"
        >
          {saving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />}
          <span>Lưu &amp; Áp dụng Chính sách</span>
        </button>
      </div>

      {feedback && (
        <div
          className="px-3.5 py-2.5 rounded-xl bg-teal-50 border border-teal-200 text-teal-800 text-xs font-semibold flex items-center gap-2"
        >
          <ShieldCheck className="w-4 h-4 shrink-0" />
          <span>{feedback}</span>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {(['free', 'pro', 'enterprise'] as const).map((tierKey) => {
          const t = policy.tiers[tierKey];
          const label = tierKey === 'free' ? 'Gói Miễn Phí (Free)' : tierKey === 'pro' ? 'Gói PRO' : 'Gói Enterprise / Bộ môn';
          return (
            <div key={tierKey} className="p-4 rounded-2xl bg-slate-50 border border-slate-200 space-y-2.5">
              <div className="text-xs font-extrabold text-slate-800">{label}</div>
              <div className="grid grid-cols-2 gap-2.5">
                <label className="text-[11px] text-slate-600 font-semibold space-y-1">
                  <span>Tối đa MB / tệp</span>
                  <input
                    type="number"
                    min={1}
                    max={500}
                    data-testid={`admin-policy-${tierKey}-max-mb-input`}
                    value={t.max_mb}
                    onChange={(e) => updateTier(tierKey, 'max_mb', e.target.value)}
                    className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-bold text-slate-900"
                  />
                </label>
                <label className="text-[11px] text-slate-600 font-semibold space-y-1">
                  <span>Số giáo trình</span>
                  <input
                    type="number"
                    min={1}
                    max={999999}
                    data-testid={`admin-policy-${tierKey}-max-docs-input`}
                    value={t.max_docs}
                    onChange={(e) => updateTier(tierKey, 'max_docs', e.target.value)}
                    className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-bold text-slate-900"
                  />
                </label>
                <label className="text-[11px] text-slate-600 font-semibold space-y-1">
                  <span>Tối đa / 2 phút</span>
                  <input
                    type="number"
                    min={1}
                    max={200}
                    data-testid={`admin-policy-${tierKey}-burst-input`}
                    value={t.burst_2m}
                    onChange={(e) => updateTier(tierKey, 'burst_2m', e.target.value)}
                    className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-bold text-slate-900"
                  />
                </label>
                <label className="text-[11px] text-slate-600 font-semibold space-y-1">
                  <span>Tối đa / 1 giờ</span>
                  <input
                    type="number"
                    min={1}
                    max={2000}
                    data-testid={`admin-policy-${tierKey}-hourly-input`}
                    value={t.hourly}
                    onChange={(e) => updateTier(tierKey, 'hourly', e.target.value)}
                    className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-bold text-slate-900"
                  />
                </label>
              </div>
            </div>
          );
        })}
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-2 border-t border-slate-100">
        <label className="text-[11px] text-slate-600 font-semibold space-y-1">
          <span>Trần trang PDF</span>
          <input
            type="number"
            min={50}
            max={10000}
            data-testid="admin-policy-max-pdf-pages-input"
            value={policy.moderation.max_pdf_pages}
            onChange={(e) => updateMod('max_pdf_pages', e.target.value)}
            className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs font-bold text-slate-900"
          />
        </label>
        <label className="text-[11px] text-slate-600 font-semibold space-y-1">
          <span>Cách ly tối đa</span>
          <input
            type="number"
            min={1}
            max={100}
            data-testid="admin-policy-max-quarantine-input"
            value={policy.moderation.max_quarantined_files}
            onChange={(e) => updateMod('max_quarantined_files', e.target.value)}
            className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs font-bold text-slate-900"
          />
        </label>
        <label className="text-[11px] text-slate-600 font-semibold space-y-1">
          <span>Ngưỡng SimHash (%)</span>
          <input
            type="number"
            min={50}
            max={99}
            data-testid="admin-policy-simhash-pct-input"
            value={policy.moderation.simhash_threshold_pct}
            onChange={(e) => updateMod('simhash_threshold_pct', e.target.value)}
            className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs font-bold text-slate-900"
          />
        </label>
        <label className="text-[11px] text-slate-600 font-semibold space-y-1">
          <span>Ngưỡng Shingle (%)</span>
          <input
            type="number"
            min={50}
            max={99}
            data-testid="admin-policy-shingle-pct-input"
            value={policy.moderation.shingle_threshold_pct}
            onChange={(e) => updateMod('shingle_threshold_pct', e.target.value)}
            className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs font-bold text-slate-900"
          />
        </label>
        <label className="text-[11px] text-slate-600 font-semibold space-y-1">
          <span>Điểm phạt Cooldown</span>
          <input
            type="number"
            min={1}
            max={20}
            data-testid="admin-policy-cooldown-pts-input"
            value={policy.moderation.cooldown_strike_points}
            onChange={(e) => updateMod('cooldown_strike_points', e.target.value)}
            className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs font-bold text-slate-900"
          />
        </label>
        <label className="text-[11px] text-slate-600 font-semibold space-y-1">
          <span>Thời gian Cooldown (phút)</span>
          <input
            type="number"
            min={1}
            max={1440}
            data-testid="admin-policy-cooldown-mins-input"
            value={policy.moderation.cooldown_minutes}
            onChange={(e) => updateMod('cooldown_minutes', e.target.value)}
            className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs font-bold text-slate-900"
          />
        </label>
        <label className="text-[11px] text-slate-600 font-semibold space-y-1">
          <span>Điểm phạt Khóa TK</span>
          <input
            type="number"
            min={2}
            max={30}
            data-testid="admin-policy-lock-pts-input"
            value={policy.moderation.lock_strike_points}
            onChange={(e) => updateMod('lock_strike_points', e.target.value)}
            className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs font-bold text-slate-900"
          />
        </label>
        <label className="text-[11px] text-slate-600 font-semibold space-y-1">
          <span>Thời gian Khóa TK (giờ)</span>
          <input
            type="number"
            min={1}
            max={720}
            data-testid="admin-policy-lock-hrs-input"
            value={policy.moderation.lock_hours}
            onChange={(e) => updateMod('lock_hours', e.target.value)}
            className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-xs font-bold text-slate-900"
          />
        </label>
      </div>
    </div>
  );
};
