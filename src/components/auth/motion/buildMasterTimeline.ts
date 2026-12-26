import gsap from 'gsap';

export const TOTAL_DURATION_SEC = 27.5;

const QUANTA_PROMPT = 'Sinh 20 câu Chương 3 và gửi qua Q-Group Bộ môn';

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
    lightX: 0.48,
    lightY: 0.44,
    lightDeg: 110,
    rayIntensity: 0.55,
    caustic: 0.15,
    blurX: 0,
    blurY: 0,
    dofFront: 8,
    dofBack: 5,
    shakeAmp: 0,
    shockwave: 0,
    shockOriginX: 0.5,
    shockOriginY: 0.5,
    warp: 0,
    chroma: 0,
    primaryHex: accentColor || '#008689',
    secondaryHex: secondaryColor || '#22D3EE',
    baseHex: '#050B16',
  };
}

function query(root: HTMLElement, name: string): HTMLElement | null {
  return root.querySelector(`[data-motion="${name}"]`);
}

function queryAll(root: HTMLElement, name: string): HTMLElement[] {
  return Array.from(root.querySelectorAll(`[data-motion="${name}"]`));
}

/**
 * Builds the 27.5s Obsidian Studio 6-Act GSAP Timeline combining all real QuizGen AI
 * feature screens with continuous 3D camera zoom in/out, orbiting key-light,
 * directional whip blurs, and cursor Action -> Payoff choreography.
 */
export function buildMasterTimeline(
  stageEl: HTMLElement,
  state: MasterMotionState,
  accentColor: string,
  secondaryColor: string,
  onComplete: () => void
): { context: gsap.Context; timeline: gsap.core.Timeline } {
  const teal = accentColor || '#008689';
  const cyan = secondaryColor || '#22D3EE';
  let timeline!: gsap.core.Timeline;

  const context = gsap.context(() => {
    const cameraRig = query(stageEl, 'camera-rig');
    const cursor = query(stageEl, 'cursor');
    const cursorRipple = query(stageEl, 'cursor-ripple');

    // Act 0
    const act0 = query(stageEl, 'act0');
    const act0Pain = query(stageEl, 'act0-pain');
    const act0Hero = query(stageEl, 'act0-hero');
    const act0Ring = query(stageEl, 'act0-ring');
    const act0LogoWrap = query(stageEl, 'act0-logo-wrap');
    const act0Title = query(stageEl, 'act0-title');
    const act0Pill = query(stageEl, 'act0-pill');

    // Act 1
    const act1 = query(stageEl, 'act1');
    const act1Laser = query(stageEl, 'act1-laser');
    const act1ScanLines = [0, 1, 2, 3, 4].map((i) => query(stageEl, `act1-scanline-${i}`));
    const act1Steps = [0, 1, 2, 3].map((i) => query(stageEl, `act1-step-${i}`));
    const act1Checks = [0, 1, 2, 3].map((i) => query(stageEl, `act1-check-${i}`));
    const act1Chunks = [0, 1, 2].map((i) => query(stageEl, `act1-chunk-${i}`));
    const act1Hod = query(stageEl, 'act1-hod');

    // Act 2
    const act2 = query(stageEl, 'act2');
    const act2QTypes = [0, 1, 2, 3, 4, 5, 6].map((i) => query(stageEl, `act2-qtype-${i}`));
    const act2Bars = [0, 1, 2, 3].map((i) => query(stageEl, `act2-bar-${i}`));
    const act2Donuts = [0, 1, 2, 3].map((i) => query(stageEl, `act2-donut-${i}`));

    // Act 3
    const act3 = query(stageEl, 'act3');
    const act3ApproveBadge = query(stageEl, 'act3-approve-badge');
    const act3ApproveBtn = query(stageEl, 'act3-approve-btn');
    const act3ProofBox = query(stageEl, 'act3-proof-box');
    const act3Tools = [0, 1, 2, 3].map((i) => query(stageEl, `act3-tool-${i}`));

    // Act 4
    const act4 = query(stageEl, 'act4');
    const isoBottom = query(stageEl, 'act4-iso-bottom');
    const isoMid = query(stageEl, 'act4-iso-mid');
    const isoTop = query(stageEl, 'act4-iso-top');
    const omrFills = [0, 1, 2, 3, 4, 5].map((i) => query(stageEl, `act4-omr-fill-${i}`));
    const act4Callouts = [0, 1, 2].map((i) => query(stageEl, `act4-callout-${i}`));
    const act4ExportBtn = query(stageEl, 'act4-export-btn');
    const act4ExportLabel = query(stageEl, 'act4-export-label');

    // Act 5
    const act5 = query(stageEl, 'act5');
    const act5Workspace = query(stageEl, 'act5-workspace');
    const act5Typed = query(stageEl, 'act5-typed');
    const act5Caret = query(stageEl, 'act5-caret');
    const act5Send = query(stageEl, 'act5-send');
    const act5QuantaCard = query(stageEl, 'act5-quanta-card');
    const act5QgroupCard = query(stageEl, 'act5-qgroup-card');
    const act5QSteps = [0, 1, 2].map((i) => query(stageEl, `act5-qstep-${i}`));
    const act5QChecks = [0, 1, 2].map((i) => query(stageEl, `act5-qcheck-${i}`));
    const act5Waves = queryAll(stageEl, 'act5-wave-0')
      .concat(queryAll(stageEl, 'act5-wave-1'))
      .concat(queryAll(stageEl, 'act5-wave-2'))
      .concat(queryAll(stageEl, 'act5-wave-3'))
      .concat(queryAll(stageEl, 'act5-wave-4'));
    const act5Outro = query(stageEl, 'act5-outro');

    timeline = gsap.timeline({
      paused: true,
      onComplete,
    });

    // Ensure clean reset at seek(0)
    timeline.call(
      () => {
        if (act3ApproveBadge) act3ApproveBadge.textContent = 'Chờ đối soát';
        if (act4ExportLabel) act4ExportLabel.textContent = 'Xuất Bộ Đề Thi Ngay';
        if (act5Typed) act5Typed.textContent = '';
        act2Donuts.forEach((d) => {
          if (!d) return;
          const c = d.getAttribute('data-circ') || '578';
          d.setAttribute('stroke-dasharray', `0 ${c}`);
        });
      },
      [],
      0
    );

    // ===================== GLOBAL CONTINUOUS 3D LIGHTING ORBIT =====================
    timeline
      .to(state, { lightX: 0.25, lightY: 0.48, lightDeg: 260, rayIntensity: 0.72, duration: 4.5, ease: 'sine.inOut' }, 0)
      .to(state, { lightX: 0.74, lightY: 0.42, lightDeg: 420, primaryHex: '#818CF8', rayIntensity: 0.85, duration: 4.7, ease: 'sine.inOut' }, 4.5)
      .to(state, { lightX: 0.5, lightY: 0.44, lightDeg: 580, primaryHex: '#F59E0B', secondaryHex: cyan, duration: 4.8, ease: 'sine.inOut' }, 9.2)
      .to(state, { lightX: 0.34, lightY: 0.48, lightDeg: 740, primaryHex: '#818CF8', secondaryHex: '#22D3EE', duration: 4.6, ease: 'sine.inOut' }, 14.0)
      .to(state, { lightX: 0.5, lightY: 0.46, lightDeg: 920, primaryHex: teal, secondaryHex: cyan, duration: 8.9, ease: 'sine.inOut' }, 18.6);

    // ===================== ACT 0: HOOK -> CONVERGING BEAMS -> HERO (0.00s - 4.30s) =====================
    timeline.set(cameraRig, { x: 0, y: 0, scale: 1.18, rotateX: 0, rotateY: 0, rotateZ: 0 }, 0);
    timeline.fromTo(act0Pain, { opacity: 0, scale: 0.92 }, { opacity: 1, scale: 1, duration: 0.55, ease: 'power3.out' }, 0.05);
    timeline.to(cameraRig, { scale: 1.0, duration: 1.45, ease: 'power2.out' }, 0.1);
    timeline.to(act0Pain, { opacity: 0, scale: 0.86, duration: 0.42, ease: 'power2.in' }, 1.25);

    timeline.set(act0Hero, { opacity: 1 }, 1.85);
    timeline.fromTo(
      act0LogoWrap,
      { scale: 0.45, opacity: 0 },
      { scale: 1, opacity: 1, duration: 0.65, ease: 'back.out(1.6)' },
      1.88
    );
    timeline.to(act0Ring, { rotation: 165, duration: 2.3, ease: 'none' }, 1.88);
    timeline.fromTo(
      act0Title,
      { y: 30, opacity: 0 },
      { y: 0, opacity: 1, duration: 0.58, ease: 'power4.out' },
      2.18
    );
    timeline.fromTo(
      act0Pill,
      { scale: 0.85, opacity: 0 },
      { scale: 1, opacity: 1, duration: 0.52, ease: 'back.out(1.5)' },
      2.55
    );

    // Whip Zoom Into Act 1
    timeline.to(state, { blurX: 12, warp: 0.65, duration: 0.24, yoyo: true, repeat: 1 }, 3.85);
    timeline.to(cameraRig, { scale: 1.24, rotateY: 5, duration: 0.48, ease: 'expo.in' }, 3.82);
    timeline.set(act0, { opacity: 0 }, 4.28);

    // ===================== ACT 1: BƯỚC 1/5 UPLOAD & VECTOR RAG (4.26s - 9.20s) =====================
    timeline.set(act1, { opacity: 1 }, 4.26);
    timeline.set(cameraRig, { x: 260, y: 20, scale: 1.18, rotateY: 5, rotateX: 2 }, 4.26);

    // Laser beam scan & scanlines lighting up (4.65s -> 6.35s)
    timeline.set(act1Laser, { opacity: 1 }, 4.65);
    timeline.fromTo(act1Laser, { top: '24px' }, { top: '330px', duration: 1.75, ease: 'power1.inOut' }, 4.65);
    timeline.to(act1Laser, { opacity: 0, duration: 0.2 }, 6.35);

    act1ScanLines.forEach((line, idx) => {
      timeline.to(
        line,
        { backgroundColor: 'rgba(34, 211, 238, 0.34)', duration: 0.22 },
        4.95 + idx * 0.24
      );
    });

    // 4 pipeline steps light emerald
    act1Steps.forEach((stEl, idx) => {
      const t = 4.75 + idx * 0.58;
      timeline.to(
        stEl,
        { backgroundColor: 'rgba(16, 185, 129, 0.18)', borderColor: '#10B981', color: '#A7F3D0', duration: 0.25 },
        t
      );
      timeline.to(act1Checks[idx], { opacity: 1, duration: 0.2 }, t);
    });

    // Camera glides out & pans center to reveal right Vector Embeddings chunks
    timeline.to(
      cameraRig,
      { x: 0, y: 0, scale: 1.0, rotateY: 0, rotateX: 0, duration: 1.45, ease: 'power3.inOut' },
      5.5
    );
    act1Chunks.forEach((chEl, idx) => {
      timeline.fromTo(
        chEl,
        { x: 64, opacity: 0 },
        { x: 0, opacity: 1, duration: 0.52, ease: 'back.out(1.4)' },
        5.9 + idx * 0.28
      );
    });
    timeline.fromTo(
      act1Hod,
      { scale: 0.9, opacity: 0 },
      { scale: 1, opacity: 1, duration: 0.48, ease: 'back.out(1.5)' },
      7.25
    );

    // Whip transition to Act 2
    timeline.to(state, { blurX: 14, warp: 0.55, duration: 0.22, yoyo: true, repeat: 1 }, 8.78);
    timeline.to(act1, { opacity: 0, scale: 0.95, duration: 0.35, ease: 'power2.in' }, 8.8);

    // ===================== ACT 2: BƯỚC 2/5 BLOOM & 7 DẠNG ĐỀ (9.12s - 13.80s) =====================
    timeline.set(act2, { opacity: 1 }, 9.1);
    timeline.set(cameraRig, { x: 180, y: 0, scale: 1.12, rotateY: 4, rotateX: 0 }, 9.1);
    timeline.fromTo(
      act2QTypes,
      { x: -28, opacity: 0 },
      { x: 0, opacity: 1, duration: 0.42, stagger: 0.08, ease: 'power3.out' },
      9.18
    );

    // Pan smoothly to full matrix & draw Bloom sliders + Donut Ring
    timeline.to(cameraRig, { x: 0, scale: 1.0, rotateY: 0, duration: 1.25, ease: 'power3.inOut' }, 10.1);
    timeline.fromTo(
      act2Bars,
      { scaleX: 0 },
      { scaleX: 1, duration: 0.95, stagger: 0.14, ease: 'power3.out' },
      9.85
    );
    act2Donuts.forEach((circleEl, idx) => {
      if (!circleEl) return;
      const targetLen = Number(circleEl.getAttribute('data-target-len')) || 100;
      const circ = circleEl.getAttribute('data-circ') || '578';
      timeline.to(
        {},
        {
          duration: 0.95,
          ease: 'power2.out',
          onUpdate() {
            const cur = (targetLen * this.progress()).toFixed(1);
            circleEl.setAttribute('stroke-dasharray', `${cur} ${circ}`);
          },
        },
        9.9 + idx * 0.15
      );
    });

    // Cursor clicks option & Bloom slider
    timeline.set(cursor, { x: 460, y: 460, opacity: 0 }, 9.8);
    timeline.to(cursor, { opacity: 1, duration: 0.18 }, 9.8);
    timeline.to(cursor, { x: 1360, y: 470, duration: 0.72, ease: 'expo.inOut' }, 10.2);
    timeline.to(cursor, { scale: 0.76, duration: 0.08, yoyo: true, repeat: 1 }, 10.94);
    timeline.fromTo(cursorRipple, { scale: 0.4, opacity: 1 }, { scale: 1.8, opacity: 0, duration: 0.45 }, 10.95);
    timeline.to(cursor, { opacity: 0, duration: 0.2 }, 11.4);

    // Transition push to Act 3
    timeline.to(state, { blurX: 14, warp: 0.5, duration: 0.2, yoyo: true, repeat: 1 }, 13.42);
    timeline.to(act2, { opacity: 0, scale: 0.96, duration: 0.34, ease: 'power2.in' }, 13.42);

    // ===================== ACT 3: BƯỚC 3/5 ĐỐI SOÁT RAG & STUDIO VẼ HÌNH (13.72s - 18.60s) =====================
    timeline.set(act3, { opacity: 1 }, 13.72);
    timeline.set(cameraRig, { x: 0, y: 0, scale: 0.94, rotateX: 3, rotateY: 0 }, 13.72);
    timeline.to(cameraRig, { scale: 1.03, rotateX: 0, duration: 1.2, ease: 'power3.out' }, 13.75);

    timeline.to(
      act3ProofBox,
      {
        background: 'linear-gradient(90deg, rgba(245, 158, 11, 0.25), rgba(0, 184, 189, 0.2))',
        duration: 0.75,
        ease: 'power2.out',
      },
      14.4
    );

    // Cursor clicks "Duyệt câu hỏi" at 16.05s
    timeline.set(cursor, { x: 520, y: 540, opacity: 0 }, 15.1);
    timeline.to(cursor, { opacity: 1, duration: 0.18 }, 15.1);
    timeline.to(cursor, { x: 805, y: 725, duration: 0.65, ease: 'expo.inOut' }, 15.32);
    timeline.to(cursor, { scale: 0.76, duration: 0.08, yoyo: true, repeat: 1 }, 16.0);
    timeline.fromTo(cursorRipple, { scale: 0.4, opacity: 1 }, { scale: 1.85, opacity: 0, duration: 0.45 }, 16.02);
    timeline.to(act3ApproveBtn, { scale: 0.95, duration: 0.1, yoyo: true, repeat: 1 }, 16.02);

    timeline.to(
      act3ApproveBadge,
      {
        backgroundColor: 'rgba(16, 185, 129, 0.24)',
        borderColor: '#10B981',
        color: '#A7F3D0',
        duration: 0.25,
      },
      16.05
    );
    timeline.call(() => {
      if (act3ApproveBadge) act3ApproveBadge.textContent = '✓ ĐÃ DUYỆT';
    }, [], 16.05);
    timeline.to(cursor, { opacity: 0, duration: 0.2 }, 16.45);

    // Pull out slightly & pop 4 Studio Tools
    timeline.to(cameraRig, { scale: 1.0, duration: 0.9, ease: 'power2.out' }, 16.1);
    timeline.fromTo(
      act3Tools,
      { y: 24, opacity: 0 },
      { y: 0, opacity: 1, duration: 0.45, stagger: 0.1, ease: 'back.out(1.4)' },
      16.25
    );

    // Whip transition to Act 4
    timeline.to(state, { blurX: 14, warp: 0.6, duration: 0.22, yoyo: true, repeat: 1 }, 18.2);
    timeline.to(act3, { opacity: 0, duration: 0.34, ease: 'power2.in' }, 18.22);

    // ===================== ACT 4: BƯỚC 4/5 ISOMETRIC 8 MÃ ĐỀ & OMR (18.54s - 23.20s) =====================
    timeline.set(act4, { opacity: 1 }, 18.54);
    timeline.set(cameraRig, { x: 180, y: 15, scale: 1.15, rotateX: 4, rotateY: 4 }, 18.54);

    // Isometric 3 slabs explode cleanly apart in 3D space preserving 48deg / -22deg tilt
    timeline.fromTo(
      isoBottom,
      { y: 14, rotateX: 48, rotateZ: -22 },
      { y: 185, rotateX: 48, rotateZ: -22, duration: 0.85, ease: 'back.out(1.4)' },
      18.7
    );
    timeline.fromTo(
      isoMid,
      { y: 0, rotateX: 48, rotateZ: -22 },
      { y: 0, rotateX: 48, rotateZ: -22, duration: 0.85, ease: 'back.out(1.4)' },
      18.7
    );
    timeline.fromTo(
      isoTop,
      { y: -14, rotateX: 48, rotateZ: -22 },
      { y: -195, rotateX: 48, rotateZ: -22, duration: 0.85, ease: 'back.out(1.4)' },
      18.7
    );
    timeline.to(act4Callouts, { opacity: 1, x: 0, stagger: 0.14, duration: 0.45 }, 19.15);

    // Fill 6 OMR key bubbles sequentially
    omrFills.forEach((dot, idx) => {
      timeline.to(
        dot,
        { backgroundColor: '#008689', borderColor: '#008689', color: '#FFFFFF', scale: 1.12, duration: 0.18 },
        19.3 + idx * 0.14
      );
      timeline.to(dot, { scale: 1, duration: 0.12 }, 19.48 + idx * 0.14);
    });

    // Camera pulls out cleanly to show Right Export card
    timeline.to(cameraRig, { x: 0, y: 0, scale: 1.0, rotateX: 0, rotateY: 0, duration: 0.95, ease: 'power3.inOut' }, 20.15);

    // Cursor clicks "Xuất Bộ Đề Thi Ngay" at 21.65s
    timeline.set(cursor, { x: 1120, y: 540, opacity: 0 }, 20.85);
    timeline.to(cursor, { opacity: 1, duration: 0.18 }, 20.85);
    timeline.to(cursor, { x: 1475, y: 745, duration: 0.65, ease: 'expo.inOut' }, 20.95);
    timeline.to(cursor, { scale: 0.76, duration: 0.08, yoyo: true, repeat: 1 }, 21.62);
    timeline.fromTo(cursorRipple, { scale: 0.4, opacity: 1 }, { scale: 1.9, opacity: 0, duration: 0.45 }, 21.65);

    timeline.set(state, { shockOriginX: 1475 / 1920, shockOriginY: 745 / 1080, shockwave: 0.01, shakeAmp: 8 }, 21.65);
    timeline.to(state, { shockwave: 1, duration: 0.55, ease: 'power2.out' }, 21.65);
    timeline.to(state, { shakeAmp: 0, duration: 0.22 }, 21.68);
    timeline.to(
      act4ExportBtn,
      {
        background: 'linear-gradient(90deg, #10B981, #008689)',
        scale: 1.03,
        duration: 0.25,
      },
      21.65
    );
    timeline.call(() => {
      if (act4ExportLabel) act4ExportLabel.textContent = 'Đã Xuất 8 Mã Đề + OMR Thành Công!';
    }, [], 21.65);
    timeline.to(cursor, { opacity: 0, duration: 0.2 }, 22.1);

    // Whip transition to Act 5
    timeline.to(state, { blurX: 14, warp: 0.6, duration: 0.22, yoyo: true, repeat: 1 }, 22.8);
    timeline.to(act4, { opacity: 0, duration: 0.34, ease: 'power2.in' }, 22.82);

    // ===================== ACT 5: BƯỚC 5/5 QUANTA AI, HUDDLE & OUTRO (23.14s - 27.50s) =====================
    timeline.set(act5, { opacity: 1 }, 23.14);
    timeline.set(cameraRig, { x: 0, y: 120, scale: 1.15, rotateX: 0, rotateY: 0 }, 23.14);

    // Type prompt smoothly (23.30s -> 24.45s)
    timeline.to(
      {},
      {
        duration: 1.15,
        ease: 'none',
        onUpdate() {
          if (!act5Typed) return;
          const n = Math.floor(this.progress() * QUANTA_PROMPT.length);
          act5Typed.textContent = QUANTA_PROMPT.slice(0, n);
        },
      },
      23.3
    );

    // Cursor clicks Send button at 24.68s
    timeline.set(cursor, { x: 1150, y: 310, opacity: 0 }, 24.0);
    timeline.to(cursor, { opacity: 1, duration: 0.16 }, 24.0);
    timeline.to(cursor, { x: 1495, y: 245, duration: 0.56, ease: 'expo.inOut' }, 24.1);
    timeline.to(cursor, { scale: 0.76, duration: 0.08, yoyo: true, repeat: 1 }, 24.66);
    timeline.to(act5Caret, { opacity: 0, duration: 0.1 }, 24.68);
    timeline.to(act5Send, { background: '#10B981', scale: 1.12, duration: 0.2, yoyo: true, repeat: 1 }, 24.68);
    timeline.to(cursor, { opacity: 0, duration: 0.18 }, 24.85);

    // Zoom out smoothly to unveil Quanta & Q-Group Huddle result cards
    timeline.to(cameraRig, { x: 0, y: 0, scale: 1.0, duration: 0.65, ease: 'power3.out' }, 24.68);
    timeline.fromTo(
      [act5QuantaCard, act5QgroupCard],
      { y: 32, opacity: 0 },
      { y: 0, opacity: 1, duration: 0.52, stagger: 0.12, ease: 'back.out(1.4)' },
      24.75
    );

    act5QSteps.forEach((stEl, i) => {
      const t = 25.1 + i * 0.24;
      timeline.to(
        stEl,
        { backgroundColor: 'rgba(16, 185, 129, 0.16)', borderColor: '#10B981', color: '#A7F3D0', duration: 0.22 },
        t
      );
      timeline.to(act5QChecks[i], { opacity: 1, duration: 0.18 }, t);
    });

    // LiveKit audio waveform dance
    act5Waves.forEach((bar, i) => {
      timeline.to(
        bar,
        { scaleY: i % 2 === 0 ? 1.45 : 0.45, duration: 0.24, yoyo: true, repeat: 5, ease: 'sine.inOut' },
        24.85 + (i % 5) * 0.06
      );
    });

    // Smooth Zoom Outro Lockup (26.25s -> 27.50s)
    timeline.to(act5Workspace, { opacity: 0, scale: 0.92, duration: 0.45, ease: 'power2.in' }, 26.25);
    timeline.fromTo(
      act5Outro,
      { scale: 0.85, opacity: 0 },
      { scale: 1.0, opacity: 1, duration: 0.58, ease: 'back.out(1.5)' },
      26.45
    );
    timeline.to({}, { duration: 0.48 }, 27.02);
  }, stageEl);

  return { context, timeline };
}
