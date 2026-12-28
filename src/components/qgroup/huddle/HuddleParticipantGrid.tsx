import React from 'react';
import { MicOff, PhoneCall, Radio } from 'lucide-react';
import { UserAvatar } from '../../common/UserAvatar';
import type { HuddlePeer, HuddlePeerState, HuddleTransportMode } from './huddleTypes';

interface HuddleParticipantGridProps {
  myAvatarUrl?: string;
  myName: string;
  myEmail: string;
  isMuted: boolean;
  localActiveSpeaking: boolean;
  displayPeers: HuddlePeer[];
  peerStates: Record<string, HuddlePeerState>;
  isDirectCall: boolean;
  displayPartnerName: string;
  displayGroupName: string;
  transportMode: HuddleTransportMode;
  avatarRefs: React.MutableRefObject<Record<string, HTMLDivElement | null>>;
  resolvePeerAvatar: (peer?: HuddlePeer | null) => string | undefined;
}

export const HuddleParticipantGrid: React.FC<HuddleParticipantGridProps> = ({
  myAvatarUrl,
  myName,
  myEmail,
  isMuted,
  localActiveSpeaking,
  displayPeers,
  peerStates,
  isDirectCall,
  displayPartnerName,
  displayGroupName,
  transportMode,
  avatarRefs,
  resolvePeerAvatar,
}) => {
  return (
    <div className="relative z-10 py-1">
      <div className="max-h-60 overflow-y-auto px-2 py-3 flex flex-wrap items-center justify-center gap-6">
        {/* My Avatar */}
        <div className="flex flex-col items-center gap-2">
          <div
            ref={(el) => {
              avatarRefs.current.me = el;
            }}
            className="relative"
          >
            <UserAvatar
              avatarUrl={myAvatarUrl}
              name={myName}
              email={myEmail}
              size="xl"
              rounded="rounded-full"
              className={`relative w-16 h-16 border-2 transition-all duration-200 ${
                localActiveSpeaking
                  ? 'border-teal-500 ring-4 ring-teal-400/35 shadow-[0_0_26px_rgba(20,184,166,0.5)] scale-105'
                  : isMuted
                    ? 'border-rose-300 opacity-85'
                    : 'border-white shadow-md'
              }`}
            />
            {isMuted ? (
              <span
                className="absolute -bottom-0.5 -right-0.5 w-6 h-6 rounded-full bg-rose-500 ring-2 ring-white flex items-center justify-center shadow-sm"
                title="Bạn đang tắt micro"
              >
                <MicOff className="w-3 h-3 text-white" />
              </span>
            ) : (
              <span
                className={`absolute -bottom-0.5 -right-0.5 w-4 h-4 rounded-full ring-2 ring-white transition-colors ${
                  localActiveSpeaking ? 'bg-teal-500 shadow-[0_0_10px_rgba(20,184,166,0.75)]' : 'bg-emerald-500'
                }`}
                title="Micro đang bật"
              />
            )}
          </div>
          <div className="flex flex-col items-center">
            <span className="text-xs font-bold text-slate-900 max-w-[116px] truncate">
              {myName}
            </span>
            <span className="text-[10px] font-medium text-slate-500">
              {isMuted ? 'Bạn • Tắt mic' : localActiveSpeaking ? 'Bạn • Đang nói' : 'Bạn'}
            </span>
          </div>
        </div>

        {/* Remote Peers Avatars */}
        {displayPeers.map((p) => {
          const pState = peerStates[p.peerId] || 'connecting';
          const isConnected = pState === 'connected';
          const peerMuted = Boolean(p.isMuted);
          const peerSpeaking = Boolean(p.isSpeaking) && !peerMuted;

          return (
            <div key={p.peerId} className="flex flex-col items-center gap-2 animate-fadeIn">
              <div
                ref={(el) => {
                  avatarRefs.current[p.peerId] = el;
                }}
                className="relative"
              >
                <UserAvatar
                  avatarUrl={resolvePeerAvatar(p)}
                  name={p.name}
                  email={p.email}
                  size="xl"
                  rounded="rounded-full"
                  className={`relative w-16 h-16 border-2 transition-all duration-200 ${
                    peerSpeaking
                      ? 'border-emerald-500 ring-4 ring-emerald-400/35 shadow-[0_0_26px_rgba(16,185,129,0.5)] scale-105'
                      : peerMuted
                        ? 'border-rose-300 opacity-85'
                        : isConnected
                          ? 'border-white shadow-md'
                          : 'border-white/70 opacity-75'
                  }`}
                />
                {peerMuted ? (
                  <span
                    className="absolute -bottom-0.5 -right-0.5 w-6 h-6 rounded-full bg-rose-500 ring-2 ring-white flex items-center justify-center shadow-sm"
                    title={`${p.name} đang tắt micro`}
                  >
                    <MicOff className="w-3 h-3 text-white" />
                  </span>
                ) : isConnected ? (
                  <span
                    className={`absolute -bottom-0.5 -right-0.5 w-4 h-4 rounded-full ring-2 ring-white ${
                      peerSpeaking ? 'bg-emerald-500 shadow-[0_0_10px_rgba(16,185,129,0.75)]' : 'bg-emerald-500'
                    }`}
                    title="Micro đang bật"
                  />
                ) : (
                  <span
                    className="absolute -bottom-0.5 -right-0.5 w-4 h-4 rounded-full bg-amber-400 ring-2 ring-white animate-pulse"
                    title="Đang kết nối..."
                  />
                )}
              </div>
              <div className="flex flex-col items-center">
                <span className="text-xs font-bold text-slate-900 max-w-[116px] truncate">
                  {p.name}
                </span>
                <span className="text-[10px] font-medium text-slate-500">
                  {peerMuted
                    ? 'Đang tắt mic'
                    : peerSpeaking
                      ? 'Đang nói'
                      : isConnected
                        ? 'Đang nghe'
                        : 'Đang vào...'}
                </span>
              </div>
            </div>
          );
        })}
      </div>

      <div className="mt-2">
        {displayPeers.length === 0 ? (
          isDirectCall ? (
            <div className="flex flex-col items-center gap-1">
              <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-teal-700">
                <PhoneCall className="w-3.5 h-3.5 animate-bounce" />
                <span>Đang đổ chuông tới {displayPartnerName}...</span>
              </div>
              <p className="text-[11px] text-slate-500">
                Đã gửi lời mời đàm thoại tới thiết bị đồng nghiệp
              </p>
            </div>
          ) : (
            <div className="flex flex-col items-center gap-1">
              <span className="text-xs font-semibold text-teal-700 animate-pulse">
                Đang chờ thành viên tham gia #{displayGroupName}...
              </span>
              <p className="text-[11px] text-slate-500">
                Thành viên trong nhóm có thể tham gia ngay trên thanh thông báo
              </p>
            </div>
          )
        ) : (
          <div className="inline-flex items-center gap-1.5 px-3.5 py-1 rounded-full bg-white/75 border border-white/95 backdrop-blur-md text-[11px] text-emerald-700 font-semibold shadow-sm">
            <Radio className="w-3 h-3 text-emerald-600" />
            <span>
              {displayPeers.length + 1} người trong phòng •{' '}
              {transportMode === 'livekit' ? 'Âm thanh HD' : 'Kết nối trực tiếp'}
            </span>
          </div>
        )}
      </div>
    </div>
  );
};
