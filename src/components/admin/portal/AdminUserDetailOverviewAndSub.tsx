import React from 'react';
import { Lock, Crown } from 'lucide-react';
import { formatVietnameseDateTime } from '../../../utils/dateUtils';
import { LecturerProofReviewCard } from '../LecturerProofReviewCard';

export const AdminUserDetailOverviewAndSub: React.FC<{ details: any; tab: 'overview' | 'subscriptions' }> = ({
  details,
  tab,
}) => {
  if (tab === 'overview') {
    return (
      <div className="space-y-4">
        <div className="bg-slate-50 border border-slate-200 rounded-xl p-4 space-y-3">
          <h4 className="font-bold text-slate-900 uppercase tracking-wide text-[11px]">
            Thông Tin Hồ Sơ Học Thuật (PostgreSQL)
          </h4>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
            <div><span className="text-slate-400 block text-[11px]">Họ và tên:</span><span className="font-bold text-slate-800 break-words">{details.user.fullName}</span></div>
            <div><span className="text-slate-400 block text-[11px]">Email đăng nhập:</span><span className="font-mono text-slate-800 break-all">{details.user.email}</span></div>
            <div><span className="text-slate-400 block text-[11px]">Học hàm / Học vị:</span><span className="font-semibold text-slate-800">{details.user.academicTitle}</span></div>
            <div><span className="text-slate-400 block text-[11px]">Khoa / Đơn vị:</span><span className="font-semibold text-slate-800">{details.user.department}</span></div>
            <div><span className="text-slate-400 block text-[11px]">Cơ sở đào tạo:</span><span className="font-semibold text-slate-800">{details.user.university}</span></div>
            <div><span className="text-slate-400 block text-[11px]">Vai trò hệ thống:</span><span className="font-bold text-[#008689]">{details.user.roleLabel}</span></div>
            <div><span className="text-slate-400 block text-[11px]">Ngày khởi tạo tài khoản:</span><span className="font-mono text-slate-600">{details.user.createdAt}</span></div>
            <div><span className="text-slate-400 block text-[11px]">Cập nhật lần cuối:</span><span className="font-mono text-slate-600">{details.user.updatedAt}</span></div>
          </div>

          {details.user.status === 'locked' && (
            <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-[#da1c2d] space-y-1 mt-2">
              <div className="font-bold flex items-center gap-1.5"><Lock className="w-3.5 h-3.5" /><span>Chi tiết lệnh khóa tài khoản:</span></div>
              <p className="text-[11px]"><strong>Hình thức:</strong> {details.user.lockType === 'temporary' ? 'Tạm khóa có thời hạn' : 'Khóa vĩnh viễn'}</p>
              <p className="text-[11px]"><strong>Lý do:</strong> {details.user.lockReason || 'Không có lý do'}</p>
              {details.user.lockedUntil && <p className="text-[11px] font-mono"><strong>Hẹn giờ tự động mở:</strong> {formatVietnameseDateTime(details.user.lockedUntil)}</p>}
              {details.user.lockedAt && <p className="text-[11px] font-mono"><strong>Thời điểm khóa:</strong> {formatVietnameseDateTime(details.user.lockedAt)}</p>}
            </div>
          )}
        </div>

        {(details.user.proofFileUrl || details.user.proofNote || details.user.verificationStatus || details.user.status === 'pending_approval' || details.user.status === 'rejected') && (
          <div className="bg-slate-50 border border-slate-200 rounded-xl p-4 space-y-3">
            <h4 className="font-bold text-slate-900 uppercase tracking-wide text-[11px]">Minh Chứng Giảng Viên &amp; Thẩm Định Quanta AI</h4>
            <LecturerProofReviewCard proof={details.user} />
          </div>
        )}

        <div className="bg-slate-50 border border-slate-200 rounded-xl p-4 space-y-3">
          <h4 className="font-bold text-slate-900 uppercase tracking-wide text-[11px]">Phân Bổ Câu Hỏi Theo Mức Độ Tư Duy Bloom (PostgreSQL)</h4>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 pt-1">
            <div className="p-2.5 rounded-lg bg-white border border-slate-200 text-center"><span className="text-[11px] text-sky-700 font-bold block">Nhận biết (L1)</span><span className="text-lg font-black text-sky-600">{details.stats.bloomBreakdown['Nhận biết'] || 0}</span></div>
            <div className="p-2.5 rounded-lg bg-white border border-slate-200 text-center"><span className="text-[11px] text-emerald-700 font-bold block">Thông hiểu (L2)</span><span className="text-lg font-black text-emerald-600">{details.stats.bloomBreakdown['Thông hiểu'] || 0}</span></div>
            <div className="p-2.5 rounded-lg bg-white border border-slate-200 text-center"><span className="text-[11px] text-amber-700 font-bold block">Vận dụng (L3)</span><span className="text-lg font-black text-amber-600">{details.stats.bloomBreakdown['Vận dụng'] || 0}</span></div>
            <div className="p-2.5 rounded-lg bg-white border border-slate-200 text-center"><span className="text-[11px] text-rose-700 font-bold block">Phân tích (L4)</span><span className="text-lg font-black text-[#da1c2d]">{details.stats.bloomBreakdown['Phân tích'] || 0}</span></div>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="p-4 rounded-xl bg-gradient-to-br from-amber-500/10 via-amber-500/5 to-white border border-amber-200/80 shadow-sm flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-amber-500 text-white flex items-center justify-center font-bold shadow-sm">
            <Crown className="w-5 h-5 text-amber-100" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h4 className="font-bold text-slate-900 text-sm">{details.subscription?.plan_name || 'Gói Trải Nghiệm Miễn Phí (FREE)'}</h4>
              <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 border border-emerald-300">
                {details.subscription?.status === 'active' ? 'Đang kích hoạt' : 'Gói mặc định'}
              </span>
            </div>
            <p className="text-[11px] text-slate-500 mt-0.5">
              {details.subscription?.starts_at
                ? `Kích hoạt từ: ${details.subscription.starts_at.slice(0, 10)} • Hết hạn: ${details.subscription.expires_at ? details.subscription.expires_at.slice(0, 10) : 'Vĩnh viễn'}`
                : 'Tài khoản chưa nâng cấp gói trả phí'}
            </p>
          </div>
        </div>
        {details.subscription?.price_vnd !== undefined && (
          <div className="text-right">
            <span className="text-xs text-slate-400 block">Đơn giá</span>
            <span className="text-sm font-black text-amber-700">{details.subscription.price_vnd.toLocaleString('vi-VN')} VNĐ</span>
          </div>
        )}
      </div>

      <div className="space-y-2">
        <h4 className="font-bold text-slate-900 uppercase tracking-wide text-[11px] flex items-center justify-between">
          <span>Lịch Sử Đơn Hàng &amp; Giao Dịch ({details.payments?.length || 0})</span>
          <span className="text-[10px] text-slate-400 font-normal font-mono">PostgreSQL</span>
        </h4>
        {!details.payments || details.payments.length === 0 ? (
          <div className="py-10 text-center text-slate-400 bg-slate-50 rounded-xl border border-dashed border-slate-200">
            Người dùng này chưa phát sinh giao dịch đơn hàng nào trên hệ thống.
          </div>
        ) : (
          <div className="border border-slate-200 rounded-xl overflow-x-auto bg-white">
            <table className="w-full min-w-[640px] text-left text-xs">
              <thead className="bg-slate-50 text-slate-500 font-bold border-b border-slate-200">
                <tr>
                  <th className="py-2.5 px-3">Mã Đơn</th>
                  <th className="py-2.5 px-3">Gói Cước</th>
                  <th className="py-2.5 px-3">Số Tiền</th>
                  <th className="py-2.5 px-3">Phương Thức</th>
                  <th className="py-2.5 px-3">Ngày Tạo</th>
                  <th className="py-2.5 px-3">Trạng Thái</th>
                  <th className="py-2.5 px-3">Mã Tham Chiếu</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {details.payments.map((ord: any) => (
                  <tr key={ord.id} className="hover:bg-slate-50">
                    <td className="py-2.5 px-3 font-mono font-bold text-slate-800">#{ord.order_code}</td>
                    <td className="py-2.5 px-3 font-semibold text-slate-900">{ord.plan_name}</td>
                    <td className="py-2.5 px-3 font-mono font-bold text-amber-600">{ord.amount_vnd.toLocaleString('vi-VN')}đ</td>
                    <td className="py-2.5 px-3 text-slate-600">{ord.payment_method || 'VietQR'}</td>
                    <td className="py-2.5 px-3 font-mono text-[11px] text-slate-500">{ord.created_at}</td>
                    <td className="py-2.5 px-3">
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                        ord.status === 'COMPLETED' ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                          : ord.status === 'PENDING' ? 'bg-amber-50 text-amber-700 border border-amber-200'
                          : 'bg-slate-100 text-slate-600'
                      }`}>
                        {ord.status === 'COMPLETED' ? 'Thành công' : ord.status === 'PENDING' ? 'Chờ chuyển khoản' : ord.status}
                      </span>
                    </td>
                    <td className="py-2.5 px-3 font-mono text-[11px] text-slate-400">{ord.bank_reference || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
