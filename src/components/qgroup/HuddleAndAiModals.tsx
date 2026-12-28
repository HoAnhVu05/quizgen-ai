import React, { useState, useEffect, useRef } from 'react';
import { Volume2, AlertCircle, Minimize2 } from 'lucide-react';
import { QGroup, UserProfile } from '../../types';
import type { TargetHuddleSession } from '../../utils/huddleRoomId';
import { getUserAvatarUrl } from '../../utils/avatarHelper';
import { AiSummarizeModal } from './huddle/AiSummarizeModal';
import { HuddleMiniBar } from './huddle/HuddleMiniBar';
import { HuddleParticipantGrid } from './huddle/HuddleParticipantGrid';
import { HuddleControlsDock } from './huddle/HuddleControlsDock';
import { useHuddleSession } from './huddle/useHuddleSession';
import type { HuddlePeer, HuddleWaterRipple } from './huddle/huddleTypes';

export { AiSummarizeModal };

// ── HuddleCallModal (Real-time WebRTC Voice Call) ──────────────────────────────
export const HuddleCallModal: React.FC<{
  group?: QGroup | null;
  session?: TargetHuddleSession | null;
  currentUser?: UserProfile | null;
  isMinimized?: boolean;
  onToggleMinimize?: (minimized: boolean) => void;
  onClose: () => void;
}> = ({ group, session, currentUser, isMinimized = false, onToggleMinimize, onClose }) => {
  const [waterRipples, setWaterRipples] = useState<HuddleWaterRipple[]>([]);
  const glassCardRef = useRef<HTMLDivElement | null>(null);
  const avatarRefs = useRef<Record<string, HTMLDivElement | null>>({});
  const knownPeerAvatarsRef = useRef<Record<string, string>>({});
  const rippleIdRef = useRef<number>(1);

  const huddle = useHuddleSession({ group, session, currentUser, onClose });

  const localActiveSpeaking = huddle.isSpeaking && !huddle.isMuted;
  const speakingPeerKeys = huddle.displayPeers
    .filter((p) => p.isSpeaking && !p.isMuted)
    .map((p) => p.peerId)
    .join('|');
  const anyoneSpeaking = localActiveSpeaking || speakingPeerKeys.length > 0;
  const liveRemotePartnerName =
    huddle.isDirectCall && huddle.displayPeers.length > 0 && huddle.displayPeers[0].name
      ? huddle.displayPeers[0].name
      : huddle.displayPartnerName;
  const modalHeaderTitle = huddle.isDirectCall ? liveRemotePartnerName : `#${huddle.displayGroupName}`;

  const spawnWaterRipple = (speakerKey: string, tone: 'me' | 'peer') => {
    const cardEl = glassCardRef.current;
    const avtEl = avatarRefs.current[speakerKey];
    if (!cardEl || !avtEl) return;
    const cardRect = cardEl.getBoundingClientRect();
    const avtRect = avtEl.getBoundingClientRect();
    const x = avtRect.left - cardRect.left + avtRect.width / 2;
    const y = avtRect.top - cardRect.top + avtRect.height / 2;
    const id = rippleIdRef.current++;
    setWaterRipples((prev) => [...prev.slice(-14), { id, x, y, tone }]);
    window.setTimeout(() => {
      setWaterRipples((prev) => prev.filter((r) => r.id !== id));
    }, 2450);
  };

  useEffect(() => {
    if (!localActiveSpeaking) return;
    spawnWaterRipple('me', 'me');
    const iv = window.setInterval(() => spawnWaterRipple('me', 'me'), 520);
    return () => window.clearInterval(iv);
  }, [localActiveSpeaking]);

  useEffect(() => {
    if (!speakingPeerKeys) return;
    const keys = speakingPeerKeys.split('|').filter(Boolean);
    keys.forEach((k) => spawnWaterRipple(k, 'peer'));
    const iv = window.setInterval(() => keys.forEach((k) => spawnWaterRipple(k, 'peer')), 520);
    return () => window.clearInterval(iv);
  }, [speakingPeerKeys]);

  const resolvePeerAvatar = (peer?: HuddlePeer | null): string | undefined => {
    if (!peer) return undefined;
    const emailKey = (peer.email || '').trim().toLowerCase();
    const idKey = (peer.peerId || '').trim().toLowerCase();
    const cacheKey = emailKey || idKey;
    const directFallback = huddle.isDirectCall
      ? huddle.resolvedChatInfo?.avatarUrl || session?.directPartnerAvatarUrl
      : undefined;
    const candidate =
      (peer.avatarUrl && peer.avatarUrl.trim()) ||
      (emailKey && session?.peerAvatars?.[emailKey]) ||
      directFallback ||
      getUserAvatarUrl(peer.email, peer.name) ||
      undefined;
    if (candidate && cacheKey) {
      knownPeerAvatarsRef.current[cacheKey] = candidate;
      return candidate;
    }
    return cacheKey ? knownPeerAvatarsRef.current[cacheKey] : undefined;
  };

  const primaryPeer = huddle.displayPeers[0] || null;
  const primaryPeerAvatar = primaryPeer
    ? resolvePeerAvatar(primaryPeer)
    : huddle.isDirectCall
      ? huddle.resolvedChatInfo?.avatarUrl || session?.directPartnerAvatarUrl
      : undefined;

  return (
    <>
      <div ref={huddle.remoteAudioContainerRef} className="hidden" aria-hidden="true" />

      {isMinimized ? (
        <HuddleMiniBar
          modalHeaderTitle={modalHeaderTitle}
          primaryPeer={primaryPeer}
          primaryPeerAvatar={primaryPeerAvatar}
          anyoneSpeaking={anyoneSpeaking}
          needsAudioGesture={huddle.needsAudioGesture}
          displayPeersCount={huddle.displayPeers.length}
          connectionStatus={huddle.connectionStatus}
          isMuted={huddle.isMuted}
          onUnlockAudio={huddle.unlockAudio}
          onToggleMute={huddle.toggleMute}
          onExpand={onToggleMinimize ? () => onToggleMinimize(false) : undefined}
          onClose={onClose}
        />
      ) : (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center backdrop-blur-sm bg-slate-900/15 p-4"
          onClick={() => huddle.unlockAudio()}
        >
          <style>{`
            @keyframes stoneWaterRipple {
              0% {
                width: 64px;
                height: 64px;
                opacity: 0.72;
                border-width: 2.5px;
              }
              35% {
                opacity: 0.42;
                border-width: 1.75px;
              }
              100% {
                width: 880px;
                height: 880px;
                opacity: 0;
                border-width: 0.75px;
              }
            }
          `}</style>
          <div
            ref={glassCardRef}
            className={`relative overflow-hidden rounded-[30px] max-w-md w-full bg-white/65 backdrop-blur-2xl border transition-all duration-300 p-6 space-y-5 text-center animate-fade-in select-none text-slate-900 ${
              anyoneSpeaking
                ? 'border-teal-300/90 shadow-[0_24px_85px_-12px_rgba(20,184,166,0.28),inset_0_1px_2px_rgba(255,255,255,0.95)]'
                : 'border-white/85 shadow-[0_24px_75px_-12px_rgba(15,23,42,0.18),inset_0_1px_2px_rgba(255,255,255,0.95)]'
            }`}
            onClick={(e) => {
              e.stopPropagation();
              huddle.unlockAudio();
            }}
          >
            {onToggleMinimize && (
              <button
                data-testid="qgroup-huddle-minimize-btn"
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  huddle.unlockAudio();
                  onToggleMinimize(true);
                }}
                className="absolute top-4 right-4 z-20 inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-full bg-white/75 hover:bg-white border border-white/90 text-slate-700 hover:text-teal-700 text-[11px] font-semibold shadow-sm transition-all cursor-pointer"
                title="Thu nhỏ để vừa nghe gọi vừa làm việc"
              >
                <Minimize2 className="w-3.5 h-3.5" />
                <span>Thu nhỏ</span>
              </button>
            )}

            {/* Crystal White Sheen + Expanding Water-Drop Ripples anchored at the speaker's avatar */}
            <div className="pointer-events-none absolute inset-0 overflow-hidden rounded-[30px]">
              <div className="absolute inset-0 bg-gradient-to-br from-white/55 via-white/15 to-cyan-50/35" />
              {waterRipples.map((r) => (
                <span
                  key={r.id}
                  className={`absolute -translate-x-1/2 -translate-y-1/2 rounded-full ${
                    r.tone === 'me'
                      ? 'border-teal-500/55 shadow-[0_0_16px_rgba(20,184,166,0.18)]'
                      : 'border-emerald-500/55 shadow-[0_0_16px_rgba(16,185,129,0.18)]'
                  }`}
                  style={{
                    left: `${r.x}px`,
                    top: `${r.y}px`,
                    animation: 'stoneWaterRipple 2.4s cubic-bezier(0.12, 0.72, 0.25, 1) forwards',
                  }}
                />
              ))}
            </div>

            {/* Header */}
            <div className="relative z-10 space-y-1.5">
              <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white/70 border border-white/90 backdrop-blur-md text-teal-700 font-semibold text-[11px] tracking-wide shadow-sm">
                <span className="relative flex h-2 w-2">
                  <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-500 opacity-75" />
                  <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-500" />
                </span>
                <span>{huddle.isDirectCall ? 'Đàm thoại 1-1' : 'Phòng thoại nhóm'}</span>
              </div>
              <h3 className="text-lg font-bold text-slate-900 tracking-tight pt-0.5 truncate px-2">
                {modalHeaderTitle}
              </h3>
              <p className="text-[11px] text-slate-600 font-medium">
                {huddle.isDirectCall
                  ? 'Kết nối giọng nói trực tiếp hai chiều'
                  : 'Không gian trao đổi học thuật thời gian thực'}
              </p>
            </div>

            {huddle.needsAudioGesture && (
              <button
                data-testid="qgroup-huddle-unlock-audio-btn"
                type="button"
                onClick={huddle.unlockAudio}
                className="relative z-10 w-full p-2.5 rounded-2xl bg-amber-100/80 border border-amber-300 backdrop-blur-md text-amber-900 text-xs font-semibold animate-pulse flex items-center justify-center gap-2 cursor-pointer shadow-sm"
              >
                <Volume2 className="w-4 h-4 text-amber-600 shrink-0" />
                <span>Trình duyệt đang chặn loa. Bấm vào đây để MỞ ÂM THANH!</span>
              </button>
            )}

            {huddle.errorMessage && (
              <div className="relative z-10 p-3 rounded-2xl bg-rose-50/85 border border-rose-200 backdrop-blur-md text-rose-700 text-xs flex items-center gap-2 text-left">
                <AlertCircle className="w-4 h-4 shrink-0 text-rose-500" />
                <span>{huddle.errorMessage}</span>
              </div>
            )}

            <HuddleParticipantGrid
              myAvatarUrl={currentUser?.avatarUrl}
              myName={huddle.myName}
              myEmail={huddle.myEmail}
              isMuted={huddle.isMuted}
              localActiveSpeaking={localActiveSpeaking}
              displayPeers={huddle.displayPeers}
              peerStates={huddle.peerStates}
              isDirectCall={huddle.isDirectCall}
              displayPartnerName={huddle.displayPartnerName}
              displayGroupName={huddle.displayGroupName}
              transportMode={huddle.transportMode}
              avatarRefs={avatarRefs}
              resolvePeerAvatar={resolvePeerAvatar}
            />

            <HuddleControlsDock
              audioDevices={huddle.audioDevices}
              selectedDeviceId={huddle.selectedDeviceId}
              isMuted={huddle.isMuted}
              onUnlockAudio={huddle.unlockAudio}
              onSwitchMicrophone={(id) => void huddle.handleSwitchMicrophone(id)}
              onToggleMute={huddle.toggleMute}
              onClose={onClose}
            />
          </div>
        </div>
      )}
    </>
  );
};
