import { useState } from 'react';
import { compressImageFile } from '../../utils/imageCompressor';
import type { UserSubscriptionInfo } from '../../types';

export interface SelectedAttachmentItem {
  type: 'textbook' | 'file' | 'image' | 'video' | 'audio';
  id: string;
  name: string;
  size: string;
  rawBytes?: number;
  rawFile?: File;
  localPreviewUrl?: string;
  fileUrl?: string;
  fileType?: string;
  totalPages?: number;
  authorName?: string;
  duration?: number;
  userId?: string;
  versionNumber?: number;
  lineageId?: string;
}

interface UseQGroupAttachmentsParams {
  subscriptionInfo?: UserSubscriptionInfo | null;
  onShowToast: (
    type: 'success' | 'info' | 'warning' | 'error',
    title: string,
    message: string,
    onClick?: () => void
  ) => void;
}

export function useQGroupAttachments({
  onShowToast,
}: UseQGroupAttachmentsParams) {
  const [selectedAttachments, setSelectedAttachments] = useState<SelectedAttachmentItem[]>([]);
  const [isUploadingAttachment, setIsUploadingAttachment] = useState(false);
  const [uploadProgressText, setUploadProgressText] = useState('');

  // Đồng bộ tuyệt đối với giới hạn 25MB/tệp của Backend để tối ưu RAM Gateway (512MB) & Document Service
  const MAX_ATTACHMENTS_COUNT = 5;
  const MAX_SINGLE_FILE_SIZE_MB = 25;
  const MAX_SINGLE_FILE_SIZE = MAX_SINGLE_FILE_SIZE_MB * 1024 * 1024;
  const MAX_TOTAL_BATCH_SIZE_MB = 50;
  const MAX_TOTAL_BATCH_SIZE = MAX_TOTAL_BATCH_SIZE_MB * 1024 * 1024;

  const handleFilesSelect = async (rawFiles: File[]) => {
    if (!rawFiles || rawFiles.length === 0) return;

    const availableSlots = MAX_ATTACHMENTS_COUNT - selectedAttachments.length;
    if (availableSlots <= 0) {
      onShowToast(
        'warning',
        'Quá số lượng tệp cho phép',
        `Chỉ được đính kèm tối đa ${MAX_ATTACHMENTS_COUNT} tệp trong 1 lượt gửi.`
      );
      return;
    }

    if (rawFiles.length > availableSlots) {
      onShowToast(
        'warning',
        'Quá số lượng tệp cho phép',
        `Chỉ được đính kèm tối đa ${MAX_ATTACHMENTS_COUNT} tệp. Hiện đã chọn ${selectedAttachments.length} tệp.`
      );
      return;
    }

    setIsUploadingAttachment(true);
    setUploadProgressText('Đang chuẩn bị và tối ưu ảnh...');
    try {
      const processedFiles: File[] = [];
      for (const f of rawFiles) {
        if (f.type.startsWith('image/')) {
          try {
            const compressed = await compressImageFile(f);
            processedFiles.push(compressed);
          } catch {
            processedFiles.push(f);
          }
        } else {
          processedFiles.push(f);
        }
      }

      const validFiles: File[] = [];
      const oversizedNames: string[] = [];
      for (const f of processedFiles) {
        if (f.size > MAX_SINGLE_FILE_SIZE) {
          const mb = (f.size / (1024 * 1024)).toFixed(1);
          oversizedNames.push(`${f.name} (${mb}MB)`);
        } else {
          validFiles.push(f);
        }
      }

      if (oversizedNames.length > 0) {
        onShowToast(
          'error',
          `Vượt quá giới hạn ${MAX_SINGLE_FILE_SIZE_MB}MB`,
          `Không thể gắn: ${oversizedNames.join(', ')} (tối đa ${MAX_SINGLE_FILE_SIZE_MB}MB mỗi tệp).`
        );
      }

      if (validFiles.length === 0) return;

      const existingBytes = selectedAttachments.reduce((acc, a) => acc + (a.rawBytes || 0), 0);
      let runningBytes = existingBytes;
      const acceptedFiles: File[] = [];
      const overflowNames: string[] = [];

      for (const f of validFiles) {
        if (runningBytes + f.size > MAX_TOTAL_BATCH_SIZE) {
          overflowNames.push(f.name);
        } else {
          runningBytes += f.size;
          acceptedFiles.push(f);
        }
      }

      if (overflowNames.length > 0) {
        onShowToast(
          'warning',
          `Vượt tổng dung lượng ${MAX_TOTAL_BATCH_SIZE_MB}MB/đợt`,
          `Đã bỏ qua: ${overflowNames.join(', ')} để đảm bảo tốc độ gửi.`
        );
      }

      if (acceptedFiles.length === 0) return;

      const nextItems: SelectedAttachmentItem[] = acceptedFiles.map((file) => {
        const isImage = file.type.startsWith('image/');
        const isVideo = file.type.startsWith('video/');
        const isAudio = file.type.startsWith('audio/');
        const type = isImage ? 'image' : isVideo ? 'video' : isAudio ? 'audio' : 'file';
        const formattedSize =
          file.size > 1024 * 1024
            ? `${(file.size / (1024 * 1024)).toFixed(1)} MB`
            : `${Math.max(1, Math.round(file.size / 1024))} KB`;
        const localUrl = typeof URL !== 'undefined' ? URL.createObjectURL(file) : undefined;
        return {
          type,
          id: `att-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
          name: file.name,
          size: formattedSize,
          rawBytes: file.size,
          rawFile: file,
          localPreviewUrl: localUrl,
          fileUrl: localUrl,
          fileType: file.type || 'application/octet-stream',
        };
      });

      setSelectedAttachments((prev) => [...prev, ...nextItems]);
    } finally {
      setIsUploadingAttachment(false);
      setUploadProgressText('');
    }
  };

  const handleFileSelect = async (file: File) => {
    return handleFilesSelect([file]);
  };

  const handleComposerPaste = (e: React.ClipboardEvent<HTMLTextAreaElement>) => {
    const items = e.clipboardData?.items;
    if (!items) return;
    const pastedFiles: File[] = [];
    const stamp = new Date().toLocaleTimeString('vi-VN').replace(/:/g, '-');
    for (let i = 0; i < items.length; i++) {
      const item = items[i];
      if (item.type.indexOf('image') !== -1) {
        const blob = item.getAsFile();
        if (blob) {
          pastedFiles.push(
            new File([blob], `screenshot-${stamp}-${pastedFiles.length + 1}.png`, {
              type: blob.type || 'image/png',
            })
          );
        }
      }
    }
    if (pastedFiles.length > 0) {
      e.preventDefault();
      void handleFilesSelect(pastedFiles);
      onShowToast(
        'info',
        'Đã dán ảnh',
        pastedFiles.length === 1
          ? 'Ảnh chụp màn hình đã được đính kèm.'
          : `Đã đính kèm ${pastedFiles.length} ảnh chụp màn hình.`
      );
    }
  };

  return {
    selectedAttachments,
    setSelectedAttachments,
    selectedAttachment: selectedAttachments[0] || null,
    isUploadingAttachment,
    uploadProgressText,
    handleFilesSelect,
    handleFileSelect,
    handleComposerPaste,
  };
}
