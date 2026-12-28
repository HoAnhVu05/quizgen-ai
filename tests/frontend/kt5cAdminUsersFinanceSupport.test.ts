import fs from 'node:fs';
import path from 'node:path';
import { describe, expect, it } from 'vitest';
import { computeAdminUsersAnalytics } from '../../src/components/admin/users/adminUsersAnalytics';
import {
  buildAuditLogsCsv,
  extractAuditActions,
  filterAuditLogs,
} from '../../src/components/admin/audit/adminAuditUtils';
import type { SecurityAuditLog, UserProfile } from '../../src/types';

function collectTsxFiles(dir: string): string[] {
  const results: string[] = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) results.push(...collectTsxFiles(full));
    else if (entry.isFile() && entry.name.endsWith('.tsx')) results.push(full);
  }
  return results;
}

describe('KT-5C Admin Users, Audit, Finance & Cleanup', () => {
  it('computes all 4 roles separately without merging student into lecturer', () => {
    const users = [
      { id: '1', role: 'lecturer', status: 'active', planTier: 'PRO_MONTH' },
      { id: '2', role: 'student', status: 'active', planTier: 'FREE' },
      { id: '3', role: 'student', status: 'locked', planTier: 'FREE' },
      { id: '4', role: 'head_of_department', status: 'active', planTier: 'PRO_YEAR' },
      { id: '5', role: 'admin', status: 'active', planTier: 'ENTERPRISE' },
      { id: '6', role: 'student', status: 'deleted', planTier: 'PRO_MONTH' },
    ] as unknown as UserProfile[];

    const res = computeAdminUsersAnalytics(users);
    expect(res.roleCounts).toEqual({
      lecturer: 1,
      student: 2,
      head_of_department: 1,
      admin: 1,
    });
    expect(res.activeCnt).toBe(4);
    expect(res.lockedCnt).toBe(1);
    expect(res.tierCounts).toEqual({
      FREE: 2,
      PRO_MONTH: 1,
      PRO_YEAR: 1,
      ENTERPRISE: 1,
    });
  });

  it('filters audit logs by severity, action, and search query, and builds BOM CSV', () => {
    const logs: SecurityAuditLog[] = [
      {
        id: 'a1',
        timestamp: '2026-12-28T10:00:00Z',
        severity: 'critical',
        action: 'USER_LOCKED',
        actorEmail: 'admin@uth.edu.vn',
        detail: 'Khóa tài khoản "vi phạm"',
      },
      {
        id: 'a2',
        timestamp: '2026-12-28T11:00:00Z',
        severity: 'info',
        action: 'PLAN_UPDATED',
        actorEmail: 'finance@uth.edu.vn',
        detail: 'Cập nhật giá gói PRO, áp dụng ngay',
      },
    ];

    expect(extractAuditActions(logs)).toEqual(['PLAN_UPDATED', 'USER_LOCKED']);
    expect(
      filterAuditLogs(logs, { severity: 'critical', action: 'all', search: 'vi phạm' })
    ).toHaveLength(1);
    expect(
      filterAuditLogs(logs, { severity: 'all', action: 'PLAN_UPDATED', search: 'finance@' })
    ).toHaveLength(1);
    expect(
      filterAuditLogs(logs, { severity: 'all', action: 'USER_LOCKED', search: 'finance@' })
    ).toHaveLength(0);

    const csv = buildAuditLogsCsv(logs);
    expect(csv.startsWith('\uFEFF')).toBe(true);
    expect(csv).toContain('"USER_LOCKED"');
    expect(csv).toContain('"Khóa tài khoản ""vi phạm"""');
    expect(csv).toContain('"Cập nhật giá gói PRO, áp dụng ngay"');
  });

  it('restructures AdminPaymentsTab into 3 sub-views without duplicate chart components', () => {
    const paymentsTab = fs.readFileSync(
      path.resolve('src/components/admin/AdminPaymentsTab.tsx'),
      'utf8'
    );
    expect(paymentsTab).toContain('admin-payments-view-orders-btn');
    expect(paymentsTab).toContain('admin-payments-view-plans-btn');
    expect(paymentsTab).toContain('admin-payments-view-vat-btn');
    expect(paymentsTab).toContain('AdminPaymentsOverviewSection');
    expect(paymentsTab).toContain('AdminVouchersPanel');
    expect(paymentsTab).toContain('AdminVatReportPanel');
    expect(paymentsTab).not.toContain('AdminPaymentsAnalyticsRow');
    expect(paymentsTab).not.toContain('AdminRevenueBreakdown');
    expect(paymentsTab).not.toContain('AdminFinancePowerPanel');
  });

  it('removes redundant /admin/services/health call from AdminRbacTab', () => {
    const rbacTab = fs.readFileSync(
      path.resolve('src/components/admin/AdminRbacTab.tsx'),
      'utf8'
    );
    expect(rbacTab).not.toContain('/admin/services/health');
    expect(rbacTab).toContain('admin-rbac-search-input');
    expect(rbacTab).toContain('admin-rbac-category-select');
  });

  it('keeps zero legacy .db or ChromaDB labels inside src/components/admin TSX files', () => {
    const adminDir = path.resolve('src/components/admin');
    const files = collectTsxFiles(adminDir);
    const hits: string[] = [];
    for (const file of files) {
      const content = fs.readFileSync(file, 'utf8');
      if (/\.db\b|ChromaDB/.test(content)) {
        hits.push(path.relative(process.cwd(), file));
      }
    }
    expect(hits).toEqual([]);
  });
});
