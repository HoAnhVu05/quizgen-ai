/**
 * Quanta Support, Billing & Pricing Workflows
 * Thực thi luồng Hỗ trợ kỹ thuật, Gói cước & Bảng giá nâng cấp thông qua Cây Địa Chỉ UI.
 */

import { QuantaTreeRunner, TreeExecOptions } from './quantaTreeRunner';
import { WorkflowLiveStep, WorkflowStepCallback } from './quantaWorkflowRegistry';

export class QuantaSupportBillingWorkflows {
  /**
   * Mở Modal Lịch sử mua gói & Hạn mức (tab Billing)
   */
  public static async executeOpenBilling(
    onUpdate?: WorkflowStepCallback
  ): Promise<boolean> {
    const steps: WorkflowLiveStep[] = [
      { id: '1', label: 'Mở hộp thoại Tài khoản & Lịch sử gói cước', status: 'running' },
      { id: '2', label: 'Chọn tab Lịch sử mua gói & Thanh toán', status: 'pending' },
    ];
    onUpdate?.([...steps]);

    const makeOpts = (idx: number): TreeExecOptions => ({
      onStatus: (msg) => {
        steps[idx].label = msg;
        onUpdate?.([...steps]);
      },
    });

    const step1 = await QuantaTreeRunner.ensureZoneOpen('billing.modal', makeOpts(0));
    if (!step1.ok) {
      steps[0].label = step1.error || steps[0].label;
      steps[0].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    steps[0].status = 'done';
    steps[1].status = 'running';
    onUpdate?.([...steps]);

    const step2 = await QuantaTreeRunner.clickAddress('sidebar-modal-billing-tab', makeOpts(1));
    if (!step2.ok) {
      steps[1].label = step2.error || steps[1].label;
      steps[1].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    steps[1].status = 'done';
    onUpdate?.([...steps]);
    return true;
  }

  /**
   * Mở Modal Bảng giá nâng cấp gói (và chọn sẵn gói nếu người dùng chỉ định rõ planCode)
   */
  public static async executeOpenPricing(
    params: { planCode?: string } = {},
    onUpdate?: WorkflowStepCallback
  ): Promise<boolean> {
    const cleanPlan = (params.planCode || '').trim().toUpperCase();
    const steps: WorkflowLiveStep[] = [
      { id: '1', label: 'Mở Bảng giá & Các gói nâng cấp QuizGen AI', status: 'running' },
    ];
    if (cleanPlan && ['PRO_MONTH', 'PRO_YEAR', 'ENTERPRISE'].includes(cleanPlan)) {
      steps.push({ id: '2', label: `Chọn gói ${cleanPlan} & mở mã VietQR thanh toán`, status: 'pending' });
    }
    onUpdate?.([...steps]);

    const makeOpts = (idx: number): TreeExecOptions => ({
      onStatus: (msg) => {
        steps[idx].label = msg;
        onUpdate?.([...steps]);
      },
    });

    const step1 = await QuantaTreeRunner.ensureZoneOpen('pricing.modal', makeOpts(0));
    if (!step1.ok) {
      steps[0].label = step1.error || steps[0].label;
      steps[0].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    steps[0].status = 'done';

    if (steps.length > 1) {
      steps[1].status = 'running';
      onUpdate?.([...steps]);
      const targetBtnId = `pricing-select-${cleanPlan.toLowerCase()}-btn`;
      const step2 = await QuantaTreeRunner.clickAddress(targetBtnId, makeOpts(1));
      if (!step2.ok) {
        steps[1].label = step2.error || steps[1].label;
        steps[1].status = 'failed';
        onUpdate?.([...steps]);
        return false;
      }
      steps[1].status = 'done';
    }

    onUpdate?.([...steps]);
    return true;
  }

  /**
   * Điều khiển Trung tâm Hỗ trợ (chuyển tab FAQ / Phiếu của tôi / Tạo phiếu mới & điền sẵn nội dung)
   */
  public static async executeSupportTab(
    params: { tab?: 'faq' | 'my_tickets' | 'create_ticket'; text?: string; title?: string; description?: string },
    onUpdate?: WorkflowStepCallback
  ): Promise<boolean> {
    const tab = params.tab || (params.title || params.description ? 'create_ticket' : 'faq');
    const tabMap: Record<string, { btnId: string; label: string }> = {
      faq: { btnId: 'support-tab-faq-btn', label: 'Mở tab Cẩm nang FAQ' },
      my_tickets: { btnId: 'support-tab-my-tickets-btn', label: 'Mở tab Phiếu hỗ trợ của tôi' },
      create_ticket: { btnId: 'support-tab-create-ticket-btn', label: 'Mở tab Tạo phiếu hỗ trợ mới' },
    };
    const picked = tabMap[tab] || tabMap.faq;

    const steps: WorkflowLiveStep[] = [
      { id: '1', label: picked.label, status: 'running' },
    ];
    if (tab === 'faq' && params.text) {
      steps.push({ id: '2', label: 'Tìm kiếm từ khóa trong Cẩm nang FAQ', status: 'pending' });
    } else if (tab === 'create_ticket' && (params.title || params.description || params.text)) {
      steps.push({ id: '2', label: 'Điền sẵn nội dung phiếu hỗ trợ để Thầy kiểm tra', status: 'pending' });
    }
    onUpdate?.([...steps]);

    const makeOpts = (idx: number): TreeExecOptions => ({
      onStatus: (msg) => {
        steps[idx].label = msg;
        onUpdate?.([...steps]);
      },
    });

    const step1 = await QuantaTreeRunner.clickAddress(picked.btnId, makeOpts(0));
    if (!step1.ok) {
      steps[0].label = step1.error || steps[0].label;
      steps[0].status = 'failed';
      onUpdate?.([...steps]);
      return false;
    }
    steps[0].status = 'done';

    if (steps.length > 1) {
      steps[1].status = 'running';
      onUpdate?.([...steps]);
      if (tab === 'faq' && params.text) {
        const resSearch = await QuantaTreeRunner.typeAddress('support-faq-search-input', params.text, makeOpts(1));
        if (!resSearch.ok) {
          steps[1].label = resSearch.error || steps[1].label;
          steps[1].status = 'failed';
          onUpdate?.([...steps]);
          return false;
        }
      } else if (tab === 'create_ticket') {
        const subj = params.title || params.text || '';
        if (subj) {
          const resSub = await QuantaTreeRunner.typeAddress('support-ticket-subject-input', subj, makeOpts(1));
          if (!resSub.ok) {
            steps[1].label = resSub.error || steps[1].label;
            steps[1].status = 'failed';
            onUpdate?.([...steps]);
            return false;
          }
        }
        const desc = params.description || '';
        if (desc) {
          await QuantaTreeRunner.typeAddress('support-ticket-description-input', desc, makeOpts(1));
        }
      }
      steps[1].status = 'done';
    }

    onUpdate?.([...steps]);
    return true;
  }
}
