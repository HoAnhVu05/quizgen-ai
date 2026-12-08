import React from 'react';

interface CircularUploadProgressProps {
  progress?: number;
  variant?: 'overlay' | 'inline';
  stage?: string;
}

/**
 * Vòng tiến độ tải lên dạng tròn kiểu Zalo / Telegram cho tệp, ảnh, video và tin nhắn thoại.
 */
export const CircularUploadProgress: React.FC<CircularUploadProgressProps> = ({
  progress = 0,
  variant = 'overlay',
  stage,
}) => {
  const pct = Math.max(0, Math.min(100, Math.round(progress)));
  const isFinalizing = pct >= 95;
  const size = variant === 'overlay' ? 46 : 34;
  const strokeWidth = variant === 'overlay' ? 3.5 : 3;
  const radius = (size - strokeWidth * 2) / 2;
  const circumference = 2 * Math.PI * radius;
  const strokeDashoffset = circumference - (pct / 100) * circumference;

  if (variant === 'inline') {
    return (
      <div
        className="relative flex items-center justify-center shrink-0"
        style={{ width: size, height: size }}
        title={stage || `Đang tải lên ${pct}%`}
      >
        <svg className="-rotate-90" width={size} height={size} viewBox={`0 0 ${size} ${size}`}>
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            stroke="currentColor"
            strokeWidth={strokeWidth}
            className="text-slate-200"
          />
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            stroke="currentColor"
            strokeWidth={strokeWidth}
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={strokeDashoffset}
            className={`text-teal-600 transition-all duration-150 ${isFinalizing ? 'animate-pulse' : ''}`}
          />
        </svg>
        <span className="absolute text-[9px] font-bold text-teal-700 tabular-nums">
          {pct}%
        </span>
      </div>
    );
  }

  return (
    <div
      className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center bg-slate-900/35 backdrop-blur-[1px] z-10"
      title={stage || `Đang tải lên ${pct}%`}
    >
      <div
        className="relative flex items-center justify-center rounded-full bg-slate-900/75 text-white shadow-md ring-1 ring-white/25"
        style={{ width: size, height: size }}
      >
        <svg className="-rotate-90" width={size} height={size} viewBox={`0 0 ${size} ${size}`}>
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            stroke="rgba(255,255,255,0.22)"
            strokeWidth={strokeWidth}
          />
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            stroke="#2dd4bf"
            strokeWidth={strokeWidth}
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={strokeDashoffset}
            className={`transition-all duration-150 ${isFinalizing ? 'animate-pulse' : ''}`}
          />
        </svg>
        <span className="absolute text-[10px] font-bold tracking-tight tabular-nums">
          {pct}%
        </span>
      </div>
      {stage && (
        <span className="mt-1 px-2 py-0.5 rounded-full bg-slate-900/70 text-[10px] font-medium text-white/95 shadow-xs">
          {stage}
        </span>
      )}
    </div>
  );
};
