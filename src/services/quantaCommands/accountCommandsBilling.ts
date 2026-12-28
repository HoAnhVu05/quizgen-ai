import apiClient, { API_BASE } from '../apiClient';
import {
  dispatchWindowEvent,
  getCurrentUserFromStorage,
  playCommandWithReplay,
  spotlightIfVisible,
} from './helpers';
import type { RegisterFn } from './accountCommandsProfile';

export function registerPaymentManageCommand(register: RegisterFn): void {
  register('payment.manage', async (params: any = {}) => {
    const rawAction = String(params?.action || params?.subAction || params?.operation || 'open_pricing')
      .trim()
      .toLowerCase();
    const alreadyExecuted = Boolean(params?.alreadyExecutedByBackend);
    const skipVisual = Boolean(params?.skipVisual);
    const silentSync = Boolean(params?.silentSync);
    const user = getCurrentUserFromStorage();

    if (rawAction === 'open_pricing' || rawAction === 'list_plans') {
      const planCode = params?.planCode ? String(params.planCode).trim().toUpperCase() : undefined;
      dispatchWindowEvent('quanta:open-pricing', { planCode, plans: params?.deltaPayload?.plans || params?.plans });
      dispatchWindowEvent('quizgen:open-pricing-modal', { planCode });
      if (!skipVisual) {
        if (planCode) {
          await spotlightIfVisible(`pricing-select-${planCode.toLowerCase()}-btn`, `Gói ${planCode}`, 800, { skipVisual });
        } else {
          await spotlightIfVisible('pricing-modal', 'Bảng giá & Gói cước', 800, { skipVisual });
        }
      }
      return { ok: true, status: 'opened', data: { action: rawAction, view: 'pricing', planCode } };
    }

    if (rawAction === 'open_billing' || rawAction === 'my_subscription' || rawAction === 'order_history') {
      dispatchWindowEvent('quanta:open-billing', { tab: rawAction, ...(params?.deltaPayload || {}) });
      dispatchWindowEvent('quanta:payment-sync', { action: rawAction, ...(params?.deltaPayload || {}) });
      if (!skipVisual) {
        await spotlightIfVisible('sidebar-account-modal', 'Gói cước & Lịch sử thanh toán', 800, { skipVisual });
      }
      return { ok: true, status: 'opened', data: { action: rawAction, view: 'billing', ...(params?.deltaPayload || {}) } };
    }

    if (rawAction === 'validate_voucher') {
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          let voucherInfo = params?.deltaPayload || null;
          let httpStatus = 200;
          if (!alreadyExecuted) {
            const code = String(params?.voucherCode || params?.code || '').trim();
            if (!code) {
              return { ok: false, status: 'invalid_params', error: 'Thiếu mã ưu đãi để kiểm tra.' };
            }
            const res = await apiClient.fetch(`${API_BASE}/payment/vouchers/validate`, {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({
                code,
                ...(params?.planId !== undefined ? { plan_id: params.planId } : {}),
                ...(params?.planCode !== undefined ? { plan_code: params.planCode } : {}),
              }),
            });
            httpStatus = res.status;
            const resJson = await res.json().catch(() => null);
            if (!res.ok) {
              return {
                ok: false,
                status: 'failed',
                error: resJson?.detail || `Kiểm tra mã ưu đãi thất bại (${res.status}).`,
                data: { httpStatus: res.status, detail: resJson?.detail, ...(resJson && typeof resJson === 'object' ? resJson : {}) },
              };
            }
            voucherInfo = resJson || { code };
          }
          if (!silentSync) {
            dispatchWindowEvent('quanta:payment-sync', { action: 'validate_voucher', voucher: voucherInfo });
          }
          return { ok: true, status: 'validated', data: { action: 'validate_voucher', voucher: voucherInfo, httpStatus } };
        },
        { skipVisual, alreadyExecuted }
      );
    }

    if (rawAction === 'create_order') {
      let order =
        params?.order ||
        params?.orderData ||
        (params?.deltaPayload?.order_id ? params.deltaPayload : params?.deltaPayload?.order) ||
        null;
      let httpStatus = 200;

      if (!order && !alreadyExecuted) {
        if (params?.confirmed !== true) {
          return {
            ok: false,
            status: 'confirmation_required',
            error: 'Cần xác nhận của người dùng trước khi tạo đơn thanh toán.',
          };
        }
        const res = await apiClient.fetch(`${API_BASE}/payment/orders/create`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            ...(params?.planCode !== undefined ? { plan_code: params.planCode } : {}),
            ...(params?.planId !== undefined ? { plan_id: params.planId } : {}),
            ...(params?.voucherCode !== undefined ? { voucher_code: params.voucherCode } : {}),
            user_id: params?.userId || user.id,
            user_email: params?.userEmail || user.email,
            user_name: params?.userName || user.fullName,
            payment_method: params?.paymentMethod || 'VIETQR',
          }),
        });
        httpStatus = res.status;
        const resJson = await res.json().catch(() => null);
        if (!res.ok) {
          return {
            ok: false,
            status: 'failed',
            error: resJson?.detail || `Không thể tạo đơn thanh toán (${res.status}).`,
            data: { httpStatus: res.status, detail: resJson?.detail, ...(resJson && typeof resJson === 'object' ? resJson : {}) },
          };
        }
        order = resJson;
      }

      if (!order) {
        return { ok: false, status: 'not_found', error: 'Không có thông tin đơn thanh toán để hiển thị mã QR.' };
      }

      const isInstantActivated = Boolean(
        params?.instantActivated ||
          order?.instantActivated ||
          order?.instant_activated ||
          String(order?.status || '').toUpperCase() === 'COMPLETED' ||
          (Number(order?.amount_vnd ?? order?.final_amount ?? -1) === 0 && !order?.qr_url)
      );
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          if (!silentSync) {
            if (!isInstantActivated) {
              dispatchWindowEvent('quanta:open-payment-qr', { order });
            }
            dispatchWindowEvent('quanta:payment-sync', {
              action: 'create_order',
              order,
              ...(isInstantActivated ? { refreshSubscription: true, instantActivated: true } : {}),
            });
          }
          if (!skipVisual && !isInstantActivated) {
            await spotlightIfVisible('payment-qr-modal', 'Thanh toán VietQR', 800, { skipVisual });
          }
          return {
            ok: true,
            status: isInstantActivated ? 'instant_activated' : 'order_ready',
            data: { action: 'create_order', order, ...(isInstantActivated ? { instantActivated: true } : {}), httpStatus },
          };
        },
        { skipVisual, alreadyExecuted }
      );
    }

    if (rawAction === 'confirm_order' || rawAction === 'demo_confirm') {
      const orderId = String(
        params?.orderId || params?.order_id || params?.orderCode || params?.deltaPayload?.order_id || ''
      ).trim();
      if (!orderId && !alreadyExecuted) {
        return { ok: false, status: 'invalid_params', error: 'Thiếu mã đơn hàng để xác nhận thanh toán.' };
      }
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          let resultData: any = params?.deltaPayload || {};
          let httpStatus = 200;
          if (!alreadyExecuted) {
            if (params?.tryAutoDetect !== false) {
              const autoRes = await apiClient.fetch(
                `${API_BASE}/payment/orders/${encodeURIComponent(orderId)}/auto-detect`,
                { method: 'POST' }
              );
              if (autoRes.ok) {
                const autoJson = await autoRes.json().catch(() => null);
                if (autoJson?.status === 'COMPLETED') {
                  if (!silentSync) {
                    dispatchWindowEvent('quanta:payment-sync', {
                      action: 'confirm_order',
                      orderId,
                      order: autoJson,
                      refreshSubscription: true,
                    });
                  }
                  return {
                    ok: true,
                    status: 'confirmed',
                    data: { action: 'confirm_order', orderId, httpStatus: autoRes.status, ...autoJson },
                  };
                }
              }
            }
            const confirmRes = await apiClient.fetch(
              `${API_BASE}/payment/orders/${encodeURIComponent(orderId)}/confirm`,
              { method: 'POST' }
            );
            httpStatus = confirmRes.status;
            const confirmJson = await confirmRes.json().catch(() => null);
            if (!confirmRes.ok) {
              return {
                ok: false,
                status: 'failed',
                error: confirmJson?.detail || 'Chưa nhận diện được số dư. Vui lòng thử lại sau 3-5 giây.',
                data: {
                  httpStatus: confirmRes.status,
                  detail: confirmJson?.detail,
                  ...(confirmJson && typeof confirmJson === 'object' ? confirmJson : {}),
                },
              };
            }
            resultData = confirmJson || {};
          }
          if (!silentSync) {
            dispatchWindowEvent('quanta:payment-sync', {
              action: 'confirm_order',
              orderId,
              order: resultData,
              refreshSubscription: true,
            });
          }
          return {
            ok: true,
            status: 'confirmed',
            data: {
              action: 'confirm_order',
              orderId,
              httpStatus,
              ...(resultData && typeof resultData === 'object' ? resultData : {}),
            },
          };
        },
        { skipVisual, alreadyExecuted }
      );
    }

    if (rawAction === 'cancel_order') {
      const orderId = String(
        params?.orderId || params?.order_id || params?.orderCode || params?.deltaPayload?.order_id || ''
      ).trim();
      if (!orderId && !alreadyExecuted) {
        return { ok: false, status: 'invalid_params', error: 'Thiếu mã đơn hàng để hủy thanh toán.' };
      }
      return await playCommandWithReplay(
        params?.visualSteps || [],
        async () => {
          let resultData: any = params?.deltaPayload || {};
          let httpStatus = 200;
          if (!alreadyExecuted) {
            const res = await apiClient.fetch(`${API_BASE}/payment/orders/${encodeURIComponent(orderId)}/cancel`, {
              method: 'POST',
            });
            httpStatus = res.status;
            const resJson = await res.json().catch(() => null);
            if (!res.ok) {
              return {
                ok: false,
                status: 'failed',
                error: resJson?.detail || `Không thể hủy đơn hàng (${res.status}).`,
                data: {
                  httpStatus: res.status,
                  detail: resJson?.detail,
                  ...(resJson && typeof resJson === 'object' ? resJson : {}),
                },
              };
            }
            resultData = resJson || {};
          }
          if (!silentSync) {
            dispatchWindowEvent('quanta:payment-sync', {
              action: 'cancel_order',
              orderId,
              ...(resultData && typeof resultData === 'object' ? resultData : {}),
            });
          }
          return {
            ok: true,
            status: 'cancelled',
            data: {
              action: 'cancel_order',
              orderId,
              httpStatus,
              ...(resultData && typeof resultData === 'object' ? resultData : {}),
            },
          };
        },
        { skipVisual, alreadyExecuted }
      );
    }

    return { ok: false, status: 'invalid_params', error: `Hành động payment.manage không hợp lệ: "${rawAction}".` };
  });
}
