import React from 'react';
import { BookOpen, Camera, LogOut, Save, ShieldCheck, User, X } from 'lucide-react';
import { UserProfile } from '../types';
import { UserAvatar } from './common/UserAvatar';
import { useUserProfileState } from './profile/useUserProfileState';
import { ProfileInfoTab } from './profile/ProfileInfoTab';
import { ProfileAcademicTab } from './profile/ProfileAcademicTab';
import { ProfileSecurityTab } from './profile/ProfileSecurityTab';

interface UserProfileModalProps {
  isOpen: boolean;
  onClose: () => void;
  currentUser: UserProfile | null;
  onUpdateProfile: (updates: Partial<UserProfile>) => void;
  onShowToast: (
    type: 'success' | 'info' | 'warning' | 'error',
    title: string,
    message: string
  ) => void;
  initialTab?: 'profile' | 'academic' | 'security';
}

export const UserProfileModal: React.FC<UserProfileModalProps> = ({
  isOpen,
  onClose,
  currentUser,
  onUpdateProfile,
  onShowToast,
  initialTab,
}) => {
  const s = useUserProfileState({ isOpen, onClose, currentUser, onUpdateProfile, onShowToast, initialTab });

  if (!isOpen) return null;

  return (
    <div data-testid="profile-modal" className="fixed inset-0 z-[80] flex items-center justify-center p-3 sm:p-4 bg-slate-900/60 backdrop-blur-sm animate-fadeIn">
      <div className="relative w-full max-w-2xl bg-white rounded-2xl shadow-2xl border border-slate-200 overflow-hidden flex flex-col max-h-[92vh]">
        {/* Modal Top Header with UTH Teal Theme */}
        <div className="relative bg-gradient-to-r from-[#008689] via-[#007073] to-[#005a5c] px-6 py-5 text-white">
          <button
            type="button"
            data-testid="profile-modal-close-btn"
            onClick={onClose}
            className="absolute top-4 right-4 p-1.5 rounded-xl bg-white/10 hover:bg-white/20 text-white transition-colors"
            title="Đóng modal"
          >
            <X className="w-5 h-5" />
          </button>

          <div className="flex items-center gap-4">
            <div
              className="relative group/topavatar cursor-pointer shrink-0"
              onClick={() => s.fileInputRef.current?.click()}
              title="Nhấp để tải lên ảnh đại diện mới"
            >
              <UserAvatar
                avatarUrl={s.draftAvatarUrl}
                name={s.draftName || currentUser?.fullName}
                email={currentUser?.email}
                size="xl"
                rounded="rounded-2xl"
                disableFallbackLookup={true}
                className="shadow-lg border-2 border-white/60 ring-2 ring-white/20 group-hover/topavatar:scale-105 transition-transform"
              />
              <div className="absolute inset-0 bg-black/50 rounded-2xl opacity-0 group-hover/topavatar:opacity-100 transition-opacity flex flex-col items-center justify-center text-white text-[10px] font-bold gap-0.5">
                <Camera className="w-5 h-5" />
                <span>Đổi ảnh</span>
              </div>
              <span
                className="absolute -bottom-1 -right-1 w-6 h-6 rounded-full bg-emerald-500 border-2 border-white flex items-center justify-center text-[10px] text-white shadow-sm"
                title="Tải lên ảnh mới"
              >
                <Camera className="w-3.5 h-3.5" />
              </span>
            </div>

            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-2 flex-wrap">
                <h3 className="text-lg font-bold text-white truncate">
                  {s.draftTitle ? `${s.draftTitle} ` : ''}
                  {s.draftName || (s.isStudent ? 'Học sinh / Sinh viên' : 'Giảng viên UTH')}
                </h3>
                <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-white/20 text-white border border-white/30 backdrop-blur-sm">
                  {currentUser?.role === 'admin'
                    ? 'Quản trị viên Hệ thống'
                    : s.isStudent
                    ? 'Học sinh / Sinh viên'
                    : 'Giảng viên Học thuật'}
                </span>
              </div>
              <p className="text-xs text-teal-100 truncate mt-0.5">
                {currentUser?.email || (s.isStudent ? 'sinhvien@ut.edu.vn' : 'giangvien@ut.edu.vn')}
              </p>
              {(s.draftFaculty || s.draftUniversity) ? (
                <p className="text-[11px] text-teal-200/90 truncate mt-0.5">
                  {[s.draftFaculty, s.draftUniversity].filter(Boolean).join(' • ')}
                </p>
              ) : null}
            </div>
          </div>

          {/* Navigation Tabs */}
          <div className="flex items-center gap-2 mt-5 -mb-2 border-b border-white/20">
            <button
              type="button"
              data-testid="profile-tab-profile-btn"
              onClick={() => s.setActiveTab('profile')}
              className={`pb-2.5 px-3 text-xs font-bold transition-all border-b-2 flex items-center gap-1.5 ${
                s.activeTab === 'profile' ? 'border-white text-white' : 'border-transparent text-teal-200 hover:text-white'
              }`}
            >
              <User className="w-3.5 h-3.5" />
              <span>{s.isStudent ? 'Thông tin cá nhân' : 'Hồ sơ & Học vị'}</span>
            </button>
            <button
              type="button"
              data-testid="profile-tab-academic-btn"
              onClick={() => s.setActiveTab('academic')}
              className={`pb-2.5 px-3 text-xs font-bold transition-all border-b-2 flex items-center gap-1.5 ${
                s.activeTab === 'academic' ? 'border-white text-white' : 'border-transparent text-teal-200 hover:text-white'
              }`}
            >
              <BookOpen className="w-3.5 h-3.5" />
              <span>{s.isStudent ? 'Trường & Học tập' : 'Khoa & Bộ môn'}</span>
            </button>
            <button
              type="button"
              data-testid="profile-tab-security-btn"
              onClick={() => s.setActiveTab('security')}
              className={`pb-2.5 px-3 text-xs font-bold transition-all border-b-2 flex items-center gap-1.5 ${
                s.activeTab === 'security' ? 'border-white text-white' : 'border-transparent text-teal-200 hover:text-white'
              }`}
            >
              <ShieldCheck className="w-3.5 h-3.5" />
              <span>Bảo mật & Quyền</span>
            </button>
          </div>
        </div>

        {/* Modal Form Body */}
        <form onSubmit={s.handleSubmit} className="flex-1 overflow-y-auto p-6 space-y-5">
          <input
            data-testid="profile-avatar-file-input"
            ref={s.fileInputRef}
            type="file"
            accept="image/png,image/jpeg,image/webp,image/gif"
            className="hidden"
            onChange={s.handleAvatarFileChange}
          />

          {s.activeTab === 'profile' && (
            <ProfileInfoTab
              currentUser={currentUser}
              isStudent={s.isStudent}
              titleOptions={s.titleOptions}
              fileInputRef={s.fileInputRef}
              draftAvatarUrl={s.draftAvatarUrl}
              setDraftAvatarUrl={s.setDraftAvatarUrl}
              draftTitle={s.draftTitle}
              setDraftTitle={s.setDraftTitle}
              draftName={s.draftName}
              setDraftName={s.setDraftName}
              draftStaffId={s.draftStaffId}
              setDraftStaffId={s.setDraftStaffId}
              draftPosition={s.draftPosition}
              setDraftPosition={s.setDraftPosition}
              draftPhone={s.draftPhone}
              setDraftPhone={s.setDraftPhone}
              draftBio={s.draftBio}
              setDraftBio={s.setDraftBio}
              onReverseName={s.handleReverseName}
              onUpdateProfile={onUpdateProfile}
              onShowToast={onShowToast}
            />
          )}

          {s.activeTab === 'academic' && (
            <ProfileAcademicTab
              isStudent={s.isStudent}
              draftUniversity={s.draftUniversity}
              setDraftUniversity={s.setDraftUniversity}
              draftOffice={s.draftOffice}
              setDraftOffice={s.setDraftOffice}
              draftFaculty={s.draftFaculty}
              setDraftFaculty={s.setDraftFaculty}
              draftDept={s.draftDept}
              setDraftDept={s.setDraftDept}
              draftSubjects={s.draftSubjects}
              setDraftSubjects={s.setDraftSubjects}
              draftResearch={s.draftResearch}
              setDraftResearch={s.setDraftResearch}
            />
          )}

          {s.activeTab === 'security' && (
            <ProfileSecurityTab
              currentUser={currentUser}
              isStudent={s.isStudent}
              isRevokingSessions={s.isRevokingSessions}
              onRevokeOtherSessions={s.handleRevokeOtherSessions}
              onShowToast={onShowToast}
            />
          )}

          <div className="pt-4 border-t border-slate-200 flex items-center justify-end gap-2.5">
            <button
              type="button"
              data-testid="profile-cancel-btn"
              onClick={onClose}
              className="px-4 py-2.5 rounded-xl text-xs font-semibold text-slate-600 bg-slate-100 hover:bg-slate-200 transition-colors"
            >
              Hủy bỏ
            </button>
            <button
              type="submit"
              data-testid="profile-save-btn"
              disabled={s.isSubmitting}
              className="px-5 py-2.5 rounded-xl text-xs font-bold text-white bg-[#008689] hover:bg-[#006d70] shadow-sm shadow-teal-700/20 flex items-center gap-1.5 transition-all"
            >
              <Save className="w-4 h-4" />
              <span>{s.isSubmitting ? 'Đang lưu...' : 'Lưu thay đổi'}</span>
            </button>
          </div>
        </form>

        {s.showRevokeConfirmModal && (
          <div
            className="fixed inset-0 z-[140] bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4"
            onClick={() => s.setShowRevokeConfirmModal(false)}
          >
            <div
              role="dialog"
              data-testid="profile-revoke-confirm-modal"
              className="w-full max-w-md bg-white rounded-2xl border border-slate-200 shadow-2xl p-5 space-y-4 animate-in fade-in zoom-in-95 duration-150"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="flex items-start gap-3">
                <div className="w-10 h-10 rounded-xl bg-rose-50 border border-rose-200 flex items-center justify-center text-rose-600 shrink-0">
                  <LogOut className="w-5 h-5" />
                </div>
                <div className="space-y-1">
                  <h4 className="text-sm font-bold text-slate-900">
                    Đăng xuất khỏi tất cả thiết bị khác?
                  </h4>
                  <p className="text-xs text-slate-600 leading-relaxed">
                    Phiên đăng nhập trên thiết bị hiện tại vẫn được giữ nguyên. Toàn bộ phiên trên điện thoại, máy tính bảng hoặc trình duyệt khác sẽ bị thu hồi ngay lập tức.
                  </p>
                </div>
              </div>
              <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100">
                <button
                  type="button"
                  data-testid="profile-revoke-cancel-btn"
                  onClick={() => s.setShowRevokeConfirmModal(false)}
                  className="px-3.5 py-2 rounded-xl text-xs font-semibold text-slate-600 bg-slate-100 hover:bg-slate-200 transition-colors cursor-pointer"
                >
                  Hủy
                </button>
                <button
                  type="button"
                  data-testid="profile-revoke-confirm-btn"
                  onClick={() => void s.confirmRevokeOtherSessions()}
                  className="px-4 py-2 rounded-xl text-xs font-bold text-white bg-rose-600 hover:bg-rose-700 transition-colors cursor-pointer"
                >
                  Xác nhận đăng xuất
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

export default UserProfileModal;
