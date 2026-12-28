import React from 'react';
import {
  Cpu,
  Flame,
  Globe,
  HardDrive,
  Sliders,
  Terminal,
  Zap,
} from 'lucide-react';
import { UploadPolicyConfig } from '../../../utils/systemConfig';

export const ALLOWED_ADMIN_AI_MODELS = [
  { value: 'gemini-3-flash-preview', label: 'Gemini 3 Flash Preview (Ưu tiên mặc định)' },
  { value: 'gemini-2.5-flash', label: 'Gemini 2.5 Flash (Cân bằng tốc độ)' },
  { value: 'gemini-2.5-pro', label: 'Gemini 2.5 Pro (Độ sâu học thuật)' },
  { value: 'gemini-3.1-flash-lite-preview', label: 'Gemini 3.1 Flash Lite (Siêu tiết kiệm)' },
] as const;

const SYSTEM_FEATURE_FLAGS = [
  { key: 'forum_enabled', label: 'Diễn đàn' },
  { key: 'qgroup_enabled', label: 'Q-Group' },
  { key: 'payments_enabled', label: 'Thanh toán VietQR' },
  { key: 'ai_copilot_enabled', label: 'Quanta AI' },
  { key: 'qti_export_enabled', label: 'Xuất LMS' },
] as const;

export interface AdminSystemControlsCardProps {
  allowRegistration: boolean;
  defaultModel: string;
  peakExamMode: boolean;
  featureFlags: Record<string, boolean>;
  uploadPolicy: UploadPolicyConfig;
  savingConfig: boolean;
  onToggleRegistration: () => void;
  onModelChange: (model: string) => void;
  onOpenLibraryPolicy: () => void;
  onTogglePeakMode: () => void;
  onToggleFeatureFlag: (flagKey: string, label: string) => void;
  onClearSystemCache: () => void;
  onOpenSecretCommand?: () => void;
}

export const AdminSystemControlsCard: React.FC<AdminSystemControlsCardProps> = ({
  allowRegistration,
  defaultModel,
  peakExamMode,
  featureFlags,
  uploadPolicy,
  savingConfig,
  onToggleRegistration,
  onModelChange,
  onOpenLibraryPolicy,
  onTogglePeakMode,
  onToggleFeatureFlag,
  onClearSystemCache,
  onOpenSecretCommand,
}) => {
  const normalizedModel = ALLOWED_ADMIN_AI_MODELS.some((m) => m.value === defaultModel)
    ? defaultModel
    : 'gemini-3-flash-preview';

  return (
    <div className="bg-white border border-[#E5EDF5] rounded-[22px] p-5 sm:p-6 space-y-4 shadow-[0_4px_18px_rgba(25,70,100,0.04)]">
      <div className="flex items-center gap-2.5 border-b border-slate-100 pb-3.5">
        <div className="w-8 h-8 rounded-xl bg-amber-50 text-amber-600 border border-amber-200 flex items-center justify-center shrink-0">
          <Sliders className="w-4 h-4" />
        </div>
        <div>
          <h3 className="text-sm font-bold text-[#142B45]">
            Điều khiển vận hành hệ thống
          </h3>
          <p className="text-[11px] text-slate-500">
            Cấu hình lưu thực tế vào cơ sở dữ liệu và đồng bộ đa dịch vụ.
          </p>
        </div>
      </div>

      {/* 4 công tắc chính */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3.5">
        <div className="p-3.5 rounded-2xl bg-slate-50 border border-slate-200/90 flex flex-col justify-between space-y-2.5">
          <div>
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold text-slate-800">Cổng đăng ký tự do</span>
              <Globe className="w-4 h-4 text-slate-400" />
            </div>
            <p className="text-[11px] text-slate-500 mt-1">
              {allowRegistration ? 'Cho phép tự đăng ký tài khoản' : 'Đang khóa, chỉ tài khoản được mời'}
            </p>
          </div>
          <button
            type="button"
            data-testid="admin-overview-reg-toggle-btn"
            disabled={savingConfig}
            onClick={onToggleRegistration}
            className={`w-full py-1.5 px-3 rounded-xl text-xs font-bold transition-all cursor-pointer disabled:opacity-60 ${
              allowRegistration
                ? 'bg-emerald-600 hover:bg-emerald-700 text-white shadow-sm'
                : 'bg-rose-100 text-rose-800 border border-rose-300'
            }`}
          >
            {allowRegistration ? 'Đang mở (Tự do)' : 'Đang khóa (Chỉ mời)'}
          </button>
        </div>

        <div className="p-3.5 rounded-2xl bg-slate-50 border border-slate-200/90 flex flex-col justify-between space-y-2.5">
          <div>
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold text-slate-800">Mô hình AI mặc định</span>
              <Cpu className="w-4 h-4 text-purple-500" />
            </div>
            <p className="text-[11px] text-slate-500 mt-1">
              Động cơ Gemini sinh ma trận &amp; đề thi
            </p>
          </div>
          <select
            data-testid="admin-overview-ai-model-select"
            disabled={savingConfig}
            value={normalizedModel}
            onChange={(e) => onModelChange(e.target.value)}
            className="w-full bg-white border border-slate-200 text-slate-800 text-xs font-bold rounded-xl px-2.5 py-1.5 outline-none focus:border-[#008689] cursor-pointer disabled:opacity-60"
          >
            {ALLOWED_ADMIN_AI_MODELS.map((m) => (
              <option key={m.value} value={m.value}>
                {m.label}
              </option>
            ))}
          </select>
        </div>

        <div className="p-3.5 rounded-2xl bg-slate-50 border border-slate-200/90 flex flex-col justify-between space-y-2.5">
          <div>
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold text-slate-800">Hạn mức Upload</span>
              <HardDrive className="w-4 h-4 text-teal-600" />
            </div>
            <p className="text-[11px] text-slate-500 mt-1 leading-relaxed">
              Free {uploadPolicy.tiers.free.max_mb}MB • PRO {uploadPolicy.tiers.pro.max_mb}MB • Khóa{' '}
              {uploadPolicy.moderation.lock_strike_points}đ
            </p>
          </div>
          <button
            type="button"
            data-testid="admin-overview-upload-policy-link-btn"
            onClick={onOpenLibraryPolicy}
            className="w-full py-1.5 px-2.5 rounded-xl bg-white hover:bg-teal-50 text-[#008689] border border-teal-200 text-xs font-bold transition-colors cursor-pointer"
          >
            Cấu hình Kho giáo trình →
          </button>
        </div>

        <div className="p-3.5 rounded-2xl bg-slate-50 border border-slate-200/90 flex flex-col justify-between space-y-2.5">
          <div>
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold text-slate-800">Giờ cao điểm khảo thí</span>
              <Flame className="w-4 h-4 text-amber-500" />
            </div>
            <p className="text-[11px] text-slate-500 mt-1">
              {peakExamMode ? 'Đang ưu tiên tài nguyên cho kỳ thi' : 'Vận hành tiêu chuẩn'}
            </p>
          </div>
          <button
            type="button"
            data-testid="admin-overview-peak-mode-btn"
            disabled={savingConfig}
            onClick={onTogglePeakMode}
            className={`w-full py-1.5 px-3 rounded-xl text-xs font-bold transition-all cursor-pointer flex items-center justify-center gap-1.5 disabled:opacity-60 ${
              peakExamMode
                ? 'bg-amber-500 hover:bg-amber-600 text-white shadow-sm'
                : 'bg-slate-200 text-slate-700 hover:bg-slate-300'
            }`}
          >
            <Zap className="w-3.5 h-3.5" />
            <span>{peakExamMode ? 'Đang bật cao điểm' : 'Bật giờ cao điểm'}</span>
          </button>
        </div>
      </div>

      {/* Dải bật/tắt 5 phân hệ & 2 nút vận hành gọn */}
      <div className="pt-3 border-t border-slate-100 flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[11px] font-bold text-slate-600 mr-0.5">Phân hệ:</span>
          {SYSTEM_FEATURE_FLAGS.map((f) => {
            const enabled = featureFlags[f.key] !== false;
            return (
              <button
                key={f.key}
                type="button"
                data-testid={`admin-overview-flag-${f.key}-btn`}
                onClick={() => onToggleFeatureFlag(f.key, f.label)}
                className={`px-2.5 py-1 rounded-lg text-[11px] font-bold border transition-all cursor-pointer ${
                  enabled
                    ? 'bg-emerald-50 text-emerald-700 border-emerald-200 hover:bg-emerald-100'
                    : 'bg-rose-50 text-rose-700 border-rose-200 hover:bg-rose-100'
                }`}
              >
                {f.label}: {enabled ? 'BẬT' : 'TẮT'}
              </button>
            );
          })}
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <button
            type="button"
            data-testid="admin-overview-clear-cache-btn"
            disabled={savingConfig}
            onClick={onClearSystemCache}
            className="px-3 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-semibold transition-colors cursor-pointer disabled:opacity-60"
          >
            Dọn bộ nhớ đệm
          </button>
          {onOpenSecretCommand && (
            <button
              type="button"
              data-testid="admin-overview-secret-command-btn"
              onClick={onOpenSecretCommand}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold bg-slate-900 hover:bg-slate-800 text-emerald-400 border border-emerald-500/40 cursor-pointer"
            >
              <Terminal className="w-3.5 h-3.5" />
              <span>Điều khiển từ xa (Agent CLI)</span>
            </button>
          )}
        </div>
      </div>
    </div>
  );
};

export default AdminSystemControlsCard;
