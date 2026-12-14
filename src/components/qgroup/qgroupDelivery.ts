import apiClient, { API_BASE } from '../../services/apiClient';
import type { QGroup, QGroupMessage } from '../../types';
import { isSameQGroup, sanitizeMessageForServer } from './qgroupHelpers';

const pendingRawFiles = new Map<string, File>();

export function registerPendingRawFile(msgId: string, file: File): void {
  pendingRawFiles.set(msgId, file);
}

export function clearPendingRawFile(msgId: string): void {
  pendingRawFiles.delete(msgId);
}

export function getPendingRawFile(msgId: string): File | undefined {
  return pendingRawFiles.get(msgId);
}

interface DeliverMessageParams {
  targetGroupId: string;
  msg: QGroupMessage;
  rawFile?: File;
  updateGroups: (updater: (prev: QGroup[]) => QGroup[]) => void;
  onShowToast?: (
    type: 'success' | 'info' | 'warning' | 'error',
    title: string,
    message: string
  ) => void;
}

function patchMessageInGroups(
  groups: QGroup[],
  groupId: string,
  msgId: string,
  patch: (curr: QGroupMessage) => QGroupMessage
): QGroup[] {
  return groups.map((g) => {
    if (!isSameQGroup(g, groupId)) return g;
    return {
      ...g,
      messages: (g.messages || []).map((m) => (m.id === msgId ? patch(m) : m)),
    };
  });
}

/**
 * Tải tệp đính kèm (nếu cần) kèm tiến độ % thực tế rồi gửi bản ghi tin nhắn lên Backend,
 * cập nhật trực tiếp trạng thái trên bong bóng tin nhắn (uploading -> sending -> sent / failed).
 */
export async function deliverOptimisticQGroupMessage({
  targetGroupId,
  msg,
  rawFile,
  updateGroups,
  onShowToast,
}: DeliverMessageParams): Promise<boolean> {
  const fileToUpload = rawFile || pendingRawFiles.get(msg.id);
  if (rawFile) {
    pendingRawFiles.set(msg.id, rawFile);
  }

  let currentMsg: QGroupMessage = msg;

  try {
    const att = currentMsg.attachment || currentMsg.attachments?.[0];
    const needsUpload =
      Boolean(fileToUpload) &&
      (!att?.fileUrl || att.fileUrl.startsWith('blob:') || att.fileUrl.startsWith('data:'));

    if (needsUpload && fileToUpload) {
      const isVideo = fileToUpload.type.startsWith('video/');
      const formData = new FormData();
      formData.append('file', fileToUpload);

      const resp = await apiClient.uploadWithProgress(
        `${API_BASE}/documents/qgroups/upload-attachment`,
        formData,
        (pct) => {
          const stage = isVideo && pct >= 95 ? 'Đang tối ưu video...' : undefined;
          updateGroups((prev) =>
            patchMessageInGroups(prev, targetGroupId, currentMsg.id, (curr) => ({
              ...curr,
              deliveryStatus: 'uploading',
              uploadProgress: pct,
              uploadStage: stage,
            }))
          );
        }
      );

      let res: any = null;
      try {
        res = await resp.json();
      } catch {
        const rawText = await resp.text().catch(() => '');
        throw new Error(
          resp.status === 413
            ? `Tệp "${fileToUpload.name}" vượt quá giới hạn tối đa 25MB của máy chủ.`
            : `Lỗi tải tệp (Mã ${resp.status}): ${rawText.slice(0, 80) || 'Không phản hồi'}`
        );
      }

      if (!resp.ok || !res?.fileUrl) {
        throw new Error(
          res?.detail ||
            (resp.status === 413
              ? `Tệp "${fileToUpload.name}" vượt quá giới hạn tối đa 25MB.`
              : `Không thể tải lên tệp "${fileToUpload.name}" (Mã ${resp.status}).`)
        );
      }

      const prevAtt = currentMsg.attachment || currentMsg.attachments?.[0];
      const isVoiceAudio = (res.type || prevAtt?.type) === 'audio';
      const hasFriendlyPrevName =
        Boolean(prevAtt?.name) && !/^voice_\d+\.(?:webm|wav|ogg|mp3|m4a|aac)$/i.test(String(prevAtt?.name || '').trim());
      const resolvedAttName =
        isVoiceAudio && hasFriendlyPrevName ? prevAtt!.name : res.name || prevAtt?.name;
      const nextAtt = prevAtt
        ? {
            ...prevAtt,
            type: (res.type || prevAtt.type) as any,
            name: resolvedAttName,
            size: res.size || prevAtt.size,
            fileType: res.fileType || prevAtt.fileType,
            fileUrl: res.fileUrl,
            localPreviewUrl: prevAtt.localPreviewUrl || (prevAtt.fileUrl?.startsWith('blob:') ? prevAtt.fileUrl : undefined),
          }
        : undefined;

      currentMsg = {
        ...currentMsg,
        deliveryStatus: 'sending',
        uploadProgress: 100,
        uploadStage: undefined,
        attachment: nextAtt,
        attachments: nextAtt ? [nextAtt] : undefined,
      };

      updateGroups((prev) =>
        patchMessageInGroups(prev, targetGroupId, currentMsg.id, () => currentMsg)
      );
    }

    const serverPayload = sanitizeMessageForServer(currentMsg);
    const postRes = await apiClient.fetch(
      `${API_BASE}/documents/qgroups/${encodeURIComponent(targetGroupId)}/messages`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(serverPayload),
      }
    );

    const postJson = await postRes.json().catch(() => null);
    if (!postRes.ok || postJson?.status === 'error') {
      throw new Error(postJson?.detail || postJson?.message || `Lỗi lưu tin nhắn (Mã ${postRes.status}).`);
    }

    pendingRawFiles.delete(currentMsg.id);
    updateGroups((prev) =>
      patchMessageInGroups(prev, targetGroupId, currentMsg.id, (curr) => ({
        ...curr,
        deliveryStatus: 'sent',
        uploadProgress: undefined,
        uploadStage: undefined,
        deliveryError: undefined,
      }))
    );
    return true;
  } catch (err: any) {
    const errMsg = err?.message || 'Không thể gửi tin nhắn. Bấm Thử lại.';
    updateGroups((prev) =>
      patchMessageInGroups(prev, targetGroupId, currentMsg.id, (curr) => ({
        ...curr,
        deliveryStatus: 'failed',
        uploadStage: undefined,
        deliveryError: errMsg,
      }))
    );
    onShowToast?.('error', 'Gửi chưa thành công', errMsg);
    return false;
  }
}
