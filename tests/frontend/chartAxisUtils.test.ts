import { describe, expect, it } from 'vitest';
import { computeNiceYAxisMax, formatYAxisTick } from '../../src/components/admin/chartAxisUtils';

describe('chartAxisUtils', () => {
  it('computes integer-friendly 4-interval upper bounds', () => {
    expect(computeNiceYAxisMax(0)).toBe(4);
    expect(computeNiceYAxisMax(3)).toBe(4);
    expect(computeNiceYAxisMax(7)).toBe(8);
    expect(computeNiceYAxisMax(155)).toBe(160);
    expect(computeNiceYAxisMax(290)).toBe(320);
    expect(computeNiceYAxisMax(1_500_000)).toBe(1_600_000);
  });

  it('formats small, thousand, and million Y-axis ticks cleanly', () => {
    expect(formatYAxisTick(0)).toBe('0');
    expect(formatYAxisTick(80)).toBe('80');
    expect(formatYAxisTick(2000)).toBe('2.000');
    expect(formatYAxisTick(15000)).toBe('15k');
    expect(formatYAxisTick(1600000)).toBe('1,6M');
  });
});
