/**
 * Shared axis scaling and tick-formatting utilities for Admin SVG trend charts.
 */

export const Y_AXIS_RATIOS = [0, 0.25, 0.5, 0.75, 1] as const;

export function computeNiceYAxisMax(rawMax: number): number {
  const safeMax = Math.max(0, Number.isFinite(rawMax) ? rawMax : 0);
  if (safeMax <= 4) return 4;

  const rawStep = safeMax / 4;
  const stepMag = Math.pow(10, Math.floor(Math.log10(rawStep)));
  const niceFactors = [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10];

  for (const factor of niceFactors) {
    const candidateStep = factor * stepMag;
    if (candidateStep >= rawStep) {
      return Math.max(4, Math.ceil(candidateStep) * 4);
    }
  }

  return Math.ceil(safeMax / 4) * 4;
}

export function formatYAxisTick(value: number): string {
  const abs = Math.abs(value);
  if (abs >= 1_000_000) {
    const millions = value / 1_000_000;
    return `${Number(millions.toFixed(1)).toLocaleString('vi-VN')}M`;
  }
  if (abs >= 10_000) {
    const thousands = value / 1_000;
    return `${Number(thousands.toFixed(1)).toLocaleString('vi-VN')}k`;
  }
  return Math.round(value).toLocaleString('vi-VN');
}
