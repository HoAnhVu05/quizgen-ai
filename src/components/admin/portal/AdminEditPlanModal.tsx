import React from 'react';
import { CreditCard, X, Trash2, Plus, RefreshCw, Check } from 'lucide-react';
import { PlanItem } from '../adminTypes';

interface AdminEditPlanModalProps {
  editingPlan: PlanItem | null;
  setEditingPlan: (plan: PlanItem | null) => void;
  newFeatureText: string;
  setNewFeatureText: (val: string) => void;
  isSavingPlan: boolean;
  onSubmit: (e: React.FormEvent) => void;
}

export const AdminEditPlanModal: React.FC<AdminEditPlanModalProps> = ({
  editingPlan,
  setEditingPlan,
  newFeatureText,
  setNewFeatureText,
  isSavingPlan,
  onSubmit,
}) => {
  if (!editingPlan) return null;

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-3 sm:p-4">
      <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl max-w-lg w-full max-h-[90vh] flex flex-col overflow-hidden animate-in fade-in zoom-in-95 duration-150">
        {/* Modal Header (Fixed Top) */}
        <div className="shrink-0 px-5 sm:px-6 py-3.5 bg-gradient-to-r from-slate-900 to-slate-800 text-white flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <CreditCard className="w-5 h-5 text-amber-400" />
            <div>
              <h3 className="font-bold text-sm">Chỉnh Sửa Gói Cước &amp; Đơn Giá</h3>
              <p className="text-[11px] text-slate-300 font-mono">Mã gói: {editingPlan.code}</p>
            </div>
          </div>
          <button
            type="button"
            data-testid="admin-plan-edit-close-btn"
            onClick={() => setEditingPlan(null)}
            className="p-1.5 rounded-lg hover:bg-white/10 text-slate-300 hover:text-white transition-colors cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Form with Scrollable Body + Pinned Footer */}
        <form onSubmit={onSubmit} className="flex-1 min-h-0 flex flex-col text-xs">
          <div className="flex-1 overflow-y-auto px-5 sm:px-6 py-4 space-y-4">
            <div>
              <label className="block font-bold text-slate-700 mb-1">Tên hiển thị gói cước (*)</label>
              <input
                type="text"
                data-testid="admin-plan-edit-name-input"
                value={editingPlan.name}
                onChange={(e) => setEditingPlan({ ...editingPlan, name: e.target.value })}
                className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-bold text-slate-900"
                required
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block font-bold text-slate-700 mb-1">Đơn giá niêm yết (VNĐ) (*)</label>
                <input
                  type="number"
                  data-testid="admin-plan-edit-price-input"
                  min="0"
                  step="500"
                  value={editingPlan.price_vnd}
                  onChange={(e) => setEditingPlan({ ...editingPlan, price_vnd: parseInt(e.target.value) || 0 })}
                  className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-black text-amber-600 text-sm"
                  required
                />
                <span className="text-[10px] text-slate-500 font-semibold mt-1 block">
                  {editingPlan.price_vnd.toLocaleString('vi-VN')} VNĐ
                </span>
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1">Thời hạn sử dụng (Ngày) (*)</label>
                <input
                  type="number"
                  data-testid="admin-plan-edit-duration-input"
                  min="0"
                  value={editingPlan.duration_days}
                  onChange={(e) => setEditingPlan({ ...editingPlan, duration_days: parseInt(e.target.value) || 0 })}
                  className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-semibold text-slate-900"
                  required
                />
                <span className="text-[10px] text-slate-500 mt-1 block">
                  {editingPlan.duration_days === 0 ? 'Vĩnh viễn (Trải nghiệm)' : `${editingPlan.duration_days} ngày kể từ khi thanh toán`}
                </span>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block font-bold text-slate-700 mb-1">Giới hạn giáo trình tối đa</label>
                <input
                  type="number"
                  data-testid="admin-plan-edit-max-docs-input"
                  min="1"
                  value={editingPlan.max_documents}
                  onChange={(e) => setEditingPlan({ ...editingPlan, max_documents: parseInt(e.target.value) || 3 })}
                  className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-semibold text-slate-900"
                />
                <span className="text-[10px] text-slate-400 mt-0.5 block">
                  {editingPlan.max_documents >= 999999 ? 'Không giới hạn' : `${editingPlan.max_documents} file giáo trình`}
                </span>
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1">Số câu hỏi AI / tháng</label>
                <input
                  type="number"
                  data-testid="admin-plan-edit-max-questions-input"
                  min="10"
                  value={editingPlan.max_questions_month}
                  onChange={(e) => setEditingPlan({ ...editingPlan, max_questions_month: parseInt(e.target.value) || 50 })}
                  className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-semibold text-slate-900"
                />
              </div>
            </div>

            <div className="space-y-1">
              <div className="grid grid-cols-3 gap-3">
                <div>
                  <label htmlFor="admin-plan-edit-max-upload-mb-input" className="block font-bold text-slate-700 mb-1">Tối đa MB / tệp</label>
                  <input
                    id="admin-plan-edit-max-upload-mb-input"
                    type="number"
                    data-testid="admin-plan-edit-max-upload-mb-input"
                    min="1"
                    max="100"
                    value={editingPlan.max_upload_mb ?? (editingPlan.code === 'FREE' ? 15 : editingPlan.code === 'ENTERPRISE' ? 80 : 50)}
                    onChange={(e) =>
                      setEditingPlan({
                        ...editingPlan,
                        max_upload_mb: Math.min(100, Math.max(1, parseInt(e.target.value, 10) || 1)),
                      })
                    }
                    className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-semibold text-slate-900"
                  />
                </div>
                <div>
                  <label htmlFor="admin-plan-edit-burst-2m-input" className="block font-bold text-slate-700 mb-1">Tối đa / 2 phút</label>
                  <input
                    id="admin-plan-edit-burst-2m-input"
                    type="number"
                    data-testid="admin-plan-edit-burst-2m-input"
                    min="1"
                    max="50"
                    value={editingPlan.upload_burst_2m ?? (editingPlan.code === 'FREE' ? 3 : editingPlan.code === 'ENTERPRISE' ? 15 : 5)}
                    onChange={(e) =>
                      setEditingPlan({
                        ...editingPlan,
                        upload_burst_2m: Math.min(50, Math.max(1, parseInt(e.target.value, 10) || 1)),
                      })
                    }
                    className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-semibold text-slate-900"
                  />
                </div>
                <div>
                  <label htmlFor="admin-plan-edit-hourly-input" className="block font-bold text-slate-700 mb-1">Tối đa / 1 giờ</label>
                  <input
                    id="admin-plan-edit-hourly-input"
                    type="number"
                    data-testid="admin-plan-edit-hourly-input"
                    min="1"
                    max="500"
                    value={editingPlan.upload_hourly ?? (editingPlan.code === 'FREE' ? 10 : editingPlan.code === 'ENTERPRISE' ? 100 : 25)}
                    onChange={(e) =>
                      setEditingPlan({
                        ...editingPlan,
                        upload_hourly: Math.min(500, Math.max(1, parseInt(e.target.value, 10) || 1)),
                      })
                    }
                    className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-semibold text-slate-900"
                  />
                </div>
              </div>
              <p className="text-[10.5px] text-amber-700 font-medium">
                Tối đa an toàn cho server 2GB RAM: 100 MB/tệp; khuyến nghị Enterprise 80 MB (Burst ≤ 50/2p, ≤ 500/1h).
              </p>
            </div>

            <div>
              <div className="flex items-center justify-between mb-1">
                <label className="block font-bold text-slate-700">Hạn mức Token AI / chu kỳ (liên kết Hệ thống Token)</label>
                <span className="text-[11px] font-bold text-[#008689] tabular-nums">
                  {Number(editingPlan.token_limit ?? 200000) >= 999_999_999
                    ? 'Vô hạn tokens'
                    : `${Number(editingPlan.token_limit ?? 200000).toLocaleString('vi-VN')} tokens`}
                </span>
              </div>
              <input
                type="number"
                min="0"
                step="50000"
                data-testid="admin-plan-edit-token-limit-input"
                value={editingPlan.token_limit ?? 200000}
                onChange={(e) => setEditingPlan({ ...editingPlan, token_limit: Math.max(0, parseInt(e.target.value, 10) || 0) })}
                className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none font-bold text-[#008689]"
              />
              <div className="flex flex-wrap gap-1.5 mt-1.5">
                {[200_000, 500_000, 1_000_000, 2_000_000, 3_000_000, 15_000_000, 999_999_999].map((val) => (
                  <button
                    key={val}
                    type="button"
                    data-testid={`admin-plan-edit-token-preset-${val}-btn`}
                    onClick={() => setEditingPlan({ ...editingPlan, token_limit: val })}
                    className={`px-2 py-0.5 rounded-lg text-[10px] font-bold border transition-colors cursor-pointer ${
                      (editingPlan.token_limit ?? 200000) === val
                        ? 'bg-[#008689] text-white border-[#008689]'
                        : 'bg-slate-50 text-slate-600 border-slate-200 hover:bg-teal-50'
                    }`}
                  >
                    {val >= 999_999_999 ? 'Vô hạn' : val >= 1_000_000 ? `${val / 1_000_000}M` : `${val / 1000}K`}
                  </button>
                ))}
              </div>
            </div>

            {/* Toggles */}
            <div className="p-3.5 bg-slate-50 rounded-xl border border-slate-200 space-y-2.5">
              <label className="flex items-center gap-2.5 cursor-pointer">
                <input
                  type="checkbox"
                  data-testid="admin-plan-edit-active-checkbox"
                  checked={editingPlan.is_active}
                  onChange={(e) => setEditingPlan({ ...editingPlan, is_active: e.target.checked })}
                  className="rounded text-[#008689] focus:ring-[#008689] w-4 h-4"
                />
                <div>
                  <span className="font-bold text-slate-800 block">Đang mở bán trên hệ thống (Active)</span>
                  <span className="text-[10px] text-slate-500">Giảng viên có thể nhìn thấy và chọn mua gói này</span>
                </div>
              </label>

              <label className="flex items-center gap-2.5 cursor-pointer">
                <input
                  type="checkbox"
                  data-testid="admin-plan-edit-popular-checkbox"
                  checked={editingPlan.is_popular}
                  onChange={(e) => setEditingPlan({ ...editingPlan, is_popular: e.target.checked })}
                  className="rounded text-amber-600 focus:ring-amber-500 w-4 h-4"
                />
                <div>
                  <span className="font-bold text-slate-800 block">Gắn huy hiệu "Khuyên Dùng / Phổ Biến Nhất"</span>
                  <span className="text-[10px] text-slate-500">Hiển thị viền vàng và nhãn nổi bật trong bảng giá</span>
                </div>
              </label>
            </div>

            {/* Features Editor */}
            <div className="space-y-2 pt-1 border-t border-slate-100">
              <div className="flex items-center justify-between">
                <label className="block font-bold text-slate-700">
                  Danh sách ưu đãi &amp; đặc quyền gói cước ({editingPlan.features?.length || 0})
                </label>
                <span className="text-[10px] text-slate-400">Hiển thị trực tiếp trên thẻ bảng giá</span>
              </div>

              <div className="space-y-1.5 max-h-40 overflow-y-auto pr-1">
                {(editingPlan.features || []).map((feat, idx) => (
                  <div key={idx} className="flex items-center justify-between gap-2 p-2 bg-slate-50 border border-slate-200/80 rounded-xl text-xs">
                    <div className="flex items-center gap-2 flex-1 min-w-0">
                      <span className="w-5 h-5 rounded-md bg-teal-100 text-[#008689] flex items-center justify-center font-bold text-[10px] shrink-0">
                        {idx + 1}
                      </span>
                      <input
                        type="text"
                        data-testid={`admin-plan-edit-feature-${idx}-input`}
                        value={feat}
                        onChange={(e) => {
                          const updated = [...(editingPlan.features || [])];
                          updated[idx] = e.target.value;
                          setEditingPlan({ ...editingPlan, features: updated });
                        }}
                        className="bg-transparent text-slate-800 text-xs font-medium outline-none w-full focus:bg-white focus:px-1.5 py-0.5 rounded border-b border-transparent focus:border-[#008689]"
                      />
                    </div>
                    <button
                      type="button"
                      data-testid={`admin-plan-edit-feature-delete-${idx}-btn`}
                      onClick={() => {
                        const updated = (editingPlan.features || []).filter((_, i) => i !== idx);
                        setEditingPlan({ ...editingPlan, features: updated });
                      }}
                      className="p-1 hover:bg-rose-100 text-slate-400 hover:text-rose-600 rounded-lg transition-colors cursor-pointer shrink-0"
                      title="Xóa ưu đãi này"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))}
              </div>

              <div className="flex items-center gap-2 pt-1">
                <input
                  type="text"
                  data-testid="admin-plan-edit-feature-new-input"
                  value={newFeatureText}
                  onChange={(e) => setNewFeatureText(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault();
                      if (newFeatureText.trim()) {
                        setEditingPlan({ ...editingPlan, features: [...(editingPlan.features || []), newFeatureText.trim()] });
                        setNewFeatureText('');
                      }
                    }
                  }}
                  placeholder="Thêm ưu đãi mới (nhập rồi nhấn Enter hoặc bấm nút)..."
                  className="flex-1 px-3 py-1.5 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] outline-none text-xs text-slate-800"
                />
                <button
                  type="button"
                  data-testid="admin-plan-edit-feature-add-btn"
                  onClick={() => {
                    if (newFeatureText.trim()) {
                      setEditingPlan({ ...editingPlan, features: [...(editingPlan.features || []), newFeatureText.trim()] });
                      setNewFeatureText('');
                    }
                  }}
                  className="px-3 py-1.5 rounded-xl bg-teal-50 hover:bg-teal-100 text-[#008689] font-bold text-xs border border-teal-200 transition-colors flex items-center gap-1 cursor-pointer shrink-0"
                >
                  <Plus className="w-3.5 h-3.5" />
                  <span>Thêm ưu đãi</span>
                </button>
              </div>
            </div>
          </div>

          <div className="shrink-0 flex items-center justify-end gap-2 px-5 sm:px-6 py-3.5 bg-slate-50/80 border-t border-slate-100">
            <button
              type="button"
              data-testid="admin-plan-edit-cancel-btn"
              onClick={() => setEditingPlan(null)}
              className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 bg-white border border-slate-200 hover:bg-slate-100 transition-colors cursor-pointer"
            >
              Hủy bỏ
            </button>
            <button
              type="submit"
              data-testid="admin-plan-edit-submit-btn"
              disabled={isSavingPlan}
              className="px-5 py-2 rounded-xl text-xs font-bold text-white bg-[#008689] hover:bg-[#006f72] flex items-center gap-1.5 shadow-sm transition-colors disabled:opacity-50 cursor-pointer"
            >
              {isSavingPlan ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Check className="w-3.5 h-3.5" />}
              <span>Lưu thay đổi &amp; Cập nhật CSDL</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
