import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { VerticalBarChartCard } from '../../src/components/admin/charts/MiniBarCharts';
import {
  formatCompactTokens,
  formatDomainLabel,
  formatLatencySec,
  formatRouterMode,
  RESOLUTION_STATUS_VI,
} from '../../src/components/admin/quanta/quantaLabels';

describe('KT-5A VerticalBarChartCard & Quanta Observatory labels', () => {
  it('displays latest summary badge without summing percentages', () => {
    const html = renderToStaticMarkup(
      React.createElement(VerticalBarChartCard, {
        title: 'Độ chính xác Quanta (%)',
        data: [
          { label: 'v1.0', value: 88.89, color: '#94a3b8' },
          { label: 'v2.0', value: 94.44, color: '#94a3b8' },
          { label: 'v2.1', value: 96.67, color: '#94a3b8' },
          { label: 'v3.4', value: 98.0, color: '#008689' },
        ],
        valueFormatter: (v: number) => `${v}%`,
        summaryMode: 'latest',
        summaryText: '98.0% (+9.1%)',
      })
    );
    expect(html).toContain('98.0% (+9.1%)');
    expect(html).not.toContain('377.5%');
    expect(html).not.toContain('378%');
  });

  it('hides summary badge when summaryMode is none', () => {
    const html = renderToStaticMarkup(
      React.createElement(VerticalBarChartCard, {
        title: 'Test Chart',
        data: [
          { label: 'A', value: 50, color: '#008689' },
          { label: 'B', value: 60, color: '#008689' },
        ],
        valueFormatter: (v: number) => `${v}%`,
        summaryMode: 'none',
      })
    );
    expect(html).not.toContain('110%');
  });

  it('keeps default sum mode backward compatible', () => {
    const html = renderToStaticMarkup(
      React.createElement(VerticalBarChartCard, {
        title: 'Counts',
        data: [
          { label: 'A', value: 12, color: '#008689' },
          { label: 'B', value: 18, color: '#008689' },
        ],
      })
    );
    expect(html).toContain('30');
  });

  it('formats Vietnamese labels, tokens, and latency cleanly', () => {
    expect(RESOLUTION_STATUS_VI.OPEN).toBe('Chờ xử lý');
    expect(RESOLUTION_STATUS_VI.FROZEN_GATE).toBe('Đã đưa vào bộ kiểm thử');
    expect(RESOLUTION_STATUS_VI.FIXED).toBe('Đã khắc phục');
    expect(RESOLUTION_STATUS_VI.IGNORED).toBe('Bỏ qua');
    expect(formatDomainLabel('docs_generate')).toBe('Giáo trình & Sinh đề');
    expect(formatRouterMode('semantic_e5')).toBe('Định tuyến ngữ nghĩa');
    expect(formatRouterMode('lexical_fallback')).toBe('Dự phòng từ khóa');
    expect(formatRouterMode('fallback_all')).toBe('Tải toàn bộ công cụ');
    expect(formatRouterMode('casual_bypass')).toBe('Hội thoại xã giao');
    expect(formatCompactTokens(9486925)).toBe('9.49M');
    expect(formatCompactTokens(71200)).toBe('71.2K');
    expect(formatLatencySec(7613)).toBe('7.61s');
    expect(formatLatencySec(420)).toBe('420 ms');
  });
});
