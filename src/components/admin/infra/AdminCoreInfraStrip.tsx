import React from 'react';
import { Archive, Cloud, Database, HardDrive } from 'lucide-react';
import { VmCoreInfraStatus } from '../adminTypes';
import { formatVietnameseDateTime } from '../../../utils/dateUtils';

export interface AdminCoreInfraStripProps {
  coreInfra?: VmCoreInfraStatus;
}

export const AdminCoreInfraStrip: React.FC<AdminCoreInfraStripProps> = ({ coreInfra }) => {
  const pg = coreInfra?.postgres;
  const redis = coreInfra?.redis;
  const r2 = coreInfra?.r2Storage;
  const backup = coreInfra?.latestBackup;

  const chips = [
    {
      key: 'postgres',
      icon: Database,
      label: 'PostgreSQL',
      statusText: pg ? (pg.ok ? `OK • ${pg.latencyMs}ms` : 'Mất kết nối') : 'Đang đo...',
      tone: pg
        ? pg.ok
          ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
          : 'bg-rose-50 border-rose-200 text-rose-800'
        : 'bg-slate-50 border-slate-200 text-slate-600',
    },
    {
      key: 'redis',
      icon: HardDrive,
      label: 'Redis Cache',
      statusText: redis ? (redis.ok ? `OK • ${redis.latencyMs}ms` : 'Không phản hồi') : 'Đang đo...',
      tone: redis
        ? redis.ok
          ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
          : 'bg-amber-50 border-amber-200 text-amber-800'
        : 'bg-slate-50 border-slate-200 text-slate-600',
    },
    {
      key: 'r2',
      icon: Cloud,
      label: 'Cloudflare R2',
      statusText: r2
        ? r2.configured
          ? `Đã cấu hình • ${r2.bucketName}`
          : 'Chưa cấu hình R2'
        : 'Đang kiểm tra...',
      tone: r2
        ? r2.configured
          ? 'bg-teal-50 border-teal-200 text-[#006f72]'
          : 'bg-slate-50 border-slate-200 text-slate-600'
        : 'bg-slate-50 border-slate-200 text-slate-600',
    },
    {
      key: 'backup',
      icon: Archive,
      label: 'Sao lưu DB',
      statusText: backup
        ? backup.exists
          ? `${backup.sizeMb} MB • ${backup.updatedAt ? formatVietnameseDateTime(backup.updatedAt) : backup.fileName}`
          : 'Chưa có bản sao lưu'
        : 'Đang kiểm tra...',
      tone: backup
        ? backup.exists
          ? 'bg-sky-50 border-sky-200 text-sky-800'
          : 'bg-slate-50 border-slate-200 text-slate-600'
        : 'bg-slate-50 border-slate-200 text-slate-600',
      title: backup?.exists ? backup.fileName : 'Thư mục backup chưa được mount hoặc chưa có tệp',
    },
  ];

  return (
    <div className="bg-white border border-slate-200 rounded-2xl p-3.5 shadow-sm">
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5">
        {chips.map((c) => {
          const Icon = c.icon;
          return (
            <div
              key={c.key}
              title={c.title || `${c.label}: ${c.statusText}`}
              className={`flex items-center justify-between gap-2 px-3 py-2 rounded-xl border text-xs ${c.tone}`}
            >
              <span className="inline-flex items-center gap-1.5 font-bold shrink-0">
                <Icon className="w-3.5 h-3.5 shrink-0" />
                <span>{c.label}</span>
              </span>
              <span className="font-mono text-[10.5px] font-semibold truncate tabular-nums">
                {c.statusText}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
};

export default AdminCoreInfraStrip;
