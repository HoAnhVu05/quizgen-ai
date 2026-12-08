import React, { useState, useRef } from 'react';
import {
  X,
  Upload,
  FileSpreadsheet,
  Download,
  CheckCircle2,
  AlertCircle,
  Users,
  ShieldCheck,
  Crown,
  KeyRound,
  RefreshCw,
} from 'lucide-react';
import {
  ParsedUserRow,
  downloadUserImportTemplate,
  parseUsersFromExcel,
} from '../../utils/userExcelHelper';
import apiClient from '../../services/apiClient';

export interface AdminImportUsersModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess: () => void;
  actorEmail?: string;
}

export const AdminImportUsersModal: React.FC<AdminImportUsersModalProps> = ({
  isOpen,
  onClose,
  onSuccess,
  actorEmail,
}) => {
  const [file, setFile] = useState<File | null>(null);
  const [parsedRows, setParsedRows] = useState<ParsedUserRow[]>([]);
  const [isParsing, setIsParsing] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [parseError, setParseError] = useState<string | null>(null);
  const [defaultPassword, setDefaultPassword] = useState('Admin@123456');
  const [defaultPlanTier, setDefaultPlanTier] = useState('FREE');
  const [importResult, setImportResult] = useState<{
    importedCount: number;
    skippedCount: number;
    total: number;
    results: any[];
  } | null>(null);

  const fileInputRef = useRef<HTMLInputElement>(null);

  if (!isOpen) return null;

  const validRows = parsedRows.filter((r) => r.isValid);
  const invalidRows = parsedRows.filter((r) => !r.isValid);

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const selected = e.target.files?.[0];
    if (!selected) return;
    setFile(selected);
    setParseError(null);
    setImportResult(null);
    setIsParsing(true);
    try {
      const rows = await parseUsersFromExcel(selected);
      if (rows.length === 0) {
        setParseError('File Excel không có dữ liệu hoặc sheet đầu tiên bị rỗng.');
      }
      setParsedRows(rows);
    } catch (err: any) {
      setParseError(err?.message || 'Không thể đọc file Excel.');
      setParsedRows([]);
    } finally {
      setIsParsing(false);
    }
  };

  const handleReset = () => {
    setFile(null);
    setParsedRows([]);
    setParseError(null);
    setImportResult(null);
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
  };

  const handleSubmit = async () => {
    if (validRows.length === 0) {
      setParseError('Không có dòng dữ liệu hợp lệ nào để nạp.');
      return;
    }

    setParseError(null);
    setIsSubmitting(true);
    try {
      const payload = {
        users: validRows.map((r) => ({
          email: r.email,
          full_name: r.fullName,
          academic_title: r.academicTitle,
          university: r.university,
          department: r.department,
          role: r.role,
          plan_tier: r.planTier || defaultPlanTier,
          password: r.password || defaultPassword,
        })),
        default_password: defaultPassword,
        default_plan_tier: defaultPlanTier,
        actor_email: actorEmail || 'quizgen.ai.team@gmail.com',
      };

      const res = await apiClient.post<any>('/admin/users/import-batch', payload);
      setImportResult(res);
      onSuccess();
    } catch (err: any) {
      setParseError(`Lỗi nạp danh sách: ${err?.detail || err?.message || 'Không thể kết nối máy chủ.'}`);
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs animate-in fade-in duration-150">
      <div className="bg-white rounded-3xl shadow-2xl border border-slate-200 w-full max-w-4xl overflow-hidden flex flex-col max-h-[90vh]">
        {/* Header */}
        <div className="bg-gradient-to-r from-teal-50 via-sky-50 to-emerald-50 px-6 py-5 border-b border-slate-200/80 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-2xl bg-[#008689] text-white flex items-center justify-center shadow-xs">
              <FileSpreadsheet className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-base font-bold text-slate-900">
                Nạp Danh Sách Giảng Viên (Excel / CSV)
              </h3>
              <p className="text-xs text-slate-500">
                Khởi tạo tài khoản hàng loạt cho Khoa / Bộ môn từ file danh sách trường UTH
              </p>
            </div>
          </div>
          <button
            type="button"
            data-testid="admin-import-users-close-btn"
            onClick={onClose}
            className="p-1.5 rounded-xl text-slate-400 hover:text-slate-600 hover:bg-white/80 transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Modal Body */}
        <div className="p-6 space-y-5 overflow-y-auto flex-1 text-xs">
          {/* Result Banner if already imported */}
          {importResult && (
            <div className="p-4 rounded-2xl bg-emerald-50 border border-emerald-200 text-emerald-900 space-y-2">
              <div className="flex items-center gap-2 font-bold text-sm">
                <CheckCircle2 className="w-5 h-5 text-emerald-600" />
                <span>Hoàn Tất Quá Trình Nạp Dữ Liệu!</span>
              </div>
              <p className="text-xs text-emerald-800">
                Đã nạp thành công <strong>{importResult.importedCount}</strong> tài khoản vào CSDL thực tế auth.db.
                {importResult.skippedCount > 0 && (
                  <span> Đã bỏ qua <strong>{importResult.skippedCount}</strong> tài khoản do trùng lặp email.</span>
                )}
              </p>
              <div className="pt-2 flex justify-end gap-2">
                <button
                  type="button"
                  data-testid="admin-import-users-reset-btn"
                  onClick={handleReset}
                  className="px-3.5 py-1.5 rounded-xl bg-white text-emerald-800 border border-emerald-300 font-semibold hover:bg-emerald-100 transition-colors"
                >
                  Nạp thêm file khác
                </button>
                <button
                  type="button"
                  data-testid="admin-import-users-done-close-btn"
                  onClick={onClose}
                  className="px-4 py-1.5 rounded-xl bg-emerald-600 text-white font-bold hover:bg-emerald-700 transition-colors"
                >
                  Đóng
                </button>
              </div>
            </div>
          )}

          {!importResult && (
            <>
              {/* Top Action Bar: Download template & upload input */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {/* Download Template Box */}
                <div className="p-4 rounded-2xl bg-slate-50 border border-slate-200/80 flex flex-col justify-between space-y-3">
                  <div>
                    <span className="font-bold text-slate-800 text-xs block flex items-center gap-1.5">
                      <Download className="w-4 h-4 text-[#008689]" />
                      <span>Bước 1: Tải File Mẫu Chuẩn UTH</span>
                    </span>
                    <p className="text-[11px] text-slate-500 mt-1">
                      File mẫu gồm 7 cột chuẩn: Họ tên, Email, Học vị, Khoa/Bộ môn, Vai trò, Gói cước và Mật khẩu.
                    </p>
                  </div>
                  <button
                    type="button"
                    data-testid="admin-import-users-template-btn"
                    onClick={downloadUserImportTemplate}
                    className="w-full py-2 px-3 rounded-xl bg-white hover:bg-slate-100 text-[#008689] border border-teal-200 font-bold flex items-center justify-center gap-2 transition-all shadow-2xs"
                  >
                    <Download className="w-3.5 h-3.5" />
                    <span>Tải File Mẫu (.xlsx)</span>
                  </button>
                </div>

                {/* Upload Box */}
                <div className="p-4 rounded-2xl bg-teal-50/50 border border-teal-200 flex flex-col justify-between space-y-3">
                  <div>
                    <span className="font-bold text-slate-800 text-xs block flex items-center gap-1.5">
                      <Upload className="w-4 h-4 text-[#008689]" />
                      <span>Bước 2: Chọn File Đã Điền Dữ Liệu</span>
                    </span>
                    <p className="text-[11px] text-slate-500 mt-1">
                      Hỗ trợ định dạng .xlsx, .xls, .csv. Hệ thống sẽ tự động quét lỗi trước khi ghi DB.
                    </p>
                  </div>
                  <label className="w-full py-2 px-3 rounded-xl bg-[#008689] hover:bg-[#007376] text-white font-bold flex items-center justify-center gap-2 transition-all shadow-xs cursor-pointer">
                    <Upload className="w-3.5 h-3.5" />
                    <span>{file ? 'Thay đổi file khác' : 'Chọn File Excel Tải Lên'}</span>
                    <input
                      ref={fileInputRef}
                      data-testid="admin-import-users-file-input"
                      type="file"
                      accept=".xlsx, .xls, .csv"
                      onChange={handleFileChange}
                      className="hidden"
                    />
                  </label>
                </div>
              </div>

              {/* Parsing status / error */}
              {isParsing && (
                <div className="p-4 rounded-xl bg-sky-50 text-sky-800 border border-sky-200 flex items-center gap-2">
                  <RefreshCw className="w-4 h-4 animate-spin text-sky-600" />
                  <span>Đang phân tích cấu trúc file Excel...</span>
                </div>
              )}

              {parseError && (
                <div className="p-3.5 rounded-xl bg-rose-50 text-rose-800 border border-rose-200 flex items-center gap-2">
                  <AlertCircle className="w-4 h-4 text-rose-600 shrink-0" />
                  <span>{parseError}</span>
                </div>
              )}

              {/* Configuration defaults for import */}
              {parsedRows.length > 0 && (
                <div className="p-4 rounded-2xl bg-slate-50 border border-slate-200 grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="font-bold text-slate-700 block mb-1 flex items-center gap-1.5">
                      <KeyRound className="w-3.5 h-3.5 text-slate-500" />
                      <span>Mật khẩu mặc định (nếu trong file để trống):</span>
                    </label>
                    <input
                      type="text"
                      data-testid="admin-import-users-default-password-input"
                      value={defaultPassword}
                      onChange={(e) => setDefaultPassword(e.target.value)}
                      className="w-full bg-white border border-slate-200 rounded-xl px-3 py-1.5 text-xs text-slate-800 font-mono outline-none focus:border-[#008689]"
                    />
                  </div>

                  <div>
                    <label className="font-bold text-slate-700 block mb-1 flex items-center gap-1.5">
                      <Crown className="w-3.5 h-3.5 text-amber-500" />
                      <span>Gói cước mặc định (nếu trong file để trống):</span>
                    </label>
                    <select
                      data-testid="admin-import-users-default-plan-select"
                      value={defaultPlanTier}
                      onChange={(e) => setDefaultPlanTier(e.target.value)}
                      className="w-full bg-white border border-slate-200 rounded-xl px-3 py-1.5 text-xs text-slate-800 font-semibold outline-none focus:border-[#008689]"
                    >
                      <option value="FREE">Gói Trải Nghiệm (FREE)</option>
                      <option value="PRO_MONTH">Gói PRO Giảng Viên (1 Tháng)</option>
                      <option value="PRO_YEAR">Gói PRO Giảng Viên (1 Năm)</option>
                      <option value="ENTERPRISE">Gói Bộ Môn / Viện (ENTERPRISE)</option>
                    </select>
                  </div>
                </div>
              )}

              {/* Preview Table */}
              {parsedRows.length > 0 && (
                <div className="space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-slate-800 text-xs flex items-center gap-2">
                      <Users className="w-4 h-4 text-[#008689]" />
                      <span>Xem Trước Dữ Liệu Chuẩn Bị Nạp:</span>
                    </span>
                    <div className="flex items-center gap-2 text-[11px]">
                      <span className="px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 font-semibold">
                        Tổng: {parsedRows.length} dòng
                      </span>
                      <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 font-semibold">
                        Hợp lệ: {validRows.length}
                      </span>
                      {invalidRows.length > 0 && (
                        <span className="px-2 py-0.5 rounded-full bg-rose-100 text-rose-800 font-semibold">
                          Lỗi: {invalidRows.length}
                        </span>
                      )}
                    </div>
                  </div>

                  <div className="border border-slate-200 rounded-2xl overflow-hidden max-h-60 overflow-y-auto bg-white shadow-2xs">
                    <table className="w-full text-left border-collapse text-[11px]">
                      <thead className="bg-slate-50 text-slate-600 font-bold border-b border-slate-200 sticky top-0 z-10">
                        <tr>
                          <th className="py-2 px-3">#</th>
                          <th className="py-2 px-3">Họ và Tên</th>
                          <th className="py-2 px-3">Email</th>
                          <th className="py-2 px-3">Học Vị</th>
                          <th className="py-2 px-3">Khoa</th>
                          <th className="py-2 px-3">Vai Trò</th>
                          <th className="py-2 px-3">Gói Cước</th>
                          <th className="py-2 px-3">Kiểm Tra</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {parsedRows.map((r, idx) => (
                          <tr
                            key={idx}
                            className={`hover:bg-slate-50/80 ${!r.isValid ? 'bg-rose-50/40 text-rose-900' : ''}`}
                          >
                            <td className="py-2 px-3 text-slate-400 font-mono">{idx + 1}</td>
                            <td className="py-2 px-3 font-semibold text-slate-800">{r.fullName || '—'}</td>
                            <td className="py-2 px-3 font-mono text-slate-600">{r.email || '—'}</td>
                            <td className="py-2 px-3 text-slate-600">{r.academicTitle}</td>
                            <td className="py-2 px-3 text-slate-600 truncate max-w-[120px]">{r.department}</td>
                            <td className="py-2 px-3 font-semibold text-slate-700">
                              {r.role === 'head_of_department' ? 'Trưởng bộ môn' : 'Giảng viên'}
                            </td>
                            <td className="py-2 px-3 font-bold text-[#008689]">
                              {(r.planTier || defaultPlanTier).toUpperCase()}
                            </td>
                            <td className="py-2 px-3">
                              {r.isValid ? (
                                <span className="inline-flex items-center gap-1 text-emerald-600 font-bold">
                                  <CheckCircle2 className="w-3.5 h-3.5" />
                                  <span>Hợp lệ</span>
                                </span>
                              ) : (
                                <span className="inline-flex items-center gap-1 text-rose-600 font-bold" title={r.error}>
                                  <AlertCircle className="w-3.5 h-3.5" />
                                  <span>{r.error}</span>
                                </span>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </>
          )}
        </div>

        {/* Footer Actions */}
        {!importResult && (
          <div className="px-6 py-4 bg-slate-50 border-t border-slate-200 flex items-center justify-between">
            <span className="text-[11px] text-slate-500">
              {validRows.length > 0
                ? `Sẵn sàng nạp ${validRows.length} tài khoản hợp lệ vào CSDL hệ thống.`
                : 'Vui lòng chọn file Excel để bắt đầu phân tích.'}
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                data-testid="admin-import-users-cancel-btn"
                onClick={onClose}
                disabled={isSubmitting}
                className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-600 hover:bg-slate-200 transition-colors"
              >
                Hủy
              </button>
              <button
                type="button"
                data-testid="admin-import-users-submit-btn"
                onClick={handleSubmit}
                disabled={isSubmitting || validRows.length === 0}
                className="px-5 py-2 rounded-xl text-xs font-bold bg-[#008689] hover:bg-[#007376] text-white shadow-md shadow-teal-700/20 transition-all flex items-center gap-2 cursor-pointer disabled:opacity-50"
              >
                <ShieldCheck className="w-4 h-4" />
                <span>{isSubmitting ? 'Đang nạp dữ liệu...' : `Xác Nhận Nạp (${validRows.length}) Tài Khoản`}</span>
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
