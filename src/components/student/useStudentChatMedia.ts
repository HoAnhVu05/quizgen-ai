import { useCallback, useRef, useState } from 'react';
import { apiClient, API_BASE } from '../../services/apiClient';
import { useQGroupAttachments } from '../qgroup/useQGroupAttachments';
import type { QGroupAttachment } from '../../types';

interface UseStudentChatMediaParams {
  onSendUploadedAttachment: (att: QGroupAttachment, fallbackText?: string) => Promise<void>;
  onShowToast: (type: 'success' | 'info' | 'warning' | 'error', title: string, message: string) => void;
}

export function useStudentChatMedia({
  onSendUploadedAttachment,
  onShowToast,
}: UseStudentChatMediaParams) {
  const attachments = useQGroupAttachments({ onShowToast });
  const [isRecording, setIsRecording] = useState(false);
  const [recordingSeconds, setRecordingSeconds] = useState(0);
  const [liveMicLevels, setLiveMicLevels] = useState<number[]>(new Array(16).fill(18));
  const [isUploadingToServer, setIsUploadingToServer] = useState(false);

  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<number | null>(null);

  const stopTracksAndTimers = useCallback(() => {
    if (timerRef.current) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    recorderRef.current = null;
  }, []);

  const uploadSingleFile = useCallback(async (file: File): Promise<QGroupAttachment | null> => {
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
  }, [onShowToast]);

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

  const startRecording = useCallback(async () => {
    if (isRecording || typeof navigator === 'undefined' || !navigator.mediaDevices?.getUserMedia) {
      onShowToast('warning', 'Micro chưa sẵn sàng', 'Trình duyệt hiện chưa cấp quyền hoặc không hỗ trợ ghi âm.');
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      chunksRef.current = [];
      const mr = new MediaRecorder(stream);
      recorderRef.current = mr;
      mr.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) chunksRef.current.push(ev.data);
      };
      mr.start(250);
      setIsRecording(true);
      setRecordingSeconds(0);
      timerRef.current = window.setInterval(() => {
        setRecordingSeconds((s) => s + 1);
        setLiveMicLevels(Array.from({ length: 16 }, () => 22 + Math.floor(Math.random() * 68)));
      }, 1000);
    } catch {
      stopTracksAndTimers();
      onShowToast('warning', 'Không mở được Micro', 'Vui lòng cấp quyền truy cập micro để gửi tin nhắn thoại.');
    }
  }, [isRecording, onShowToast, stopTracksAndTimers]);

  const cancelRecording = useCallback(() => {
    try {
      if (recorderRef.current && recorderRef.current.state !== 'inactive') {
        recorderRef.current.stop();
      }
    } catch {}
    chunksRef.current = [];
    stopTracksAndTimers();
    setIsRecording(false);
    setRecordingSeconds(0);
  }, [stopTracksAndTimers]);

  const stopAndSendRecording = useCallback(async () => {
    const mr = recorderRef.current;
    const duration = recordingSeconds;
    if (!mr) return;
    await new Promise<void>((resolve) => {
      mr.onstop = () => resolve();
      try {
        if (mr.state !== 'inactive') mr.stop();
        else resolve();
      } catch {
        resolve();
      }
    });
    const blob = new Blob(chunksRef.current, { type: mr.mimeType || 'audio/webm' });
    chunksRef.current = [];
    stopTracksAndTimers();
    setIsRecording(false);
    setRecordingSeconds(0);

    if (blob.size < 256) return;
    setIsUploadingToServer(true);
    try {
      const ext = (mr.mimeType || '').includes('mp4') ? 'm4a' : 'webm';
      const voiceFile = new File([blob], `voice-${Date.now()}.${ext}`, { type: blob.type || 'audio/webm' });
      const uploaded = await uploadSingleFile(voiceFile);
      if (uploaded) {
        uploaded.type = 'audio';
        uploaded.duration = Math.max(1, duration);
        await onSendUploadedAttachment(uploaded, '');
      }
    } finally {
      setIsUploadingToServer(false);
    }
  }, [onSendUploadedAttachment, recordingSeconds, stopTracksAndTimers, uploadSingleFile]);

  return {
    attachments,
    removeAttachment: (index: number) =>
      attachments.setSelectedAttachments((prev) => prev.filter((_, i) => i !== index)),
    clearAttachments: () => attachments.setSelectedAttachments([]),
    isRecording,
    recordingSeconds,
    liveMicLevels,
    isUploadingToServer: isUploadingToServer || attachments.isUploadingAttachment,
    uploadProgressText: attachments.uploadProgressText || (isUploadingToServer ? 'Đang gửi tệp đính kèm...' : ''),
    uploadPendingQueue,
    startRecording,
    cancelRecording,
    stopAndSendRecording,
  };
}
