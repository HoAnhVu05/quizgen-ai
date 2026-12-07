/**
 * Universal WAV Audio Encoder
 * Converts captured MediaRecorder blobs (WebM/Opus/Ogg/M4A) into standard 22.05kHz mono
 * 16-bit PCM WAV so voice messages play natively across Chrome, Edge, Android, and iOS Safari.
 */

function writeAsciiString(view: DataView, offset: number, text: string): void {
  for (let i = 0; i < text.length; i++) {
    view.setUint8(offset + i, text.charCodeAt(i));
  }
}

export function encodeMonoPcmWav(samples: Float32Array, sampleRate: number): Blob {
  const byteLength = 44 + samples.length * 2;
  const buffer = new ArrayBuffer(byteLength);
  const view = new DataView(buffer);

  writeAsciiString(view, 0, 'RIFF');
  view.setUint32(4, 36 + samples.length * 2, true);
  writeAsciiString(view, 8, 'WAVE');
  writeAsciiString(view, 12, 'fmt ');
  view.setUint32(16, 16, true); // PCM header size
  view.setUint16(20, 1, true); // PCM format
  view.setUint16(22, 1, true); // Mono
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true); // Byte rate
  view.setUint16(32, 2, true); // Block align
  view.setUint16(34, 16, true); // Bits per sample
  writeAsciiString(view, 36, 'data');
  view.setUint32(40, samples.length * 2, true);

  let offset = 44;
  for (let i = 0; i < samples.length; i++) {
    const clamped = Math.max(-1, Math.min(1, Math.tanh(samples[i] * 0.95)));
    view.setInt16(offset, clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff, true);
    offset += 2;
  }

  return new Blob([buffer], { type: 'audio/wav' });
}

export async function convertBlobToUniversalWav(
  sourceBlob: Blob,
  fallbackMime: string
): Promise<{ blob: Blob; ext: string; mime: string }> {
  const fallbackExt = fallbackMime.includes('mp4')
    ? 'm4a'
    : fallbackMime.includes('ogg')
      ? 'ogg'
      : 'webm';

  const AudioCtxClass =
    window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  if (!AudioCtxClass) {
    return { blob: sourceBlob, ext: fallbackExt, mime: fallbackMime };
  }

  let ctx: AudioContext | null = null;
  try {
    const rawBuffer = await sourceBlob.arrayBuffer();
    ctx = new AudioCtxClass();
    const decoded = await ctx.decodeAudioData(rawBuffer.slice(0));
    const channels = decoded.numberOfChannels || 1;
    const srcLen = decoded.length;
    if (srcLen <= 0) {
      return { blob: sourceBlob, ext: fallbackExt, mime: fallbackMime };
    }

    // Mix down to mono first
    const mono = new Float32Array(srcLen);
    for (let ch = 0; ch < channels; ch++) {
      const chData = decoded.getChannelData(ch);
      for (let i = 0; i < srcLen; i++) {
        mono[i] += chData[i] / channels;
      }
    }

    // Resample cleanly to 22050 Hz (lightweight & compatible with all browsers)
    const targetRate = 22050;
    let outputSamples = mono;
    let outRate = decoded.sampleRate;
    if (decoded.sampleRate > targetRate) {
      const ratio = decoded.sampleRate / targetRate;
      const outLength = Math.max(1, Math.floor(mono.length / ratio));
      const resampled = new Float32Array(outLength);
      for (let i = 0; i < outLength; i++) {
        const srcIdx = i * ratio;
        const i0 = Math.floor(srcIdx);
        const i1 = Math.min(mono.length - 1, i0 + 1);
        const frac = srcIdx - i0;
        resampled[i] = mono[i0] * (1 - frac) + mono[i1] * frac;
      }
      outputSamples = resampled;
      outRate = targetRate;
    }

    const wavBlob = encodeMonoPcmWav(outputSamples, outRate);
    return { blob: wavBlob, ext: 'wav', mime: 'audio/wav' };
  } catch {
    return { blob: sourceBlob, ext: fallbackExt, mime: fallbackMime };
  } finally {
    if (ctx) {
      ctx.close().catch(() => {});
    }
  }
}
