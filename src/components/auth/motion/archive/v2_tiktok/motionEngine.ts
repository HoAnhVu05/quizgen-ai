export const MOTION_FPS = 60;
export const STAGE_WIDTH = 1920;
export const STAGE_HEIGHT = 1080;

export const SANS_FONT = "'Plus Jakarta Sans', 'Noto Sans', system-ui, sans-serif";
export const MONO_FONT = "'JetBrains Mono', ui-monospace, SFMono-Regular, monospace";

export const SCENE_DURATIONS = {
  sceneA: 300,
  sceneB: 300,
  sceneC: 345,
  sceneD: 375,
} as const;

export const TRANSITION_FRAMES = 18;

const sceneBStart = SCENE_DURATIONS.sceneA - TRANSITION_FRAMES;
const sceneCStart = sceneBStart + SCENE_DURATIONS.sceneB - TRANSITION_FRAMES;
const sceneDStart = sceneCStart + SCENE_DURATIONS.sceneC - TRANSITION_FRAMES;

export const SCENE_WINDOWS = {
  sceneA: { start: 0, end: SCENE_DURATIONS.sceneA },
  sceneB: { start: sceneBStart, end: sceneBStart + SCENE_DURATIONS.sceneB },
  sceneC: { start: sceneCStart, end: sceneCStart + SCENE_DURATIONS.sceneC },
  sceneD: { start: sceneDStart, end: sceneDStart + SCENE_DURATIONS.sceneD },
} as const;

export const TOTAL_FRAMES = SCENE_WINDOWS.sceneD.end; // 1266 frames (~21.1s at 60fps)

export type ExtrapolateMode = 'clamp' | 'extend';

export interface InterpolateOptions {
  extrapolateLeft?: ExtrapolateMode;
  extrapolateRight?: ExtrapolateMode;
}

/** Multi-stop piecewise linear interpolation with optional left/right clamping. */
export function interpolate(
  input: number,
  inputRange: readonly number[],
  outputRange: readonly number[],
  options?: InterpolateOptions
): number {
  if (inputRange.length !== outputRange.length || inputRange.length < 2) {
    return outputRange[0] ?? 0;
  }

  const leftMode = options?.extrapolateLeft ?? 'extend';
  const rightMode = options?.extrapolateRight ?? 'extend';

  if (input <= inputRange[0]) {
    if (leftMode === 'clamp') return outputRange[0];
    const dx = inputRange[1] - inputRange[0] || 1e-6;
    return outputRange[0] + ((input - inputRange[0]) / dx) * (outputRange[1] - outputRange[0]);
  }

  const last = inputRange.length - 1;
  if (input >= inputRange[last]) {
    if (rightMode === 'clamp') return outputRange[last];
    const dx = inputRange[last] - inputRange[last - 1] || 1e-6;
    return (
      outputRange[last - 1] +
      ((input - inputRange[last - 1]) / dx) * (outputRange[last] - outputRange[last - 1])
    );
  }

  for (let i = 0; i < last; i++) {
    const x0 = inputRange[i];
    const x1 = inputRange[i + 1];
    if (input >= x0 && input <= x1) {
      const span = x1 - x0;
      if (span === 0) return outputRange[i + 1];
      const t = (input - x0) / span;
      return outputRange[i] + t * (outputRange[i + 1] - outputRange[i]);
    }
  }

  return outputRange[last];
}

export interface SpringParams {
  frame: number;
  fps?: number;
  config?: {
    damping?: number;
    stiffness?: number;
    mass?: number;
  };
}

/** Analytical damped harmonic oscillator solver (0 -> 1) matching spring physics. */
export function spring({ frame, fps = MOTION_FPS, config }: SpringParams): number {
  if (frame <= 0) return 0;

  const damping = config?.damping ?? 10;
  const stiffness = config?.stiffness ?? 100;
  const mass = config?.mass ?? 1;
  const t = frame / fps;

  const w0 = Math.sqrt(stiffness / mass);
  const zeta = damping / (2 * Math.sqrt(stiffness * mass));

  let value: number;
  if (zeta < 1 - 1e-6) {
    const sq = Math.sqrt(1 - zeta * zeta);
    const wd = w0 * sq;
    const envelope = Math.exp(-zeta * w0 * t);
    value = 1 - envelope * (Math.cos(wd * t) + (zeta / sq) * Math.sin(wd * t));
  } else if (zeta <= 1 + 1e-6) {
    const envelope = Math.exp(-w0 * t);
    value = 1 - envelope * (1 + w0 * t);
  } else {
    const sq = Math.sqrt(zeta * zeta - 1);
    const r1 = -w0 * (zeta - sq);
    const r2 = -w0 * (zeta + sq);
    value = 1 - (r2 * Math.exp(r1 * t) - r1 * Math.exp(r2 * t)) / (r2 - r1);
  }

  if (zeta * w0 * t > 10 && Math.abs(1 - value) < 1e-4) {
    return 1;
  }
  return value;
}

export function easeOutCubic(t: number): number {
  const c = Math.max(0, Math.min(1, t));
  return 1 - Math.pow(1 - c, 3);
}

export function easeInOutCubic(t: number): number {
  const c = Math.max(0, Math.min(1, t));
  return c < 0.5 ? 4 * c * c * c : 1 - Math.pow(-2 * c + 2, 3) / 2;
}

export interface CubicBezierSpec {
  x0: number;
  y0: number;
  cx1: number;
  cy1: number;
  cx2: number;
  cy2: number;
  x1: number;
  y1: number;
}

export function cubicToSvgD(b: CubicBezierSpec): string {
  return `M ${b.x0} ${b.y0} C ${b.cx1} ${b.cy1}, ${b.cx2} ${b.cy2}, ${b.x1} ${b.y1}`;
}

interface SampledBezier {
  totalLength: number;
  getPointAtProgress: (p: number) => { x: number; y: number };
}

const bezierCache = new Map<string, SampledBezier>();

/**
 * Samples a cubic Bezier into arc-length-parameterized segments so SVG stroke
 * progress and trailing comet orbs stay locked to the exact curve position.
 */
export function sampleCubicBezier(b: CubicBezierSpec, steps = 64): SampledBezier {
  const key = `${b.x0},${b.y0},${b.cx1},${b.cy1},${b.cx2},${b.cy2},${b.x1},${b.y1},${steps}`;
  const cached = bezierCache.get(key);
  if (cached) return cached;

  const xs = new Float64Array(steps + 1);
  const ys = new Float64Array(steps + 1);
  const cumLen = new Float64Array(steps + 1);

  for (let i = 0; i <= steps; i++) {
    const u = i / steps;
    const inv = 1 - u;
    const inv2 = inv * inv;
    const u2 = u * u;
    const x =
      inv2 * inv * b.x0 + 3 * inv2 * u * b.cx1 + 3 * inv * u2 * b.cx2 + u2 * u * b.x1;
    const y =
      inv2 * inv * b.y0 + 3 * inv2 * u * b.cy1 + 3 * inv * u2 * b.cy2 + u2 * u * b.y1;
    xs[i] = x;
    ys[i] = y;
    if (i > 0) {
      const dx = x - xs[i - 1];
      const dy = y - ys[i - 1];
      cumLen[i] = cumLen[i - 1] + Math.hypot(dx, dy);
    }
  }

  const totalLength = cumLen[steps] || 1;
  const sampled: SampledBezier = {
    totalLength,
    getPointAtProgress: (p: number) => {
      const clamped = Math.max(0, Math.min(1, p));
      if (clamped <= 0) return { x: xs[0], y: ys[0] };
      if (clamped >= 1) return { x: xs[steps], y: ys[steps] };

      const target = clamped * totalLength;
      let lo = 0;
      let hi = steps;
      while (lo < hi - 1) {
        const mid = (lo + hi) >> 1;
        if (cumLen[mid] <= target) lo = mid;
        else hi = mid;
      }

      const segLen = cumLen[hi] - cumLen[lo];
      const frac = segLen > 0 ? (target - cumLen[lo]) / segLen : 0;
      return {
        x: xs[lo] + frac * (xs[hi] - xs[lo]),
        y: ys[lo] + frac * (ys[hi] - ys[lo]),
      };
    },
  };

  bezierCache.set(key, sampled);
  return sampled;
}
