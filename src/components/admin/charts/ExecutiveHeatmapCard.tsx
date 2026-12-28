import React, { useState } from 'react';
import { ChevronLeft, ChevronRight, Flame } from 'lucide-react';
import { DashboardChartsData, RANGE_LABELS, getHeatColorClass } from './executiveChartTypes';

interface ExecutiveHeatmapCardProps {
  chartsData: DashboardChartsData;
  onChangeHeatPeriod?: (year: number, month: number) => void;
}

export const ExecutiveHeatmapCard: React.FC<ExecutiveHeatmapCardProps> = ({
  chartsData,
  onChangeHeatPeriod,
}) => {
  const [heatMode, setHeatMode] = useState<'week' | 'month' | 'year'>('week');
  const [hoveredHeatText, setHoveredHeatText] = useState<string | null>(null);
  const [hoveredCellKey, setHoveredCellKey] = useState<string | null>(null);

  const heatMatrix = chartsData.heatmap?.matrix || [];
  const heatMax = Math.max(1, ...heatMatrix.flat());
  const weeklyTotal = chartsData.heatmap?.totalCount ?? heatMatrix.flat().reduce((a, b) => a + b, 0);
  const monthlyHeat = chartsData.heatmap?.monthly;
  const monthlyMax = Math.max(1, ...(monthlyHeat?.days || []).map((d) => d.count));
  const yearlyHeat = chartsData.heatmap?.yearly;
  const yearlyMax = Math.max(1, ...(yearlyHeat?.months || []).flatMap((m) => m.days));
  const rangeLabel = RANGE_LABELS[chartsData.range] || chartsData.range;

  const currentHeatYear = monthlyHeat?.year || yearlyHeat?.year || new Date().getFullYear();
  const currentHeatMonth = monthlyHeat?.month || new Date().getMonth() + 1;

  const handleShiftPeriod = (delta: number) => {
    if (!onChangeHeatPeriod) return;
    if (heatMode === 'year') {
      onChangeHeatPeriod(currentHeatYear + delta, currentHeatMonth);
      return;
    }
    let nextMonth = currentHeatMonth + delta;
    let nextYear = currentHeatYear;
    if (nextMonth < 1) {
      nextMonth = 12;
      nextYear -= 1;
    } else if (nextMonth > 12) {
      nextMonth = 1;
      nextYear += 1;
    }
    onChangeHeatPeriod(nextYear, nextMonth);
  };

  return (
    <div className="lg:col-span-2 bg-white border border-[#E5EDF5] rounded-[22px] p-5 shadow-[0_4px_18px_rgba(25,70,100,0.04)] flex flex-col justify-between gap-3.5 overflow-hidden">
      <div className="flex flex-wrap items-start justify-between gap-2 shrink-0">
        <div className="min-w-0 flex-1">
          <h3 className="text-sm font-bold text-[#142B45] flex items-center gap-2">
            <Flame className="w-4 h-4 text-amber-500 shrink-0" />
            <span className="truncate">
              {heatMode === 'week'
                ? 'Heatmap Tần suất Hoạt động (7 ngày × 24 giờ)'
                : heatMode === 'month'
                ? `Heatmap Hoạt động Tháng ${currentHeatMonth}/${currentHeatYear}`
                : `Heatmap Hoạt động Cả Năm ${currentHeatYear} (12 tháng × 31 ngày)`}
            </span>
          </h3>
          <p className="text-[11px] text-slate-500 mt-0.5 h-4 leading-4 truncate">
            {hoveredHeatText ||
              `Giờ Việt Nam (UTC+7) • ${
                heatMode === 'week'
                  ? `Số hoạt động thật theo khung giờ (${rangeLabel})`
                  : 'Di chuột hoặc chạm vào từng ngày để xem số hoạt động thật'
              }`}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-1.5 shrink-0">
          <div className="inline-flex items-center bg-slate-100 p-0.5 rounded-xl">
            {(
              [
                { id: 'week' as const, label: 'Tuần', testId: 'admin-heatmap-mode-week-btn' },
                { id: 'month' as const, label: 'Tháng', testId: 'admin-heatmap-mode-month-btn' },
                { id: 'year' as const, label: 'Năm', testId: 'admin-heatmap-mode-year-btn' },
              ]
            ).map((m) => (
              <button
                key={m.id}
                type="button"
                data-testid={m.testId}
                onClick={() => {
                  setHeatMode(m.id);
                  setHoveredHeatText(null);
                  setHoveredCellKey(null);
                }}
                className={`px-2.5 py-1 rounded-lg text-[11px] font-bold transition-all cursor-pointer ${
                  heatMode === m.id ? 'bg-white text-[#008689] shadow-sm' : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {m.label}
              </button>
            ))}
          </div>

          {heatMode !== 'week' && onChangeHeatPeriod && (
            <div className="inline-flex items-center gap-1 bg-slate-50 border border-slate-200 rounded-xl px-1 py-0.5">
              <button
                type="button"
                data-testid="admin-heatmap-prev-btn"
                onClick={() => handleShiftPeriod(-1)}
                title={heatMode === 'month' ? 'Tháng trước' : 'Năm trước'}
                className="p-1 rounded-lg hover:bg-white text-slate-600 cursor-pointer"
              >
                <ChevronLeft className="w-3.5 h-3.5" />
              </button>
              <span className="text-[11px] font-mono font-bold text-[#142B45] px-1">
                {heatMode === 'month' ? `T${currentHeatMonth}/${currentHeatYear}` : String(currentHeatYear)}
              </span>
              <button
                type="button"
                data-testid="admin-heatmap-next-btn"
                onClick={() => handleShiftPeriod(1)}
                title={heatMode === 'month' ? 'Tháng sau' : 'Năm sau'}
                className="p-1 rounded-lg hover:bg-white text-slate-600 cursor-pointer"
              >
                <ChevronRight className="w-3.5 h-3.5" />
              </button>
            </div>
          )}

          <span className="px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 text-[11px] font-bold shrink-0">
            {heatMode === 'week'
              ? chartsData.heatmap.peakActivityCount > 0
                ? `Cao điểm: ${chartsData.heatmap.peakDay} • ${String(chartsData.heatmap.peakHour).padStart(2, '0')}:00 (${chartsData.heatmap.peakActivityCount} hoạt động)`
                : 'Chưa có hoạt động trong khoảng này'
              : heatMode === 'month'
              ? (monthlyHeat?.peakCount || 0) > 0
                ? `Cao điểm: ${monthlyHeat?.peakDateLabel} (${monthlyHeat?.peakCount} hoạt động)`
                : `Chưa có hoạt động T${currentHeatMonth}/${currentHeatYear}`
              : (yearlyHeat?.peakCount || 0) > 0
              ? `Cao điểm: ${yearlyHeat?.peakDateLabel} (${yearlyHeat?.peakCount} hoạt động)`
              : `Chưa có hoạt động Năm ${currentHeatYear}`}
          </span>
        </div>
      </div>

      {heatMode === 'week' && (
        <div className="flex-1 flex flex-col overflow-x-auto overflow-y-hidden py-0.5">
          <div className="w-full min-w-[520px] flex-1 flex flex-col gap-1.5">
            <div className="grid grid-cols-[44px_repeat(24,minmax(0,1fr))] gap-1 text-[10px] font-mono text-slate-400 text-center items-center shrink-0">
              <span />
              {Array.from({ length: 24 }, (_, hIdx) => (
                <span key={hIdx}>{hIdx % 3 === 0 ? `${hIdx}h` : ''}</span>
              ))}
            </div>
            <div className="flex-1 grid grid-rows-7 gap-1.5">
              {(chartsData.heatmap.days || []).map((dayLabel, dIdx) => (
                <div key={dayLabel} className="grid grid-cols-[44px_repeat(24,minmax(0,1fr))] gap-1 items-stretch">
                  <span className="text-[11px] font-semibold text-slate-600 flex items-center">{dayLabel}</span>
                  {(heatMatrix[dIdx] || []).map((val, hIdx) => {
                    const cellKey = `w-${dIdx}-${hIdx}`;
                    const cellColor = getHeatColorClass(val, heatMax);
                    const isHovered = hoveredCellKey === cellKey;
                    const labelText = `${dayLabel} lúc ${String(hIdx).padStart(2, '0')}:00 (UTC+7) — ${val.toLocaleString('vi-VN')} hoạt động`;
                    return (
                      <div
                        key={hIdx}
                        onMouseEnter={() => {
                          setHoveredCellKey(cellKey);
                          setHoveredHeatText(labelText);
                        }}
                        onMouseLeave={() => {
                          setHoveredCellKey(null);
                          setHoveredHeatText(null);
                        }}
                        onClick={() => {
                          setHoveredCellKey(cellKey);
                          setHoveredHeatText(labelText);
                        }}
                        title={labelText}
                        className={`w-full h-full min-h-[24px] rounded-[5px] ${cellColor} transition-colors duration-100 cursor-pointer ${
                          isHovered ? 'ring-2 ring-inset ring-[#142B45]/45 brightness-95' : 'hover:brightness-95'
                        }`}
                      />
                    );
                  })}
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {heatMode === 'month' && (
        <div className="flex-1 flex flex-col gap-2">
          <div className="grid grid-cols-7 gap-1.5 text-[10px] font-bold text-slate-500 text-center">
            {['Thứ 2', 'Thứ 3', 'Thứ 4', 'Thứ 5', 'Thứ 6', 'Thứ 7', 'CN'].map((wd) => (
              <span key={wd} className="py-1 bg-slate-50 rounded-lg">{wd}</span>
            ))}
          </div>
          <div className="flex-1 grid grid-cols-7 auto-rows-fr gap-1.5">
            {Array.from({ length: monthlyHeat?.firstWeekday ?? 0 }, (_, idx) => (
              <div key={`pad-${idx}`} className="min-h-[44px] h-full rounded-xl bg-slate-50/40 border border-dashed border-slate-100" />
            ))}
            {(monthlyHeat?.days || []).map((d) => {
              const cellKey = `m-${d.date}`;
              const cellColor = getHeatColorClass(d.count, monthlyMax);
              const isDark = d.count > 0 && Math.ceil((d.count / monthlyMax) * 4) >= 3;
              const isHovered = hoveredCellKey === cellKey;
              const labelText = `${d.weekdayLabel}, ${d.label}/${currentHeatYear} — ${d.count.toLocaleString('vi-VN')} hoạt động`;
              return (
                <div
                  key={d.date}
                  onMouseEnter={() => {
                    setHoveredCellKey(cellKey);
                    setHoveredHeatText(labelText);
                  }}
                  onMouseLeave={() => {
                    setHoveredCellKey(null);
                    setHoveredHeatText(null);
                  }}
                  onClick={() => {
                    setHoveredCellKey(cellKey);
                    setHoveredHeatText(labelText);
                  }}
                  title={labelText}
                  className={`min-h-[44px] h-full rounded-xl px-1.5 py-1 flex flex-col justify-between transition-all cursor-pointer border ${
                    d.count > 0 ? 'border-teal-200/70' : 'border-slate-100'
                  } ${cellColor} ${isHovered ? 'ring-2 ring-[#142B45]/50' : 'hover:brightness-95'}`}
                >
                  <span className={`text-[10px] font-mono font-bold leading-none ${isDark ? 'text-white/90' : 'text-slate-600'}`}>
                    {String(d.day).padStart(2, '0')}
                  </span>
                  <span className={`text-[10px] font-bold text-right leading-none ${isDark ? 'text-white' : d.count > 0 ? 'text-[#00696f]' : 'text-slate-400'}`}>
                    {d.count > 0 ? d.count.toLocaleString('vi-VN') : '0'}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {heatMode === 'year' && (
        <div className="flex-1 flex flex-col overflow-x-auto overflow-y-hidden py-1">
          <div className="w-full min-w-[580px] flex-1 flex flex-col gap-1.5">
            <div className="grid grid-cols-[54px_repeat(31,minmax(0,1fr))] gap-1 text-[9px] font-mono text-slate-400 text-center items-center shrink-0">
              <span />
              {Array.from({ length: 31 }, (_, dIdx) => (
                <span key={dIdx}>{dIdx === 0 || (dIdx + 1) % 5 === 0 || dIdx === 30 ? dIdx + 1 : ''}</span>
              ))}
            </div>
            <div className="flex-1 grid grid-rows-12 gap-1">
              {(yearlyHeat?.months || []).map((m) => (
                <div key={m.month} className="grid grid-cols-[54px_repeat(31,minmax(0,1fr))] gap-1 items-stretch">
                  <span className="text-[10px] font-semibold text-slate-600 flex items-center justify-between pr-1">
                    <span>{m.label}</span>
                    <span className="font-mono text-[9px] text-slate-400">{m.total}</span>
                  </span>
                  {Array.from({ length: 31 }, (_, dIdx) => {
                    if (dIdx >= m.daysInMonth) {
                      return <div key={dIdx} className="w-full h-full min-h-[16px] rounded-[3px] bg-transparent" />;
                    }
                    const val = m.days[dIdx] || 0;
                    const cellKey = `y-${m.month}-${dIdx + 1}`;
                    const cellColor = getHeatColorClass(val, yearlyMax);
                    const isHovered = hoveredCellKey === cellKey;
                    const labelText = `Ngày ${String(dIdx + 1).padStart(2, '0')}/${String(m.month).padStart(2, '0')}/${currentHeatYear} — ${val.toLocaleString('vi-VN')} hoạt động`;
                    return (
                      <div
                        key={dIdx}
                        onMouseEnter={() => {
                          setHoveredCellKey(cellKey);
                          setHoveredHeatText(labelText);
                        }}
                        onMouseLeave={() => {
                          setHoveredCellKey(null);
                          setHoveredHeatText(null);
                        }}
                        onClick={() => {
                          setHoveredCellKey(cellKey);
                          setHoveredHeatText(labelText);
                        }}
                        title={labelText}
                        className={`w-full h-full min-h-[16px] rounded-[3px] ${cellColor} cursor-pointer transition-colors ${
                          isHovered ? 'ring-2 ring-inset ring-[#142B45]/50' : 'hover:brightness-95'
                        }`}
                      />
                    );
                  })}
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      <div className="pt-2.5 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500 shrink-0">
        <span>
          Tổng cộng{' '}
          <strong className="text-slate-800">
            {(heatMode === 'week'
              ? weeklyTotal
              : heatMode === 'month'
              ? monthlyHeat?.totalCount ?? 0
              : yearlyHeat?.totalCount ?? 0
            ).toLocaleString('vi-VN')}
          </strong>{' '}
          hoạt động ghi nhận{' '}
          {heatMode === 'week'
            ? `(${rangeLabel})`
            : heatMode === 'month'
            ? `trong Tháng ${currentHeatMonth}/${currentHeatYear}`
            : `trong Năm ${currentHeatYear}`}
        </span>
        <div className="flex items-center gap-1.5">
          <span className="text-[10px] text-slate-400">Ít</span>
          <span className="w-3.5 h-3.5 rounded-[3px] bg-slate-100 border border-slate-200/60" />
          <span className="w-3.5 h-3.5 rounded-[3px] bg-teal-100" />
          <span className="w-3.5 h-3.5 rounded-[3px] bg-teal-300" />
          <span className="w-3.5 h-3.5 rounded-[3px] bg-[#008689]" />
          <span className="w-3.5 h-3.5 rounded-[3px] bg-teal-900" />
          <span className="text-[10px] text-slate-400">Nhiều</span>
        </div>
      </div>
    </div>
  );
};
