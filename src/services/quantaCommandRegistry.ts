import { ScreenId } from '../types';
import { QuantaDOMOperator } from './quantaDOMOperator';
import { quantaUIDispatcher } from './quantaUIDispatcher';
import { QuantaVisualPlayer } from './quantaVisualPlayer';
import { resolveSafeScreenTarget } from './quantaCommands/helpers';
import { registerUiCommands } from './quantaCommands/uiCommands';
import { registerQGroupCommands } from './quantaCommands/qgroupCommands';
import { registerForumCommands } from './quantaCommands/forumCommands';
import { registerExamCommands } from './quantaCommands/examCommands';
import { registerDocAndSupportCommands } from './quantaCommands/docAndSupportCommands';
import { registerAccountCommands } from './quantaCommands/accountCommands';
import { registerStudyGroupCommands } from './quantaCommands/studyGroupCommands';

export type StepStatus = 'pending' | 'running' | 'done' | 'failed';

export interface WorkflowLiveStep {
  id: string;
  label: string;
  status: StepStatus;
}

export type WorkflowStepCallback = (steps: WorkflowLiveStep[]) => void;

export interface CommandResult {
  ok: boolean;
  status: string;
  data?: any;
  error?: string;
}

export type CommandHandler = (params?: any) => Promise<CommandResult> | CommandResult;

export interface VisualSpotlightOptions {
  testId?: string;
  screen?: ScreenId;
  label?: string;
  onNavigate?: (s: ScreenId) => void;
  commandId: string;
  params?: any;
}

export const CONSOLIDATED_QUANTA_COMMANDS = [
  'ui.openView',
  'ui.interact',
  'qgroup.setPreference',
  'qgroup.sendMessage',
  'qgroup.membership',
  'forum.managePost',
  'doc.manage',
  'exam.generate',
  'exam.review',
  'exam.export',
  'support.ticket',
] as const;

export const LECTURER_EXTENDED_COMMANDS = [
  'account.manage',
  'payment.manage',
] as const;

export const V3_DOMAIN_COMMANDS = [
  'studyGroup.list',
  'studyGroup.manage',
  'billing.read',
  'qgroup.chatManage',
  'qgroup.group',
  'qgroup.friend',
] as const;

export const ALL_QUANTA_COMMANDS = [
  ...CONSOLIDATED_QUANTA_COMMANDS,
  ...LECTURER_EXTENDED_COMMANDS,
  ...V3_DOMAIN_COMMANDS,
] as const;

const commandHandlers = new Map<string, CommandHandler>();

export function registerCommand(id: string, handler: CommandHandler): () => void {
  const cleanId = String(id || '').trim();
  if (!cleanId) {
    throw new Error('Command ID cannot be empty.');
  }
  commandHandlers.set(cleanId, handler);
  return () => {
    if (commandHandlers.get(cleanId) === handler) {
      commandHandlers.delete(cleanId);
    }
  };
}

export function hasCommand(id: string): boolean {
  return commandHandlers.has(String(id || '').trim());
}

export function listCommands(): string[] {
  return Array.from(commandHandlers.keys()).sort((a, b) => a.localeCompare(b));
}

export async function runCommand(id: string, params?: any): Promise<CommandResult> {
  const cleanId = String(id || '').trim();
  const handler = commandHandlers.get(cleanId);
  if (!handler) {
    return {
      ok: false,
      status: 'not_found',
      error: `Lệnh "${cleanId}" chưa được đăng ký trong Quanta Command Registry.`,
    };
  }
  try {
    const result = await handler(params);
    if (!result || typeof result !== 'object') {
      return { ok: true, status: 'completed', data: result };
    }
    return result;
  } catch (err: any) {
    return {
      ok: false,
      status: 'error',
      error: err?.message || `Lỗi khi thực thi lệnh "${cleanId}".`,
    };
  }
}

export async function runWithVisualSpotlight(opts: VisualSpotlightOptions): Promise<CommandResult> {
  if (QuantaDOMOperator.isVisualMode() && typeof document !== 'undefined') {
    try {
      const validScreen = opts.screen ? resolveSafeScreenTarget(opts.screen) : undefined;
      if (validScreen) {
        const currentScreen = quantaUIDispatcher.getSnapshot()?.global?.currentScreen;
        if (currentScreen !== validScreen) {
          const navOk = await quantaUIDispatcher.dispatch({
            type: 'NAVIGATE_SCREEN',
            payload: { screen: validScreen },
          });
          if (!navOk) {
            opts.onNavigate?.(validScreen);
          }
        }
      }

      const hasExplicitVisualSteps =
        Array.isArray(opts.params?.visualSteps) && opts.params.visualSteps.length > 0;
      if (opts.testId && !hasExplicitVisualSteps) {
        const escaped =
          typeof CSS !== 'undefined' && typeof CSS.escape === 'function'
            ? CSS.escape(opts.testId)
            : opts.testId.replace(/"/g, '\\"');
        const selector = `[data-testid="${escaped}"]`;
        const el = await QuantaDOMOperator.waitForElement(selector, { timeoutMs: 1200 });
        if (el) {
          await QuantaVisualPlayer.playVisualSequence(
            [{ kind: 'cursor', testId: opts.testId, label: opts.label || opts.commandId, durationMs: 550 }],
            () => {}
          );
        } else {
          console.warn(
            `[QuantaCommandRegistry] Không tìm thấy phần tử spotlight "${selector}" cho lệnh "${opts.commandId}"; vẫn thực thi lệnh trực tiếp.`
          );
        }
      }
    } catch (err) {
      console.warn(
        `[QuantaCommandRegistry] Spotlight trực quan gặp lỗi cho lệnh "${opts.commandId}", tiếp tục thực thi lệnh thật:`,
        err
      );
    }
  }

  return await runCommand(opts.commandId, opts.params);
}

const registerIfMissing = (id: string, handler: CommandHandler): (() => void) => {
  if (hasCommand(id)) {
    return () => {};
  }
  return registerCommand(id, handler);
};

export function registerDefaultQuantaCommands(): void {
  registerUiCommands(registerIfMissing, runCommand);
  registerQGroupCommands(registerIfMissing, runCommand);
  registerForumCommands(registerIfMissing);
  registerExamCommands(registerIfMissing);
  registerDocAndSupportCommands(registerIfMissing);
  registerAccountCommands(registerIfMissing);
  registerStudyGroupCommands(registerIfMissing);
}

registerDefaultQuantaCommands();
