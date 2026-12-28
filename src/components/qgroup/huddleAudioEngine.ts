/**
 * Huddle Audio Engine:
 * 1. Primary: True WebRTC P2P (`huddlePeerMesh.ts`)
 * 2. Verification: Only turns off WebSocket PCM fallback after inbound-rtp audio is confirmed.
 * 3. Fallback: 20kHz Wideband PCM relay over WebSocket with adaptive 60-600ms jitter buffer.
 */

export { createHuddlePeerMesh, type HuddlePeerMesh } from './huddlePeerMesh';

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

    if (wireWebAudio()) return true;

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
  if (lastEnd === 0) startAt = now + 0.08;
  else if (startAt < now + 0.002) startAt = now + 0.06;
  else if (startAt > now + 0.6) startAt = now + 0.12;

  const source = playCtx.createBufferSource();
  source.buffer = audioBuf;
  source.connect(getOrCreateCompressor(playCtx));
  source.start(startAt);
  peerPlayTimes[fromPeer] = startAt + audioBuf.duration;
}
