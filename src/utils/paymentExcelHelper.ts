import * as XLSX from 'xlsx';
import { OrderItem } from '../components/admin/adminTypes';
import { formatVietnameseDateTime } from './dateUtils';

export const exportPaymentsToExcel = (orders: OrderItem[]) => {
  const rows = orders.map((ord, idx) => ({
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

  const worksheet = XLSX.utils.json_to_sheet(rows);

  // Set column widths
  worksheet['!cols'] = [
    { wch: 6 },  // STT
    { wch: 18 }, // Mã đơn
    { wch: 22 }, // Khách hàng
    { wch: 28 }, // Email
    { wch: 24 }, // Gói cước
    { wch: 15 }, // Số tiền
    { wch: 14 }, // Phương thức
    { wch: 18 }, // Trạng thái
    { wch: 24 }, // Bank Ref
    { wch: 28 }, // Lý do hủy
    { wch: 20 }, // Ngày tạo
    { wch: 20 }, // Ngày thanh toán
  ];

  const workbook = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(workbook, worksheet, 'Lịch Sử Giao Dịch');

  const now = new Date();
  const dateStr = `${now.getFullYear()}${(now.getMonth() + 1).toString().padStart(2, '0')}${now.getDate().toString().padStart(2, '0')}`;
  XLSX.writeFile(workbook, `QuizGen_Lich_Su_Giao_Dich_${dateStr}.xlsx`);
};
