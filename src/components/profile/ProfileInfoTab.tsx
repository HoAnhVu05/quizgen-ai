import React from 'react';
import {
  Briefcase,
  Camera,
  Check,
  CheckCircle2,
  Hash,
  Mail,
  Phone,
  RotateCcw,
  RotateCw,
  Upload,
} from 'lucide-react';
import { UserProfile } from '../../types';
import { UserAvatar } from '../common/UserAvatar';

export interface ProfileInfoTabProps {
  currentUser: UserProfile | null;
  isStudent: boolean;
  titleOptions: Array<{ value: string; label: string }>;
  fileInputRef: React.RefObject<HTMLInputElement>;
  draftAvatarUrl: string;
  setDraftAvatarUrl: (v: string) => void;
  draftTitle: string;
  setDraftTitle: (v: string) => void;
  draftName: string;
  setDraftName: (v: string) => void;
  draftStaffId: string;
  setDraftStaffId: (v: string) => void;
  draftPosition: string;
  setDraftPosition: (v: string) => void;
  draftPhone: string;
  setDraftPhone: (v: string) => void;
  draftBio: string;
  setDraftBio: (v: string) => void;
  onReverseName: () => void;
  onUpdateProfile: (updates: Partial<UserProfile>) => void;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
}

export const ProfileInfoTab: React.FC<ProfileInfoTabProps> = ({
  currentUser,
  isStudent,
  titleOptions,
  fileInputRef,
  draftAvatarUrl,
  setDraftAvatarUrl,
  draftTitle,
  setDraftTitle,
  draftName,
  setDraftName,
  draftStaffId,
  setDraftStaffId,
  draftPosition,
  setDraftPosition,
  draftPhone,
  setDraftPhone,
  draftBio,
  setDraftBio,
  onReverseName,
  onUpdateProfile,
  onShowToast,
}) => (
  <div className="space-y-4">
    {/* Avatar Upload & Synchronization Section */}
    <div className="p-4 rounded-2xl bg-gradient-to-r from-teal-50/70 via-slate-50 to-teal-50/40 border border-teal-200/80 shadow-sm">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3.5">
        <div className="flex items-center gap-3.5 min-w-0">
          <div
            className="relative group/cardavatar cursor-pointer shrink-0"
            onClick={() => fileInputRef.current?.click()}
            title="Nhấp để thay đổi ảnh đại diện"
          >
            <UserAvatar
              avatarUrl={draftAvatarUrl}
              name={draftName || currentUser?.fullName}
              email={currentUser?.email}
              size="lg"
              rounded="rounded-2xl"
              disableFallbackLookup={true}
              className="shadow-md border-2 border-white ring-2 ring-teal-500/20 group-hover/cardavatar:scale-105 transition-transform"
            />
            <div className="absolute inset-0 bg-black/40 rounded-2xl opacity-0 group-hover/cardavatar:opacity-100 transition-opacity flex items-center justify-center text-white">
              <Camera className="w-4 h-4" />
            </div>
          </div>

          <div className="min-w-0">
            <div className="text-xs font-bold text-slate-900 flex items-center gap-1.5 flex-wrap">
              <span>Ảnh đại diện người dùng</span>
              {draftAvatarUrl ? (
                <span className="text-[10px] px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 font-bold border border-emerald-200">
                  Ảnh tùy chỉnh
                </span>
              ) : (
                <span className="text-[10px] px-2 py-0.5 rounded-full bg-slate-100 text-slate-600 font-bold border border-slate-200">
                  Tự động theo tên
                </span>
              )}
            </div>
            <p className="text-[11px] text-slate-500 mt-0.5 leading-relaxed">
              Avatar được đồng bộ nhất quán 100% trên toàn ứng dụng: Trang cá nhân, Diễn đàn, Q-Group chat, Huddle...
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2 shrink-0 self-end sm:self-center">
          <button
            type="button"
            data-testid="profile-avatar-upload-btn"
            onClick={() => fileInputRef.current?.click()}
            className="px-3.5 py-2 rounded-xl bg-[#008689] hover:bg-[#007073] text-white text-xs font-bold transition-all flex items-center gap-1.5 shadow-sm hover:shadow-sm cursor-pointer"
          >
            <Upload className="w-3.5 h-3.5" />
            <span>{draftAvatarUrl ? 'Thay đổi ảnh' : 'Tải ảnh lên'}</span>
          </button>
          {draftAvatarUrl && (
            <button
              type="button"
              data-testid="profile-avatar-reset-btn"
              onClick={() => {
                setDraftAvatarUrl('');
                onUpdateProfile({ avatarUrl: '' });
                onShowToast('info', 'Đã đặt lại mặc định', 'Ảnh đại diện đã được gỡ và hiển thị mặc định theo chữ viết tắt.');
              }}
              className="px-3 py-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-100 text-slate-700 text-xs font-bold transition-colors flex items-center gap-1.5 cursor-pointer"
              title="Xóa ảnh tùy chỉnh, quay về avatar chữ cái mặc định"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              <span>Mặc định</span>
            </button>
          )}
        </div>
      </div>
    </div>

    {/* Academic / Student Title Grid */}
    <div>
      <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider mb-2">
        {isStudent ? '1. Đối tượng / Bậc học' : '1. Học vị / Học hàm Giảng viên'}
      </label>
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
        {titleOptions.map((t, idx) => {
          const isSelected = draftTitle === t.value;
          return (
            <button
              key={t.label}
              type="button"
              data-testid={`profile-title-opt-btn-${idx}`}
              onClick={() => setDraftTitle(t.value)}
              className={`p-2 rounded-xl text-xs font-bold border text-left transition-all flex items-center justify-between ${
                isSelected
                  ? 'bg-[#e6f4f4] border-[#008689] text-[#006d70] shadow-sm'
                  : 'bg-slate-50 border-slate-200 text-slate-700 hover:bg-slate-100 hover:border-slate-300'
              }`}
            >
              <span>{t.label}</span>
              {isSelected && <Check className="w-3.5 h-3.5 text-[#008689] shrink-0" />}
            </button>
          );
        })}
      </div>
    </div>

    {/* Full Name & Staff/Student ID Grid */}
    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
      <div>
        <div className="flex items-center justify-between mb-1.5">
          <label className="text-xs font-bold text-slate-700 uppercase tracking-wider">
            2. Họ và tên đầy đủ (*)
          </label>
          <button
            type="button"
            data-testid="profile-reverse-name-btn"
            onClick={onReverseName}
            className="text-xs font-semibold text-[#008689] hover:underline flex items-center gap-1"
            title="Hoán đổi Tên - Họ (chuẩn Google OAuth)"
          >
            <RotateCw className="w-3 h-3" />
            <span>Đảo Họ ↔ Tên</span>
          </button>
        </div>
        <input
          data-testid="profile-name-input"
          type="text"
          value={draftName}
          onChange={(e) => setDraftName(e.target.value)}
          placeholder="Ví dụ: Nguyễn Văn An"
          className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 bg-slate-50 focus:bg-white focus:border-[#008689] focus:ring-1 focus:ring-[#008689] text-xs font-semibold text-slate-800 outline-none transition-all"
          required
        />
      </div>

      <div>
        <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider mb-1.5">
          {isStudent ? 'Mã số Sinh viên / Học sinh' : 'Mã số Giảng viên / Cán bộ'}
        </label>
        <div className="relative">
          <Hash className="w-4 h-4 text-slate-400 absolute left-3.5 top-2.5" />
          <input
            data-testid="profile-staffid-input"
            type="text"
            value={draftStaffId}
            onChange={(e) => setDraftStaffId(e.target.value)}
            placeholder={isStudent ? 'Ví dụ: 060205012615' : 'Ví dụ: GV2024-001'}
            className="w-full pl-10 pr-3.5 py-2.5 rounded-xl border border-slate-200 bg-slate-50 focus:bg-white focus:border-[#008689] text-xs font-mono font-semibold text-slate-800 outline-none"
          />
        </div>
      </div>
    </div>

    {/* Position/Class & Phone */}
    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
      <div>
        <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider mb-1.5">
          {isStudent ? 'Lớp / Niên khóa' : 'Chức vụ / Vị trí học thuật'}
        </label>
        <div className="relative">
          <Briefcase className="w-4 h-4 text-slate-400 absolute left-3.5 top-2.5" />
          <input
            data-testid="profile-position-input"
            type="text"
            value={draftPosition}
            onChange={(e) => setDraftPosition(e.target.value)}
            placeholder={isStudent ? 'Ví dụ: CNTT K23, Lớp 12A1...' : 'Ví dụ: Giảng viên chính, Trưởng Bộ môn...'}
            className="w-full pl-10 pr-3.5 py-2.5 rounded-xl border border-slate-200 bg-slate-50 focus:bg-white focus:border-[#008689] text-xs font-semibold text-slate-800 outline-none"
          />
        </div>
      </div>

      <div>
        <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider mb-1.5">
          Số điện thoại liên hệ
        </label>
        <div className="relative">
          <Phone className="w-4 h-4 text-slate-400 absolute left-3.5 top-2.5" />
          <input
            data-testid="profile-phone-input"
            type="tel"
            value={draftPhone}
            onChange={(e) => setDraftPhone(e.target.value)}
            placeholder="Ví dụ: 0912 345 678"
            className="w-full pl-10 pr-3.5 py-2.5 rounded-xl border border-slate-200 bg-slate-50 focus:bg-white focus:border-[#008689] text-xs font-mono font-semibold text-slate-800 outline-none"
          />
        </div>
      </div>
    </div>

    {/* Email (Readonly with Verified Badge) */}
    <div>
      <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider mb-1.5">
        Email định danh tài khoản
      </label>
      <div className="relative flex items-center">
        <Mail className="w-4 h-4 text-slate-400 absolute left-3.5" />
        <input
          data-testid="profile-email-input"
          type="email"
          disabled
          value={currentUser?.email || ''}
          className="w-full pl-10 pr-28 py-2.5 rounded-xl border border-slate-200 bg-slate-100 text-xs font-semibold text-slate-600 cursor-not-allowed outline-none"
        />
        <div className="absolute right-2.5 flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 text-[10px] font-bold">
          <CheckCircle2 className="w-3 h-3" />
          <span>Đã xác thực</span>
        </div>
      </div>
    </div>

    {/* Bio */}
    <div>
      <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider mb-1.5">
        {isStudent ? 'Giới thiệu bản thân & Mục tiêu học tập' : 'Tiểu sử & Giới thiệu học thuật'}
      </label>
      <textarea
        data-testid="profile-bio-input"
        rows={2}
        value={draftBio}
        onChange={(e) => setDraftBio(e.target.value)}
        placeholder={
          isStudent
            ? 'Ví dụ: Sinh viên năm 3 ngành CNTT, đang ôn luyện thi các học phần chuyên ngành...'
            : 'Ví dụ: Giảng viên có kinh nghiệm nghiên cứu và giảng dạy chuyên sâu...'
        }
        className="w-full px-3.5 py-2 rounded-xl border border-slate-200 bg-slate-50 focus:bg-white focus:border-[#008689] text-xs text-slate-800 outline-none resize-none"
      />
    </div>
  </div>
);
