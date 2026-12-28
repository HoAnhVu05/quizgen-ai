import React from 'react';

export const AuthSplashFallback: React.FC = () => (
  <div
    role="status"
    aria-label="Đang tải cổng đăng nhập QuizGen AI"
    className="fixed inset-0 w-full h-full bg-[#f3f7f8] flex flex-col items-center justify-center gap-3.5 select-none"
  >
    <div className="w-[72px] h-[72px] rounded-[20px] bg-white/90 backdrop-blur-md border border-white shadow-[0_12px_32px_-8px_rgba(15,23,42,0.12),0_0_0_1px_rgba(255,255,255,0.8)] flex items-center justify-center">
      <img
        src="/favicon.png"
        alt="QuizGen AI"
        width={52}
        height={52}
        className="w-[52px] h-[52px] rounded-xl object-contain"
      />
    </div>
    <div className="text-[17px] font-extrabold tracking-tight text-slate-900">
      QuizGen AI
    </div>
  </div>
);
