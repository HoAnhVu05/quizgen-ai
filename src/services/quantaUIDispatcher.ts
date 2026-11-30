/**
 * Quanta UI Dispatcher - Central Human-Surrogate Action Driver
 * 
 * Nguyên lý: Command Registry & Visual Execution Pipeline
 * - Cho phép Quanta đóng vai trò "Bàn tay ảo": điều khiển trực tiếp các thao tác trên UI
 *   thay vì chạy ngầm qua API backend độc lập.
 * - Các component React đăng ký (register) hành vi xử lý khi mount.
 * - Thực thi tuần tự (dispatchSequence) kèm hiệu ứng thị giác và phản hồi trạng thái tức thì.
 */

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
  | 'CUSTOM_ACTION';

export interface QuantaUIAction {
  type: QuantaActionType | string;
  payload?: any;
  label?: string; // Tên hiển thị người dùng nhìn thấy (vd: "Đang chuyển sang Step 2...")
}

export type ActionHandler = (payload: any) => Promise<any> | any;

class QuantaUIDispatcher {
  private handlers: Map<string, Set<ActionHandler>> = new Map();
  private stateGetters: Map<string, () => any> = new Map();
  private executingListeners: Set<(isExecuting: boolean, label: string) => void> = new Set();
  private isExecuting = false;
  private currentLabel = '';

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

  private notifyExecuting(isExecuting: boolean, label: string = '') {
    this.isExecuting = isExecuting;
    this.currentLabel = label;
    for (const listener of this.executingListeners) {
      try {
        listener(isExecuting, label);
      } catch {}
    }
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
        await handler(action.payload);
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
   * @param actions Danh sách hành động tuần tự
   * @param delayBetweenMs Khoảng trễ tự nhiên để mắt người quan sát được (mặc định 350ms)
   */
  public async dispatchSequence(
    actions: QuantaUIAction[],
    options: { delayBetweenMs?: number; onProgress?: (index: number, total: number) => void } = {}
  ): Promise<void> {
    const delay = options.delayBetweenMs ?? 350;

    try {
      for (let i = 0; i < actions.length; i++) {
        const act = actions[i];
        options.onProgress?.(i + 1, actions.length);
        this.notifyExecuting(true, act.label || `Quanta đang thao tác: ${act.type}...`);

        const handlers = this.handlers.get(act.type);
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
      this.notifyExecuting(false);
    }
  }
}

// Singleton Instance dùng chung toàn ứng dụng
export const quantaUIDispatcher = new QuantaUIDispatcher();
