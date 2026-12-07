/**
 * LiveKit Cloud / Self-Hosted SFU + TURN UDP Client Wrapper
 * Replaces heavy O(N^2) WebRTC Mesh & PCM Relay when /huddle/token returns mode === "livekit".
 */
import {
  Room,
  RoomEvent,
  Track,
  type RemoteParticipant,
  type RemoteTrack,
  type RemoteTrackPublication,
} from 'livekit-client';
import {
  attachCompressedRemoteStream,
  primeHuddleAudioOutput,
  type CompressedStreamController,
} from './huddleAudioEngine';

export interface LiveKitPeerSnapshot {
  peerId: string;
  name: string;
  email: string;
  isSpeaking: boolean;
  isMuted: boolean;
  audioLevel: number;
}

export interface LiveKitHuddleController {
  room: Room;
  startAudio: () => Promise<boolean>;
  setMuted: (muted: boolean) => Promise<void>;
  switchMicrophone: (deviceId: string) => Promise<boolean>;
  disconnect: () => Promise<void>;
}

export function parsePeerIdentity(participant: { identity: string; name?: string }) {
  const id = String(participant.identity || '').trim().toLowerCase();
  const atIdx = id.indexOf('@');
  const lastUnderscore = id.lastIndexOf('_');
  const rawEmail = atIdx !== -1 && lastUnderscore > atIdx ? id.slice(0, lastUnderscore) : id;
  return {
    peerId: id,
    email: rawEmail,
    name: participant.name || rawEmail.split('@')[0] || 'Giảng viên',
  };
}

export async function connectLiveKitHuddle(options: {
  url: string;
  token: string;
  selectedDeviceId?: string;
  getAudioContainer: () => HTMLElement | null;
  onPeersChanged: (peers: LiveKitPeerSnapshot[]) => void;
  onAudioBlockedChange: (blocked: boolean) => void;
  onLocalSpeakingChange?: (speaking: boolean, level: number) => void;
  onDisconnected?: (reason?: string) => void;
}): Promise<LiveKitHuddleController> {
  const {
    url,
    token,
    selectedDeviceId,
    getAudioContainer,
    onPeersChanged,
    onAudioBlockedChange,
    onLocalSpeakingChange,
    onDisconnected,
  } = options;

  const room = new Room({
    adaptiveStream: false,
    dynacast: false,
    audioCaptureDefaults: {
      ...(selectedDeviceId ? { deviceId: selectedDeviceId } : {}),
      echoCancellation: true,
      noiseSuppression: true,
      autoGainControl: true,
    },
    publishDefaults: {
      audioPreset: { maxBitrate: 48_000 },
      dtx: true,
      red: true,
    },
  });

  const activeSpeakerIds = new Set<string>();
  const speakerLevels = new Map<string, number>();
  const attachedElements = new Set<HTMLMediaElement>();
  const compressedStreams = new Map<string, CompressedStreamController>();

  const emitPeers = () => {
    const list: LiveKitPeerSnapshot[] = Array.from(room.remoteParticipants.values()).map((p) => {
      const info = parsePeerIdentity(p);
      const muted = !p.isMicrophoneEnabled;
      const speaking = !muted && activeSpeakerIds.has(info.peerId);
      return {
        ...info,
        isSpeaking: speaking,
        isMuted: muted,
        audioLevel: speaking ? (speakerLevels.get(info.peerId) ?? Math.max(0.25, p.audioLevel || 0.45)) : 0,
      };
    });
    onPeersChanged(list);
  };

  room.on(RoomEvent.ParticipantConnected, () => emitPeers());
  room.on(RoomEvent.ParticipantDisconnected, (p: RemoteParticipant) => {
    const id = String(p.identity || '').toLowerCase();
    activeSpeakerIds.delete(id);
    speakerLevels.delete(id);
    emitPeers();
  });

  room.on(RoomEvent.TrackMuted, () => emitPeers());
  room.on(RoomEvent.TrackUnmuted, () => emitPeers());
  room.on(RoomEvent.TrackPublished, () => emitPeers());
  room.on(RoomEvent.TrackUnpublished, () => emitPeers());

  room.on(RoomEvent.ActiveSpeakersChanged, (speakers) => {
    activeSpeakerIds.clear();
    speakerLevels.clear();
    let localSpeaking = false;
    let localLevel = 0;
    const localId = String(room.localParticipant?.identity || '').toLowerCase();
    for (const sp of speakers) {
      const id = String(sp.identity || '').toLowerCase();
      if (id === localId) {
        localSpeaking = room.localParticipant?.isMicrophoneEnabled !== false;
        localLevel = localSpeaking ? Math.min(100, Math.round(Math.max(0.2, sp.audioLevel || 0.4) * 100)) : 0;
      } else {
        activeSpeakerIds.add(id);
        speakerLevels.set(id, Math.max(0.25, sp.audioLevel || 0.45));
      }
    }
    onLocalSpeakingChange?.(localSpeaking, localLevel);
    emitPeers();
  });

  room.on(
    RoomEvent.TrackSubscribed,
    (track: RemoteTrack, pub: RemoteTrackPublication, participant: RemoteParticipant) => {
      if (track.kind !== Track.Kind.Audio) return;
      const trackKey = pub.trackSid || `${participant.identity}_${attachedElements.size}`;
      compressedStreams.get(trackKey)?.cleanup();

      const el = track.attach();
      el.setAttribute('playsinline', 'true');
      (el as HTMLAudioElement & { playsInline?: boolean }).playsInline = true;
      attachedElements.add(el);
      const container = getAudioContainer();
      if (container) {
        container.appendChild(el);
      }

      if (track.mediaStreamTrack) {
        const remoteStream = new MediaStream([track.mediaStreamTrack]);
        const ctrl = attachCompressedRemoteStream(remoteStream, el, () => {
          onAudioBlockedChange(true);
        });
        compressedStreams.set(trackKey, ctrl);
      } else {
        el.volume = 1;
        el.play().catch(() => {
          onAudioBlockedChange(true);
        });
      }
      emitPeers();
    }
  );

  room.on(RoomEvent.TrackUnsubscribed, (track: RemoteTrack, pub: RemoteTrackPublication, participant: RemoteParticipant) => {
    if (track.kind !== Track.Kind.Audio) return;
    const trackKey = pub.trackSid || participant.identity;
    compressedStreams.get(trackKey)?.cleanup();
    compressedStreams.delete(trackKey);
    track.detach().forEach((el) => {
      attachedElements.delete(el);
      el.remove();
    });
    emitPeers();
  });

  room.on(RoomEvent.AudioPlaybackStatusChanged, () => {
    onAudioBlockedChange(!room.canPlaybackAudio);
  });

  room.on(RoomEvent.Disconnected, (reason) => {
    compressedStreams.forEach((ctrl) => ctrl.cleanup());
    compressedStreams.clear();
    attachedElements.forEach((el) => el.remove());
    attachedElements.clear();
    onDisconnected?.(reason ? String(reason) : undefined);
  });

  await room.connect(url, token);

  try {
    await room.startAudio();
  } catch {}
  onAudioBlockedChange(!room.canPlaybackAudio);

  await room.localParticipant.setMicrophoneEnabled(true, {
    ...(selectedDeviceId ? { deviceId: selectedDeviceId } : {}),
    echoCancellation: true,
    noiseSuppression: true,
    autoGainControl: true,
  });

  emitPeers();

  return {
    room,
    startAudio: async () => {
      primeHuddleAudioOutput();
      try {
        await room.startAudio();
      } catch {}
      await Promise.all(Array.from(compressedStreams.values()).map((ctrl) => ctrl.syncOutputMode()));
      const ok = room.canPlaybackAudio;
      onAudioBlockedChange(!ok);
      return ok;
    },
    setMuted: async (muted: boolean) => {
      await room.localParticipant.setMicrophoneEnabled(!muted);
    },
    switchMicrophone: async (deviceId: string) => {
      try {
        return await room.switchActiveDevice('audioinput', deviceId, true);
      } catch {
        return false;
      }
    },
    disconnect: async () => {
      compressedStreams.forEach((ctrl) => ctrl.cleanup());
      compressedStreams.clear();
      attachedElements.forEach((el) => el.remove());
      attachedElements.clear();
      await room.disconnect(true);
    },
  };
}
