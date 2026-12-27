import apiClient, { API_BASE } from '../apiClient';
import type { CommandHandler } from '../quantaCommandRegistry';
import { QuantaDOMOperator } from '../quantaDOMOperator';
import { QuantaNetworkMonitor } from '../quantaNetworkMonitor';
import { QuantaTreeRunner } from '../quantaTreeRunner';
import { quantaUIDispatcher } from '../quantaUIDispatcher';
import {
  dispatchWindowEvent,
  getCurrentUserFromStorage,
  navigateToScreen,
  playCommandWithReplay,
  spotlightIfVisible,
} from './helpers';
import {
  evaluateGenerationCountOutcome,
  normalizeExamGenerateConfig,
} from '../../utils/examGenerationCounts';
import {
  normalizeQuestionPatch,
  toApiQuestionPatchBody,
} from '../../utils/questionPatchNormalizer';

type RegisterFn = (id: string, handler: CommandHandler) => () => void;

function getStoredQuestions(userId?: string): any[] {
  if (typeof localStorage === 'undefined') return [];
  const keys = [
    userId ? `quizgen_questions_${userId}` : '',
    userId ? `quizgen_pending_review_questions_${userId}` : '',
    userId ? `quizgen_pending_questions_${userId}` : '',
    'quizgen_questions',
    'quizgen_pending_review_questions',
    'quizgen_pending_questions',
  ].filter(Boolean);
  for (const k of keys) {
    try {
      const raw = localStorage.getItem(k);
      if (raw) {
        const arr = JSON.parse(raw);
        if (Array.isArray(arr) && arr.length > 0) return arr;
      }
    } catch {}
  }
  return [];
}

function saveStoredQuestions(userId: string | undefined, next: any[]): void {
  if (typeof localStorage === 'undefined') return;
  const keys = [
    userId ? `quizgen_questions_${userId}` : 'quizgen_questions',
    userId ? `quizgen_pending_review_questions_${userId}` : 'quizgen_pending_review_questions',
    userId ? `quizgen_pending_questions_${userId}` : 'quizgen_pending_questions',
  ];
  for (const k of keys) {
    try {
      localStorage.setItem(k, JSON.stringify(next));
    } catch {}
  }
}

function parseBloomRatio(
  rawRatio: any
): { know: number; understand: number; apply: number; analyze: number } | undefined {
  if (!rawRatio) return undefined;
  try {
    const obj = typeof rawRatio === 'string' ? JSON.parse(rawRatio) : rawRatio;
    if (obj && typeof obj === 'object') {
      let know = Number(obj.nhanBiet ?? obj.know ?? obj.remember ?? obj.k ?? 0) || 0;
      let understand = Number(obj.thongHieu ?? obj.understand ?? obj.comprehension ?? obj.u ?? obj.c ?? 0) || 0;
      let apply = Number(obj.vanDung ?? obj.apply ?? obj.ap ?? obj.v ?? 0) || 0;
      let analyze = Number(obj.phanTich ?? obj.analyze ?? obj.vanDungCao ?? obj.an ?? obj.a ?? 0) || 0;
      const sum = know + understand + apply + analyze;
      if (sum > 0) {
        if (sum <= 1.05) {
          know = Math.round(know * 100);
          understand = Math.round(understand * 100);
          apply = Math.round(apply * 100);
          analyze = Math.max(0, 100 - know - understand - apply);
        }
        return { know, understand, apply, analyze };
      }
    }
  } catch {
    if (typeof rawRatio === 'string') {
      const parts = rawRatio.split(/[\/,|\s-]+/).map((n) => Number(n.trim()));
      if (parts.length === 4 && parts.every((n) => !Number.isNaN(n)) && parts.reduce((a, b) => a + b, 0) > 0) {
        return { know: parts[0], understand: parts[1], apply: parts[2], analyze: parts[3] };
      }
    }
  }
  return undefined;
}

function dataUrlToBlob(dataUrl: string): Blob {
  const byteString = atob(dataUrl.split(',')[1] || '');
  const mimePart = dataUrl.split(',')[0]?.split(':')[1]?.split(';')[0] || 'image/png';
  const ab = new ArrayBuffer(byteString.length);
  const ia = new Uint8Array(ab);
  for (let i = 0; i < byteString.length; i++) {
    ia[i] = byteString.charCodeAt(i);
  }
  return new Blob([ab], { type: mimePart });
}

async function uploadQuestionImage(params: any): Promise<{ ok: boolean; status: string; data?: any; error?: string }> {
  let formData: FormData | null = params?.formData instanceof FormData ? params.formData : null;
  if (!formData) {
    formData = new FormData();
    if (params?.file instanceof Blob) {
      const filename =
        params?.filename ||
        (params.file instanceof File ? params.file.name : `upload-${Date.now()}.png`);
      formData.append('file', params.file, filename);
    } else if (typeof params?.dataUrl === 'string' && params.dataUrl.startsWith('data:')) {
      const blob = dataUrlToBlob(params.dataUrl);
      formData.append('file', blob, params?.filename || `image-${Date.now()}.png`);
    } else {
      return { ok: false, status: 'invalid_params', error: 'Thiếu tệp hoặc dữ liệu ảnh để tải lên.' };
    }
  }

  const res = await apiClient.fetch(`${API_BASE}/documents/questions/upload-image`, {
    method: 'POST',
    body: formData,
  });
  if (!res.ok) {
    return {
      ok: false,
      status: 'failed',
      error: `Tải ảnh câu hỏi thất bại (${res.status}).`,
      data: { httpStatus: res.status },
    };
  }
  const payload = await res.json().catch(() => ({}));
  return {
    ok: true,
    status: 'uploaded',
    data: { ...payload, imageUrl: payload?.imageUrl },
  };
}

/**
 * Đăng ký nhóm lệnh Đề thi (`exam.generate`, `exam.review`, `exam.export`).
 */
export function registerExamCommands(register: RegisterFn): void {
  register('exam.generate', async (params: any = {}) => {
    const alreadyExecuted = Boolean(params?.alreadyExecutedByBackend);
    const skipVisual = Boolean(params?.skipVisual);
    const skipNavigate = Boolean(params?.skipNavigate);
    const silentSync = Boolean(params?.silentSync);
    const action = String(params?.action || '').trim().toLowerCase();
    const delta = params?.deltaPayload;

    if (action === 'increment_usage') {
      const docId = String(params?.documentId || params?.bookId || '').trim();
      if (!docId) {
        return { ok: false, status: 'invalid_params', error: 'Thiếu documentId để cập nhật lượt sử dụng.' };
      }
      try {
        await apiClient.post(`/documents/${encodeURIComponent(docId)}/increment-usage`);
        return { ok: true, status: 'incremented', data: { action: 'increment_usage', documentId: docId } };
      } catch (err: any) {
        return {
          ok: false,
          status: 'failed',
          error: err?.message || 'Không thể cập nhật lượt sử dụng tài liệu.',
          data: { action: 'increment_usage', documentId: docId },
        };
      }
    }

    const isApiMode =
      params?.mode === 'api' || action === 'generate_api' || action === 'regenerate_question';
    if (isApiMode) {
      if (!skipNavigate) {
        await navigateToScreen('generate');
      }
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          const payload = params?.payload ?? {
            documentId: params?.documentId || params?.bookId,
            document_id: params?.documentId || params?.bookId,
            documentIds: params?.documentIds,
            document_ids: params?.documentIds,
            documentName: params?.documentName || params?.bookName,
            document_name: params?.documentName || params?.bookName,
            chapters: params?.chapters || (params?.chapterTitle ? [params.chapterTitle] : []),
            bloomMatrix: params?.bloomMatrix,
            bloom_matrix: params?.bloomMatrix,
            pedagogicalPrompt: params?.pedagogicalPrompt || '',
            pedagogical_prompt: params?.pedagogicalPrompt || '',
            domain: params?.domain || 'auto',
            blueprint: params?.blueprint,
          };

          const headers: Record<string, string> = {
            'Content-Type': 'application/json',
            ...(params?.headers || {}),
          };
          if (!headers['Authorization'] && typeof localStorage !== 'undefined') {
            const token =
              localStorage.getItem('quizgen_auth_token') ||
              (typeof sessionStorage !== 'undefined' ? sessionStorage.getItem('quizgen_token') : null);
            if (token) headers['Authorization'] = `Bearer ${token}`;
          }

          let res: Response;
          try {
            if (action === 'regenerate_question' && params?.useAsync !== true) {
              res = await apiClient.fetch(`${API_BASE}/ai/generate`, {
                method: 'POST',
                headers,
                body: JSON.stringify(payload),
                signal: params?.signal,
              });
            } else {
              res = await apiClient.fetch(`${API_BASE}/ai/generate-async`, {
                method: 'POST',
                headers,
                body: JSON.stringify(payload),
                signal: params?.signal,
              });
              if (res.status === 404 || res.status === 405) {
                res = await apiClient.fetch(`${API_BASE}/ai/generate`, {
                  method: 'POST',
                  headers,
                  body: JSON.stringify(payload),
                  signal: params?.signal,
                });
              }
            }
          } catch (fetchErr: any) {
            const isAborted = fetchErr?.name === 'AbortError';
            return {
              ok: false,
              status: isAborted ? 'aborted' : 'network_error',
              error: fetchErr?.message || 'Lỗi kết nối AI Service',
              data: {
                action: action || 'generate_api',
                errorName: fetchErr?.name,
                isAborted,
              },
            };
          }

          if (!res.ok) {
            let errorBody: any = null;
            let errorText = '';
            try {
              errorBody = await res.json();
            } catch {
              errorText = await res.text().catch(() => '');
            }
            const errorDetail =
              errorBody?.detail && typeof errorBody.detail === 'object'
                ? errorBody.detail.message || ''
                : errorBody?.detail || errorBody?.message || errorText;
            return {
              ok: false,
              status: 'failed',
              error: errorDetail || `AI Service báo lỗi (Mã phản hồi HTTP ${res.status})`,
              data: {
                action: action || 'generate_api',
                httpStatus: res.status,
                errorBody,
                errorText,
              },
            };
          }

          const serverPayload = await res.json().catch(() => ({}));
          const rawBm = payload?.bloomMatrix || payload?.bloom_matrix || {};
          const reqFromBm =
            Number(rawBm?.nhanBiet || 0) +
            Number(rawBm?.thongHieu || 0) +
            Number(rawBm?.vanDung || 0) +
            Number(rawBm?.phanTich || 0);
          const countCheck =
            Array.isArray(serverPayload?.questions) && reqFromBm > 0
              ? evaluateGenerationCountOutcome(reqFromBm, serverPayload.questions.length)
              : null;
          return {
            ok: true,
            status: serverPayload?.status || 'generated',
            data: {
              action: action || 'generate_api',
              httpStatus: res.status,
              jobId: serverPayload?.jobId || serverPayload?.job_id,
              payload: serverPayload,
              ...(countCheck && !countCheck.matched ? { countMismatch: countCheck } : {}),
            },
          };
        },
        { skipVisual }
      );
    }

    return await playCommandWithReplay(
      params?.visualSteps || [],
      async () => {
        if (!skipNavigate) {
          await navigateToScreen('generate');
          if (!silentSync && typeof document !== 'undefined' && !document.querySelector('[data-testid="generate-exam-start-btn"]')) {
            await QuantaNetworkMonitor.waitForCondition(
              () => {
                const el = document.querySelector<HTMLElement>('[data-testid="generate-exam-start-btn"]');
                return el && QuantaDOMOperator.isVisible(el) ? el : null;
              },
              { timeoutMs: 3000, label: 'Màn hình Bước 2 Sinh đề AI' }
            );
            await new Promise((r) => setTimeout(r, 0));
          }
        }

        const bookId = delta?.bookId || params?.bookId || params?.documentId;
        const bookName = delta?.bookName || params?.bookName || params?.documentName;
        const chapterTitle = delta?.chapterTitle ?? delta?.chapter ?? params?.chapterTitle ?? params?.chapter;
        const rawMcq = delta?.mcqCount ?? params?.mcqCount ?? params?.mcq_count;
        const rawEssay = delta?.essayCount ?? params?.essayCount ?? params?.essay_count;
        const rawTf = delta?.trueFalseCount ?? params?.trueFalseCount ?? params?.true_false_count;
        const rawShort = delta?.shortAnswerCount ?? params?.shortAnswerCount ?? params?.short_answer_count;
        const rawMatching = delta?.matchingCount ?? params?.matchingCount ?? params?.matching_count;
        const rawSections = Array.isArray(delta?.sections) ? delta.sections : Array.isArray(params?.sections) ? params.sections : undefined;
        const rawStandard = delta?.examStandard ?? params?.examStandard ?? params?.exam_standard;
        const rawDomain = delta?.domain ?? params?.domain;
        const rawBloomPartSource =
          delta?.know !== undefined ||
          delta?.understand !== undefined ||
          delta?.apply !== undefined ||
          delta?.analyze !== undefined ||
          params?.know !== undefined ||
          params?.understand !== undefined ||
          params?.apply !== undefined ||
          params?.analyze !== undefined
            ? {
                know: Number(delta?.know ?? params?.know ?? 0),
                understand: Number(delta?.understand ?? params?.understand ?? 0),
                apply: Number(delta?.apply ?? params?.apply ?? 0),
                analyze: Number(delta?.analyze ?? params?.analyze ?? 0),
              }
            : undefined;
        const parsedRatio = parseBloomRatio(delta?.bloomRatio ?? params?.bloomRatio ?? rawBloomPartSource);
        const normCounts = normalizeExamGenerateConfig({
          questionCount: delta?.questionCount ?? params?.questionCount ?? params?.count ?? params?.numQuestions,
          mcqCount: rawMcq,
          essayCount: rawEssay,
          trueFalseCount: rawTf,
          shortAnswerCount: rawShort,
          matchingCount: rawMatching,
          sections: rawSections,
          bloomRatio: parsedRatio,
        });
        const questionCount = normCounts.hasExplicitCount ? normCounts.questionCount : undefined;
        const effectiveMcq = normCounts.mcqCount;

        if (bookId && typeof localStorage !== 'undefined') {
          try {
            localStorage.setItem('quizgen_selected_book_id', String(bookId));
            if (bookName) localStorage.setItem('quizgen_selected_book_name', String(bookName));
          } catch {}
        }

        const hasAdvancedConfig = Boolean(
          bookId ||
          bookName ||
          questionCount ||
          parsedRatio ||
          chapterTitle ||
          effectiveMcq !== undefined ||
          rawEssay !== undefined ||
          rawTf !== undefined ||
          rawShort !== undefined ||
          rawMatching !== undefined ||
          (rawSections && rawSections.length > 0) ||
          rawStandard ||
          rawDomain
        );

        if (!silentSync && hasAdvancedConfig) {
          dispatchWindowEvent('quizgen_apply_blueprint', {
            documentId: bookId,
            documentName: bookName,
            chapter: chapterTitle,
            questionCount: normCounts.questionCount,
            bloomRatio: parsedRatio,
            pedagogicalPrompt: params?.pedagogicalPrompt,
            ...(effectiveMcq !== undefined ? { mcqCount: Number(effectiveMcq) } : {}),
            ...(rawEssay !== undefined ? { essayCount: Number(rawEssay) } : {}),
            ...(rawTf !== undefined ? { trueFalseCount: Number(rawTf) } : {}),
            ...(rawShort !== undefined ? { shortAnswerCount: Number(rawShort) } : {}),
            ...(rawMatching !== undefined ? { matchingCount: Number(rawMatching) } : {}),
            ...(rawSections && rawSections.length > 0 ? { sections: rawSections } : {}),
            ...(rawStandard ? { examStandard: String(rawStandard) } : {}),
            ...(rawDomain ? { domain: String(rawDomain) } : {}),
          });
        }

        let resolvedBloom: { nhanBiet: number; thongHieu: number; vanDung: number; phanTich: number } | undefined;
        if (!silentSync && (parsedRatio || questionCount)) {
          resolvedBloom = normCounts.bloomDistribution;
          await quantaUIDispatcher.dispatch({
            type: 'SET_BLOOM_MATRIX',
            payload: resolvedBloom,
          });
        }

        if (!skipVisual && !alreadyExecuted && params?.pedagogicalPrompt && typeof document !== 'undefined') {
          const promptBox = document.querySelector<HTMLTextAreaElement>('[data-testid="aigen-prompt-textarea"]');
          if (promptBox && QuantaDOMOperator.isVisible(promptBox)) {
            await QuantaDOMOperator.humanType(promptBox, String(params.pedagogicalPrompt), { mode: 'replace' });
          }
        }

        if (!skipVisual && !params?.visualSteps) {
          await spotlightIfVisible('generate-exam-start-btn', 'Bắt đầu sinh đề AI', 800, { skipVisual });
        }

        let triggered = false;
        if (!alreadyExecuted && params?.autoStart !== false) {
          if (!silentSync) {
            await new Promise((r) => setTimeout(r, 0));
            triggered = await quantaUIDispatcher.dispatch({
              type: 'TRIGGER_GENERATE',
              payload: {
                bookId,
                bookName,
                chapterTitle,
                questionCount: questionCount ?? normCounts.questionCount,
                bloomDistribution: resolvedBloom,
                ...(parsedRatio ? { bloomRatio: parsedRatio } : {}),
                ...(params?.appendMode !== undefined ? { appendMode: Boolean(params.appendMode) } : {}),
                pedagogicalPrompt: params?.pedagogicalPrompt,
                ...(effectiveMcq !== undefined ? { mcqCount: Number(effectiveMcq) } : {}),
                ...(rawEssay !== undefined ? { essayCount: Number(rawEssay) } : {}),
                ...(rawTf !== undefined ? { trueFalseCount: Number(rawTf) } : {}),
                ...(rawShort !== undefined ? { shortAnswerCount: Number(rawShort) } : {}),
                ...(rawMatching !== undefined ? { matchingCount: Number(rawMatching) } : {}),
                ...(rawSections && rawSections.length > 0 ? { sections: rawSections } : {}),
                ...(rawStandard ? { examStandard: String(rawStandard) } : {}),
                ...(rawDomain ? { domain: String(rawDomain) } : {}),
              },
            });
          }
          if (!skipVisual && !triggered && typeof document !== 'undefined') {
            const startBtn = document.querySelector<HTMLElement>('[data-testid="generate-exam-start-btn"]');
            if (startBtn && !QuantaDOMOperator.isElementDisabled(startBtn)) {
              triggered = await QuantaDOMOperator.click(startBtn, { label: 'Bắt đầu sinh đề AI' });
            }
          }
          if (triggered && !silentSync && typeof document !== 'undefined') {
            const initSnap = quantaUIDispatcher.getSnapshot();
            const hasStep2Observer = Boolean(initSnap?.step2_generate ?? initSnap?.screens?.step2_generate);
            if (hasStep2Observer) {
              const { element: readyMarker } = await QuantaNetworkMonitor.waitForCondition(
                () => {
                  const snap = quantaUIDispatcher.getSnapshot();
                  const step2 = snap?.step2_generate ?? snap?.screens?.step2_generate;
                  if (step2?.isGenerating || snap?.global?.currentScreen === 'review' || step2?.generationError) {
                    return document.body || document.documentElement;
                  }
                  return null;
                },
                { timeoutMs: 6000, label: 'Khởi chạy tác vụ sinh đề Bước 2' }
              );
              const snapAfter = quantaUIDispatcher.getSnapshot();
              const step2After = snapAfter?.step2_generate ?? snapAfter?.screens?.step2_generate;
              if (!readyMarker || step2After?.generationError) {
                return {
                  ok: false,
                  status: 'failed',
                  error:
                    step2After?.generationError ||
                    'Không thể khởi động tiến trình sinh câu hỏi ở Bước 2.',
                  data: { bookId, bookName, questionCount, triggered },
                };
              }
            }
          }
        }

        return {
          ok: true,
          status: triggered || alreadyExecuted ? 'started' : 'configured',
          data: { bookId, bookName, chapterTitle: params?.chapterTitle, questionCount, triggered, ...(delta || {}) },
        };
      },
      { skipVisual }
    );
  });

  register('exam.review', async (params: any = {}) => {
    const user = getCurrentUserFromStorage();
    const action = String(params?.action || params?.reviewAction || 'approve_all').trim().toLowerCase();
    const alreadyExecuted = Boolean(params?.alreadyExecutedByBackend);
    const skipVisual = Boolean(params?.skipVisual);
    const skipNavigate = Boolean(params?.skipNavigate);
    const silentSync = Boolean(params?.silentSync);
    const skipStorageSync = Boolean(params?.skipStorageSync ?? silentSync);
    const delta = params?.deltaPayload;

    if (action === 'proceed_to_bank') {
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          if (!skipNavigate) {
            await navigateToScreen('bank');
          }
          if (!skipVisual && !params?.visualSteps) {
            await spotlightIfVisible('qbank-studio-header', 'Ngân hàng Đề thi Bước 4', 800, { skipVisual });
          }
          return { ok: true, status: 'navigated', data: { action: 'proceed_to_bank', screen: 'bank' } };
        },
        { skipVisual }
      );
    }

    if (action === 'save_diagram' || action === 'snip_question' || action === 'upload_image') {
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          const uploadRes = await uploadQuestionImage(params);
          if (!uploadRes.ok) {
            return {
              ok: false,
              status: uploadRes.status,
              error: uploadRes.error,
              data: { action, ...(uploadRes.data || {}) },
            };
          }
          return {
            ok: true,
            status: 'uploaded',
            data: { action, ...(uploadRes.data || {}) },
          };
        },
        { skipVisual }
      );
    }

    if (action === 'delete_exam') {
      const targetExamId = String(delta?.deletedExamId || delta?.examId || delta?.id || params?.examId || '').trim();
      if (!targetExamId) {
        return { ok: false, status: 'invalid_params', error: 'Thiếu examId để xóa đề thi.' };
      }
      if (!skipNavigate) {
        await navigateToScreen('bank');
      }
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          if (!alreadyExecuted) {
            const res = await apiClient.fetch(`${API_BASE}/exams/${encodeURIComponent(targetExamId)}`, {
              method: 'DELETE',
              headers: user.id ? { 'X-User-Id': user.id } : {},
            });
            if (!res.ok) {
              return { ok: false, status: 'failed', error: `Xóa đề thi thất bại (${res.status}).` };
            }
          }
          if (!silentSync) {
            dispatchWindowEvent('quanta:qbank-action', {
              bankAction: 'delete',
              examId: targetExamId,
              deletedExamId: targetExamId,
            });
          }
          if (!skipVisual && !params?.visualSteps) {
            await spotlightIfVisible('qbank-header-saved-exams-btn', 'Xóa đề thi đã lưu', 800, { skipVisual });
          }
          return { ok: true, status: 'deleted', data: { action: 'delete_exam', examId: targetExamId, deletedExamId: targetExamId } };
        },
        { skipVisual }
      );
    }

    if (action === 'delete_question' || action === 'create_question' || action === 'generate_variants') {
      const targetBankScreen = params?.targetScreen === 'review' ? 'review' : 'bank';
      if (!skipNavigate) {
        await navigateToScreen(targetBankScreen);
      }
      const qId = String(delta?.deletedQuestionId || delta?.questionId || params?.questionId || '').trim();
      if (action === 'delete_question' && !qId) {
        return { ok: false, status: 'invalid_params', error: 'Thiếu questionId để xóa câu hỏi.' };
      }
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          let payloadRes: any = delta && typeof delta === 'object' ? delta : null;
          if (!alreadyExecuted) {
            const endpoint =
              action === 'delete_question'
                ? `${API_BASE}/questions/${encodeURIComponent(qId)}`
                : action === 'create_question'
                ? `${API_BASE}/questions`
                : `${API_BASE}/generate-variants`;
            const method = action === 'delete_question' ? 'DELETE' : 'POST';
            const res = await apiClient.fetch(endpoint, {
              method,
              headers: {
                ...(method !== 'DELETE' ? { 'Content-Type': 'application/json' } : {}),
                ...(user.id ? { 'X-User-Id': user.id } : {}),
              },
              ...(method !== 'DELETE' ? { body: JSON.stringify(params?.payload || params?.question || params || {}) } : {}),
            });
            if (!res.ok) {
              return { ok: false, status: 'failed', error: `Thao tác ${action} thất bại (${res.status}).` };
            }
            payloadRes = await res.json().catch(() => payloadRes);
          }
          const storedNow = !skipStorageSync ? getStoredQuestions(user.id) : [];
          if (action === 'delete_question' && storedNow.length > 0) {
            const nextStored = storedNow.filter((q) => String(q?.id || '') !== qId);
            saveStoredQuestions(user.id, nextStored);
            if (!silentSync) {
              await quantaUIDispatcher.dispatch({ type: 'SET_QUESTIONS', payload: nextStored });
            }
          }
          if (!silentSync) {
            dispatchWindowEvent('quanta:qbank-action', {
              bankAction: action === 'generate_variants' ? 'reshuffle' : action,
              ...(action === 'delete_question' ? { deletedQuestionId: qId, questionId: qId } : {}),
              ...(payloadRes && typeof payloadRes === 'object' ? payloadRes : {}),
            });
          }
          return { ok: true, status: action === 'delete_question' ? 'deleted' : 'completed', data: { action, questionId: qId || undefined, ...(payloadRes && typeof payloadRes === 'object' ? payloadRes : {}) } };
        },
        { skipVisual }
      );
    }

    const reviewTargetScreen = params?.targetScreen === 'bank' ? 'bank' : 'review';
    if (!skipNavigate) {
      await navigateToScreen(reviewTargetScreen);
      if (reviewTargetScreen === 'review' && !silentSync && typeof document !== 'undefined' && !document.querySelector('[data-testid="review-main-workspace"]')) {
        await QuantaNetworkMonitor.waitForCondition(
          () => {
            const el = document.querySelector<HTMLElement>('[data-testid="review-main-workspace"]');
            return el && QuantaDOMOperator.isVisible(el) ? el : null;
          },
          { timeoutMs: 1500, label: 'Màn hình Bước 3 Thẩm định Câu hỏi' }
        );
      }
    }

    let targetQuestionId = String(delta?.questionId || params?.questionId || '').trim();
    const idxMatch = /^idx-(\d+)$/i.exec(targetQuestionId);
    const needIdxLookup =
      (idxMatch !== null) || (!targetQuestionId && typeof params?.questionIndex === 'number' && params.questionIndex > 0);
    const stored =
      !skipStorageSync || needIdxLookup
        ? getStoredQuestions(user.id)
        : [];
    if (idxMatch) {
      const resolvedItem = stored[Number(idxMatch[1]) - 1];
      if (resolvedItem?.id) targetQuestionId = String(resolvedItem.id);
    } else if (!targetQuestionId && typeof params?.questionIndex === 'number' && params.questionIndex > 0) {
      const item = stored[params.questionIndex - 1];
      if (item?.id) targetQuestionId = String(item.id);
    }

    if (action === 'select_question') {
      if (!targetQuestionId) {
        return { ok: false, status: 'not_found', error: 'Không xác định được câu hỏi cần chọn trên Bước 3.' };
      }
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          if (!silentSync) {
            await quantaUIDispatcher.dispatch({ type: 'SELECT_QUESTION', payload: { questionId: targetQuestionId } });
          }
          if (!skipVisual && !params?.visualSteps) {
            await spotlightIfVisible('review-main-workspace', 'Chọn câu hỏi Bước 3', 800, { skipVisual });
          }
          return { ok: true, status: 'selected', data: { action: 'select_question', questionId: targetQuestionId } };
        },
        { skipVisual }
      );
    }

    if (action === 'patch_question') {
      if (!targetQuestionId) {
        return { ok: false, status: 'invalid_params', error: 'Thiếu questionId để cập nhật câu hỏi.' };
      }
      const patch = delta?.patch || params?.patch || params?.question || {};
      const prevType = params?.previousQuestionType;
      const normPatch = normalizeQuestionPatch(patch, prevType);
      const typeChanged = Boolean(normPatch.questionType && normPatch.questionType !== prevType);
      const resolvedUserId = String(params?.userId || user.id || '').trim();
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          if (!alreadyExecuted) {
            const bodyPayload = toApiQuestionPatchBody(normPatch, typeChanged);
            const res = await apiClient.fetch(`${API_BASE}/questions/${encodeURIComponent(targetQuestionId)}`, {
              method: 'PUT',
              headers: {
                'Content-Type': 'application/json',
                ...(resolvedUserId ? { 'X-User-Id': resolvedUserId } : {}),
              },
              body: JSON.stringify(bodyPayload),
            });
            if (!res.ok) {
              return {
                ok: false,
                status: 'failed',
                data: { action: 'patch_question', questionId: targetQuestionId, httpStatus: res.status },
              };
            }
          }
          if (!silentSync) {
            await quantaUIDispatcher.dispatch({
              type: 'UPDATE_QUESTION',
              payload: { questionId: targetQuestionId, ...normPatch },
            });
            dispatchWindowEvent('quanta:qbank-action', {
              updatedQuestion: { id: targetQuestionId, ...normPatch },
            });
          }
          return { ok: true, status: 'patched', data: { action: 'patch_question', questionId: targetQuestionId } };
        },
        { skipVisual }
      );
    }

    if (action === 'approve_all') {
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          const explicitIds = Array.isArray(params?.questionIds)
            ? params.questionIds.map((id: any) => String(id)).filter(Boolean)
            : Array.isArray(delta?.questionIds)
              ? delta.questionIds.map((id: any) => String(id)).filter(Boolean)
              : null;
          const pendingIds =
            explicitIds ?? stored.filter((q) => q?.status === 'pending' && q?.id).map((q) => String(q.id));
          if (pendingIds.length > 0 && !alreadyExecuted) {
            const lecturerId = params?.includeLecturerId === false ? undefined : params?.lecturerId || user.id || undefined;
            const res = await apiClient.fetch(`${API_BASE}/questions/batch-approve`, {
              method: 'POST',
              headers: { 'Content-Type': 'application/json', ...(user.id ? { 'X-User-Id': user.id } : {}) },
              body: JSON.stringify({
                question_ids: pendingIds,
                ...(lecturerId ? { lecturerId } : {}),
              }),
            });
            if (!res.ok) {
              return { ok: false, status: 'failed', error: `Duyệt hàng loạt thất bại (${res.status}).` };
            }
          }
          if (stored.length > 0 && (!skipStorageSync || !silentSync) && (pendingIds.length > 0 || alreadyExecuted)) {
            const targetIdSet = explicitIds && explicitIds.length > 0 ? new Set(explicitIds) : null;
            const updated = stored.map((q) =>
              targetIdSet
                ? q?.id && targetIdSet.has(String(q.id))
                  ? { ...q, status: 'approved' }
                  : q
                : q?.status === 'pending'
                  ? { ...q, status: 'approved' }
                  : q
            );
            if (!skipStorageSync) {
              saveStoredQuestions(user.id, updated);
            }
            if (!silentSync) {
              await quantaUIDispatcher.dispatch({ type: 'SET_QUESTIONS', payload: updated });
            }
          }
          if (!skipVisual && !params?.visualSteps) {
            await spotlightIfVisible('review-batch-approve-btn', 'Duyệt tất cả câu hỏi', 800, { skipVisual });
          }
          return {
            ok: true,
            status: pendingIds.length > 0 || alreadyExecuted ? 'approved_all' : 'already_approved',
            data: { action: 'approve_all', count: pendingIds.length, screen: 'review' },
          };
        },
        { skipVisual }
      );
    }

    if (action === 'approve' || action === 'reject') {
      if (!targetQuestionId) {
        return { ok: false, status: 'invalid_params', error: `Thiếu questionId để thực hiện "${action}".` };
      }
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          if (!alreadyExecuted) {
            const res = await apiClient.fetch(`${API_BASE}/questions/${encodeURIComponent(targetQuestionId)}/review`, {
              method: 'POST',
              headers: { 'Content-Type': 'application/json', ...(user.id ? { 'X-User-Id': user.id } : {}) },
              body: JSON.stringify({
                action,
                lecturerId: user.id || undefined,
                comment: params?.note || undefined,
              }),
            });
            if (!res.ok) {
              return { ok: false, status: 'failed', error: `Đánh giá câu hỏi thất bại (${res.status}).` };
            }
          }
          const nextStatus = action === 'approve' ? 'approved' : 'rejected';
          if (stored.length > 0 && (!skipStorageSync || !silentSync)) {
            const updated = stored.map((q) => (q?.id === targetQuestionId ? { ...q, status: nextStatus } : q));
            if (!skipStorageSync) {
              saveStoredQuestions(user.id, updated);
            }
            if (!silentSync) {
              await quantaUIDispatcher.dispatch({ type: 'SET_QUESTIONS', payload: updated });
            }
          }
          if (!skipVisual && !params?.visualSteps) {
            await spotlightIfVisible(
              action === 'approve' ? 'review-decision-approve-btn' : 'review-decision-reject-btn',
              action === 'approve' ? 'Phê duyệt câu hỏi' : 'Từ chối câu hỏi',
              800,
              { skipVisual }
            );
          }
          return { ok: true, status: nextStatus, data: { action, questionId: targetQuestionId } };
        },
        { skipVisual }
      );
    }

    return { ok: false, status: 'invalid_params', error: `Hành động exam.review không hợp lệ: "${action}".` };
  });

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
          const response = await apiClient.fetch(`${API_BASE}/exams/export`, {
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
          const cdMatch = /filename\*?=(?:UTF-8'')?["']?([^"';]+)["']?/i.exec(disposition);
          const resolvedFilename =
            params?.filename ||
            (cdMatch?.[1] ? decodeURIComponent(cdMatch[1]) : undefined) ||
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
