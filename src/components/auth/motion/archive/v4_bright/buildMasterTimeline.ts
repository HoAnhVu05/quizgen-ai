import gsap from 'gsap';

export const TOTAL_DURATION_SEC = 20.0;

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
 * Builds the 20.0s Daylight Prismatic Glass GSAP 3D Match-Cut choreography:
 * Act I (0-4.8s): Scan & 0-Token Font Repair -> Vector RAG extraction
 * Act II (4.8-10.2s): 2-Way Source Citation & Bloom Equilibrium
 * Act III (10.2-15.6s): Fisher-Yates Deck Shuffle, Live OMR & Quanta Approval
 * Act IV (15.6-20.0s): Luminous Prism Convergence & Daylight Brand Lockup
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
    const act1 = query(stageEl, 'act1');
    const act2 = query(stageEl, 'act2');
    const act3 = query(stageEl, 'act3');
    const act4 = query(stageEl, 'act4');
    const fxLayer = query(stageEl, 'fx-layer');

    // Act I elements
    const pdfBook = query(stageEl, 'pdf-book');
    const pdfBadgeBad = query(stageEl, 'pdf-badge-bad');
    const pdfBadgeGood = query(stageEl, 'pdf-badge-good');
    const pdfCorrupt = query(stageEl, 'pdf-corrupt-layer');
    const pdfClean = query(stageEl, 'pdf-clean-layer');
    const pdfLaser = query(stageEl, 'pdf-laser-bar');
    const chunks = [0, 1, 2].map((i) => query(stageEl, `chunk-card-${i}`));
    const cap1 = query(stageEl, 'cap-1');

    // Act II elements
    const bloomHeader = query(stageEl, 'bloom-header');
    const bloomFills = [0, 1, 2, 3].map((i) => query(stageEl, `bloom-fill-${i}`));
    const bloomCounter = query(stageEl, 'bloom-counter');
    const evSourceCard = query(stageEl, 'ev-source-card');
    const evQuestionCard = query(stageEl, 'ev-question-card');
    const evStamp = query(stageEl, 'ev-stamp');
    const evAnswerB = query(stageEl, 'ev-answer-b');
    const evAnswerCheck = query(stageEl, 'ev-answer-check');
    const cap2 = query(stageEl, 'cap-2');

    // Act III elements
    const examCards = [0, 1, 2, 3].map((i) => query(stageEl, `exam-card-${i}`));
    const shuffleRows = [0, 1, 2, 3].map((i) => query(stageEl, `shuffle-row-${i}`));
    const omrCard = query(stageEl, 'omr-card');
    const omrShiftOld = query(stageEl, 'omr-shift-old');
    const omrShiftNew = query(stageEl, 'omr-shift-new');
    const quantaToast = query(stageEl, 'quanta-toast');
    const qgroupChip = query(stageEl, 'qgroup-chip');
    const qgroupAvatars = query(stageEl, 'qgroup-avatars');
    const cap3 = query(stageEl, 'cap-3');

    // Act IV elements
    const prismLogoCard = query(stageEl, 'prism-logo-card');
    const prismGlare = query(stageEl, 'prism-glare');
    const finaleTitle = query(stageEl, 'finale-title');
    const finaleSlogan = query(stageEl, 'finale-slogan');
    const finaleBeam = query(stageEl, 'finale-beam');
    const finalePills = queryAll(stageEl, 'finale-pill');

    const cursor = query(stageEl, 'cursor');
    const cursorRipple = query(stageEl, 'cursor-ripple');

    timeline = gsap.timeline({
      paused: true,
      onComplete,
    });

    // Ensure crisp deterministic reset on seek(0)
    timeline.call(
      () => {
        if (bloomCounter) bloomCounter.textContent = '01';
        if (qgroupChip) qgroupChip.textContent = 'Gửi duyệt Q-Group';
      },
      [],
      0
    );

    // ===================== HỒI I: OCR 0 TOKEN & VECTOR RAG (0.00s - 4.80s) =====================
    timeline.fromTo(
      pdfBook,
      { y: 90, opacity: 0, rotateY: -24, rotateX: 16, scale: 0.9 },
      { y: 0, opacity: 1, rotateY: -12, rotateX: 6, scale: 1, duration: 0.72, ease: 'power4.out' },
      0.06
    );
    timeline.fromTo(cap1, { y: 22, opacity: 0 }, { y: 0, opacity: 1, duration: 0.45, ease: 'power3.out' }, 0.3);

    // Prismatic laser sweep across textbook (0.85s -> 2.00s): wipes corrupt -> clean
    timeline.set(pdfLaser, { opacity: 1 }, 0.85);
    timeline.fromTo(pdfLaser, { top: '0%' }, { top: '100%', duration: 1.15, ease: 'power1.inOut' }, 0.85);
    timeline.to(pdfLaser, { opacity: 0, duration: 0.2 }, 1.95);

    timeline.fromTo(
      pdfCorrupt,
      { clipPath: 'inset(0% 0 0 0)' },
      { clipPath: 'inset(100% 0 0 0)', duration: 1.15, ease: 'power1.inOut' },
      0.85
    );
    timeline.fromTo(
      pdfClean,
      { clipPath: 'inset(0 0 100% 0)' },
      { clipPath: 'inset(0 0 0% 0)', duration: 1.15, ease: 'power1.inOut' },
      0.85
    );

    // Flip badge "Scan Lỗi Font" -> "Sửa Font · 0 Token AI ✓"
    timeline.to(pdfBadgeBad, { opacity: 0, scale: 0.85, duration: 0.22 }, 1.9);
    timeline.fromTo(
      pdfBadgeGood,
      { opacity: 0, scale: 1.25 },
      { opacity: 1, scale: 1, duration: 0.35, ease: 'back.out(1.8)' },
      1.98
    );

    // Subtle book flattening as chunks pop out
    timeline.to(pdfBook, { rotateY: -5, rotateX: 2, duration: 1.2, ease: 'power2.out' }, 2.2);

    // 3 RAG Vector Chunk cards pop in staggered from textbook
    chunks.forEach((chunkEl, idx) => {
      timeline.fromTo(
        chunkEl,
        { x: -120, scale: 0.82, opacity: 0 },
        { x: 0, scale: 1, opacity: 1, duration: 0.52, ease: 'back.out(1.5)' },
        2.38 + idx * 0.16
      );
    });

    // ===================== MATCH-CUT 1 -> HỒI II (3.95s - 4.95s) =====================
    timeline.to([pdfBook, chunks[0], chunks[2], cap1], { opacity: 0, x: -45, duration: 0.36, ease: 'power2.in' }, 4.05);
    timeline.to(
      chunks[1],
      { x: -995, y: -10, scale: 1.04, opacity: 0, duration: 0.5, ease: 'expo.inOut' },
      4.18
    );
    timeline.set(state, { shockOriginX: 0.32, shockOriginY: 0.48, shockwave: 0.01 }, 4.65);
    timeline.to(state, { shockwave: 1, duration: 0.55, ease: 'power2.out' }, 4.65);
    timeline.set(act1, { opacity: 0 }, 4.76);

    // ===================== HỒI II: ĐỐI SOÁT 2 CHIỀU & BLOOM (4.70s - 10.20s) =====================
    timeline.set(act2, { opacity: 1 }, 4.7);
    timeline.fromTo(
      evSourceCard,
      { x: 60, scale: 0.9, opacity: 0 },
      { x: 0, scale: 1, opacity: 1, duration: 0.55, ease: 'power4.out' },
      4.72
    );
    timeline.fromTo(
      evQuestionCard,
      { x: 110, rotateY: 14, scale: 0.92, opacity: 0 },
      { x: 0, rotateY: 0, scale: 1, opacity: 1, duration: 0.62, ease: 'power4.out' },
      4.85
    );
    timeline.fromTo(
      bloomHeader,
      { y: -40, opacity: 0 },
      { y: 0, opacity: 1, duration: 0.5, ease: 'power3.out' },
      4.95
    );
    timeline.fromTo(
      bloomFills,
      { scaleX: 0 },
      { scaleX: 1, duration: 0.72, stagger: 0.09, ease: 'power3.out' },
      5.15
    );
    timeline.fromTo(cap2, { y: 20, opacity: 0 }, { y: 0, opacity: 1, duration: 0.45, ease: 'power3.out' }, 5.15);

    // Highlight Answer B & snap 2-way citation beam to Page 84 (5.75s -> 6.65s)
    timeline.to(
      evAnswerB,
      {
        backgroundColor: '#ECFDF5',
        borderColor: '#10B981',
        color: '#065F46',
        duration: 0.35,
        ease: 'power2.out',
      },
      5.72
    );
    timeline.to(evAnswerCheck, { opacity: 1, duration: 0.3 }, 5.85);
    timeline.set(state, { shockOriginX: 765 / 1920, shockOriginY: 582 / 1080, shockwave: 0.01 }, 6.47);
    timeline.to(state, { shockwave: 1, duration: 0.52, ease: 'power2.out' }, 6.47);

    // Stamp "Đối soát RAG 98.5% · 0% Bịa đặt ✓"
    timeline.fromTo(
      evStamp,
      { scale: 1.45, opacity: 0 },
      { scale: 1, opacity: 1, duration: 0.42, ease: 'back.out(1.7)' },
      6.58
    );

    // Live Question counter 01 -> 40
    timeline.to(
      {},
      {
        duration: 1.1,
        ease: 'power2.out',
        onUpdate() {
          if (!bloomCounter) return;
          const val = Math.max(1, Math.round(1 + this.progress() * 39));
          bloomCounter.textContent = String(val).padStart(2, '0');
        },
      },
      7.4
    );

    // ===================== MATCH-CUT 2 -> HỒI III (9.35s - 10.25s) =====================
    timeline.to([bloomHeader, evSourceCard, cap2], { opacity: 0, y: -24, duration: 0.32, ease: 'power2.in' }, 9.35);
    timeline.to(
      evQuestionCard,
      { x: -580, scale: 0.86, rotateY: -12, opacity: 0, duration: 0.48, ease: 'expo.inOut' },
      9.48
    );
    timeline.set(act2, { opacity: 0 }, 9.98);

    // ===================== HỒI III: ĐẢO 8 MÃ ĐỀ, OMR & QUANTA (9.95s - 15.60s) =====================
    timeline.set(act3, { opacity: 1 }, 9.95);

    // Deck fans open cleanly from unified position (10.05s -> 11.15s)
    const fanSpecs = [
      { rot: -11, x: -76, y: 24 },
      { rot: -7, x: -50, y: 16 },
      { rot: -3.5, x: -25, y: 8 },
      { rot: 0, x: 0, y: 0 },
    ];
    examCards.forEach((cardEl, idx) => {
      const f = fanSpecs[idx];
      timeline.fromTo(
        cardEl,
        { x: -80, y: 0, rotation: 0, scale: 0.9, opacity: 0 },
        {
          x: f.x,
          y: f.y,
          rotation: f.rot,
          scale: 1,
          opacity: 1,
          duration: 0.68,
          ease: 'back.out(1.4)',
        },
        10.0 + idx * 0.07
      );
    });

    timeline.fromTo(omrCard, { x: 80, opacity: 0 }, { x: 0, opacity: 1, duration: 0.56, ease: 'power4.out' }, 10.2);
    timeline.fromTo(quantaToast, { y: 40, opacity: 0 }, { y: 0, opacity: 1, duration: 0.5, ease: 'back.out(1.4)' }, 10.45);
    timeline.fromTo(cap3, { y: 20, opacity: 0 }, { y: 0, opacity: 1, duration: 0.45, ease: 'power3.out' }, 10.4);

    // Fisher-Yates visible answer option swap (11.70s -> 12.75s): Rows 0<->2 and Rows 1<->3
    timeline.to(shuffleRows[0], { y: 148, duration: 0.85, ease: 'expo.inOut' }, 11.75);
    timeline.to(shuffleRows[2], { y: -148, duration: 0.85, ease: 'expo.inOut' }, 11.75);
    timeline.to(shuffleRows[1], { y: 148, duration: 0.85, ease: 'expo.inOut' }, 11.82);
    timeline.to(shuffleRows[3], { y: -148, duration: 0.85, ease: 'expo.inOut' }, 11.82);

    // Sync OMR Question 01 bubble shift (B -> D) right as Fisher-Yates locks
    timeline.to(omrShiftOld, { backgroundColor: '#FFFFFF', borderColor: '#CBD5E1', duration: 0.25 }, 12.45);
    timeline.to(omrShiftNew, { backgroundColor: primary, borderColor: primary, scale: 1.15, duration: 0.3, yoyo: true, repeat: 1 }, 12.52);
    timeline.to(omrShiftNew, { backgroundColor: primary, borderColor: primary, duration: 0.1 }, 12.95);

    // Quanta AI cursor glides & clicks "Gửi duyệt Q-Group" -> "Trưởng bộ môn Đã duyệt ✓" (13.35s -> 14.10s)
    timeline.set(cursor, { x: 1120, y: 890, opacity: 0 }, 13.35);
    timeline.to(cursor, { opacity: 1, duration: 0.18 }, 13.35);
    timeline.to(cursor, { x: 1620, y: 775, duration: 0.62, ease: 'expo.inOut' }, 13.42);
    timeline.to(cursor, { scale: 0.76, duration: 0.08, yoyo: true, repeat: 1 }, 14.08);
    timeline.fromTo(
      cursorRipple,
      { scale: 0.4, opacity: 1 },
      { scale: 1.9, opacity: 0, duration: 0.48, ease: 'power2.out' },
      14.1
    );

    timeline.to(
      qgroupChip,
      {
        backgroundColor: '#ECFDF5',
        borderColor: '#10B981',
        color: '#047857',
        duration: 0.25,
      },
      14.1
    );
    timeline.call(
      () => {
        if (qgroupChip) qgroupChip.textContent = 'Trưởng bộ môn Đã duyệt ✓';
      },
      [],
      14.1
    );
    timeline.to(qgroupAvatars, { opacity: 1, duration: 0.3 }, 14.18);
    timeline.to(cursor, { opacity: 0, duration: 0.25 }, 14.55);

    // ===================== MATCH-CUT 3 -> HỒI IV (15.05s - 15.65s) =====================
    timeline.to(
      [...examCards, omrCard, quantaToast, cap3],
      { scale: 0.72, opacity: 0, y: -20, duration: 0.45, ease: 'expo.in' },
      15.05
    );
    timeline.to(
      fxLayer,
      { filter: 'brightness(1.06)', duration: 0.16, yoyo: true, repeat: 1 },
      15.46
    );
    timeline.set(state, { shockOriginX: 0.5, shockOriginY: 0.38, shockwave: 0.01 }, 15.55);
    timeline.to(state, { shockwave: 1, duration: 0.65, ease: 'power2.out' }, 15.55);
    timeline.set(act3, { opacity: 0 }, 15.54);

    // ===================== HỒI IV: KẾT TINH THƯƠNG HIỆU SÁNG (15.54s - 20.00s) =====================
    timeline.set(act4, { opacity: 1 }, 15.52);
    timeline.fromTo(
      prismLogoCard,
      { scale: 0.35, rotateY: -90, opacity: 0 },
      { scale: 1, rotateY: 0, opacity: 1, duration: 0.72, ease: 'back.out(1.6)' },
      15.54
    );
    timeline.to(prismGlare, { left: '130%', duration: 0.85, ease: 'power2.inOut' }, 15.95);
    timeline.fromTo(
      finaleTitle,
      { x: 40, opacity: 0 },
      { x: 0, opacity: 1, duration: 0.58, ease: 'power4.out' },
      15.72
    );

    // Horizon Sweep revealing crisp slogan (16.95s -> 18.15s)
    timeline.to(
      finaleSlogan,
      { clipPath: 'inset(0 0% 0 0)', duration: 1.2, ease: 'power2.inOut' },
      16.95
    );
    timeline.to(finaleBeam, { width: '100%', duration: 1.2, ease: 'power2.inOut' }, 16.95);

    timeline.fromTo(
      finalePills,
      { y: 24, scale: 0.92, opacity: 0 },
      { y: 0, scale: 1, opacity: 1, duration: 0.45, stagger: 0.1, ease: 'back.out(1.5)' },
      17.75
    );

    // Calm hold through 20.00s so lecturers read effortlessly
    timeline.to({}, { duration: 1.65 }, 18.35);
  }, stageEl);

  return { context, timeline };
}
