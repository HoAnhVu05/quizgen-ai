/**
 * LiveKit Cloud / Self-Hosted SFU + TURN UDP Client Wrapper
 * Replaces heavy O(N^2) WebRTC Mesh & PCM Relay when /huddle/token returns mode === "livekit".
 */
import {
  Room,
  RoomEvent,
  Track,
  AudioPresets,
  type RemoteParticipant,
  type RemoteTrack,
  type RemoteTrackPublication,
} from 'livekit-client';

export interface LiveKitPeerSnapshot {
  peerId: string;
  name: string;
  email: string;
  isSpeaking: boolean;
}

export interface LiveKitHuddleController {
  room: Room;
  startAudio: () => Promise<boolean>;
  setMuted: (muted: boolean) => Promise<void>;
  switchMicrophone: (deviceId: string) => Promise<boolean>;
  disconnect: () => Promise<void>;
}

function parsePeerIdentity(participant: { identity: string; name?: string }) {
  const id = String(participant.identity || '').trim().toLowerCase();
  const rawEmail = id.includes('_') && id.includes('@') ? id.slice(0, id.lastIndexOf('_')) : id;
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
      audioPreset: AudioPresets.speech,
      dtx: true,
      red: true,
    },
  });

  const activeSpeakerIds = new Set<string>();
  const attachedElements = new Set<HTMLMediaElement>();

  const emitPeers = () => {
    const list: LiveKitPeerSnapshot[] = Array.from(room.remoteParticipants.values()).map((p) => {
      const info = parsePeerIdentity(p);
      return {
        ...info,
        isSpeaking: activeSpeakerIds.has(info.peerId),
      };
    });
    onPeersChanged(list);
  };

  room.on(RoomEvent.ParticipantConnected, () => emitPeers());
  room.on(RoomEvent.ParticipantDisconnected, (p: RemoteParticipant) => {
    activeSpeakerIds.delete(String(p.identity || '').toLowerCase());
    emitPeers();
  });

  room.on(RoomEvent.ActiveSpeakersChanged, (speakers) => {
    activeSpeakerIds.clear();
    let localSpeaking = false;
    let localLevel = 0;
    const localId = String(room.localParticipant?.identity || '').toLowerCase();
    for (const sp of speakers) {
      const id = String(sp.identity || '').toLowerCase();
      if (id === localId) {
        localSpeaking = true;
        localLevel = Math.min(100, Math.round((sp.audioLevel || 0.4) * 100));
      } else {
        activeSpeakerIds.add(id);
      }
    }
    onLocalSpeakingChange?.(localSpeaking, localLevel);
    emitPeers();
  });

  room.on(
    RoomEvent.TrackSubscribed,
    (track: RemoteTrack, _pub: RemoteTrackPublication, _participant: RemoteParticipant) => {
      if (track.kind !== Track.Kind.Audio) return;
      const el = track.attach();
      el.setAttribute('playsinline', 'true');
      el.volume = 1;
      attachedElements.add(el);
      const container = getAudioContainer();
      if (container) {
        container.appendChild(el);
      }
      el.play().catch(() => {
        onAudioBlockedChange(true);
      });
    }
  );

  room.on(RoomEvent.TrackUnsubscribed, (track: RemoteTrack) => {
    if (track.kind !== Track.Kind.Audio) return;
    track.detach().forEach((el) => {
      attachedElements.delete(el);
      el.remove();
    });
  });

  room.on(RoomEvent.AudioPlaybackStatusChanged, () => {
    onAudioBlockedChange(!room.canPlaybackAudio);
  });

  room.on(RoomEvent.Disconnected, (reason) => {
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
      try {
        await room.startAudio();
      } catch {}
      attachedElements.forEach((el) => {
        el.play().catch(() => {});
      });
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
      attachedElements.forEach((el) => el.remove());
      attachedElements.clear();
      await room.disconnect(true);
    },
  };
}
