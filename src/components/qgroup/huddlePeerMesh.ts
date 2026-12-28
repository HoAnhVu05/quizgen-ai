import {
  attachCompressedRemoteStream,
  type CompressedStreamController,
} from './huddleAudioEngine';

const ICE_SERVERS: RTCIceServer[] = [
  { urls: 'stun:stun.l.google.com:19302' },
  { urls: 'stun:stun1.l.google.com:19302' },
  { urls: 'stun:stun2.l.google.com:19302' },
];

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
    if (container) container.appendChild(audioEl);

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
      if (iceState === 'connected' || iceState === 'completed' || connState === 'connected') {
        connectedWebRtc.add(peerId);
        onPeerConnected(peerId);
      } else if (['disconnected', 'failed', 'closed'].includes(iceState) || ['failed', 'closed'].includes(connState)) {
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
            ws.send(JSON.stringify({ type: 'offer', target: peerId, sdp: entry.pc.localDescription }));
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
        await pc.setLocalDescription({ type: answer.type, sdp: optimizeOpusSdp(answer.sdp) });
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
    isPeerRxFlowing: (rawPeerId: string) => Boolean(peers.get(rawPeerId.trim().toLowerCase())?.rxConfirmed),
    hasAnyBlockedAudio: () => {
      for (const entry of peers.values()) {
        if (entry.playbackBlocked || (entry.audioEl.srcObject && entry.audioEl.paused)) return true;
      }
      return false;
    },
    resumeAudioElements: async () => {
      let allOk = true;
      for (const [peerId, entry] of peers.entries()) {
        if (entry.audioEl.srcObject && !(await tryPlayEntry(peerId, entry))) allOk = false;
      }
      return allOk;
    },
    closeAll: () => {
      window.clearInterval(statsTimer);
      Array.from(peers.keys()).forEach(removePeer);
    },
  };
}
