import React, { useEffect, useRef, useState } from 'react';
import { ThumbsDown, ThumbsUp } from 'lucide-react';

export type FeedbackVoteValue = 'up' | 'down' | 'none';

interface CopilotFeedbackControlsProps {
  messageId: string;
  activeVote: 'up' | 'down' | undefined;
  isBusy?: boolean;
  onVote: (nextVote: FeedbackVoteValue) => void;
  onVisibilityHoldChange?: (held: boolean) => void;
}

const CONFETTI_ANGLES = [-150, -110, -70, -30, 20, 60, 120, 160];
const CONFETTI_COLORS = ['#d4af37', '#008689', '#94a3b8', '#e5c158', '#5eead4', '#cbd5e1', '#f59e0b', '#14b8a6'];

export const CopilotFeedbackControls: React.FC<CopilotFeedbackControlsProps> = ({
  messageId,
  activeVote,
  isBusy = false,
  onVote,
  onVisibilityHoldChange,
}) => {
  const [burstKind, setBurstKind] = useState<'up' | 'down' | null>(null);
  const [notice, setNotice] = useState<{ text: string; muted?: boolean } | null>(null);
  const burstTimerRef = useRef<number | null>(null);
  const noticeTimerRef = useRef<number | null>(null);

  const clearTimers = () => {
    if (burstTimerRef.current !== null) {
      window.clearTimeout(burstTimerRef.current);
      burstTimerRef.current = null;
    }
    if (noticeTimerRef.current !== null) {
      window.clearTimeout(noticeTimerRef.current);
      noticeTimerRef.current = null;
    }
  };

  useEffect(() => {
    return () => {
      clearTimers();
    };
  }, []);

  const triggerClick = (clicked: 'up' | 'down', e: React.MouseEvent<HTMLButtonElement>) => {
    e.currentTarget.blur();
    clearTimers();
    const isRevoke = activeVote === clicked;
    const nextVote: FeedbackVoteValue = isRevoke ? 'none' : clicked;
    onVote(nextVote);

    onVisibilityHoldChange?.(true);
    if (isRevoke) {
      setBurstKind(null);
      setNotice({ text: 'Đã thu hồi đánh giá', muted: true });
      noticeTimerRef.current = window.setTimeout(() => {
        setNotice(null);
        onVisibilityHoldChange?.(false);
        noticeTimerRef.current = null;
      }, 1500);
      return;
    }

    setBurstKind(clicked);
    setNotice({
      text: clicked === 'up' ? 'Cảm ơn góp ý của bạn ✨' : 'Cảm ơn góp ý — Quanta sẽ cải thiện ạ',
      muted: false,
    });
    burstTimerRef.current = window.setTimeout(() => {
      setBurstKind(null);
      burstTimerRef.current = null;
    }, 680);
    noticeTimerRef.current = window.setTimeout(() => {
      setNotice(null);
      onVisibilityHoldChange?.(false);
      noticeTimerRef.current = null;
    }, 2400);
  };

  return (
    <span className="relative inline-flex items-center gap-1">
      <button
        type="button"
        data-testid={`copilot-msg-thumbs-up-btn-${messageId}`}
        disabled={isBusy}
        onClick={(e) => triggerClick('up', e)}
        className={`relative p-1 rounded-md bg-transparent border-0 transition-colors cursor-pointer ${
          activeVote === 'up'
            ? 'text-slate-500'
            : 'text-slate-400 hover:text-slate-500'
        } ${burstKind === 'up' ? 'copilot-thumb-pop' : ''}`}
        title={activeVote === 'up' ? 'Bấm lần nữa để thu hồi đánh giá hữu ích' : 'Câu trả lời hữu ích'}
        aria-label={activeVote === 'up' ? 'Thu hồi đánh giá hữu ích' : 'Đánh giá hữu ích'}
        aria-pressed={activeVote === 'up'}
      >
        <ThumbsUp className={`w-3.5 h-3.5 ${activeVote === 'up' ? 'fill-slate-300/70 stroke-[1.9]' : 'stroke-[1.75]'}`} />
        {burstKind === 'up' && (
          <span aria-hidden="true" className="pointer-events-none absolute inset-0 flex items-center justify-center">
            {CONFETTI_ANGLES.map((deg, idx) => {
              const rad = (deg * Math.PI) / 180;
              const dist = idx % 2 === 0 ? 21 : 17;
              const tx = Math.round(Math.cos(rad) * dist);
              const ty = Math.round(Math.sin(rad) * dist);
              return (
                <span
                  key={deg}
                  className="copilot-confetti-dot"
                  style={
                    {
                      backgroundColor: CONFETTI_COLORS[idx % CONFETTI_COLORS.length],
                      '--tx': `${tx}px`,
                      '--ty': `${ty}px`,
                    } as React.CSSProperties
                  }
                />
              );
            })}
          </span>
        )}
      </button>

      <button
        type="button"
        data-testid={`copilot-msg-thumbs-down-btn-${messageId}`}
        disabled={isBusy}
        onClick={(e) => triggerClick('down', e)}
        className={`relative p-1 rounded-md bg-transparent border-0 transition-colors cursor-pointer ${
          activeVote === 'down'
            ? 'text-slate-500'
            : 'text-slate-400 hover:text-slate-500'
        } ${burstKind === 'down' ? 'copilot-thumb-sad' : ''}`}
        title={activeVote === 'down' ? 'Bấm lần nữa để thu hồi đánh giá' : 'Chưa hài lòng — báo Quanta cải thiện'}
        aria-label={activeVote === 'down' ? 'Thu hồi đánh giá chưa hài lòng' : 'Đánh giá chưa hài lòng'}
        aria-pressed={activeVote === 'down'}
      >
        <ThumbsDown className={`w-3.5 h-3.5 ${activeVote === 'down' ? 'fill-slate-300/70 stroke-[1.9]' : 'stroke-[1.75]'}`} />
        {burstKind === 'down' && (
          <span aria-hidden="true" className="pointer-events-none absolute inset-0 flex items-center justify-center">
            <span className="copilot-sad-drop" style={{ left: '35%' }} />
            <span className="copilot-sad-drop copilot-sad-drop-delay" style={{ left: '62%' }} />
          </span>
        )}
      </button>

      {notice && (
        <span
          role="status"
          data-testid={`copilot-feedback-notice-${messageId}`}
          className={`copilot-feedback-notice ml-1 whitespace-nowrap text-[10px] font-medium ${
            notice.muted ? 'text-slate-400' : 'text-slate-500'
          }`}
        >
          {notice.text}
        </span>
      )}
    </span>
  );
};
