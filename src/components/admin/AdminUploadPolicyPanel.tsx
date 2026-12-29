import React from 'react';
import { AlertTriangle, Loader2, RotateCcw, Save, ShieldCheck, Sliders } from 'lucide-react';
import { UploadPolicyConfig } from '../../utils/systemConfig';
import { useUploadPolicy } from './policy/useUploadPolicy';
import { AdminPolicyStrikeSection } from './policy/AdminPolicyStrikeSection';
import { AdminPolicyOcrAndAiSection } from './policy/AdminPolicyOcrAndAiSection';
import { AdminPolicyPlanLimitsCard } from './policy/AdminPolicyPlanLimitsCard';

export interface AdminUploadPolicyPanelProps {
  initialPolicy?: UploadPolicyConfig;
  actorEmail?: string;
  onSaved?: (nextPolicy: UploadPolicyConfig) => void;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
  onOpenPaymentsPlans?: () => void;
}

export const AdminUploadPolicyPanel: React.FC<AdminUploadPolicyPanelProps> = ({
  initialPolicy,
  actorEmail,
  onSaved,
  onShowToast,
  onOpenPaymentsPlans,
}) => {
  const {
    policy,
    plans,
    saving,
    feedback,
    isDirty,
    getDraftValue,
    handleDraftChange,
    commitModField,
    setModerationFlag,
    handleResetDrafts,
    handleSave,
  } = useUploadPolicy({ initialPolicy, actorEmail, onSaved, onShowToast });

  return (
    <div className="space-y-5">
      <div className="bg-white border border-slate-200 rounded-3xl p-6 shadow-sm space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h4 className="text-sm font-extrabold text-slate-900 flex items-center gap-2">
              <Sliders className="w-4 h-4 text-[#008689]" />
              <span>Quy tắc Cộng điểm Strike &amp; Ngưỡng Kiểm duyệt Bảo vệ Tài nguyên</span>
            </h4>
            <p className="text-xs text-slate-500 mt-0.5">
              Cấu hình trực tiếp số điểm Strike cộng thêm cho từng mức vi phạm, ngưỡng Cooldown/Khóa tài khoản và độ nhạy lọc rác.
            </p>
          </div>

          <button
            type="button"
            data-testid="admin-upload-policy-save-btn"
            disabled={saving}
            onClick={() => void handleSave()}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#008689] hover:bg-[#006b6e] text-white text-xs font-bold shadow-sm cursor-pointer disabled:opacity-60"
          >
            {saving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />}
            <span>Lưu &amp; Áp dụng Chính sách</span>
          </button>
        </div>

        {feedback && (
          <div
            className={`px-3.5 py-2.5 rounded-xl border text-xs font-semibold flex items-center gap-2 ${
              feedback.isError
                ? 'bg-rose-50 border-rose-200 text-rose-800'
                : 'bg-teal-50 border-teal-200 text-teal-800'
            }`}
          >
            {feedback.isError ? (
              <AlertTriangle className="w-4 h-4 shrink-0" />
            ) : (
              <ShieldCheck className="w-4 h-4 shrink-0" />
            )}
            <span>{feedback.text}</span>
          </div>
        )}

        <AdminPolicyStrikeSection
          moderation={policy.moderation}
          getDraftValue={getDraftValue}
          onDraftChange={handleDraftChange}
          onCommitField={commitModField}
        />

        <AdminPolicyOcrAndAiSection
          moderation={policy.moderation}
          getDraftValue={getDraftValue}
          onDraftChange={handleDraftChange}
          onCommitField={commitModField}
          onToggleFlag={setModerationFlag}
        />
      </div>

      {isDirty && (
        <div className="sticky bottom-3 z-20 flex flex-wrap items-center justify-between gap-3 px-4 py-3 rounded-2xl bg-amber-50/95 backdrop-blur border border-amber-300 shadow-lg">
          <div className="flex items-center gap-2 text-xs font-bold text-amber-900">
            <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0" />
            <span>Có thay đổi chưa lưu trong chính sách bảo vệ tài nguyên.</span>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              data-testid="admin-policy-sticky-reset-btn"
              disabled={saving}
              onClick={handleResetDrafts}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-white hover:bg-slate-50 border border-slate-300 text-slate-700 text-xs font-bold cursor-pointer disabled:opacity-60"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              <span>Hủy thay đổi</span>
            </button>
            <button
              type="button"
              data-testid="admin-policy-sticky-save-btn"
              disabled={saving}
              onClick={() => void handleSave()}
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-[#008689] hover:bg-[#006b6e] text-white text-xs font-bold shadow-sm cursor-pointer disabled:opacity-60"
            >
              {saving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />}
              <span>Lưu nhanh</span>
            </button>
          </div>
        </div>
      )}

      <AdminPolicyPlanLimitsCard plans={plans} onOpenPaymentsPlans={onOpenPaymentsPlans} />
    </div>
  );
};
