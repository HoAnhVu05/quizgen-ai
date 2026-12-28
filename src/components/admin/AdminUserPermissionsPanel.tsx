import React, { useEffect, useState } from 'react';
import { Shield, Save, Loader2, RotateCcw } from 'lucide-react';
import apiClient, { API_BASE } from '../../services/apiClient';

export interface AdminUserPermissionsPanelProps {
  userId: string;
  userEmail: string;
  actorEmail?: string;
  onSaved?: (msg: string) => void;
}

export const AdminUserPermissionsPanel: React.FC<AdminUserPermissionsPanelProps> = ({
  userId,
  userEmail,
  actorEmail,
  onSaved,
}) => {
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [catalog, setCatalog] = useState<Array<{ key: string; label: string; category: string }>>([]);
  const [rolePerms, setRolePerms] = useState<Record<string, boolean>>({});
  const [customPerms, setCustomPerms] = useState<Record<string, boolean | null>>({});
  const [quotaExams, setQuotaExams] = useState<string>('');
  const [quotaStorage, setQuotaStorage] = useState<string>('');

  useEffect(() => {
    let mounted = true;
    const load = async () => {
      setLoading(true);
      try {
        const res = await apiClient.fetch(`${API_BASE}/admin/users/${encodeURIComponent(userId)}/permissions`);
        if (res.ok && mounted) {
          const data = await res.json();
          setCatalog(data.catalog || []);
          setRolePerms(data.rolePermissions || {});
          setCustomPerms(data.customPermissions || {});
          setQuotaExams(data.customQuotaExams != null ? String(data.customQuotaExams) : '');
          setQuotaStorage(data.customQuotaStorageMb != null ? String(data.customQuotaStorageMb) : '');
        }
      } finally {
        if (mounted) setLoading(false);
      }
    };
    void load();
    return () => {
      mounted = false;
    };
  }, [userId]);

  const handleCyclePermission = (key: string) => {
    setCustomPerms((prev) => {
      const curr = prev[key];
      const base = !!rolePerms[key];
      // Cycle: default(undefined/null) -> !base -> base -> default
      if (curr === undefined || curr === null) {
        return { ...prev, [key]: !base };
      }
      if (curr !== base) {
        return { ...prev, [key]: base };
      }
      const next = { ...prev };
      delete next[key];
      return next;
    });
  };

  const handleSave = async () => {
    setSaving(true);
    try {
      const res = await apiClient.fetch(`${API_BASE}/admin/users/${encodeURIComponent(userId)}/permissions`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          custom_permissions: customPerms,
          custom_quota_exams: quotaExams.trim() ? parseInt(quotaExams, 10) : null,
          custom_quota_storage_mb: quotaStorage.trim() ? parseInt(quotaStorage, 10) : null,
          actor_email: actorEmail || 'quizgen.ai.team@gmail.com',
        }),
      });
      if (res.ok) {
        onSaved?.(`Đã cập nhật quyền & hạn mức riêng cho ${userEmail}`);
      }
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <div className="py-12 flex items-center justify-center text-slate-500 gap-2 text-xs">
        <Loader2 className="w-4 h-4 animate-spin text-[#008689]" />
        <span>Đang tải ma trận quyền riêng từ hệ thống PostgreSQL...</span>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="p-4 rounded-xl bg-teal-50/60 border border-teal-200 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h4 className="text-xs font-bold text-slate-900 flex items-center gap-1.5">
            <Shield className="w-4 h-4 text-[#008689]" />
            <span>Tùy biến Quyền chi tiết &amp; Hạn mức Riêng ({userEmail})</span>
          </h4>
          <p className="text-[11px] text-slate-600 mt-0.5">
            Ghi đè quyền mặc định của vai trò để cấp đặc quyền hoặc khóa riêng từng tính năng cho tài khoản này.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            data-testid="admin-user-perm-reset-btn"
            onClick={() => setCustomPerms({})}
            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-white hover:bg-slate-50 border border-slate-200 text-xs font-semibold text-slate-700 cursor-pointer"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            <span>Mặc định theo Role</span>
          </button>
          <button
            type="button"
            data-testid="admin-user-perm-save-btn"
            onClick={handleSave}
            disabled={saving}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-[#008689] hover:bg-teal-800 text-white text-xs font-bold shadow-sm cursor-pointer disabled:opacity-50"
          >
            {saving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />}
            <span>Lưu quyền riêng</span>
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 p-3.5 rounded-xl bg-slate-50 border border-slate-200">
        <div>
          <label className="text-[11px] font-bold text-slate-700 block mb-1">Hạn mức Đề thi / tháng riêng (-1 = Không giới hạn)</label>
          <input
            type="number"
            data-testid="admin-user-perm-quota-exams-input"
            value={quotaExams}
            onChange={(e) => setQuotaExams(e.target.value)}
            placeholder="Để trống nếu dùng theo gói"
            className="w-full px-3 py-1.5 text-xs bg-white border border-slate-200 rounded-lg"
          />
        </div>
        <div>
          <label className="text-[11px] font-bold text-slate-700 block mb-1">Dung lượng Lưu trữ riêng (MB)</label>
          <input
            type="number"
            data-testid="admin-user-perm-quota-storage-input"
            value={quotaStorage}
            onChange={(e) => setQuotaStorage(e.target.value)}
            placeholder="Ví dụ: 2048"
            className="w-full px-3 py-1.5 text-xs bg-white border border-slate-200 rounded-lg"
          />
        </div>
      </div>

      <div className="border border-slate-200 rounded-xl divide-y divide-slate-100 overflow-hidden">
        {catalog.map((perm) => {
          const override = customPerms[perm.key];
          const base = !!rolePerms[perm.key];
          const effective = override !== undefined && override !== null ? override : base;
          const isOverridden = override !== undefined && override !== null;
          return (
            <div key={perm.key} className="px-4 py-2.5 flex items-center justify-between gap-3 hover:bg-slate-50">
              <div>
                <p className="text-xs font-semibold text-slate-800">{perm.label}</p>
                <span className="text-[10px] text-slate-400">
                  {perm.category} • Mặc định vai trò: {base ? 'Cho phép' : 'Không'}
                </span>
              </div>
              <button
                type="button"
                data-testid={`admin-user-perm-toggle-${perm.key}-btn`}
                onClick={() => handleCyclePermission(perm.key)}
                className={`px-3 py-1 rounded-lg text-[11px] font-bold border transition-all cursor-pointer ${
                  effective
                    ? isOverridden
                      ? 'bg-emerald-600 text-white border-emerald-700'
                      : 'bg-emerald-50 text-emerald-700 border-emerald-200'
                    : isOverridden
                    ? 'bg-rose-600 text-white border-rose-700'
                    : 'bg-slate-100 text-slate-600 border-slate-200'
                }`}
              >
                {effective ? (isOverridden ? 'Đặc quyền BẬT' : 'Theo Role: BẬT') : isOverridden ? 'Khóa RIÊNG' : 'Theo Role: TẮT'}
              </button>
            </div>
          );
        })}
      </div>
    </div>
  );
};
