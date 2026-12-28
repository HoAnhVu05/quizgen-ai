import React from 'react';
import { Plus, X } from 'lucide-react';
import { CreatePlanDraft } from './useAdminPaymentsPlans';

interface AdminPaymentsCreatePlanModalProps {
  isOpen: boolean;
  isCreatingPlan: boolean;
  newPlanDraft: CreatePlanDraft;
  setNewPlanDraft: React.Dispatch<React.SetStateAction<CreatePlanDraft>>;
  onClose: () => void;
  onSubmit: (e: React.FormEvent) => void;
}

export const AdminPaymentsCreatePlanModal: React.FC<AdminPaymentsCreatePlanModalProps> = ({
  isOpen,
  isCreatingPlan,
  newPlanDraft,
  setNewPlanDraft,
  onClose,
  onSubmit,
}) => {
  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-3 sm:p-4">
      <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl max-w-lg w-full max-h-[90vh] flex flex-col overflow-hidden animate-in fade-in zoom-in-95 duration-150">
        <div className="shrink-0 px-5 sm:px-6 py-3.5 bg-gradient-to-r from-slate-900 to-slate-800 text-white flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <Plus className="w-5 h-5 text-teal-400" />
            <div>
              <h3 className="font-bold text-sm">Thêm Gói Cước Mới</h3>
              <p className="text-[11px] text-slate-300">Tạo gói mới đồng bộ trực tiếp vào hệ thống PostgreSQL</p>
            </div>
          </div>
          <button
            type="button"
            data-testid="admin-plan-create-close-btn"
            onClick={onClose}
            disabled={isCreatingPlan}
            className="p-1.5 rounded-lg hover:bg-white/10 text-slate-300 hover:text-white transition-colors cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <form onSubmit={(e) => void onSubmit(e)} className="flex-1 min-h-0 flex flex-col text-xs">
          <div className="flex-1 overflow-y-auto px-5 sm:px-6 py-4 space-y-3.5">
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block font-bold text-slate-700 mb-1">Mã gói (Code) (*)</label>
                <input
                  type="text"
                  data-testid="admin-plan-create-code-input"
                  value={newPlanDraft.code}
                  onChange={(e) => setNewPlanDraft({ ...newPlanDraft, code: e.target.value.toUpperCase() })}
                  placeholder="VD: PRO_SEMESTER"
                  className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-mono font-bold text-slate-900"
                  required
                />
              </div>
              <div>
                <label className="block font-bold text-slate-700 mb-1">Tên hiển thị (*)</label>
                <input
                  type="text"
                  data-testid="admin-plan-create-name-input"
                  value={newPlanDraft.name}
                  onChange={(e) => setNewPlanDraft({ ...newPlanDraft, name: e.target.value })}
                  placeholder="VD: Gói PRO Học Kỳ"
                  className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-bold text-slate-900"
                  required
                />
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block font-bold text-slate-700 mb-1">Đơn giá (VNĐ)</label>
                <input
                  type="number"
                  data-testid="admin-plan-create-price-input"
                  min="0"
                  step="1000"
                  value={newPlanDraft.price_vnd}
                  onChange={(e) => setNewPlanDraft({ ...newPlanDraft, price_vnd: parseInt(e.target.value) || 0 })}
                  className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-black text-amber-600"
                />
              </div>
              <div>
                <label className="block font-bold text-slate-700 mb-1">Chu kỳ (ngày, 0 = vĩnh viễn)</label>
                <input
                  type="number"
                  data-testid="admin-plan-create-duration-input"
                  min="0"
                  value={newPlanDraft.duration_days}
                  onChange={(e) => setNewPlanDraft({ ...newPlanDraft, duration_days: parseInt(e.target.value) || 0 })}
                  className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-semibold text-slate-800"
                />
              </div>
            </div>

            <div className="grid grid-cols-3 gap-2.5">
              <div>
                <label className="block font-bold text-slate-700 mb-1">Max giáo trình</label>
                <input
                  type="number"
                  data-testid="admin-plan-create-max-docs-input"
                  min="1"
                  value={newPlanDraft.max_documents}
                  onChange={(e) => setNewPlanDraft({ ...newPlanDraft, max_documents: parseInt(e.target.value) || 1 })}
                  className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-semibold"
                />
              </div>
              <div>
                <label className="block font-bold text-slate-700 mb-1">Câu hỏi/tháng</label>
                <input
                  type="number"
                  data-testid="admin-plan-create-max-questions-input"
                  min="1"
                  value={newPlanDraft.max_questions_month}
                  onChange={(e) => setNewPlanDraft({ ...newPlanDraft, max_questions_month: parseInt(e.target.value) || 1 })}
                  className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-semibold"
                />
              </div>
              <div>
                <label className="block font-bold text-slate-700 mb-1">Đề thi/tháng</label>
                <input
                  type="number"
                  data-testid="admin-plan-create-max-exams-input"
                  min="1"
                  value={newPlanDraft.max_exams_month}
                  onChange={(e) => setNewPlanDraft({ ...newPlanDraft, max_exams_month: parseInt(e.target.value) || 1 })}
                  className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-semibold"
                />
              </div>
            </div>

            <div className="space-y-1">
              <div className="grid grid-cols-3 gap-3">
                <div>
                  <label htmlFor="admin-plan-create-max-upload-mb-input" className="block font-bold text-slate-700 mb-1">Tối đa MB/tệp</label>
                  <input
                    id="admin-plan-create-max-upload-mb-input"
                    type="number"
                    data-testid="admin-plan-create-max-upload-mb-input"
                    min="1"
                    max="100"
                    value={newPlanDraft.max_upload_mb}
                    onChange={(e) => {
                      const raw = e.target.value;
                      if (raw === '' || /^\d+$/.test(raw)) {
                        setNewPlanDraft({
                          ...newPlanDraft,
                          max_upload_mb: raw === '' ? '' : parseInt(raw, 10),
                        });
                      }
                    }}
                    onBlur={() =>
                      setNewPlanDraft((prev) => ({
                        ...prev,
                        max_upload_mb: Math.min(100, Math.max(1, Number(prev.max_upload_mb) || 50)),
                      }))
                    }
                    className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-semibold"
                  />
                </div>
                <div>
                  <label htmlFor="admin-plan-create-burst-2m-input" className="block font-bold text-slate-700 mb-1">Tối đa / 2 phút</label>
                  <input
                    id="admin-plan-create-burst-2m-input"
                    type="number"
                    data-testid="admin-plan-create-burst-2m-input"
                    min="1"
                    max="50"
                    value={newPlanDraft.upload_burst_2m}
                    onChange={(e) => {
                      const raw = e.target.value;
                      if (raw === '' || /^\d+$/.test(raw)) {
                        setNewPlanDraft({
                          ...newPlanDraft,
                          upload_burst_2m: raw === '' ? '' : parseInt(raw, 10),
                        });
                      }
                    }}
                    onBlur={() =>
                      setNewPlanDraft((prev) => ({
                        ...prev,
                        upload_burst_2m: Math.min(50, Math.max(1, Number(prev.upload_burst_2m) || 5)),
                      }))
                    }
                    className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-semibold"
                  />
                </div>
                <div>
                  <label htmlFor="admin-plan-create-hourly-input" className="block font-bold text-slate-700 mb-1">Tối đa / 1 giờ</label>
                  <input
                    id="admin-plan-create-hourly-input"
                    type="number"
                    data-testid="admin-plan-create-hourly-input"
                    min="1"
                    max="500"
                    value={newPlanDraft.upload_hourly}
                    onChange={(e) => {
                      const raw = e.target.value;
                      if (raw === '' || /^\d+$/.test(raw)) {
                        setNewPlanDraft({
                          ...newPlanDraft,
                          upload_hourly: raw === '' ? '' : parseInt(raw, 10),
                        });
                      }
                    }}
                    onBlur={() =>
                      setNewPlanDraft((prev) => ({
                        ...prev,
                        upload_hourly: Math.min(500, Math.max(1, Number(prev.upload_hourly) || 25)),
                      }))
                    }
                    className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-semibold"
                  />
                </div>
              </div>
              <p className="text-[10.5px] text-amber-700 font-medium">
                Tối đa an toàn cho server 2GB RAM: 100 MB/tệp; khuyến nghị Enterprise 80 MB (Burst ≤ 50/2p, ≤ 500/1h).
              </p>
            </div>

            <div>
              <div className="flex items-center justify-between mb-1">
                <label className="block font-bold text-slate-700">Hạn mức Token AI / chu kỳ</label>
                <span className="text-[11px] font-bold text-[#008689] tabular-nums">
                  {Number(newPlanDraft.token_limit || 0) >= 999_999_999
                    ? 'Vô hạn tokens'
                    : `${Number(newPlanDraft.token_limit || 0).toLocaleString('vi-VN')} tokens`}
                </span>
              </div>
              <input
                type="number"
                min="0"
                step="50000"
                data-testid="admin-plan-create-token-limit-input"
                value={newPlanDraft.token_limit}
                onChange={(e) => setNewPlanDraft({ ...newPlanDraft, token_limit: Math.max(0, parseInt(e.target.value, 10) || 0) })}
                className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-bold text-[#008689]"
              />
              <div className="flex flex-wrap gap-1.5 mt-1.5">
                {[200_000, 500_000, 1_000_000, 2_000_000, 5_000_000, 15_000_000, 999_999_999].map((val) => (
                  <button
                    key={val}
                    type="button"
                    data-testid={`admin-plan-create-token-preset-${val}-btn`}
                    onClick={() => setNewPlanDraft({ ...newPlanDraft, token_limit: val })}
                    className={`px-2 py-0.5 rounded-lg text-[10px] font-bold border transition-colors cursor-pointer ${
                      newPlanDraft.token_limit === val
                        ? 'bg-[#008689] text-white border-[#008689]'
                        : 'bg-slate-50 text-slate-600 border-slate-200 hover:bg-teal-50'
                    }`}
                  >
                    {val >= 999_999_999 ? 'Vô hạn' : val >= 1_000_000 ? `${val / 1_000_000}M` : `${val / 1000}K`}
                  </button>
                ))}
              </div>
            </div>

            <div>
              <label className="block font-bold text-slate-700 mb-1">Quyền lợi nổi bật (mỗi dòng 1 mục)</label>
              <textarea
                data-testid="admin-plan-create-features-textarea"
                rows={3}
                value={newPlanDraft.featuresText}
                onChange={(e) => setNewPlanDraft({ ...newPlanDraft, featuresText: e.target.value })}
                className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none resize-none leading-relaxed"
              />
            </div>

            <div className="flex items-center gap-5 pt-1">
              <label className="inline-flex items-center gap-2 cursor-pointer font-semibold text-slate-700">
                <input
                  type="checkbox"
                  data-testid="admin-plan-create-popular-checkbox"
                  checked={newPlanDraft.is_popular}
                  onChange={(e) => setNewPlanDraft({ ...newPlanDraft, is_popular: e.target.checked })}
                  className="rounded border-slate-300 text-[#008689] focus:ring-[#008689]"
                />
                <span>Gắn nhãn Phổ biến</span>
              </label>
              <label className="inline-flex items-center gap-2 cursor-pointer font-semibold text-slate-700">
                <input
                  type="checkbox"
                  data-testid="admin-plan-create-active-checkbox"
                  checked={newPlanDraft.is_active}
                  onChange={(e) => setNewPlanDraft({ ...newPlanDraft, is_active: e.target.checked })}
                  className="rounded border-slate-300 text-[#008689] focus:ring-[#008689]"
                />
                <span>Mở bán ngay</span>
              </label>
            </div>
          </div>

          <div className="shrink-0 px-5 sm:px-6 py-3.5 bg-slate-50/80 border-t border-slate-100 flex items-center justify-end gap-2">
            <button
              type="button"
              data-testid="admin-plan-create-cancel-btn"
              onClick={onClose}
              disabled={isCreatingPlan}
              className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 bg-white border border-slate-200 hover:bg-slate-100 cursor-pointer"
            >
              Hủy
            </button>
            <button
              type="submit"
              data-testid="admin-plan-create-submit-btn"
              disabled={isCreatingPlan}
              className="px-5 py-2 rounded-xl text-xs font-bold bg-[#008689] hover:bg-[#007073] text-white shadow-sm transition-all disabled:opacity-50 cursor-pointer"
            >
              {isCreatingPlan ? 'Đang tạo...' : 'Tạo gói cước'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
