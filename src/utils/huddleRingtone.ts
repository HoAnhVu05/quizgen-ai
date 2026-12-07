/**
 * Bộ tạo âm thanh chuông gọi Huddle bằng Web Audio API Synthesizer
 * - Không bao giờ xếp lịch oscillator khi AudioContext đang 'suspended' (chặn triệt để chuông ma phát muộn)
 * - Chống phát trùng lặp cho cùng một cuộc gọi (callId/roomId deduplication)
 */

class HuddleRingtoneManager {
  private ctx: AudioContext | null = null;
  private ringInterval: ReturnType<typeof setInterval> | null = null;
  private isRinging = false;
  private lastPlayedCallKey = '';
  private lastPlayedAt = 0;

  private async ensureRunningAudioContext(): Promise<AudioContext | null> {
    try {
      if (!this.ctx || this.ctx.state === 'closed') {
        const AudioCtx =
          window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
        if (AudioCtx) {
          this.ctx = new AudioCtx();
        }
      }
      if (!this.ctx) return null;
      if (this.ctx.state === 'suspended') {
        try {
          await Promise.race([
            this.ctx.resume(),
            new Promise((resolve) => setTimeout(resolve, 180)),
          ]);
        } catch {}
      }
      return this.ctx.state === 'running' ? this.ctx : null;
    } catch {
      return null;
    }
  }

  /**
   * Mở khóa AudioContext đồng bộ trong sự kiện click/tap của người dùng.
   */
  public primeFromUserGesture(): void {
    try {
      if (!this.ctx || this.ctx.state === 'closed') {
        const AudioCtx =
          window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
        if (AudioCtx) {
          this.ctx = new AudioCtx();
        }
      }
      if (this.ctx && this.ctx.state === 'suspended') {
        void this.ctx.resume().catch(() => {});
      }
    } catch {}
  }

  /**
   * Phát 1 tiếng chuông thông báo 'bính boong' (chime) duy nhất cho một cuộc gọi.
   * Nếu truyền callKey, sẽ không phát lặp lại cùng một cuộc gọi trong vòng 30s.
   */
  public async playSingleNotificationChime(callKey?: string): Promise<void> {
    const nowMs = Date.now();
    if (callKey) {
      if (this.lastPlayedCallKey === callKey && nowMs - this.lastPlayedAt < 30000) {
        return;
      }
    }

    const ctx = await this.ensureRunningAudioContext();
    if (!ctx) {
      // Không xếp hàng oscillator khi context đang suspended (tránh chuông ma phát muộn sau 10-60 phút)
      return;
    }

    if (callKey) {
      this.lastPlayedCallKey = callKey;
      this.lastPlayedAt = nowMs;
    }

    try {
      const now = ctx.currentTime;
      const osc1 = ctx.createOscillator();
      const osc2 = ctx.createOscillator();
      const gain = ctx.createGain();

      osc1.type = 'sine';
      osc2.type = 'sine';
      osc1.frequency.setValueAtTime(587.33, now); // D5
      osc2.frequency.setValueAtTime(880.0, now); // A5

      gain.gain.setValueAtTime(0, now);
      gain.gain.linearRampToValueAtTime(0.14, now + 0.06);
      gain.gain.exponentialRampToValueAtTime(0.0001, now + 1.15);

      osc1.connect(gain);
      osc2.connect(gain);
      gain.connect(ctx.destination);

      osc1.start(now);
      osc2.start(now);
      osc1.stop(now + 1.18);
      osc2.stop(now + 1.18);
    } catch (e) {
      console.warn('Notification chime play error:', e);
    }
  }

  /**
   * Phát chuông cuộc gọi đến (chỉ phát khi AudioContext đang chạy)
   */
  public startIncomingRingtone(): void {
    if (this.isRinging) return;
    this.isRinging = true;

    const playDualTone = async () => {
      if (!this.isRinging) return;
      const ctx = await this.ensureRunningAudioContext();
      if (!ctx || !this.isRinging) return;

      try {
        const now = ctx.currentTime;
        const osc1 = ctx.createOscillator();
        const osc2 = ctx.createOscillator();
        const gain = ctx.createGain();

        osc1.type = 'sine';
        osc2.type = 'sine';
        osc1.frequency.setValueAtTime(523.25, now); // C5
        osc2.frequency.setValueAtTime(659.25, now); // E5

        gain.gain.setValueAtTime(0, now);
        gain.gain.linearRampToValueAtTime(0.16, now + 0.1);
        gain.gain.setValueAtTime(0.16, now + 0.65);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.85);

        osc1.frequency.setValueAtTime(783.99, now + 0.95); // G5
        osc2.frequency.setValueAtTime(1046.5, now + 0.95); // C6
        gain.gain.setValueAtTime(0.001, now + 0.95);
        gain.gain.linearRampToValueAtTime(0.16, now + 1.05);
        gain.gain.setValueAtTime(0.16, now + 1.65);
        gain.gain.exponentialRampToValueAtTime(0.0001, now + 1.85);

        osc1.connect(gain);
        osc2.connect(gain);
        gain.connect(ctx.destination);

        osc1.start(now);
        osc2.start(now);
        osc1.stop(now + 1.9);
        osc2.stop(now + 1.9);
      } catch (e) {
        console.warn('Ringtone play error:', e);
      }
    };

    void playDualTone();
    this.ringInterval = setInterval(() => {
      void playDualTone();
    }, 3000);
  }

  public startOutgoingCallingTone(): void {
    void this.playSingleNotificationChime();
  }

  public stop(): void {
    this.isRinging = false;
    if (this.ringInterval) {
      clearInterval(this.ringInterval);
      this.ringInterval = null;
    }
  }
}

export const ringtoneManager = new HuddleRingtoneManager();
