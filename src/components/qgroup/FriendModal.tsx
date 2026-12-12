import React, { useMemo } from 'react';
import {
  UserPlus,
  X,
  Search,
  Sparkles,
  Check,
  Clock,
  CheckCircle2,
  AlertCircle,
  Plus,
} from 'lucide-react';
import { isExcludedAdminAccount } from './chatUtils';
import { UserAvatar } from '../common/UserAvatar';

interface FriendModalProps {
  isOpen: boolean;
  onClose: () => void;
  friendEmailInput: string;
  onFriendEmailInputChange: (val: string) => void;
  onFriendLookup: (val: string) => Promise<void>;
  friendLookupStatus: 'idle' | 'searching' | 'found' | 'not_found';
  friendLookedUpUser: any;
  onClearLookedUpUser: () => void;
  selectedFriendsToInvite: Array<{ email: string; fullName: string; academicTitle?: string }>;
  setSelectedFriendsToInvite: React.Dispatch<
    React.SetStateAction<Array<{ email: string; fullName: string; academicTitle?: string }>>
  >;
  suggestedFriendsDropdown: Array<{ email: string; name: string; title?: string; dept?: string }>;
  filteredColleaguesForFriend: Array<{ email: string; name: string; title?: string; dept?: string }>;
  getFriendshipState: (email: string) => any;
  onQueueFriendInvite: (user: any) => void;
  onSendFriendRequest: (email?: string) => Promise<void>;
  onAcceptFriendRequest: (req: any) => Promise<void>;
  onBatchSendFriendRequests: () => Promise<void>;
  initials: (name?: string) => string;
  isStudent?: boolean;
}

export const FriendModal: React.FC<FriendModalProps> = ({
  isOpen,
  onClose,
  friendEmailInput,
  onFriendEmailInputChange,
  onFriendLookup,
  friendLookupStatus,
  friendLookedUpUser,
  onClearLookedUpUser,
  selectedFriendsToInvite,
  setSelectedFriendsToInvite,
  suggestedFriendsDropdown,
  filteredColleaguesForFriend,
  getFriendshipState,
  onQueueFriendInvite,
  onSendFriendRequest,
  onAcceptFriendRequest,
  onBatchSendFriendRequests,
  initials,
  isStudent = false,
}) => {
  const safeColleagues = useMemo(() => {
    return (filteredColleaguesForFriend || []).filter(
      (f) => !isExcludedAdminAccount(f.email, f.name, f.title)
    );
  }, [filteredColleaguesForFriend]);

  const safeDropdown = useMemo(() => {
    return (suggestedFriendsDropdown || []).filter(
      (sug) => !isExcludedAdminAccount(sug.email, sug.name, sug.title)
    );
  }, [suggestedFriendsDropdown]);

  if (!isOpen) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/40 backdrop-blur-xs animate-fade-in"
      onClick={onClose}
    >
      <div
        className="bg-white rounded-2xl shadow-2xl max-w-xl sm:max-w-xl lg:max-w-2xl w-full h-[580px] max-h-[85vh] border border-slate-200 overflow-hidden flex flex-col"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Modal Header */}
        <div className="px-5 py-4 border-b border-slate-100 flex items-center justify-between shrink-0">
          <div>
            <h3 className="font-bold text-base text-slate-900 flex items-center gap-1.5">
              <UserPlus className="w-4 h-4 text-[#008689]" />
              <span>{isStudent ? 'Tìm & Kết nối Bạn học / Giảng viên' : 'Thêm Đồng Nghiệp Mới'}</span>
            </h3>
            <p className="text-xs text-slate-400 mt-0.5">
              {isStudent
                ? 'Gợi ý bạn cùng lớp, giảng viên hoặc nhập email để nhắn tin 1-1'
                : 'Gợi ý giảng viên, đồng nghiệp hoặc nhập email để gửi lời mời kết nối học thuật'}
            </p>
          </div>
          <button
            data-testid="qgroup-friend-modal-close-btn"
            type="button"
            onClick={onClose}
            className="p-1 rounded-lg text-slate-400 hover:text-slate-600 hover:bg-slate-100 transition-colors cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Modal Body */}
        <div className="p-5 flex-1 min-h-0 flex flex-col gap-3.5 overflow-hidden">
          {/* CHIPS TRAY: DANH SÁCH ĐỒNG NGHIỆP ĐÃ CHỌN ĐỂ KẾT BẠN */}
          {selectedFriendsToInvite.length > 0 && (
            <div className="space-y-1.5 p-3 bg-teal-50/50 border border-teal-200/80 rounded-xl shrink-0">
              <div className="flex items-center justify-between text-[11px] font-semibold text-slate-700">
                <span className="flex items-center gap-1.5 text-teal-900 font-bold">
                  <UserPlus className="w-3.5 h-3.5 text-[#008689]" />
                  <span>
                    Đã chọn ({selectedFriendsToInvite.length} {isStudent ? 'người' : 'đồng nghiệp'}):
                  </span>
                </span>
                <button
                  data-testid="qgroup-friend-clear-selected-btn"
                  type="button"
                  onClick={() => setSelectedFriendsToInvite([])}
                  className="text-[10px] text-rose-600 hover:text-rose-700 font-medium cursor-pointer"
                >
                  Xóa tất cả
                </button>
              </div>
              <div className="flex flex-wrap gap-1.5 max-h-24 overflow-y-auto pr-1">
                {selectedFriendsToInvite.map((m) => (
                  <span
                    key={m.email}
                    className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-white text-[#008689] border border-teal-300 text-xs font-semibold shadow-2xs animate-scale-up"
                  >
                    <UserAvatar
                      name={m.fullName}
                      email={m.email}
                      size="xs"
                      rounded="rounded-full"
                      className="w-4 h-4 text-[9px] shrink-0"
                    />
                    <span className="truncate max-w-[140px]">{m.fullName}</span>
                    {m.academicTitle && (
                      <span className="text-[9px] font-normal text-teal-700 shrink-0">({m.academicTitle})</span>
                    )}
                    <button
                      data-testid={`qgroup-friend-remove-selected-btn-${m.email}`}
                      type="button"
                      onClick={() => setSelectedFriendsToInvite((prev) => prev.filter((x) => x.email !== m.email))}
                      className="hover:text-rose-600 transition-colors p-0.5 rounded cursor-pointer shrink-0"
                    >
                      <X className="w-3 h-3" />
                    </button>
                  </span>
                ))}
              </div>
            </div>
          )}

          <div className="space-y-1.5 shrink-0">
            <label className="text-xs font-semibold text-slate-700 flex items-center justify-between">
              <span>{isStudent ? 'Tìm kiếm bạn học hoặc nhập email:' : 'Tìm kiếm đồng nghiệp hoặc nhập email:'}</span>
              <span className="text-[10px] text-slate-400 font-normal">Gõ @ để gợi ý tài khoản</span>
            </label>
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                data-testid="qgroup-friend-search-input"
                type="text"
                value={friendEmailInput}
                onChange={(e) => {
                  const val = e.target.value;
                  onFriendEmailInputChange(val);
                  void onFriendLookup(val);
                }}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') {
                    e.preventDefault();
                    if (friendLookupStatus === 'found' && friendLookedUpUser) {
                      onQueueFriendInvite(friendLookedUpUser);
                    } else if (safeDropdown.length > 0) {
                      const topUser = safeDropdown[0];
                      onFriendEmailInputChange(topUser.email);
                      void onFriendLookup(topUser.email);
                    } else if (/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(friendEmailInput.trim())) {
                      void onSendFriendRequest();
                    } else if (friendEmailInput.trim()) {
                      void onFriendLookup(friendEmailInput);
                    }
                  }
                }}
                placeholder={isStudent ? 'Nhập tên hoặc email bạn học cùng hệ thống...' : 'Gõ @đồng nghiệp hoặc nhập email giảng viên...'}
                className="w-full pl-10 pr-14 py-2.5 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-900 outline-none focus:bg-white focus:border-[#008689] focus:ring-1 focus:ring-[#008689] transition-colors font-medium"
                autoFocus
              />
              {friendLookupStatus === 'searching' && (
                <div className="absolute right-8 top-1/2 -translate-y-1/2">
                  <span className="w-3.5 h-3.5 border-2 border-teal-600 border-t-transparent rounded-full animate-spin inline-block" />
                </div>
              )}
              {friendEmailInput && (
                <button
                  data-testid="qgroup-friend-clear-search-btn"
                  type="button"
                  onClick={onClearLookedUpUser}
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 p-0.5 rounded text-slate-400 hover:text-slate-600"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              )}
            </div>
          </div>

          <div className="flex-1 min-h-0 overflow-y-auto [scrollbar-gutter:stable] pr-1 space-y-3">
              {/* AUTOCOMPLETE DROPDOWN GỢI Ý TỨC THÌ KHI GÕ TỪ KHÓA */}
              {safeDropdown.length > 0 && !friendLookedUpUser && (
                <div className="bg-white rounded-xl shadow-sm border border-teal-200/90 overflow-hidden divide-y divide-slate-100">
                  <div className="px-3 py-1.5 bg-gradient-to-r from-teal-50 to-emerald-50/50 text-[10px] font-bold text-teal-800 uppercase tracking-wider flex items-center justify-between border-b border-teal-100">
                    <span className="flex items-center gap-1.5">
                      <Sparkles className="w-3 h-3 text-[#008689]" />
                      <span>Gợi ý đồng nghiệp phù hợp ({safeDropdown.length})</span>
                    </span>
                    <span className="text-[9px] font-normal text-teal-600">Nhấp để chọn nhanh</span>
                  </div>
                  <div className="max-h-52 overflow-y-auto divide-y divide-slate-50">
                    {safeDropdown.map((sug) => {
                      const state = getFriendshipState(sug.email);
                      return (
                        <div
                          key={sug.email}
                          onClick={() => {
                            onFriendEmailInputChange(sug.email);
                            void onFriendLookup(sug.email);
                          }}
                          className="p-2.5 hover:bg-teal-50/70 flex items-center justify-between gap-3 cursor-pointer transition-colors group"
                        >
                          <div className="flex items-center gap-2.5 min-w-0 flex-1">
                            <UserAvatar
                              name={sug.name}
                              email={sug.email}
                              size="sm"
                              rounded="rounded-lg"
                              className="w-8 h-8 text-xs shrink-0"
                            />
                            <div className="min-w-0 flex-1">
                              <div className="flex items-center gap-1.5">
                                <span className="font-bold text-xs text-slate-800 truncate">{sug.name}</span>
                                {sug.title && (
                                  <span className="px-1.5 py-0.2 rounded text-[9px] font-bold bg-white text-slate-600 border border-slate-200 shrink-0">
                                    {sug.title}
                                  </span>
                                )}
                              </div>
                              <p className="text-[11px] text-teal-700 truncate font-mono font-medium">{sug.email}</p>
                              {sug.dept && (
                                <p className="text-[10px] text-slate-400 truncate">{sug.dept}</p>
                              )}
                            </div>
                          </div>
                          <div className="shrink-0 flex items-center gap-1.5">
                            {state.type === 'friend' && (
                              <span className="text-[10px] font-semibold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded-md border border-emerald-200 flex items-center gap-1">
                                <Check className="w-3 h-3 text-emerald-600" />
                                <span>Bạn bè</span>
                              </span>
                            )}
                            {state.type === 'sent_pending' && (
                              <span className="text-[10px] font-semibold text-amber-700 bg-amber-50 px-2 py-0.5 rounded-md border border-amber-200 flex items-center gap-1">
                                <Clock className="w-3 h-3 text-amber-600" />
                                <span>Đang chờ</span>
                              </span>
                            )}
                            {state.type === 'none' && (
                              <span className="text-[10px] font-semibold text-[#008689] bg-teal-50 group-hover:bg-[#008689] group-hover:text-white px-2.5 py-1 rounded-lg border border-teal-200 transition-colors flex items-center gap-1">
                                <UserPlus className="w-3 h-3" />
                                <span>Chọn</span>
                              </span>
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}

          {/* THẺ TÀI KHOẢN (NẾU NGƯỜI ĐÓ ĐÃ ĐĂNG KÝ TÀI KHOẢN) */}
          {friendLookupStatus === 'found' && friendLookedUpUser && (() => {
            const cardState = getFriendshipState(friendLookedUpUser.email);
            return (
              <div className="p-3.5 rounded-xl border border-emerald-200 bg-emerald-50/40 space-y-2.5">
                <div className="flex items-center gap-3">
                  <UserAvatar
                    name={friendLookedUpUser.fullName}
                    email={friendLookedUpUser.email}
                    size="md"
                    rounded="rounded-xl"
                    className="w-10 h-10 shrink-0 shadow-2xs"
                  />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-1.5">
                      <span className="font-bold text-xs text-slate-900 truncate">{friendLookedUpUser.fullName}</span>
                      {friendLookedUpUser.academicTitle && (
                        <span className="px-1.5 py-0.2 rounded text-[9px] font-bold bg-white text-slate-700 border border-slate-200 shrink-0">
                          {friendLookedUpUser.academicTitle}
                        </span>
                      )}
                    </div>
                    <p className="text-[11px] text-slate-500 truncate">{friendLookedUpUser.email}</p>
                    <p className="text-[10px] text-slate-400 truncate">{friendLookedUpUser.department || 'Khoa Công nghệ Thông tin'}</p>
                  </div>
                </div>

                <div className="pt-2 border-t border-emerald-200/60 flex items-center justify-between gap-2 text-xs">
                  <span className="text-[10px] text-emerald-700 font-semibold flex items-center gap-1">
                    <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                    <span>Tài khoản đã kích hoạt hệ thống</span>
                  </span>
                  <div className="flex items-center gap-2">
                    {cardState.type === 'self' && (
                      <span className="text-xs text-slate-400 italic">Tài khoản của bạn</span>
                    )}
                    {cardState.type === 'friend' && (
                      <span className="px-3 py-1.5 rounded-lg bg-emerald-100 text-emerald-800 font-semibold text-xs flex items-center gap-1.5 border border-emerald-300">
                        <Check className="w-3.5 h-3.5 text-emerald-600" />
                        <span>Đã là bạn bè</span>
                      </span>
                    )}
                    {cardState.type === 'sent_pending' && (
                      <span className="px-3 py-1.5 rounded-lg bg-amber-100 text-amber-800 font-semibold text-xs flex items-center gap-1.5 border border-amber-300">
                        <Clock className="w-3.5 h-3.5 text-amber-600" />
                        <span>Đang chờ duyệt</span>
                      </span>
                    )}
                    {cardState.type === 'received_pending' && (
                      <button
                        data-testid="qgroup-friend-lookedup-accept-btn"
                        type="button"
                        onClick={() => void onAcceptFriendRequest(cardState.req)}
                        className="px-3.5 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-semibold text-xs shadow-xs cursor-pointer transition-colors flex items-center gap-1.5"
                      >
                        <Check className="w-3.5 h-3.5" />
                        <span>Chấp nhận kết bạn</span>
                      </button>
                    )}
                    {cardState.type === 'none' && (() => {
                      const isSelected = selectedFriendsToInvite.some(
                        (m) => m.email.toLowerCase() === friendLookedUpUser.email.toLowerCase()
                      );
                      return (
                        <div className="flex items-center gap-1.5 shrink-0">
                          {isSelected ? (
                            <button
                              data-testid="qgroup-friend-lookedup-deselect-btn"
                              type="button"
                              onClick={() =>
                                setSelectedFriendsToInvite((prev) =>
                                  prev.filter((x) => x.email.toLowerCase() !== friendLookedUpUser.email.toLowerCase())
                                )
                              }
                              className="px-2.5 py-1.5 rounded-lg bg-[#008689] text-white font-semibold text-xs flex items-center gap-1 shadow-2xs cursor-pointer transition-colors"
                              title="Đã chọn (Bấm để hủy chọn)"
                            >
                              <Check className="w-3.5 h-3.5" />
                              <span>Đã chọn</span>
                            </button>
                          ) : (
                            <button
                              data-testid="qgroup-friend-lookedup-queue-btn"
                              type="button"
                              onClick={() => onQueueFriendInvite(friendLookedUpUser)}
                              className="w-8 h-8 rounded-lg border border-slate-300 text-slate-600 hover:text-[#008689] hover:border-[#008689] hover:bg-teal-50 flex items-center justify-center transition-all cursor-pointer"
                              title="Chọn để gửi lời mời hàng loạt"
                            >
                              <Plus className="w-4 h-4" />
                            </button>
                          )}
                          <button
                            data-testid="qgroup-friend-lookedup-add-btn"
                            type="button"
                            onClick={() => void onSendFriendRequest(friendLookedUpUser.email)}
                            className="px-3 py-1.5 rounded-lg bg-[#008689] hover:bg-[#007073] text-white font-semibold text-xs shadow-xs cursor-pointer transition-colors flex items-center gap-1.5"
                          >
                            <UserPlus className="w-3.5 h-3.5" />
                            <span>Kết bạn</span>
                          </button>
                        </div>
                      );
                    })()}
                  </div>
                </div>
              </div>
            );
          })()}

          {/* CẢNH BÁO TÀI KHOẢN CHƯA ĐĂNG KÝ / KHÔNG TỒN TẠI (CHỈ KHI ĐÃ NHẬP ĐẦY ĐỦ DOMAIN EMAIL) */}
          {friendLookupStatus === 'not_found' && /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(friendEmailInput.trim()) && (
            <div className="p-3.5 rounded-xl border border-rose-200 bg-rose-50/50 flex items-start gap-3 animate-fade-in">
              <AlertCircle className="w-5 h-5 text-rose-500 shrink-0 mt-0.5" />
              <div className="min-w-0 text-xs text-rose-800 space-y-1">
                <p className="font-bold">Người dùng không tồn tại trên hệ thống</p>
                <p className="text-[11px] text-rose-600 leading-relaxed">
                  Địa chỉ email <strong>{friendEmailInput}</strong> chưa được dùng để đăng ký tài khoản QuizGen AI. Thầy/Cô vui lòng kiểm tra lại địa chỉ email hoặc mời đồng nghiệp đăng ký trước khi kết nối học thuật.
                </p>
              </div>
            </div>
          )}

          {/* MỤC GỢI Ý ĐỒNG NGHIỆP: KẾT NỐI 1-CHẠM */}
          <div className="space-y-2 pt-1">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                {isStudent ? `Bạn học & Giảng viên trong lớp (${safeColleagues.length})` : `Gợi ý Đồng nghiệp & Giảng viên (${safeColleagues.length})`}
              </span>
              <span className="text-[10px] text-slate-400">Kết nối 1-chạm</span>
            </div>

            <div className="space-y-1.5">
              {safeColleagues.length === 0 ? (
                <p className="text-center text-xs text-slate-400 py-3 italic">
                  {isStudent ? 'Chưa có gợi ý bạn học / giảng viên nào trong lớp' : 'Không tìm thấy đồng nghiệp phù hợp'}
                </p>
              ) : (
                safeColleagues.map((f) => {
                  const state = getFriendshipState(f.email);
                  const isSelected = selectedFriendsToInvite.some(
                    (m) => m.email.toLowerCase() === f.email.toLowerCase()
                  );
                  return (
                    <div
                      key={f.email}
                      className={`p-2.5 rounded-xl border flex items-center justify-between gap-2.5 transition-colors ${
                        isSelected
                          ? 'bg-teal-50/60 border-teal-300'
                          : 'bg-slate-50 hover:bg-slate-100/80 border-slate-200/80'
                      }`}
                    >
                      <div className="flex items-center gap-2.5 min-w-0 flex-1">
                        <UserAvatar
                          name={f.name}
                          email={f.email}
                          size="sm"
                          rounded="rounded-lg"
                          className="w-8 h-8 text-xs shrink-0"
                        />
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-1.5">
                            <span className="font-bold text-xs text-slate-800 truncate">{f.name}</span>
                            {f.title && (
                              <span className="px-1.5 py-0.2 rounded text-[9px] font-bold bg-white text-slate-600 border border-slate-200 shrink-0">
                                {f.title}
                              </span>
                            )}
                          </div>
                          <p className="text-[11px] text-slate-400 truncate" title={f.email}>{f.email}</p>
                          {f.dept && (
                            <p className="text-[10px] text-slate-400 truncate">{f.dept}</p>
                          )}
                        </div>
                      </div>

                      {state.type === 'self' && (
                        <span className="text-[10px] text-slate-400 italic">Bạn</span>
                      )}
                      {state.type === 'friend' && (
                        <span className="px-2.5 py-1 rounded-lg bg-emerald-50 text-emerald-700 font-semibold text-[10px] flex items-center gap-1 shrink-0 border border-emerald-200">
                          <Check className="w-3 h-3 text-emerald-600" />
                          <span>Đã là bạn bè</span>
                        </span>
                      )}
                      {state.type === 'sent_pending' && (
                        <span className="px-2.5 py-1 rounded-lg bg-amber-50 text-amber-700 font-semibold text-[10px] flex items-center gap-1 shrink-0 border border-amber-200">
                          <Clock className="w-3 h-3 text-amber-600" />
                          <span>Đang chờ duyệt</span>
                        </span>
                      )}
                      {state.type === 'received_pending' && (
                        <button
                          data-testid={`qgroup-friend-colleague-accept-btn-${f.email}`}
                          type="button"
                          onClick={() => void onAcceptFriendRequest(state.req)}
                          className="px-2.5 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-semibold text-xs shadow-2xs flex items-center gap-1 cursor-pointer transition-colors shrink-0"
                          title="Chấp nhận lời mời kết bạn từ đồng nghiệp"
                        >
                          <Check className="w-3 h-3" />
                          <span>Chấp nhận</span>
                        </button>
                      )}
                      {state.type === 'none' && (
                        <div className="flex items-center gap-1.5 shrink-0">
                          {isSelected ? (
                            <button
                              data-testid={`qgroup-friend-colleague-deselect-btn-${f.email}`}
                              type="button"
                              onClick={() =>
                                setSelectedFriendsToInvite((prev) =>
                                  prev.filter((x) => x.email.toLowerCase() !== f.email.toLowerCase())
                                )
                              }
                              className="px-2.5 py-1.5 rounded-lg bg-[#008689] text-white font-semibold text-xs flex items-center gap-1 shadow-2xs cursor-pointer transition-colors"
                              title="Đã chọn (Bấm để hủy chọn)"
                            >
                              <Check className="w-3.5 h-3.5" />
                              <span>Đã chọn</span>
                            </button>
                          ) : (
                            <button
                              data-testid={`qgroup-friend-colleague-queue-btn-${f.email}`}
                              type="button"
                              onClick={() => onQueueFriendInvite(f)}
                              className="w-8 h-8 rounded-lg border border-slate-300 text-slate-600 hover:text-[#008689] hover:border-[#008689] hover:bg-teal-50 flex items-center justify-center transition-all cursor-pointer"
                              title="Chọn vào danh sách gửi lời mời hàng loạt"
                            >
                              <Plus className="w-4 h-4" />
                            </button>
                          )}
                          <button
                            data-testid={`qgroup-friend-colleague-add-btn-${f.email}`}
                            type="button"
                            onClick={() => void onSendFriendRequest(f.email)}
                            className="px-3 py-1.5 rounded-lg bg-[#008689] hover:bg-[#007073] text-white font-semibold text-xs shadow-2xs flex items-center gap-1.5 cursor-pointer transition-colors"
                            title="Gửi lời mời kết nối học thuật 1-1"
                          >
                            <UserPlus className="w-3.5 h-3.5" />
                            <span>Kết bạn</span>
                          </button>
                        </div>
                      )}
                    </div>
                  );
                })
              )}
            </div>
          </div>
          </div>
        </div>

        {/* Modal Footer */}
        <div className="px-5 py-3 bg-slate-50 border-t border-slate-100 flex items-center justify-between gap-2 text-xs">
          <div>
            {selectedFriendsToInvite.length > 0 && (
              <span className="text-[11px] text-teal-800 font-bold">
                Đã chọn {selectedFriendsToInvite.length} đồng nghiệp
              </span>
            )}
          </div>
          <div className="flex items-center gap-2">
            <button
              data-testid="qgroup-friend-modal-cancel-btn"
              type="button"
              onClick={onClose}
              className="px-4 py-2 rounded-lg bg-white border border-slate-200 hover:bg-slate-100 text-slate-700 font-semibold cursor-pointer transition-colors"
            >
              Đóng
            </button>
            {selectedFriendsToInvite.length > 0 && (
              <button
                data-testid="qgroup-friend-batch-send-btn"
                type="button"
                onClick={() => void onBatchSendFriendRequests()}
                className="px-4 py-2 rounded-lg bg-[#008689] hover:bg-[#007073] text-white font-semibold text-xs cursor-pointer transition-colors flex items-center gap-1.5 shadow-xs"
                title="Gửi lời mời kết bạn tới tất cả đồng nghiệp đã chọn"
              >
                <UserPlus className="w-3.5 h-3.5" />
                <span>Gửi lời mời tất cả ({selectedFriendsToInvite.length})</span>
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
