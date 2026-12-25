import { QuantaDOMOperator } from '../../services/quantaDOMOperator';
import { QuantaTreeRunner } from '../../services/quantaTreeRunner';
import { WorkflowLiveStep, runWithVisualSpotlight } from '../../services/quantaCommandRegistry';
import { isValidScreenId } from '../../services/quantaCommands/helpers';
import { ScreenId } from '../../types';
import { SingleActionContext, mapVirtualHandToCommand } from './copilotVirtualHandMapper';

const MODAL_EXEMPT_ACTIONS = new Set([
  'wait_for',
  'open_pricing',
  'open_billing',
  'open_profile',
  'get_profile',
  'update_profile',
  'revoke_sessions',
  'create_order',
  'validate_voucher',
  'list_plans',
  'my_subscription',
  'order_history',
  'openapi_sync',
]);

export function emitWorkflow(
  workflowName: string,
  steps: WorkflowLiveStep[],
  statusOverride?: 'running' | 'completed' | 'failed' | 'aborted',
  reason?: string
): void {
  const running = steps.find((s) => s.status === 'running');
  const failed = steps.find((s) => s.status === 'failed');
  const allDone = steps.length > 0 && steps.every((s) => s.status === 'done');
  const anyFailed = steps.some((s) => s.status === 'failed');
  const completedCount = steps.filter((s) => s.status === 'done').length;
  const status =
    statusOverride || (allDone ? 'completed' : anyFailed ? 'failed' : 'running');

  if (typeof window === 'undefined') return;
  window.dispatchEvent(
    new CustomEvent('quanta:workflow-update', {
      detail: {
        workflowName,
        currentStepIndex: Math.min(steps.length, completedCount + 1),
        totalSteps: steps.length,
        stepDescription:
          reason ||
          (running
            ? running.label
            : anyFailed
            ? failed?.label || 'Thao tác gặp lỗi.'
            : allDone
            ? 'Đã hoàn tất toàn bộ các bước!'
            : 'Đang xử lý...'),
        status,
        steps: steps.map((s, idx) => ({
          index: idx + 1,
          label: s.label,
          status: status === 'aborted' && s.status === 'running' ? ('failed' as const) : s.status,
        })),
      },
    })
  );
}

export async function dismissBlockingModalsIfNeeded(
  actionType: string,
  resolvedTarget: string,
  targetScreen?: ScreenId
): Promise<void> {
  if (typeof window === 'undefined' || typeof document === 'undefined') return;
  if (MODAL_EXEMPT_ACTIONS.has(actionType)) return;

  if (resolvedTarget) {
    await QuantaTreeRunner.preloadMap();
    const def = QuantaTreeRunner.getElementDef(resolvedTarget);
    if (def && /(?:modal|dialog|popup)/i.test(def.zone || '')) return;
    try {
      const escaped = typeof CSS !== 'undefined' && CSS.escape ? CSS.escape(resolvedTarget) : resolvedTarget;
      const directEl =
        document.querySelector<HTMLElement>(`[data-testid="${escaped}"]`) ||
        (/^[.#[]/.test(resolvedTarget) ? document.querySelector<HTMLElement>(resolvedTarget) : null);
      if (directEl && QuantaDOMOperator.isVisible(directEl)) {
        const insideModal = directEl.closest('[role="dialog"], [aria-modal="true"], .fixed.inset-0');
        if (insideModal && !insideModal.closest('[data-quanta-copilot-panel="true"]')) return;
      }
    } catch {}
  }

  window.dispatchEvent(new CustomEvent('quanta:close-global-modals', { detail: { targetScreen } }));
}

export async function executeSingleVirtualHandAction(act: any, ctx: SingleActionContext): Promise<boolean> {
  if (!act || act.type !== 'virtual_hands' || !act.data) return false;
  const data = act.data as any;
  const payload = data.payload || {};
  const preResolvedTarget = String(
    data.selector || data.targetName || payload.elementId || payload.label || payload.targetName || payload.selector || ''
  );

  const safeStepScreen = isValidScreenId(data.targetScreen) ? (data.targetScreen as ScreenId) : undefined;
  if (
    ctx.isFirstStepInChain !== false ||
    data.actionType === 'navigate' ||
    Boolean(safeStepScreen && safeStepScreen !== ctx.activeScreen)
  ) {
    await dismissBlockingModalsIfNeeded(data.actionType, preResolvedTarget, safeStepScreen || ctx.activeScreen);
  }

  const mapped = mapVirtualHandToCommand(act, ctx);
  if (!mapped) return false;

  const steps: WorkflowLiveStep[] = [{ id: '1', label: mapped.label, status: 'running' }];
  if (!ctx.isMultiStep) emitWorkflow(mapped.title, [...steps]);

  const result = await runWithVisualSpotlight({
    testId: mapped.spotlightTestId,
    screen: mapped.screen,
    label: mapped.label,
    onNavigate: (s) => {
      ctx.onNavigate?.(s);
      ctx.onScreenChange(s);
    },
    commandId: mapped.commandId,
    params: {
      ...mapped.params,
      onStatus: (msg: string) => {
        steps[0].label = msg;
        if (ctx.isMultiStep) ctx.onProgress?.(msg);
        else emitWorkflow(mapped.title, [...steps]);
      },
    },
  });

  if (result.ok) {
    if (mapped.screen) {
      ctx.onScreenChange(mapped.screen);
    } else if (data.actionType === 'wait_for') {
      const waitedScreen = mapped.params?.waitScreen;
      if (isValidScreenId(waitedScreen)) {
        ctx.onScreenChange(waitedScreen);
      }
    }
  }
  steps[0].status = result.ok ? 'done' : 'failed';
  if (!result.ok && result.error) {
    steps[0].label = result.error;
    ctx.onError?.(result.error);
  }
  if (!ctx.isMultiStep) emitWorkflow(mapped.title, [...steps]);
  return result.ok;
}
