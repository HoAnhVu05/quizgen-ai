import React from 'react';
import { ArrowRight, CheckSquare, Clock, Database, FileWarning, Sparkles, UploadCloud } from 'lucide-react';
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

export const DashboardActivityPanel: React.FC<DashboardActivityPanelProps> = ({
  role,
  pendingReviewCount,
  approvedCount,
  savedExamsCount,
  pendingDocs,
  recentActivity,
  onNavigate,
}) => {
  const resumeItems: Array<{
    screen: ScreenId;
    title: string;
    desc: string;
    badge: string;
    icon: React.ComponentType<{ className?: string }>;
    tone: string;
  }> = [
    {
      screen: 'review',
      title: 'Câu hỏi chờ đối soát',
      desc:
        pendingReviewCount > 0
          ? `Có ${pendingReviewCount} câu ở Bước 3 cần rà soát minh chứng trước khi xuất bản.`
          : 'Không có câu hỏi tồn đọng ở Bước 3.',
      badge: pendingReviewCount > 0 ? `${pendingReviewCount} câu` : 'Trống',
      icon: CheckSquare,
      tone: pendingReviewCount > 0 ? 'bg-amber-50 text-amber-700 border-amber-200' : 'bg-slate-50 text-slate-500 border-slate-200',
    },
    {
      screen: 'upload',
      title: 'Giáo trình chờ xác nhận',
      desc:
        pendingDocs.length > 0
          ? `${pendingDocs.length} tài liệu đang chờ xác nhận OCR hoặc ghép đời sách.`
          : 'Tất cả giáo trình đã xử lý xong hoặc chưa có tệp chờ.',
      badge: pendingDocs.length > 0 ? `${pendingDocs.length} tệp` : 'Ổn định',
      icon: pendingDocs.length > 0 ? FileWarning : UploadCloud,
      tone: pendingDocs.length > 0 ? 'bg-amber-50 text-amber-700 border-amber-200' : 'bg-teal-50 text-[#008689] border-teal-200',
    },
    {
      screen: 'bank',
      title: 'Đề thi vừa lưu (Bước 4)',
      desc:
        savedExamsCount > 0 || approvedCount > 0
          ? `${savedExamsCount || 1} đề sẵn sàng trộn mã, xuất Word/PDF/OMR hoặc giao lớp.`
          : 'Chưa có đề thi nào được lưu vào Kho.',
      badge: savedExamsCount > 0 || approvedCount > 0 ? `${savedExamsCount || 1} đề` : 'Trống',
      icon: Database,
      tone: 'bg-teal-50 text-[#008689] border-teal-200',
    },
    {
      screen: 'generate',
      title: 'Tiếp tục sinh đề AI',
      desc: 'Cấu hình chương, ma trận Bloom và định hướng sư phạm tại Bước 2.',
      badge: 'Bước 2',
      icon: Sparkles,
      tone: 'bg-slate-50 text-slate-700 border-slate-200',
    },
  ];

  return (
    <div className="lg:col-span-5 bg-white rounded-2xl border border-slate-200 p-4 sm:p-5 shadow-sm flex flex-col justify-between">
      <div>
        <div className="flex items-center gap-2.5 mb-4">
          <div className="w-8 h-8 rounded-xl bg-teal-50 text-[#008689] flex items-center justify-center shrink-0">
            <Clock className="w-4 h-4" />
          </div>
          <div>
            <h3 className="text-sm sm:text-base font-bold text-slate-900">
              {role === 'lecturer'
                ? 'Cần xử lý ngay & Tiếp tục phiên'
                : role === 'head_of_department'
                ? 'Tác vụ thẩm định bộ môn'
                : 'Tác vụ khảo thí nhanh'}
            </h3>
            <p className="text-xs text-slate-500">
              {role === 'lecturer'
                ? 'Nhảy thẳng tới công việc còn dở mà không cần tìm lại trong menu'
                : 'Lối tắt tới không gian duyệt và ngân hàng câu hỏi'}
            </p>
          </div>
        </div>

        {role === 'lecturer' ? (
          <div className="space-y-2.5">
            {resumeItems.map((item) => {
              const Icon = item.icon;
              return (
                <button
                  key={item.screen}
                  type="button"
                  data-testid={`dashboard-workflow-step-btn-${item.screen}`}
                  onClick={() => onNavigate(item.screen)}
                  className="w-full group text-left p-3 rounded-xl border border-slate-200 hover:border-[#008689]/50 hover:bg-teal-50/30 transition-all flex items-center justify-between gap-3 cursor-pointer"
                >
                  <div className="flex items-start gap-3 min-w-0">
                    <div className={`w-8 h-8 rounded-lg border flex items-center justify-center shrink-0 ${item.tone}`}>
                      <Icon className="w-4 h-4" />
                    </div>
                    <div className="min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="text-xs font-bold text-slate-900 group-hover:text-[#008689] transition-colors">
                          {item.title}
                        </span>
                        <span className="px-2 py-0.5 rounded-full text-xs font-medium bg-slate-100 text-slate-600">
                          {item.badge}
                        </span>
                      </div>
                      <p className="text-xs text-slate-500 mt-0.5 line-clamp-2">{item.desc}</p>
                    </div>
                  </div>
                  <ArrowRight className="w-4 h-4 text-slate-400 group-hover:text-[#008689] group-hover:translate-x-0.5 transition-all shrink-0" />
                </button>
              );
            })}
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
                <p className="text-xs text-slate-500 mt-1">
                  {pendingReviewCount} câu hỏi đang chờ đối soát học thuật.
                </p>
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
        <h4 className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-2.5">
          Hoạt động gần đây
        </h4>
        {recentActivity.length === 0 ? (
          <p className="py-3 text-center text-xs text-slate-500">Chưa có hoạt động nào được ghi nhận.</p>
        ) : (
          <div className="space-y-2">
            {recentActivity.slice(0, 3).map((item) => (
              <div
                key={item.id}
                className="flex items-center justify-between gap-2 text-xs py-1.5 border-b border-slate-100 last:border-0"
              >
                <div className="truncate">
                  <span className="font-semibold text-slate-800">{item.action}: </span>
                  <span className="text-slate-600">{item.subject}</span>
                </div>
                <span className="text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded font-medium shrink-0">
                  {item.status}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
