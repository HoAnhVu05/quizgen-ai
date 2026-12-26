import writeXlsxFile, { type SheetData } from 'write-excel-file/browser';
import { readSheet } from 'read-excel-file/browser';
import { UserProfile } from '../types';
import { buildSheetDataFromRecords } from './paymentExcelHelper';

export interface ParsedUserRow {
  email: string;
  fullName: string;
  academicTitle: string;
  university: string;
  department: string;
  role: 'lecturer' | 'head_of_department' | 'admin';
  planTier: string;
  password?: string;
  isValid: boolean;
  error?: string;
}

/**
 * Xuất danh sách người dùng ra file Excel chuẩn (.xlsx)
 */
export function exportUsersToExcel(users: UserProfile[], filename: string = 'QuizGen_Danh_Sach_Nguoi_Dung.xlsx') {
  const roleMap: Record<string, string> = {
    admin: 'Quản trị viên',
    head_of_department: 'Trưởng bộ môn',
    lecturer: 'Giảng viên',
  };

  const statusMap: Record<string, string> = {
    active: 'Đang hoạt động',
    locked: 'Bị khóa',
  };

  const rows = users.map((u, idx) => ({
    STT: idx + 1,
    'Mã Định Danh': u.id,
    'Họ và Tên': u.fullName || '—',
    'Email': u.email,
    'Học Hàm / Học Vị': u.academicTitle || 'TS.',
    'Trường': u.university || 'Trường Đại học Giao thông Vận tải TP.HCM (UTH)',
    'Khoa / Bộ Môn': u.department || 'Khoa Công nghệ Thông tin',
    'Vai Trò': roleMap[u.role] || u.role,
    'Gói Cước': (u.planTier || 'FREE').toUpperCase(),
    'Hạn Gói Cước': u.planExpiresAt ? u.planExpiresAt.slice(0, 10) : 'Vĩnh viễn',
    'Trạng Thái': statusMap[u.status || 'active'] || (u.isActive || (u as any).is_active ? 'Đang hoạt động' : 'Bị khóa'),
    'Ngày Tạo': (u.createdAt || (u as any).created_at) ? (u.createdAt || (u as any).created_at).slice(0, 19).replace('T', ' ') : '—',
  }));

  const columns = [
    { width: 6 },
    { width: 22 },
    { width: 26 },
    { width: 30 },
    { width: 18 },
    { width: 45 },
    { width: 28 },
    { width: 18 },
    { width: 14 },
    { width: 16 },
    { width: 18 },
    { width: 22 },
  ];

  const fallbackEmpty: SheetData = [
    [
      'STT',
      'Mã Định Danh',
      'Họ và Tên',
      'Email',
      'Học Hàm / Học Vị',
      'Trường',
      'Khoa / Bộ Môn',
      'Vai Trò',
      'Gói Cước',
      'Hạn Gói Cước',
      'Trạng Thái',
      'Ngày Tạo',
    ].map((h) => ({ value: h, fontWeight: 'bold' as const })),
  ];

  void writeXlsxFile(rows.length ? buildSheetDataFromRecords(rows) : fallbackEmpty, {
    sheet: 'Danh_Sach_Nguoi_Dung',
    columns,
  }).toFile(filename);
}

/**
 * Tải file Excel mẫu để nạp danh sách giảng viên hàng loạt
 */
export function downloadUserImportTemplate() {
  const sampleData = [
    {
      'Họ và Tên (*)': 'Nguyễn Văn An',
      'Email (*)': 'an.nguyen@uth.edu.vn',
      'Học Vị': 'TS.',
      'Khoa / Bộ Môn': 'Khoa Công nghệ Thông tin',
      'Vai Trò (lecturer/head_of_department)': 'lecturer',
      'Gói Cước (FREE/PRO_MONTH/PRO_YEAR/ENTERPRISE)': 'PRO_MONTH',
      'Mật Khẩu Khởi Tạo (Bắt buộc >= 8 ký tự)': '',
    },
    {
      'Họ và Tên (*)': 'Trần Thị Bình',
      'Email (*)': 'binh.tran@uth.edu.vn',
      'Học Vị': 'ThS.',
      'Khoa / Bộ Môn': 'Khoa Kinh tế Vận tải',
      'Vai Trò (lecturer/head_of_department)': 'head_of_department',
      'Gói Cước (FREE/PRO_MONTH/PRO_YEAR/ENTERPRISE)': 'PRO_YEAR',
      'Mật Khẩu Khởi Tạo (Bắt buộc >= 8 ký tự)': '',
    },
    {
      'Họ và Tên (*)': 'Lê Hoàng Cường',
      'Email (*)': 'cuong.le@uth.edu.vn',
      'Học Vị': 'PGS.TS.',
      'Khoa / Bộ Môn': 'Khoa Hàng hải',
      'Vai Trò (lecturer/head_of_department)': 'lecturer',
      'Gói Cước (FREE/PRO_MONTH/PRO_YEAR/ENTERPRISE)': 'FREE',
      'Mật Khẩu Khởi Tạo (Bắt buộc >= 8 ký tự)': '',
    },
  ];

  const instructions = [
    { 'MỤC': 'Họ và Tên (*)', 'QUY ĐỊNH BẮT BUỘC': 'Bắt buộc. Nhập đầy đủ họ tên có dấu của Giảng viên.' },
    { 'MỤC': 'Email (*)', 'QUY ĐỊNH BẮT BUỘC': 'Bắt buộc. Email phải hợp lệ và chưa từng tồn tại trên hệ thống QuizGen AI.' },
    { 'MỤC': 'Học Vị', 'QUY ĐỊNH BẮT BUỘC': 'Tùy chọn. Các giá trị chuẩn: ThS., TS., PGS.TS., GS.TS. (Mặc định: TS.)' },
    { 'MỤC': 'Khoa / Bộ Môn', 'QUY ĐỊNH BẮT BUỘC': 'Tùy chọn. Tên khoa hoặc viện đào tạo trực thuộc UTH.' },
    { 'MỤC': 'Vai Trò', 'QUY ĐỊNH BẮT BUỘC': 'Nhập "lecturer" (Giảng viên) hoặc "head_of_department" (Trưởng bộ môn). Mặc định: lecturer.' },
    { 'MỤC': 'Gói Cước', 'QUY ĐỊNH BẮT BUỘC': 'Nhập: FREE, PRO_MONTH (Gói 1 tháng), PRO_YEAR (Gói 1 năm), hoặc ENTERPRISE. Mặc định: FREE.' },
    { 'MỤC': 'Mật Khẩu Khởi Tạo', 'QUY ĐỊNH BẮT BUỘC': 'Bắt buộc nhập mật khẩu khởi tạo tối thiểu 8 ký tự (không còn mật khẩu mặc định yếu).' },
  ];

  void writeXlsxFile([
    {
      sheet: 'Danh_Sach_Can_Nap',
      data: buildSheetDataFromRecords(sampleData),
      columns: [
        { width: 25 },
        { width: 30 },
        { width: 12 },
        { width: 30 },
        { width: 38 },
        { width: 42 },
        { width: 45 },
      ],
    },
    {
      sheet: 'Huong_Dan_Dien',
      data: buildSheetDataFromRecords(instructions),
      columns: [{ width: 25 }, { width: 80 }],
    },
  ]).toFile('QuizGen_Mau_Import_Giang_Vien.xlsx');
}

/**
 * Đọc và phân tích file Excel (.xlsx) do người dùng tải lên
 */
export async function parseUsersFromExcel(file: File): Promise<ParsedUserRow[]> {
  try {
    if (file.name.toLowerCase().endsWith('.xls')) {
      throw new Error('Định dạng .xls cũ không còn được hỗ trợ vì lý do bảo mật. Vui lòng lưu file sang .xlsx trước khi tải lên.');
    }
    const sheetRows = await readSheet(file);
    if (!sheetRows || sheetRows.length < 2) {
      return [];
    }

    const headers = sheetRows[0].map((cell) => String(cell ?? '').trim());
    const rawRows: Record<string, string>[] = sheetRows.slice(1).map((cells) => {
      const obj: Record<string, string> = {};
      headers.forEach((h, i) => {
        if (h) obj[h] = String(cells[i] ?? '').trim();
      });
      return obj;
    });
    const seenEmails = new Set<string>();

    const parsed: ParsedUserRow[] = rawRows.map((row) => {
          // Chuẩn hóa tên cột
          const fullName = (
            row['Họ và Tên (*)'] ||
            row['Họ và Tên'] ||
            row['Họ và tên'] ||
            row['full_name'] ||
            row['fullName'] ||
            row['Tên'] ||
            ''
          ).toString().trim();

          const email = (
            row['Email (*)'] ||
            row['Email'] ||
            row['email'] ||
            ''
          ).toString().trim().toLowerCase();

          const academicTitle = (
            row['Học Vị'] ||
            row['Học vị'] ||
            row['academic_title'] ||
            row['academicTitle'] ||
            'TS.'
          ).toString().trim();

          const department = (
            row['Khoa / Bộ Môn'] ||
            row['Khoa'] ||
            row['Bộ môn'] ||
            row['department'] ||
            'Khoa Công nghệ Thông tin'
          ).toString().trim();

          const rawRole = (
            row['Vai Trò (lecturer/head_of_department)'] ||
            row['Vai Trò'] ||
            row['role'] ||
            'lecturer'
          ).toString().trim().toLowerCase();

          const role: 'lecturer' | 'head_of_department' | 'admin' =
            rawRole === 'head_of_department' || rawRole === 'trưởng bộ môn' || rawRole === 'hod'
              ? 'head_of_department'
              : rawRole === 'admin'
              ? 'admin'
              : 'lecturer';

          const rawTier = (
            row['Gói Cước (FREE/PRO_MONTH/PRO_YEAR/ENTERPRISE)'] ||
            row['Gói Cước'] ||
            row['Gói cước'] ||
            row['plan_tier'] ||
            row['planTier'] ||
            'FREE'
          ).toString().trim().toUpperCase();

          const planTier = ['PRO_MONTH', 'PRO_YEAR', 'ENTERPRISE', 'PRO'].includes(rawTier)
            ? rawTier === 'PRO' ? 'PRO_MONTH' : rawTier
            : 'FREE';

          const password = (
            row['Mật Khẩu Khởi Tạo (Bắt buộc >= 8 ký tự)'] ||
            row['Mật Khẩu Khởi Tạo'] ||
            row['Mật khẩu'] ||
            row['password'] ||
            ''
          ).toString().trim();

          let isValid = true;
          let error = '';

          if (!email) {
            isValid = false;
            error = 'Thiếu email';
          } else if (!email.includes('@') || !email.includes('.')) {
            isValid = false;
            error = 'Email không đúng định dạng';
          } else if (seenEmails.has(email)) {
            isValid = false;
            error = 'Email bị trùng trong danh sách tải lên';
          }

          if (!fullName) {
            isValid = false;
            error = error ? `${error}, thiếu họ tên` : 'Thiếu họ và tên';
          }

          if (isValid) {
            seenEmails.add(email);
          }

          return {
            email,
            fullName,
            academicTitle,
            university: 'Trường Đại học Giao thông Vận tải TP.HCM (UTH)',
            department,
            role,
            planTier,
            password: password || undefined,
            isValid,
            error: error || undefined,
          };
        });

    return parsed;
  } catch (err: any) {
    throw new Error(err?.message || 'Không thể đọc file Excel. Vui lòng kiểm tra định dạng .xlsx.');
  }
}
