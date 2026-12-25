export interface VfxState {
  primaryHex: string;
  secondaryHex: string;
  lightX: number;
  lightY: number;
  warp: number;
}

interface CubicSpec {
  x0: number;
  y0: number;
  cx1: number;
  cy1: number;
  cx2: number;
  cy2: number;
  x1: number;
  y1: number;
}

function detHash(n: number): number {
  const x = Math.sin(n * 127.1 + 311.7) * 43758.5453123;
  return x - Math.floor(x);
}

function clamp01(v: number): number {
  return v < 0 ? 0 : v > 1 ? 1 : v;
}

function easeOutCubic(t: number): number {
  const c = clamp01(t);
  return 1 - Math.pow(1 - c, 3);
}

function evalCubic(b: CubicSpec, u: number): { x: number; y: number } {
  const inv = 1 - u;
  const inv2 = inv * inv;
  const u2 = u * u;
  return {
    x: inv2 * inv * b.x0 + 3 * inv2 * u * b.cx1 + 3 * inv * u2 * b.cx2 + u2 * u * b.x1,
    y: inv2 * inv * b.y0 + 3 * inv2 * u * b.cy1 + 3 * inv * u2 * b.cy2 + u2 * u * b.y1,
  };
}

function drawGlowOrb(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  radius: number,
  color: string,
  alpha: number
): void {
  if (alpha <= 0.005 || radius <= 0.5) return;
  ctx.save();
  ctx.globalAlpha = clamp01(alpha);
  const grad = ctx.createRadialGradient(x, y, 0, x, y, radius);
  grad.addColorStop(0, '#FFFFFF');
  grad.addColorStop(0.32, color);
  grad.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = grad;
  ctx.beginPath();
  ctx.arc(x, y, radius, 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();
}

function drawBezierTrail(
  ctx: CanvasRenderingContext2D,
  b: CubicSpec,
  progress: number,
  color: string,
  alpha: number,
  width = 4
): void {
  if (progress <= 0.01 || alpha <= 0.01) return;
  const segs = 30;
  ctx.save();
  ctx.lineCap = 'round';
  ctx.globalAlpha = clamp01(alpha);

  for (let pass = 0; pass < 2; pass++) {
    ctx.beginPath();
    for (let s = 0; s <= segs; s++) {
      const pt = evalCubic(b, (s / segs) * progress);
      if (s === 0) ctx.moveTo(pt.x, pt.y);
      else ctx.lineTo(pt.x, pt.y);
    }
    ctx.strokeStyle = pass === 0 ? color : '#FFFFFF';
    ctx.globalAlpha = clamp01(alpha) * (pass === 0 ? 0.55 : 0.85);
    ctx.lineWidth = pass === 0 ? width * 3.2 : width;
    ctx.stroke();
  }

  const tip = evalCubic(b, progress);
  drawGlowOrb(ctx, tip.x, tip.y, 24, color, alpha * 0.9);
  ctx.restore();
}

function renderHookBeams(ctx: CanvasRenderingContext2D, timeSec: number): void {
  if (timeSec < 1.35 || timeSec > 3.1) return;
  const fade = clamp01((3.1 - timeSec) / 0.45);
  const curves = [
    {
      b: { x0: 140, y0: 220, cx1: 520, cy1: 220, cx2: 660, cy2: 390, x1: 960, y1: 390 },
      c: '#00B8BD',
      start: 1.4,
    },
    {
      b: { x0: 1780, y0: 200, cx1: 1420, cy1: 200, cx2: 1260, cy2: 390, x1: 960, y1: 390 },
      c: '#22D3EE',
      start: 1.5,
    },
    {
      b: { x0: 960, y0: 980, cx1: 960, cy1: 760, cx2: 960, cy2: 560, x1: 960, y1: 390 },
      c: '#818CF8',
      start: 1.6,
    },
  ];
  for (const item of curves) {
    const p = easeOutCubic((timeSec - item.start) / 0.85);
    drawBezierTrail(ctx, item.b, p, item.c, fade, 3.8);
  }
}

function renderAct1Beams(ctx: CanvasRenderingContext2D, timeSec: number): void {
  if (timeSec < 5.6 || timeSec > 9.35) return;
  const fade = clamp01((9.35 - timeSec) / 0.35);
  const paths = [
    {
      b: { x0: 840, y0: 540, cx1: 920, cy1: 540, cx2: 925, cy2: 400, x1: 1005, y1: 400 },
      c: '#22D3EE',
      start: 5.7,
    },
    {
      b: { x0: 840, y0: 540, cx1: 925, cy1: 540, cx2: 925, cy2: 525, x1: 1005, y1: 525 },
      c: '#00B8BD',
      start: 5.95,
    },
    {
      b: { x0: 840, y0: 540, cx1: 920, cy1: 540, cx2: 925, cy2: 650, x1: 1005, y1: 650 },
      c: '#818CF8',
      start: 6.2,
    },
  ];
  for (const item of paths) {
    const p = easeOutCubic((timeSec - item.start) / 0.65);
    drawBezierTrail(ctx, item.b, p, item.c, fade, 3.2);
  }
}

function renderAct3ProofArc(ctx: CanvasRenderingContext2D, timeSec: number): void {
  if (timeSec < 14.2 || timeSec > 18.7) return;
  const fade = clamp01((18.7 - timeSec) / 0.35);
  const arc: CubicSpec = {
    x0: 870,
    y0: 470,
    cx1: 930,
    cy1: 420,
    cx2: 960,
    cy2: 495,
    x1: 1030,
    y1: 505,
  };
  const p = easeOutCubic((timeSec - 14.3) / 0.72);
  drawBezierTrail(ctx, arc, p, '#F59E0B', fade, 3.5);
}

function renderWarpAndOrbitParticles(
  ctx: CanvasRenderingContext2D,
  timeSec: number,
  state: VfxState
): void {
  // Subtle ambient starfield particles orbiting slowly with 3D light
  for (let i = 0; i < 24; i++) {
    const px = ((detHash(100 + i * 2.1) * 1920) + timeSec * (12 + (i % 4) * 6)) % 1920;
    const py = detHash(200 + i * 3.7) * 1080 + Math.sin(timeSec * 0.9 + i) * 18;
    const col = i % 3 === 0 ? '#22D3EE' : i % 2 === 0 ? state.primaryHex : '#818CF8';
    drawGlowOrb(ctx, px, py, 8 + (i % 3) * 4, col, 0.25);
  }

  // Z-warp speed lines during transition zooms
  if (state.warp > 0.02) {
    ctx.save();
    ctx.lineCap = 'round';
    for (let i = 0; i < 60; i++) {
      const a = detHash(300 + i * 1.9) * Math.PI * 2;
      const r0 = 130 + detHash(400 + i * 3.3) * 540 + ((timeSec * 440) % 280);
      const r1 = r0 + 55 + state.warp * 150;
      ctx.strokeStyle = i % 2 === 0 ? '#22D3EE' : '#818CF8';
      ctx.globalAlpha = state.warp * 0.5;
      ctx.lineWidth = 2.2;
      ctx.beginPath();
      ctx.moveTo(960 + Math.cos(a) * r0, 540 + Math.sin(a) * r0);
      ctx.lineTo(960 + Math.cos(a) * r1, 540 + Math.sin(a) * r1);
      ctx.stroke();
    }
    ctx.restore();
  }
}

/**
 * Deterministic additive-blended Canvas2D Bezier trails & Z-warp VFX renderer
 * synchronized frame-for-frame to the 6-Act Obsidian Studio choreography.
 */
export function renderVfxFrame(
  ctx: CanvasRenderingContext2D,
  width: number,
  height: number,
  timeSec: number,
  state: VfxState
): void {
  ctx.save();
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.clearRect(0, 0, width, height);
  ctx.setTransform(width / 1920, 0, 0, height / 1080, 0, 0);
  ctx.globalCompositeOperation = 'lighter';

  renderHookBeams(ctx, timeSec);
  renderAct1Beams(ctx, timeSec);
  renderAct3ProofArc(ctx, timeSec);
  renderWarpAndOrbitParticles(ctx, timeSec, state);

  ctx.restore();
}
