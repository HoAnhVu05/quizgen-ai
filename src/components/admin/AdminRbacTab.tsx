import React, { useEffect, useState } from 'react';
import { Check, Layers, X, ArrowLeft, ShieldCheck, Save, Loader2 } from 'lucide-react';
import apiClient, { API_BASE } from '../../services/apiClient';

export interface AdminRbacTabProps {
  lecCount: number;
  hodCount: number;
  adminCount: number;
  onBackToUsers?: () => void;
  actorEmail?: string;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const AdminRbacTab: React.FC<AdminRbacTabProps> = ({
  lecCount,
  hodCount,
  adminCount,
  onBackToUsers,
  actorEmail,
  onShowToast,
}) => {
  const [catalog, setCatalog] = useState<Array<{ key: string; label: string; category: string }>>([]);
  const [matrix, setMatrix] = useState<Record<string, Record<string, boolean>>>({});
  const [loadingMatrix, setLoadingMatrix] = useState(true);
  const [savingMatrix, setSavingMatrix] = useState(false);

  useEffect(() => {
    let mounted = true;
    const loadMatrix = async () => {
      setLoadingMatrix(true);
      try {
        const res = await apiClient.fetch(`${API_BASE}/admin/rbac/matrix`);
        if (res.ok && mounted) {
          const data = await res.json();
          setCatalog(data.catalog || []);
          setMatrix(data.matrix || {});
        }
      } finally {
        if (mounted) setLoadingMatrix(false);
      }
    };
    void loadMatrix();
    return () => {
      mounted = false;
    };
  }, []);

  const toggleRolePerm = (role: 'lecturer' | 'head_of_department', key: string) => {
    setMatrix((prev) => ({
      ...prev,
      [role]: {
        ...(prev[role] || {}),
        [key]: !prev?.[role]?.[key],
      },
    }));
  };

  const handleSaveMatrix = async () => {
    setSavingMatrix(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/rbac/matrix`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          matrix,
          actor_email: actorEmail || 'quizgen.ai.team@gmail.com',
        }),
      });
      if (res.ok) {
        onShowToast?.('success', 'Đã lưu Ma trận Quyền', 'Cấu hình phân quyền chi tiết đã được đồng bộ vào admin.db.');
      } else {
        onShowToast?.('error', 'Lỗi lưu RBAC', 'Không thể cập nhật ma trận phân quyền.');
      }
    } finally {
      setSavingMatrix(false);
    }
  };

  return (
        <div className="space-y-5">
          <div className="bg-white border border-slate-200 rounded-2xl p-6 shadow-xs flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div className="space-y-1">
              <h3 className="text-base font-bold text-slate-900 flex items-center gap-2">
                <Layers className="w-4 h-4 text-[#008689]" />
                <span>Ma trận phân quyền vai trò (RBAC)</span>
              </h3>
              <p className="text-xs text-slate-500">
                Quyền hạn chi tiết giữa Quản trị viên, Trưởng bộ môn và Giảng viên trong hệ thống.
              </p>
            </div>
            {onBackToUsers && (
              <button
                type="button"
                onClick={onBackToUsers}
                className="flex items-center gap-2 px-3.5 py-2 bg-slate-50 hover:bg-slate-100 text-slate-700 font-bold text-xs rounded-xl border border-slate-200 transition-all cursor-pointer self-start sm:self-auto"
              >
                <ArrowLeft className="w-3.5 h-3.5" />
                <span>Quay lại danh sách</span>
              </button>
            )}
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {/* Lecturer Card */}
            <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-3.5 shadow-xs">
              <div className="flex items-center justify-between border-b border-slate-100 pb-2.5">
                <div className="flex items-center gap-2">
                  <span className="w-2.5 h-2.5 rounded-full bg-[#008689]" />
                  <h4 className="font-bold text-sm text-slate-900">Giảng Viên (Lecturer)</h4>
                </div>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-teal-50 text-[#008689] font-bold border border-teal-200">
                  {lecCount} Người
                </span>
              </div>
              <ul className="space-y-2 text-xs text-slate-600">
                <li className="flex items-start gap-2">
                  <Check className="w-3.5 h-3.5 text-emerald-600 shrink-0 mt-0.5" />
                  <span>Nạp giáo trình, tài liệu môn học PDF/DOCX (tối đa 25MB)</span>
                </li>
                <li className="flex items-start gap-2">
                  <Check className="w-3.5 h-3.5 text-emerald-600 shrink-0 mt-0.5" />
                  <span>Sinh câu hỏi tự động qua AI theo 4 mức độ tư duy Bloom</span>
                </li>
                <li className="flex items-start gap-2">
                  <Check className="w-3.5 h-3.5 text-emerald-600 shrink-0 mt-0.5" />
                  <span>Biên tập, chỉnh sửa câu hỏi trong Không gian Làm việc</span>
                </li>
                <li className="flex items-start gap-2">
                  <Check className="w-3.5 h-3.5 text-emerald-600 shrink-0 mt-0.5" />
                  <span>Trộn 4 mã đề hoán vị và xuất file DOCX / PDF OMR</span>
                </li>
                <li className="flex items-start gap-2 text-slate-400">
                  <X className="w-3.5 h-3.5 text-slate-400 shrink-0 mt-0.5" />
                  <span>Không được duyệt đề thi chính thức toàn bộ môn</span>
                </li>
                <li className="flex items-start gap-2 text-slate-400">
                  <X className="w-3.5 h-3.5 text-slate-400 shrink-0 mt-0.5" />
                  <span>Không được truy cập Trung tâm Quản trị Admin</span>
                </li>
              </ul>
            </div>

            {/* HOD Card */}
            <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-3.5 shadow-xs">
              <div className="flex items-center justify-between border-b border-slate-100 pb-2.5">
                <div className="flex items-center gap-2">
                  <span className="w-2.5 h-2.5 rounded-full bg-indigo-600" />
                  <h4 className="font-bold text-sm text-slate-900">Trưởng Bộ Môn (HOD)</h4>
                </div>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-indigo-50 text-indigo-700 font-bold border border-indigo-200">
                  {hodCount} Người
                </span>
              </div>
              <ul className="space-y-2 text-xs text-slate-600">
                <li className="flex items-start gap-2">
                  <Check className="w-3.5 h-3.5 text-emerald-600 shrink-0 mt-0.5" />
                  <span>Bao gồm toàn bộ quyền hạn của Giảng viên</span>
                </li>
                <li className="flex items-start gap-2">
                  <Check className="w-3.5 h-3.5 text-emerald-600 shrink-0 mt-0.5" />
                  <span>Kiểm tra tuân thủ ma trận chuẩn đầu ra Bloom bộ môn</span>
                </li>
                <li className="flex items-start gap-2">
                  <Check className="w-3.5 h-3.5 text-emerald-600 shrink-0 mt-0.5" />
                  <span>Phê duyệt đề thi chính thức chuyển sang Phòng Khảo thí</span>
                </li>
                <li className="flex items-start gap-2">
                  <Check className="w-3.5 h-3.5 text-emerald-600 shrink-0 mt-0.5" />
                  <span>Xem ngân hàng câu hỏi dùng chung của Bộ môn</span>
                </li>
                <li className="flex items-start gap-2 text-slate-400">
                  <X className="w-3.5 h-3.5 text-slate-400 shrink-0 mt-0.5" />
                  <span>Không có quyền khóa/xóa tài khoản giảng viên</span>
                </li>
                <li className="flex items-start gap-2 text-slate-400">
                  <X className="w-3.5 h-3.5 text-slate-400 shrink-0 mt-0.5" />
                  <span>Không được can thiệp cấu hình bảo mật hạ tầng</span>
                </li>
              </ul>
            </div>

            {/* Admin Card */}
            <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-3.5 shadow-xs">
              <div className="flex items-center justify-between border-b border-slate-100 pb-2.5">
                <div className="flex items-center gap-2">
                  <span className="w-2.5 h-2.5 rounded-full bg-[#da1c2d]" />
                  <h4 className="font-bold text-sm text-slate-900">Quản Trị Viên (Admin)</h4>
                </div>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-rose-50 text-[#da1c2d] font-bold border border-rose-200">
                  {adminCount} Người
                </span>
              </div>
              <ul className="space-y-2 text-xs text-slate-600">
                <li className="flex items-start gap-2">
                  <Check className="w-3.5 h-3.5 text-emerald-600 shrink-0 mt-0.5" />
                  <span>Toàn quyền quản trị tài khoản, tạo mới, đặt lại mật khẩu</span>
                </li>
                <li className="flex items-start gap-2">
                  <Check className="w-3.5 h-3.5 text-emerald-600 shrink-0 mt-0.5" />
                  <span>Phân quyền vai trò RBAC cho toàn bộ tài khoản</span>
                </li>
                <li className="flex items-start gap-2">
                  <Check className="w-3.5 h-3.5 text-emerald-600 shrink-0 mt-0.5" />
                  <span>Khóa tài khoản (Tạm khóa có hẹn giờ / Khóa vĩnh viễn) tức thì</span>
                </li>
                <li className="flex items-start gap-2">
                  <Check className="w-3.5 h-3.5 text-emerald-600 shrink-0 mt-0.5" />
                  <span>Mở khóa tài khoản bất cứ lúc nào</span>
                </li>
                <li className="flex items-start gap-2">
                  <Check className="w-3.5 h-3.5 text-emerald-600 shrink-0 mt-0.5" />
                  <span>Giám sát thời gian thực 7 Microservices (Ports 8000–8006)</span>
                </li>
                <li className="flex items-start gap-2">
                  <Check className="w-3.5 h-3.5 text-emerald-600 shrink-0 mt-0.5" />
                  <span>Bảo vệ 2 lớp với Mã PIN 2FA 6 chữ số cấp hệ thống</span>
                </li>
              </ul>
            </div>
          </div>

          {/* Interactive Granular RBAC Matrix */}
          <div className="bg-white border border-slate-200 rounded-2xl p-6 shadow-xs space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3">
              <div>
                <h4 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                  <ShieldCheck className="w-4 h-4 text-[#008689]" />
                  <span>Cấu hình Chi tiết Quyền theo Vai trò (Live RBAC Matrix)</span>
                </h4>
                <p className="text-xs text-slate-500">
                  Bật/tắt từng quyền cụ thể cho Giảng viên và Trưởng bộ môn, lưu trực tiếp vào hệ thống.
                </p>
              </div>
              <button
                type="button"
                data-testid="admin-rbac-save-matrix-btn"
                onClick={handleSaveMatrix}
                disabled={savingMatrix || loadingMatrix}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#008689] hover:bg-teal-800 text-white text-xs font-bold shadow-xs cursor-pointer disabled:opacity-50"
              >
                {savingMatrix ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />}
                <span>Lưu Ma trận Quyền</span>
              </button>
            </div>

            {loadingMatrix ? (
              <div className="py-8 flex items-center justify-center gap-2 text-xs text-slate-500">
                <Loader2 className="w-4 h-4 animate-spin text-[#008689]" />
                <span>Đang tải ma trận phân quyền...</span>
              </div>
            ) : (
              <div className="overflow-x-auto border border-slate-200 rounded-xl">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 text-[11px] font-bold text-slate-600 uppercase border-b border-slate-200">
                    <tr>
                      <th className="py-2.5 px-4">Quyền hạn chức năng</th>
                      <th className="py-2.5 px-4">Phân hệ</th>
                      <th className="py-2.5 px-4 text-center">Giảng viên</th>
                      <th className="py-2.5 px-4 text-center">Trưởng bộ môn</th>
                      <th className="py-2.5 px-4 text-center">Admin</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {catalog.map((perm) => {
                      const lecOn = !!matrix?.lecturer?.[perm.key];
                      const hodOn = !!matrix?.head_of_department?.[perm.key];
                      return (
                        <tr key={perm.key} className="hover:bg-slate-50">
                          <td className="py-2.5 px-4 font-semibold text-slate-800">{perm.label}</td>
                          <td className="py-2.5 px-4">
                            <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-600 text-[10px] font-bold">
                              {perm.category}
                            </span>
                          </td>
                          <td className="py-2.5 px-4 text-center">
                            <button
                              type="button"
                              data-testid={`admin-rbac-lec-${perm.key}-btn`}
                              onClick={() => toggleRolePerm('lecturer', perm.key)}
                              className={`px-3 py-1 rounded-lg text-[11px] font-bold border cursor-pointer transition-all ${
                                lecOn
                                  ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                                  : 'bg-slate-100 text-slate-500 border-slate-200'
                              }`}
                            >
                              {lecOn ? 'Cho phép' : 'Tắt'}
                            </button>
                          </td>
                          <td className="py-2.5 px-4 text-center">
                            <button
                              type="button"
                              data-testid={`admin-rbac-hod-${perm.key}-btn`}
                              onClick={() => toggleRolePerm('head_of_department', perm.key)}
                              className={`px-3 py-1 rounded-lg text-[11px] font-bold border cursor-pointer transition-all ${
                                hodOn
                                  ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                                  : 'bg-slate-100 text-slate-500 border-slate-200'
                              }`}
                            >
                              {hodOn ? 'Cho phép' : 'Tắt'}
                            </button>
                          </td>
                          <td className="py-2.5 px-4 text-center">
                            <span className="px-2.5 py-1 rounded-lg bg-rose-50 text-[#da1c2d] border border-rose-200 text-[11px] font-bold">
                              Toàn quyền
                            </span>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>

  );
};
