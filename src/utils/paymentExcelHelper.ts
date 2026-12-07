import writeXlsxFile, { type SheetData } from 'write-excel-file/browser';
import { OrderItem } from '../components/admin/adminTypes';
import { formatVietnameseDateTime } from './dateUtils';

export function buildSheetDataFromRecords(records: Array<Record<string, string | number>>): SheetData {
  if (!records.length) return [];
  const headers = Object.keys(records[0]);
  const headerRow = headers.map((h) => ({ value: h, fontWeight: 'bold' as const }));
  const bodyRows = records.map((rec) =>
    headers.map((h) => {
      const val = rec[h];
      return typeof val === 'number'
        ? { value: val, type: Number }
        : { value: val ?? '', type: String };
    })
  );
  return [headerRow, ...bodyRows];
}

export const exportPaymentsToExcel = (orders: OrderItem[]) => {
  const rows: Array<Record<string, string | number>> = orders.map((ord, idx) => ({
    'STT': idx + 1,
    'Mã Đơn Hàng': ord.order_code,
    'Khách Hàng': ord.user_name || '—',
    'Email': ord.user_email || '—',
    'Gói Cước': ord.plan_name || ord.plan_code,
    'Số Tiền (VNĐ)': ord.amount_vnd,
    'Phương Thức': ord.payment_method || 'VietQR',
    'Trạng Thái':
      ord.status === 'COMPLETED'
        ? 'Đã thanh toán'
        : ord.status === 'PENDING'
        ? 'Chờ thanh toán'
        : ord.status === 'CANCELLED'
        ? 'Đã hủy / Từ chối'
        : 'Hết hạn',
    'Mã Tham Chiếu / Bank Ref': ord.bank_reference || '—',
    'Lý Do Hủy (nếu có)': ord.cancel_reason || '—',
    'Ngày Tạo': formatVietnameseDateTime(ord.created_at),
    'Ngày Thanh Toán': ord.paid_at ? formatVietnameseDateTime(ord.paid_at) : '—',
  }));

  const fallbackEmpty: SheetData = [
    [
      'STT',
      'Mã Đơn Hàng',
      'Khách Hàng',
      'Email',
      'Gói Cước',
      'Số Tiền (VNĐ)',
      'Phương Thức',
      'Trạng Thái',
      'Mã Tham Chiếu / Bank Ref',
      'Lý Do Hủy (nếu có)',
      'Ngày Tạo',
      'Ngày Thanh Toán',
    ].map((h) => ({ value: h, fontWeight: 'bold' as const })),
  ];

  const columns = [
    { width: 6 },
    { width: 18 },
    { width: 22 },
    { width: 28 },
    { width: 24 },
    { width: 15 },
    { width: 14 },
    { width: 18 },
    { width: 24 },
    { width: 28 },
    { width: 20 },
    { width: 20 },
  ];

  const now = new Date();
  const dateStr = `${now.getFullYear()}${(now.getMonth() + 1).toString().padStart(2, '0')}${now.getDate().toString().padStart(2, '0')}`;
  void writeXlsxFile(rows.length ? buildSheetDataFromRecords(rows) : fallbackEmpty, {
    sheet: 'Lịch Sử Giao Dịch',
    columns,
  }).toFile(`QuizGen_Lich_Su_Giao_Dich_${dateStr}.xlsx`);
};
