import gsap from 'gsap';
import { ISO_LAYERS } from './MotionStageLayers';

export const TOTAL_DURATION_SEC = 20.5;

const PROMPT_STRING =
  'Tạo bộ đề thi Kinh tế Vi mô chuẩn Bloom từ giáo trình PDF, kèm phiếu OMR';

export interface MasterMotionState {
  shockwave: number;
  shockOriginX: number;
  shockOriginY: number;
  warp: number;
  primaryHex: string;
  secondaryHex: string;
  baseHex: string;
}

export function createInitialMotionState(
  accentColor: string,
  secondaryColor: string
): MasterMotionState {
  return {
    shockwave: 0,
    shockOriginX: 0.5,
    shockOriginY: 0.5,
    warp: 0,
    primaryHex: accentColor || '#008689',
    secondaryHex: secondaryColor || '#0EA5E9',
    baseHex: '#030712',
  };
}

function query(root: HTMLElement, name: string): HTMLElement | null {
  return root.querySelector(`[data-motion="${name}"]`);
}

function queryAll(root: HTMLElement, name: string): HTMLElement[] {
  return Array.from(root.querySelectorAll(`[data-motion="${name}"]`));
}

/**
 * Builds the continuous 20.5s 3D GSAP master choreography across all 4 Acts
 * without lazy fade cuts, syncing DOM 3D transforms with WebGL & VFX states.
 */
export function buildMasterTimeline(
  stageEl: HTMLElement,
  state: MasterMotionState,
  accentColor: string,
  secondaryColor: string,
  onComplete: () => void
): { context: gsap.Context; timeline: gsap.core.Timeline } {
  const swatches = [
    { name: 'Theme Hiện Tại', primary: accentColor || '#008689', badge: secondaryColor || '#0D9488' },
    { name: 'Xuân Đinh Mùi', primary: '#B82025', badge: '#E11D48' },
    { name: 'Mùa Đông UTH', primary: '#2563A6', badge: '#0284C7' },
  ];

  let timeline!: gsap.core.Timeline;

  const context = gsap.context(() => {
    const act1 = query(stageEl, 'act1');
    const act2 = query(stageEl, 'act2');
    const act3 = query(stageEl, 'act3');
    const act4 = query(stageEl, 'act4');
    const fxLayer = query(stageEl, 'fx-layer');

    const greetRow = query(stageEl, 'greet-row');
    const greetWords = queryAll(stageEl, 'greet-word');
    const greetSparkle = query(stageEl, 'greet-sparkle');
    const promptBar = query(stageEl, 'prompt-bar');
    const promptImpactEdge = query(stageEl, 'prompt-impact-edge');
    const promptGlare = query(stageEl, 'prompt-glare');
    const promptText = query(stageEl, 'prompt-text');
    const promptPlaceholder = query(stageEl, 'prompt-placeholder');
    const promptCaret = query(stageEl, 'prompt-caret');
    const promptDropdown = query(stageEl, 'prompt-dropdown');
    const dropdownOpt0 = query(stageEl, 'dropdown-opt-0');
    const sendBtn = query(stageEl, 'send-btn');
    const cap1 = query(stageEl, 'cap-1');

    const isoStack = query(stageEl, 'iso-stack');
    const isoLayers = ISO_LAYERS.map((l) => query(stageEl, `iso-layer-${l.id}`));
    const isoGlares = queryAll(stageEl, 'iso-glare');
    const pdfScan = query(stageEl, 'pdf-scan');
    const isoBloomBars = queryAll(stageEl, 'iso-bloom-bar');
    const isoCodePills = queryAll(stageEl, 'iso-code-pill');
    const isoCallouts = queryAll(stageEl, 'iso-callout');
    const isoLines = queryAll(stageEl, 'iso-line');
    const isoCalloutTexts = queryAll(stageEl, 'iso-callout-text');
    const cap2 = query(stageEl, 'cap-2');

    const studioLeft = query(stageEl, 'studio-left');
    const studioRight = query(stageEl, 'studio-right');
    const studioCard = query(stageEl, 'studio-card');
    const studioGlare = query(stageEl, 'studio-glare');
    const studioWords = queryAll(stageEl, 'studio-headline-word');
    const studioStat = query(stageEl, 'studio-stat');
    const statCounter = query(stageEl, 'stat-counter');
    const studioBars = queryAll(stageEl, 'studio-bloom-bar');
    const studioSteps = queryAll(stageEl, 'studio-step');
    const studioChecks = queryAll(stageEl, 'studio-step-check');
    const swatchEls = [0, 1, 2, 3, 4].map((i) => query(stageEl, `theme-swatch-${i}`));
    const themeName = query(stageEl, 'theme-name');
    const cap3 = query(stageEl, 'cap-3');

    const energySlit = query(stageEl, 'energy-slit');
    const act4Phase1 = query(stageEl, 'act4-phase1');
    const act4Phase2 = query(stageEl, 'act4-phase2');
    const wordQuiz = query(stageEl, 'word-quiz');
    const wordGen = query(stageEl, 'word-gen');
    const logoSlot = query(stageEl, 'logo-slot');
    const logoCard = query(stageEl, 'logo-card');
    const logoGlare = query(stageEl, 'logo-glare');
    const featurePills = queryAll(stageEl, 'feature-pill');
    const orbHeadline = query(stageEl, 'orb-headline');
    const orbBeam = query(stageEl, 'orb-beam');
    const orbHead = query(stageEl, 'orb-head');
    const orbSub = query(stageEl, 'orb-sub');
    const finalCta = query(stageEl, 'final-cta');

    const cursor = query(stageEl, 'cursor');
    const cursorRipple = query(stageEl, 'cursor-ripple');

    timeline = gsap.timeline({
      paused: true,
      onComplete,
    });

    // Ensure clean initial dynamic text & theme variables on seek(0)
    timeline.set(act3, { '--qg-primary': swatches[0].primary, '--qg-badge': swatches[0].badge }, 0);
    timeline.call(
      () => {
        if (promptText) promptText.textContent = '';
        if (statCounter) statCounter.textContent = '0';
        if (themeName) themeName.textContent = swatches[0].name;
      },
      [],
      0
    );

    // ===================== ACT 1: COMET PROMPT (0.00s - 4.45s) =====================
    timeline.fromTo(
      greetSparkle,
      { scale: 0, rotation: -60, opacity: 0 },
      { scale: 1, rotation: 0, opacity: 1, duration: 0.45, ease: 'back.out(2)' },
      0.06
    );
    timeline.fromTo(
      greetWords,
      { y: 68, opacity: 0 },
      { y: 0, opacity: 1, duration: 0.48, stagger: 0.075, ease: 'power4.out' },
      0.1
    );
    timeline.fromTo(
      promptBar,
      { y: 46, rotateX: 16, scale: 0.94, opacity: 0 },
      { y: 0, rotateX: 0, scale: 1, opacity: 1, duration: 0.58, ease: 'power4.out' },
      0.18
    );
    timeline.fromTo(cap1, { y: 20, opacity: 0 }, { y: 0, opacity: 1, duration: 0.45, ease: 'power3.out' }, 0.55);

    // 3 Comet Impact edge & shader shockwaves (1.02s, 1.16s, 1.30s)
    [
      { t: 1.02, ox: 620 / 1920, oy: 514 / 1080 },
      { t: 1.16, ox: 820 / 1920, oy: 510 / 1080 },
      { t: 1.3, ox: 1040 / 1920, oy: 514 / 1080 },
    ].forEach((hit) => {
      timeline.fromTo(
        promptImpactEdge,
        { opacity: 0.25 },
        { opacity: 1, duration: 0.08, yoyo: true, repeat: 1, ease: 'power2.out' },
        hit.t
      );
      timeline.fromTo(
        promptBar,
        { y: 0 },
        { y: 4, duration: 0.06, yoyo: true, repeat: 1, ease: 'power2.out' },
        hit.t
      );
      timeline.set(state, { shockOriginX: hit.ox, shockOriginY: hit.oy, shockwave: 0.01 }, hit.t);
      timeline.to(state, { shockwave: 1, duration: 0.52, ease: 'power2.out' }, hit.t);
    });

    // Prompt diagonal specular glare sweep
    timeline.to(promptGlare, { left: '115%', duration: 0.85, ease: 'power2.inOut' }, 1.15);

    // Typewriter synced cleanly to tween progress (0.65s -> 2.45s)
    if (promptPlaceholder) {
      timeline.set(promptPlaceholder, { display: 'none' }, 0.65);
    }
    timeline.to(
      {},
      {
        duration: 1.8,
        ease: 'none',
        onUpdate() {
          if (!promptText) return;
          const count = Math.floor(this.progress() * PROMPT_STRING.length);
          promptText.textContent = PROMPT_STRING.slice(0, count);
        },
      },
      0.65
    );
    timeline.to(promptCaret, { opacity: 0, duration: 0.12 }, 2.48);

    // Model selector dropdown unfolds in 3D
    timeline.fromTo(
      promptDropdown,
      { opacity: 0, y: 26, scale: 0.9, rotateX: -14 },
      { opacity: 1, y: 0, scale: 1, rotateX: 0, duration: 0.42, ease: 'back.out(1.5)' },
      2.22
    );
    timeline.to(greetRow, { opacity: 0.24, y: -12, duration: 0.35, ease: 'power2.out' }, 2.22);

    // Cursor glides to Option 1, clicks (3.15s), then glides to Send button (4.42s)
    timeline.set(cursor, { x: 1020, y: 710, opacity: 0 }, 2.55);
    timeline.to(cursor, { opacity: 1, duration: 0.2 }, 2.55);
    timeline.to(cursor, { x: 1210, y: 278, duration: 0.56, ease: 'power3.inOut' }, 2.58);
    timeline.to(cursor, { scale: 0.76, duration: 0.08, yoyo: true, repeat: 1 }, 3.12);
    timeline.fromTo(
      cursorRipple,
      { scale: 0.4, opacity: 0.95 },
      { scale: 1.75, opacity: 0, duration: 0.42, ease: 'power2.out' },
      3.15
    );
    timeline.to(
      dropdownOpt0,
      { backgroundColor: 'rgba(34, 211, 238, 0.28)', duration: 0.14, yoyo: true, repeat: 1 },
      3.15
    );

    // Collapse dropdown & fade cursor arrival at Send button
    timeline.to(
      promptDropdown,
      { opacity: 0, y: 16, scale: 0.94, duration: 0.26, ease: 'power3.in' },
      3.78
    );
    timeline.to(cursor, { x: 1463, y: 622, duration: 0.58, ease: 'expo.inOut' }, 3.82);
    timeline.to(cursor, { scale: 0.76, duration: 0.08, yoyo: true, repeat: 1 }, 4.4);
    timeline.fromTo(
      cursorRipple,
      { scale: 0.4, opacity: 1 },
      { scale: 1.9, opacity: 0, duration: 0.45, ease: 'power2.out' },
      4.42
    );
    timeline.to(
      sendBtn,
      { scale: 1.18, background: 'linear-gradient(135deg, #10B981, #22D3EE)', duration: 0.14 },
      4.42
    );
    timeline.to(cursor, { opacity: 0, duration: 0.2 }, 4.55);

    // ===================== TRANSITION 1: 3D ISOMETRIC MATCH-CUT (4.42s - 5.20s) =====================
    timeline.set(state, { shockOriginX: 1463 / 1920, shockOriginY: 622 / 1080, shockwave: 0.01 }, 4.42);
    timeline.to(state, { shockwave: 1, duration: 0.58, ease: 'power2.out' }, 4.42);
    timeline.to(state, { warp: 0.95, duration: 0.26, ease: 'power2.in' }, 4.52);
    timeline.to(state, { warp: 0, duration: 0.42, ease: 'power2.out' }, 4.78);
    timeline.to(state, { primaryHex: '#EA580C', secondaryHex: accentColor || '#008689', baseHex: '#0B0705', duration: 0.65 }, 4.58);

    timeline.to([greetRow, cap1], { opacity: 0, y: -18, duration: 0.22, ease: 'power2.in' }, 4.45);
    timeline.to(
      fxLayer,
      { filter: 'blur(4px) brightness(1.16)', duration: 0.18, yoyo: true, repeat: 1 },
      4.58
    );
    timeline.to(
      promptBar,
      {
        x: -320,
        y: 80,
        scale: 0.56,
        rotateX: 56,
        rotateZ: -30,
        duration: 0.34,
        ease: 'expo.in',
      },
      4.45
    );
    timeline.set(act1, { opacity: 0 }, 4.78);

    // ===================== ACT 2: 3D ISOMETRIC STACK (4.76s - 9.28s) =====================
    timeline.set(act2, { opacity: 1 }, 4.76);
    timeline.set(
      isoLayers,
      { x: 0, y: 0, scale: 0.96, rotateX: 56, rotateZ: -30, rotateY: 0 },
      4.76
    );
    timeline.set(isoBloomBars, { scaleY: 0.04 }, 4.76);
    timeline.set(isoLines, { scaleX: 0 }, 4.76);
    timeline.set(isoCalloutTexts, { y: 40, opacity: 0 }, 4.76);
    timeline.set(isoCallouts, { opacity: 0 }, 4.76);

    // Explode 4 isometric layers upward/downward along Y cleanly from unified slab
    ISO_LAYERS.forEach((layer, idx) => {
      const el = isoLayers[idx];
      timeline.to(
        el,
        {
          y: layer.yOffset,
          scale: 1,
          duration: 0.72,
          ease: 'back.out(1.45)',
        },
        4.78 + idx * 0.055
      );
    });

    // Gentle 3D camera orbit across Act 2
    timeline.to(
      isoLayers,
      {
        rotateX: 49,
        rotateZ: -21,
        duration: 4.2,
        ease: 'sine.inOut',
      },
      5.05
    );

    // Specular glares & PDF scanner sweep
    timeline.to(isoGlares, { left: '120%', duration: 0.9, stagger: 0.14, ease: 'power2.inOut' }, 5.35);
    timeline.to(pdfScan, { x: '110%', duration: 1.4, repeat: 1, ease: 'sine.inOut' }, 5.4);
    timeline.to(isoBloomBars, { scaleY: 1, duration: 0.65, stagger: 0.08, ease: 'back.out(1.4)' }, 5.45);
    timeline.fromTo(
      isoCodePills,
      { scale: 0.8, opacity: 0.35 },
      { scale: 1, opacity: 1, duration: 0.35, stagger: 0.04, ease: 'back.out(1.8)' },
      5.6
    );

    // Right leader lines & masked callouts extend cleanly
    timeline.to(isoCallouts, { opacity: 1, duration: 0.1, stagger: 0.12 }, 5.55);
    timeline.to(isoLines, { scaleX: 1, duration: 0.48, stagger: 0.12, ease: 'power3.out' }, 5.58);
    timeline.to(
      isoCalloutTexts,
      { y: 0, opacity: 1, duration: 0.48, stagger: 0.12, ease: 'power4.out' },
      5.68
    );
    timeline.fromTo(cap2, { y: 22, opacity: 0 }, { y: 0, opacity: 1, duration: 0.45, ease: 'power3.out' }, 5.5);

    // ===================== TRANSITION 2: 3D COLLAPSE & 180° COIN-FLIP (9.22s - 9.98s) =====================
    timeline.to([isoCallouts, cap2], { opacity: 0, x: 32, duration: 0.25, ease: 'power2.in' }, 9.22);
    timeline.to(
      isoLayers,
      {
        y: 0,
        x: 320,
        scale: 1.08,
        rotateX: 0,
        rotateZ: 0,
        rotateY: 90,
        duration: 0.42,
        ease: 'expo.in',
      },
      9.28
    );
    timeline.set(act2, { opacity: 0 }, 9.7);

    timeline.set(state, { shockOriginX: 0.5, shockOriginY: 0.5, shockwave: 0.01 }, 9.68);
    timeline.to(state, { shockwave: 1, duration: 0.55, ease: 'power2.out' }, 9.68);
    timeline.to(state, { warp: 0.72, duration: 0.18, yoyo: true, repeat: 1 }, 9.54);
    timeline.to(
      fxLayer,
      { filter: 'blur(5px) brightness(1.18)', duration: 0.15, yoyo: true, repeat: 1 },
      9.55
    );
    timeline.to(
      state,
      { primaryHex: swatches[0].primary, secondaryHex: '#EA580C', duration: 0.5 },
      9.7
    );

    // ===================== ACT 3: 3D STUDIO & LIVE THEME MORPH (9.70s - 14.75s) =====================
    timeline.set(act3, { opacity: 1 }, 9.7);
    timeline.fromTo(
      studioCard,
      { rotateY: -90, scale: 1.08 },
      { rotateY: 0, scale: 1, duration: 0.56, ease: 'power4.out' },
      9.7
    );
    timeline.fromTo(
      studioLeft,
      { rotateY: 60, x: 40, opacity: 0 },
      { rotateY: 0, x: 0, opacity: 1, duration: 0.56, ease: 'back.out(1.4)' },
      9.96
    );
    timeline.fromTo(
      studioRight,
      { rotateY: -60, x: -40, opacity: 0 },
      { rotateY: 0, x: 0, opacity: 1, duration: 0.56, ease: 'back.out(1.4)' },
      10.0
    );
    timeline.to(studioGlare, { left: '120%', duration: 0.95, ease: 'power2.inOut' }, 10.12);
    timeline.fromTo(
      studioWords,
      { y: 66 },
      { y: 0, duration: 0.5, stagger: 0.1, ease: 'power4.out' },
      10.08
    );
    timeline.fromTo(
      studioStat,
      { scale: 0.68, opacity: 0 },
      { scale: 1, opacity: 1, duration: 0.52, ease: 'back.out(1.7)' },
      10.22
    );
    timeline.to(
      {},
      {
        duration: 0.85,
        ease: 'power2.out',
        onUpdate() {
          if (!statCounter) return;
          statCounter.textContent = String(Math.round(this.progress() * 85));
        },
      },
      10.22
    );
    timeline.fromTo(
      studioBars,
      { scaleY: 0.04 },
      { scaleY: 1, duration: 0.62, stagger: 0.09, ease: 'back.out(1.45)' },
      10.15
    );
    timeline.fromTo(cap3, { y: 20, opacity: 0 }, { y: 0, opacity: 1, duration: 0.45, ease: 'power3.out' }, 10.15);

    // Left 4 studio steps light up sequentially
    studioSteps.forEach((stepEl, idx) => {
      const startT = 10.1 + idx * 0.42;
      timeline.to(
        stepEl,
        {
          backgroundColor: 'rgba(255, 255, 255, 0.14)',
          borderColor: 'var(--qg-primary)',
          color: '#FFFFFF',
          duration: 0.25,
        },
        startT
      );
      timeline.to(studioChecks[idx], { opacity: 1, duration: 0.2 }, startT);
    });

    // Interactive Cursor clicks Swatch #2 (Xuân Đinh Mùi) & Swatch #3 (Mùa Đông UTH)
    timeline.set(cursor, { x: 1320, y: 540, opacity: 0 }, 10.75);
    timeline.to(cursor, { opacity: 1, duration: 0.18 }, 10.75);
    timeline.to(cursor, { x: 1571, y: 389, duration: 0.58, ease: 'expo.inOut' }, 10.8);
    timeline.to(cursor, { scale: 0.76, duration: 0.08, yoyo: true, repeat: 1 }, 11.38);

    // Morph smoothly to Swatch 1 (Xuân Đinh Mùi) at 11.40s
    timeline.to(
      act3,
      { '--qg-primary': swatches[1].primary, '--qg-badge': swatches[1].badge, duration: 0.45, ease: 'power2.out' },
      11.4
    );
    timeline.to(swatchEls[0], { scale: 1, border: '2px solid rgba(255,255,255,0.2)', boxShadow: 'none', duration: 0.25 }, 11.4);
    timeline.to(
      swatchEls[1],
      { scale: 1.18, border: '3px solid #FFFFFF', boxShadow: `0 0 22px ${swatches[1].primary}`, duration: 0.28 },
      11.4
    );
    timeline.call(() => {
      if (themeName) themeName.textContent = swatches[1].name;
    }, [], 11.4);
    timeline.to(state, { primaryHex: swatches[1].primary, duration: 0.45 }, 11.4);

    // Move to Swatch 2 (Mùa Đông UTH) at 13.10s
    timeline.to(cursor, { x: 1623, y: 389, duration: 0.5, ease: 'expo.inOut' }, 12.56);
    timeline.to(cursor, { scale: 0.76, duration: 0.08, yoyo: true, repeat: 1 }, 13.08);

    timeline.to(
      act3,
      { '--qg-primary': swatches[2].primary, '--qg-badge': swatches[2].badge, duration: 0.45, ease: 'power2.out' },
      13.1
    );
    timeline.to(swatchEls[1], { scale: 1, border: '2px solid rgba(255,255,255,0.2)', boxShadow: 'none', duration: 0.25 }, 13.1);
    timeline.to(
      swatchEls[2],
      { scale: 1.18, border: '3px solid #FFFFFF', boxShadow: `0 0 22px ${swatches[2].primary}`, duration: 0.28 },
      13.1
    );
    timeline.call(() => {
      if (themeName) themeName.textContent = swatches[2].name;
    }, [], 13.1);
    timeline.to(state, { primaryHex: swatches[2].primary, duration: 0.45 }, 13.1);
    timeline.to(cursor, { opacity: 0, duration: 0.22 }, 13.65);

    // ===================== TRANSITION 3: SINGULARITY IMPLOSION & SLIT (14.68s - 15.42s) =====================
    timeline.to(studioLeft, { rotateY: 75, opacity: 0, duration: 0.34, ease: 'power3.in' }, 14.68);
    timeline.to(studioRight, { rotateY: -75, opacity: 0, duration: 0.34, ease: 'power3.in' }, 14.68);
    timeline.to(cap3, { opacity: 0, y: 18, duration: 0.22 }, 14.68);
    timeline.to(studioCard, { scale: 1.08, duration: 0.18, ease: 'power2.out' }, 14.68);
    timeline.to(
      studioCard,
      { scaleY: 0.014, scaleX: 1.48, opacity: 0, duration: 0.32, ease: 'expo.in' },
      14.88
    );
    timeline.set(act3, { opacity: 0 }, 15.22);

    timeline.to(state, { primaryHex: accentColor || '#00B8BD', secondaryHex: secondaryColor || '#6366F1', baseHex: '#030712', duration: 0.4 }, 14.95);
    timeline.set(state, { shockOriginX: 0.5, shockOriginY: 0.5, shockwave: 0.01 }, 15.22);
    timeline.to(state, { shockwave: 1, duration: 0.62, ease: 'power2.out' }, 15.22);
    timeline.to(state, { warp: 0.9, duration: 0.16, yoyo: true, repeat: 1 }, 15.16);

    // ===================== ACT 4: MORPH SPLIT LOGO & ORB REVEAL (15.20s - 20.50s) =====================
    timeline.set(act4, { opacity: 1 }, 15.18);
    timeline.fromTo(
      energySlit,
      { scaleX: 0.05, opacity: 1 },
      { scaleX: 1.15, opacity: 0, duration: 0.5, ease: 'expo.out' },
      15.2
    );

    // Phase 1: Morph Split Logo & Feature Pills
    timeline.fromTo(wordQuiz, { x: 90, opacity: 0 }, { x: 0, opacity: 1, duration: 0.55, ease: 'expo.out' }, 15.26);
    timeline.fromTo(wordGen, { x: -90, opacity: 0 }, { x: 0, opacity: 1, duration: 0.55, ease: 'expo.out' }, 15.26);
    timeline.to(logoSlot, { width: 192, duration: 0.62, ease: 'back.out(1.4)' }, 15.32);
    timeline.fromTo(
      logoCard,
      { scale: 0.2, rotateY: -135, opacity: 0 },
      { scale: 1, rotateY: 16, opacity: 1, duration: 0.72, ease: 'back.out(1.5)' },
      15.34
    );
    timeline.to(logoGlare, { left: '130%', duration: 0.75, ease: 'power2.inOut' }, 15.85);
    timeline.fromTo(
      featurePills,
      { y: 28, opacity: 0, scale: 0.92 },
      { y: 0, opacity: 1, scale: 1, duration: 0.45, stagger: 0.09, ease: 'back.out(1.5)' },
      15.72
    );

    // Z-depth push-back to Phase 2 Plasma Orb Sweep
    timeline.to(
      act4Phase1,
      { scale: 0.82, opacity: 0, filter: 'blur(10px)', duration: 0.42, ease: 'power3.in' },
      17.18
    );
    timeline.set(act4Phase2, { opacity: 1 }, 17.36);

    // Plasma Orb Beam sweeps exact width of 1220px container over 1.45s (17.45s -> 18.90s)
    timeline.to(
      orbHeadline,
      { clipPath: 'inset(0 0% 0 0)', duration: 1.45, ease: 'power2.inOut' },
      17.45
    );
    timeline.to(orbBeam, { width: '100%', duration: 1.45, ease: 'power2.inOut' }, 17.45);
    timeline.to(orbHead, { left: '100%', duration: 1.45, ease: 'power2.inOut' }, 17.45);
    timeline.to(orbHead, { opacity: 0.35, duration: 0.25 }, 18.75);
    timeline.to(orbSub, { opacity: 1, duration: 0.55, ease: 'power2.out' }, 18.18);

    // Final Brand CTA Pill Lockup lands crisply until 20.50s
    timeline.fromTo(
      finalCta,
      { y: 28, scale: 0.9, opacity: 0 },
      { y: 0, scale: 1, opacity: 1, duration: 0.58, ease: 'back.out(1.6)' },
      18.9
    );
    timeline.to({}, { duration: 1.02 }, 19.48);
  }, stageEl);

  return { context, timeline };
}
