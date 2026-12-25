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

const COMETS: ReadonlyArray<{ bezier: CubicSpec; color: string; start: number; arrive: number }> = [
  {
    bezier: { x0: 500, y0: 95, cx1: 365, cy1: 245, cx2: 465, cy2: 430, x1: 620, y1: 514 },
    color: '#F59E0B',
    start: 0.14,
    arrive: 1.02,
  },
  {
    bezier: { x0: 1215, y0: 80, cx1: 985, cy1: 190, cx2: 880, cy2: 365, x1: 820, y1: 510 },
    color: '#22D3EE',
    start: 0.28,
    arrive: 1.16,
  },
  {
    bezier: { x0: 1540, y0: 185, cx1: 1300, cy1: 230, cx2: 1135, cy2: 380, x1: 1040, y1: 514 },
    color: '#FB7185',
    start: 0.42,
    arrive: 1.3,
  },
];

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
  grad.addColorStop(0.28, color);
  grad.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = grad;
  ctx.beginPath();
  ctx.arc(x, y, radius, 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();
}

function drawSparkBurst(
  ctx: CanvasRenderingContext2D,
  ox: number,
  oy: number,
  elapsed: number,
  duration: number,
  count: number,
  maxSpeed: number,
  color: string,
  seedOffset: number,
  upwardBias = 0
): void {
  if (elapsed < 0 || elapsed > duration) return;
  const p = elapsed / duration;
  const fade = 1 - easeOutCubic(p);

  ctx.save();
  ctx.lineCap = 'round';
  for (let i = 0; i < count; i++) {
    const r1 = detHash(seedOffset + i * 3.1);
    const r2 = detHash(seedOffset + i * 7.7);
    const angle = r1 * Math.PI * 2;
    const speed = (0.35 + r2 * 0.65) * maxSpeed;
    const dist = speed * easeOutCubic(p);
    const x = ox + Math.cos(angle) * dist;
    const y = oy + Math.sin(angle) * dist - upwardBias * elapsed * 120 + p * p * 75;
    const tailDist = Math.max(0, dist - (18 + r2 * 26) * fade);
    const tx = ox + Math.cos(angle) * tailDist;
    const ty = oy + Math.sin(angle) * tailDist - upwardBias * Math.max(0, elapsed - 0.06) * 120 + p * p * 75;

    ctx.strokeStyle = i % 4 === 0 ? '#FFFFFF' : color;
    ctx.globalAlpha = fade * (0.55 + r1 * 0.45);
    ctx.lineWidth = 1.8 + r2 * 2.4;
    ctx.beginPath();
    ctx.moveTo(tx, ty);
    ctx.lineTo(x, y);
    ctx.stroke();
  }
  ctx.restore();
}

function renderComets(ctx: CanvasRenderingContext2D, timeSec: number): void {
  if (timeSec > 2.55) return;

  for (let idx = 0; idx < COMETS.length; idx++) {
    const c = COMETS[idx];
    const span = c.arrive - c.start;

    if (timeSec >= c.start && timeSec <= c.arrive + 0.55) {
      const headU = easeOutCubic((timeSec - c.start) / span);
      const tailLag = Math.max(0, (timeSec - c.arrive) * 1.9);
      const tailU = clamp01(Math.max(tailLag, headU - 0.42));

      if (headU > tailU + 0.01) {
        const segs = 28;
        ctx.save();
        ctx.lineCap = 'round';

        // Outer neon plasma ribbon + hot inner filament
        for (let pass = 0; pass < 2; pass++) {
          ctx.beginPath();
          for (let s = 0; s <= segs; s++) {
            const u = tailU + (s / segs) * (headU - tailU);
            const pt = evalCubic(c.bezier, u);
            if (s === 0) ctx.moveTo(pt.x, pt.y);
            else ctx.lineTo(pt.x, pt.y);
          }
          ctx.strokeStyle = pass === 0 ? c.color : '#FFFFFF';
          ctx.globalAlpha = (pass === 0 ? 0.52 : 0.92) * (1 - clamp01((timeSec - c.arrive) * 1.8));
          ctx.lineWidth = pass === 0 ? 14 : 3.2;
          ctx.stroke();
        }
        ctx.restore();

        // Deterministic shedding sparks along comet head
        if (headU < 1) {
          const headPt = evalCubic(c.bezier, headU);
          drawGlowOrb(ctx, headPt.x, headPt.y, 44, c.color, 0.95);
          ctx.save();
          for (let sp = 0; sp < 14; sp++) {
            const age = ((timeSec * 3.5 + sp * 0.07) % 0.45);
            const emitU = clamp01(headU - age * 0.25);
            const origin = evalCubic(c.bezier, emitU);
            const h1 = detHash(idx * 50 + sp * 2.3) - 0.5;
            const h2 = detHash(idx * 50 + sp * 5.9) - 0.5;
            const sx = origin.x + h1 * age * 140;
            const sy = origin.y + h2 * age * 110 + age * age * 120;
            ctx.fillStyle = sp % 3 === 0 ? '#FFFFFF' : c.color;
            ctx.globalAlpha = clamp01(1 - age / 0.45) * 0.85;
            ctx.beginPath();
            ctx.arc(sx, sy, 2.2, 0, Math.PI * 2);
            ctx.fill();
          }
          ctx.restore();
        }
      }
    }

    // Impact burst + horizontal specular edge flare when comet lands on Prompt Bar
    const hitElapsed = timeSec - c.arrive;
    if (hitElapsed >= 0 && hitElapsed <= 0.85) {
      drawSparkBurst(ctx, c.bezier.x1, c.bezier.y1, hitElapsed, 0.72, 22, 165, c.color, idx * 100 + 7, 0.55);
      const flareAlpha = Math.max(0, 1 - hitElapsed / 0.45);
      if (flareAlpha > 0.01) {
        ctx.save();
        ctx.globalAlpha = flareAlpha * 0.9;
        const flare = ctx.createLinearGradient(c.bezier.x1 - 180, c.bezier.y1, c.bezier.x1 + 180, c.bezier.y1);
        flare.addColorStop(0, 'rgba(0,0,0,0)');
        flare.addColorStop(0.5, c.color);
        flare.addColorStop(1, 'rgba(0,0,0,0)');
        ctx.fillStyle = flare;
        ctx.fillRect(c.bezier.x1 - 180, c.bezier.y1 - 3, 360, 6);
        ctx.restore();
        drawGlowOrb(ctx, c.bezier.x1, c.bezier.y1, 70 * (1 - hitElapsed / 0.5), c.color, flareAlpha * 0.8);
      }
    }
  }
}

function renderWarpStreaks(ctx: CanvasRenderingContext2D, timeSec: number, warp: number): void {
  const sendBurstElapsed = timeSec - 4.42;
  if (sendBurstElapsed >= 0 && sendBurstElapsed <= 0.65) {
    drawSparkBurst(ctx, 1463, 622, sendBurstElapsed, 0.58, 30, 240, '#22D3EE', 900);
    drawGlowOrb(ctx, 1463, 622, 110 * (1 - sendBurstElapsed / 0.55), '#22D3EE', 0.85 * (1 - sendBurstElapsed / 0.55));
  }

  if (warp <= 0.02) return;
  ctx.save();
  ctx.lineCap = 'round';
  for (let i = 0; i < 72; i++) {
    const a = detHash(1400 + i * 1.9) * Math.PI * 2;
    const baseR = 140 + detHash(1500 + i * 3.3) * 520;
    const speed = 420 + detHash(1600 + i * 4.7) * 520;
    const r0 = baseR + ((timeSec * speed) % 360);
    const r1 = r0 + 55 + warp * 150;
    ctx.strokeStyle = i % 3 === 0 ? '#FFFFFF' : i % 2 === 0 ? '#22D3EE' : '#F59E0B';
    ctx.globalAlpha = warp * (0.28 + detHash(1700 + i) * 0.45);
    ctx.lineWidth = 1.5 + detHash(1800 + i) * 2.2;
    ctx.beginPath();
    ctx.moveTo(960 + Math.cos(a) * r0, 540 + Math.sin(a) * r0);
    ctx.lineTo(960 + Math.cos(a) * r1, 540 + Math.sin(a) * r1);
    ctx.stroke();
  }
  ctx.restore();
}

function renderIsometricPackets(ctx: CanvasRenderingContext2D, timeSec: number): void {
  if (timeSec < 5.0 || timeSec > 9.65) return;
  const fadeIn = clamp01((timeSec - 5.05) / 0.45);
  const fadeOut = clamp01((9.65 - timeSec) / 0.35);
  const alpha = fadeIn * fadeOut;
  if (alpha <= 0.01) return;

  for (let i = 0; i < 24; i++) {
    const speed = 0.24 + detHash(2100 + i * 2.1) * 0.22;
    const prog = (timeSec * speed + detHash(2200 + i * 5.7)) % 1;
    const x = 360 + detHash(2300 + i * 3.9) * 540 + Math.sin(timeSec * 1.8 + i) * 18;
    const y = 820 - prog * 620;
    const packetAlpha = Math.sin(prog * Math.PI) * alpha * 0.72;
    const color = i % 3 === 0 ? '#F59E0B' : '#22D3EE';
    drawGlowOrb(ctx, x, y, 16 + (i % 3) * 6, color, packetAlpha);
  }
}

function renderSwatchRipples(ctx: CanvasRenderingContext2D, timeSec: number): void {
  const clicks = [
    { t: 11.4, x: 1571, y: 389, color: '#E11D48', seed: 3100 },
    { t: 13.1, x: 1623, y: 389, color: '#0284C7', seed: 3400 },
  ];

  for (const ck of clicks) {
    const dt = timeSec - ck.t;
    if (dt >= 0 && dt <= 0.85) {
      const p = dt / 0.85;
      const e = easeOutCubic(p);
      ctx.save();
      ctx.strokeStyle = ck.color;
      ctx.globalAlpha = (1 - e) * 0.9;
      ctx.lineWidth = 4 * (1 - p);
      ctx.beginPath();
      ctx.arc(ck.x, ck.y, 18 + e * 145, 0, Math.PI * 2);
      ctx.stroke();

      ctx.strokeStyle = '#FFFFFF';
      ctx.globalAlpha = (1 - e) * 0.65;
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(ck.x, ck.y, 10 + e * 85, 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();

      drawSparkBurst(ctx, ck.x, ck.y, dt, 0.62, 18, 125, ck.color, ck.seed);
    }
  }
}

function renderSingularityAndAct4(ctx: CanvasRenderingContext2D, timeSec: number): void {
  // Singularity Vortex Implosion (14.70s..15.26s)
  if (timeSec >= 14.68 && timeSec <= 15.26) {
    const p = clamp01((timeSec - 14.68) / 0.56);
    const inv = 1 - easeOutCubic(p);
    for (let i = 0; i < 96; i++) {
      const baseAngle = detHash(4100 + i * 2.7) * Math.PI * 2 + p * 3.8;
      const dist = (180 + detHash(4200 + i * 4.1) * 760) * inv;
      const x = 960 + Math.cos(baseAngle) * dist;
      const y = 540 + Math.sin(baseAngle) * dist * 0.72;
      const color = i % 2 === 0 ? '#22D3EE' : '#F59E0B';
      drawGlowOrb(ctx, x, y, 10 + p * 12, color, 0.55 + p * 0.45);
    }
    drawGlowOrb(ctx, 960, 540, 40 + p * 190, '#22D3EE', p * 0.95);
  }

  // Supernova Detonation + Blinding Energy Slit Flash (15.20s..15.85s)
  const flashDt = timeSec - 15.22;
  if (flashDt >= 0 && flashDt <= 0.75) {
    const p = flashDt / 0.75;
    const fade = Math.max(0, 1 - easeOutCubic(p));
    ctx.save();
    ctx.globalAlpha = fade;
    const slitGrad = ctx.createLinearGradient(0, 540, 1920, 540);
    slitGrad.addColorStop(0, 'rgba(0,0,0,0)');
    slitGrad.addColorStop(0.5, '#FFFFFF');
    slitGrad.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = slitGrad;
    ctx.fillRect(0, 534 - fade * 12, 1920, 12 + fade * 24);
    ctx.restore();
    drawSparkBurst(ctx, 960, 540, flashDt, 0.72, 42, 420, '#22D3EE', 4900);
  }

  // Elliptical Orbital Stardust behind Morph Split Logo (15.35s..17.55s)
  if (timeSec >= 15.35 && timeSec <= 17.65) {
    const alpha = clamp01((timeSec - 15.35) / 0.45) * clamp01((17.65 - timeSec) / 0.35);
    if (alpha > 0.01) {
      for (let i = 0; i < 56; i++) {
        const ang = detHash(5100 + i * 3.1) * Math.PI * 2 + timeSec * (0.28 + (i % 3) * 0.08);
        const rx = 240 + detHash(5200 + i * 2.2) * 580;
        const ry = 85 + detHash(5300 + i * 5.3) * 210;
        const x = 960 + Math.cos(ang) * rx;
        const y = 470 + Math.sin(ang) * ry;
        const c = i % 3 === 0 ? '#818CF8' : i % 2 === 0 ? '#22D3EE' : '#FFFFFF';
        drawGlowOrb(ctx, x, y, 6 + (i % 4) * 3, c, alpha * 0.65);
      }
    }
  }

  // Plasma Orb Sweep Beam Flare across OrbLineReveal (17.45s..19.25s)
  if (timeSec >= 17.42 && timeSec <= 19.35) {
    const rawSweep = clamp01((timeSec - 17.45) / 1.45);
    const sweepP = easeInOutCubic(rawSweep);
    const orbX = 350 + sweepP * 1220;
    const orbY = 496;
    const tailFade = clamp01((19.35 - timeSec) / 0.35);

    if (rawSweep > 0 && rawSweep <= 1) {
      const orbFade = (rawSweep < 1 ? 1 : 0.4) * tailFade;
      drawGlowOrb(ctx, orbX, orbY, 96, '#22D3EE', orbFade * 0.92);

      // Anamorphic horizontal cyan lens flare
      ctx.save();
      ctx.globalAlpha = orbFade * 0.78;
      const lens = ctx.createLinearGradient(orbX - 240, orbY, orbX + 240, orbY);
      lens.addColorStop(0, 'rgba(0,0,0,0)');
      lens.addColorStop(0.5, '#FFFFFF');
      lens.addColorStop(1, 'rgba(0,0,0,0)');
      ctx.fillStyle = lens;
      ctx.fillRect(orbX - 240, orbY - 2.5, 480, 5);
      ctx.restore();

      // Shed sparks behind orb
      if (sweepP < 0.99) {
        ctx.save();
        for (let i = 0; i < 16; i++) {
          const age = (timeSec * 2.8 + i * 0.08) % 0.55;
          const sx = orbX - age * 140 - detHash(6100 + i) * 30;
          const sy = orbY + (detHash(6200 + i * 3.7) - 0.5) * age * 110;
          ctx.fillStyle = i % 2 === 0 ? '#FFFFFF' : '#22D3EE';
          ctx.globalAlpha = clamp01(1 - age / 0.55) * 0.8 * tailFade;
          ctx.beginPath();
          ctx.arc(sx, sy, 2.4, 0, Math.PI * 2);
          ctx.fill();
        }
        ctx.restore();
      }
    }
  }
}

/**
 * Deterministic additive-blended Canvas2D VFX renderer synced to GSAP timeSec.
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

  renderComets(ctx, timeSec);
  renderWarpStreaks(ctx, timeSec, state.warp);
  renderIsometricPackets(ctx, timeSec);
  renderSwatchRipples(ctx, timeSec);
  renderSingularityAndAct4(ctx, timeSec);

  // Micro cursor telemetry click glow at 3.15s
  const modelClickDt = timeSec - 3.15;
  if (modelClickDt >= 0 && modelClickDt <= 0.45) {
    drawSparkBurst(ctx, 1210, 278, modelClickDt, 0.42, 12, 75, state.secondaryHex, 7100);
  }

  ctx.restore();
}
