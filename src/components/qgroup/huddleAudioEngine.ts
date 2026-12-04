/**
 * Huddle Audio Engine:
 * 1. Primary: True WebRTC P2P (RTCPeerConnection + 48kHz Opus + native NetEQ jitter buffer)
 *    using /ws/huddle/{roomId} signaling (offer/answer/candidate).
 * 2. Fallback: 24kHz Wideband PCM relay over WebSocket with adaptive 90-480ms jitter buffer
 *    while P2P ICE is connecting or blocked behind strict symmetric NATs.
 */

const ICE_SERVERS: RTCIceServer[] = [
  { urls: 'stun:stun.l.google.com:19302' },
  { urls: 'stun:stun1.l.google.com:19302' },
];

export interface HuddlePeerMesh {
  ensurePeer: (remotePeerId: string, myPeerId: string, ws: WebSocket | null) => void;
  handleSignal: (data: any, myPeerId: string, ws: WebSocket | null) => Promise<void>;
  removePeer: (remotePeerId: string) => void;
  isPeerWebRtcConnected: (remotePeerId: string) => boolean;
  hasUnconnectedPeer: (peerIds: string[]) => boolean;
  resumeAudioElements: () => void;
  closeAll: () => void;
}

export function createHuddlePeerMesh(
  getLocalStream: () => MediaStream | null,
  onPeerConnected: (peerId: string) => void
): HuddlePeerMesh {
  const peers = new Map<
    string,
    { pc: RTCPeerConnection; pendingCandidates: RTCIceCandidateInit[]; audioEl: HTMLAudioElement }
  >();
  const connectedWebRtc = new Set<string>();

  const removePeer = (rawPeerId: string) => {
    const peerId = rawPeerId.trim().toLowerCase();
    connectedWebRtc.delete(peerId);
    const entry = peers.get(peerId);
    if (entry) {
      try {
        entry.audioEl.pause();
        entry.audioEl.srcObject = null;
      } catch {}
      try {
        entry.pc.close();
      } catch {}
      peers.delete(peerId);
    }
  };

  const createEntry = (peerId: string, ws: WebSocket | null) => {
    const existing = peers.get(peerId);
    if (existing) return existing;

    const pc = new RTCPeerConnection({ iceServers: ICE_SERVERS });
    const audioEl = new Audio();
    audioEl.autoplay = true;
    (audioEl as any).playsInline = true;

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
      audioEl.srcObject = remoteStream;
      audioEl.play().catch(() => {});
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
      }
    };

    pc.oniceconnectionstatechange = syncConnectionState;
    pc.onconnectionstatechange = syncConnectionState;

    const entry = { pc, pendingCandidates: [] as RTCIceCandidateInit[], audioEl };
    peers.set(peerId, entry);
    return entry;
  };

  const ensurePeer = (rawPeerId: string, rawMyPeerId: string, ws: WebSocket | null) => {
    const peerId = rawPeerId.trim().toLowerCase();
    const myPeerId = rawMyPeerId.trim().toLowerCase();
    if (!peerId || peerId === myPeerId) return;

    const alreadyHad = peers.has(peerId);
    const entry = createEntry(peerId, ws);

    // Deterministic initiator avoids offer glare: smaller peerId creates the offer
    if (!alreadyHad && myPeerId < peerId && ws && ws.readyState === WebSocket.OPEN) {
      entry.pc
        .createOffer({ offerToReceiveAudio: true })
        .then((offer) => entry.pc.setLocalDescription(offer))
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
        await pc.setLocalDescription(answer);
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

  return {
    ensurePeer,
    handleSignal,
    removePeer,
    isPeerWebRtcConnected: (rawPeerId: string) => connectedWebRtc.has(rawPeerId.trim().toLowerCase()),
    hasUnconnectedPeer: (peerIds: string[]) =>
      peerIds.some((id) => !connectedWebRtc.has(String(id || '').trim().toLowerCase())),
    resumeAudioElements: () => {
      peers.forEach(({ audioEl }) => {
        audioEl.play().catch(() => {});
      });
    },
    closeAll: () => {
      Array.from(peers.keys()).forEach(removePeer);
    },
  };
}

/** Downsample microphone float PCM cleanly to 24kHz Int16 Base64 without harsh clipping. */
export function encodeWidebandPcmBase64(input: Float32Array, sourceSampleRate: number, targetSampleRate = 24000): string {
  const ratio = sourceSampleRate / targetSampleRate;
  const outLength = Math.max(1, Math.floor(input.length / ratio));
  const pcm16 = new Int16Array(outLength);

  for (let i = 0; i < outLength; i++) {
    const srcIdx = i * ratio;
    const idx0 = Math.floor(srcIdx);
    const idx1 = Math.min(input.length - 1, idx0 + 1);
    const frac = srcIdx - idx0;
    const sample = Math.max(-0.98, Math.min(0.98, input[idx0] * (1 - frac) + input[idx1] * frac));
    pcm16[i] = sample < 0 ? sample * 0x8000 : sample * 0x7fff;
  }

  const uint8 = new Uint8Array(pcm16.buffer);
  let binary = '';
  for (let i = 0; i < uint8.byteLength; i++) {
    binary += String.fromCharCode(uint8[i]);
  }
  return btoa(binary);
}

/** Decode and schedule remote PCM packet through an adaptive 90-480ms jitter buffer. */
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

  // Smooth micro-fade at packet edges avoids clicking without cutting speech
  const edge = Math.min(24, Math.floor(float32.length / 6));
  for (let i = 0; i < edge; i++) {
    const gain = i / edge;
    float32[i] *= gain;
    float32[float32.length - 1 - i] *= gain;
  }

  const audioBuf = playCtx.createBuffer(1, float32.length, sampleRate || 24000);
  audioBuf.copyToChannel(float32, 0);

  const now = playCtx.currentTime;
  const lastEnd = peerPlayTimes[fromPeer] || 0;
  let startAt = lastEnd;
  if (startAt < now + 0.015 || startAt > now + 0.48) {
    startAt = now + 0.09;
  }

  const source = playCtx.createBufferSource();
  source.buffer = audioBuf;
  source.connect(playCtx.destination);
  source.start(startAt);
  peerPlayTimes[fromPeer] = startAt + audioBuf.duration;
}
