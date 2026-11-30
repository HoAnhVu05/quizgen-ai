import * as XLSX from 'xlsx';
import { UserProfile } from '../types';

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

  const worksheet = XLSX.utils.json_to_sheet(rows);

  // Căn chỉnh độ rộng cột tự động
  worksheet['!cols'] = [
    { wch: 6 },   // STT
    { wch: 22 },  // ID
    { wch: 26 },  // Tên
    { wch: 30 },  // Email
    { wch: 18 },  // Học vị
    { wch: 45 },  // Trường
    { wch: 28 },  // Khoa
    { wch: 18 },  // Vai trò
    { wch: 14 },  // Gói
    { wch: 16 },  // Hạn gói
    { wch: 18 },  // Trạng thái
    { wch: 22 },  // Ngày tạo
  ];

  const workbook = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(workbook, worksheet, 'Danh_Sach_Nguoi_Dung');

  XLSX.writeFile(workbook, filename);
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
      'Mật Khẩu Khởi Tạo (Để trống dùng Admin@123456)': '',
    },
    {
      'Họ và Tên (*)': 'Trần Thị Bình',
      'Email (*)': 'binh.tran@uth.edu.vn',
      'Học Vị': 'ThS.',
      'Khoa / Bộ Môn': 'Khoa Kinh tế Vận tải',
      'Vai Trò (lecturer/head_of_department)': 'head_of_department',
      'Gói Cước (FREE/PRO_MONTH/PRO_YEAR/ENTERPRISE)': 'PRO_YEAR',
      'Mật Khẩu Khởi Tạo (Để trống dùng Admin@123456)': '',
    },
    {
      'Họ và Tên (*)': 'Lê Hoàng Cường',
      'Email (*)': 'cuong.le@uth.edu.vn',
      'Học Vị': 'PGS.TS.',
      'Khoa / Bộ Môn': 'Khoa Hàng hải',
      'Vai Trò (lecturer/head_of_department)': 'lecturer',
      'Gói Cước (FREE/PRO_MONTH/PRO_YEAR/ENTERPRISE)': 'FREE',
      'Mật Khẩu Khởi Tạo (Để trống dùng Admin@123456)': '',
    },
  ];

  const wsData = XLSX.utils.json_to_sheet(sampleData);
  wsData['!cols'] = [
    { wch: 25 },
    { wch: 30 },
    { wch: 12 },
    { wch: 30 },
    { wch: 38 },
    { wch: 42 },
    { wch: 45 },
  ];

  const instructions = [
    { 'MỤC': 'Họ và Tên (*)', 'QUY ĐỊNH BẮT BUỘC': 'Bắt buộc. Nhập đầy đủ họ tên có dấu của Giảng viên.' },
    { 'MỤC': 'Email (*)', 'QUY ĐỊNH BẮT BUỘC': 'Bắt buộc. Email phải hợp lệ và chưa từng tồn tại trên hệ thống QuizGen AI.' },
    { 'MỤC': 'Học Vị', 'QUY ĐỊNH BẮT BUỘC': 'Tùy chọn. Các giá trị chuẩn: ThS., TS., PGS.TS., GS.TS. (Mặc định: TS.)' },
    { 'MỤC': 'Khoa / Bộ Môn', 'QUY ĐỊNH BẮT BUỘC': 'Tùy chọn. Tên khoa hoặc viện đào tạo trực thuộc UTH.' },
    { 'MỤC': 'Vai Trò', 'QUY ĐỊNH BẮT BUỘC': 'Nhập "lecturer" (Giảng viên) hoặc "head_of_department" (Trưởng bộ môn). Mặc định: lecturer.' },
    { 'MỤC': 'Gói Cước', 'QUY ĐỊNH BẮT BUỘC': 'Nhập: FREE, PRO_MONTH (Gói 1 tháng), PRO_YEAR (Gói 1 năm), hoặc ENTERPRISE. Mặc định: FREE.' },
    { 'MỤC': 'Mật Khẩu Khởi Tạo', 'QUY ĐỊNH BẮT BUỘC': 'Để trống thì hệ thống sẽ tự đặt mật khẩu mặc định là: Admin@123456.' },
  ];

  const wsGuide = XLSX.utils.json_to_sheet(instructions);
  wsGuide['!cols'] = [{ wch: 25 }, { wch: 80 }];

  const workbook = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(workbook, wsData, 'Danh_Sach_Can_Nap');
  XLSX.utils.book_append_sheet(workbook, wsGuide, 'Huong_Dan_Dien');

  XLSX.writeFile(workbook, 'QuizGen_Mau_Import_Giang_Vien.xlsx');
}

/**
 * Đọc và phân tích file Excel do người dùng tải lên
 */
export async function parseUsersFromExcel(file: File): Promise<ParsedUserRow[]> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();

    reader.onload = (e) => {
      try {
        const buffer = e.target?.result;
        if (!buffer) {
          return resolve([]);
        }

        const workbook = XLSX.read(buffer, { type: 'array' });
        const sheetName = workbook.SheetNames[0];
        const worksheet = workbook.Sheets[sheetName];

        if (!worksheet) {
          return resolve([]);
        }

        const rawRows: any[] = XLSX.utils.sheet_to_json(worksheet, { defval: '' });
        const seenEmails = new Set<string>();

        const parsed: ParsedUserRow[] = rawRows.map((row, idx) => {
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
            row['Mật Khẩu Khởi Tạo (Để trống dùng Admin@123456)'] ||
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

        resolve(parsed);
      } catch (err: any) {
        reject(new Error(err?.message || 'Không thể đọc file Excel. Vui lòng kiểm tra định dạng file.'));
      }
    };

    reader.onerror = () => {
      reject(new Error('Lỗi khi đọc file.'));
    };

    reader.readAsArrayBuffer(file);
  });
}
