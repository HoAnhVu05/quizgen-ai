import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  CheckCircle2,
  Download,
  Globe,
  Loader2,
  Plus,
  Save,
  Trash2,
  XCircle,
} from 'lucide-react';
import apiClient, { resolveApiUrl } from '../../services/apiClient';

interface MoodleInstitutionEntry {
  id: string;
  domain: string;
  name: string;
  moodleUrl: string;
  service: string;
  enabled: boolean;
  updatedAt?: string;
}

interface TestResult {
  reachable: boolean;
  statusCode: number | null;
  latencyMs: number;
  message: string;
}

interface AdminMoodleInstitutionsPanelProps {
  onShowToast?: (type: 'success' | 'error' | 'warning' | 'info', title: string, message: string) => void;
}

export const AdminMoodleInstitutionsPanel: React.FC<AdminMoodleInstitutionsPanelProps> = ({
  onShowToast,
}) => {
  const [items, setItems] = useState<MoodleInstitutionEntry[]>([]);
  const [source, setSource] = useState<'database' | 'env_seed'>('database');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [testingId, setTestingId] = useState<string | null>(null);
  const [testResults, setTestResults] = useState<Record<string, TestResult>>({});

  const [newDomain, setNewDomain] = useState('');
  const [newName, setNewName] = useState('');
  const [newUrl, setNewUrl] = useState('');
  const [newService, setNewService] = useState('quizgen_bridge');

  const loadInstitutions = useCallback(async () => {
    setLoading(true);
    try {
      const data = await apiClient.get<{ institutions?: MoodleInstitutionEntry[]; source?: 'database' | 'env_seed' }>(
        '/admin/moodle-institutions'
      );
      setItems(Array.isArray(data?.institutions) ? data.institutions : []);
      if (data?.source) setSource(data.source);
    } catch (err: any) {
      onShowToast?.('error', 'Lỗi tải danh sách trường Moodle', err?.message || 'Không thể tải cấu hình.');
    } finally {
      setLoading(false);
    }
  }, [onShowToast]);

  useEffect(() => {
    void loadInstitutions();
  }, [loadInstitutions]);

  const handleAdd = () => {
    const cleanDomain = newDomain.trim().toLowerCase().replace(/^@/, '').replace(/\.$/, '');
    const cleanUrl = newUrl.trim().replace(/\/+$/, '');
    const cleanName = newName.trim() || cleanDomain;
    if (!cleanDomain || !cleanUrl) {
      onShowToast?.('warning', 'Thiếu thông tin', 'Vui lòng nhập đầy đủ Tên miền email và Địa chỉ Moodle URL.');
      return;
    }
    if (items.some((it) => it.domain.toLowerCase() === cleanDomain)) {
      onShowToast?.('warning', 'Tên miền đã tồn tại', `Tên miền "${cleanDomain}" đã có trong danh sách.`);
      return;
    }
    setItems((prev) => [
      ...prev,
      {
        id: `mdl-${cleanDomain.replace(/[^a-z0-9-]/g, '-')}`,
        domain: cleanDomain,
        name: cleanName,
        moodleUrl: cleanUrl,
        service: newService.trim() || 'quizgen_bridge',
        enabled: true,
      },
    ]);
    setNewDomain('');
    setNewName('');
    setNewUrl('');
  };

  const handleSave = async () => {
    setSaving(true);
    try {
      const resp = await apiClient.fetch(resolveApiUrl('/api/v1/admin/moodle-institutions'), {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ institutions: items }),
      });
      if (!resp.ok) {
        const errBody = await resp.json().catch(() => ({}));
        throw new Error(String(errBody?.detail || `HTTP ${resp.status}`));
      }
      const res = (await resp.json()) as { institutions?: MoodleInstitutionEntry[] };
      setItems(Array.isArray(res?.institutions) ? res.institutions : items);
      setSource('database');
      onShowToast?.('success', 'Đã lưu cấu hình Moodle', 'Danh sách trường liên kết đã đồng bộ vào cơ sở dữ liệu.');
    } catch (err: any) {
      onShowToast?.('error', 'Lưu thất bại', err?.message || 'Không thể lưu cấu hình trường Moodle.');
    } finally {
      setSaving(false);
    }
  };

  const handleTest = async (entry: MoodleInstitutionEntry) => {
    setTestingId(entry.id);
    try {
      const res = await apiClient.post<TestResult>('/admin/moodle-institutions/test', {
        moodleUrl: entry.moodleUrl,
      });
      setTestResults((prev) => ({ ...prev, [entry.id]: res }));
      onShowToast?.(
        res.reachable ? 'success' : 'warning',
        res.reachable ? `Kết nối ${entry.name} OK` : `Không kết nối được ${entry.name}`,
        res.message
      );
    } catch (err: any) {
      setTestResults((prev) => ({
        ...prev,
        [entry.id]: { reachable: false, statusCode: null, latencyMs: 0, message: err?.message || 'Lỗi kiểm tra.' },
      }));
      onShowToast?.('error', 'Lỗi kiểm tra kết nối', err?.message || 'Không thể kiểm tra URL Moodle.');
    } finally {
      setTestingId(null);
    }
  };

  const handleDownloadPlugin = async () => {
    setDownloading(true);
    try {
      const url = resolveApiUrl('/api/v1/admin/moodle-plugin/download');
      const res = await apiClient.fetch(url);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const blob = await res.blob();
      const blobUrl = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = blobUrl;
      a.download = 'local_quizgen_bridge.zip';
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      setTimeout(() => URL.revokeObjectURL(blobUrl), 30_000);
      onShowToast?.('success', 'Đã tải plugin Moodle', 'Tệp local_quizgen_bridge.zip đã sẵn sàng để IT trường cài đặt.');
    } catch (err: any) {
      onShowToast?.('error', 'Tải plugin thất bại', err?.message || 'Không thể nén tải local_quizgen_bridge.zip.');
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div className="bg-white border border-slate-200 rounded-2xl p-5 shadow-sm space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
            <Globe className="w-4 h-4 text-[#008689]" />
            <span>Trường liên kết Moodle / Courses (Multi-Institution)</span>
            <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-slate-100 text-slate-600 border border-slate-200">
              {source === 'database' ? 'DB' : 'Seed .env'}
            </span>
          </h3>
          <p className="text-xs text-slate-500">
            Giảng viên dùng email thuộc tên miền đã bật sẽ tự nhận diện cổng Courses/Moodle khi đăng nhập &amp; xuất đề thi.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            data-testid="admin-moodle-download-plugin-btn"
            onClick={() => void handleDownloadPlugin()}
            disabled={downloading}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-50 hover:bg-slate-100 border border-slate-200 text-xs font-bold text-slate-700 cursor-pointer disabled:opacity-50"
          >
            {downloading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Download className="w-3.5 h-3.5 text-[#008689]" />}
            <span>Tải plugin local_quizgen_bridge.zip</span>
          </button>
          <button
            type="button"
            data-testid="admin-moodle-save-btn"
            onClick={() => void handleSave()}
            disabled={saving}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-[#008689] hover:bg-[#006f72] text-white text-xs font-bold cursor-pointer disabled:opacity-50"
          >
            {saving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />}
            <span>Lưu cấu hình</span>
          </button>
        </div>
      </div>

      {loading ? (
        <div className="py-6 flex items-center justify-center gap-2 text-xs text-slate-500">
          <Loader2 className="w-4 h-4 animate-spin text-[#008689]" />
          <span>Đang tải danh sách trường liên kết...</span>
        </div>
      ) : items.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-200 bg-slate-50/70 p-4 text-center text-xs text-slate-500">
          Chưa có trường Moodle nào được cấu hình. Thêm mới ở biểu mẫu bên dưới rồi nhấn <strong>Lưu cấu hình</strong>.
        </div>
      ) : (
        <div className="space-y-2">
          {items.map((entry) => {
            const tr = testResults[entry.id];
            return (
              <div
                key={entry.id}
                className="flex flex-col lg:flex-row lg:items-center justify-between gap-2.5 p-3 rounded-xl border border-slate-200/90 bg-slate-50/50"
              >
                <div className="min-w-0 flex-1 space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="px-2 py-0.5 rounded-md text-[11px] font-mono font-bold bg-white border border-slate-200 text-[#142B45]">
                      @{entry.domain}
                    </span>
                    <span className="text-xs font-bold text-slate-900">{entry.name}</span>
                    <span className="text-[10.5px] font-mono text-slate-400">service: {entry.service}</span>
                  </div>
                  <p className="text-[11px] font-mono text-slate-600 break-all">{entry.moodleUrl}</p>
                  {tr && (
                    <p className={`text-[11px] flex items-center gap-1 ${tr.reachable ? 'text-emerald-700' : 'text-rose-600'}`}>
                      {tr.reachable ? <CheckCircle2 className="w-3.5 h-3.5 shrink-0" /> : <XCircle className="w-3.5 h-3.5 shrink-0" />}
                      <span>{tr.message}</span>
                    </p>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-1.5 shrink-0">
                  <button
                    type="button"
                    data-testid={`admin-moodle-toggle-btn-${entry.id}`}
                    onClick={() =>
                      setItems((prev) => prev.map((it) => (it.id === entry.id ? { ...it, enabled: !it.enabled } : it)))
                    }
                    className={`px-2.5 py-1 rounded-lg text-[11px] font-bold border cursor-pointer ${
                      entry.enabled
                        ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                        : 'bg-slate-100 text-slate-500 border-slate-200'
                    }`}
                  >
                    {entry.enabled ? 'Đang bật' : 'Đã tắt'}
                  </button>
                  <button
                    type="button"
                    data-testid={`admin-moodle-test-btn-${entry.id}`}
                    disabled={testingId === entry.id}
                    onClick={() => void handleTest(entry)}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-bold bg-white hover:bg-slate-100 border border-slate-200 text-slate-700 cursor-pointer disabled:opacity-50"
                  >
                    {testingId === entry.id ? <Loader2 className="w-3 h-3 animate-spin" /> : <Activity className="w-3 h-3 text-[#008689]" />}
                    <span>Test</span>
                  </button>
                  <button
                    type="button"
                    data-testid={`admin-moodle-delete-btn-${entry.id}`}
                    onClick={() => setItems((prev) => prev.filter((it) => it.id !== entry.id))}
                    className="inline-flex items-center gap-1 px-2 py-1 rounded-lg text-[11px] font-bold text-rose-600 hover:bg-rose-50 cursor-pointer"
                    title="Xóa trường này"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Add Form */}
      <div className="grid grid-cols-1 md:grid-cols-12 gap-2 pt-2 border-t border-slate-100">
        <input
          type="text"
          data-testid="admin-moodle-domain-input"
          value={newDomain}
          onChange={(e) => setNewDomain(e.target.value)}
          placeholder="Domain (VD: ut.edu.vn)"
          className="md:col-span-2 px-3 py-2 text-xs border border-slate-200 rounded-xl focus:outline-none focus:border-[#008689]"
        />
        <input
          type="text"
          data-testid="admin-moodle-name-input"
          value={newName}
          onChange={(e) => setNewName(e.target.value)}
          placeholder="Tên trường (VD: UTH Courses)"
          className="md:col-span-3 px-3 py-2 text-xs border border-slate-200 rounded-xl focus:outline-none focus:border-[#008689]"
        />
        <input
          type="url"
          data-testid="admin-moodle-url-input"
          value={newUrl}
          onChange={(e) => setNewUrl(e.target.value)}
          placeholder="https://courses.truong.edu.vn"
          className="md:col-span-4 px-3 py-2 text-xs border border-slate-200 rounded-xl focus:outline-none focus:border-[#008689]"
        />
        <input
          type="text"
          data-testid="admin-moodle-service-input"
          value={newService}
          onChange={(e) => setNewService(e.target.value)}
          placeholder="quizgen_bridge"
          className="md:col-span-2 px-3 py-2 text-xs font-mono border border-slate-200 rounded-xl focus:outline-none focus:border-[#008689]"
        />
        <button
          type="button"
          data-testid="admin-moodle-add-btn"
          onClick={handleAdd}
          className="md:col-span-1 inline-flex items-center justify-center gap-1 px-3 py-2 rounded-xl bg-slate-800 hover:bg-slate-900 text-white text-xs font-bold cursor-pointer"
        >
          <Plus className="w-3.5 h-3.5" />
          <span>Thêm</span>
        </button>
      </div>

      {/* 3-step install guide */}
      <div className="rounded-xl bg-slate-50 border border-slate-200/80 px-3.5 py-2.5 text-[11px] text-slate-600 space-y-1">
        <p className="font-bold text-slate-800">Hướng dẫn cài đặt nhanh cho IT trường (3 bước):</p>
        <ol className="list-decimal list-inside space-y-0.5 leading-relaxed">
          <li>Tải <span className="font-mono font-semibold">local_quizgen_bridge.zip</span> ở trên, vào Moodle Admin → <em>Site administration → Plugins → Install plugins</em> và tải tệp lên.</li>
          <li>Bật Web services (<em>REST protocol</em>) và xác nhận external service <span className="font-mono font-semibold">quizgen_bridge</span> đã kích hoạt.</li>
          <li>Thêm tên miền email &amp; URL Moodle vào danh sách trên, bấm <strong>Test</strong> rồi <strong>Lưu cấu hình</strong>.</li>
        </ol>
      </div>
    </div>
  );
};

export default AdminMoodleInstitutionsPanel;
