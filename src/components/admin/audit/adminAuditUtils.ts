import { SecurityAuditLog } from '../../../types';

export interface AuditLogFilterState {
  severity: 'all' | 'critical' | 'warning' | 'info';
  action: string;
  search: string;
}

export function extractAuditActions(logs: SecurityAuditLog[]): string[] {
  const unique = new Set<string>();
  for (const log of logs) {
    const act = String(log.action || '').trim();
    if (act) unique.add(act);
  }
  return Array.from(unique).sort((a, b) => a.localeCompare(b));
}

export function filterAuditLogs(
  logs: SecurityAuditLog[],
  filters: AuditLogFilterState
): SecurityAuditLog[] {
  const q = filters.search.trim().toLowerCase();
  return logs.filter((log) => {
    if (filters.severity !== 'all' && log.severity !== filters.severity) {
      return false;
    }
    if (filters.action !== 'all' && String(log.action || '') !== filters.action) {
      return false;
    }
    if (!q) return true;
    const actor = String(log.actorEmail || '').toLowerCase();
    const action = String(log.action || '').toLowerCase();
    const detail = String(log.detail || '').toLowerCase();
    return actor.includes(q) || action.includes(q) || detail.includes(q);
  });
}

function escapeCsvCell(value: unknown): string {
  const str = String(value ?? '');
  return `"${str.replace(/"/g, '""')}"`;
}

export function buildAuditLogsCsv(logs: SecurityAuditLog[]): string {
  const header = [
    'Thời gian',
    'Mức độ',
    'Hành vi (Action)',
    'Đối tượng (Actor)',
    'Chi tiết sự kiện',
  ]
    .map(escapeCsvCell)
    .join(',');

  const rows = logs.map((log) =>
    [log.timestamp, log.severity, log.action, log.actorEmail, log.detail]
      .map(escapeCsvCell)
      .join(',')
  );

  return `\uFEFF${[header, ...rows].join('\r\n')}`;
}
