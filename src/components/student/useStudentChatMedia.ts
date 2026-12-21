import { useCallback, useEffect, useRef, useState } from 'react';
import { apiClient, API_BASE } from '../../services/apiClient';
import { useQGroupAttachments } from '../qgroup/useQGroupAttachments';
import {
  cycleToNextMicrophone,
  getOptimalAudioDeviceId,
  setPreferredAudioDeviceId,
} from '../../utils/audioDeviceManager';
import { convertBlobToUniversalWav } from '../../utils/audioWavEncoder';
import type { QGroupAttachment } from '../../types';

interface UseStudentChatMediaParams {
  onSendUploadedAttachment: (att: QGroupAttachment, fallbackText?: string) => Promise<void>;
  onSendOptimisticAttachment?: (opts: {
    text: string;
    optimisticAtt: QGroupAttachment;
    uploadFn: () => Promise<QGroupAttachment | null>;
  }) => Promise<void>;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
}

const formatVoiceDuration = (secs: number) => {
  const m = Math.floor(secs / 60);
  const s = Math.floor(secs % 60);
  return `${m < 10 ? '0' : ''}${m}:${s < 10 ? '0' : ''}${s}`;
};

export function useStudentChatMedia({
  onSendUploadedAttachment,
  onSendOptimisticAttachment,
  onShowToast,
}: UseStudentChatMediaParams) {
  const attachments = useQGroupAttachments({ onShowToast });
  const [isRecording, setIsRecording] = useState(false);
  const [recordingSeconds, setRecordingSeconds] = useState(0);
  const [liveMicLevels, setLiveMicLevels] = useState<number[]>(new Array(16).fill(18));
  const [activeMicLabel, setActiveMicLabel] = useState<string>('Mặc định hệ thống');
  const [isUploadingToServer, setIsUploadingToServer] = useState(false);

  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const analyserStreamRef = useRef<MediaStream | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const animFrameRef = useRef<number | null>(null);
  const timerRef = useRef<number | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const waveformSamplesRef = useRef<number[]>([]);

  const stopTracksAndTimers = useCallback(() => {
    if (animFrameRef.current !== null) {
      cancelAnimationFrame(animFrameRef.current);
      animFrameRef.current = null;
    }
    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (audioCtxRef.current && audioCtxRef.current.state !== 'closed') {
      audioCtxRef.current.close().catch(() => {});
      audioCtxRef.current = null;
    }
    if (analyserStreamRef.current) {
      analyserStreamRef.current.getTracks().forEach((t) => t.stop());
      analyserStreamRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    recorderRef.current = null;
  }, []);

  useEffect(() => {
    return () => {
      stopTracksAndTimers();
    };
  }, [stopTracksAndTimers]);

  const uploadSingleFile = useCallback(
    async (file: File): Promise<QGroupAttachment | null> => {
      const fd = new FormData();
      fd.append('file', file);
      const res = await apiClient.fetch(`${API_BASE}/student/social/upload`, {
        method: 'POST',
        body: fd,
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data?.fileUrl) {
        onShowToast('error', 'Không tải được tệp', data?.detail || `Không thể tải ${file.name}.`);
        return null;
      }
      const mime = String(file.type || data.contentType || '');
      const kind: QGroupAttachment['type'] = mime.startsWith('image/')
        ? 'image'
        : mime.startsWith('video/')
        ? 'video'
        : mime.startsWith('audio/')
        ? 'audio'
        : 'file';
      const kb = Math.max(1, Math.round(file.size / 1024));
      const sizeLabel = kb >= 1024 ? `${(kb / 1024).toFixed(1)} MB` : `${kb} KB`;
      return {
        type: kind,
        id: `satt-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        name: data.name || file.name,
        size: sizeLabel,
        fileUrl: String(data.fileUrl),
        fileType: mime,
      };
    },
    [onShowToast]
  );

  const uploadPendingQueue = useCallback(async (): Promise<QGroupAttachment[]> => {
    if (attachments.selectedAttachments.length === 0) return [];
    setIsUploadingToServer(true);
    const uploaded: QGroupAttachment[] = [];
    try {
      for (const item of attachments.selectedAttachments) {
        if (item.rawFile) {
          const att = await uploadSingleFile(item.rawFile);
          if (att) uploaded.push(att);
        } else if (item.fileUrl) {
          uploaded.push({
            type: item.type,
            id: item.id,
            name: item.name,
            size: item.size,
            fileUrl: item.fileUrl,
            fileType: item.fileType,
          });
        }
      }
      attachments.setSelectedAttachments([]);
    } finally {
      setIsUploadingToServer(false);
    }
    return uploaded;
  }, [attachments, uploadSingleFile]);

  const startRecordingWithStream = useCallback(
    (stream: MediaStream) => {
      streamRef.current = stream;
      chunksRef.current = [];
      waveformSamplesRef.current = [];

      const track = stream.getAudioTracks()[0];
      if (track) {
        setActiveMicLabel(track.label || 'Micro mặc định');
        const settings = track.getSettings?.();
        if (settings?.deviceId) setPreferredAudioDeviceId(settings.deviceId);
      }

      try {
        const AudioCtxClass =
          window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
        if (AudioCtxClass) {
          const audioCtx = new AudioCtxClass();
          audioCtxRef.current = audioCtx;
          if (audioCtx.state === 'suspended') void audioCtx.resume();
          const cloned = stream.clone();
          analyserStreamRef.current = cloned;
          const src = audioCtx.createMediaStreamSource(cloned);
          const analyser = audioCtx.createAnalyser();
          analyser.fftSize = 256;
          analyser.smoothingTimeConstant = 0.55;
          src.connect(analyser);
          const timeData = new Uint8Array(analyser.fftSize);
          const freqData = new Uint8Array(analyser.frequencyBinCount);
          const pump = () => {
            analyser.getByteTimeDomainData(timeData);
            let sumSq = 0;
            for (let i = 0; i < timeData.length; i++) {
              const v = (timeData[i] - 128) / 128;
              sumSq += v * v;
            }
            const rms = Math.sqrt(sumSq / timeData.length);
            const scaled = Math.min(100, Math.max(8, Math.round(rms * 420)));
            waveformSamplesRef.current.push(scaled);
            analyser.getByteFrequencyData(freqData);
            const bars: number[] = [];
            const binStep = Math.max(1, Math.floor(freqData.length / 2 / 16));
            for (let i = 0; i < 16; i++) {
              const val = freqData[i * binStep] || 0;
              bars.push(Math.min(100, Math.max(14, Math.round((val / 200) * 100))));
            }
            setLiveMicLevels(bars);
            animFrameRef.current = requestAnimationFrame(pump);
          };
          animFrameRef.current = requestAnimationFrame(pump);
        }
      } catch {}

      let mimeOption: MediaRecorderOptions | undefined;
      for (const m of ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus']) {
        if (typeof MediaRecorder !== 'undefined' && MediaRecorder.isTypeSupported?.(m)) {
          mimeOption = { mimeType: m };
          break;
        }
      }
      const mr = mimeOption ? new MediaRecorder(stream, mimeOption) : new MediaRecorder(stream);
      recorderRef.current = mr;
      mr.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) chunksRef.current.push(ev.data);
      };
      mr.start(100);
      setIsRecording(true);
      setRecordingSeconds(0);
      timerRef.current = window.setInterval(() => {
        setRecordingSeconds((s) => s + 1);
      }, 1000);
    },
    []
  );

  const startRecording = useCallback(async () => {
    if (isRecording || typeof navigator === 'undefined' || !navigator.mediaDevices?.getUserMedia) {
      onShowToast('warning', 'Micro chưa sẵn sàng', 'Trình duyệt hiện chưa cấp quyền hoặc không hỗ trợ ghi âm.');
      return;
    }
    try {
      const { deviceId: optimalId } = await getOptimalAudioDeviceId();
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: optimalId
          ? { deviceId: { ideal: optimalId }, echoCancellation: true, noiseSuppression: true, autoGainControl: true }
          : { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      startRecordingWithStream(stream);
    } catch {
      stopTracksAndTimers();
      onShowToast('warning', 'Không mở được Micro', 'Vui lòng cấp quyền truy cập micro để gửi tin nhắn thoại.');
    }
  }, [isRecording, onShowToast, startRecordingWithStream, stopTracksAndTimers]);

  const cycleMic = useCallback(async () => {
    if (!isRecording) return;
    try {
      const nextDev = await cycleToNextMicrophone();
      if (!nextDev) {
        onShowToast('info', 'Chỉ phát hiện 1 Micro', 'Không có thiết bị micro khác trên máy.');
        return;
      }
      if (recorderRef.current && recorderRef.current.state !== 'inactive') {
        recorderRef.current.stop();
      }
      chunksRef.current = [];
      stopTracksAndTimers();
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { deviceId: { exact: nextDev.deviceId }, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      startRecordingWithStream(stream);
      onShowToast('success', 'Đã đổi Micro', nextDev.label || 'Micro mới');
    } catch {
      onShowToast('warning', 'Không đổi được Micro', 'Vui lòng thử lại.');
    }
  }, [isRecording, onShowToast, startRecordingWithStream, stopTracksAndTimers]);

  const cancelRecording = useCallback(() => {
    try {
      if (recorderRef.current && recorderRef.current.state !== 'inactive') {
        recorderRef.current.onstop = null;
        recorderRef.current.stop();
      }
    } catch {}
    chunksRef.current = [];
    waveformSamplesRef.current = [];
    stopTracksAndTimers();
    setIsRecording(false);
    setRecordingSeconds(0);
  }, [stopTracksAndTimers]);

  const stopAndSendRecording = useCallback(async () => {
    const mr = recorderRef.current;
    if (!mr || mr.state === 'inactive') return;
    const duration = recordingSeconds;
    const samples = [...waveformSamplesRef.current];

    const targetCount = 30;
    let finalWaveform: number[] = [];
    if (samples.length > 0) {
      const step = samples.length / targetCount;
      let maxVal = 1;
      for (let i = 0; i < targetCount; i++) {
        const val = samples[Math.min(samples.length - 1, Math.floor(i * step))] || 0;
        finalWaveform.push(val);
        if (val > maxVal) maxVal = val;
      }
      finalWaveform = finalWaveform.map((v) => Math.max(18, Math.min(100, Math.round((v / maxVal) * 100))));
    } else {
      finalWaveform = [35, 50, 75, 90, 65, 45, 80, 100, 70, 55, 60, 85, 40, 35, 55, 80, 95, 65, 45, 75, 85, 60, 50, 40, 60, 75, 50, 35];
    }

    const actualMime = mr.mimeType || 'audio/webm';
    await new Promise<void>((resolve) => {
      mr.onstop = () => resolve();
      try {
        mr.stop();
      } catch {
        resolve();
      }
    });

    const audioBlob = new Blob(chunksRef.current, { type: actualMime });
    chunksRef.current = [];
    waveformSamplesRef.current = [];
    stopTracksAndTimers();
    setIsRecording(false);
    setRecordingSeconds(0);

    if (audioBlob.size < 128) {
      onShowToast('warning', 'Ghi âm quá ngắn', 'Vui lòng nói lâu hơn một chút rồi bấm gửi.');
      return;
    }

    const dur = Math.max(1, duration);
    const voiceTitle = `Ghi âm (${formatVoiceDuration(dur)})`;
    const localUrl = URL.createObjectURL(audioBlob);
    const kb = Math.max(1, Math.round(audioBlob.size / 1024));
    const sizeLabel = kb >= 1024 ? `${(kb / 1024).toFixed(1)} MB` : `${kb} KB`;
    const optimisticVoiceAtt: QGroupAttachment = {
      type: 'audio',
      id: `satt-voice-${Date.now()}`,
      name: voiceTitle,
      size: sizeLabel,
      fileUrl: localUrl,
      localPreviewUrl: localUrl,
      fileType: actualMime,
      duration: dur,
      waveform: finalWaveform,
    };

    const uploadVoiceTask = async (): Promise<QGroupAttachment | null> => {
      setIsUploadingToServer(true);
      try {
        let uploadBlob: Blob = audioBlob;
        let uploadExt = 'wav';
        let uploadMime = 'audio/wav';
        try {
          const converted = await convertBlobToUniversalWav(audioBlob, actualMime);
          uploadBlob = converted.blob;
          uploadExt = converted.ext;
          uploadMime = converted.mime;
        } catch {
          uploadExt = actualMime.includes('mp4') ? 'm4a' : actualMime.includes('ogg') ? 'ogg' : 'webm';
          uploadMime = actualMime;
        }

        const voiceFile = new File([uploadBlob], `voice_${Date.now()}.${uploadExt}`, { type: uploadMime });
        const uploaded = await uploadSingleFile(voiceFile);
        if (!uploaded) return null;
        uploaded.type = 'audio';
        uploaded.name = voiceTitle;
        uploaded.duration = dur;
        uploaded.waveform = finalWaveform;
        uploaded.localPreviewUrl = localUrl;
        return uploaded;
      } finally {
        setIsUploadingToServer(false);
      }
    };

    if (onSendOptimisticAttachment) {
      await onSendOptimisticAttachment({
        text: `🎙️ Tin nhắn thoại (${formatVoiceDuration(dur)})`,
        optimisticAtt: optimisticVoiceAtt,
        uploadFn: uploadVoiceTask,
      });
    } else {
      const uploaded = await uploadVoiceTask();
      if (uploaded) {
        await onSendUploadedAttachment(uploaded, `🎙️ Tin nhắn thoại (${formatVoiceDuration(dur)})`);
      }
    }
  }, [onSendOptimisticAttachment, onSendUploadedAttachment, onShowToast, recordingSeconds, stopTracksAndTimers, uploadSingleFile]);

  return {
    attachments,
    removeAttachment: (index: number) =>
      attachments.setSelectedAttachments((prev) => prev.filter((_, i) => i !== index)),
    clearAttachments: () => attachments.setSelectedAttachments([]),
    isRecording,
    recordingSeconds,
    liveMicLevels,
    activeMicLabel,
    cycleMic,
    isUploadingToServer: isUploadingToServer || attachments.isUploadingAttachment,
    uploadProgressText: attachments.uploadProgressText || (isUploadingToServer ? 'Đang tải tin nhắn thoại...' : ''),
    uploadSingleFile,
    uploadPendingQueue,
    startRecording,
    cancelRecording,
    stopAndSendRecording,
  };
}
