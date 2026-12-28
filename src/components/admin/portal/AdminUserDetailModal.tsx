import React from 'react';
import {
  FileText,
  Sparkles,
  Database,
  KeyRound,
  X,
  Crown,
  Cpu,
  UserCheck,
  ShieldCheck,
  Terminal,
} from 'lucide-react';
import { UserProfile } from '../../../types';
import { AdminUserTokenPanel, AdminUserPermissionsPanel } from '..';
import { AdminUserDetailSections } from './AdminUserDetailSections';
import type { UserDetailsTabId } from './useAdminUserActions';

interface AdminUserDetailModalProps {
  details: any | null;
  currentUser: UserProfile | null;
  userDetailsTab: UserDetailsTabId;
  setUserDetailsTab: (tab: UserDetailsTabId) => void;
  onClose: () => void;
  onRevokeSingleSession: (userId: string, tokenId: string) => void;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
}

export const AdminUserDetailModal: React.FC<AdminUserDetailModalProps> = ({
  details,
  currentUser,
  userDetailsTab,
  setUserDetailsTab,
  onClose,
  onRevokeSingleSession,
  onShowToast,
}) => {
  if (!details) return null;

  return (
    <div className="fixed inset-0 z-[60] bg-slate-900/60 backdrop-blur-md flex items-center justify-center p-2 sm:p-5">
      <div className="bg-white border border-slate-200/90 rounded-2xl sm:rounded-3xl w-full max-w-6xl h-[92vh] sm:h-[88vh] flex flex-col shadow-2xl overflow-hidden animate-in fade-in zoom-in-95 duration-150">
        {/* Compact Executive Top Header */}
        <div className="px-4 sm:px-6 py-3.5 sm:py-4 border-b border-slate-100 bg-slate-50/80 shrink-0 space-y-2.5">
          <div className="flex items-start sm:items-center justify-between gap-2.5">
            <div className="flex items-start sm:items-center gap-3 min-w-0 flex-1">
              <div className="w-10 h-10 sm:w-11 sm:h-11 rounded-2xl bg-gradient-to-br from-[#008689] to-[#006f72] text-white flex items-center justify-center font-black text-sm sm:text-base shadow-sm shrink-0">
                {details.user.fullName ? details.user.fullName.slice(0, 2).toUpperCase() : 'ND'}
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-1.5 sm:gap-2">
                  <h2 className="text-sm sm:text-base font-extrabold text-slate-900 break-words">
                    {details.user.academicTitle ? `${details.user.academicTitle} ` : ''}
                    {details.user.fullName}
                  </h2>
                  <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full whitespace-nowrap ${
                    details.user.role === 'admin'
                      ? 'bg-rose-50 text-[#da1c2d] border border-rose-200'
                      : details.user.role === 'head_of_department'
                      ? 'bg-indigo-50 text-indigo-700 border border-indigo-200'
                      : 'bg-teal-50 text-[#008689] border border-teal-200'
                  }`}>
                    {details.user.roleLabel}
                  </span>
                  <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full whitespace-nowrap ${
                    details.user.status === 'deleted'
                      ? 'bg-amber-50 text-amber-800 border border-amber-200'
                      : details.user.status === 'locked'
                      ? 'bg-rose-50 text-[#da1c2d] border border-rose-200'
                      : (details.user.status === 'pending_approval' || details.user.verificationStatus === 'pending')
                      ? 'bg-sky-50 text-sky-700 border border-sky-200'
                      : (details.user.status === 'rejected' || details.user.verificationStatus === 'rejected')
                      ? 'bg-rose-50 text-rose-700 border border-rose-200'
                      : 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                  }`}>
                    {details.user.status === 'deleted'
                      ? 'Đã xóa (Thùng rác)'
                      : details.user.status === 'locked'
                      ? 'Bị khóa'
                      : (details.user.status === 'pending_approval' || details.user.verificationStatus === 'pending')
                      ? 'Chờ duyệt GV'
                      : (details.user.status === 'rejected' || details.user.verificationStatus === 'rejected')
                      ? 'Từ chối'
                      : 'Hoạt động'}
                  </span>
                </div>
                <p className="text-[11px] sm:text-xs text-slate-500 font-mono mt-0.5 break-all sm:truncate">
                  {details.user.email} • ID: {details.user.id}
                  {details.user.department ? ` • ${details.user.department}` : ''}
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2 shrink-0">
              <div className="hidden lg:flex items-center gap-1.5 text-xs">
                <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-xl bg-white border border-slate-200 text-slate-700 font-semibold shadow-sm">
                  <FileText className="w-3.5 h-3.5 text-[#008689]" />
                  <span>{details.stats.totalDocuments} files</span>
                </span>
                <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-xl bg-white border border-slate-200 text-slate-700 font-semibold shadow-sm">
                  <Sparkles className="w-3.5 h-3.5 text-amber-500" />
                  <span>{details.stats.totalQuestions} câu hỏi</span>
                </span>
                <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-xl bg-white border border-slate-200 text-slate-700 font-semibold shadow-sm">
                  <Database className="w-3.5 h-3.5 text-indigo-600" />
                  <span>{details.stats.totalExams} bộ đề</span>
                </span>
                <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-xl bg-white border border-slate-200 text-slate-700 font-semibold shadow-sm">
                  <KeyRound className="w-3.5 h-3.5 text-rose-500" />
                  <span>{details.stats.totalLogins} lượt</span>
                </span>
              </div>

              <button
                type="button"
                data-testid="admin-user-details-close-btn"
                onClick={onClose}
                className="p-1.5 rounded-xl text-slate-400 hover:text-slate-700 hover:bg-slate-200/60 transition-colors cursor-pointer"
                title="Đóng cửa sổ"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
          </div>

          <div className="flex lg:hidden flex-wrap items-center gap-1.5 text-[11px]">
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-lg bg-white border border-slate-200 text-slate-700 font-semibold">
              <FileText className="w-3 h-3 text-[#008689]" />
              <span>{details.stats.totalDocuments} TL</span>
            </span>
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-lg bg-white border border-slate-200 text-slate-700 font-semibold">
              <Sparkles className="w-3 h-3 text-amber-500" />
              <span>{details.stats.totalQuestions} câu</span>
            </span>
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-lg bg-white border border-slate-200 text-slate-700 font-semibold">
              <Database className="w-3 h-3 text-indigo-600" />
              <span>{details.stats.totalExams} đề</span>
            </span>
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-lg bg-white border border-slate-200 text-slate-700 font-semibold">
              <KeyRound className="w-3 h-3 text-rose-500" />
              <span>{details.stats.totalLogins} phiên</span>
            </span>
          </div>
        </div>

        {/* Main Responsive Body */}
        <div className="flex-1 flex flex-col md:flex-row min-h-0 overflow-hidden">
          <div className="w-full md:w-64 shrink-0 bg-slate-50/80 border-b md:border-b-0 md:border-r border-slate-200/80 px-3 py-2.5 md:p-3.5 flex md:flex-col md:justify-between overflow-x-auto md:overflow-y-auto">
            <div className="flex md:flex-col gap-1.5 md:gap-1 md:space-y-0.5 w-max md:w-full">
              <span className="hidden md:block text-[10px] font-extrabold uppercase tracking-wider text-slate-400 px-3 mb-1.5">
                Hồ sơ &amp; Hoạt động
              </span>
              {[
                { id: 'subscriptions', label: 'Gói Cước & Thanh Toán', icon: Crown, count: details.payments?.length ?? 0, highlight: true },
                { id: 'tokens', label: 'Quản Lý Token AI', icon: Cpu, count: null, highlight: true },
                { id: 'overview', label: 'Hồ Sơ Học Thuật', icon: UserCheck, count: null },
                { id: 'permissions', label: 'Quyền Riêng & Quota', icon: ShieldCheck, count: null },
                { id: 'documents', label: 'Tài Liệu Giáo Trình', icon: FileText, count: details.documents.length },
                { id: 'questions', label: 'Ngân Hàng Câu Hỏi', icon: Sparkles, count: details.questions.length },
                { id: 'exams', label: 'Lịch Sử In & Xuất Đề', icon: Database, count: details.exams.length },
                { id: 'logins', label: 'Phiên Đăng Nhập', icon: KeyRound, count: details.loginHistory.length },
                { id: 'audits', label: 'Nhật Ký An Ninh', icon: Terminal, count: details.auditLogs.length },
              ].map((t) => {
                const Icon = t.icon;
                const isActive = userDetailsTab === t.id;
                return (
                  <button
                    type="button"
                    key={t.id}
                    data-testid={`admin-user-details-tab-${t.id}-btn`}
                    onClick={() => setUserDetailsTab(t.id as UserDetailsTabId)}
                    className={`shrink-0 md:w-full flex items-center justify-between gap-2 px-3 md:px-3.5 py-2 md:py-2.5 rounded-xl text-xs font-bold transition-all text-left whitespace-nowrap cursor-pointer ${
                      isActive
                        ? 'bg-[#008689] text-white shadow-sm'
                        : 'text-slate-600 bg-white md:bg-transparent border md:border-0 border-slate-200/80 hover:text-slate-900 hover:bg-slate-200/60'
                    }`}
                  >
                    <div className="flex items-center gap-2 min-w-0">
                      <Icon className={`w-3.5 h-3.5 md:w-4 md:h-4 shrink-0 ${isActive ? 'text-white' : t.highlight ? 'text-amber-500' : 'text-slate-400'}`} />
                      <span className="truncate">{t.label}</span>
                    </div>
                    {t.count !== null && (
                      <span className={`text-[10px] px-1.5 md:px-2 py-0.5 rounded-full font-mono shrink-0 ${
                        isActive
                          ? 'bg-white/20 text-white font-bold'
                          : t.highlight
                          ? 'bg-amber-100 text-amber-800 font-bold'
                          : 'bg-slate-200/80 text-slate-600'
                      }`}>
                        {t.count}
                      </span>
                    )}
                  </button>
                );
              })}
            </div>

            <div className="hidden md:block pt-3 border-t border-slate-200/60 mt-3 text-[11px] text-slate-400 font-mono px-2">
              <span>PostgreSQL: auth • payment</span>
            </div>
          </div>

          <div className="flex-1 min-w-0 min-h-0 bg-white p-4 sm:p-6 overflow-y-auto space-y-5">
            {userDetailsTab === 'tokens' && (
              <AdminUserTokenPanel
                userId={details.user.id}
                userEmail={details.user.email}
                actorEmail={currentUser?.email}
                onShowToast={onShowToast}
              />
            )}

            {userDetailsTab === 'permissions' && (
              <AdminUserPermissionsPanel
                userId={details.user.id}
                userEmail={details.user.email}
                actorEmail={currentUser?.email}
                onSaved={(msg) => onShowToast('success', 'Lưu quyền riêng thành công', msg)}
              />
            )}

            <AdminUserDetailSections
              userDetailsTab={userDetailsTab}
              details={details}
              onRevokeSingleSession={onRevokeSingleSession}
            />
          </div>
        </div>

        {/* Modal Footer */}
        <div className="px-4 sm:px-6 py-3 border-t border-slate-100 bg-slate-50/80 flex flex-col-reverse sm:flex-row sm:items-center justify-between gap-2.5 shrink-0">
          <span className="text-[10px] sm:text-[11px] text-slate-400 font-mono leading-relaxed">
            PostgreSQL microservices: auth • payment • documents • exams • admin
          </span>
          <button
            type="button"
            data-testid="admin-user-details-footer-close-btn"
            onClick={onClose}
            className="w-full sm:w-auto shrink-0 whitespace-nowrap px-5 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-white font-bold text-xs transition-all shadow-sm cursor-pointer"
          >
            Đóng Cửa Sổ
          </button>
        </div>
      </div>
    </div>
  );
};
