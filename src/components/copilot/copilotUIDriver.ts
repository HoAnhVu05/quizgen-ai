/**
 * Copilot UI Driver - Phân tích ý định & Chuyển đổi thành Bàn tay ảo QuantaUIDispatcher
 * Hỗ trợ Universal DOM Clicker, Synthetic Typing, Forum Posting & Unfriend Actions
 */

import { quantaUIDispatcher, QuantaUIAction } from '../../services/quantaUIDispatcher';
import { QuantaWorkflowRegistry, WorkflowLiveStep } from '../../services/quantaWorkflowRegistry';
import { BloomLevel, ScreenId } from '../../types';

interface DriverExecutionParams {
  userText: string;
  replyContent?: string;
  currentScreen: ScreenId;
  structuredActions?: any[];
}

function cleanTargetName(rawName: string): string {
  return (rawName || '')
    .replace(/(?:dc chưa|được chưa|chưa|cho tao|cho tôi|cho mình|hộ anh|hộ em|giúp anh|giúp em|nhé|nha|với|nhanh|ngay|luôn)$/gi, '')
    .trim();
}

function dispatchWorkflowUpdate(workflowName: string, steps: WorkflowLiveStep[]): void {
  const currentRunning = steps.find((s) => s.status === 'running');
  const allDone = steps.length > 0 && steps.every((s) => s.status === 'done');
  const anyFailed = steps.some((s) => s.status === 'failed');
  const completedCount = steps.filter((s) => s.status === 'done').length;
  const status: 'running' | 'completed' | 'failed' | 'aborted' = allDone
    ? 'completed'
    : anyFailed
    ? 'failed'
    : 'running';

  window.dispatchEvent(
    new CustomEvent('quanta:workflow-update', {
      detail: {
        workflowName,
        currentStepIndex: Math.min(steps.length, completedCount + 1),
        totalSteps: steps.length,
        stepDescription: currentRunning
          ? currentRunning.label
          : allDone
          ? 'Đã hoàn tất toàn bộ các bước!'
          : 'Đang xử lý...',
        status,
        steps: steps.map((s, idx) => ({ index: idx + 1, label: s.label, status: s.status })),
      },
    })
  );
}

export async function executeVirtualHandActions({
  userText,
  replyContent = '',
  currentScreen,
  structuredActions = [],
}: DriverExecutionParams): Promise<boolean> {
  const text = (userText || '').trim();
  const lower = text.toLowerCase();

  // A. Kịch bản Macro 1: HỦY KẾT BẠN (Unfriend Macro)
  const unfriendMatch = /(?:xóa kết bạn|hủy kết bạn|xóa bạn)\s+(?:với\s+)?(?:con\s+|thằng\s+|anh\s+|chị\s+|bạn\s+)?([^\s.,;!?]+(?:\s+[^\s.,;!?]+)*)/i.exec(text);
  if (unfriendMatch) {
    const targetName = cleanTargetName(unfriendMatch[1]);
    if (currentScreen !== 'qgroup') {
      await quantaUIDispatcher.dispatch({ type: 'NAVIGATE_SCREEN', payload: { screen: 'qgroup' } });
      await new Promise((r) => setTimeout(r, 400));
    }
    return await QuantaWorkflowRegistry.executeUnfriend(targetName, (steps) =>
      dispatchWorkflowUpdate('Bàn tay ảo: Hủy kết bạn Q-Group', steps)
    );
  }

  // B. Kịch bản Macro 2: GỌI ĐIỆN / HUDDLE Q-GROUP
  const callMatch = /(?:gọi cho|gọi điện cho|huddle với|gọi huddle cho)\s+(?:con\s+|thằng\s+|anh\s+|chị\s+|bạn\s+)?([^\s.,;!?]+(?:\s+[^\s.,;!?]+)*)/i.exec(text);
  if (callMatch) {
    const targetName = cleanTargetName(callMatch[1]);
    if (currentScreen !== 'qgroup') {
      await quantaUIDispatcher.dispatch({ type: 'NAVIGATE_SCREEN', payload: { screen: 'qgroup' } });
      await new Promise((r) => setTimeout(r, 400));
    }
    return await QuantaWorkflowRegistry.executeHuddleCall(targetName, (steps) =>
      dispatchWorkflowUpdate('Bàn tay ảo: Gọi Huddle Q-Group', steps)
    );
  }

  // C. Kịch bản Macro 3: ĐĂNG BÀI DIỄN ĐÀN (Forum Post Macro)
  if (/(đăng lên diễn đàn|đăng bài|viết bài.*?đăng|ok,?\s*đăng đi|đăng đi)/i.test(lower)) {
    const titleMatch = /tiêu đề[:\s]+["'“]?([^"'”\n]+)/i.exec(text);
    const title = titleMatch ? titleMatch[1].trim() : 'Chia sẻ phương pháp học thuật & Khảo thí';
    let content = text;
    if (replyContent && replyContent.length > 50) {
      content = replyContent.replace(/```[\s\S]*?```/g, '').trim();
    }
    return await QuantaWorkflowRegistry.executeForumPost({ title, content }, (steps) =>
      dispatchWorkflowUpdate('Bàn tay ảo: Đăng bài Diễn đàn', steps)
    );
  }

  // D. Kịch bản Macro 4: KÍCH HOẠT SINH ĐỀ AI (Exam Generation Macro)
  if (/(bắt đầu sinh đề|ấn sinh đề|bấm sinh đề|kích hoạt sinh đề)/i.test(lower)) {
    return await QuantaWorkflowRegistry.executeExamGeneration({}, (steps) =>
      dispatchWorkflowUpdate('Bàn tay ảo: Tạo đề thi Khảo thí', steps)
    );
  }

  const sequence: QuantaUIAction[] = [];

  // 0. Xử lý Structured Actions phát ra trực tiếp từ Tool Execution của Backend (execute_virtual_hands, navigate_screen)
  for (const act of structuredActions) {
    if (act.type === 'virtual_hands' && act.data) {
      const data = act.data as any;
      const targetScreen = data.targetScreen;
      const actionType = data.actionType;
      const payload = data.payload || {};

      if (targetScreen && targetScreen !== currentScreen) {
        sequence.push({
          type: 'NAVIGATE_SCREEN',
          payload: { screen: targetScreen },
          label: `Chuyển sang màn hình ${targetScreen}`,
        });
      }

      if (actionType === 'click') {
        sequence.push({
          type: 'DOM_CLICK',
          payload: { label: data.selector || payload.label },
          label: `Bấm phần tử "${data.selector || payload.label}"`,
        });
      } else if (actionType === 'type') {
        sequence.push({
          type: 'DOM_TYPE',
          payload: { label: data.selector || payload.label, text: payload.text || '' },
          label: `Nhập văn bản vào "${data.selector || payload.label}"`,
        });
      }
    }
  }

  // 1. Phân tích lệnh bấm nút trực tiếp bất kỳ trên màn hình (Universal DOM Click)
  // Ví dụ: "bấm nút Lưu", "ấn nút Xác nhận", "click vào Xuất Word", "bấm Tạo bài viết"
  const clickMatch = /(?:bấm nút|ấn nút|click vào|nhấn nút|bấm vào nút|chọn nút)\s+["'“]?([^"'”\n,.]+)/i.exec(text);
  if (clickMatch) {
    const btnLabel = clickMatch[1].trim();
    if (btnLabel.length > 1) {
      sequence.push({
        type: 'DOM_CLICK',
        payload: { label: btnLabel },
        label: `Bấm nút "${btnLabel}"`,
      });
    }
  }

  // 2. Phân tích lệnh điền dữ liệu vào form (Universal DOM Type)
  // Ví dụ: "điền vào ô Tiêu đề là Đề thi Giữa kỳ", "nhập vào ô Ghi chú: Chú ý công thức"
  const typeMatch = /(?:điền vào ô|nhập vào ô|gõ vào ô)\s+["'“]?([^"'”\n,:]+)["'”]?\s+(?:là|nội dung là|:)\s+["'“]?([^"'”\n]+)/i.exec(text);
  if (typeMatch) {
    const inputLabel = typeMatch[1].trim();
    const inputValue = typeMatch[2].trim();
    sequence.push({
      type: 'DOM_TYPE',
      payload: { label: inputLabel, text: inputValue },
      label: `Điền vào ô "${inputLabel}"`,
    });
  }

  // 3. Phân tích điều hướng Bước (Step 1 -> 4) hoặc Màn hình
  if (/(bước 1|step 1|tải giáo trình|upload sách|upload tài liệu)/i.test(lower)) {
    if (currentScreen !== 'upload') {
      sequence.push({ type: 'NAVIGATE_STEP', payload: { step: 1 }, label: 'Chuyển sang Bước 1 (Tải giáo trình)' });
    }
  } else if (/(bước 2|step 2|sang sinh đề|vào sinh đề|cấu hình ma trận)/i.test(lower)) {
    if (currentScreen !== 'generate') {
      sequence.push({ type: 'NAVIGATE_STEP', payload: { step: 2 }, label: 'Chuyển sang Bước 2 (Cấu hình Bloom)' });
    }
  } else if (/(bước 3|step 3|kiểm duyệt|duyệt câu hỏi|workspace duyệt)/i.test(lower)) {
    if (currentScreen !== 'review') {
      sequence.push({ type: 'NAVIGATE_STEP', payload: { step: 3 }, label: 'Chuyển sang Bước 3 (Không gian duyệt đề)' });
    }
  } else if (/(bước 4|step 4|ngân hàng đề|kho đề|xuất bản đề)/i.test(lower)) {
    if (currentScreen !== 'bank') {
      sequence.push({ type: 'NAVIGATE_STEP', payload: { step: 4 }, label: 'Chuyển sang Bước 4 (Ngân hàng đề)' });
    }
  } else if (/(vào q-group|sang qgroup|nhóm học thuật|mở nhóm)/i.test(lower)) {
    if (currentScreen !== 'qgroup') {
      sequence.push({ type: 'NAVIGATE_SCREEN', payload: { screen: 'qgroup' }, label: 'Mở nhóm học thuật Q-Group' });
    }
  } else if (/(vào diễn đàn|sang forum|mở diễn đàn)/i.test(lower)) {
    if (currentScreen !== 'forum') {
      sequence.push({ type: 'NAVIGATE_SCREEN', payload: { screen: 'forum' }, label: 'Mở Diễn đàn trao đổi' });
    }
  }

  // 6. Phân tích điều khiển ma trận Bloom
  const bloomMatch = /(?:ma trận|bloom)[\s:]+(\d+)[\s,/-]+(\d+)[\s,/-]+(\d+)[\s,/-]+(\d+)/i.exec(text);
  if (bloomMatch) {
    const nb = parseInt(bloomMatch[1], 10);
    const th = parseInt(bloomMatch[2], 10);
    const vd = parseInt(bloomMatch[3], 10);
    const pt = parseInt(bloomMatch[4], 10);
    if (!isNaN(nb) && !isNaN(th) && !isNaN(vd) && !isNaN(pt)) {
      if (currentScreen !== 'generate') {
        sequence.push({ type: 'NAVIGATE_STEP', payload: { step: 2 }, label: 'Mở giao diện Cấu hình Bloom' });
      }
      sequence.push({
        type: 'SET_BLOOM_MATRIX',
        payload: { nhanBiet: nb, thongHieu: th, vanDung: vd, phanTich: pt },
        label: `Cập nhật ma trận Bloom [${nb} - ${th} - ${vd} - ${pt}]`,
      });
    }
  }

  // 7. Phân tích lệnh kích hoạt Sinh đề
  if (/(bắt đầu sinh đề|ấn sinh đề|bấm sinh đề|kích hoạt sinh đề|sinh đề cho)/i.test(lower)) {
    if (currentScreen !== 'generate') {
      sequence.push({ type: 'NAVIGATE_STEP', payload: { step: 2 }, label: 'Mở giao diện Sinh đề AI' });
    }
    sequence.push({
      type: 'TRIGGER_GENERATE',
      payload: {},
      label: 'Kích hoạt nút Bắt đầu sinh đề AI',
    });
  }

  // 8. Phân tích lệnh lọc câu hỏi ở Step 3
  if (/(lọc|chỉ xem|hiển thị các câu)/i.test(lower)) {
    let bloomLevel: BloomLevel | undefined;
    if (/nhận biết/i.test(lower)) bloomLevel = 'Nhận biết';
    else if (/thông hiểu/i.test(lower)) bloomLevel = 'Thông hiểu';
    else if (/vận dụng cao|phân tích/i.test(lower)) bloomLevel = 'Phân tích';
    else if (/vận dụng/i.test(lower)) bloomLevel = 'Vận dụng';

    let status: any = undefined;
    if (/chờ duyệt|pending/i.test(lower)) status = 'pending';
    else if (/đã duyệt|approved/i.test(lower)) status = 'approved';
    else if (/từ chối|rejected/i.test(lower)) status = 'rejected';

    if (bloomLevel || status) {
      if (currentScreen !== 'review') {
        sequence.push({ type: 'NAVIGATE_STEP', payload: { step: 3 }, label: 'Mở Không gian duyệt đề' });
      }
      sequence.push({
        type: 'FILTER_QUESTIONS',
        payload: { bloomLevel, status },
        label: `Lọc câu hỏi: ${bloomLevel || ''} ${status || ''}`,
      });
    }
  }

  // Kích hoạt chuỗi thao tác Bàn tay ảo
  if (sequence.length > 0) {
    await quantaUIDispatcher.dispatchSequence(sequence, { delayBetweenMs: 350 });
    return true;
  }

  return false;
}
