import React from 'react';
import { Pin, X } from 'lucide-react';
import { QGroupMessage } from '../../types';

interface PinnedMessagesBarProps {
  pinnedMessages: QGroupMessage[];
  activePinnedIdx: number;
  onNextPinned: () => void;
  onUnpin: (messageId: string) => void;
  onScrollToMessage: (messageId: string) => void;
  canUnpin?: boolean;
}

export const PinnedMessagesBar: React.FC<PinnedMessagesBarProps> = ({
  pinnedMessages,
  activePinnedIdx,
  onNextPinned,
  onUnpin,
  onScrollToMessage,
  canUnpin = true,
}) => {
  if (pinnedMessages.length === 0) return null;

  const currentMsg = pinnedMessages[activePinnedIdx % pinnedMessages.length];
  if (!currentMsg) return null;

  const asg = currentMsg.studyAssignment;
  const formatPinnedCountdown = () => {
    if (!asg) return '';
    const now = Date.now();
    const openMs = asg.openAt ? new Date(asg.openAt).getTime() : 0;
    const closeMs = asg.closeAt ? new Date(asg.closeAt).getTime() : 0;
    if (openMs && openMs > now) {
      const diffMs = openMs - now;
      const mins = Math.floor(diffMs / 60000);
      const hrs = Math.floor(mins / 60);
      const remMins = mins % 60;
      return hrs > 0 ? `Mở sau ${hrs}g ${remMins}p` : `Mở sau ${Math.max(1, remMins)}p`;
    }
    if (closeMs && closeMs <= now) return 'Đã đóng';
    return `Đang mở • ${asg.questionCount || 0} câu • ${asg.durationMinutes || 30}p`;
  };

  return (
    <div className="px-3.5 py-2 bg-amber-50/90 border-b border-amber-200/80 flex items-center justify-between gap-2.5 shrink-0">
      <div
        role="button"
        tabIndex={0}
        data-testid="qgroup-pinned-jump-btn"
        onClick={() => onScrollToMessage(currentMsg.id)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            onScrollToMessage(currentMsg.id);
          }
        }}
        className="flex items-center gap-2.5 min-w-0 flex-1 cursor-pointer group"
        title="Nhấn để cuộn đến tin nhắn được ghim"
      >
        <div className="w-6 h-6 rounded-lg bg-amber-500/15 text-amber-700 flex items-center justify-center shrink-0">
          <Pin className="w-3.5 h-3.5 fill-amber-500 text-amber-600" />
        </div>
        {asg ? (
          <div className="min-w-0 flex-1 flex items-center gap-2">
            <span
              className={`px-1.5 py-0.5 rounded text-[10px] font-bold shrink-0 ${
                asg.mode === 'mock_exam'
                  ? 'bg-indigo-100 text-indigo-700'
                  : 'bg-teal-100 text-[#008689]'
              }`}
            >
              {asg.mode === 'mock_exam' ? 'Thi thử' : 'Ôn tập'}
            </span>
            <span className="text-xs font-bold text-slate-900 truncate group-hover:text-[#008689] transition-colors">
              {asg.title}
            </span>
            <span className="hidden sm:inline-block text-[10px] font-semibold text-amber-900 bg-amber-100/90 px-2 py-0.5 rounded-full shrink-0">
              {formatPinnedCountdown()}
            </span>
          </div>
        ) : (
          <div className="min-w-0 flex-1 flex items-center gap-2">
            <p className="text-slate-700 truncate text-xs group-hover:text-amber-950 transition-colors">
              <strong className="text-slate-900">{currentMsg.senderName}: </strong>
              {currentMsg.text ||
                (currentMsg as any).content ||
                (currentMsg.attachment ? `[Tệp đính kèm: ${currentMsg.attachment.name}]` : '...')}
            </p>
          </div>
        )}
      </div>

      <div className="flex items-center gap-1 shrink-0">
        {pinnedMessages.length > 1 && (
          <button
            data-testid="qgroup-pinned-next-btn"
            type="button"
            onClick={onNextPinned}
            className="px-2 py-1 rounded-md bg-amber-100 hover:bg-amber-200 text-amber-900 text-[10px] font-bold transition-colors cursor-pointer"
            title={`Tin ghim ${(activePinnedIdx % pinnedMessages.length) + 1}/${pinnedMessages.length} — bấm để xem tiếp`}
          >
            {(activePinnedIdx % pinnedMessages.length) + 1}/{pinnedMessages.length}
          </button>
        )}
        {canUnpin && (
          <button
            data-testid="qgroup-pinned-unpin-btn"
            type="button"
            onClick={() => onUnpin(currentMsg.id)}
            className="w-6 h-6 rounded-md hover:bg-amber-200 text-amber-700 hover:text-amber-900 flex items-center justify-center transition-colors cursor-pointer"
            title="Bỏ ghim tin nhắn này"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        )}
      </div>
    </div>
  );
};
