import React from 'react';

export const AuthSplashFallback: React.FC = () => (
  <div
    role="status"
    aria-label="Đang tải cổng đăng nhập QuizGen AI"
    className="min-h-screen w-full bg-[#f3f7f8] flex flex-col items-center justify-center p-4 sm:p-8"
  >
    <div className="w-full max-w-4xl grid grid-cols-1 md:grid-cols-2 rounded-3xl overflow-hidden bg-white/80 backdrop-blur-sm border border-slate-200/80 shadow-xl">
      {/* Left Branded Column */}
      <div className="p-8 sm:p-10 bg-gradient-to-br from-[#00686b] via-[#008689] to-teal-600 text-white flex flex-col items-center justify-center text-center gap-4 min-h-[260px]">
        <div className="w-16 h-16 rounded-2xl bg-white/15 ring-4 ring-white/20 flex items-center justify-center shadow-lg">
          <img
            src="/favicon.png"
            alt="QuizGen AI"
            className="w-12 h-12 rounded-xl object-cover"
          />
        </div>
        <div className="space-y-1">
          <div className="text-xl font-black tracking-tight">QuizGen AI</div>
          <div className="text-xs font-medium text-teal-100">
            Cổng Khảo thí &amp; Ngân hàng Đề thi Học thuật
          </div>
        </div>
        <div className="w-36 h-1 rounded-full bg-white/20 overflow-hidden mt-1">
          <div className="h-full w-1/2 rounded-full bg-white/90 animate-pulse" />
        </div>
      </div>

      {/* Right Blurred Form Skeleton */}
      <div className="p-8 sm:p-10 flex flex-col justify-center space-y-5 animate-pulse">
        <div className="space-y-2">
          <div className="h-6 w-40 rounded-lg bg-slate-200/90" />
          <div className="h-3.5 w-60 rounded-lg bg-slate-100" />
        </div>
        <div className="space-y-3 pt-1">
          <div className="space-y-1.5">
            <div className="h-3 w-20 rounded bg-slate-200/80" />
            <div className="h-10 w-full rounded-xl bg-slate-100 border border-slate-200/70" />
          </div>
          <div className="space-y-1.5">
            <div className="h-3 w-24 rounded bg-slate-200/80" />
            <div className="h-10 w-full rounded-xl bg-slate-100 border border-slate-200/70" />
          </div>
        </div>
        <div className="h-10 w-full rounded-xl bg-[#008689]/25" />
        <div className="flex items-center justify-between pt-1">
          <div className="h-3 w-24 rounded bg-slate-100" />
          <div className="h-3 w-28 rounded bg-slate-100" />
        </div>
      </div>
    </div>
  </div>
);
