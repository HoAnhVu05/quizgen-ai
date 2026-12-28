import React from 'react';
import type { ScreenId } from '../../types';

export type SkeletonVariant =
  | 'dashboard'
  | 'qgroup'
  | 'forum'
  | 'upload'
  | 'generate'
  | 'review'
  | 'bank'
  | 'support';

export function resolveSkeletonVariant(screen?: ScreenId | 'student'): SkeletonVariant {
  if (!screen || screen === 'dashboard' || screen === 'admin_portal' || screen === 'student') {
    return 'dashboard';
  }
  if (
    screen === 'qgroup' ||
    screen === 'forum' ||
    screen === 'upload' ||
    screen === 'generate' ||
    screen === 'review' ||
    screen === 'bank' ||
    screen === 'support'
  ) {
    return screen;
  }
  return 'dashboard';
}

const Shimmer: React.FC<{ className?: string }> = ({ className = '' }) => (
  <div aria-hidden="true" className={`animate-pulse rounded-lg bg-slate-200/80 ${className}`} />
);

const KpiCard: React.FC = () => (
  <div className="bg-white border border-slate-200 rounded-2xl p-4 space-y-3">
    <div className="flex items-center gap-3">
      <Shimmer className="w-10 h-10 rounded-xl shrink-0" />
      <div className="flex-1 space-y-2">
        <Shimmer className="h-3.5 w-2/3" />
        <Shimmer className="h-3 w-1/3" />
      </div>
    </div>
    <Shimmer className="h-3 w-1/2" />
  </div>
);

const TableShell: React.FC<{ rows?: number; cols?: number }> = ({ rows = 5, cols = 4 }) => (
  <div className="bg-white border border-slate-200 rounded-2xl overflow-hidden">
    <div className="bg-slate-50 px-4 py-2.5 border-b border-slate-200 flex gap-4">
      {Array.from({ length: cols }).map((_, i) => (
        <Shimmer key={i} className={`h-3 ${i === 0 ? 'flex-[2]' : 'flex-1'}`} />
      ))}
    </div>
    {Array.from({ length: rows }).map((_, r) => (
      <div key={r} className="flex items-center gap-4 px-4 py-3 border-b border-slate-100 last:border-b-0">
        {Array.from({ length: cols }).map((_, c) => (
          <Shimmer key={c} className={`h-3.5 ${c === 0 ? 'flex-[2]' : 'flex-1'}`} />
        ))}
      </div>
    ))}
  </div>
);

export const DashboardVariantSkeleton: React.FC = () => (
  <div className="flex-1 p-5 sm:p-6 space-y-4 overflow-y-auto">
    <div className="flex items-center justify-between gap-4">
      <Shimmer className="h-8 w-56 rounded-xl" />
      <Shimmer className="h-9 w-36 rounded-xl" />
    </div>
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
      <KpiCard />
      <KpiCard />
      <KpiCard />
      <KpiCard />
    </div>
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
      <div className="lg:col-span-8 bg-white border border-slate-200 rounded-2xl p-5 space-y-3">
        <Shimmer className="h-4 w-48" />
        <Shimmer className="h-44 w-full rounded-xl" />
      </div>
      <div className="lg:col-span-4 bg-white border border-slate-200 rounded-2xl p-5 space-y-3">
        <Shimmer className="h-4 w-36" />
        <Shimmer className="h-44 w-full rounded-xl" />
      </div>
    </div>
    <TableShell rows={4} cols={4} />
  </div>
);

export const QGroupVariantSkeleton: React.FC = () => (
  <div className="flex-1 flex h-full overflow-hidden bg-white">
    <div className="hidden md:flex w-72 border-r border-slate-200 flex-col p-4 space-y-3 shrink-0 bg-slate-50/50">
      <Shimmer className="h-9 w-full rounded-xl" />
      <div className="flex gap-1.5">
        <Shimmer className="h-6 flex-1 rounded-lg" />
        <Shimmer className="h-6 flex-1 rounded-lg" />
        <Shimmer className="h-6 flex-1 rounded-lg" />
      </div>
      <div className="space-y-2.5 pt-2">
        {Array.from({ length: 6 }).map((_, i) => (
          <div key={i} className="flex items-center gap-3 p-2 rounded-xl">
            <Shimmer className="w-9 h-9 rounded-xl shrink-0" />
            <div className="flex-1 space-y-1.5">
              <Shimmer className="h-3 w-3/4" />
              <Shimmer className="h-2.5 w-1/2" />
            </div>
          </div>
        ))}
      </div>
    </div>
    <div className="flex-1 flex flex-col h-full">
      <div className="h-14 border-b border-slate-200 px-5 flex items-center justify-between shrink-0">
        <div className="flex items-center gap-3">
          <Shimmer className="w-8 h-8 rounded-lg" />
          <div className="space-y-1.5">
            <Shimmer className="h-3.5 w-36" />
            <Shimmer className="h-2.5 w-24" />
          </div>
        </div>
        <div className="flex gap-2">
          <Shimmer className="w-8 h-8 rounded-lg" />
          <Shimmer className="w-8 h-8 rounded-lg" />
        </div>
      </div>
      <div className="flex-1 p-5 space-y-4 overflow-hidden">
        <div className="flex items-start gap-2.5 max-w-md">
          <Shimmer className="w-8 h-8 rounded-full shrink-0" />
          <Shimmer className="h-14 flex-1 rounded-2xl" />
        </div>
        <div className="flex items-start gap-2.5 max-w-sm ml-auto justify-end">
          <Shimmer className="h-12 w-64 rounded-2xl bg-[#008689]/15" />
        </div>
        <div className="flex items-start gap-2.5 max-w-lg">
          <Shimmer className="w-8 h-8 rounded-full shrink-0" />
          <Shimmer className="h-20 flex-1 rounded-2xl" />
        </div>
        <div className="flex items-start gap-2.5 max-w-sm ml-auto justify-end">
          <Shimmer className="h-10 w-48 rounded-2xl bg-[#008689]/15" />
        </div>
      </div>
      <div className="border-t border-slate-200 p-3.5 shrink-0">
        <Shimmer className="h-11 w-full rounded-xl" />
      </div>
    </div>
  </div>
);

export const ForumVariantSkeleton: React.FC = () => (
  <div className="flex-1 p-5 sm:p-6 overflow-y-auto">
    <div className="max-w-3xl mx-auto space-y-4">
      <div className="flex flex-wrap items-center gap-2.5">
        <Shimmer className="h-10 flex-1 min-w-[200px] rounded-xl" />
        <Shimmer className="h-10 w-32 rounded-xl" />
      </div>
      <div className="flex gap-2">
        <Shimmer className="h-7 w-20 rounded-full" />
        <Shimmer className="h-7 w-24 rounded-full" />
        <Shimmer className="h-7 w-20 rounded-full" />
        <Shimmer className="h-7 w-28 rounded-full" />
      </div>
      {Array.from({ length: 3 }).map((_, i) => (
        <div key={i} className="bg-white border border-slate-200 rounded-2xl p-5 space-y-3">
          <div className="flex items-center gap-3">
            <Shimmer className="w-9 h-9 rounded-full shrink-0" />
            <div className="space-y-1.5 flex-1">
              <Shimmer className="h-3.5 w-40" />
              <Shimmer className="h-2.5 w-24" />
            </div>
          </div>
          <Shimmer className="h-4 w-3/4" />
          <Shimmer className="h-3 w-full" />
          <Shimmer className="h-3 w-11/12" />
          <Shimmer className="h-3 w-2/3" />
          <div className="flex gap-4 pt-2 border-t border-slate-100">
            <Shimmer className="h-5 w-14 rounded-lg" />
            <Shimmer className="h-5 w-14 rounded-lg" />
            <Shimmer className="h-5 w-14 rounded-lg" />
          </div>
        </div>
      ))}
    </div>
  </div>
);

export const UploadVariantSkeleton: React.FC = () => (
  <div className="flex-1 p-5 sm:p-6 space-y-4 overflow-y-auto">
    <div className="flex gap-2">
      <Shimmer className="h-9 w-36 rounded-xl" />
      <Shimmer className="h-9 w-36 rounded-xl" />
      <Shimmer className="h-9 w-36 rounded-xl" />
    </div>
    <div className="bg-white border-2 border-dashed border-slate-200 rounded-2xl p-10 flex flex-col items-center gap-3">
      <Shimmer className="w-12 h-12 rounded-2xl" />
      <Shimmer className="h-4 w-56" />
      <Shimmer className="h-3 w-40" />
    </div>
    <TableShell rows={5} cols={4} />
  </div>
);

export const GenerateVariantSkeleton: React.FC = () => (
  <div className="flex-1 p-5 sm:p-6 overflow-y-auto">
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
      <div className="lg:col-span-7 space-y-4">
        <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-3">
          <Shimmer className="h-5 w-48" />
          <Shimmer className="h-10 w-full rounded-xl" />
        </div>
        <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-2.5">
          <Shimmer className="h-4 w-40" />
          {Array.from({ length: 5 }).map((_, i) => (
            <Shimmer key={i} className="h-10 w-full rounded-xl" />
          ))}
        </div>
      </div>
      <div className="lg:col-span-5">
        <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-4">
          <Shimmer className="h-5 w-52" />
          <Shimmer className="h-28 w-full rounded-xl" />
          <div className="grid grid-cols-2 gap-3">
            <Shimmer className="h-14 rounded-xl" />
            <Shimmer className="h-14 rounded-xl" />
          </div>
          <Shimmer className="h-11 w-full rounded-xl bg-[#008689]/20" />
        </div>
      </div>
    </div>
  </div>
);

export const ReviewVariantSkeleton: React.FC = () => (
  <div className="flex-1 p-5 sm:p-6 space-y-4 overflow-y-auto">
    <div className="bg-white border border-slate-200 rounded-2xl p-4 space-y-2">
      <div className="flex justify-between">
        <Shimmer className="h-4 w-48" />
        <Shimmer className="h-4 w-24" />
      </div>
      <Shimmer className="h-2.5 w-full rounded-full" />
    </div>
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
      <div className="lg:col-span-4 space-y-2.5">
        {Array.from({ length: 6 }).map((_, i) => (
          <Shimmer key={i} className="h-14 w-full rounded-xl" />
        ))}
      </div>
      <div className="lg:col-span-8 bg-white border border-slate-200 rounded-2xl p-5 space-y-4">
        <Shimmer className="h-5 w-2/3" />
        <Shimmer className="h-4 w-full" />
        <Shimmer className="h-4 w-5/6" />
        <div className="space-y-2.5 pt-2">
          <Shimmer className="h-11 w-full rounded-xl" />
          <Shimmer className="h-11 w-full rounded-xl" />
          <Shimmer className="h-11 w-full rounded-xl" />
          <Shimmer className="h-11 w-full rounded-xl" />
        </div>
      </div>
    </div>
  </div>
);

export const BankVariantSkeleton: React.FC = () => (
  <div className="flex-1 p-5 sm:p-6 space-y-4 overflow-y-auto">
    <div className="bg-white border border-slate-200 rounded-2xl p-3.5 flex flex-wrap gap-2.5 items-center justify-between">
      <div className="flex gap-2">
        <Shimmer className="h-9 w-28 rounded-xl" />
        <Shimmer className="h-9 w-28 rounded-xl" />
        <Shimmer className="h-9 w-28 rounded-xl" />
      </div>
      <Shimmer className="h-9 w-36 rounded-xl bg-[#008689]/20" />
    </div>
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
      <div className="lg:col-span-8 bg-white border border-slate-200 rounded-2xl p-8 space-y-4 max-w-3xl w-full mx-auto">
        <Shimmer className="h-5 w-48 mx-auto" />
        <Shimmer className="h-3.5 w-64 mx-auto" />
        <div className="space-y-3 pt-4">
          {Array.from({ length: 6 }).map((_, i) => (
            <Shimmer key={i} className="h-12 w-full rounded-xl" />
          ))}
        </div>
      </div>
      <div className="lg:col-span-4 bg-white border border-slate-200 rounded-2xl p-5 space-y-3">
        <Shimmer className="h-5 w-40" />
        <Shimmer className="h-36 w-full rounded-xl" />
        <Shimmer className="h-10 w-full rounded-xl" />
        <Shimmer className="h-10 w-full rounded-xl" />
      </div>
    </div>
  </div>
);

export const SupportVariantSkeleton: React.FC = () => (
  <div className="flex-1 p-5 sm:p-6 space-y-4 overflow-y-auto">
    <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-2">
      <Shimmer className="h-6 w-56 rounded-lg" />
      <Shimmer className="h-3.5 w-80" />
    </div>
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
      <div className="lg:col-span-5 bg-white border border-slate-200 rounded-2xl p-5 space-y-3">
        <Shimmer className="h-5 w-40" />
        <Shimmer className="h-10 w-full rounded-xl" />
        <Shimmer className="h-10 w-full rounded-xl" />
        <Shimmer className="h-24 w-full rounded-xl" />
        <Shimmer className="h-10 w-full rounded-xl bg-[#008689]/20" />
      </div>
      <div className="lg:col-span-7 space-y-3">
        {Array.from({ length: 4 }).map((_, i) => (
          <KpiCard key={i} />
        ))}
      </div>
    </div>
  </div>
);
