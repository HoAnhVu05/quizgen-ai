import React, { useEffect, useState } from 'react';
import { Clock, Loader2, UserCheck, UserPlus } from 'lucide-react';

export type RefriendBannerState = 'none' | 'sent_pending' | 'received_pending';

export interface UnfriendedDmBannerProps {
  activeGroupId: string;
  partnerEmail: string;
  displayName: string;
  isStudentDm: boolean;
  refriendState: RefriendBannerState;
  onRefriend: (
    targetEmail: string,
    displayName: string,
    isStudentDm: boolean
  ) => Promise<boolean> | boolean | void;
  onAcceptRefriend?: () => Promise<void> | void;
}

export const UnfriendedDmBanner: React.FC<UnfriendedDmBannerProps> = ({
  activeGroupId,
  partnerEmail,
  displayName,
  isStudentDm,
  refriendState,
  onRefriend,
  onAcceptRefriend,
}) => {
  const cleanPartner = partnerEmail.trim().toLowerCase();
  const [isSendingRefriend, setIsSendingRefriend] = useState(false);
  const [isAcceptingRefriend, setIsAcceptingRefriend] = useState(false);
  const [optimisticSentTarget, setOptimisticSentTarget] = useState<string | null>(null);

  useEffect(() => {
    setIsSendingRefriend(false);
    setIsAcceptingRefriend(false);
    setOptimisticSentTarget(null);
  }, [activeGroupId]);

  useEffect(() => {
    if (refriendState === 'sent_pending' || refriendState === 'received_pending') {
      setOptimisticSentTarget(null);
    }
  }, [refriendState]);

  const isSentPending =
    refriendState === 'sent_pending' || optimisticSentTarget === cleanPartner;
  const isReceivedPending = refriendState === 'received_pending' && Boolean(onAcceptRefriend);

  const handleClickRefriend = async () => {
    if (isSendingRefriend || isSentPending || !cleanPartner) return;
    setIsSendingRefriend(true);
    setOptimisticSentTarget(cleanPartner);
    try {
      const result = await onRefriend(cleanPartner, displayName, isStudentDm);
      if (result === false) {
        setOptimisticSentTarget(null);
      }
    } catch {
      setOptimisticSentTarget(null);
    } finally {
      setIsSendingRefriend(false);
    }
  };

  const handleClickAccept = async () => {
    if (isAcceptingRefriend || !onAcceptRefriend) return;
    setIsAcceptingRefriend(true);
    try {
      await onAcceptRefriend();
    } finally {
      setIsAcceptingRefriend(false);
    }
  };

  return (
    <div
      data-testid="qgroup-dm-unfriended-banner"
      className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 rounded-xl bg-amber-50/90 border border-amber-200/80 text-xs text-amber-900"
    >
      <span className="leading-relaxed">
        Hai bạn hiện chưa kết bạn — vẫn có thể nhắn tin trong hội thoại này, cần kết bạn lại để gọi Huddle.
      </span>

      {isReceivedPending ? (
        <button
          type="button"
          data-testid="qgroup-dm-accept-refriend-btn"
          disabled={isAcceptingRefriend}
          onClick={() => void handleClickAccept()}
          className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-semibold transition-colors cursor-pointer shrink-0 disabled:opacity-60"
        >
          {isAcceptingRefriend ? (
            <Loader2 className="w-3.5 h-3.5 animate-spin" />
          ) : (
            <UserCheck className="w-3.5 h-3.5" />
          )}
          <span>{isAcceptingRefriend ? 'Đang xác nhận...' : 'Chấp nhận kết bạn'}</span>
        </button>
      ) : isSentPending && !isSendingRefriend ? (
        <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-amber-100 border border-amber-300 text-amber-900 font-semibold shrink-0">
          <Clock className="w-3.5 h-3.5 text-amber-700" />
          <span>Đã gửi lời mời (Chờ duyệt)</span>
        </span>
      ) : (
        <button
          type="button"
          data-testid="qgroup-dm-refriend-btn"
          disabled={isSendingRefriend}
          onClick={() => void handleClickRefriend()}
          className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg bg-[#008689] hover:bg-[#006f72] text-white font-semibold transition-colors cursor-pointer shrink-0 disabled:opacity-60"
        >
          {isSendingRefriend ? (
            <Loader2 className="w-3.5 h-3.5 animate-spin" />
          ) : (
            <UserPlus className="w-3.5 h-3.5" />
          )}
          <span>{isSendingRefriend ? 'Đang gửi...' : 'Kết bạn lại'}</span>
        </button>
      )}
    </div>
  );
};

export default UnfriendedDmBanner;
