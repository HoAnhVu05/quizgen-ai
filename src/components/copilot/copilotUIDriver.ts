/**
 * Copilot UI Driver - Phân tích ý định & Chuyển đổi thành Bàn tay ảo QuantaUIDispatcher
 */

import { quantaUIDispatcher, QuantaUIAction } from '../../services/quantaUIDispatcher';
import { BloomLevel, ScreenId } from '../../types';

interface DriverExecutionParams {
  userText: string;
  replyContent: string;
  currentScreen: ScreenId;
  structuredActions?: any[];
}

export async function executeVirtualHandActions({
  userText,
  replyContent,
  currentScreen,
  structuredActions = [],
}: DriverExecutionParams): Promise<boolean> {
  const text = (userText || '').trim().toLowerCase();
  const sequence: QuantaUIAction[] = [];

  // 1. Phân tích điều hướng Bước (Step 1 -> 4) hoặc Màn hình
  if (/(bước 1|step 1|tải giáo trình|upload sách|upload tài liệu)/i.test(text)) {
    if (currentScreen !== 'upload') {
      sequence.push({ type: 'NAVIGATE_STEP', payload: { step: 1 }, label: 'Chuyển sang Bước 1 (Tải giáo trình)' });
    }
  } else if (/(bước 2|step 2|sang sinh đề|vào sinh đề|cấu hình ma trận)/i.test(text)) {
    if (currentScreen !== 'generate') {
      sequence.push({ type: 'NAVIGATE_STEP', payload: { step: 2 }, label: 'Chuyển sang Bước 2 (Cấu hình Bloom)' });
    }
  } else if (/(bước 3|step 3|kiểm duyệt|duyệt câu hỏi|workspace duyệt)/i.test(text)) {
    if (currentScreen !== 'review') {
      sequence.push({ type: 'NAVIGATE_STEP', payload: { step: 3 }, label: 'Chuyển sang Bước 3 (Không gian duyệt đề)' });
    }
  } else if (/(bước 4|step 4|ngân hàng đề|kho đề|xuất bản đề)/i.test(text)) {
    if (currentScreen !== 'bank') {
      sequence.push({ type: 'NAVIGATE_STEP', payload: { step: 4 }, label: 'Chuyển sang Bước 4 (Ngân hàng đề)' });
    }
  } else if (/(vào q-group|sang qgroup|nhóm học thuật|mở nhóm)/i.test(text)) {
    if (currentScreen !== 'qgroup') {
      sequence.push({ type: 'NAVIGATE_SCREEN', payload: { screen: 'qgroup' }, label: 'Mở nhóm học thuật Q-Group' });
    }
  } else if (/(vào diễn đàn|sang forum|mở diễn đàn)/i.test(text)) {
    if (currentScreen !== 'forum') {
      sequence.push({ type: 'NAVIGATE_SCREEN', payload: { screen: 'forum' }, label: 'Mở Diễn đàn trao đổi' });
    }
  }

  // 2. Phân tích điều khiển ma trận Bloom
  // Ví dụ: "đặt ma trận 30 40 20 10", "chỉnh bloom 8 8 4 0", "ma trận: 10-10-5-5"
  const bloomMatch = /(?:ma trận|bloom)[\s:]+(\d+)[\s,/-]+(\d+)[\s,/-]+(\d+)[\s,/-]+(\d+)/i.exec(userText);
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

  // 3. Phân tích lệnh kích hoạt Sinh đề
  // Ví dụ: "bắt đầu sinh đề cho anh", "ấn sinh đề", "sinh câu hỏi ngay"
  if (/(bắt đầu sinh đề|ấn sinh đề|bấm sinh đề|kích hoạt sinh đề|sinh đề cho)/i.test(text)) {
    if (currentScreen !== 'generate') {
      sequence.push({ type: 'NAVIGATE_STEP', payload: { step: 2 }, label: 'Mở giao diện Sinh đề AI' });
    }
    sequence.push({
      type: 'TRIGGER_GENERATE',
      payload: {},
      label: 'Kích hoạt nút Bắt đầu sinh đề AI',
    });
  }

  // 4. Phân tích lệnh lọc câu hỏi ở Step 3
  // Ví dụ: "lọc các câu thông hiểu", "lọc bloom vận dụng", "lọc câu chờ duyệt"
  if (/(lọc|chỉ xem|hiển thị các câu)/i.test(text)) {
    let bloomLevel: BloomLevel | undefined;
    if (/nhận biết/i.test(text)) bloomLevel = 'Nhận biết';
    else if (/thông hiểu/i.test(text)) bloomLevel = 'Thông hiểu';
    else if (/vận dụng cao|phân tích/i.test(text)) bloomLevel = 'Phân tích';
    else if (/vận dụng/i.test(text)) bloomLevel = 'Vận dụng';

    let status: any = undefined;
    if (/chờ duyệt|pending/i.test(text)) status = 'pending';
    else if (/đã duyệt|approved/i.test(text)) status = 'approved';
    else if (/từ chối|rejected/i.test(text)) status = 'rejected';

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

  // Nếu có chuỗi hành động hợp lệ, kích hoạt Dispatcher chạy tuần tự
  if (sequence.length > 0) {
    await quantaUIDispatcher.dispatchSequence(sequence, { delayBetweenMs: 350 });
    return true;
  }

  return false;
}
