/**
 * Quanta UI Dispatcher - Central Human-Surrogate Action Driver
 * 
 * Nguyên lý: Command Registry & Visual Execution Pipeline
 * - Cho phép Quanta đóng vai trò "Bàn tay ảo": điều khiển trực tiếp các thao tác trên UI
 *   thay vì chạy ngầm qua API backend độc lập.
 * - Hỗ trợ Universal DOM Operator: Tìm và bấm BẤT KỲ nút bấm nào hoặc điền form
 * - Tích hợp Bộ cảm biến can thiệp (Intervention Sensor): Nhường quyền tức thì khi người dùng chạm chuột,
 *   báo cáo lại phần tử vừa chạm và hỏi người dùng có muốn AI tiếp tục hay không.
 */

import { QuantaDOMOperator } from './quantaDOMOperator';

export type QuantaActionType =
  | 'NAVIGATE_STEP'
  | 'NAVIGATE_SCREEN'
  | 'SET_BLOOM_MATRIX'
  | 'TRIGGER_GENERATE'
  | 'FILTER_QUESTIONS'
  | 'UPDATE_QUESTION'
  | 'SELECT_QUESTIONS'
  | 'TRIGGER_EXPORT'
  | 'HIGHLIGHT_ELEMENT'
  | 'OPEN_MODAL'
  | 'DOM_CLICK'
  | 'DOM_TYPE'
  | 'CUSTOM_ACTION';

export interface QuantaUIAction {
  type: QuantaActionType | string;
  payload?: any;
  label?: string; // Tên hiển thị người dùng nhìn thấy (vd: "Đang bấm nút Đăng bài...")
}

export type ActionHandler = (payload: any) => Promise<any> | any;

export interface QuantaIntervention {
  targetName: string;
  remainingCount: number;
  resume: () => void;
  cancel: () => void;
}

class QuantaUIDispatcher {
  private handlers: Map<string, Set<ActionHandler>> = new Map();
  private stateGetters: Map<string, () => any> = new Map();
  private executingListeners: Set<(isExecuting: boolean, label: string) => void> = new Set();
  private interventionListeners: Set<(info: QuantaIntervention | null) => void> = new Set();
  
  private isExecuting = false;
  private currentLabel = '';
  private isPaused = false;
  private isAborted = false;
  private remainingActions: QuantaUIAction[] = [];
  private activeSequenceOptions: any = null;

  constructor() {
    // Đăng ký sẵn 2 hành vi Universal DOM Interaction
    this.register('DOM_CLICK', async (payload) => {
      const label = typeof payload === 'string' ? payload : payload?.label || payload?.target || payload?.selector;
      const el = await QuantaDOMOperator.waitForElement(label, { timeoutMs: 3200, preferModal: true });
      if (el) {
        await QuantaDOMOperator.click(el);
        return true;
      }
      console.warn(`[QuantaDispatcher] Không tìm thấy phần tử nào có nhãn '${label}'`);
      return false;
    });

    this.register('DOM_TYPE', async (payload) => {
      const label = payload?.label || payload?.target || payload?.placeholder || payload?.selector;
      const text = payload?.text || payload?.value || '';
      const el = QuantaDOMOperator.findInputElement(label);
      if (el) {
        await QuantaDOMOperator.humanType(el, text, { delayPerCharMs: 18 });
        return true;
      }
      console.warn(`[QuantaDispatcher] Không tìm thấy ô nhập liệu nào có nhãn '${label}'`);
      return false;
    });
  }

  /**
   * Đăng ký một hành động UI từ một React Component
   */
  public register(actionType: string, handler: ActionHandler): () => void {
    if (!this.handlers.has(actionType)) {
      this.handlers.set(actionType, new Set());
    }
    this.handlers.get(actionType)!.add(handler);

    return () => {
      const set = this.handlers.get(actionType);
      if (set) {
        set.delete(handler);
        if (set.size === 0) {
          this.handlers.delete(actionType);
        }
      }
    };
  }

  /**
   * Đăng ký bộ theo dõi trạng thái màn hình (Đôi mắt Quanta)
   */
  public registerStateGetter(key: string, getter: () => any): () => void {
    this.stateGetters.set(key, getter);
    return () => {
      this.stateGetters.delete(key);
    };
  }

  /**
   * Lấy toàn bộ trạng thái UI trực tiếp từ các màn hình đang mở
   */
  public getSnapshot(): Record<string, any> {
    const snapshot: Record<string, any> = {};
    for (const [key, getter] of this.stateGetters.entries()) {
      try {
        snapshot[key] = getter();
      } catch (err) {
        console.warn(`[QuantaDispatcher] Lỗi đọc state snapshot '${key}':`, err);
      }
    }
    return snapshot;
  }

  /**
   * Lắng nghe trạng thái đang thực thi của Bàn tay ảo để hiển thị UI Visual Cue
   */
  public onExecutionChange(listener: (isExecuting: boolean, label: string) => void): () => void {
    this.executingListeners.add(listener);
    listener(this.isExecuting, this.currentLabel);
    return () => {
      this.executingListeners.delete(listener);
    };
  }

  /**
   * Lắng nghe sự kiện can thiệp người dùng (User Intervention)
   */
  public onIntervention(listener: (info: QuantaIntervention | null) => void): () => void {
    this.interventionListeners.add(listener);
    return () => {
      this.interventionListeners.delete(listener);
    };
  }

  private notifyExecuting(isExecuting: boolean, label: string = '') {
    this.isExecuting = isExecuting;
    this.currentLabel = label;
    for (const listener of this.executingListeners) {
      try {
        listener(isExecuting, label);
      } catch {}
    }
  }

  private notifyIntervention(info: QuantaIntervention | null) {
    for (const listener of this.interventionListeners) {
      try {
        listener(info);
      } catch {}
    }
  }

  /**
   * Hủy bỏ hoàn toàn chuỗi thao tác đang chạy
   */
  public abort(): void {
    this.isAborted = true;
    this.isPaused = false;
    this.remainingActions = [];
    this.notifyExecuting(false);
    this.notifyIntervention(null);
  }

  /**
   * Tiếp tục chuỗi thao tác sau khi tạm dừng can thiệp
   */
  public resume(): void {
    if (this.remainingActions.length === 0) return;
    this.isPaused = false;
    this.isAborted = false;
    this.notifyIntervention(null);
    const toRun = [...this.remainingActions];
    const opts = this.activeSequenceOptions;
    this.remainingActions = [];
    void this.dispatchSequence(toRun, opts);
  }

  /**
   * Thực thi một hành động đơn lẻ
   */
  public async dispatch(action: QuantaUIAction): Promise<boolean> {
    const handlers = this.handlers.get(action.type);
    if (!handlers || handlers.size === 0) {
      console.warn(`[QuantaDispatcher] Không tìm thấy handler cho hành động '${action.type}'`);
      return false;
    }

    this.notifyExecuting(true, action.label || `Đang thực hiện ${action.type}...`);
    try {
      for (const handler of Array.from(handlers)) {
        const res = await handler(action.payload);
        if (res === false) return false;
      }
      return true;
    } catch (err) {
      console.error(`[QuantaDispatcher] Lỗi khi thực thi '${action.type}':`, err);
      return false;
    } finally {
      this.notifyExecuting(false);
    }
  }

  /**
   * Thực thi một chuỗi hành động mô phỏng thao tác tay người tuần tự
   * Có tích hợp Bộ cảm biến can thiệp của người dùng
   */
  public async dispatchSequence(
    actions: QuantaUIAction[],
    options: { delayBetweenMs?: number; onProgress?: (index: number, total: number) => void } = {}
  ): Promise<void> {
    const delay = options.delayBetweenMs ?? 350;
    this.activeSequenceOptions = options;
    this.isAborted = false;
    this.isPaused = false;

    // Gắn Bộ cảm biến can thiệp người dùng với Bong bóng Hãm phanh (Capture Shield)
    const onUserInteraction = (e: MouseEvent | KeyboardEvent) => {
      // 🛡️ Bỏ qua nếu sự kiện được phát ra bởi Quanta (synthetic / programmatic events)
      if (!e.isTrusted) return;
      if (!this.isExecuting || this.isPaused || this.isAborted) return;

      // Nếu là sự kiện chuột: CHỈ bắt chuột trái thực sự có lực nhấn
      if ('button' in e && e.button !== 0) return;

      const target = e.target as HTMLElement;
      if (!target) return;

      // Bỏ qua nếu người dùng click vào chính thanh thông báo Quanta HUD
      if (target.closest('.quanta-hud-banner')) return;

      // 🛡️ BONG BÓNG HÃM PHANH (Capture Shield):
      // Nuốt chửng cú click đầu tiên để phần tử bên dưới KHÔNG nhận lệnh click nhầm!
      e.preventDefault();
      e.stopPropagation();
      e.stopImmediatePropagation();

      // Phát hiện can thiệp: Lấy tên phần tử người dùng vừa bấm
      const targetName =
        target.innerText?.trim() ||
        target.getAttribute('aria-label') ||
        target.getAttribute('title') ||
        target.getAttribute('placeholder') ||
        target.tagName.toLowerCase();

      console.log(`[QuantaDispatcher] Phanh khẩn cấp: Can thiệp vào [${targetName}] -> Tạm dừng Bàn tay ảo`);
      this.isPaused = true;
      this.notifyExecuting(false);

      this.notifyIntervention({
        targetName: targetName.slice(0, 30),
        remainingCount: this.remainingActions.length,
        resume: () => this.resume(),
        cancel: () => this.abort(),
      });
    };

    window.addEventListener('mousedown', onUserInteraction as any, true);
    window.addEventListener('keydown', onUserInteraction as any, true);

    try {
      for (let i = 0; i < actions.length; i++) {
        if (this.isAborted) break;
        if (this.isPaused) {
          this.remainingActions = actions.slice(i);
          return;
        }

        const act = actions[i];
        options.onProgress?.(i + 1, actions.length);
        this.notifyExecuting(true, act.label || `Quanta đang thao tác: ${act.type}...`);

        let handlers = this.handlers.get(act.type);
        if (!handlers || handlers.size === 0) {
          // Chờ tối đa 800ms phòng trường hợp màn hình vừa điều hướng đang mount handler
          for (let retry = 0; retry < 8; retry++) {
            await new Promise((r) => setTimeout(r, 100));
            if (this.isAborted || this.isPaused) break;
            handlers = this.handlers.get(act.type);
            if (handlers && handlers.size > 0) break;
          }
        }

        if (handlers && handlers.size > 0) {
          for (const handler of Array.from(handlers)) {
            try {
              await handler(act.payload);
            } catch (err) {
              console.error(`[QuantaDispatcher] Lỗi ở bước ${i + 1} (${act.type}):`, err);
            }
          }
        } else {
          console.warn(`[QuantaDispatcher] Bỏ qua '${act.type}' vì chưa có handler được mount`);
        }

        if (delay > 0 && i < actions.length - 1) {
          await new Promise((resolve) => setTimeout(resolve, delay));
        }
      }
    } finally {
      window.removeEventListener('mousedown', onUserInteraction as any, true);
      window.removeEventListener('keydown', onUserInteraction as any, true);
      if (!this.isPaused) {
        this.notifyExecuting(false);
      }
    }
  }
}

// Singleton Instance dùng chung toàn ứng dụng (neo trên globalThis chống tách instance khi Vite HMR / dynamic import)
const _globalDispatcherHolder = globalThis as typeof globalThis & {
  __quizgenQuantaUIDispatcher?: QuantaUIDispatcher;
};
export const quantaUIDispatcher: QuantaUIDispatcher =
  _globalDispatcherHolder.__quizgenQuantaUIDispatcher ??
  (_globalDispatcherHolder.__quizgenQuantaUIDispatcher = new QuantaUIDispatcher());
