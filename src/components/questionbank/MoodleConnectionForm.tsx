import React from 'react';
import { ArrowLeft, CheckCircle2, KeyRound, Link2, Loader2, LogIn, RefreshCw, Unlink2 } from 'lucide-react';

export interface LinkedMoodleInstitution {
  domain: string;
  name: string;
  moodleUrl: string;
}

export function getInstitutionKey(inst: LinkedMoodleInstitution): string {
  return `${inst.domain.trim().toLowerCase()}|${inst.moodleUrl.trim().replace(/\/+$/, '').toLowerCase()}`;
}

export interface LinkedMoodleSession {
  moodleUrl: string;
  institutionName: string;
  wsToken?: string;
  username?: string;
  authMethod?: string;
}

interface MoodleConnectionFormProps {
  linkedSession: LinkedMoodleSession | null;
  isSwitching?: boolean;
  onSwitchAccount: () => void;
  onCancelSwitch?: () => void;
  onUnlink: () => void;
  unlinking?: boolean;
  institutions: LinkedMoodleInstitution[];
  selectedInstKey: string;
  onSelectInstitution: (key: string) => void;
  authMode: 'credentials' | 'token';
  onAuthModeChange: (mode: 'credentials' | 'token') => void;
  moodleUrl: string;
  onMoodleUrlChange: (url: string) => void;
  username: string;
  onUsernameChange: (v: string) => void;
  password: string;
  onPasswordChange: (v: string) => void;
  wsToken: string;
  onWsTokenChange: (v: string) => void;
  loadingCourses: boolean;
  onConnectCredentials: () => void;
  onFetchCoursesByToken: () => void;
}

export const MoodleConnectionForm: React.FC<MoodleConnectionFormProps> = ({
  linkedSession,
  isSwitching = false,
  onSwitchAccount,
  onCancelSwitch,
  onUnlink,
  unlinking = false,
  institutions,
  selectedInstKey,
  onSelectInstitution,
  authMode,
  onAuthModeChange,
  moodleUrl,
  onMoodleUrlChange,
  username,
  onUsernameChange,
  password,
  onPasswordChange,
  wsToken,
  onWsTokenChange,
  loadingCourses,
  onConnectCredentials,
  onFetchCoursesByToken,
}) => {
  if (linkedSession && !isSwitching) {
    const methodLabel =
      linkedSession.authMethod === 'token'
        ? 'Token thủ công'
        : linkedSession.authMethod === 'sso'
          ? 'Đăng nhập trường (SSO)'
          : 'Tài khoản LMS / Moodle';
    return (
      <div className="p-3.5 rounded-2xl bg-emerald-50/70 border border-emerald-200 flex flex-col sm:flex-row sm:items-center justify-between gap-2.5">
        <div className="flex items-start gap-2 min-w-0">
          <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
          <div className="min-w-0">
            <div className="font-bold text-emerald-950 truncate">
              Đã liên kết: {linkedSession.institutionName || 'LMS / Moodle'}
            </div>
            <div className="text-[11px] text-emerald-800 truncate">
              {linkedSession.username ? `${linkedSession.username} • ` : ''}
              {linkedSession.moodleUrl}
            </div>
            <div className="text-[11px] text-emerald-700/90 mt-0.5 truncate">
              Đã lưu bảo mật cho tài khoản của bạn ({methodLabel})
            </div>
          </div>
        </div>
        <div className="flex items-center gap-1.5 shrink-0 flex-wrap">
          <button
            type="button"
            data-testid="qbank-moodle-switch-account-btn"
            onClick={onSwitchAccount}
            disabled={unlinking}
            className="px-3 py-1.5 rounded-xl bg-white hover:bg-slate-50 border border-emerald-200 text-emerald-900 text-[11px] font-bold shrink-0 cursor-pointer disabled:opacity-60"
          >
            Đổi trường / tài khoản khác
          </button>
          <button
            type="button"
            data-testid="qbank-moodle-unlink-btn"
            onClick={onUnlink}
            disabled={unlinking}
            className="px-2.5 py-1.5 rounded-xl bg-white hover:bg-rose-50 border border-rose-200 text-rose-700 text-[11px] font-bold inline-flex items-center gap-1 shrink-0 cursor-pointer disabled:opacity-60"
          >
            {unlinking ? <Loader2 className="w-3 h-3 animate-spin" /> : <Unlink2 className="w-3 h-3" />}
            <span>Hủy liên kết</span>
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="p-3.5 rounded-2xl bg-indigo-50/40 border border-indigo-200/80 space-y-3">
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <div className="flex items-center gap-1.5 font-bold text-indigo-950">
          <Link2 className="w-3.5 h-3.5 text-indigo-600" />
          <span>Bước 1: Kết nối cổng LMS / Moodle của trường</span>
        </div>
        {linkedSession && isSwitching && onCancelSwitch && (
          <button
            type="button"
            data-testid="qbank-moodle-cancel-switch-btn"
            onClick={onCancelSwitch}
            disabled={loadingCourses}
            className="px-2.5 py-1 rounded-lg bg-white hover:bg-slate-50 border border-indigo-200 text-indigo-700 text-[11px] font-bold inline-flex items-center gap-1 cursor-pointer disabled:opacity-60"
          >
            <ArrowLeft className="w-3 h-3" />
            <span>Quay lại liên kết cũ</span>
          </button>
        )}
      </div>

      {institutions.length > 0 && (
        <div>
          <label className="block text-[11px] font-bold text-slate-700 mb-1">Trường đã liên kết</label>
          <select
            data-testid="qbank-moodle-institution-select"
            value={selectedInstKey}
            onChange={(e) => onSelectInstitution(e.target.value)}
            className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs text-slate-800 outline-none focus:border-indigo-500"
          >
            {institutions.map((inst) => {
              const key = getInstitutionKey(inst);
              return (
                <option key={key} value={key}>
                  {inst.name} ({inst.domain})
                </option>
              );
            })}
            <option value="__custom__">Nhập URL Moodle khác...</option>
          </select>
        </div>
      )}

      <div>
        <label className="block text-[11px] font-bold text-slate-700 mb-1">Moodle URL</label>
        <input
          type="url"
          data-testid="qbank-moodle-url-input"
          value={moodleUrl}
          onChange={(e) => onMoodleUrlChange(e.target.value)}
          placeholder="https://courses.truong.edu.vn hoặc URL Moodle của trường"
          className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs text-slate-800 outline-none focus:border-indigo-500"
        />
      </div>

      <div className="flex items-center gap-1.5 p-1 rounded-xl bg-white border border-slate-200">
        <button
          type="button"
          data-testid="qbank-moodle-mode-credentials-btn"
          onClick={() => onAuthModeChange('credentials')}
          className={`flex-1 py-1.5 px-2.5 rounded-lg text-[11px] font-bold inline-flex items-center justify-center gap-1.5 cursor-pointer transition-colors ${
            authMode === 'credentials' ? 'bg-indigo-600 text-white shadow-sm' : 'text-slate-600 hover:bg-slate-50'
          }`}
        >
          <LogIn className="w-3.5 h-3.5" />
          <span>Tài khoản LMS / Moodle</span>
        </button>
        <button
          type="button"
          data-testid="qbank-moodle-mode-token-btn"
          onClick={() => onAuthModeChange('token')}
          className={`flex-1 py-1.5 px-2.5 rounded-lg text-[11px] font-bold inline-flex items-center justify-center gap-1.5 cursor-pointer transition-colors ${
            authMode === 'token' ? 'bg-indigo-600 text-white shadow-sm' : 'text-slate-600 hover:bg-slate-50'
          }`}
        >
          <KeyRound className="w-3.5 h-3.5" />
          <span>Dán Token thủ công</span>
        </button>
      </div>

      {authMode === 'credentials' ? (
        <div className="space-y-2.5">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            <div>
              <label className="block text-[11px] font-bold text-slate-700 mb-1">Tên đăng nhập Moodle</label>
              <input
                type="text"
                data-testid="qbank-moodle-username-input"
                value={username}
                onChange={(e) => onUsernameChange(e.target.value)}
                placeholder="VD: giangvien hoặc MSSV/MGV"
                className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs text-slate-800 outline-none focus:border-indigo-500"
              />
            </div>
            <div>
              <label className="block text-[11px] font-bold text-slate-700 mb-1">Mật khẩu Moodle</label>
              <input
                type="password"
                data-testid="qbank-moodle-password-input"
                value={password}
                onChange={(e) => onPasswordChange(e.target.value)}
                placeholder="Nhập mật khẩu Courses..."
                className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs text-slate-800 outline-none focus:border-indigo-500"
              />
            </div>
          </div>
          <button
            type="button"
            data-testid="qbank-moodle-connect-creds-btn"
            onClick={onConnectCredentials}
            disabled={loadingCourses}
            className="w-full sm:w-auto px-3.5 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold inline-flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-60"
          >
            {loadingCourses ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <LogIn className="w-3.5 h-3.5" />}
            <span>{loadingCourses ? 'Đang kết nối...' : 'Đăng nhập & Tải danh sách khóa học'}</span>
          </button>
        </div>
      ) : (
        <div className="space-y-2.5">
          <div>
            <label className="block text-[11px] font-bold text-slate-700 mb-1">Web Service Token</label>
            <input
              type="password"
              data-testid="qbank-moodle-token-input"
              value={wsToken}
              onChange={(e) => onWsTokenChange(e.target.value)}
              placeholder="Nhập Moodle wstoken..."
              className="w-full px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs text-slate-800 outline-none focus:border-indigo-500"
            />
            <p className="text-[11px] text-slate-500 mt-1 leading-snug">
              Cách lấy trên Moodle / Courses: Ảnh đại diện → Tùy chọn (Preferences) → Khóa bảo mật (Security keys) → QuizGen AI Bridge Service
            </p>
          </div>
          <button
            type="button"
            data-testid="qbank-moodle-fetch-courses-btn"
            onClick={onFetchCoursesByToken}
            disabled={loadingCourses}
            className="w-full sm:w-auto px-3.5 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold inline-flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-60"
          >
            {loadingCourses ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <RefreshCw className="w-3.5 h-3.5" />}
            <span>{loadingCourses ? 'Đang tải danh sách môn...' : 'Kiểm tra & Tải danh sách khóa học'}</span>
          </button>
        </div>
      )}
    </div>
  );
};
