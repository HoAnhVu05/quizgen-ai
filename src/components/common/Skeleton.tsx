import React from 'react';

export const SkeletonBlock: React.FC<{ className?: string }> = ({ className = '' }) => (
  <div
    aria-hidden="true"
    className={`animate-pulse rounded-lg bg-slate-200/80 ${className}`}
  />
);

export const SkeletonCard: React.FC<{ lines?: number; className?: string }> = ({
  lines = 3,
  className = '',
}) => (
  <div className={`bg-white border border-slate-200 rounded-2xl p-4 space-y-3 ${className}`}>
    <div className="flex items-center gap-3">
      <SkeletonBlock className="w-10 h-10 rounded-xl shrink-0" />
      <div className="flex-1 space-y-2">
        <SkeletonBlock className="h-3.5 w-2/3" />
        <SkeletonBlock className="h-3 w-1/3" />
      </div>
    </div>
    {Array.from({ length: Math.max(0, lines - 1) }).map((_, i) => (
      <SkeletonBlock key={i} className={`h-3 ${i === lines - 2 ? 'w-1/2' : 'w-full'}`} />
    ))}
  </div>
);

export const SkeletonRow: React.FC<{ cols?: number }> = ({ cols = 4 }) => (
  <div className="flex items-center gap-4 px-4 py-3 border-b border-slate-100 last:border-b-0">
    {Array.from({ length: cols }).map((_, i) => (
      <SkeletonBlock
        key={i}
        className={`h-3.5 ${i === 0 ? 'flex-[2]' : 'flex-1'}`}
      />
    ))}
  </div>
);

export const SkeletonTable: React.FC<{ rows?: number; cols?: number; className?: string }> = ({
  rows = 5,
  cols = 4,
  className = '',
}) => (
  <div className={`bg-white border border-slate-200 rounded-2xl overflow-hidden ${className}`}>
    <div className="bg-slate-50 px-4 py-2.5 border-b border-slate-200 flex gap-4">
      {Array.from({ length: cols }).map((_, i) => (
        <SkeletonBlock key={i} className={`h-3 ${i === 0 ? 'flex-[2]' : 'flex-1'}`} />
      ))}
    </div>
    {Array.from({ length: rows }).map((_, i) => (
      <SkeletonRow key={i} cols={cols} />
    ))}
  </div>
);

export const ScreenFallbackSkeleton: React.FC = () => (
  <div className="flex-1 p-5 sm:p-6 space-y-4 overflow-y-auto" role="status" aria-label="Đang tải màn hình">
    <div className="flex items-center justify-between gap-4">
      <SkeletonBlock className="h-8 w-56 rounded-xl" />
      <SkeletonBlock className="h-9 w-36 rounded-xl" />
    </div>
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
      <SkeletonCard lines={2} />
      <SkeletonCard lines={2} />
      <SkeletonCard lines={2} />
      <SkeletonCard lines={2} />
    </div>
    <SkeletonTable rows={5} cols={4} />
  </div>
);
