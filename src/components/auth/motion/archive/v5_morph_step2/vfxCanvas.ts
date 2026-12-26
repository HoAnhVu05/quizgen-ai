export interface VfxState {
  primaryHex: string;
  secondaryHex: string;
  lightX: number;
  lightY: number;
  warp: number;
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

function drawBloomOrb(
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
  grad.addColorStop(0.35, color);
  grad.addColorStop(1, 'rgba(255,255,255,0)');
  ctx.fillStyle = grad;
  ctx.beginPath();
  ctx.arc(x, y, radius, 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();
}

function drawAnamorphicFlare(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  halfWidth: number,
  color: string,
  alpha: number
): void {
  if (alpha <= 0.01) return;
  ctx.save();
  ctx.globalAlpha = clamp01(alpha);
  const grad = ctx.createLinearGradient(x - halfWidth, y, x + halfWidth, y);
  grad.addColorStop(0, 'rgba(255,255,255,0)');
  grad.addColorStop(0.45, color);
  grad.addColorStop(0.5, '#FFFFFF');
  grad.addColorStop(0.55, color);
  grad.addColorStop(1, 'rgba(255,255,255,0)');
  ctx.fillStyle = grad;
  ctx.fillRect(x - halfWidth, y - 4, halfWidth * 2, 8);
  ctx.restore();
}

/**
 * Form 1 (0.00s - 3.60s): Flowing luminous crystal motes along ribbon + spiral vortex
 * pulling messy glyphs inward toward camera focal point (960, 540).
 */
function renderForm1Vortex(
  ctx: CanvasRenderingContext2D,
  timeSec: number,
  state: VfxState
): void {
  if (timeSec > 4.2) return;

  // Ribbon crystal trail (0.0s .. 2.35s)
  if (timeSec <= 2.35) {
    const fade = clamp01((2.35 - timeSec) / 0.4);
    for (let i = 0; i < 24; i++) {
      const p = (timeSec * 0.55 + i / 24) % 1;
      const x = 180 + p * 1560;
      const y = 540 + Math.sin(p * Math.PI * 2.4 + timeSec * 2.1) * 140;
      const col = i % 3 === 0 ? state.primaryHex : i % 2 === 0 ? state.secondaryHex : '#F59E0B';
      drawBloomOrb(ctx, x, y, 12 + (i % 3) * 5, col, fade * 0.58);
    }
  }

  // Book disintegration vortex spiraling right into camera (2.45s .. 3.75s)
  if (timeSec >= 2.42 && timeSec <= 3.85) {
    const p = clamp01((timeSec - 2.42) / 1.18);
    const fadeOut = clamp01((3.85 - timeSec) / 0.35);
    const inv = 1 - easeInOutCubic(p);

    for (let i = 0; i < 64; i++) {
      const ang = detHash(100 + i * 2.3) * Math.PI * 2 + p * 4.5;
      const dist = (120 + detHash(200 + i * 5.7) * 760) * inv;
      const x = 960 + Math.cos(ang) * dist;
      const y = 540 + Math.sin(ang) * dist * 0.68;
      const col = i % 3 === 0 ? state.primaryHex : i % 2 === 0 ? '#0EA5E9' : '#6366F1';
      drawBloomOrb(ctx, x, y, 8 + (1 - inv) * 14, col, (0.35 + p * 0.6) * fadeOut);
    }
  }
}

/**
 * Form 2 (3.55s - 7.80s): Z-Tunnel speed streaks & 3 Volumetric Light Beam dust motes.
 */
function renderForm2Tunnel(
  ctx: CanvasRenderingContext2D,
  timeSec: number,
  state: VfxState
): void {
  if (timeSec < 3.4 || timeSec > 7.9) return;

  // Radial Z-Tunnel streaks during dolly-in & equalizer punch
  if (state.warp > 0.02) {
    ctx.save();
    ctx.lineCap = 'round';
    for (let i = 0; i < 64; i++) {
      const a = detHash(300 + i * 1.9) * Math.PI * 2;
      const r0 = 110 + detHash(400 + i * 3.1) * 520 + ((timeSec * 420) % 280);
      const r1 = r0 + 60 + state.warp * 150;
      ctx.strokeStyle = i % 2 === 0 ? state.primaryHex : state.secondaryHex;
      ctx.globalAlpha = state.warp * 0.42;
      ctx.lineWidth = 2.5;
      ctx.beginPath();
      ctx.moveTo(960 + Math.cos(a) * r0, 540 + Math.sin(a) * r0);
      ctx.lineTo(960 + Math.cos(a) * r1, 540 + Math.sin(a) * r1);
      ctx.stroke();
    }
    ctx.restore();
  }

  // Light cone motes hovering inside volumetric intersection (4.3s .. 7.6s)
  if (timeSec >= 4.2 && timeSec <= 7.7) {
    const alpha = clamp01((timeSec - 4.2) / 0.4) * clamp01((7.7 - timeSec) / 0.35);
    for (let i = 0; i < 20; i++) {
      const bx = 380 + detHash(500 + i * 4.1) * 1160 + Math.sin(timeSec * 1.1 + i) * 26;
      const by = 260 + detHash(600 + i * 2.7) * 540 + Math.cos(timeSec * 0.9 + i) * 22;
      const c = i % 3 === 0 ? '#F59E0B' : i % 2 === 0 ? state.primaryHex : state.secondaryHex;
      drawBloomOrb(ctx, bx, by, 14 + (i % 4) * 5, c, alpha * 0.42);
    }
  }
}

/**
 * Form 3 (8.90s - 12.20s): Elastic Vibrating Guitar-String Tether connecting
 * Cube Lens formula (580, 520) across the stage to Trang 84 Target (1420, 515).
 */
function renderElasticTether(
  ctx: CanvasRenderingContext2D,
  timeSec: number,
  state: VfxState
): void {
  if (timeSec < 9.1 || timeSec > 12.1) return;

  const shootP = easeOutCubic(clamp01((timeSec - 9.15) / 0.55));
  const fadeOut = clamp01((12.1 - timeSec) / 0.35);

  const x0 = 640;
  const y0 = 518;
  const x1 = 640 + shootP * (1355 - 640);
  const y1 = 515;

  // Damped elastic string vibration after pinning at t = 9.70s
  const dtPin = Math.max(0, timeSec - 9.7);
  const vibAmp = dtPin > 0 ? Math.sin(dtPin * 28) * Math.exp(-dtPin * 3.8) * 54 : 0;

  const ctrlX = (x0 + x1) * 0.5;
  const ctrlY = (y0 + y1) * 0.5 - 68 * (1 - shootP) + vibAmp;

  ctx.save();
  ctx.lineCap = 'round';

  // Soft outer prism glow
  ctx.beginPath();
  ctx.moveTo(x0, y0);
  ctx.quadraticCurveTo(ctrlX, ctrlY, x1, y1);
  ctx.strokeStyle = `${state.primaryHex}44`;
  ctx.globalAlpha = fadeOut;
  ctx.lineWidth = 14;
  ctx.stroke();

  // Tight luminous elastic core
  ctx.strokeStyle = '#10B981';
  ctx.lineWidth = 4;
  ctx.stroke();
  ctx.restore();

  // Traveling verification spark along taut string
  if (shootP < 1) {
    drawBloomOrb(ctx, x1, y1, 28, '#10B981', fadeOut);
  } else {
    const pulseU = (timeSec * 1.4) % 1;
    const inv = 1 - pulseU;
    const px = inv * inv * x0 + 2 * inv * pulseU * ctrlX + pulseU * pulseU * x1;
    const py = inv * inv * y0 + 2 * inv * pulseU * ctrlY + pulseU * pulseU * y1;
    drawBloomOrb(ctx, px, py, 16, '#10B981', fadeOut * 0.9);
    drawBloomOrb(ctx, x1, y1, 20, '#10B981', fadeOut * 0.8);
  }

  // Impact flare when tether pins Trang 84 at 9.70s
  if (dtPin > 0 && dtPin <= 0.75) {
    const rp = easeOutCubic(dtPin / 0.75);
    ctx.save();
    ctx.strokeStyle = '#10B981';
    ctx.globalAlpha = (1 - rp) * 0.78;
    ctx.lineWidth = 3 * (1 - rp);
    ctx.beginPath();
    ctx.arc(1355, 515, 12 + rp * 110, 0, Math.PI * 2);
    ctx.stroke();
    ctx.restore();
    drawAnamorphicFlare(ctx, 1355, 515, 220 * (1 - rp), '#10B981', (1 - rp) * 0.85);
  }
}

/**
 * Form 4 & 5 (12.20s - 20.00s): Magnetic wave sparks across Origami fan
 * + 360° Backlight Halo Rays & Anamorphic Lens Flare behind QuizGen AI crystal emblem.
 */
function renderOrigamiAndFinale(
  ctx: CanvasRenderingContext2D,
  timeSec: number,
  state: VfxState
): void {
  // Magnetic wave sweep sparkles across Origami (13.6s .. 15.6s)
  if (timeSec >= 13.5 && timeSec <= 15.7) {
    const p = easeInOutCubic(clamp01((timeSec - 13.55) / 1.35));
    const waveX = 480 + p * 980;
    const fade = Math.sin(clamp01((timeSec - 13.5) / 2.2) * Math.PI);
    drawBloomOrb(ctx, waveX, 520, 48, '#10B981', fade * 0.65);
    drawAnamorphicFlare(ctx, waveX, 520, 180, state.primaryHex, fade * 0.55);
  }

  // 360° Backlight Halo Rays & Crystal Bokeh (16.40s .. 20.00s)
  if (timeSec >= 16.35) {
    const bloomP = easeOutCubic(clamp01((timeSec - 16.5) / 0.9));
    const cx = 960;
    const cy = 435;

    // Rotating backlight sunbeams
    ctx.save();
    ctx.globalAlpha = bloomP * 0.28;
    for (let i = 0; i < 16; i++) {
      const a = (i / 16) * Math.PI * 2 + timeSec * 0.18;
      const len = 380 + (i % 2) * 180;
      const grad = ctx.createLinearGradient(cx, cy, cx + Math.cos(a) * len, cy + Math.sin(a) * len);
      grad.addColorStop(0, '#FFFFFF');
      grad.addColorStop(0.35, state.primaryHex);
      grad.addColorStop(1, 'rgba(255,255,255,0)');
      ctx.strokeStyle = grad;
      ctx.lineWidth = i % 2 === 0 ? 18 : 9;
      ctx.beginPath();
      ctx.moveTo(cx, cy);
      ctx.lineTo(cx + Math.cos(a) * len, cy + Math.sin(a) * len);
      ctx.stroke();
    }
    ctx.restore();

    // Anamorphic lens flare right on emblem burst (16.75s .. 18.0s)
    const flareDt = timeSec - 16.75;
    if (flareDt >= 0 && flareDt <= 1.25) {
      const f = Math.sin((flareDt / 1.25) * Math.PI);
      drawAnamorphicFlare(ctx, cx, cy, 620 * f + 120, state.secondaryHex, f * 0.78);
    }
  }
}

/**
 * Deterministic Daylight Canvas2D VFX overlay driving particle vortices,
 * elastic spring tethers, anamorphic flares, and rotating backlight rays.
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

  renderForm1Vortex(ctx, timeSec, state);
  renderForm2Tunnel(ctx, timeSec, state);
  renderElasticTether(ctx, timeSec, state);
  renderOrigamiAndFinale(ctx, timeSec, state);

  // Subtle traveling light source glint showing active Key-Light position
  drawBloomOrb(
    ctx,
    state.lightX * 1920,
    state.lightY * 1080,
    85,
    state.secondaryHex,
    0.22
  );

  ctx.restore();
}
