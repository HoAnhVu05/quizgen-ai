import React, { useEffect, useState } from 'react';
import {
  UserPlus,
  X,
  Search,
  CheckCircle2,
  Clock,
  AlertCircle,
  Loader2,
  Plus,
} from 'lucide-react';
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
  onSendFriendRequest: (email?: string) => Promise<void | boolean>;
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
  const [sendingEmails, setSendingEmails] = useState<Set<string>>(() => new Set());
  const [optimisticSentEmails, setOptimisticSentEmails] = useState<Set<string>>(() => new Set());

  useEffect(() => {
    if (!isOpen) {
      setSendingEmails(new Set());
      setOptimisticSentEmails(new Set());
    }
  }, [isOpen]);

  const handleAddSingleFriend = async (rawEmail?: string) => {
    const em = String(rawEmail || '').trim().toLowerCase();
    if (!em || sendingEmails.has(em) || optimisticSentEmails.has(em)) return;
    setSendingEmails((prev) => new Set(prev).add(em));
    try {
      const result = await onSendFriendRequest(em);
      if (result !== false) setOptimisticSentEmails((prev) => new Set(prev).add(em));
    } catch {
      setOptimisticSentEmails((prev) => { const n = new Set(prev); n.delete(em); return n; });
    } finally {
      setSendingEmails((prev) => { const n = new Set(prev); n.delete(em); return n; });
    }
  };

  if (!isOpen) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/40 backdrop-blur-sm animate-fade-in"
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
                ? 'Nhập chính xác địa chỉ email bạn học hoặc giảng viên để gửi lời mời kết nối'
                : 'Nhập chính xác địa chỉ email đồng nghiệp hoặc giảng viên để gửi lời mời kết nối'}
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
                    className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-white text-[#008689] border border-teal-300 text-xs font-semibold shadow-sm animate-scale-up"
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
              <span>Nhập chính xác địa chỉ email:</span>
              <span className="text-[10px] text-slate-400 font-normal">Bảo vệ quyền riêng tư</span>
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
                    } else if (/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(friendEmailInput.trim())) {
                      void onSendFriendRequest();
                    }
                  }
                }}
                placeholder="Nhập chính xác địa chỉ email để tìm và kết bạn..."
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
                    className="w-10 h-10 shrink-0 shadow-sm"
                  />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-1.5">
                      <span className="font-bold text-xs text-slate-900 truncate">{friendLookedUpUser.fullName}</span>
                      {friendLookedUpUser.academicTitle && (
                        <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-white text-slate-700 border border-slate-200 shrink-0">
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
                        <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                        <span>Đã là bạn bè</span>
                      </span>
                    )}
                    {(cardState.type === 'sent_pending' ||
                      (cardState.type === 'none' && optimisticSentEmails.has(String(friendLookedUpUser.email || '').trim().toLowerCase()))) && (
                      <span className="px-3 py-1.5 rounded-lg bg-amber-100 text-amber-800 font-semibold text-xs flex items-center gap-1.5 border border-amber-300">
                        <Clock className="w-3.5 h-3.5 text-amber-600" />
                        <span>Đã gửi (Chờ duyệt)</span>
                      </span>
                    )}
                    {cardState.type === 'received_pending' && (
                      <button
                        data-testid="qgroup-friend-lookedup-accept-btn"
                        type="button"
                        onClick={() => void onAcceptFriendRequest(cardState.req)}
                        className="px-3.5 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-semibold text-xs shadow-sm cursor-pointer transition-colors flex items-center gap-1.5"
                      >
                        <CheckCircle2 className="w-3.5 h-3.5" />
                        <span>Chấp nhận kết bạn</span>
                      </button>
                    )}
                    {cardState.type === 'none' &&
                      !optimisticSentEmails.has(String(friendLookedUpUser.email || '').trim().toLowerCase()) && (() => {
                      const cleanTarget = String(friendLookedUpUser.email || '').trim().toLowerCase();
                      const isSending = sendingEmails.has(cleanTarget);
                      const isSelected = selectedFriendsToInvite.some(
                        (m) => m.email.toLowerCase() === cleanTarget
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
                              className="px-2.5 py-1.5 rounded-lg bg-[#008689] text-white font-semibold text-xs flex items-center gap-1 shadow-sm cursor-pointer transition-colors"
                              title="Đã chọn (Bấm để hủy chọn)"
                            >
                              <CheckCircle2 className="w-3.5 h-3.5" />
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
                            disabled={isSending}
                            onClick={() => void handleAddSingleFriend(friendLookedUpUser.email)}
                            className="px-3 py-1.5 rounded-lg bg-[#008689] hover:bg-[#007073] disabled:opacity-60 disabled:cursor-not-allowed text-white font-semibold text-xs shadow-sm cursor-pointer transition-colors flex items-center gap-1.5"
                          >
                            {isSending ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <UserPlus className="w-3.5 h-3.5" />}
                            <span>{isSending ? 'Đang gửi...' : 'Kết bạn'}</span>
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

          {/* HƯỚNG DẪN TÌM KIẾM RIÊNG TƯ */}
          {friendLookupStatus === 'idle' && (
            <div className="p-4 rounded-xl border border-slate-200 bg-slate-50/70 text-center space-y-1">
              <p className="text-xs font-semibold text-slate-700">
                Nhập chính xác 100% địa chỉ email để tìm người dùng
              </p>
              <p className="text-[11px] text-slate-500">
                Để bảo vệ quyền riêng tư, hệ thống không hiển thị gợi ý danh bạ người chưa kết bạn.
              </p>
            </div>
          )}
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
                className="px-4 py-2 rounded-lg bg-[#008689] hover:bg-[#007073] text-white font-semibold text-xs cursor-pointer transition-colors flex items-center gap-1.5 shadow-sm"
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
