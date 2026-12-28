import React from 'react';
import { AlertCircle, ArrowRight, CheckCircle2, GraduationCap } from 'lucide-react';
import { UserProfile } from '../../types';

export interface LoginGoogleOnboardingModalProps {
  show: boolean;
  pendingGoogleUser: UserProfile | null;
  googleNeedsRoleSelection: boolean;
  googleRoleDraft: 'student' | 'lecturer';
  setGoogleRoleDraft: (v: 'student' | 'lecturer') => void;
  googleStudentCodeDraft: string;
  setGoogleStudentCodeDraft: (v: string) => void;
  googleUniversityDraft: string;
  setGoogleUniversityDraft: (v: string) => void;
  googleProofFileName: string;
  setGoogleProofFileName: (v: string) => void;
  setGoogleProofFileData: (v: string) => void;
  googleProofNote: string;
  setGoogleProofNote: (v: string) => void;
  googleOnboardingSubmitting: boolean;
  googleProofInputRef: React.RefObject<HTMLInputElement>;
  googleFullNameDraft: string;
  setGoogleFullNameDraft: (v: string) => void;
  googleAcademicTitleDraft: string;
  setGoogleAcademicTitleDraft: (v: string) => void;
  googleDepartmentDraft: string;
  setGoogleDepartmentDraft: (v: string) => void;
  googleOnboardingError: string;
  setGoogleOnboardingError: (v: string) => void;
  onConfirm: (skipTitle?: boolean) => void;
}

const TITLE_OPTIONS = [
  { value: '', label: 'Không chọn' },
  { value: 'CN.', label: 'CN.' },
  { value: 'KS.', label: 'KS.' },
  { value: 'ThS.', label: 'ThS.' },
  { value: 'TS.', label: 'TS.' },
  { value: 'PGS. TS.', label: 'PGS. TS.' },
  { value: 'GS. TS.', label: 'GS. TS.' },
];

export const LoginGoogleOnboardingModal: React.FC<LoginGoogleOnboardingModalProps> = ({
  show,
  pendingGoogleUser,
  googleNeedsRoleSelection,
  googleRoleDraft,
  setGoogleRoleDraft,
  googleStudentCodeDraft,
  setGoogleStudentCodeDraft,
  googleUniversityDraft,
  setGoogleUniversityDraft,
  googleProofFileName,
  setGoogleProofFileName,
  setGoogleProofFileData,
  googleProofNote,
  setGoogleProofNote,
  googleOnboardingSubmitting,
  googleProofInputRef,
  googleFullNameDraft,
  setGoogleFullNameDraft,
  googleAcademicTitleDraft,
  setGoogleAcademicTitleDraft,
  googleDepartmentDraft,
  setGoogleDepartmentDraft,
  googleOnboardingError,
  setGoogleOnboardingError,
  onConfirm,
}) => {
  if (!show || !pendingGoogleUser) return null;
  const needsRole = googleNeedsRoleSelection || pendingGoogleUser.status === 'pending_role_selection';

  return (
    <div className="fixed inset-0 z-[115] flex items-center justify-center p-3 sm:p-4 bg-slate-900/60 backdrop-blur-sm animate-slideUp">
      <div className="relative w-full max-w-lg max-h-[92vh] flex flex-col overflow-hidden rounded-2xl border-2 border-[#008689] bg-white shadow-2xl">
        <div className="flex items-center gap-3 px-5 py-3.5 border-b border-slate-100 shrink-0 bg-white">
          {pendingGoogleUser.avatarUrl ? (
            <img
              src={pendingGoogleUser.avatarUrl}
              alt={pendingGoogleUser.fullName}
              referrerPolicy="no-referrer"
              className="w-10 h-10 rounded-xl object-cover border border-slate-200 shrink-0"
            />
          ) : (
            <div className="w-10 h-10 rounded-xl bg-[#e0f7fa] border border-[#008689]/25 text-[#008689] flex items-center justify-center shrink-0">
              <GraduationCap className="w-5 h-5" />
            </div>
          )}
          <div className="min-w-0">
            <span className="inline-flex items-center gap-1 text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200 mb-0.5">
              <CheckCircle2 className="w-3 h-3" />
              Đã đăng nhập Google
            </span>
            <h3 className="text-sm sm:text-base font-extrabold text-slate-900 leading-tight">
              Chọn Học vị &amp; Tên hiển thị
            </h3>
            <p className="text-[11px] text-slate-500 truncate">{pendingGoogleUser.email}</p>
          </div>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            onConfirm(false);
          }}
          className="flex flex-col flex-1 min-h-0 overflow-hidden"
        >
          <div className="flex-1 overflow-y-auto px-5 py-3.5 space-y-3">
            {googleOnboardingError && (
              <div className="p-2.5 rounded-xl bg-rose-50 border border-rose-200 text-[#da1c2d] text-xs flex items-center gap-2">
                <AlertCircle className="w-4 h-4 shrink-0" />
                <span>{googleOnboardingError}</span>
              </div>
            )}

            {/* Chọn vai trò lần đầu đăng nhập Google */}
            {needsRole && (
              <div className="space-y-1">
                <label className="block text-xs font-bold text-slate-700">
                  Bạn đăng ký sử dụng với vai trò nào?
                </label>
                <div className="grid grid-cols-2 gap-2">
                  <button
                    type="button"
                    data-testid="login-onboarding-role-student-btn"
                    onClick={() => {
                      setGoogleRoleDraft('student');
                      setGoogleOnboardingError('');
                    }}
                    className={`p-2 rounded-xl border-2 text-left transition-all cursor-pointer ${
                      googleRoleDraft === 'student'
                        ? 'border-[#008689] bg-teal-50/80'
                        : 'border-slate-200 bg-white'
                    }`}
                  >
                    <div className="text-xs font-extrabold text-slate-900">Học sinh / Sinh viên</div>
                    <div className="text-[10px] text-emerald-700 font-semibold mt-0.5">Miễn phí 100% · Vào ngay</div>
                  </button>
                  <button
                    type="button"
                    data-testid="login-onboarding-role-lecturer-btn"
                    onClick={() => {
                      setGoogleRoleDraft('lecturer');
                      setGoogleOnboardingError('');
                    }}
                    className={`p-2 rounded-xl border-2 text-left transition-all cursor-pointer ${
                      googleRoleDraft === 'lecturer'
                        ? 'border-[#008689] bg-teal-50/80'
                        : 'border-slate-200 bg-white'
                    }`}
                  >
                    <div className="text-xs font-extrabold text-slate-900">Giảng viên</div>
                    <div className="text-[10px] text-amber-700 font-semibold mt-0.5">Nộp minh chứng · Duyệt AI</div>
                  </button>
                </div>
              </div>
            )}

            {googleRoleDraft === 'student' && needsRole ? (
              <div className="space-y-1">
                <label className="block text-xs font-bold text-slate-700">
                  Mã Học sinh / Sinh viên (tùy chọn)
                </label>
                <input
                  data-testid="login-onboarding-student-code-input"
                  type="text"
                  value={googleStudentCodeDraft}
                  onChange={(e) => setGoogleStudentCodeDraft(e.target.value)}
                  placeholder="VD: 2251120001"
                  className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] text-xs text-slate-900 outline-none"
                />
              </div>
            ) : (
              <>
                {/* Chọn Học vị */}
                <div className="space-y-1">
                  <label className="block text-xs font-bold text-slate-700">
                    Học vị của bạn
                  </label>
                  <div className="grid grid-cols-4 gap-1.5">
                    {TITLE_OPTIONS.map((item, idx) => {
                      const isSelected = googleAcademicTitleDraft === item.value;
                      return (
                        <button
                          key={item.label}
                          type="button"
                          data-testid={`login-onboarding-title-btn-${idx}`}
                          onClick={() => setGoogleAcademicTitleDraft(item.value)}
                          className={`py-1.5 px-2 rounded-xl text-xs font-bold border transition-all ${
                            isSelected
                              ? 'bg-[#008689] text-white border-[#008689] shadow-sm'
                              : 'bg-slate-50 text-slate-700 border-slate-200 hover:border-[#008689]/50 hover:bg-white'
                          }`}
                        >
                          {item.label}
                        </button>
                      );
                    })}
                  </div>
                </div>

                {needsRole && (
                  <div className="p-2.5 rounded-xl bg-amber-50/70 border border-amber-200 space-y-2">
                    <div className="text-[11px] text-amber-900 font-semibold">
                      Minh chứng Giảng viên (hỗ trợ cả email cá nhân @gmail.com — Quanta AI sơ loại &amp; chuyển Admin duyệt)
                    </div>
                    <input
                      data-testid="login-onboarding-university-input"
                      type="text"
                      value={googleUniversityDraft}
                      onChange={(e) => setGoogleUniversityDraft(e.target.value)}
                      placeholder="Trường đang công tác..."
                      className="w-full px-3 py-1.5 rounded-xl bg-white border border-amber-200 text-xs text-slate-900 outline-none"
                    />
                    <input
                      ref={googleProofInputRef}
                      data-testid="login-onboarding-proof-file-input"
                      type="file"
                      accept="image/png,image/jpeg,image/webp,application/pdf"
                      className="hidden"
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        e.target.value = '';
                        if (!f) return;
                        const reader = new FileReader();
                        reader.onload = () => {
                          if (typeof reader.result === 'string') {
                            setGoogleProofFileData(reader.result);
                            setGoogleProofFileName(f.name);
                            setGoogleOnboardingError('');
                          }
                        };
                        reader.readAsDataURL(f);
                      }}
                    />
                    <button
                      type="button"
                      data-testid="login-onboarding-proof-upload-btn"
                      onClick={() => googleProofInputRef.current?.click()}
                      className="w-full py-1.5 px-3 rounded-xl bg-white border border-dashed border-amber-400 text-xs font-bold text-amber-900 cursor-pointer"
                    >
                      {googleProofFileName ? `Đã chọn: ${googleProofFileName}` : 'Tải lên ảnh / PDF minh chứng Giảng viên'}
                    </button>
                    <textarea
                      data-testid="login-onboarding-proof-note-textarea"
                      rows={1}
                      value={googleProofNote}
                      onChange={(e) => setGoogleProofNote(e.target.value)}
                      placeholder="Ghi chú xác minh (Mã cán bộ, Bộ môn...)"
                      className="w-full px-3 py-1.5 rounded-xl bg-white border border-amber-200 text-xs text-slate-900 outline-none resize-none"
                    />
                  </div>
                )}
              </>
            )}

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              {/* Xác nhận Họ và Tên chuẩn Việt Nam */}
              <div className="space-y-1">
                <div className="flex items-center justify-between gap-1">
                  <label className="text-xs font-bold text-slate-700 truncate">
                    Họ và tên hiển thị
                  </label>
                  <button
                    type="button"
                    data-testid="login-onboarding-reverse-name-btn"
                    onClick={() => {
                      const parts = googleFullNameDraft.trim().split(/\s+/);
                      if (parts.length > 1) {
                        setGoogleFullNameDraft(parts.reverse().join(' '));
                      }
                    }}
                    className="text-[11px] font-semibold text-[#008689] hover:underline shrink-0"
                  >
                    Đảo ngược tên
                  </button>
                </div>
                <input
                  data-testid="login-onboarding-fullname-input"
                  type="text"
                  value={googleFullNameDraft}
                  onChange={(e) => {
                    setGoogleFullNameDraft(e.target.value);
                    setGoogleOnboardingError('');
                  }}
                  placeholder="Ví dụ: Đàng Bảo Bích Hân"
                  className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] focus:ring-2 focus:ring-[#008689]/20 text-xs font-semibold text-slate-900 outline-none transition-all"
                />
              </div>

              {/* Khoa / Đơn vị */}
              <div className="space-y-1">
                <label className="block text-xs font-bold text-slate-700">
                  Khoa / Bộ môn công tác
                </label>
                <input
                  data-testid="login-onboarding-department-input"
                  type="text"
                  value={googleDepartmentDraft}
                  onChange={(e) => setGoogleDepartmentDraft(e.target.value)}
                  placeholder="Khoa Công nghệ Thông tin"
                  className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-[#008689] focus:ring-2 focus:ring-[#008689]/20 text-xs text-slate-900 outline-none transition-all"
                />
              </div>
            </div>

            {/* Live Preview */}
            <div className="px-3 py-2 rounded-xl bg-[#e0f7fa]/60 border border-[#008689]/25 text-xs flex items-center justify-between">
              <span className="text-slate-600">Tên sẽ hiển thị:</span>
              <strong className="text-[#006d70]">
                {googleAcademicTitleDraft ? `${googleAcademicTitleDraft} ` : ''}
                {googleFullNameDraft.trim() || '...'}
              </strong>
            </div>
          </div>

          <div className="flex items-center gap-2 px-5 py-3 border-t border-slate-100 bg-slate-50/70 shrink-0">
            <button
              type="button"
              data-testid="login-onboarding-skip-btn"
              onClick={() => onConfirm(true)}
              className="px-3.5 py-2 rounded-xl text-xs font-semibold text-slate-600 bg-slate-200/80 hover:bg-slate-200 transition-colors cursor-pointer"
            >
              Bỏ qua học vị
            </button>
            <button
              type="submit"
              data-testid="login-onboarding-submit-btn"
              disabled={googleOnboardingSubmitting}
              className="flex-1 py-2 px-4 rounded-xl font-bold text-xs text-white bg-[#008689] hover:bg-[#006d70] transition-colors flex items-center justify-center gap-2 shadow-sm disabled:opacity-50 cursor-pointer"
            >
              <span>{googleOnboardingSubmitting ? 'Đang xác minh...' : 'Xác nhận & Vào hệ thống'}</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
