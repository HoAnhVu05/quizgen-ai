import { useEffect } from 'react';
import { quantaUIDispatcher, ActionHandler } from '../services/quantaUIDispatcher';

/**
 * Hook cho phép một React component đăng ký hành động bàn tay ảo của Quanta.
 * Tự động hủy đăng ký khi component unmount.
 */
export function useQuantaAction(
  actionType: string,
  handler: ActionHandler,
  deps: React.DependencyList = []
): void {
  useEffect(() => {
    const unregister = quantaUIDispatcher.register(actionType, handler);
    return unregister;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [actionType, ...deps]);
}

/**
 * Hook cho phép một React component cung cấp snapshot dữ liệu cho Quanta (Đôi mắt Quanta)
 */
export function useQuantaStateObserver(
  screenKey: string,
  stateGetter: () => any,
  deps: React.DependencyList = []
): void {
  useEffect(() => {
    const unregister = quantaUIDispatcher.registerStateGetter(screenKey, stateGetter);
    return unregister;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [screenKey, ...deps]);
}
