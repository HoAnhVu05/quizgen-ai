import React from 'react';
import { ArrowRight, Calendar } from 'lucide-react';
import { ScreenId, UserRole } from '../../types';
import { DashboardActivityItem, PendingDocAlert } from './useDashboardStats';

interface DashboardActivityPanelProps {
  role: UserRole;
  pendingReviewCount: number;
  approvedCount: number;
  savedExamsCount: number;
  pendingDocs: PendingDocAlert[];
  recentActivity: DashboardActivityItem[];
  onNavigate: (screen: ScreenId) => void;
}

const WORKFLOW_STEPS: Array<{
  step: number;
  screen: ScreenId;
  title: string;
  desc: string;
  circle: string;
  badge: string;
  borderHover: string;
}> = [
  {
    step: 1, screen: 'upload', title: 'Nạp Giáo trình',
    desc: 'Tải lên PDF/DOCX hoặc chọn sách chuẩn từ Thư viện dùng chung.',
    circle: 'bg-teal-600 text-white', badge: 'bg-teal-50 text-teal-700', borderHover: 'hover:border-teal-300',
  },
  {
    step: 2, screen: 'generate', title: 'Cấu hình & Sinh đề AI',
    desc: 'Chọn chương mục, tỷ lệ Bloom hoặc Blueprint đa phần và định hướng sư phạm.',
    circle: 'bg-blue-600 text-white', badge: 'bg-blue-50 text-blue-700', borderHover: 'hover:border-blue-300',
  },
  {
    step: 3, screen: 'review', title: 'Đối soát & Duyệt câu',
    desc: 'Kiểm tra minh chứng trang sách, chỉnh công thức LaTeX và chốt câu hỏi.',
    circle: 'bg-amber-500 text-white', badge: 'bg-amber-50 text-amber-800', borderHover: 'hover:border-amber-300',
  },
  {
    step: 4, screen: 'bank', title: 'Ngân hàng & Xuất bản',
    desc: 'Trộn nhiều mã đề, xuất Word/PDF/OMR hoặc giao lớp học tập.',
    circle: 'bg-purple-600 text-white', badge: 'bg-purple-50 text-purple-700', borderHover: 'hover:border-purple-300',
  },
];

export const DashboardActivityPanel: React.FC<DashboardActivityPanelProps> = ({
  role,
  pendingReviewCount,
  approvedCount,
  recentActivity,
  onNavigate,
}) => {
  return (
    <div className="lg:col-span-5 bg-white rounded-2xl border border-slate-200 p-4 sm:p-5 shadow-sm flex flex-col justify-between">
      <div>
        <div className="flex items-center gap-2.5 mb-4">
          <div className="w-8 h-8 rounded-xl bg-[#cbf0ee] text-[#008689] flex items-center justify-center shrink-0">
            <Calendar className="w-4 h-4" />
          </div>
          <div>
            <h3 className="text-sm sm:text-base font-extrabold text-slate-900">
              {role === 'lecturer'
                ? 'Quy trình Biên soạn Đề thi (4 bước)'
                : role === 'head_of_department'
                ? 'Tác vụ thẩm định bộ môn'
                : 'Tác vụ khảo thí nhanh'}
            </h3>
            <p className="text-[11px] text-slate-500">
              {role === 'lecturer'
                ? 'Đi nhanh từng bước từ nạp tài liệu tới xuất đề thi chuẩn A4'
                : 'Lối tắt tới không gian duyệt và ngân hàng câu hỏi'}
            </p>
          </div>
        </div>

        {role === 'lecturer' ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
            {WORKFLOW_STEPS.map((item) => (
              <button
                key={item.screen}
                type="button"
                data-testid={`dashboard-workflow-step-btn-${item.screen}`}
                onClick={() => onNavigate(item.screen)}
                className={`group text-left p-3.5 rounded-2xl border border-slate-200 ${item.borderHover} hover:shadow-sm bg-white transition-all flex flex-col justify-between space-y-2 cursor-pointer`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className={`w-7 h-7 rounded-full flex items-center justify-center text-xs font-extrabold ${item.circle}`}>
                    {item.step}
                  </span>
                  <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${item.badge}`}>
                    Bước {item.step}
                  </span>
                </div>
                <div>
                  <div className="text-xs font-bold text-slate-900 group-hover:text-[#008689] transition-colors">
                    {item.title}
                  </div>
                  <p className="text-[10px] text-slate-500 mt-1 line-clamp-2 leading-relaxed">{item.desc}</p>
                </div>
              </button>
            ))}
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <button
              type="button"
              data-testid="dashboard-review-shortcut-btn"
              onClick={() => onNavigate('review')}
              className="group text-left p-4 rounded-xl border border-slate-200 hover:border-[#008689] hover:bg-slate-50 transition-all flex flex-col justify-between cursor-pointer"
            >
              <div>
                <h4 className="text-sm font-bold text-slate-900 group-hover:text-[#008689]">Không gian duyệt đề</h4>
                <p className="text-xs text-slate-500 mt-1">{pendingReviewCount} câu hỏi đang chờ đối soát học thuật.</p>
              </div>
              <span className="mt-3 inline-flex items-center gap-1 text-xs font-semibold text-[#008689]">
                Mở ngay <ArrowRight className="w-3.5 h-3.5" />
              </span>
            </button>
            <button
              type="button"
              data-testid="dashboard-bank-shortcut-btn"
              onClick={() => onNavigate('bank')}
              className="group text-left p-4 rounded-xl border border-slate-200 hover:border-[#008689] hover:bg-slate-50 transition-all flex flex-col justify-between cursor-pointer"
            >
              <div>
                <h4 className="text-sm font-bold text-slate-900 group-hover:text-[#008689]">Ngân hàng đề thi</h4>
                <p className="text-xs text-slate-500 mt-1">{approvedCount} câu hỏi đã duyệt &amp; sẵn sàng xuất bản.</p>
              </div>
              <span className="mt-3 inline-flex items-center gap-1 text-xs font-semibold text-[#008689]">
                Mở Kho đề <ArrowRight className="w-3.5 h-3.5" />
              </span>
            </button>
          </div>
        )}
      </div>

      <div className="mt-5 pt-4 border-t border-slate-100">
        <h4 className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider mb-2.5">
          Hoạt động gần đây
        </h4>
        {recentActivity.length === 0 ? (
          <p className="py-3 text-center text-[11px] text-slate-500">Chưa có hoạt động nào được ghi nhận.</p>
        ) : (
          <div className="space-y-2">
            {recentActivity.slice(0, 3).map((item) => (
              <div key={item.id} className="flex items-center justify-between gap-2 text-[11px] py-1.5 border-b border-slate-100 last:border-0">
                <div className="truncate min-w-0">
                  <span className="font-semibold text-slate-800">{item.action}: </span>
                  <span className="text-slate-600">{item.subject}</span>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <span className="text-[10px] text-slate-400 font-mono">{item.time}</span>
                  <span className="text-[10px] text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded font-medium">{item.status}</span>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
