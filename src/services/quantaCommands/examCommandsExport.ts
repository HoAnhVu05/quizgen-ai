import apiClient, { API_BASE } from '../apiClient';
import { QuantaDOMOperator } from '../quantaDOMOperator';
import { QuantaNetworkMonitor } from '../quantaNetworkMonitor';
import { QuantaTreeRunner } from '../quantaTreeRunner';
import {
  dispatchWindowEvent,
  getCurrentUserFromStorage,
  navigateToScreen,
  playCommandWithReplay,
  spotlightIfVisible,
} from './helpers';
import type { RegisterFn } from './examCommandsHelpers';

export function parseContentDispositionFilename(disposition: string): string | undefined {
  if (!disposition) return undefined;
  const starMatch = /filename\*\s*=\s*(?:UTF-8''|utf-8'')([^;\r\n]+)/i.exec(disposition);
  if (starMatch?.[1]) {
    const raw = starMatch[1].trim().replace(/^["']|["']$/g, '');
    try {
      return decodeURIComponent(raw);
    } catch {
      return raw;
    }
  }
  const plainMatch = /filename\s*=\s*["']?([^"';\r\n]+)["']?/i.exec(disposition);
  if (plainMatch?.[1]) {
    const raw = plainMatch[1].trim();
    try {
      return decodeURIComponent(raw);
    } catch {
      return raw;
    }
  }
  return undefined;
}

export function registerExamExportCommand(register: RegisterFn): void {
  register('exam.export', async (params: any = {}) => {
    const user = getCurrentUserFromStorage();
    const bankAction = String(params?.bankAction || 'export').trim().toLowerCase();
    const alreadyExecuted = Boolean(params?.alreadyExecutedByBackend);
    const skipVisual = Boolean(params?.skipVisual);
    const skipNavigate = Boolean(params?.skipNavigate);
    const silentSync = Boolean(params?.silentSync);
    const executeApi = Boolean(params?.mode === 'api' || params?.executeApi || (!params?.viaUi && skipVisual && skipNavigate));
    const delta = params?.deltaPayload;
    const resolvedUserId = String(params?.userId || user.id || '').trim();

    if (!skipNavigate) {
      await navigateToScreen('bank');
      if (!executeApi && !silentSync && typeof document !== 'undefined' && !document.querySelector('[data-testid="qbank-studio-header"]')) {
        await QuantaNetworkMonitor.waitForCondition(
          () => {
            const el = document.querySelector<HTMLElement>('[data-testid="qbank-studio-header"]');
            return el && QuantaDOMOperator.isVisible(el) ? el : null;
          },
          { timeoutMs: 1500, label: 'Màn hình Bước 4 Ngân hàng Đề' }
        );
      }
    }

    if (bankAction === 'save') {
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          const payload = params?.payload || params?.exam || {};
          let savedPayload: any = payload;
          if (!alreadyExecuted) {
            const headers: Record<string, string> = { 'Content-Type': 'application/json' };
            if (resolvedUserId) headers['X-User-Id'] = resolvedUserId;
            const res = await apiClient.fetch(`${API_BASE}/exams/save`, {
              method: 'POST',
              headers,
              body: JSON.stringify(payload),
            });
            if (!res.ok) {
              return {
                ok: false,
                status: 'failed',
                error: `Lưu đề thi thất bại (${res.status}).`,
                data: { bankAction: 'save', httpStatus: res.status },
              };
            }
            savedPayload = await res.json().catch(() => payload);
          }
          const examId = savedPayload?.id || payload?.id;
          if (!silentSync) {
            dispatchWindowEvent('quanta:qbank-action', { bankAction: 'save', examId });
          }
          if (!skipVisual && !params?.visualSteps) {
            await spotlightIfVisible('qbank-header-saved-exams-btn', 'Lưu đề thi vào Ngân hàng Đề', 800, { skipVisual });
          }
          return { ok: true, status: 'saved', data: { bankAction: 'save', examId, payload: savedPayload } };
        },
        { skipVisual }
      );
    }

    if (bankAction === 'delete') {
      let examId = String(delta?.deletedExamId || delta?.examId || delta?.id || params?.examId || '').trim();
      if (!alreadyExecuted && !examId && params?.examTitle) {
        const listRes = await apiClient.fetch(`${API_BASE}/exams`).catch(() => null);
        if (listRes && listRes.ok) {
          const list = await listRes.json().catch(() => []);
          const q = String(params.examTitle).toLowerCase();
          const found = (Array.isArray(list) ? list : list?.exams || []).find((e: any) =>
            String(e.title || '').toLowerCase().includes(q)
          );
          if (found?.id) examId = String(found.id);
        }
      }
      if (!examId) {
        return { ok: false, status: 'not_found', error: 'Không tìm thấy đề thi cần xóa trong Ngân hàng Đề.' };
      }
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          if (!alreadyExecuted) {
            const headers: Record<string, string> = {};
            if (resolvedUserId) headers['X-User-Id'] = resolvedUserId;
            const res = await apiClient.fetch(`${API_BASE}/exams/${encodeURIComponent(examId)}`, {
              method: 'DELETE',
              headers,
            });
            if (!res.ok) {
              return { ok: false, status: 'failed', error: `Xóa đề thi thất bại (${res.status}).` };
            }
          }
          if (!silentSync) {
            dispatchWindowEvent('quanta:qbank-action', { bankAction: 'delete', examId, deletedExamId: examId });
          }
          if (!skipVisual && !params?.visualSteps) {
            await spotlightIfVisible('qbank-header-saved-exams-btn', 'Xóa đề thi đã lưu', 800, { skipVisual });
          }
          return { ok: true, status: 'deleted', data: { bankAction, examId, deletedExamId: examId } };
        },
        { skipVisual }
      );
    }

    if (bankAction === 'filter' || bankAction === 'reshuffle' || bankAction === 'view') {
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          const resolvedExamId = delta?.examId || params?.examId;
          if (!silentSync) {
            dispatchWindowEvent('quanta:qbank-action', {
              bankAction,
              examId: resolvedExamId,
              examTitle: delta?.examTitle || params?.examTitle,
              keyword: delta?.keyword || params?.keyword,
              ...(delta && typeof delta === 'object' ? delta : {}),
            });
          }
          if (!skipVisual && !params?.visualSteps) {
            if (bankAction === 'filter') {
              await QuantaTreeRunner.clickAddress('qbank-header-tab-question_list-btn').catch(() => {});
              if (params?.keyword) {
                await QuantaTreeRunner.typeAddress('qbank-list-search-input', String(params.keyword)).catch(() => {});
              }
            } else if (bankAction === 'reshuffle') {
              await spotlightIfVisible('qbank-header-reshuffle-btn', 'Trộn mã đề', 800, { skipVisual });
            } else {
              await spotlightIfVisible('qbank-header-saved-exams-btn', 'Xem kho đề đã lưu', 800, { skipVisual });
            }
          }
          return { ok: true, status: 'dispatched', data: { bankAction, examId: resolvedExamId, keyword: params?.keyword } };
        },
        { skipVisual }
      );
    }

    const fmt = String(delta?.format || params?.format || 'docx').trim().toLowerCase();
    const exportBtnId =
      fmt === 'pdf'
        ? 'qbank-header-export-pdf-btn'
        : fmt === 'omr'
        ? 'qbank-header-export-omr-btn'
        : fmt === 'qti' || fmt === 'bundle'
        ? 'qbank-header-export-qti-btn'
        : fmt === 'print'
        ? 'qbank-preview-print-btn'
        : 'qbank-header-export-docx-btn';

    return await playCommandWithReplay(
      params?.visualSteps || [],
      async () => {
        const resolvedExamId = delta?.examId || params?.examId;
        if (executeApi && !alreadyExecuted && fmt !== 'print') {
          const exportHeaders: Record<string, string> = {
            'Content-Type': 'application/json',
            ...(params?.headers || {}),
          };
          if (resolvedUserId && !exportHeaders['X-User-Id']) {
            exportHeaders['X-User-Id'] = resolvedUserId;
          }
          const bodyPayload = params?.payload || params?.body || {};
          const exportEndpoint =
            fmt === 'moodle_xml' || fmt === 'moodlexml'
              ? `${API_BASE}/exams/export/moodle-xml`
              : `${API_BASE}/exams/export`;
          const response = await apiClient.fetch(exportEndpoint, {
            method: 'POST',
            headers: exportHeaders,
            body: JSON.stringify(bodyPayload),
          });
          if (!response.ok) {
            const errJson = await response.json().catch(() => null);
            return {
              ok: false,
              status: 'failed',
              error: errJson?.detail || `Máy chủ xuất đề phản hồi mã lỗi ${response.status}.`,
              data: {
                bankAction: 'export',
                format: fmt,
                httpStatus: response.status,
                errorBody: errJson,
                headers: response.headers,
              },
            };
          }
          const contentType = response.headers.get('content-type') || '';
          if (contentType.includes('application/json')) {
            return {
              ok: false,
              status: 'invalid_response',
              error: 'Máy chủ không trả về tệp nhị phân hợp lệ.',
              data: {
                bankAction: 'export',
                format: fmt,
                httpStatus: response.status,
                headers: response.headers,
                contentType,
              },
            };
          }
          const blob = await response.blob();
          const disposition = response.headers.get('content-disposition') || '';
          const parsedCdName = parseContentDispositionFilename(disposition);
          const resolvedFilename =
            params?.filename ||
            parsedCdName ||
            `QuizGen_AI_DeThi.${fmt === 'qti' || fmt === 'bundle' ? 'zip' : fmt === 'omr' ? 'pdf' : fmt}`;

          if (!silentSync) {
            dispatchWindowEvent('quanta:qbank-action', {
              ...(delta && typeof delta === 'object' ? delta : {}),
              bankAction: 'export',
              examId: resolvedExamId,
              examTitle: delta?.examTitle || params?.examTitle,
              universityName: delta?.universityName ?? params?.universityName,
              facultyName: delta?.facultyName ?? params?.facultyName,
              subject: delta?.subject ?? params?.subject ?? params?.subjectName,
              duration: delta?.duration ?? params?.duration ?? params?.durationMinutes,
              codeCount: delta?.codeCount ?? params?.codeCount,
              includeAnswerKey: delta?.includeAnswerKey ?? params?.includeAnswerKey,
              includeExplanation: delta?.includeExplanation ?? params?.includeExplanation,
              includeOmrSheet: delta?.includeOmrSheet ?? params?.includeOmrSheet,
              omrMode: delta?.omrMode ?? params?.omrMode,
              examStandard: delta?.examStandard ?? params?.examStandard,
              partScope: delta?.partScope ?? params?.partScope,
              format: fmt,
            });
          }
          if (!skipVisual && !params?.visualSteps) {
            await spotlightIfVisible(exportBtnId, `Xuất đề ${fmt.toUpperCase()}`, 800, { skipVisual });
          }
          return {
            ok: true,
            status: 'exported',
            data: {
              bankAction: 'export',
              format: fmt,
              examId: resolvedExamId,
              examTitle: params?.examTitle,
              blob,
              headers: response.headers,
              contentType,
              filename: resolvedFilename,
            },
          };
        }

        let claimed = false;
        let ackResult: { ok: boolean; status?: string; error?: string } | null = null;
        if (!silentSync) {
          let resolveAck: ((v: { ok: boolean; status?: string; error?: string }) => void) | null = null;
          const ackPromise = new Promise<{ ok: boolean; status?: string; error?: string }>((r) => {
            resolveAck = r;
          });
          const claim = () => {
            claimed = true;
          };
          const ack = (res: { ok: boolean; status?: string; error?: string }) => {
            claimed = true;
            ackResult = res;
            resolveAck?.(res);
          };
          dispatchWindowEvent('quanta:qbank-action', {
            ...(delta && typeof delta === 'object' ? delta : {}),
            bankAction: 'export',
            examId: resolvedExamId,
            examTitle: delta?.examTitle || params?.examTitle,
            universityName: delta?.universityName ?? params?.universityName,
            facultyName: delta?.facultyName ?? params?.facultyName,
            subject: delta?.subject ?? params?.subject ?? params?.subjectName,
            duration: delta?.duration ?? params?.duration ?? params?.durationMinutes,
            codeCount: delta?.codeCount ?? params?.codeCount,
            includeAnswerKey: delta?.includeAnswerKey ?? params?.includeAnswerKey,
            includeExplanation: delta?.includeExplanation ?? params?.includeExplanation,
            includeOmrSheet: delta?.includeOmrSheet ?? params?.includeOmrSheet,
            omrMode: delta?.omrMode ?? params?.omrMode,
            examStandard: delta?.examStandard ?? params?.examStandard,
            partScope: delta?.partScope ?? params?.partScope,
            format: fmt,
            claim,
            ack,
          });
          if (!ackResult) {
            if (!claimed) {
              return {
                ok: false,
                status: 'screen_not_ready',
                error: 'Màn hình Ngân hàng Đề chưa sẵn sàng để xuất tệp.',
                data: { bankAction: 'export', format: fmt, examId: resolvedExamId, examTitle: params?.examTitle },
              };
            }
            await Promise.race([ackPromise, new Promise<void>((r) => setTimeout(r, 10000))]);
          }
          if (!ackResult || (ackResult as { ok: boolean }).ok === false) {
            const failAck = (ackResult || {}) as { ok?: boolean; status?: string; error?: string };
            return {
              ok: false,
              status: failAck.status || (ackResult ? 'failed' : 'timeout'),
              error: failAck.error || 'Quá thời gian chờ xuất đề thi trên màn hình Ngân hàng Đề.',
              data: { bankAction: 'export', format: fmt, examId: resolvedExamId, examTitle: params?.examTitle },
            };
          }
        }
        if (!skipVisual && !params?.visualSteps) {
          await spotlightIfVisible(exportBtnId, `Xuất đề ${fmt.toUpperCase()}`, 800, { skipVisual });
        }
        return {
          ok: true,
          status: 'exported',
          data: { bankAction: 'export', format: fmt, examId: resolvedExamId, examTitle: params?.examTitle },
        };
      },
      { skipVisual }
    );
  });
}
