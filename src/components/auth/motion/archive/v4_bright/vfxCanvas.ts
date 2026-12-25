export interface VfxState {
  primaryHex: string;
  secondaryHex: string;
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

function easeInOutCubic(t: number): number {
  const c = clamp01(t);
  return c < 0.5 ? 4 * c * c * c : 1 - Math.pow(-2 * c + 2, 3) / 2;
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

function drawPrismaticDot(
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
  grad.addColorStop(0, color);
  grad.addColorStop(0.45, `${color}88`);
  grad.addColorStop(1, 'rgba(255,255,255,0)');
  ctx.fillStyle = grad;
  ctx.beginPath();
  ctx.arc(x, y, radius, 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();
}

function drawRipple(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  elapsed: number,
  duration: number,
  maxRadius: number,
  color: string
): void {
  if (elapsed < 0 || elapsed > duration) return;
  const p = easeOutCubic(elapsed / duration);
  ctx.save();
  ctx.strokeStyle = color;
  ctx.globalAlpha = (1 - p) * 0.72;
  ctx.lineWidth = 3.5 * (1 - p);
  ctx.beginPath();
  ctx.arc(x, y, 10 + p * maxRadius, 0, Math.PI * 2);
  ctx.stroke();

  ctx.strokeStyle = '#FFFFFF';
  ctx.globalAlpha = (1 - p) * 0.9;
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.arc(x, y, 4 + p * maxRadius * 0.65, 0, Math.PI * 2);
  ctx.stroke();
  ctx.restore();
}

/**
 * Act I (0.85s - 3.90s): Prismatic scan sparkles shedding off repaired text lines
 * plus smooth vector Bezier arcs feeding the 3 ChromaDB RAG chunk cards.
 */
function renderAct1Effects(
  ctx: CanvasRenderingContext2D,
  timeSec: number,
  state: VfxState
): void {
  if (timeSec < 0.8 || timeSec > 4.6) return;

  // Scan laser prism motes (0.85s .. 2.30s)
  if (timeSec >= 0.85 && timeSec <= 2.35) {
    const scanP = clamp01((timeSec - 0.85) / 1.15);
    const scanY = 250 + scanP * 490;
    const fade = scanP < 0.96 ? 1 : clamp01((2.35 - timeSec) / 0.35);

    for (let i = 0; i < 20; i++) {
      const rx = 255 + detHash(100 + i * 3.3) * 630;
      const age = ((timeSec * 2.1 + detHash(200 + i * 5.1)) % 0.65) / 0.65;
      const py = scanY - age * 70;
      const color = i % 3 === 0 ? state.primaryHex : i % 2 === 0 ? '#0EA5E9' : '#10B981';
      drawPrismaticDot(ctx, rx, py, 9 + (i % 3) * 4, color, (1 - age) * fade * 0.65);
    }
  }

  // Flowing RAG vector arcs into Chunk cards (2.25s .. 4.10s)
  if (timeSec >= 2.25 && timeSec <= 4.15) {
    const arcTargets = [320, 500, 680];
    const arcProg = easeOutCubic((timeSec - 2.25) / 0.95);
    const fadeOut = clamp01((4.15 - timeSec) / 0.35);

    arcTargets.forEach((ty, idx) => {
      const b: CubicSpec = {
        x0: 880,
        y0: 410 + idx * 65,
        cx1: 990,
        cy1: 410 + idx * 65,
        cx2: 1030,
        cy2: ty,
        x1: 1135,
        y1: ty,
      };
      const segs = 22;
      ctx.save();
      ctx.beginPath();
      for (let s = 0; s <= segs; s++) {
        const pt = evalCubic(b, (s / segs) * arcProg);
        if (s === 0) ctx.moveTo(pt.x, pt.y);
        else ctx.lineTo(pt.x, pt.y);
      }
      ctx.strokeStyle = idx === 1 ? state.primaryHex : '#0EA5E9';
      ctx.globalAlpha = 0.55 * fadeOut;
      ctx.lineWidth = idx === 1 ? 3.5 : 2.2;
      ctx.setLineDash([8, 6]);
      ctx.lineDashOffset = -timeSec * 65;
      ctx.stroke();
      ctx.restore();

      // Traveling data orb along arc
      const orbP = (timeSec * 1.45 + idx * 0.25) % 1;
      if (arcProg > 0.4) {
        const pt = evalCubic(b, orbP * arcProg);
        drawPrismaticDot(ctx, pt.x, pt.y, 16, idx === 1 ? state.primaryHex : '#0EA5E9', fadeOut * 0.85);
      }
    });
  }
}

/**
 * Act II (5.70s - 9.80s): Animated 2-Way Evidence Citation Tether linking
 * Answer B (x: 1020, y: 618) directly back to highlighted Page 84 text (x: 765, y: 580).
 */
function renderAct2CitationTether(
  ctx: CanvasRenderingContext2D,
  timeSec: number
): void {
  if (timeSec < 5.75 || timeSec > 9.65) return;

  const drawProg = easeInOutCubic((timeSec - 5.75) / 0.72);
  const fadeOut = clamp01((9.65 - timeSec) / 0.35);

  const curve: CubicSpec = {
    x0: 1030,
    y0: 618,
    cx1: 930,
    cy1: 500,
    cx2: 860,
    cy2: 495,
    x1: 765,
    y1: 582,
  };

  const segs = 32;
  ctx.save();
  ctx.lineCap = 'round';

  // Soft outer emerald halo
  ctx.beginPath();
  for (let s = 0; s <= segs; s++) {
    const pt = evalCubic(curve, (s / segs) * drawProg);
    if (s === 0) ctx.moveTo(pt.x, pt.y);
    else ctx.lineTo(pt.x, pt.y);
  }
  ctx.strokeStyle = 'rgba(16, 185, 129, 0.28)';
  ctx.globalAlpha = fadeOut;
  ctx.lineWidth = 12;
  ctx.stroke();

  // Crisp core emerald tether
  ctx.strokeStyle = '#10B981';
  ctx.lineWidth = 3.5;
  ctx.stroke();
  ctx.restore();

  // Leading pin spark while shooting from Answer B to Page 84
  if (drawProg < 1) {
    const tip = evalCubic(curve, drawProg);
    drawPrismaticDot(ctx, tip.x, tip.y, 24, '#10B981', fadeOut);
  } else {
    // Traveling verification pulses once tethered
    const pulseU = 1 - ((timeSec * 1.1) % 1);
    const pPt = evalCubic(curve, pulseU);
    drawPrismaticDot(ctx, pPt.x, pPt.y, 14, '#10B981', fadeOut * 0.9);
    drawPrismaticDot(ctx, 765, 582, 16, '#10B981', fadeOut * 0.8);
    drawPrismaticDot(ctx, 1030, 618, 16, '#10B981', fadeOut * 0.8);
  }

  // Impact ripple when beam pins Page 84 at 6.47s
  drawRipple(ctx, 765, 582, timeSec - 6.47, 0.7, 90, '#10B981');
}

/**
 * Act III (10.20s - 15.60s): Fisher-Yates arc swap glints, OMR marker glow,
 * and Quanta AI Q-Group approval ripple at 14.10s.
 */
function renderAct3Effects(
  ctx: CanvasRenderingContext2D,
  timeSec: number,
  state: VfxState
): void {
  if (timeSec < 11.4 || timeSec > 15.6) return;

  // Subtle curved motion arc showing options permuting on Exam Deck (11.75s..13.2s)
  if (timeSec >= 11.75 && timeSec <= 13.2) {
    const p = clamp01((timeSec - 11.75) / 1.1);
    const alpha = Math.sin(p * Math.PI) * 0.7;
    const swapArc: CubicSpec = {
      x0: 470,
      y0: 455,
      cx1: 370,
      cy1: 505,
      cx2: 370,
      cy2: 575,
      x1: 470,
      y1: 615,
    };
    const pt = evalCubic(swapArc, easeInOutCubic(p));
    drawPrismaticDot(ctx, pt.x, pt.y, 20, state.primaryHex, alpha);
  }

  // Quanta click approval ripple at (1620, 775)
  drawRipple(ctx, 1620, 775, timeSec - 14.1, 0.78, 115, '#10B981');
}

/**
 * Act IV (15.10s - 20.00s): Prism convergence starburst & clean Daylight Horizon Sweep.
 */
function renderAct4Effects(
  ctx: CanvasRenderingContext2D,
  timeSec: number,
  state: VfxState
): void {
  if (timeSec < 15.0) return;

  // Prism convergence burst as cards unite at (960, 410) around 15.55s
  drawRipple(ctx, 960, 410, timeSec - 15.55, 0.85, 220, state.primaryHex);

  // Subtle ambient daylight prism bokeh floating softly behind Finale
  if (timeSec >= 15.6) {
    const fadeIn = clamp01((timeSec - 15.6) / 0.7);
    for (let i = 0; i < 22; i++) {
      const baseX = 280 + detHash(500 + i * 2.9) * 1360;
      const baseY = 180 + detHash(600 + i * 4.3) * 680;
      const dx = Math.sin(timeSec * 0.9 + i) * 24;
      const dy = Math.cos(timeSec * 0.75 + i * 1.3) * 18 - (timeSec - 15.6) * 8;
      const color = i % 3 === 0 ? state.primaryHex : i % 2 === 0 ? state.secondaryHex : '#10B981';
      drawPrismaticDot(ctx, baseX + dx, baseY + dy, 10 + (i % 4) * 5, color, fadeIn * 0.34);
    }
  }

  // Horizon sweep leading orb (16.95s .. 18.15s) along y = 619
  if (timeSec >= 16.95 && timeSec <= 18.45) {
    const p = easeInOutCubic(clamp01((timeSec - 16.95) / 1.2));
    const orbX = 380 + p * 1160;
    const fade = clamp01((18.45 - timeSec) / 0.35);
    drawPrismaticDot(ctx, orbX, 619, 34, state.primaryHex, fade * 0.85);
    drawPrismaticDot(ctx, orbX, 619, 14, '#FFFFFF', fade * 0.95);
  }
}

/**
 * Deterministic Daylight Canvas2D VFX renderer synced to GSAP timeSec.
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
  ctx.globalCompositeOperation = 'source-over';

  renderAct1Effects(ctx, timeSec, state);
  renderAct2CitationTether(ctx, timeSec);
  renderAct3Effects(ctx, timeSec, state);
  renderAct4Effects(ctx, timeSec, state);

  ctx.restore();
}
