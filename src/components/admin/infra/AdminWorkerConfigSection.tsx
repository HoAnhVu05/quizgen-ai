import React from 'react';
import { AlertTriangle, Loader2, Save, ShieldCheck, Sliders } from 'lucide-react';
import { clampInt } from './workerPanelTypes';

export interface AdminWorkerConfigSectionProps {
  workerDispatchEnabled: boolean;
  setWorkerDispatchEnabled: (v: boolean) => void;
  workerLeaseTtl: number;
  setWorkerLeaseTtl: (v: number) => void;
  leaseDraft: string | null;
  setLeaseDraft: (v: string | null) => void;
  workerMaxAttempts: number;
  setWorkerMaxAttempts: (v: number) => void;
  attemptsDraft: string | null;
  setAttemptsDraft: (v: string | null) => void;
  workerAutoRetry: boolean;
  setWorkerAutoRetry: (v: boolean) => void;
  savingWorkerCfg: boolean;
  cfgFeedback: { text: string; isError?: boolean } | null;
  onSaveWorkerConfig: () => void;
}

export const AdminWorkerConfigSection: React.FC<AdminWorkerConfigSectionProps> = ({
  workerDispatchEnabled,
  setWorkerDispatchEnabled,
  workerLeaseTtl,
  setWorkerLeaseTtl,
  leaseDraft,
  setLeaseDraft,
  workerMaxAttempts,
  setWorkerMaxAttempts,
  attemptsDraft,
  setAttemptsDraft,
  workerAutoRetry,
  setWorkerAutoRetry,
  savingWorkerCfg,
  cfgFeedback,
  onSaveWorkerConfig,
}) => (
  <div className="pt-3 border-t border-slate-100 space-y-3">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h4 className="text-xs font-extrabold text-slate-900 flex items-center gap-1.5">
          <Sliders className="w-3.5 h-3.5 text-[#008689]" />
          <span>Cấu hình luồng Worker &amp; xử lý phân tán</span>
        </h4>
        <p className="text-[11px] text-slate-500 mt-0.5">
          Điều phối tác vụ tách ảnh/công thức scan nặng sang cụm Worker GPU/CPU, thời hạn giữ khóa và tự động thử lại.
        </p>
      </div>
      <button
        type="button"
        data-testid="admin-worker-config-save-btn"
        disabled={savingWorkerCfg}
        onClick={onSaveWorkerConfig}
        className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-[#008689] hover:bg-[#006f72] text-white text-xs font-bold shadow-sm cursor-pointer disabled:opacity-60"
      >
        {savingWorkerCfg ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />}
        <span>Lưu cấu hình Worker</span>
      </button>
    </div>

    {cfgFeedback && (
      <div className={`px-3.5 py-2 rounded-xl border text-xs font-semibold flex items-center gap-2 ${cfgFeedback.isError ? 'bg-rose-50 border-rose-200 text-rose-800' : 'bg-teal-50 border-teal-200 text-teal-800'}`}>
        {cfgFeedback.isError ? <AlertTriangle className="w-4 h-4 shrink-0" /> : <ShieldCheck className="w-4 h-4 shrink-0" />}
        <span>{cfgFeedback.text}</span>
      </div>
    )}

    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
      <label className="flex items-start gap-2.5 p-3 rounded-xl bg-slate-50 border border-slate-200 cursor-pointer">
        <input
          type="checkbox"
          data-testid="admin-worker-dispatch-enabled-checkbox"
          checked={workerDispatchEnabled}
          onChange={(e) => setWorkerDispatchEnabled(e.target.checked)}
          className="mt-0.5 w-4 h-4 rounded border-slate-300 text-[#008689] focus:ring-[#008689]"
        />
        <span className="text-xs leading-snug">
          <strong className="block text-slate-800">Tự động tách tác vụ sang Worker GPU/CPU</strong>
          <span className="text-[10px] text-slate-500">Đẩy phần ảnh, bảng biểu và công thức khó vào hàng đợi Worker</span>
        </span>
      </label>

      <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
        <label htmlFor="admin-worker-lease-ttl-input" className="block text-[11px] text-slate-700 font-bold mb-1">
          Thời gian giữ khóa (lease TTL, giây)
        </label>
        <input
          id="admin-worker-lease-ttl-input"
          type="number"
          min={60}
          max={1800}
          data-testid="admin-worker-lease-ttl-input"
          value={leaseDraft ?? String(workerLeaseTtl)}
          onChange={(e) => {
            const v = e.target.value;
            if (v === '' || /^\d+$/.test(v)) setLeaseDraft(v);
          }}
          onBlur={() => {
            setWorkerLeaseTtl(clampInt(leaseDraft ?? workerLeaseTtl, 60, 1800, workerLeaseTtl));
            setLeaseDraft(null);
          }}
          className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-bold text-slate-900"
        />
        <span className="text-[10px] text-slate-500 mt-0.5 block">60 – 1800 giây (mặc định 300s)</span>
      </div>

      <div className="p-3 rounded-xl bg-slate-50 border border-slate-200">
        <label htmlFor="admin-worker-max-attempts-input" className="block text-[11px] text-slate-700 font-bold mb-1">
          Số lần thử lại tối đa khi lỗi
        </label>
        <input
          id="admin-worker-max-attempts-input"
          type="number"
          min={1}
          max={10}
          data-testid="admin-worker-max-attempts-input"
          value={attemptsDraft ?? String(workerMaxAttempts)}
          onChange={(e) => {
            const v = e.target.value;
            if (v === '' || /^\d+$/.test(v)) setAttemptsDraft(v);
          }}
          onBlur={() => {
            setWorkerMaxAttempts(clampInt(attemptsDraft ?? workerMaxAttempts, 1, 10, workerMaxAttempts));
            setAttemptsDraft(null);
          }}
          className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-bold text-slate-900"
        />
        <span className="text-[10px] text-slate-500 mt-0.5 block">1 – 10 lần (mặc định 3 lần)</span>
      </div>

      <label className="flex items-start gap-2.5 p-3 rounded-xl bg-slate-50 border border-slate-200 cursor-pointer">
        <input
          type="checkbox"
          data-testid="admin-worker-auto-retry-checkbox"
          checked={workerAutoRetry}
          onChange={(e) => setWorkerAutoRetry(e.target.checked)}
          className="mt-0.5 w-4 h-4 rounded border-slate-300 text-[#008689] focus:ring-[#008689]"
        />
        <span className="text-xs leading-snug">
          <strong className="block text-slate-800">Tự động trả job về hàng đợi khi rớt kết nối</strong>
          <span className="text-[10px] text-slate-500">Thu hồi job hết hạn lease để máy trạm khác nhận tiếp</span>
        </span>
      </label>
    </div>
  </div>
);

export default AdminWorkerConfigSection;
