import React, { useEffect, useRef, useState } from 'react';
import { BloomRatioPct, DEFAULT_BLOOM_RATIO_PCT } from '../../types/examBlueprint';
import { BloomDistribution } from './aigenTypes';

const BLOOM_LEVELS = [
  { key: 'nhanBiet' as const, label: 'Mức 1: Nhận biết', short: 'Nhận biết (%)', accent: 'accent-sky-600', badge: 'bg-sky-50 text-sky-800 border-sky-200' },
  { key: 'thongHieu' as const, label: 'Mức 2: Thông hiểu', short: 'Thông hiểu (%)', accent: 'accent-teal-600', badge: 'bg-teal-50 text-[#006d70] border-teal-200' },
  { key: 'vanDung' as const, label: 'Mức 3: Vận dụng', short: 'Vận dụng (%)', accent: 'accent-amber-600', badge: 'bg-amber-50 text-amber-800 border-amber-200' },
  { key: 'phanTich' as const, label: 'Mức 4: Phân tích', short: 'Phân tích (%)', accent: 'accent-indigo-600', badge: 'bg-indigo-50 text-indigo-800 border-indigo-200' },
];

interface BloomRatioEditorProps {
  mode: 'single' | 'blueprint';
  inputMode?: 'slider' | 'percent';
  onInputModeChange?: (mode: 'slider' | 'percent') => void;
  bloomDistribution: BloomDistribution;
  onBloomDistributionChange: (dist: BloomDistribution) => void;
  totalQuestions: number;
  blueprintTotal?: number;
  defaultBloomRatio?: BloomRatioPct;
  onDefaultBloomRatioChange?: (ratio: BloomRatioPct) => void;
  aggregateCounts?: BloomDistribution;
  aggregatePercentages?: BloomRatioPct;
  aggregateTotal?: number;
}

export const BloomRatioEditor: React.FC<BloomRatioEditorProps> = ({
  mode,
  inputMode: controlledInputMode,
  onInputModeChange,
  bloomDistribution,
  onBloomDistributionChange,
  totalQuestions,
  blueprintTotal = 0,
  defaultBloomRatio = DEFAULT_BLOOM_RATIO_PCT,
  onDefaultBloomRatioChange,
  aggregateCounts,
  aggregatePercentages,
  aggregateTotal = 0,
}) => {
  const isBp = mode === 'blueprint';
  const [internalInputMode, setInternalInputMode] = useState<'slider' | 'percent'>('slider');
  const inputMode = controlledInputMode ?? internalInputMode;
  const setInputMode = (next: 'slider' | 'percent' | ((prev: 'slider' | 'percent') => 'slider' | 'percent')) => {
    const val = typeof next === 'function' ? next(inputMode) : next;
    if (onInputModeChange) onInputModeChange(val);
    else setInternalInputMode(val);
  };
  const [singlePercentRatio, setSinglePercentRatio] = useState<BloomRatioPct>({ nhanBiet: 40, thongHieu: 40, vanDung: 20, phanTich: 0 });
  const [singleTotalTarget, setSingleTotalTarget] = useState<number>(totalQuestions || 20);
  const [sliderCounts, setSliderCounts] = useState<BloomDistribution>({
    nhanBiet: aggregateCounts?.nhanBiet || 0,
    thongHieu: aggregateCounts?.thongHieu || 0,
    vanDung: aggregateCounts?.vanDung || 0,
    phanTich: aggregateCounts?.phanTich || 0,
  });

  const skipNextPctSyncRef = useRef(false);
  const skipNextSliderSyncRef = useRef(false);
  const prevBpTotalRef = useRef(blueprintTotal);

  useEffect(() => {
    if (isBp || skipNextPctSyncRef.current) {
      skipNextPctSyncRef.current = false;
      return;
    }
    if (totalQuestions > 0) {
      setSingleTotalTarget(totalQuestions);
      const nb = Math.round((bloomDistribution.nhanBiet / totalQuestions) * 100);
      const th = Math.round((bloomDistribution.thongHieu / totalQuestions) * 100);
      const vd = Math.round((bloomDistribution.vanDung / totalQuestions) * 100);
      setSinglePercentRatio({ nhanBiet: nb, thongHieu: th, vanDung: vd, phanTich: Math.max(0, 100 - nb - th - vd) });
    }
  }, [isBp, totalQuestions, bloomDistribution.nhanBiet, bloomDistribution.thongHieu, bloomDistribution.vanDung, bloomDistribution.phanTich]);

  useEffect(() => {
    if (!isBp) return;
    const totalChanged = prevBpTotalRef.current !== blueprintTotal;
    prevBpTotalRef.current = blueprintTotal;
    if (skipNextSliderSyncRef.current && !totalChanged) {
      skipNextSliderSyncRef.current = false;
      return;
    }
    if (aggregateCounts) setSliderCounts({ ...aggregateCounts });
  }, [
    isBp,
    blueprintTotal,
    defaultBloomRatio.nhanBiet,
    defaultBloomRatio.thongHieu,
    defaultBloomRatio.vanDung,
    defaultBloomRatio.phanTich,
    aggregateCounts?.nhanBiet,
    aggregateCounts?.thongHieu,
    aggregateCounts?.vanDung,
    aggregateCounts?.phanTich,
  ]);

  const applySinglePercentToCounts = (targetTotal: number, pcts: BloomRatioPct) => {
    const safeTotal = Math.max(1, Math.min(80, Number.isFinite(targetTotal) ? Math.round(targetTotal) : 20));
    setSingleTotalTarget(safeTotal);
    setSinglePercentRatio(pcts);
    const keys: (keyof BloomRatioPct)[] = ['nhanBiet', 'thongHieu', 'vanDung', 'phanTich'];
    const nonZero = keys.filter((k) => Math.max(0, Number(pcts[k] || 0)) > 0);
    const sumPct = nonZero.reduce((acc, k) => acc + Math.max(0, Number(pcts[k] || 0)), 0) || 100;
    const raw: Record<keyof BloomRatioPct, number> = {
      nhanBiet: (Math.max(0, Number(pcts.nhanBiet || 0)) / sumPct) * safeTotal,
      thongHieu: (Math.max(0, Number(pcts.thongHieu || 0)) / sumPct) * safeTotal,
      vanDung: (Math.max(0, Number(pcts.vanDung || 0)) / sumPct) * safeTotal,
      phanTich: (Math.max(0, Number(pcts.phanTich || 0)) / sumPct) * safeTotal,
    };
    const floored: BloomDistribution = {
      nhanBiet: pcts.nhanBiet > 0 ? Math.floor(raw.nhanBiet) : 0,
      thongHieu: pcts.thongHieu > 0 ? Math.floor(raw.thongHieu) : 0,
      vanDung: pcts.vanDung > 0 ? Math.floor(raw.vanDung) : 0,
      phanTich: pcts.phanTich > 0 ? Math.floor(raw.phanTich) : 0,
    };
    let rem = safeTotal - (floored.nhanBiet + floored.thongHieu + floored.vanDung + floored.phanTich);
    const sorted = [...(nonZero.length > 0 ? nonZero : keys)].sort((a, b) => (raw[b] - floored[b]) - (raw[a] - floored[a]));
    for (let pass = 0; pass < safeTotal && rem > 0; pass++) {
      for (const k of sorted) {
        if (rem <= 0) break;
        floored[k] += 1;
        rem -= 1;
      }
    }
    skipNextPctSyncRef.current = true;
    onBloomDistributionChange(floored);
  };

  const applyCountsToDefaultRatio = (next: BloomDistribution) => {
    skipNextSliderSyncRef.current = true;
    setSliderCounts(next);
    if (!onDefaultBloomRatioChange) return;
    const sum = next.nhanBiet + next.thongHieu + next.vanDung + next.phanTich;
    if (sum <= 0) return;
    const nb = Math.round((next.nhanBiet / sum) * 100);
    const th = Math.round((next.thongHieu / sum) * 100);
    const vd = Math.round((next.vanDung / sum) * 100);
    onDefaultBloomRatioChange({ nhanBiet: nb, thongHieu: th, vanDung: vd, phanTich: Math.max(0, 100 - nb - th - vd) });
  };

  const sliderSum = sliderCounts.nhanBiet + sliderCounts.thongHieu + sliderCounts.vanDung + sliderCounts.phanTich;

  return (
    <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 space-y-3">
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <span className="text-xs font-bold text-slate-800">
          {isBp ? 'Phân bổ Bloom mặc định cho đề Blueprint:' : 'Phân bổ mức độ nhận thức Bloom:'}
        </span>
        <div className="flex items-center gap-2">
          <button
            type="button"
            data-testid={isBp ? 'aigen-config-bloom-input-mode-btn' : 'aigen-config-single-bloom-mode-btn'}
            onClick={() => setInputMode((prev) => (prev === 'slider' ? 'percent' : 'slider'))}
            className="px-2.5 py-1 rounded-xl bg-white border border-slate-200 hover:border-[#008689] text-[11px] font-bold text-[#008689] transition-colors cursor-pointer"
          >
            {inputMode === 'slider' ? 'Chuyển nhập %' : 'Chuyển thanh kéo'}
          </button>
          <button
            type="button"
            data-testid={isBp ? 'aigen-config-default-bloom-preset-btn' : 'aigen-config-single-bloom-preset-btn'}
            onClick={() => {
              const std = { nhanBiet: 30, thongHieu: 40, vanDung: 20, phanTich: 10 };
              if (isBp) onDefaultBloomRatioChange?.(std);
              else applySinglePercentToCounts(singleTotalTarget || 20, std);
            }}
            className="px-2.5 py-1 rounded-xl text-[11px] font-semibold text-slate-700 hover:text-[#008689] hover:bg-teal-50 cursor-pointer"
          >
            Chuẩn 30/40/20/10
          </button>
        </div>
      </div>

      {inputMode === 'slider' ? (
        <div className="bg-white border border-slate-200 rounded-xl p-3 space-y-2.5">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-4 gap-y-3">
            {BLOOM_LEVELS.map(({ key, label, accent, badge }) => {
              const count = isBp ? sliderCounts[key] : bloomDistribution[key];
              const pct = isBp
                ? defaultBloomRatio[key]
                : totalQuestions > 0
                ? Math.round((bloomDistribution[key] / totalQuestions) * 100)
                : 0;
              return (
                <div key={key} className="space-y-1.5">
                  <div className="flex justify-between items-center text-xs">
                    <span className="font-semibold text-slate-700">{label}</span>
                    <span className={`font-mono font-bold px-2 py-0.5 rounded-md border text-xs ${badge}`}>
                      {count} câu ({pct}%)
                    </span>
                  </div>
                  <input
                    data-testid={isBp ? `aigen-config-blueprint-bloom-${key.toLowerCase()}-slider` : `aigen-config-bloom-${key.toLowerCase()}-slider`}
                    type="range"
                    min="0"
                    max={isBp ? Math.max(10, blueprintTotal || 40) : 20}
                    value={count}
                    onChange={(e) => {
                      const val = Math.max(0, parseInt(e.target.value, 10) || 0);
                      if (isBp) applyCountsToDefaultRatio({ ...sliderCounts, [key]: val });
                      else onBloomDistributionChange({ ...bloomDistribution, [key]: val });
                    }}
                    className={`w-full h-1.5 bg-slate-200 rounded-lg appearance-none cursor-pointer ${accent}`}
                  />
                </div>
              );
            })}
          </div>
          {isBp && blueprintTotal > 0 && sliderSum !== blueprintTotal && aggregateCounts && (
            <div className="flex items-center justify-between gap-2 pt-2 border-t border-slate-100 text-xs text-amber-800">
              <span>Tổng thanh kéo đang là <strong>{sliderSum}/{blueprintTotal}</strong> câu (tự quy đổi theo %).</span>
              <button
                type="button"
                data-testid="aigen-config-blueprint-bloom-fit-btn"
                onClick={() => setSliderCounts({ ...aggregateCounts })}
                className="px-2.5 py-1 rounded-xl bg-amber-50 hover:bg-amber-100 border border-amber-200 text-[11px] font-bold shrink-0 cursor-pointer"
              >
                Khớp {blueprintTotal} câu
              </button>
            </div>
          )}
        </div>
      ) : (
        <div className="space-y-2">
          <div className={`grid grid-cols-2 gap-2 ${isBp ? 'sm:grid-cols-4' : 'sm:grid-cols-5'}`}>
            {!isBp && (
              <div className="bg-white border border-teal-200 rounded-xl p-2">
                <label className="block text-xs font-bold text-[#008689] mb-1">Tổng câu</label>
                <input
                  data-testid="aigen-config-single-bloom-total-input"
                  type="number"
                  min={1}
                  max={80}
                  value={singleTotalTarget}
                  onChange={(e) => applySinglePercentToCounts(Math.max(1, Math.min(80, Number(e.target.value) || 1)), singlePercentRatio)}
                  className="w-full py-1.5 px-2 rounded-lg border border-teal-300 text-[11px] font-mono font-bold text-slate-900 focus:outline-none focus:border-[#008689]"
                />
              </div>
            )}
            {BLOOM_LEVELS.map(({ key, short }) => (
              <div key={key} className="bg-white border border-slate-200 rounded-xl p-2">
                <label className="block text-xs font-semibold text-slate-600 mb-1">{short}</label>
                <input
                  data-testid={isBp ? `aigen-config-default-bloom-${key.toLowerCase()}-input` : `aigen-config-single-bloom-pct-${key.toLowerCase()}-input`}
                  type="number"
                  min={0}
                  max={100}
                  step={5}
                  value={isBp ? defaultBloomRatio[key] : singlePercentRatio[key]}
                  onChange={(e) => {
                    const v = Math.max(0, Math.min(100, Number(e.target.value) || 0));
                    if (isBp) onDefaultBloomRatioChange?.({ ...defaultBloomRatio, [key]: v });
                    else applySinglePercentToCounts(singleTotalTarget, { ...singlePercentRatio, [key]: v });
                  }}
                  className="w-full py-1.5 px-2 rounded-lg border border-slate-300 text-[11px] font-mono font-bold text-slate-900 focus:outline-none focus:border-[#008689]"
                />
              </div>
            ))}
          </div>
        </div>
      )}

      {(isBp || inputMode === 'percent') && (
        <div className="text-xs text-slate-600 flex items-center justify-between gap-2 flex-wrap">
          <span>{isBp ? `Tổng hợp Bloom toàn đề (${aggregateTotal} câu):` : `Quy đổi thực tế (${totalQuestions} câu):`}</span>
          <span className="font-mono font-bold text-[#008689]">
            {isBp && aggregateCounts && aggregatePercentages
              ? `NB ${aggregateCounts.nhanBiet} (${aggregatePercentages.nhanBiet}%) · TH ${aggregateCounts.thongHieu} (${aggregatePercentages.thongHieu}%) · VD ${aggregateCounts.vanDung} (${aggregatePercentages.vanDung}%) · PT ${aggregateCounts.phanTich} (${aggregatePercentages.phanTich}%)`
              : `NB ${bloomDistribution.nhanBiet} · TH ${bloomDistribution.thongHieu} · VD ${bloomDistribution.vanDung} · PT ${bloomDistribution.phanTich}`}
          </span>
        </div>
      )}

      {!isBp && totalQuestions > 40 && (
        <div className="p-2.5 rounded-xl bg-teal-50/70 border border-teal-200 text-xs text-teal-900">
          Sinh đề quy mô lớn (<strong>{totalQuestions}/80 câu</strong>): hệ thống tự chia thành từng đợt nhỏ (≤12 câu/lượt) để đảm bảo ổn định chất lượng.
        </div>
      )}
    </div>
  );
};
