import gsap from 'gsap';

export const TOTAL_DURATION_SEC = 20.0;

export interface MasterMotionState {
  lightX: number;
  lightY: number;
  lightDeg: number;
  rayIntensity: number;
  caustic: number;
  blurX: number;
  blurY: number;
  dofFront: number;
  dofBack: number;
  shakeAmp: number;
  shockwave: number;
  shockOriginX: number;
  shockOriginY: number;
  warp: number;
  chroma: number;
  primaryHex: string;
  secondaryHex: string;
  baseHex: string;
}

export function createInitialMotionState(
  accentColor: string,
  secondaryColor: string
): MasterMotionState {
  return {
    lightX: 0.16,
    lightY: 0.14,
    lightDeg: 115,
    rayIntensity: 0.52,
    caustic: 0.25,
    blurX: 0,
    blurY: 0,
    dofFront: 9,
    dofBack: 5,
    shakeAmp: 0,
    shockwave: 0,
    shockOriginX: 0.5,
    shockOriginY: 0.5,
    warp: 0,
    chroma: 0,
    primaryHex: accentColor || '#008689',
    secondaryHex: secondaryColor || '#0EA5E9',
    baseHex: '#F8FAFC',
  };
}

function query(root: HTMLElement, name: string): HTMLElement | null {
  return root.querySelector(`[data-motion="${name}"]`);
}

function queryAll(root: HTMLElement, name: string): HTMLElement[] {
  return Array.from(root.querySelectorAll(`[data-motion="${name}"]`));
}

/**
 * Builds the 20.0s "Living Prism" continuous 6-Axis Camera, 360° Dynamic Light,
 * Directional Blur, Rack Focus, Anticipation/Overshoot & Shape-Morphing Timeline.
 */
export function buildMasterTimeline(
  stageEl: HTMLElement,
  state: MasterMotionState,
  accentColor: string,
  _secondaryColor: string,
  onComplete: () => void
): { context: gsap.Context; timeline: gsap.core.Timeline } {
  const primary = accentColor || '#008689';
  let timeline!: gsap.core.Timeline;

  const context = gsap.context(() => {
    const cameraRig = query(stageEl, 'camera-rig');

    // Form 1
    const form1 = query(stageEl, 'form1');
    const ribbonSvg = query(stageEl, 'form1-ribbon-svg');
    const ribbonPath = query(stageEl, 'form1-ribbon-path');
    const ribbonCore = query(stageEl, 'form1-ribbon-core');
    const form1Book = query(stageEl, 'form1-book');
    const bookLines = queryAll(stageEl, 'book-warp-line');

    // Form 2
    const form2 = query(stageEl, 'form2');
    const capsule = query(stageEl, 'form2-capsule');
    const eqGroup = query(stageEl, 'form2-eq-group');
    const eqBars = [0, 1, 2, 3, 4, 5].map((i) => query(stageEl, `eq-bar-${i}`));
    const radar = query(stageEl, 'form2-radar');

    // Form 3
    const form3 = query(stageEl, 'form3');
    const cube = query(stageEl, 'form3-cube');
    const shutter = query(stageEl, 'form3-shutter');
    const target = query(stageEl, 'form3-target');

    // Form 4
    const form4 = query(stageEl, 'form4');
    const origamiCards = [0, 1, 2, 3, 4].map((i) => query(stageEl, `origami-${i}`));
    const mercuryNodes = [0, 1, 2].map((i) => query(stageEl, `mercury-node-${i}`));
    const mercuryTicks = [0, 1, 2].map((i) => query(stageEl, `mercury-tick-${i}`));
    const origamiStatusText = query(stageEl, 'origami-status-text');

    // Form 5
    const form5 = query(stageEl, 'form5');
    const halo = query(stageEl, 'form5-halo');
    const emblem = query(stageEl, 'form5-emblem');
    const title = query(stageEl, 'form5-title');
    const tagline = query(stageEl, 'form5-tagline');

    timeline = gsap.timeline({
      paused: true,
      onComplete,
    });

    timeline.call(
      () => {
        if (origamiStatusText) origamiStatusText.textContent = 'Đảo Fisher-Yates · OMR';
      },
      [],
      0
    );

    // ===================== GLOBAL CONTINUOUS 360° ORBITING KEY-LIGHT =====================
    timeline
      .to(state, { lightX: 0.86, lightY: 0.38, lightDeg: 265, rayIntensity: 0.72, duration: 3.6, ease: 'sine.inOut' }, 0)
      .to(state, { lightX: 0.5, lightY: 0.12, lightDeg: 410, rayIntensity: 0.96, caustic: 0.9, duration: 4.2, ease: 'sine.inOut' }, 3.6)
      .to(state, { lightX: 0.24, lightY: 0.88, lightDeg: 520, rayIntensity: 0.45, caustic: 0.35, duration: 1.3, ease: 'power2.inOut' }, 7.8)
      .to(state, { lightX: 0.78, lightY: 0.24, lightDeg: 615, rayIntensity: 0.7, duration: 3.1, ease: 'sine.inOut' }, 9.1)
      .to(state, { lightX: 0.22, lightY: 0.22, lightDeg: 785, rayIntensity: 0.82, caustic: 0.6, duration: 4.2, ease: 'sine.inOut' }, 12.2)
      .to(state, { lightX: 0.5, lightY: 0.4, lightDeg: 920, rayIntensity: 0.95, caustic: 0.45, duration: 3.6, ease: 'power2.out' }, 16.4);

    // ===================== FORM 1 (0.00s - 3.65s): MACRO RIBBON -> 3D BOOK -> VORTEX =====================
    timeline.set(cameraRig, { x: 480, y: -35, scale: 2.15, rotateZ: -14, rotateX: 4, rotateY: -6 }, 0);
    if (ribbonPath && ribbonCore) {
      timeline.set([ribbonPath, ribbonCore], { strokeDasharray: 2200, strokeDashoffset: 2200 }, 0);
      timeline.to([ribbonPath, ribbonCore], { strokeDashoffset: 0, duration: 1.5, ease: 'power3.out' }, 0.05);
    }

    // Macro tracking along curved ribbon, then Whip-Zoom-Out to full 3D Book
    timeline.to(cameraRig, { x: -340, y: 25, rotateZ: -7, duration: 1.32, ease: 'power2.inOut' }, 0.05);
    timeline.to(state, { blurX: 16, blurY: 4, dofFront: 14, duration: 0.2, yoyo: true, repeat: 1 }, 1.38);
    timeline.to(
      cameraRig,
      { x: 0, y: 0, scale: 1.0, rotateZ: 0, rotateX: 8, rotateY: -8, duration: 0.65, ease: 'expo.inOut' },
      1.36
    );
    timeline.to(ribbonSvg, { scale: 0.35, opacity: 0, rotation: 22, duration: 0.5, ease: 'expo.in' }, 1.55);

    // 3D Glass Book erupts with Anticipation + Overshoot
    timeline.fromTo(
      form1Book,
      { scale: 0.42, rotateY: 48, rotateX: -24, opacity: 0 },
      { scale: 1, rotateY: -8, rotateX: 6, opacity: 1, duration: 0.66, ease: 'back.out(1.55)' },
      1.68
    );

    // Book pages peel upward into vortex camera tunnel
    timeline.to(bookLines, { y: -120, scale: 0.65, opacity: 0, stagger: 0.08, duration: 0.65, ease: 'expo.in' }, 2.45);
    timeline.to(form1Book, { scale: 0.52, rotateX: 52, opacity: 0, duration: 0.55, ease: 'expo.in' }, 2.65);
    timeline.to(state, { warp: 0.92, chroma: 0.7, blurX: 10, blurY: 10, duration: 0.42, yoyo: true, repeat: 1 }, 2.85);
    timeline.to(
      cameraRig,
      { scale: 1.95, rotateZ: 10, rotateX: 28, duration: 0.72, ease: 'expo.in' },
      2.92
    );
    timeline.set(form1, { opacity: 0 }, 3.6);

    // ===================== FORM 2 (3.55s - 7.80s): CAPSULE -> 6 ELASTIC BARS -> RADAR =====================
    timeline.set(form2, { opacity: 1 }, 3.55);
    timeline.set(cameraRig, { x: 0, y: 0, scale: 0.92, rotateX: 34, rotateY: 0, rotateZ: -8 }, 3.58);
    timeline.to(
      cameraRig,
      { scale: 1.0, rotateX: 8, rotateZ: 0, duration: 0.85, ease: 'power4.out' },
      3.62
    );
    timeline.to(state, { dofFront: 3, dofBack: 8, duration: 0.6 }, 3.65);

    // Anticipation squish then dramatic horizontal stretch (88px -> 1280px)
    timeline.fromTo(capsule, { scale: 0.2, opacity: 0 }, { scale: 1, opacity: 1, duration: 0.35, ease: 'back.out(1.8)' }, 3.58);
    timeline.to(capsule, { width: 64, height: 112, duration: 0.14, ease: 'power2.in' }, 3.92);
    timeline.to(state, { blurX: 20, duration: 0.15, yoyo: true, repeat: 1 }, 4.04);
    timeline.to(capsule, { width: 1280, height: 42, duration: 0.38, ease: 'expo.out' }, 4.06);

    // Transform stretched bar into 6 dynamic Equalizer Bloom bars
    timeline.to(capsule, { scaleY: 0.15, opacity: 0, duration: 0.25, ease: 'power2.in' }, 4.5);
    timeline.set(eqGroup, { opacity: 1 }, 4.55);
    timeline.fromTo(
      eqBars,
      { scaleY: 0.08, opacity: 0 },
      { scaleY: 1, opacity: 1, duration: 0.56, stagger: 0.06, ease: 'back.out(1.65)' },
      4.56
    );
    // Live equalizer wave bounce
    eqBars.forEach((bar, i) => {
      timeline.to(
        bar,
        { scaleY: i % 2 === 0 ? 1.24 : 0.72, duration: 0.52, yoyo: true, repeat: 2, ease: 'sine.inOut' },
        5.12 + i * 0.08
      );
    });
    timeline.to(state, { dofFront: 10, duration: 0.6 }, 4.9);

    // Curl inward into spinning 360° Radar Ring -> snap to Seed
    timeline.to(eqGroup, { scale: 0.28, opacity: 0, rotation: 90, duration: 0.42, ease: 'expo.in' }, 6.35);
    timeline.fromTo(
      radar,
      { scale: 0.35, rotation: -120, opacity: 0 },
      { scale: 1, rotation: 45, opacity: 1, duration: 0.58, ease: 'back.out(1.5)' },
      6.62
    );
    timeline.set(state, { shockOriginX: 0.5, shockOriginY: 0.5, shockwave: 0.01 }, 6.72);
    timeline.to(state, { shockwave: 1, duration: 0.55, ease: 'power2.out' }, 6.72);
    timeline.to(radar, { scale: 0.18, x: -480, opacity: 0, duration: 0.45, ease: 'expo.in' }, 7.38);
    timeline.set(form2, { opacity: 0 }, 7.82);

    // ===================== FORM 3 (7.78s - 12.20s): LOW-ANGLE CUBE + WHIP-PAN TETHER =====================
    timeline.set(form3, { opacity: 1 }, 7.78);
    timeline.set(cameraRig, { x: 420, y: 40, scale: 1.38, rotateX: -18, rotateY: 16, rotateZ: -3 }, 7.78);

    timeline.fromTo(
      cube,
      { scale: 0.35, rotateY: -35, opacity: 0 },
      { scale: 1, rotateY: 0, opacity: 1, duration: 0.62, ease: 'back.out(1.5)' },
      7.82
    );
    timeline.set(state, { shakeAmp: 12 }, 7.95);
    timeline.to(state, { shakeAmp: 0, duration: 0.25, ease: 'power2.out' }, 7.98);

    // Mechanical front shutter swings open -108° revealing glowing equation
    timeline.to(shutter, { rotateY: -108, opacity: 0.15, duration: 0.72, ease: 'expo.inOut' }, 8.35);

    // Whip-Pan horizontally chasing Elastic Guitar String across to Trang 84 Target!
    timeline.to(state, { blurX: 24, chroma: 0.85, duration: 0.26, yoyo: true, repeat: 1 }, 9.18);
    timeline.to(
      cameraRig,
      { x: -160, y: 0, scale: 0.92, rotateX: 4, rotateY: -10, rotateZ: 0, duration: 0.75, ease: 'expo.inOut' },
      9.12
    );
    // Elastic target node impact jiggle + micro shake at 9.70s
    timeline.set(state, { shakeAmp: 14, shockOriginX: 1355 / 1920, shockOriginY: 515 / 1080, shockwave: 0.01 }, 9.7);
    timeline.to(state, { shakeAmp: 0, duration: 0.28 }, 9.74);
    timeline.to(state, { shockwave: 1, duration: 0.55, ease: 'power2.out' }, 9.7);
    timeline.fromTo(
      target,
      { scale: 1, rotateZ: 0 },
      { scale: 1.09, rotateZ: 3.5, duration: 0.12, yoyo: true, repeat: 1, ease: 'power2.out' },
      9.7
    );

    // Collapse Form 3 cleanly into Crane-Up transition
    timeline.to([cube, target], { scale: 0.45, x: 0, opacity: 0, duration: 0.46, ease: 'expo.in' }, 11.72);
    timeline.set(form3, { opacity: 0 }, 12.2);

    // ===================== FORM 4 (12.18s - 16.40s): ORIGAMI FAN + MERCURY WAVE =====================
    timeline.set(form4, { opacity: 1 }, 12.18);
    timeline.set(cameraRig, { x: 0, y: 65, scale: 0.88, rotateX: 18, rotateY: 0, rotateZ: 10 }, 12.18);
    timeline.to(state, { blurY: 14, duration: 0.22, yoyo: true, repeat: 1 }, 12.2);
    timeline.to(cameraRig, { y: 0, scale: 1.02, rotateX: 4, rotateZ: -2, duration: 0.88, ease: 'power4.out' }, 12.22);

    // 5-Leaf 3D Origami Fan unfolds with follow-through stagger
    const fanAngles = [-22, -11, 0, 11, 22];
    const fanXs = [-230, -115, 0, 115, 230];
    origamiCards.forEach((card, i) => {
      timeline.fromTo(
        card,
        { scaleX: 0.16, scaleY: 0.65, x: 0, rotation: 0, opacity: 0 },
        {
          scaleX: 1,
          scaleY: 1,
          x: fanXs[i],
          rotation: fanAngles[i],
          opacity: 1,
          duration: 0.72,
          ease: 'back.out(1.45)',
        },
        12.28 + i * 0.075
      );
    });

    // Mercury wave morph: Circle -> Elongated Bar -> Solid Emerald Check Pill + Mexican Wave!
    mercuryNodes.forEach((node, nIdx) => {
      const t = 13.6 + nIdx * 0.18;
      timeline.to(node, { width: 280, height: 24, backgroundColor: `${primary}38`, duration: 0.34, ease: 'expo.inOut' }, t);
      timeline.to(
        node,
        { width: 58, height: 58, backgroundColor: '#10B981', borderColor: '#10B981', duration: 0.36, ease: 'back.out(1.8)' },
        t + 0.42
      );
      timeline.to(mercuryTicks[nIdx], { opacity: 1, scale: 1, duration: 0.25 }, t + 0.5);
    });

    // Follow-through wave ripple across all 5 origami leaves
    origamiCards.forEach((card, i) => {
      timeline.to(card, { y: -26, duration: 0.2, yoyo: true, repeat: 1, ease: 'sine.inOut' }, 13.85 + i * 0.08);
    });
    timeline.call(() => {
      if (origamiStatusText) origamiStatusText.textContent = 'Trưởng bộ môn Đã duyệt ✓';
    }, [], 14.65);

    // Origami leaves collapse inward to Liquid Prism Center (15.85s -> 16.40s)
    timeline.to(
      origamiCards,
      { x: 0, rotation: 0, scale: 0.22, opacity: 0, duration: 0.48, stagger: 0.04, ease: 'expo.in' },
      15.88
    );
    timeline.set(form4, { opacity: 0 }, 16.4);

    // ===================== FORM 5 (16.38s - 20.00s): BARREL ZOOM + 360° BACKLIGHT EMBLEM =====================
    timeline.set(form5, { opacity: 1 }, 16.38);
    timeline.set(cameraRig, { x: 0, y: 0, scale: 1.46, rotateZ: -8, rotateX: 0, rotateY: 0 }, 16.38);
    timeline.to(state, { blurX: 12, blurY: 12, chroma: 0.95, shockOriginX: 0.5, shockOriginY: 0.42, shockwave: 0.01, duration: 0.18 }, 16.4);
    timeline.to(state, { blurX: 0, blurY: 0, chroma: 0, shockwave: 1, duration: 0.65, ease: 'power2.out' }, 16.6);
    timeline.to(cameraRig, { scale: 1, rotateZ: 0, duration: 0.78, ease: 'expo.out' }, 16.42);

    timeline.fromTo(
      emblem,
      { scale: 0.2, rotateY: -120, opacity: 0 },
      { scale: 1, rotateY: 0, opacity: 1, duration: 0.76, ease: 'back.out(1.65)' },
      16.45
    );
    timeline.fromTo(halo, { scale: 0.3, opacity: 0 }, { scale: 1.15, opacity: 1, duration: 0.9, ease: 'power3.out' }, 16.5);
    timeline.set(state, { shakeAmp: 10 }, 16.75);
    timeline.to(state, { shakeAmp: 0, duration: 0.25 }, 16.78);

    // Variable-Stretch Kinetic Typography
    timeline.fromTo(
      title,
      { scaleX: 1.32, scaleY: 0.78, letterSpacing: '0.16em', opacity: 0 },
      { scaleX: 1, scaleY: 1, letterSpacing: '-0.04em', opacity: 1, duration: 0.68, ease: 'expo.out' },
      16.82
    );
    timeline.fromTo(
      tagline,
      { y: 24, opacity: 0 },
      { y: 0, opacity: 1, duration: 0.55, ease: 'power3.out' },
      17.35
    );

    // Gentle Steadicam finish hold until 20.00s
    timeline.to({}, { duration: 2.0 }, 18.0);
  }, stageEl);

  return { context, timeline };
}
