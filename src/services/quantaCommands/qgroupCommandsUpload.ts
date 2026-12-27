import apiClient, { API_BASE } from '../apiClient';
import type { CommandResult } from '../quantaCommandRegistry';
import {
  getPendingRawFile,
  registerPendingRawFile,
} from '../../components/qgroup/qgroupDelivery';
import { sanitizeFilenameBase } from './qgroupCommandsPrefs';

export async function uploadPayloadAttachmentIfNeeded(
  currentMsg: any,
  params: any
): Promise<{ ok: true; message: any } | { ok: false; result: CommandResult }> {
  const fileToUpload: File | undefined =
    params?.rawFile || (currentMsg.id ? getPendingRawFile(currentMsg.id) : undefined);
  if (params?.rawFile && currentMsg.id) {
    registerPendingRawFile(currentMsg.id, params.rawFile);
  }

  const att = currentMsg.attachment || currentMsg.attachments?.[0];
  const needsUpload =
    Boolean(fileToUpload) &&
    (!att?.fileUrl || att.fileUrl.startsWith('blob:') || att.fileUrl.startsWith('data:'));

  if (!needsUpload || !fileToUpload) {
    return { ok: true, message: currentMsg };
  }

  const isVideo = fileToUpload.type.startsWith('video/');
  const formData = new FormData();
  formData.append('file', fileToUpload);

  const resp = await apiClient.uploadWithProgress(
    '/documents/qgroups/upload-attachment',
    formData,
    (pct) => {
      const stage = isVideo && pct >= 95 ? 'Đang tối ưu video...' : undefined;
      params?.onUploadProgress?.(pct, stage);
    }
  );

  const rawText = await resp.text().catch(() => '');
  let upRes: any = null;
  if (rawText) {
    try {
      upRes = JSON.parse(rawText);
    } catch {
      upRes = null;
    }
  }
  if (upRes === null) {
    const errMsg =
      resp.status === 413
        ? `Tệp "${fileToUpload.name}" vượt quá giới hạn tối đa 25MB của máy chủ.`
        : `Lỗi tải tệp (Mã ${resp.status}): ${rawText.slice(0, 80) || 'Không phản hồi'}`;
    return {
      ok: false,
      result: {
        ok: false,
        status: 'upload_failed',
        data: { httpStatus: resp.status },
        error: errMsg,
      },
    };
  }

  if (!resp.ok || !upRes?.fileUrl) {
    const errMsg =
      upRes?.detail ||
      (resp.status === 413
        ? `Tệp "${fileToUpload.name}" vượt quá giới hạn tối đa 25MB.`
        : `Không thể tải lên tệp "${fileToUpload.name}" (Mã ${resp.status}).`);
    return {
      ok: false,
      result: {
        ok: false,
        status: 'upload_failed',
        data: { httpStatus: resp.status, response: upRes },
        error: errMsg,
      },
    };
  }

  const prevAtt = currentMsg.attachment || currentMsg.attachments?.[0];
  const isVoiceAudio = (upRes.type || prevAtt?.type) === 'audio';
  const hasFriendlyPrevName =
    Boolean(prevAtt?.name) &&
    !/^voice_\d+\.(?:webm|wav|ogg|mp3|m4a|aac)$/i.test(String(prevAtt?.name || '').trim());
  const resolvedAttName =
    isVoiceAudio && hasFriendlyPrevName ? prevAtt!.name : upRes.name || prevAtt?.name;
  const nextAtt = prevAtt
    ? {
        ...prevAtt,
        type: (upRes.type || prevAtt.type) as any,
        name: resolvedAttName,
        size: upRes.size || prevAtt.size,
        fileType: upRes.fileType || prevAtt.fileType,
        fileUrl: upRes.fileUrl,
        localPreviewUrl:
          prevAtt.localPreviewUrl ||
          (prevAtt.fileUrl?.startsWith('blob:') ? prevAtt.fileUrl : undefined),
      }
    : undefined;

  const updatedMsg = {
    ...currentMsg,
    deliveryStatus: 'sending',
    uploadProgress: 100,
    uploadStage: undefined,
    attachment: nextAtt,
    attachments: nextAtt ? [nextAtt] : undefined,
  };
  params?.onAttachmentUploaded?.(updatedMsg);
  return { ok: true, message: updatedMsg };
}

export async function exportExamAttachmentForQGroup(
  params: any
): Promise<{ ok: true; attachment: any } | { ok: false; result: CommandResult }> {
  let qs = Array.isArray(params?.questions) ? params.questions : [];
  let examTitle = params?.examTitle || params?.examSubject || 'De_Thi_QuizGen_AI';
  if (qs.length === 0 && params?.examId) {
    const exRes = await apiClient.fetch(`${API_BASE}/exams/${encodeURIComponent(params.examId)}`);
    if (exRes.ok) {
      const exData = await exRes.json();
      qs = Array.isArray(exData?.questions) ? exData.questions : [];
      examTitle = exData?.title || examTitle;
    }
  }
  if (qs.length === 0) {
    return {
      ok: false,
      result: { ok: false, status: 'invalid_params', error: 'Bộ đề thi chưa có câu hỏi để xuất tệp gửi qua Q-Group.' },
    };
  }

  const fmt = String(params?.format || 'docx').toLowerCase() === 'pdf' ? 'pdf' : 'docx';
  const expRes = await apiClient.fetch(`${API_BASE}/exams/export`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      examTitle,
      title: examTitle,
      subjectName: params?.examSubject || examTitle,
      subject: params?.examSubject || examTitle,
      format: fmt,
      questions: qs,
      includeAnswerKey: true,
      includeOmrSheet: true,
    }),
  });
  if (!expRes.ok) {
    return {
      ok: false,
      result: { ok: false, status: 'export_failed', error: `Không thể xuất tệp đề (${expRes.status}).` },
    };
  }
  const blob = await expRes.blob();
  const mimeType =
    fmt === 'pdf'
      ? 'application/pdf'
      : 'application/vnd.openxmlformats-officedocument.wordprocessingml.document';
  const fileName = `${sanitizeFilenameBase(examTitle)}.${fmt}`;
  const formData = new FormData();
  formData.append('file', new Blob([blob], { type: mimeType }), fileName);

  const upRes = await apiClient.fetch(`${API_BASE}/documents/qgroups/upload-attachment`, {
    method: 'POST',
    body: formData,
  });
  const upJson = await upRes.json().catch(() => null);
  if (!upRes.ok || !upJson?.fileUrl) {
    return {
      ok: false,
      result: { ok: false, status: 'upload_failed', error: 'Không thể tải tệp đề thi lên máy chủ Q-Group.' },
    };
  }
  return {
    ok: true,
    attachment: {
      id: `att-${Date.now()}`,
      type: upJson.type || 'file',
      name: upJson.name || fileName,
      size: upJson.size || '',
      fileType: upJson.fileType || mimeType,
      fileUrl: upJson.fileUrl,
    },
  };
}
