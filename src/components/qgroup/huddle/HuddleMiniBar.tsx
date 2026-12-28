import React from 'react';
import { Mic, MicOff, LogOut, Maximize2, Headphones } from 'lucide-react';
import { UserAvatar } from '../../common/UserAvatar';
import type { HuddleConnectionStatus, HuddlePeer } from './huddleTypes';

interface HuddleMiniBarProps {
  modalHeaderTitle: string;
  primaryPeer: HuddlePeer | null;
  primaryPeerAvatar?: string;
  anyoneSpeaking: boolean;
  needsAudioGesture: boolean;
  displayPeersCount: number;
  connectionStatus: HuddleConnectionStatus;
  isMuted: boolean;
  onUnlockAudio: () => void;
  onToggleMute: () => void;
  onExpand?: () => void;
  onClose: () => void;
}

export const HuddleMiniBar: React.FC<HuddleMiniBarProps> = ({
  modalHeaderTitle,
  primaryPeer,
  primaryPeerAvatar,
  anyoneSpeaking,
  needsAudioGesture,
  displayPeersCount,
  connectionStatus,
  isMuted,
  onUnlockAudio,
  onToggleMute,
  onExpand,
  onClose,
}) => {
  return (
    <div
      data-testid="qgroup-huddle-mini-bar"
      className="fixed bottom-4 left-4 sm:bottom-6 sm:left-6 z-[250] max-w-[calc(100vw-2rem)] sm:max-w-sm w-auto animate-fade-in select-none"
    >
      <div
        className={`flex items-center gap-3 px-3 py-2.5 rounded-2xl bg-white/90 backdrop-blur-2xl border shadow-[0_18px_45px_-12px_rgba(15,23,42,0.28)] transition-all ${
          anyoneSpeaking ? 'border-teal-400 ring-2 ring-teal-400/25' : 'border-slate-200/90'
        }`}
      >
        <div className="relative shrink-0">
          {primaryPeer ? (
            <UserAvatar
              avatarUrl={primaryPeerAvatar}
              name={primaryPeer.name}
              email={primaryPeer.email}
              size="md"
              rounded="rounded-full"
              className="border-2 border-white shadow-sm"
            />
          ) : (
            <div className="w-10 h-10 rounded-full bg-gradient-to-tr from-teal-600 to-emerald-500 text-white flex items-center justify-center shadow-sm">
              <Headphones className="w-5 h-5" />
            </div>
          )}
          <span className="absolute -bottom-0.5 -right-0.5 w-3 h-3 rounded-full bg-emerald-500 ring-2 ring-white">
            <span className="animate-ping absolute inset-0 rounded-full bg-emerald-400 opacity-75" />
          </span>
        </div>

        <div className="min-w-0 flex-1 pr-1">
          <div className="text-xs font-bold text-slate-900 truncate max-w-[140px] sm:max-w-[170px]">
            {modalHeaderTitle}
          </div>
          {needsAudioGesture ? (
            <button
              data-testid="qgroup-huddle-mini-unlock-audio-btn"
              type="button"
              onClick={onUnlockAudio}
              className="text-[11px] font-semibold text-amber-700 hover:text-amber-800 underline cursor-pointer truncate block text-left"
            >
              Chạm để bật loa
            </button>
          ) : (
            <div className="text-[11px] font-medium text-teal-700 truncate">
              {anyoneSpeaking
                ? 'Đang đàm thoại...'
                : displayPeersCount > 0
                  ? `${displayPeersCount + 1} người trong phòng`
                  : connectionStatus === 'connected'
                    ? 'Đang chờ tham gia...'
                    : 'Đang kết nối...'}
            </div>
          )}
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          <button
            data-testid="qgroup-huddle-mini-mute-btn"
            type="button"
            onClick={onToggleMute}
            className={`w-9 h-9 rounded-full flex items-center justify-center transition-all cursor-pointer border ${
              isMuted
                ? 'bg-rose-500 hover:bg-rose-600 text-white border-rose-300'
                : 'bg-slate-100 hover:bg-slate-200 text-slate-700 border-slate-200'
            }`}
            title={isMuted ? 'Bật micro' : 'Tắt micro'}
          >
            {isMuted ? <MicOff className="w-4 h-4" /> : <Mic className="w-4 h-4 text-teal-600" />}
          </button>

          <button
            data-testid="qgroup-huddle-mini-expand-btn"
            type="button"
            onClick={() => {
              onUnlockAudio();
              onExpand?.();
            }}
            className="w-9 h-9 rounded-full bg-teal-50 hover:bg-teal-100 text-teal-700 border border-teal-200 flex items-center justify-center transition-all cursor-pointer"
            title="Mở rộng cửa sổ Huddle"
          >
            <Maximize2 className="w-4 h-4" />
          </button>

          <button
            data-testid="qgroup-huddle-mini-leave-btn"
            type="button"
            onClick={() => {
              onUnlockAudio();
              onClose();
            }}
            className="w-9 h-9 rounded-full bg-rose-500 hover:bg-rose-600 text-white border border-rose-300 flex items-center justify-center transition-all cursor-pointer shadow-sm"
            title="Rời Huddle"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  );
};
