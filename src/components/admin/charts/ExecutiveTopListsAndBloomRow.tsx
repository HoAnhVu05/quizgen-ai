import React, { useState } from 'react';
import { BarChart3, Eye, FileText, Trophy } from 'lucide-react';
import { UserAvatar } from '../../common/UserAvatar';
import { DashboardChartsData } from './executiveChartTypes';

interface ExecutiveTopListsAndBloomRowProps {
  chartsData: DashboardChartsData;
  onInspectUserEmailOrId?: (userIdOrEmail: string) => void;
}

export const ExecutiveTopListsAndBloomRow: React.FC<ExecutiveTopListsAndBloomRowProps> = ({
  chartsData,
  onInspectUserEmailOrId,
}) => {
  const [bloomHoverIdx, setBloomHoverIdx] = useState<number | null>(null);
  const [bookSortBy, setBookSortBy] = useState<'usage' | 'questions' | 'pages'>('usage');
  const [userSortBy, setUserSortBy] = useState<'score' | 'exams' | 'documents' | 'sessions'>('score');

  const bloomEntries = Object.entries(chartsData.bloomCounts || {});
  const bloomTotal = bloomEntries.reduce((acc, [, v]) => acc + v, 0);

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
      <div className="bg-white border border-[#E5EDF5] rounded-[22px] p-5 shadow-[0_4px_18px_rgba(25,70,100,0.04)] space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h3 className="text-sm font-bold text-[#142B45] flex items-center gap-2">
              <FileText className="w-4 h-4 text-[#008689]" />
              <span>Top Giáo trình Đã nạp</span>
            </h3>
            <p className="text-[11px] text-slate-500">
              {bookSortBy === 'usage'
                ? 'Xếp hạng theo lượt dùng sinh AI & truy vấn RAG'
                : bookSortBy === 'questions'
                ? 'Xếp hạng theo số câu hỏi đã sinh từ giáo trình'
                : 'Xếp hạng theo tổng số trang tài liệu'}
            </p>
          </div>
          <div className="flex items-center gap-0.5 bg-slate-100 p-0.5 rounded-xl shrink-0">
            {(
              [
                { id: 'usage' as const, label: 'Dùng nhiều', testId: 'admin-top-books-sort-usage-btn' },
                { id: 'questions' as const, label: 'Nhiều câu', testId: 'admin-top-books-sort-questions-btn' },
                { id: 'pages' as const, label: 'Nhiều trang', testId: 'admin-top-books-sort-pages-btn' },
              ]
            ).map((opt) => (
              <button
                key={opt.id}
                type="button"
                data-testid={opt.testId}
                onClick={() => setBookSortBy(opt.id)}
                className={`px-2 py-0.5 rounded-lg text-[10px] font-bold transition-all cursor-pointer ${
                  bookSortBy === opt.id ? 'bg-white text-[#008689] shadow-sm' : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>
        <div className="divide-y divide-slate-100 max-h-60 overflow-y-auto pr-1">
          {(chartsData.topTextbooks || []).length === 0 ? (
            <p className="text-xs text-slate-400 py-6 text-center">Chưa có giáo trình.</p>
          ) : (
            [...(chartsData.topTextbooks || [])]
              .sort((a, b) => {
                if (bookSortBy === 'questions') {
                  return (b.questionsCount ?? 0) - (a.questionsCount ?? 0) || b.usage - a.usage || b.pages - a.pages;
                }
                if (bookSortBy === 'pages') {
                  return b.pages - a.pages || b.usage - a.usage;
                }
                return b.usage - a.usage || (b.questionsCount ?? 0) - (a.questionsCount ?? 0) || b.pages - a.pages;
              })
              .slice(0, 8)
              .map((tb, idx) => (
                <div key={tb.id} className="py-2 flex items-center justify-between gap-2 text-xs">
                  <div className="min-w-0">
                    <p className="font-bold text-slate-800 truncate">{idx + 1}. {tb.name}</p>
                    <p className="text-[10px] text-slate-500">
                      <strong className="text-[#008689]">{tb.usage.toLocaleString('vi-VN')} lượt dùng</strong>
                      {' • '}
                      <span>{(tb.questionsCount ?? 0).toLocaleString('vi-VN')} câu sinh</span>
                      {' • '}
                      <span>{tb.pages.toLocaleString('vi-VN')} trang ({tb.chapters} ch.)</span>
                    </p>
                  </div>
                  <span className="px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200 text-[10px] font-bold shrink-0">
                    {tb.status}
                  </span>
                </div>
              ))
          )}
        </div>
      </div>

      <div className="bg-white border border-[#E5EDF5] rounded-[22px] p-5 shadow-[0_4px_18px_rgba(25,70,100,0.04)] space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h3 className="text-sm font-bold text-[#142B45] flex items-center gap-2">
              <Trophy className="w-4 h-4 text-amber-500" />
              <span>Top Giảng viên Hoạt động</span>
            </h3>
            <p className="text-[11px] text-slate-500">
              {userSortBy === 'score'
                ? 'Điểm tổng hợp = 5×TL + 4×Đề + 1×Câu + 1×Phiên (không đo giờ online)'
                : userSortBy === 'exams'
                ? 'Xếp hạng theo số đề thi & câu hỏi đã tạo nhiều nhất'
                : userSortBy === 'documents'
                ? 'Xếp hạng theo số giáo trình đã nạp nhiều nhất'
                : 'Xếp hạng theo số phiên đăng nhập (hệ thống không đo giờ online)'}
            </p>
          </div>
          <div className="flex items-center gap-0.5 bg-slate-100 p-0.5 rounded-xl shrink-0">
            {(
              [
                { id: 'score' as const, label: 'Tổng hợp', testId: 'admin-top-users-sort-score-btn' },
                { id: 'exams' as const, label: 'Sinh đề', testId: 'admin-top-users-sort-exams-btn' },
                { id: 'documents' as const, label: 'Nạp TL', testId: 'admin-top-users-sort-docs-btn' },
                { id: 'sessions' as const, label: 'Phiên ĐN', testId: 'admin-top-users-sort-sessions-btn' },
              ]
            ).map((opt) => (
              <button
                key={opt.id}
                type="button"
                data-testid={opt.testId}
                onClick={() => setUserSortBy(opt.id)}
                className={`px-2 py-0.5 rounded-lg text-[10px] font-bold transition-all cursor-pointer ${
                  userSortBy === opt.id ? 'bg-white text-[#008689] shadow-sm' : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>
        <div className="divide-y divide-slate-100 max-h-60 overflow-y-auto pr-1">
          {(chartsData.topUsers || []).length === 0 ? (
            <p className="text-xs text-slate-400 py-6 text-center">Chưa có dữ liệu giảng viên.</p>
          ) : (
            [...(chartsData.topUsers || [])]
              .sort((a, b) => {
                if (userSortBy === 'exams') {
                  return b.exams - a.exams || b.questions - a.questions || b.score - a.score;
                }
                if (userSortBy === 'documents') {
                  return b.documents - a.documents || b.exams - a.exams || b.score - a.score;
                }
                if (userSortBy === 'sessions') {
                  return (b.sessions ?? 0) - (a.sessions ?? 0) || b.score - a.score;
                }
                return b.score - a.score || b.exams - a.exams || b.documents - a.documents || b.questions - a.questions;
              })
              .slice(0, 10)
              .map((u, idx) => (
                <div key={u.userId} className="py-2 flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    <span className={`w-5 h-5 rounded-full text-[10px] font-extrabold flex items-center justify-center shrink-0 ${
                      idx === 0 ? 'bg-amber-100 text-amber-800' : idx === 1 ? 'bg-slate-200 text-slate-700' : 'bg-slate-100 text-slate-500'
                    }`}>
                      {idx + 1}
                    </span>
                    <UserAvatar avatarUrl={u.avatarUrl} name={u.fullName} email={u.email} size="xs" />
                    <div className="min-w-0">
                      <p className="text-xs font-bold text-slate-800 truncate">{u.fullName}</p>
                      <p className="text-[10px] text-slate-500 truncate">
                        <strong className="text-[#008689]">{u.score}đ</strong>
                        {' • '}
                        <span>{u.documents} TL</span>
                        {' • '}
                        <span>{u.exams} đề</span>
                        {' • '}
                        <span>{u.questions} câu</span>
                        {' • '}
                        <span>{u.sessions ?? 0} phiên</span>
                      </p>
                    </div>
                  </div>
                  {onInspectUserEmailOrId && (
                    <button
                      type="button"
                      data-testid={`admin-top-user-inspect-${idx}-btn`}
                      onClick={() => onInspectUserEmailOrId(u.userId || u.email)}
                      className="shrink-0 inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-teal-50 hover:bg-teal-100 text-[#008689] border border-teal-200 text-[10px] font-bold cursor-pointer"
                    >
                      <Eye className="w-3 h-3" />
                      <span>Chi tiết</span>
                    </button>
                  )}
                </div>
              ))
          )}
        </div>
      </div>

      <div className="bg-white border border-[#E5EDF5] rounded-[22px] p-5 shadow-[0_4px_18px_rgba(25,70,100,0.04)] space-y-3">
        <div>
          <h3 className="text-sm font-bold text-[#142B45] flex items-center gap-2">
            <BarChart3 className="w-4 h-4 text-indigo-600" />
            <span>Phân bổ Bloom &amp; Dạng câu hỏi</span>
          </h3>
          <p className="text-[11px] text-slate-500">Chuẩn mực ngân hàng đề thi toàn trường</p>
        </div>
        <div className="space-y-2">
          {bloomEntries.map(([label, cnt], bIdx) => {
            const pct = bloomTotal > 0 ? Math.round((cnt / bloomTotal) * 100) : 0;
            const bloomColors = ['#008689', '#10b981', '#f59e0b', '#da1c2d', '#6366f1'];
            const barColor = bloomColors[bIdx % bloomColors.length];
            const isHovered = bloomHoverIdx === bIdx;
            const isDimmed = bloomHoverIdx !== null && !isHovered;
            return (
              <div
                key={label}
                onMouseEnter={() => setBloomHoverIdx(bIdx)}
                onMouseLeave={() => setBloomHoverIdx(null)}
                style={{ opacity: isDimmed ? 0.48 : 1 }}
                className={`space-y-1 px-2 py-1 -mx-2 rounded-xl transition-all duration-200 ${
                  isHovered ? 'bg-slate-50 translate-x-1 shadow-sm ring-1 ring-slate-200/70' : ''
                }`}
              >
                <div className="flex justify-between text-[11px]">
                  <span className="font-semibold text-slate-700 flex items-center gap-1.5">
                    <span
                      className={`w-2 h-2 rounded-full transition-transform ${isHovered ? 'scale-125' : ''}`}
                      style={{ backgroundColor: barColor }}
                    />
                    {label}
                  </span>
                  <span className="font-mono font-bold tabular-nums" style={{ color: isHovered ? barColor : '#475569' }}>
                    {cnt} ({pct}%)
                  </span>
                </div>
                <div className="relative h-2 bg-slate-100 rounded-full flex items-center">
                  <div
                    className="h-full rounded-full transition-all duration-300"
                    style={{
                      width: cnt > 0 ? `${Math.max(4, pct)}%` : '0%',
                      background: `linear-gradient(90deg, ${barColor}99 0%, ${barColor} 100%)`,
                      boxShadow: isHovered ? `0 0 8px ${barColor}66` : 'none',
                    }}
                  />
                  {cnt > 0 && (
                    <span
                      className={`absolute w-3 h-3 rounded-full border-2 border-white shadow-sm transition-transform duration-200 ${
                        isHovered ? 'scale-125' : ''
                      }`}
                      style={{
                        left: `calc(${Math.max(4, pct)}% - 6px)`,
                        backgroundColor: barColor,
                      }}
                    />
                  )}
                </div>
              </div>
            );
          })}
        </div>
        <div className="pt-2 border-t border-slate-100 space-y-1.5">
          <div className="flex items-center justify-between text-[10px] text-slate-500">
            <span className="font-semibold">7 dạng câu hỏi chuẩn QuizGen AI</span>
            <span className="font-mono">{Object.values(chartsData.questionTypes || {}).reduce((a, b) => a + b, 0)} câu</span>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {Object.entries(chartsData.questionTypes || {}).map(([tName, tCnt]) => (
              <span
                key={tName}
                className={`px-2 py-1 rounded-lg border text-[10px] font-semibold ${
                  tCnt > 0
                    ? 'bg-teal-50/70 border-teal-200 text-slate-800'
                    : 'bg-slate-50 border-slate-200 text-slate-400'
                }`}
              >
                {tName}: <strong className={tCnt > 0 ? 'text-[#008689]' : 'text-slate-400'}>{tCnt}</strong>
              </span>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
