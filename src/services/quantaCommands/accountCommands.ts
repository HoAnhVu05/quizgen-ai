import {
  normalizeProfileDelta,
  registerAccountManageCommand,
  type RegisterFn,
} from './accountCommandsProfile';
import { registerPaymentManageCommand } from './accountCommandsBilling';
import { registerBillingReadCommand } from './accountCommandsBillingRead';

export { normalizeProfileDelta };

/**
 * Đăng ký nhóm lệnh Tài khoản & Thanh toán (`account.manage`, `payment.manage`, `billing.read`).
 */
export function registerAccountCommands(register: RegisterFn): void {
  registerAccountManageCommand(register);
  registerPaymentManageCommand(register);
  registerBillingReadCommand(register);
}
