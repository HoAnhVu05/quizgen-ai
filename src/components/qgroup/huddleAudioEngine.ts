/**
 * Huddle Audio Engine:
 * 1. Primary: True WebRTC P2P (RTCPeerConnection + 48kHz Opus + FEC/DTX + native NetEQ jitter buffer)
 *    using /ws/huddle/{roomId} signaling (offer/answer/candidate).
 * 2. Verification: Only turns off WebSocket PCM fallback after the receiver confirms actual
 *    inbound-rtp audio bytes AND unblocked <audio> playback (`webrtc_rx_ready`).
 * 3. Fallback: 20kHz Wideband PCM relay over WebSocket with adaptive 60-600ms jitter buffer,
 *    tanh soft-limiting, and DynamicsCompressorNode to prevent clipping ("xé") and choppy dropouts ("dập").
 */

const ICE_SERVERS: RTCIceServer[] = [
  { urls: 'stun:stun.l.google.com:19302' },
  { urls: 'stun:stun1.l.google.com:19302' },
  { urls: 'stun:stun2.l.google.com:19302' },
];

// Tiny 1-sample silent WAV data URI used synchronously in user tap gestures to unlock mobile <audio> autoplay
const SILENT_WAV_DATA_URI =
  'data:audio/wav;base64,UklGRigAAABXQVZFZm10IBIAAAABAAEARKwAAIhYAQACABAAAABkYXRhAgAAAAEA';

let sharedUnlockedAudioCtx: AudioContext | null = null;
const contextCompressors = new WeakMap<AudioContext, AudioNode>();

export function getSharedHuddleAudioContext(): AudioContext | null {
  if (typeof window === 'undefined') return null;
  const AudioCtxClass =
    window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  if (!AudioCtxClass) return null;
  if (!sharedUnlockedAudioCtx || sharedUnlockedAudioCtx.state === 'closed') {
    sharedUnlockedAudioCtx = new AudioCtxClass();
  }
  return sharedUnlockedAudioCtx;
}

/**
 * Call SYNCHRONOUSLY inside user click/tap handlers ("Bắt đầu Huddle" / "Tham gia ngay" / "Mở khóa loa")
 * so mobile Chrome & iOS Safari unlock both Web Audio and HTMLAudioElement before any async await.
 */
export function primeHuddleAudioOutput(existingEl?: HTMLAudioElement | null): void {
  try {
    const ctx = getSharedHuddleAudioContext();
    if (ctx && ctx.state === 'suspended') {
      void ctx.resume().catch(() => {});
    }
  } catch {}
  try {
    const el = existingEl || document.createElement('audio');
    el.setAttribute('playsinline', 'true');
    (el as HTMLAudioElement & { playsInline?: boolean }).playsInline = true;
    if (!el.srcObject && !el.src) {
      el.src = SILENT_WAV_DATA_URI;
      el.volume = 0.01;
      void el.play().then(() => {
        el.pause();
        el.removeAttribute('src');
        el.volume = 1;
      }).catch(() => {});
    }
  } catch {}
}

function getOrCreateCompressor(ctx: AudioContext): AudioNode {
  const existing = contextCompressors.get(ctx);
  if (existing) return existing;
  try {
    // Voice mastering chain: 85Hz highpass -> +5.6dB pre-gain -> 4.5:1 compressor -> +2.6dB makeup -> brickwall limiter
    const highpass = ctx.createBiquadFilter();
    highpass.type = 'highpass';
    highpass.frequency.setValueAtTime(85, ctx.currentTime);
    highpass.Q.setValueAtTime(0.7, ctx.currentTime);

    const preGain = ctx.createGain();
    preGain.gain.setValueAtTime(1.9, ctx.currentTime);

    const comp = ctx.createDynamicsCompressor();
    comp.threshold.setValueAtTime(-24, ctx.currentTime);
    comp.knee.setValueAtTime(14, ctx.currentTime);
    comp.ratio.setValueAtTime(4.5, ctx.currentTime);
    comp.attack.setValueAtTime(0.004, ctx.currentTime);
    comp.release.setValueAtTime(0.16, ctx.currentTime);

    const makeupGain = ctx.createGain();
    makeupGain.gain.setValueAtTime(1.35, ctx.currentTime);

    const limiter = ctx.createDynamicsCompressor();
    limiter.threshold.setValueAtTime(-1.5, ctx.currentTime);
    limiter.knee.setValueAtTime(2, ctx.currentTime);
    limiter.ratio.setValueAtTime(20, ctx.currentTime);
    limiter.attack.setValueAtTime(0.001, ctx.currentTime);
    limiter.release.setValueAtTime(0.05, ctx.currentTime);

    highpass.connect(preGain);
    preGain.connect(comp);
    comp.connect(makeupGain);
    makeupGain.connect(limiter);
    limiter.connect(ctx.destination);

    contextCompressors.set(ctx, highpass);
    return highpass;
  } catch {
    return ctx.destination;
  }
}

export interface CompressedStreamController {
  syncOutputMode: () => Promise<boolean>;
  cleanup: () => void;
}

/**
 * Route remote WebRTC MediaStream through shared Huddle voice compressor + makeup gain
 * while keeping the underlying HTMLMediaElement muted (required by Chromium to pump RTP audio).
 * Falls back cleanly to unmuted HTMLAudioElement if Web Audio is blocked by autoplay policy.
 */
export function attachCompressedRemoteStream(
  stream: MediaStream,
  audioEl: HTMLMediaElement,
  onPlaybackBlocked?: () => void
): CompressedStreamController {
  let sourceNode: MediaStreamAudioSourceNode | null = null;
  let cleanedUp = false;

  const wireWebAudio = (): boolean => {
    if (cleanedUp) return false;
    const ctx = getSharedHuddleAudioContext();
    if (!ctx || ctx.state !== 'running') return false;
    try {
      if (!sourceNode) {
        sourceNode = ctx.createMediaStreamSource(stream);
        sourceNode.connect(getOrCreateCompressor(ctx));
      }
      audioEl.muted = true;
      audioEl.volume = 0;
      void audioEl.play().catch(() => {});
      return true;
    } catch {
      return false;
    }
  };

  const syncOutputMode = async (): Promise<boolean> => {
    if (cleanedUp) return false;
    const ctx = getSharedHuddleAudioContext();
    if (ctx && ctx.state === 'suspended') {
      try {
        await Promise.race([
          ctx.resume(),
          new Promise<void>((resolve) => window.setTimeout(resolve, 160)),
        ]);
      } catch {}
    }

    if (wireWebAudio()) {
      return true;
    }

    // Autoplay fallback: play directly via HTMLAudioElement when Web Audio isn't unlocked yet
    try {
      audioEl.muted = false;
      audioEl.volume = 1;
      await audioEl.play();
      return true;
    } catch {
      onPlaybackBlocked?.();
      return false;
    }
  };

  void syncOutputMode();

  return {
    syncOutputMode,
    cleanup: () => {
      cleanedUp = true;
      if (sourceNode) {
        try {
          sourceNode.disconnect();
        } catch {}
        sourceNode = null;
      }
    },
  };
}

/** Tune Opus fmtp parameters on SDP for clean mono speech, FEC packet-loss recovery, and DTX. */
function optimizeOpusSdp(sdp?: string): string | undefined {
  if (!sdp) return sdp;
  return sdp.replace(/a=fmtp:(\d+) (.*)/g, (match, pt, rest) => {
    if (rest.includes('minptime') || rest.includes('useinbandfec') || rest.includes('opus')) {
      let updated = rest;
      if (!updated.includes('useinbandfec=1')) updated += ';useinbandfec=1';
      if (!updated.includes('usedtx=1')) updated += ';usedtx=1';
      if (!updated.includes('stereo=0')) updated += ';stereo=0;sprop-stereo=0';
      if (!updated.includes('maxaveragebitrate=')) updated += ';maxaveragebitrate=40000';
      return `a=fmtp:${pt} ${updated}`;
    }
    return match;
  });
}

export interface HuddlePeerMesh {
  ensurePeer: (remotePeerId: string, myPeerId: string, ws: WebSocket | null) => void;
  handleSignal: (data: any, myPeerId: string, ws: WebSocket | null) => Promise<void>;
  removePeer: (remotePeerId: string) => void;
  replaceAudioTrack: (newTrack: MediaStreamTrack, newStream: MediaStream) => Promise<void>;
  isPeerWebRtcConnected: (remotePeerId: string) => boolean;
  isPeerRxFlowing: (remotePeerId: string) => boolean;
  hasAnyBlockedAudio: () => boolean;
  resumeAudioElements: () => Promise<boolean>;
  closeAll: () => void;
}

interface PeerEntry {
  pc: RTCPeerConnection;
  pendingCandidates: RTCIceCandidateInit[];
  audioEl: HTMLAudioElement;
  streamCtrl: CompressedStreamController | null;
  lastRxBytes: number;
  rxConfirmed: boolean;
  playbackBlocked: boolean;
}

export function createHuddlePeerMesh(options: {
  getLocalStream: () => MediaStream | null;
  getAudioContainer: () => HTMLElement | null;
  onPeerConnected: (peerId: string) => void;
  onPlaybackBlocked: () => void;
  onRxFlowingChange: (peerId: string, flowing: boolean) => void;
}): HuddlePeerMesh {
  const { getLocalStream, getAudioContainer, onPeerConnected, onPlaybackBlocked, onRxFlowingChange } = options;
  const peers = new Map<string, PeerEntry>();
  const connectedWebRtc = new Set<string>();

  const statsTimer = window.setInterval(() => {
    peers.forEach((entry, peerId) => {
      if (entry.pc.iceConnectionState !== 'connected' && entry.pc.iceConnectionState !== 'completed') {
        return;
      }
      void entry.pc.getStats().then((report) => {
        let rxBytes = 0;
        report.forEach((stat) => {
          if (stat.type === 'inbound-rtp' && (stat.kind === 'audio' || stat.mediaType === 'audio')) {
            rxBytes += Number(stat.bytesReceived || 0);
          }
        });
        const isAdvancing = rxBytes > entry.lastRxBytes;
        entry.lastRxBytes = rxBytes;
        const canHear = isAdvancing && !entry.audioEl.paused && !entry.playbackBlocked;
        if (canHear !== entry.rxConfirmed) {
          entry.rxConfirmed = canHear;
          onRxFlowingChange(peerId, canHear);
        }
      }).catch(() => {});
    });
  }, 1200);

  const removePeer = (rawPeerId: string) => {
    const peerId = rawPeerId.trim().toLowerCase();
    connectedWebRtc.delete(peerId);
    const entry = peers.get(peerId);
    if (entry) {
      if (entry.rxConfirmed) {
        onRxFlowingChange(peerId, false);
      }
      try {
        entry.streamCtrl?.cleanup();
        entry.streamCtrl = null;
        entry.audioEl.pause();
        entry.audioEl.srcObject = null;
        entry.audioEl.remove();
      } catch {}
      try {
        entry.pc.close();
      } catch {}
      peers.delete(peerId);
    }
  };

  const tryPlayEntry = async (peerId: string, entry: PeerEntry): Promise<boolean> => {
    const ok = entry.streamCtrl
      ? await entry.streamCtrl.syncOutputMode()
      : await entry.audioEl.play().then(() => true).catch(() => false);
    if (ok) {
      entry.playbackBlocked = false;
      return true;
    }
    entry.playbackBlocked = true;
    onPlaybackBlocked();
    if (entry.rxConfirmed) {
      entry.rxConfirmed = false;
      onRxFlowingChange(peerId, false);
    }
    return false;
  };

  const createEntry = (peerId: string, ws: WebSocket | null): PeerEntry => {
    const existing = peers.get(peerId);
    if (existing) return existing;

    const pc = new RTCPeerConnection({ iceServers: ICE_SERVERS });
    const audioEl = document.createElement('audio');
    audioEl.autoplay = true;
    audioEl.volume = 1;
    audioEl.setAttribute('playsinline', 'true');
    audioEl.setAttribute('data-huddle-peer', peerId);
    (audioEl as HTMLAudioElement & { playsInline?: boolean }).playsInline = true;

    const container = getAudioContainer();
    if (container) {
      container.appendChild(audioEl);
    }

    const entry: PeerEntry = {
      pc,
      pendingCandidates: [],
      audioEl,
      streamCtrl: null,
      lastRxBytes: 0,
      rxConfirmed: false,
      playbackBlocked: false,
    };

    const localStream = getLocalStream();
    if (localStream) {
      localStream.getAudioTracks().forEach((track) => {
        try {
          pc.addTrack(track, localStream);
        } catch {}
      });
    }

    pc.ontrack = (ev) => {
      const remoteStream = ev.streams?.[0] || new MediaStream([ev.track]);
      entry.streamCtrl?.cleanup();
      audioEl.srcObject = remoteStream;
      entry.streamCtrl = attachCompressedRemoteStream(remoteStream, audioEl, () => {
        entry.playbackBlocked = true;
        onPlaybackBlocked();
      });
      void tryPlayEntry(peerId, entry);
    };

    pc.onicecandidate = (ev) => {
      if (ev.candidate && ws && ws.readyState === WebSocket.OPEN) {
        try {
          ws.send(
            JSON.stringify({
              type: 'candidate',
              target: peerId,
              candidate: ev.candidate.toJSON ? ev.candidate.toJSON() : ev.candidate,
            })
          );
        } catch {}
      }
    };

    const syncConnectionState = () => {
      const iceState = pc.iceConnectionState;
      const connState = pc.connectionState;
      if (
        iceState === 'connected' ||
        iceState === 'completed' ||
        connState === 'connected'
      ) {
        connectedWebRtc.add(peerId);
        onPeerConnected(peerId);
      } else if (
        iceState === 'disconnected' ||
        iceState === 'failed' ||
        iceState === 'closed' ||
        connState === 'failed' ||
        connState === 'closed'
      ) {
        connectedWebRtc.delete(peerId);
        if (entry.rxConfirmed) {
          entry.rxConfirmed = false;
          onRxFlowingChange(peerId, false);
        }
        if (iceState === 'failed') {
          try {
            (pc as RTCPeerConnection & { restartIce?: () => void }).restartIce?.();
          } catch {}
        }
      }
    };

    pc.oniceconnectionstatechange = syncConnectionState;
    pc.onconnectionstatechange = syncConnectionState;

    peers.set(peerId, entry);
    return entry;
  };

  const ensurePeer = (rawPeerId: string, rawMyPeerId: string, ws: WebSocket | null) => {
    const peerId = rawPeerId.trim().toLowerCase();
    const myPeerId = rawMyPeerId.trim().toLowerCase();
    if (!peerId || peerId === myPeerId) return;

    const alreadyHad = peers.has(peerId);
    const entry = createEntry(peerId, ws);

    // Ensure local audio track is attached if stream finished initializing after entry creation
    const localStream = getLocalStream();
    if (localStream) {
      const track = localStream.getAudioTracks()[0];
      if (track && entry.pc.getSenders().length === 0) {
        try {
          entry.pc.addTrack(track, localStream);
        } catch {}
      }
    }

    if (!alreadyHad && myPeerId < peerId && ws && ws.readyState === WebSocket.OPEN) {
      entry.pc
        .createOffer({ offerToReceiveAudio: true })
        .then((offer) =>
          entry.pc.setLocalDescription({
            type: offer.type,
            sdp: optimizeOpusSdp(offer.sdp),
          })
        )
        .then(() => {
          if (ws.readyState === WebSocket.OPEN && entry.pc.localDescription) {
            ws.send(
              JSON.stringify({
                type: 'offer',
                target: peerId,
                sdp: entry.pc.localDescription,
              })
            );
          }
        })
        .catch(() => {});
    }
  };

  const handleSignal = async (data: any, rawMyPeerId: string, ws: WebSocket | null) => {
    const fromPeer = String(data?.from || '').trim().toLowerCase();
    if (!fromPeer || fromPeer === rawMyPeerId.trim().toLowerCase()) return;

    const entry = createEntry(fromPeer, ws);
    const pc = entry.pc;

    try {
      if (data.type === 'offer' && data.sdp) {
        await pc.setRemoteDescription(new RTCSessionDescription(data.sdp));
        while (entry.pendingCandidates.length > 0) {
          const cand = entry.pendingCandidates.shift();
          if (cand) await pc.addIceCandidate(new RTCIceCandidate(cand)).catch(() => {});
        }
        const answer = await pc.createAnswer();
        await pc.setLocalDescription({
          type: answer.type,
          sdp: optimizeOpusSdp(answer.sdp),
        });
        if (ws && ws.readyState === WebSocket.OPEN && pc.localDescription) {
          ws.send(JSON.stringify({ type: 'answer', target: fromPeer, sdp: pc.localDescription }));
        }
      } else if (data.type === 'answer' && data.sdp) {
        if (pc.signalingState === 'have-local-offer') {
          await pc.setRemoteDescription(new RTCSessionDescription(data.sdp));
          while (entry.pendingCandidates.length > 0) {
            const cand = entry.pendingCandidates.shift();
            if (cand) await pc.addIceCandidate(new RTCIceCandidate(cand)).catch(() => {});
          }
        }
      } else if (data.type === 'candidate' && data.candidate) {
        if (pc.remoteDescription && pc.remoteDescription.type) {
          await pc.addIceCandidate(new RTCIceCandidate(data.candidate)).catch(() => {});
        } else {
          entry.pendingCandidates.push(data.candidate);
        }
      }
    } catch (err) {
      console.warn('[HuddleWebRTC] Signal error:', err);
    }
  };

  const replaceAudioTrack = async (newTrack: MediaStreamTrack, newStream: MediaStream) => {
    for (const { pc } of peers.values()) {
      const audioSender = pc.getSenders().find((s) => s.track?.kind === 'audio' || !s.track);
      if (audioSender) {
        await audioSender.replaceTrack(newTrack).catch(() => {});
      } else {
        try {
          pc.addTrack(newTrack, newStream);
        } catch {}
      }
    }
  };

  return {
    ensurePeer,
    handleSignal,
    removePeer,
    replaceAudioTrack,
    isPeerWebRtcConnected: (rawPeerId: string) => connectedWebRtc.has(rawPeerId.trim().toLowerCase()),
    isPeerRxFlowing: (rawPeerId: string) => {
      const entry = peers.get(rawPeerId.trim().toLowerCase());
      return Boolean(entry?.rxConfirmed);
    },
    hasAnyBlockedAudio: () => {
      for (const entry of peers.values()) {
        if (entry.playbackBlocked || (entry.audioEl.srcObject && entry.audioEl.paused)) {
          return true;
        }
      }
      return false;
    },
    resumeAudioElements: async () => {
      let allOk = true;
      for (const [peerId, entry] of peers.entries()) {
        if (entry.audioEl.srcObject) {
          const ok = await tryPlayEntry(peerId, entry);
          if (!ok) allOk = false;
        }
      }
      return allOk;
    },
    closeAll: () => {
      window.clearInterval(statsTimer);
      Array.from(peers.keys()).forEach(removePeer);
    },
  };
}

/** Downsample microphone float PCM cleanly with tanh soft-limiting to eliminate clipping ("xé"). */
export function encodeWidebandPcmBase64(input: Float32Array, sourceSampleRate: number, targetSampleRate = 20000): string {
  const ratio = sourceSampleRate / targetSampleRate;
  const outLength = Math.max(1, Math.floor(input.length / ratio));
  const pcm16 = new Int16Array(outLength);

  for (let i = 0; i < outLength; i++) {
    const srcIdx = i * ratio;
    const idx0 = Math.floor(srcIdx);
    const idx1 = Math.min(input.length - 1, idx0 + 1);
    const frac = srcIdx - idx0;
    const raw = input[idx0] * (1 - frac) + input[idx1] * frac;
    const sample = Math.tanh(raw * 0.85);
    pcm16[i] = sample < 0 ? sample * 0x8000 : sample * 0x7fff;
  }

  const uint8 = new Uint8Array(pcm16.buffer);
  let binary = '';
  for (let i = 0; i < uint8.byteLength; i++) {
    binary += String.fromCharCode(uint8[i]);
  }
  return btoa(binary);
}

/** Decode and schedule remote PCM packet through a continuous adaptive jitter buffer + compressor. */
export function playWidebandPcmPacket(
  playCtx: AudioContext,
  base64Data: string,
  sampleRate: number,
  fromPeer: string,
  peerPlayTimes: Record<string, number>
): void {
  if (playCtx.state === 'suspended') {
    playCtx.resume().catch(() => {});
  }

  const binStr = atob(base64Data);
  const bytes = new Uint8Array(binStr.length);
  for (let i = 0; i < binStr.length; i++) {
    bytes[i] = binStr.charCodeAt(i);
  }
  const alignedBuf = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength);
  const pcm16 = new Int16Array(alignedBuf);
  if (pcm16.length === 0) return;

  const float32 = new Float32Array(pcm16.length);
  for (let i = 0; i < pcm16.length; i++) {
    float32[i] = pcm16[i] / 32768.0;
  }

  const edge = Math.min(32, Math.floor(float32.length / 8));
  for (let i = 0; i < edge; i++) {
    const gain = 0.5 - 0.5 * Math.cos((Math.PI * i) / edge);
    float32[i] *= gain;
    float32[float32.length - 1 - i] *= gain;
  }

  const audioBuf = playCtx.createBuffer(1, float32.length, sampleRate || 20000);
  audioBuf.copyToChannel(float32, 0);

  const now = playCtx.currentTime;
  const lastEnd = peerPlayTimes[fromPeer] || 0;
  let startAt = lastEnd;
  if (lastEnd === 0) {
    startAt = now + 0.08;
  } else if (startAt < now + 0.002) {
    startAt = now + 0.06;
  } else if (startAt > now + 0.6) {
    startAt = now + 0.12;
  }

  const source = playCtx.createBufferSource();
  source.buffer = audioBuf;
  source.connect(getOrCreateCompressor(playCtx));
  source.start(startAt);
  peerPlayTimes[fromPeer] = startAt + audioBuf.duration;
}
