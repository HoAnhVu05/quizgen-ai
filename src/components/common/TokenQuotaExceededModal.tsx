import React from 'react';
import { AlertTriangle, Crown, Sparkles, X, Zap } from 'lucide-react';

export interface TokenQuotaExceededInfo {
  code?: string;
  message?: string;
  tip?: string;
  planCode?: string;
  planName?: string;
  effectiveUsed?: number;
  effectiveLimit?: number;
  remainingTokens?: number;
}

interface TokenQuotaExceededModalProps {
  info: TokenQuotaExceededInfo | null;
  onClose: () => void;
  onUpgrade: () => void;
}

export const TokenQuotaExceededModal: React.FC<TokenQuotaExceededModalProps> = ({
  info,
  onClose,
  onUpgrade,
}) => {
  if (!info) return null;

  const used = Number(info.effectiveUsed || 0);
  const limit = Number(info.effectiveLimit || 0);
  const planName = info.planName || info.planCode || 'Gói hiện tại';
  const pct = limit > 0 ? Math.min(100, Math.round((used / limit) * 100)) : 100;

  return (
    <div
      data-testid="token-quota-exceeded-modal"
      className="fixed inset-0 z-[110] bg-slate-900/55 backdrop-blur-xs flex items-center justify-center p-4 animate-fade-in"
    >
      <div className="w-full max-w-md bg-white rounded-2xl shadow-2xl border border-slate-200 overflow-hidden">
        {/* Header */}
        <div className="bg-gradient-to-r from-rose-600 via-rose-500 to-amber-500 px-5 py-4 text-white flex items-start justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-white/15 border border-white/25 flex items-center justify-center shrink-0">
              <AlertTriangle className="w-5 h-5 text-white" />
            </div>
            <div>
              <h3 className="text-sm font-extrabold tracking-tight">
                Đã Hết Hạn Mức Token AI
              </h3>
              <p className="text-[11px] text-white/90 mt-0.5">
                Tài khoản đã chạm ngưỡng sử dụng của <strong>{planName}</strong>
              </p>
            </div>
          </div>
          <button
            type="button"
            data-testid="token-quota-close-btn"
            onClick={onClose}
            className="p-1.5 rounded-lg hover:bg-white/15 text-white/85 hover:text-white transition-colors cursor-pointer"
            title="Đóng thông báo"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Body */}
        <div className="p-5 space-y-4 text-xs text-slate-700">
          {/* Usage Meter */}
          <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200/80 space-y-2">
            <div className="flex items-center justify-between text-[11px] font-bold">
              <span className="text-slate-600">Mức tiêu thụ chu kỳ</span>
              <span className="text-rose-600 tabular-nums">
                {used.toLocaleString('vi-VN')} / {limit.toLocaleString('vi-VN')} tokens ({pct}%)
              </span>
            </div>
            <div className="w-full h-2 rounded-full bg-slate-200 overflow-hidden">
              <div
                className="h-full rounded-full bg-gradient-to-r from-amber-500 to-rose-600"
                style={{ width: `${pct}%` }}
              />
            </div>
            <p className="text-[11px] text-slate-500 leading-relaxed">
              Tất cả tính năng AI (Sinh đề tự động, Tái tạo câu hỏi, Trợ lý Quanta Copilot) đã tạm dừng ngay để bảo vệ tài khoản.
            </p>
          </div>

          {/* Mẹo Nâng Cấp Gói */}
          <div className="p-3.5 rounded-xl bg-gradient-to-br from-amber-50 via-white to-teal-50 border border-amber-200/80 space-y-2">
            <div className="flex items-center gap-1.5 text-amber-800 font-extrabold text-xs">
              <Sparkles className="w-4 h-4 text-amber-500 shrink-0" />
              <span>Mẹo mở khóa AI ngay lập tức</span>
            </div>
            <p className="text-[11px] text-slate-700 leading-relaxed">
              {info.tip ||
                'Nâng cấp lên Gói PRO Giảng Viên hoặc Khoa & Bộ Môn để nâng hạn mức lên tới 2.000.000 – 15.000.000 Token AI, sinh đề không gián đoạn và dùng đầy đủ Quanta Copilot.'}
            </p>
            <div className="flex items-center gap-2 text-[11px] text-teal-800 bg-teal-50/80 border border-teal-200/70 rounded-lg px-2.5 py-2">
              <Zap className="w-3.5 h-3.5 text-[#008689] shrink-0" />
              <span>
                Hoặc liên hệ <strong>Quản trị viên</strong> cấp thêm Token thưởng / đặt lại chu kỳ — hệ thống mở lại ngay tức thì.
              </span>
            </div>
          </div>

          {/* Actions */}
          <div className="flex items-center justify-end gap-2 pt-1">
            <button
              type="button"
              data-testid="token-quota-dismiss-btn"
              onClick={onClose}
              className="px-3.5 py-2 rounded-xl border border-slate-200 text-slate-600 hover:bg-slate-50 text-xs font-bold transition-colors cursor-pointer"
            >
              Để sau
            </button>
            <button
              type="button"
              data-testid="token-quota-upgrade-btn"
              onClick={() => {
                onClose();
                onUpgrade();
              }}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-gradient-to-r from-[#008689] to-teal-600 hover:from-[#007073] hover:to-teal-700 text-white text-xs font-extrabold shadow-sm transition-all cursor-pointer"
            >
              <Crown className="w-3.5 h-3.5 text-amber-300" />
              <span>Nâng cấp gói ngay</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
