export interface OpenCountdownInfo {
  isUpcoming: boolean;
  isOpenByTime: boolean;
  remainingMs: number;
  countdownText: string;
}

/**
 * Tính thời gian đếm ngược đến giờ mở đề (HH:MM:SS hoặc X ngày HH:MM:SS).
 */
export function formatOpenCountdown(openAt?: string | null, nowMs: number = Date.now()): OpenCountdownInfo {
  if (!openAt) {
    return { isUpcoming: false, isOpenByTime: true, remainingMs: 0, countdownText: '' };
  }
  const openTime = new Date(openAt).getTime();
  if (!Number.isFinite(openTime)) {
    return { isUpcoming: false, isOpenByTime: true, remainingMs: 0, countdownText: '' };
  }
  const diff = openTime - nowMs;
  if (diff <= 0) {
    return { isUpcoming: false, isOpenByTime: true, remainingMs: 0, countdownText: '00:00:00' };
  }

  const totalSec = Math.floor(diff / 1000);
  const days = Math.floor(totalSec / 86400);
  const hours = Math.floor((totalSec % 86400) / 3600);
  const mins = Math.floor((totalSec % 3600) / 60);
  const secs = totalSec % 60;
  const hhmmss = `${String(hours).padStart(2, '0')}:${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;

  return {
    isUpcoming: true,
    isOpenByTime: false,
    remainingMs: diff,
    countdownText: days > 0 ? `${days} ngày ${hhmmss}` : hhmmss,
  };
}
