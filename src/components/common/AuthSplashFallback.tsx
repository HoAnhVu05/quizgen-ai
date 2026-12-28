import React from 'react';

export const AuthSplashFallback: React.FC = () => (
  <div
    role="status"
    aria-label="Đang tải cổng đăng nhập QuizGen AI"
    className="fixed inset-0 w-full h-full bg-[#f3f7f8] flex flex-col items-center justify-center gap-3.5 select-none"
  >
    <div className="w-16 h-16 rounded-[18px] bg-[#008689]/10 ring-4 ring-[#008689]/10 shadow-lg shadow-[#008689]/20 flex items-center justify-center">
      <img
        src="/favicon.png"
        alt="QuizGen AI"
        width={48}
        height={48}
        className="w-12 h-12 rounded-xl object-cover bg-[#008689]"
      />
    </div>
    <div className="text-[17px] font-extrabold tracking-tight text-slate-900">
      QuizGen AI
    </div>
  </div>
);
