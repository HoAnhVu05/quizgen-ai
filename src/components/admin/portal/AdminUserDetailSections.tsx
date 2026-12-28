import React from 'react';
import { FileText, CheckCircle2 } from 'lucide-react';
import { AdminUserDetailOverviewAndSub } from './AdminUserDetailOverviewAndSub';
import type { UserDetailsTabId } from './useAdminUserActions';

interface AdminUserDetailSectionsProps {
  userDetailsTab: UserDetailsTabId;
  details: any;
  onRevokeSingleSession: (userId: string, tokenId: string) => void;
}

export const AdminUserDetailSections: React.FC<AdminUserDetailSectionsProps> = ({
  userDetailsTab,
  details,
  onRevokeSingleSession,
}) => (
  <>
    {(userDetailsTab === 'overview' || userDetailsTab === 'subscriptions') && (
      <AdminUserDetailOverviewAndSub details={details} tab={userDetailsTab} />
    )}

    {userDetailsTab === 'documents' && (
      <div className="space-y-3">
        {details.documents.length === 0 ? (
          <div className="py-12 text-center text-slate-400 bg-slate-50 rounded-xl border border-dashed border-slate-200">
            Giảng viên này chưa tải lên tài liệu hoặc giáo trình nào.
          </div>
        ) : (
          <div className="border border-slate-200 rounded-xl overflow-x-auto bg-white">
            <table className="w-full min-w-[600px] text-left text-xs">
              <thead className="bg-slate-50 text-[11px] text-slate-500 uppercase border-b border-slate-200 font-semibold">
                <tr>
                  <th className="py-2.5 px-3">Tên Tài Liệu / Giáo Trình</th>
                  <th className="py-2.5 px-3">Dung Lượng</th>
                  <th className="py-2.5 px-3">Quy Mô</th>
                  <th className="py-2.5 px-3">Trạng Thái</th>
                  <th className="py-2.5 px-3">Thời Gian Nạp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {details.documents.map((d: any) => (
                  <tr key={d.id} className="hover:bg-slate-50">
                    <td className="py-2.5 px-3">
                      <div className="flex items-center gap-2">
                        <FileText className="w-4 h-4 text-[#008689] shrink-0" />
                        <div>
                          <span className="font-bold text-slate-900 block">{d.name}</span>
                          <span className="text-[10px] font-mono text-slate-400">ID: {d.id}</span>
                        </div>
                      </div>
                    </td>
                    <td className="py-2.5 px-3 font-mono text-slate-600">{d.fileSize}</td>
                    <td className="py-2.5 px-3">
                      <span className="font-semibold text-slate-800">{d.totalPages} trang</span>
                      <span className="text-slate-400"> • {d.chaptersCount} chương</span>
                    </td>
                    <td className="py-2.5 px-3">
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                        <CheckCircle2 className="w-3 h-3 text-emerald-600" />
                        <span>Đã sẵn sàng</span>
                      </span>
                    </td>
                    <td className="py-2.5 px-3 font-mono text-[11px] text-slate-500">{d.createdAt}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    )}

    {userDetailsTab === 'questions' && (
      <div className="space-y-3">
        {details.questions.length === 0 ? (
          <div className="py-12 text-center text-slate-400 bg-slate-50 rounded-xl border border-dashed border-slate-200">
            Chưa có câu hỏi trắc nghiệm nào được sinh bởi tài khoản này.
          </div>
        ) : (
          <div className="space-y-2.5">
            {details.questions.map((q: any, idx: number) => (
              <div key={q.id || idx} className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 space-y-1.5 hover:border-[#008689]/40 transition-colors">
                <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                  <div className="flex flex-wrap items-center gap-1.5 min-w-0">
                    <span className="font-mono font-bold text-slate-700">#{idx + 1} ({q.id})</span>
                    <span className={`px-2 py-0.5 rounded font-bold text-[10px] uppercase ${
                      q.bloomLevel === 'Nhận biết' ? 'bg-sky-50 text-sky-700 border border-sky-200'
                        : q.bloomLevel === 'Thông hiểu' ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                        : q.bloomLevel === 'Vận dụng' ? 'bg-amber-50 text-amber-700 border border-amber-200'
                        : 'bg-rose-50 text-[#da1c2d] border border-rose-200'
                    }`}>
                      {q.bloomLevel}
                    </span>
                    <span className="text-slate-500 font-medium">{q.textbookName}</span>
                  </div>
                  <span className="font-mono text-slate-400 text-[10px]">{q.createdAt}</span>
                </div>
                <p className="text-slate-800 font-medium leading-relaxed">{q.questionText}</p>
              </div>
            ))}
          </div>
        )}
      </div>
    )}

    {userDetailsTab === 'exams' && (
      <div className="space-y-3">
        {details.exams.length === 0 ? (
          <div className="py-12 text-center text-slate-400 bg-slate-50 rounded-xl border border-dashed border-slate-200">
            Chưa có đề thi nào được đóng gói hoặc in bởi tài khoản này.
          </div>
        ) : (
          <div className="border border-slate-200 rounded-xl overflow-x-auto bg-white">
            <table className="w-full min-w-[600px] text-left text-xs">
              <thead className="bg-slate-50 text-[11px] text-slate-500 uppercase border-b border-slate-200 font-semibold">
                <tr>
                  <th className="py-2.5 px-3">Mã &amp; Tên Đề Thi</th>
                  <th className="py-2.5 px-3">Học Phần</th>
                  <th className="py-2.5 px-3">Thời Lượng</th>
                  <th className="py-2.5 px-3">Định Dạng Xuất</th>
                  <th className="py-2.5 px-3">Mã Hoán Vị</th>
                  <th className="py-2.5 px-3">Thời Gian Đóng Gói</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {details.exams.map((ex: any) => (
                  <tr key={ex.id} className="hover:bg-slate-50">
                    <td className="py-2.5 px-3 font-semibold text-slate-900">
                      <div>{ex.title}</div>
                      <span className="font-mono text-[10px] text-slate-400">{ex.id}</span>
                    </td>
                    <td className="py-2.5 px-3 text-slate-700">{ex.subject}</td>
                    <td className="py-2.5 px-3">{ex.durationMinutes} phút ({ex.questionCount} câu)</td>
                    <td className="py-2.5 px-3">
                      <span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase font-mono ${
                        ex.format === 'docx' ? 'bg-blue-50 text-blue-700 border border-blue-200' : 'bg-rose-50 text-[#da1c2d] border border-rose-200'
                      }`}>{ex.format}</span>
                    </td>
                    <td className="py-2.5 px-3 font-mono text-slate-600">{Array.isArray(ex.examCodes) ? ex.examCodes.join(', ') : '101, 102, 103, 104'}</td>
                    <td className="py-2.5 px-3 font-mono text-[11px] text-slate-500">{ex.createdAt}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    )}

    {userDetailsTab === 'logins' && (
      <div className="space-y-3">
        {details.loginHistory.length === 0 ? (
          <div className="py-12 text-center text-slate-400 bg-slate-50 rounded-xl border border-dashed border-slate-200">
            Chưa ghi nhận phiên đăng nhập nào trong hệ thống PostgreSQL.
          </div>
        ) : (
          <div className="border border-slate-200 rounded-xl overflow-x-auto bg-white">
            <table className="w-full min-w-[600px] text-left text-xs">
              <thead className="bg-slate-50 text-[11px] text-slate-500 uppercase border-b border-slate-200 font-semibold">
                <tr>
                  <th className="py-2.5 px-3">Thời Gian Đăng Nhập</th>
                  <th className="py-2.5 px-3">Thiết Bị &amp; Môi Trường</th>
                  <th className="py-2.5 px-3">Loại Xác Thực</th>
                  <th className="py-2.5 px-3">Trạng Thái Phiên</th>
                  <th className="py-2.5 px-3">Hạn Hiệu Lực</th>
                  <th className="py-2.5 px-3 text-right">Thao tác</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {details.loginHistory.map((sess: any, sIdx: number) => (
                  <tr key={sess.id} className="hover:bg-slate-50">
                    <td className="py-2.5 px-3 font-mono text-slate-700">{sess.createdAt}</td>
                    <td className="py-2.5 px-3 text-slate-800">{sess.deviceInfo}</td>
                    <td className="py-2.5 px-3 font-mono text-slate-500 text-[11px]">{sess.tokenType}</td>
                    <td className="py-2.5 px-3">
                      <span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${
                        sess.status === 'active' ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                          : sess.status === 'revoked' ? 'bg-rose-50 text-[#da1c2d] border border-rose-200'
                          : 'bg-slate-100 text-slate-600'
                      }`}>
                        {sess.status === 'active' ? 'Đang hoạt động' : sess.status === 'revoked' ? 'Đã thu hồi' : 'Hết hạn'}
                      </span>
                    </td>
                    <td className="py-2.5 px-3 font-mono text-[10px] text-slate-400">{sess.expiresAt || 'Không rõ'}</td>
                    <td className="py-2.5 px-3 text-right">
                      {sess.status === 'active' ? (
                        <button
                          type="button"
                          data-testid={`admin-user-revoke-sess-${sIdx}-btn`}
                          onClick={() => onRevokeSingleSession(details.user.id, sess.id)}
                          className="px-2 py-1 rounded-lg bg-rose-50 hover:bg-rose-100 text-[#da1c2d] border border-rose-200 text-[10px] font-bold cursor-pointer"
                        >
                          Đăng xuất
                        </button>
                      ) : <span className="text-[10px] text-slate-300">—</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    )}

    {userDetailsTab === 'audits' && (
      <div className="space-y-3">
        {details.auditLogs.length === 0 ? (
          <div className="py-12 text-center text-slate-400 bg-slate-50 rounded-xl border border-dashed border-slate-200">
            Không có sự kiện kiểm toán nào liên quan đến tài khoản này trong hệ thống PostgreSQL.
          </div>
        ) : (
          <div className="divide-y divide-slate-100 border border-slate-200 rounded-xl overflow-hidden bg-white">
            {details.auditLogs.map((log: any) => (
              <div key={log.id} className="p-3 flex items-start justify-between gap-3 hover:bg-slate-50 transition-colors">
                <div className="space-y-0.5">
                  <div className="flex items-center gap-2">
                    <span className={`text-[10px] font-bold px-2 py-0.5 rounded uppercase font-mono ${
                      log.severity === 'critical' ? 'bg-rose-50 text-[#da1c2d] border border-rose-200'
                        : log.severity === 'warning' ? 'bg-amber-50 text-amber-700 border border-amber-200'
                        : 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                    }`}>{log.action}</span>
                    <span className="font-mono text-slate-500 text-[11px]">{log.ipAddress}</span>
                  </div>
                  <p className="text-slate-800 text-xs">{log.detail}</p>
                </div>
                <span className="font-mono text-slate-400 text-[10px] shrink-0">{log.timestamp}</span>
              </div>
            ))}
          </div>
        )}
      </div>
    )}
  </>
);
