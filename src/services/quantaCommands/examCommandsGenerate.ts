import apiClient, { API_BASE } from '../apiClient';
import { QuantaDOMOperator } from '../quantaDOMOperator';
import { QuantaNetworkMonitor } from '../quantaNetworkMonitor';
import { quantaUIDispatcher } from '../quantaUIDispatcher';
import {
  dispatchWindowEvent,
  navigateToScreen,
  playCommandWithReplay,
  spotlightIfVisible,
} from './helpers';
import {
  evaluateGenerationCountOutcome,
  normalizeExamGenerateConfig,
} from '../../utils/examGenerationCounts';
import { parseBloomRatio, type RegisterFn } from './examCommandsHelpers';

export function registerExamGenerateCommand(register: RegisterFn): void {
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
          if (!headers['Authorization']) {
            const token =
              apiClient.getAccessToken() ||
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
}
