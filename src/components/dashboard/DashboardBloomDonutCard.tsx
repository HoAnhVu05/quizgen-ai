import React, { useMemo, useState } from 'react';
import { Brain, GraduationCap, Lightbulb, PieChart } from 'lucide-react';

interface BloomItem {
  id: string;
  nameVi: string;
  nameEn: string;
  count: number;
  percent: number;
  hex: string;
  icon: React.ComponentType<{ className?: string }>;
  bgClass: string;
  borderClass: string;
  iconBoxClass: string;
  badgeClass: string;
}

interface DashboardBloomDonutCardProps {
  total: number;
  items: BloomItem[];
}

const CIRCUMFERENCE = 2 * Math.PI * 65;

export const DashboardBloomDonutCard: React.FC<DashboardBloomDonutCardProps> = ({ total, items }) => {
  const [hoveredLevel, setHoveredLevel] = useState<string | null>(null);
  const hoveredItem = items.find((i) => i.id === hoveredLevel) || null;

  const donutSlices = useMemo(() => {
    const nonZeroCount = items.filter((i) => i.count > 0).length;
    const gap = nonZeroCount > 1 ? 3 : 0;
    let accOffset = 0;
    return items.map((item) => {
      const fraction = total > 0 ? item.count / total : 0;
      const rawLength = fraction * CIRCUMFERENCE;
      const length = rawLength > gap ? rawLength - gap : rawLength;
      const slice = {
        ...item,
        dasharray: `${length} ${Math.max(0, CIRCUMFERENCE - length)}`,
        offset: -accOffset,
      };
      accOffset += rawLength;
      return slice;
    });
  }, [items, total]);

  return (
    <div className="lg:col-span-7 bg-white rounded-2xl border border-slate-200 p-4 sm:p-5 shadow-sm flex flex-col justify-between">
      <div>
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3.5 border-b border-slate-100">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-8 h-8 rounded-xl bg-purple-50 text-purple-600 flex items-center justify-center shrink-0">
              <PieChart className="w-4 h-4" />
            </div>
            <div className="min-w-0">
              <h3 className="text-sm sm:text-base font-extrabold text-purple-900 truncate">
                Phân bố Thang đo Nhận thức Bloom
              </h3>
              <p className="text-[11px] text-slate-500 truncate">
                Tỷ lệ câu hỏi theo 4 mức độ nhận thức trong Ngân hàng đề
              </p>
            </div>
          </div>

          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-slate-50 border border-slate-200 text-slate-700 text-[11px] font-semibold shrink-0">
            <span className={`w-2 h-2 rounded-full ${total > 0 ? 'bg-[#008689]' : 'bg-slate-300'}`} />
            Tổng: <strong className="text-slate-900">{total}</strong> câu
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-12 gap-5 items-center pt-4">
          <div className="md:col-span-5 flex flex-col items-center justify-center relative">
            <div className="relative w-44 h-44 flex items-center justify-center">
              <svg
                viewBox="0 0 180 180"
                role="img"
                aria-label="Biểu đồ phân bố Bloom"
                className="w-full h-full transform -rotate-90"
              >
                <title>{`Phân bố Bloom trên tổng ${total} câu hỏi`}</title>
                {total === 0 && (
                  <circle
                    cx="90"
                    cy="90"
                    r="65"
                    fill="none"
                    stroke="#E2E8F0"
                    strokeWidth="18"
                    strokeDasharray="4 4"
                  />
                )}
                {total > 0 &&
                  donutSlices.map((slice) => {
                    if (slice.count === 0) return null;
                    const isHovered = hoveredLevel === slice.id;
                    return (
                      <circle
                        key={slice.id}
                        cx="90"
                        cy="90"
                        r="65"
                        fill="none"
                        stroke={slice.hex}
                        strokeWidth={isHovered ? 23 : 18}
                        strokeDasharray={slice.dasharray}
                        strokeDashoffset={slice.offset}
                        className="transition-all duration-300 cursor-pointer"
                        onMouseEnter={() => setHoveredLevel(slice.id)}
                        onMouseLeave={() => setHoveredLevel(null)}
                      >
                        <title>{`${slice.nameVi} (${slice.nameEn}): ${slice.count} câu (${slice.percent}%)`}</title>
                      </circle>
                    );
                  })}
              </svg>

              <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none text-center px-2">
                {hoveredItem ? (
                  <>
                    <span className="w-3 h-3 rounded-full mb-1" style={{ backgroundColor: hoveredItem.hex }} />
                    <span className="text-xl font-black text-slate-900 leading-none">{hoveredItem.count}</span>
                    <span className="text-[11px] font-semibold text-slate-600 mt-0.5">{hoveredItem.nameVi}</span>
                    <span className="text-[11px] font-bold" style={{ color: hoveredItem.hex }}>
                      {hoveredItem.percent}%
                    </span>
                  </>
                ) : total > 0 ? (
                  <>
                    <span className="w-7 h-7 rounded-full bg-purple-50 text-purple-600 flex items-center justify-center mb-1">
                      <Brain className="w-4 h-4" />
                    </span>
                    <span className="text-2xl font-black text-slate-900 leading-none">{total}</span>
                    <span className="text-[11px] font-medium text-slate-500 mt-1">Câu hỏi</span>
                  </>
                ) : (
                  <>
                    <GraduationCap className="w-6 h-6 text-slate-400 mb-1" />
                    <span className="text-[11px] font-semibold text-slate-500">0 câu</span>
                  </>
                )}
              </div>
            </div>
            <span className="text-[10px] text-slate-500 mt-2 text-center">
              {total > 0 ? 'Rê chuột vào từng cung để xem chi tiết' : 'Chưa có câu hỏi trong ngân hàng'}
            </span>
          </div>

          <div className="md:col-span-7 grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            {items.map((item) => {
              const Icon = item.icon;
              const isHovered = hoveredLevel === item.id;
              return (
                <div
                  key={item.id}
                  onMouseEnter={() => setHoveredLevel(item.id)}
                  onMouseLeave={() => setHoveredLevel(null)}
                  style={isHovered ? { borderColor: item.hex } : undefined}
                  className={`${item.bgClass} border ${item.borderClass} rounded-xl p-3 transition-all cursor-pointer ${
                    isHovered ? 'shadow-md -translate-y-0.5' : ''
                  }`}
                >
                  <div className="flex items-center justify-between gap-1.5">
                    <div className={`w-7 h-7 rounded-lg ${item.iconBoxClass} flex items-center justify-center shrink-0`}>
                      <Icon className="w-3.5 h-3.5" />
                    </div>
                    <span className={`px-2 py-0.5 rounded-full text-[10px] font-black border ${item.badgeClass}`}>
                      {item.percent}%
                    </span>
                  </div>
                  <div className="mt-2">
                    <div className="text-[11px] font-bold text-slate-800 truncate">
                      {item.nameVi} <span className="text-[10px] font-medium text-slate-500">({item.nameEn})</span>
                    </div>
                    <div className="text-lg sm:text-xl font-black text-slate-800 tracking-tight mt-0.5">
                      {item.count}{' '}
                      <span className="text-[11px] font-semibold text-slate-400">câu</span>
                    </div>
                  </div>
                  <div className="w-full h-1.5 bg-white rounded-full overflow-hidden mt-2 border border-slate-200/60">
                    <div
                      className="h-full rounded-full transition-all duration-500"
                      style={{ width: `${item.percent}%`, backgroundColor: item.hex }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <div className="mt-4 p-3.5 rounded-xl bg-gradient-to-r from-teal-50/70 via-sky-50/50 to-slate-50 border border-teal-100 flex items-start gap-2.5 text-[11px] text-slate-700">
          <Lightbulb className="w-4 h-4 text-[#008689] shrink-0 mt-0.5" />
          <p className="leading-relaxed">
            {total === 0 ? (
              <>
                <strong className="text-slate-900">Chưa có dữ liệu ma trận Bloom:</strong> Nạp giáo trình và sinh đề ở Bước 2 để hệ thống thống kê tự động theo 4 mức độ nhận thức.
              </>
            ) : (
              <>
                <strong className="text-slate-900">Nhận xét phân bố thực tế:</strong> Nhóm Cơ bản (Nhận biết &amp; Thông hiểu) chiếm{' '}
                <strong>{items[0].percent + items[1].percent}%</strong>, nhóm Nâng cao (Vận dụng &amp; Phân tích) chiếm{' '}
                <strong>{items[2].percent + items[3].percent}%</strong> trên tổng số {total} câu.
              </>
            )}
          </p>
        </div>
      </div>

      <div className="mt-6 pt-4 border-t border-slate-100 flex items-center justify-between text-xs text-slate-500">
        <span>Độ phủ trích dẫn giáo trình</span>
        <span className="font-bold text-[#008689]">100% có nguồn trang</span>
      </div>
    </div>
  );
};
