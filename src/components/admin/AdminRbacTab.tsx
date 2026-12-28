import React, { useEffect, useMemo, useState } from 'react';
import {
  ArrowLeft,
  GraduationCap,
  Layers,
  Loader2,
  Save,
  Search,
  ShieldCheck,
  UserCheck,
  Users,
} from 'lucide-react';
import apiClient, { API_BASE } from '../../services/apiClient';

export interface AdminRbacTabProps {
  lecCount: number;
  hodCount: number;
  studentCount?: number;
  adminCount: number;
  onBackToUsers?: () => void;
  actorEmail?: string;
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const AdminRbacTab: React.FC<AdminRbacTabProps> = ({
  lecCount,
  hodCount,
  studentCount = 0,
  adminCount,
  onBackToUsers,
  actorEmail,
  onShowToast,
}) => {
  const [catalog, setCatalog] = useState<Array<{ key: string; label: string; category: string }>>([]);
  const [matrix, setMatrix] = useState<Record<string, Record<string, boolean>>>({});
  const [loadingMatrix, setLoadingMatrix] = useState(true);
  const [savingMatrix, setSavingMatrix] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [categoryFilter, setCategoryFilter] = useState<string>('all');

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
      } catch (err) {
        console.warn('[ADMIN RBAC] Không thể tải ma trận quyền:', err);
        if (mounted) {
          onShowToast?.('error', 'Lỗi tải RBAC', 'Không thể kết nối để lấy ma trận phân quyền.');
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
        onShowToast?.('success', 'Đã lưu Ma trận Quyền', 'Cấu hình phân quyền chi tiết đã được đồng bộ vào hệ thống PostgreSQL.');
      } else {
        onShowToast?.('error', 'Lỗi lưu RBAC', 'Không thể cập nhật ma trận phân quyền.');
      }
    } finally {
      setSavingMatrix(false);
    }
  };

  const categories = useMemo(
    () =>
      Array.from(new Set(catalog.map((p) => String(p.category || '').trim()).filter(Boolean))).sort((a, b) =>
        a.localeCompare(b)
      ),
    [catalog]
  );

  const filteredCatalog = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return catalog.filter((perm) => {
      if (categoryFilter !== 'all' && perm.category !== categoryFilter) return false;
      if (!q) return true;
      return (
        perm.label.toLowerCase().includes(q) ||
        perm.key.toLowerCase().includes(q) ||
        perm.category.toLowerCase().includes(q)
      );
    });
  }, [catalog, searchQuery, categoryFilter]);

  const lecEnabled = catalog.filter((p) => Boolean(matrix?.lecturer?.[p.key])).length;
  const hodEnabled = catalog.filter((p) => Boolean(matrix?.head_of_department?.[p.key])).length;

  const roleCards = [
    {
      label: 'Giảng viên',
      count: `${lecCount} người`,
      sub: `${lecEnabled}/${catalog.length} quyền đang bật`,
      dot: 'bg-[#008689]',
      badgeCls: 'bg-teal-50 text-[#008689] border-teal-200',
      Icon: Users,
    },
    {
      label: 'Trưởng bộ môn',
      count: `${hodCount} người`,
      sub: `${hodEnabled}/${catalog.length} quyền đang bật`,
      dot: 'bg-indigo-600',
      badgeCls: 'bg-indigo-50 text-indigo-700 border-indigo-200',
      Icon: UserCheck,
    },
    {
      label: 'Sinh viên',
      count: `${studentCount} người`,
      sub: 'Cổng luyện thi & Q-Group',
      dot: 'bg-sky-500',
      badgeCls: 'bg-sky-50 text-sky-700 border-sky-200',
      Icon: GraduationCap,
    },
    {
      label: 'Quản trị viên',
      count: `${adminCount} người`,
      sub: 'Toàn quyền · Bảo vệ 2FA',
      dot: 'bg-[#da1c2d]',
      badgeCls: 'bg-rose-50 text-[#da1c2d] border-rose-200',
      Icon: ShieldCheck,
    },
  ];

  return (
    <div className="space-y-5">
      <div className="bg-white border border-slate-200 rounded-2xl p-5 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="space-y-1">
          <h3 className="text-base font-bold text-slate-900 flex items-center gap-2">
            <Layers className="w-4 h-4 text-[#008689]" />
            <span>Ma trận phân quyền vai trò (RBAC)</span>
          </h3>
          <p className="text-xs text-slate-500">
            Nguồn sự thật duy nhất để bật/tắt quyền hạn chi tiết giữa Giảng viên, Trưởng bộ môn, Sinh viên và Quản trị viên.
          </p>
        </div>
        {onBackToUsers && (
          <button
            type="button"
            data-testid="admin-rbac-back-users-btn"
            onClick={onBackToUsers}
            className="flex items-center gap-2 px-3.5 py-2 bg-slate-50 hover:bg-slate-100 text-slate-700 font-bold text-xs rounded-xl border border-slate-200 transition-all cursor-pointer self-start sm:self-auto"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            <span>Quay lại danh sách</span>
          </button>
        )}
      </div>

      {/* 1 row of 4 compact Role KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
        {roleCards.map(({ label, count, sub, dot, badgeCls, Icon }) => (
          <div
            key={label}
            className="bg-white border border-slate-200 rounded-2xl p-4 shadow-sm flex items-start justify-between gap-3"
          >
            <div className="min-w-0 space-y-1">
              <div className="flex items-center gap-2">
                <span className={`w-2 h-2 rounded-full shrink-0 ${dot}`} />
                <span className="text-xs font-bold text-slate-800 truncate">{label}</span>
              </div>
              <div className="text-xl font-black text-slate-900 tabular-nums">{count}</div>
              <p className="text-[11px] text-slate-500 truncate">{sub}</p>
            </div>
            <span className={`w-8 h-8 rounded-xl border flex items-center justify-center shrink-0 ${badgeCls}`}>
              <Icon className="w-4 h-4" />
            </span>
          </div>
        ))}
      </div>

      {/* Interactive Granular RBAC Matrix (Single Source of Truth) */}
      <div className="bg-white border border-slate-200 rounded-2xl p-5 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3">
          <div>
            <h4 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <ShieldCheck className="w-4 h-4 text-[#008689]" />
              <span>Cấu hình Chi tiết Quyền theo Vai trò (Live RBAC Matrix)</span>
            </h4>
            <p className="text-xs text-slate-500">
              Bật/tắt từng quyền cụ thể cho Giảng viên và Trưởng bộ môn, lưu trực tiếp vào hệ thống PostgreSQL.
            </p>
          </div>
          <button
            type="button"
            data-testid="admin-rbac-save-matrix-btn"
            onClick={() => void handleSaveMatrix()}
            disabled={savingMatrix || loadingMatrix}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#008689] hover:bg-teal-800 text-white text-xs font-bold shadow-sm cursor-pointer disabled:opacity-50"
          >
            {savingMatrix ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />}
            <span>Lưu Ma trận Quyền</span>
          </button>
        </div>

        {/* Search & Category Filters */}
        <div className="flex flex-col sm:flex-row sm:items-center gap-2.5">
          <div className="relative flex-1 sm:max-w-sm">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="text"
              data-testid="admin-rbac-search-input"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Tìm tên quyền, mã quyền, phân hệ..."
              className="w-full pl-9 pr-3 py-1.5 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-800 placeholder-slate-400 focus:outline-none focus:bg-white focus:border-[#008689]"
            />
          </div>
          <select
            data-testid="admin-rbac-category-select"
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            className="px-3 py-1.5 rounded-xl bg-slate-50 border border-slate-200 text-xs font-semibold text-slate-700 focus:outline-none focus:bg-white focus:border-[#008689] cursor-pointer"
          >
            <option value="all">Tất cả phân hệ ({catalog.length})</option>
            {categories.map((cat) => (
              <option key={cat} value={cat}>
                {cat}
              </option>
            ))}
          </select>
          <span className="text-[11px] text-slate-400 sm:ml-auto">
            Hiển thị <strong className="text-slate-700">{filteredCatalog.length}</strong>/{catalog.length} quyền
          </span>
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
                {filteredCatalog.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="py-8 text-center text-slate-400">
                      Không tìm thấy quyền nào khớp bộ lọc.
                    </td>
                  </tr>
                ) : (
                  filteredCatalog.map((perm) => {
                    const lecOn = Boolean(matrix?.lecturer?.[perm.key]);
                    const hodOn = Boolean(matrix?.head_of_department?.[perm.key]);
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
                  })
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
