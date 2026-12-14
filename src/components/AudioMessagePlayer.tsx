import React, { useState, useRef, useEffect, useMemo } from 'react';
import { Play, Pause, Download, Mic } from 'lucide-react';
import { resolveApiUrl } from '../services/apiClient';
import { downloadFileSafely } from '../utils/fileDownloadHelper';

interface AudioMessagePlayerProps {
  attachment: {
    fileUrl?: string;
    name?: string;
    size?: string;
    duration?: number;
    waveform?: number[];
  };
  onShowToast: (type: 'success' | 'error' | 'info' | 'warning', title: string, message: string) => void;
}

let sharedAudioCtx: AudioContext | null = null;

function getSharedAudioContext(): AudioContext | null {
  if (typeof window === 'undefined') return null;
  const AudioCtxClass =
    window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  if (!AudioCtxClass) return null;
  if (!sharedAudioCtx || sharedAudioCtx.state === 'closed') {
    sharedAudioCtx = new AudioCtxClass();
  }
  return sharedAudioCtx;
}

export function resolveVoiceDisplayLabel(rawName?: string): string {
  const clean = (rawName || '').trim();
  if (
    !clean ||
    /^voice_\d+\.(?:webm|wav|ogg|mp3|m4a|aac)$/i.test(clean) ||
    /^voice_recording\.(?:webm|wav|ogg|mp3|m4a|aac)$/i.test(clean)
  ) {
    return 'Tin nhắn thoại';
  }
  return clean;
}

export const AudioMessagePlayer: React.FC<AudioMessagePlayerProps> = ({ attachment, onShowToast }) => {
  const normalizedUrl = useMemo(() => {
    const raw = (attachment.fileUrl || '').trim();
    if (!raw) return '';
    return raw.startsWith('blob:') || raw.startsWith('data:') ? raw : resolveApiUrl(raw);
  }, [attachment.fileUrl]);

  const audioRef = useRef<HTMLAudioElement | null>(null);
  const blobUrlRef = useRef<string | null>(null);
  const decodedBufferRef = useRef<AudioBuffer | null>(null);
  const sourceNodeRef = useRef<AudioBufferSourceNode | null>(null);
  const webAudioTickRef = useRef<number | null>(null);
  const webAudioStartCtxTimeRef = useRef<number>(0);
  const webAudioOffsetRef = useRef<number>(0);
  const isPlayingRef = useRef<boolean>(false);
  const usingWebAudioRef = useRef<boolean>(false);

  const [resolvedAudioUrl, setResolvedAudioUrl] = useState<string>(normalizedUrl);
  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(attachment.duration || 0);
  const [playbackRate, setPlaybackRate] = useState<number>(1);
  const playbackRateRef = useRef<number>(1);
  playbackRateRef.current = playbackRate;

  const [waveform, setWaveform] = useState<number[]>(
    attachment.waveform && attachment.waveform.length > 0
      ? attachment.waveform
      : [35, 50, 75, 90, 65, 45, 80, 100, 70, 55, 60, 85, 40, 35, 55, 80, 95, 65, 45, 75, 85, 60, 50, 40, 60, 75, 50, 35]
  );

  const stopWebAudioPlayback = (resetOffset = false) => {
    if (webAudioTickRef.current !== null) {
      window.clearInterval(webAudioTickRef.current);
      webAudioTickRef.current = null;
    }
    if (sourceNodeRef.current) {
      try {
        sourceNodeRef.current.onended = null;
        sourceNodeRef.current.stop();
        sourceNodeRef.current.disconnect();
      } catch {}
      sourceNodeRef.current = null;
    }
    if (resetOffset) {
      webAudioOffsetRef.current = 0;
      setCurrentTime(0);
    }
    usingWebAudioRef.current = false;
  };

  useEffect(() => {
    setResolvedAudioUrl(normalizedUrl);
    decodedBufferRef.current = null;
    stopWebAudioPlayback(true);
    setIsPlaying(false);
    isPlayingRef.current = false;

    if (!normalizedUrl) return;

    let isMounted = true;
    const prefetch = async () => {
      try {
        const res = await fetch(normalizedUrl, { mode: 'cors' });
        if (!res.ok) return;
        const buf = await res.arrayBuffer();
        if (!isMounted || buf.byteLength === 0) return;

        // Cache blob locally so <audio> plays from RAM without streaming/range errors
        const contentType = res.headers.get('content-type') || 'audio/webm';
        const blob = new Blob([buf], { type: contentType });
        if (blobUrlRef.current) {
          URL.revokeObjectURL(blobUrlRef.current);
        }
        const localUrl = URL.createObjectURL(blob);
        blobUrlRef.current = localUrl;
        if (!isPlayingRef.current) {
          setResolvedAudioUrl(localUrl);
        }

        // Pre-decode AudioBuffer using shared AudioContext for fallback playback + real waveform
        const ctx = getSharedAudioContext();
        if (ctx) {
          const decoded = await ctx.decodeAudioData(buf.slice(0));
          if (!isMounted) return;
          decodedBufferRef.current = decoded;
          if (!attachment.duration && decoded.duration > 0) {
            setDuration(Math.round(decoded.duration));
          }

          if (!attachment.waveform || attachment.waveform.length === 0) {
            const channelData = decoded.getChannelData(0);
            const barCount = 30;
            const blockSize = Math.floor(channelData.length / barCount);
            if (blockSize > 0) {
              const peaks: number[] = [];
              let maxVal = 0.001;
              for (let i = 0; i < barCount; i++) {
                let sum = 0;
                for (let j = 0; j < blockSize; j++) {
                  sum += Math.abs(channelData[i * blockSize + j]);
                }
                const avg = sum / blockSize;
                peaks.push(avg);
                if (avg > maxVal) maxVal = avg;
              }
              setWaveform(peaks.map((p) => Math.max(18, Math.min(100, Math.round((p / maxVal) * 100)))));
            }
          }
        }
      } catch (err) {
        console.warn('Audio prefetch notice:', err);
      }
    };

    void prefetch();

    return () => {
      isMounted = false;
      stopWebAudioPlayback(false);
      if (blobUrlRef.current) {
        URL.revokeObjectURL(blobUrlRef.current);
        blobUrlRef.current = null;
      }
    };
  }, [normalizedUrl, attachment.duration, attachment.waveform]);

  useEffect(() => {
    const audio = audioRef.current;
    if (!audio) return;

    const onLoadedMetadata = () => {
      if (audio.duration && !isNaN(audio.duration) && isFinite(audio.duration)) {
        setDuration(Math.round(audio.duration));
      }
    };

    const onTimeUpdate = () => {
      if (!usingWebAudioRef.current) {
        setCurrentTime(audio.currentTime);
      }
    };

    const onEnded = () => {
      setIsPlaying(false);
      isPlayingRef.current = false;
      setCurrentTime(0);
      webAudioOffsetRef.current = 0;
    };

    audio.addEventListener('loadedmetadata', onLoadedMetadata);
    audio.addEventListener('timeupdate', onTimeUpdate);
    audio.addEventListener('ended', onEnded);

    return () => {
      audio.removeEventListener('loadedmetadata', onLoadedMetadata);
      audio.removeEventListener('timeupdate', onTimeUpdate);
      audio.removeEventListener('ended', onEnded);
    };
  }, [resolvedAudioUrl]);

  const startWebAudioBuffer = (buffer: AudioBuffer, startOffsetSecs = 0) => {
    const ctx = getSharedAudioContext();
    if (!ctx) throw new Error('AudioContext unavailable');
    if (ctx.state === 'suspended') {
      void ctx.resume();
    }

    stopWebAudioPlayback(false);

    const safeOffset = Math.max(0, Math.min(buffer.duration - 0.01, startOffsetSecs));
    const source = ctx.createBufferSource();
    source.buffer = buffer;
    source.playbackRate.value = playbackRateRef.current;
    source.connect(ctx.destination);

    source.onended = () => {
      if (!usingWebAudioRef.current) return;
      if (webAudioTickRef.current !== null) {
        window.clearInterval(webAudioTickRef.current);
        webAudioTickRef.current = null;
      }
      sourceNodeRef.current = null;
      usingWebAudioRef.current = false;
      isPlayingRef.current = false;
      webAudioOffsetRef.current = 0;
      setIsPlaying(false);
      setCurrentTime(0);
    };

    usingWebAudioRef.current = true;
    isPlayingRef.current = true;
    webAudioStartCtxTimeRef.current = ctx.currentTime;
    webAudioOffsetRef.current = safeOffset;
    sourceNodeRef.current = source;
    source.start(0, safeOffset);
    setIsPlaying(true);

    webAudioTickRef.current = window.setInterval(() => {
      if (!usingWebAudioRef.current || !sharedAudioCtx) return;
      const elapsed = (sharedAudioCtx.currentTime - webAudioStartCtxTimeRef.current) * playbackRateRef.current;
      const pos = Math.min(buffer.duration, webAudioOffsetRef.current + elapsed);
      setCurrentTime(pos);
    }, 80);
  };

  const togglePlay = async () => {
    if (!normalizedUrl) return;

    // Synchronously unlock WebAudio inside the exact tap event before any await!
    const ctx = getSharedAudioContext();
    if (ctx && ctx.state === 'suspended') {
      void ctx.resume();
    }

    const audio = audioRef.current;

    if (isPlaying) {
      if (usingWebAudioRef.current && ctx) {
        const elapsed = (ctx.currentTime - webAudioStartCtxTimeRef.current) * playbackRateRef.current;
        webAudioOffsetRef.current = Math.min(
          decodedBufferRef.current?.duration || duration || 0,
          webAudioOffsetRef.current + elapsed
        );
        stopWebAudioPlayback(false);
      } else if (audio) {
        audio.pause();
      }
      setIsPlaying(false);
      isPlayingRef.current = false;
      return;
    }

    // Try native <audio> synchronously inside user gesture first (if not already forced onto WebAudio)
    if (audio) {
      try {
        audio.playbackRate = playbackRateRef.current;
        await audio.play();
        usingWebAudioRef.current = false;
        isPlayingRef.current = true;
        setIsPlaying(true);
        return;
      } catch {
        // Fall through to unlocked WebAudio buffer player (never blocked by post-fetch NotAllowedError!)
      }
    }

    try {
      let decoded = decodedBufferRef.current;
      if (!decoded && ctx) {
        const res = await fetch(normalizedUrl, { mode: 'cors' });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const buf = await res.arrayBuffer();
        decoded = await ctx.decodeAudioData(buf.slice(0));
        decodedBufferRef.current = decoded;
      }

      if (decoded) {
        startWebAudioBuffer(decoded, webAudioOffsetRef.current || currentTime || 0);
        return;
      }

      throw new Error('Cannot decode audio');
    } catch (e) {
      console.error('Audio playback error', e);
      setIsPlaying(false);
      isPlayingRef.current = false;
      onShowToast(
        'error',
        'Không thể phát âm thanh',
        'Thiết bị không hỗ trợ định dạng tệp ghi âm này. Thầy/Cô có thể bấm Tải về để nghe.'
      );
    }
  };

  const toggleSpeed = (e: React.MouseEvent) => {
    e.stopPropagation();
    const speeds = [1, 1.5, 2];
    const nextSpeed = speeds[(speeds.indexOf(playbackRate) + 1) % speeds.length];
    setPlaybackRate(nextSpeed);
    playbackRateRef.current = nextSpeed;
    if (audioRef.current) {
      audioRef.current.playbackRate = nextSpeed;
    }
    if (usingWebAudioRef.current && decodedBufferRef.current && sharedAudioCtx) {
      const elapsed = (sharedAudioCtx.currentTime - webAudioStartCtxTimeRef.current) * playbackRate;
      const currentPos = webAudioOffsetRef.current + elapsed;
      startWebAudioBuffer(decodedBufferRef.current, currentPos);
    }
  };

  const handleSeek = (e: React.ChangeEvent<HTMLInputElement>) => {
    const target = Number(e.target.value);
    setCurrentTime(target);
    webAudioOffsetRef.current = target;
    if (usingWebAudioRef.current && decodedBufferRef.current && isPlayingRef.current) {
      startWebAudioBuffer(decodedBufferRef.current, target);
    } else if (audioRef.current) {
      audioRef.current.currentTime = target;
    }
  };

  const handleDownload = (e: React.MouseEvent) => {
    e.stopPropagation();
    if (!normalizedUrl) return;
    const isWav = normalizedUrl.toLowerCase().includes('.wav');
    void downloadFileSafely(
      attachment.name || (isWav ? 'voice_recording.wav' : 'voice_recording.webm'),
      normalizedUrl,
      onShowToast
    );
  };

  const formatTime = (secs: number) => {
    const m = Math.floor(secs / 60);
    const s = Math.floor(secs % 60);
    return `${m}:${s < 10 ? '0' : ''}${s}`;
  };

  const progressPercent = duration > 0 ? (currentTime / duration) * 100 : 0;

  return (
    <div
      onClick={(e) => e.stopPropagation()}
      className="p-3 rounded-2xl bg-gradient-to-r from-teal-50/80 to-slate-50 border border-teal-200/80 shadow-2xs max-w-sm w-full select-none"
    >
      {resolvedAudioUrl && (
        <audio
          ref={audioRef}
          src={resolvedAudioUrl}
          preload="auto"
          playsInline
        />
      )}

      <div className="flex items-center gap-3">
        {/* Play/Pause circular button */}
        <button
          data-testid="audio-player-toggle-btn"
          type="button"
          onClick={togglePlay}
          className="w-10 h-10 rounded-full bg-teal-600 hover:bg-teal-700 active:scale-95 text-white flex items-center justify-center shrink-0 shadow-xs cursor-pointer transition-all"
          title={isPlaying ? 'Tạm dừng' : 'Phát ghi âm'}
        >
          {isPlaying ? (
            <Pause className="w-4 h-4 fill-current" />
          ) : (
            <Play className="w-4 h-4 fill-current ml-0.5" />
          )}
        </button>

        {/* Center waveform and track */}
        <div className="flex-1 min-w-0 space-y-1.5">
          <div className="flex items-center justify-between text-[11px] font-semibold text-slate-600">
            <span className="flex items-center gap-1 text-teal-800 truncate">
              <Mic className="w-3 h-3 text-teal-600 shrink-0" />
              <span className="truncate">{resolveVoiceDisplayLabel(attachment.name)}</span>
            </span>
            <span className="font-mono text-[10px] text-slate-500">
              {formatTime(currentTime)} / {formatTime(duration)}
            </span>
          </div>

          {/* Interactive Waveform / Slider */}
          <div className="relative h-6 flex items-center gap-0.5 cursor-pointer">
            <div className="absolute inset-0 flex items-center gap-0.5 pointer-events-none">
              {waveform.map((h, i) => {
                const barProgress = (i / waveform.length) * 100;
                const isPassed = barProgress <= progressPercent;
                return (
                  <span
                    key={i}
                    style={{ height: `${h}%` }}
                    className={`w-1 rounded-full transition-all duration-150 ${
                      isPassed ? 'bg-teal-600' : 'bg-slate-300'
                    }`}
                  />
                );
              })}
            </div>
            <input
              data-testid="audio-player-seek-input"
              type="range"
              min={0}
              max={duration || 1}
              step={0.1}
              value={currentTime}
              onChange={handleSeek}
              className="absolute inset-0 w-full opacity-0 cursor-pointer"
            />
          </div>
        </div>

        {/* Speed toggle and download */}
        <div className="flex flex-col items-center gap-1 shrink-0">
          <button
            data-testid="audio-player-speed-btn"
            type="button"
            onClick={toggleSpeed}
            className="px-1.5 py-0.5 rounded-md bg-white hover:bg-slate-200/80 text-[10px] font-bold text-slate-700 border border-slate-200 transition-colors cursor-pointer"
            title="Đổi tốc độ phát"
          >
            {playbackRate}x
          </button>
          <button
            data-testid="audio-player-download-btn"
            type="button"
            onClick={handleDownload}
            className="p-1 rounded-md hover:bg-slate-200 text-slate-500 hover:text-slate-800 transition-colors cursor-pointer"
            title="Tải đoạn ghi âm về máy"
          >
            <Download className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>
    </div>
  );
};
