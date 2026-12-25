/**
 * Copilot UI Driver - Điều phối qua Quanta v3 Consolidated Commands
 */

import { QuantaDOMOperator } from '../../services/quantaDOMOperator';
import { QuantaTreeRunner } from '../../services/quantaTreeRunner';
import { quantaRecoveryBus } from '../../services/quantaRecoveryBus';
import { WorkflowLiveStep } from '../../services/quantaCommandRegistry';
import { ScreenId } from '../../types';
import { emitWorkflow, executeSingleVirtualHandAction } from './copilotWorkflowRunner';

export { resolveSafeBankExamTitle } from './copilotVirtualHandMapper';

export interface DriverExecutionParams {
  userText: string;
  replyContent?: string;
  currentScreen: ScreenId;
  structuredActions?: any[];
  chatHistory?: Array<{ sender?: string; text?: string; role?: string; content?: string }>;
  onNavigate?: (screen: ScreenId) => void;
}

export async function executeVirtualHandActions({
  userText,
  replyContent = '',
  currentScreen,
  structuredActions = [],
  onNavigate,
}: DriverExecutionParams): Promise<boolean> {
  await QuantaTreeRunner.preloadMap();
  const text = (userText || '').trim();
  const isVisual = QuantaDOMOperator.isVisualMode();

  const virtualHandsActs = (structuredActions || []).filter((a) => a && a.type === 'virtual_hands' && a.data);
  if (virtualHandsActs.length === 0) return false;

  const taskId = quantaRecoveryBus.beginTask(text);
  let activeScreen: ScreenId = currentScreen;
  const isMulti = virtualHandsActs.length > 1;
  const outerSteps: WorkflowLiveStep[] = virtualHandsActs.map((act, idx) => {
    const d = (act.data || {}) as any;
    const p = d.payload || {};
    const label = d.intentSummary || p.label || p.commandId || d.targetName || d.targetScreen || d.actionType;
    return { id: String(idx + 1), label: String(label), status: idx === 0 ? 'running' : 'pending' };
  });

  if (isMulti) emitWorkflow('Bàn tay ảo: Chuỗi hành động đa bước', [...outerSteps]);

  let failedCount = 0;
  try {
    for (let i = 0; i < virtualHandsActs.length; i++) {
      if (quantaRecoveryBus.isAborted()) {
        failedCount += 1;
        emitWorkflow(
          isMulti ? 'Bàn tay ảo: Chuỗi hành động đa bước' : 'Bàn tay ảo: Thao tác hiện tại',
          outerSteps,
          'aborted',
          'Đã dừng theo yêu cầu.'
        );
        break;
      }
      if (isMulti) {
        outerSteps[i].status = 'running';
        emitWorkflow('Bàn tay ảo: Chuỗi hành động đa bước', [...outerSteps]);
      }

      let stepError = '';
      const ok = await executeSingleVirtualHandAction(virtualHandsActs[i], {
        text,
        replyContent,
        activeScreen,
        onScreenChange: (next) => {
          activeScreen = next;
        },
        onNavigate,
        isVisual,
        isMultiStep: isMulti,
        isFirstStepInChain: i === 0,
        onProgress: isMulti
          ? (msg) => {
              outerSteps[i].label = msg;
              emitWorkflow('Bàn tay ảo: Chuỗi hành động đa bước', [...outerSteps]);
            }
          : undefined,
        onError: (err) => {
          stepError = err;
        },
      });

      if (isMulti) {
        outerSteps[i].status = ok ? 'done' : 'failed';
        if (ok && i + 1 < outerSteps.length) outerSteps[i + 1].status = 'running';
        emitWorkflow('Bàn tay ảo: Chuỗi hành động đa bước', [...outerSteps]);
      }

      if (!ok) {
        failedCount += 1;
        if (!quantaRecoveryBus.isAborted()) {
          quantaRecoveryBus.reportIncident({
            source: (virtualHandsActs[i]?.data as any)?.actionType === 'wait_for' ? 'wait_for' : 'virtual_hands',
            operationLabel: outerSteps[i].label,
            errorMessage: stepError || `Bước "${outerSteps[i].label}" không thực hiện được trên màn hình ${activeScreen}.`,
            screen: activeScreen,
            failedStep: outerSteps[i].label,
            remainingSteps: outerSteps.slice(i + 1).map((s) => s.label),
            originalGoal: text,
          });
        }
        break;
      }
      if (i + 1 < virtualHandsActs.length) {
        await new Promise((r) => setTimeout(r, isVisual ? 250 : 60));
      }
    }
  } finally {
    quantaRecoveryBus.endTask(taskId);
  }
  return failedCount === 0;
}
