import React, { Suspense } from 'react';
import { AuthMotionShowcase } from '../AuthMotionShowcase';

export type MotionVersionId = 'v1' | 'v2' | 'v3' | 'v4' | 'v5' | 'v6';

export interface ShowcaseMotionVersionMeta {
  id: MotionVersionId;
  testId: string;
  shortLabel: string;
  label: string;
  summary: string;
  isLightStage: boolean;
}

export const SHOWCASE_MOTION_VERSIONS: readonly ShowcaseMotionVersionMeta[] = [
  {
    id: 'v1',
    testId: 'auth-showcase-version-v1-btn',
    shortLabel: 'v1 · SVG',
    label: 'Bản 1: React SVG thuần',
    summary: 'Hoạt cảnh vector SVG & CSS 5 cảnh đầu tiên (gọn nhẹ nhất).',
    isLightStage: false,
  },
  {
    id: 'v2',
    testId: 'auth-showcase-version-v2-btn',
    shortLabel: 'v2 · TikTok',
    label: 'Bản 2: TikTok 4 Cảnh',
    summary: 'Bốn phân cảnh tương tác 60fps phong cách motion TikTok.',
    isLightStage: false,
  },
  {
    id: 'v3',
    testId: 'auth-showcase-version-v3-btn',
    shortLabel: 'v3 · GSAP',
    label: 'Bản 3: GSAP + WebGL (Bước 1)',
    summary: 'Nền WebGL Aurora tối kết hợp Canvas2D & dòng thời gian GSAP đầu tiên.',
    isLightStage: false,
  },
  {
    id: 'v4',
    testId: 'auth-showcase-version-v4-btn',
    shortLabel: 'v4 · Sáng',
    label: 'Bản 4: Tông Sáng Chi Tiết',
    summary: 'Phiên bản nền sáng #F8FAFC với kịch bản chi tiết hơn.',
    isLightStage: true,
  },
  {
    id: 'v5',
    testId: 'auth-showcase-version-v5-btn',
    shortLabel: 'v5 · Kỹ xảo',
    label: 'Bản 5: Ánh Sáng 3D + Morph',
    summary: 'Đèn quay liên tục, góc máy đa hướng, morphing và hỗ trợ Rive/Lottie.',
    isLightStage: true,
  },
  {
    id: 'v6',
    testId: 'auth-showcase-version-v6-btn',
    shortLabel: 'v6 · Obsidian',
    label: 'Bản 6: Obsidian 6 Hồi',
    summary: 'Tái hiện 6 hồi giao diện thật #050B16 kèm ánh sáng 3D & Zoom In/Out.',
    isLightStage: false,
  },
];

const VALID_MOTION_VERSIONS = new Set<string>(['v1', 'v2', 'v3', 'v4', 'v5', 'v6']);

export function parseMotionVersion(raw: string | null | undefined): MotionVersionId {
  if (raw && VALID_MOTION_VERSIONS.has(raw)) {
    return raw as MotionVersionId;
  }
  return 'v6';
}

export function readInitialMotionVersion(): MotionVersionId {
  if (typeof window === 'undefined') return 'v6';
  try {
    const url = new URL(window.location.href);
    return parseMotionVersion(url.searchParams.get('motion'));
  } catch {
    return 'v6';
  }
}

export function syncMotionVersionToUrl(version: MotionVersionId): void {
  if (typeof window === 'undefined' || !window.history?.replaceState) return;
  try {
    const url = new URL(window.location.href);
    if (version === 'v6') {
      url.searchParams.delete('motion');
    } else {
      url.searchParams.set('motion', version);
    }
    window.history.replaceState(null, '', url.toString());
  } catch {
    // Ignore history restrictions in sandboxed/test frames
  }
}

const LazyV1 = React.lazy(() =>
  import('./archive/v1_svg/AuthMotionShowcaseV1').then((m) => ({ default: m.AuthMotionShowcaseV1 }))
);
const LazyV2 = React.lazy(() =>
  import('./archive/v2_tiktok/AuthMotionShowcaseV2').then((m) => ({
    default: m.AuthMotionShowcaseV2,
  }))
);
const LazyV3 = React.lazy(() =>
  import('./archive/v3_gsap_webgl/AuthMotionShowcaseV3').then((m) => ({
    default: m.AuthMotionShowcaseV3,
  }))
);
const LazyV4 = React.lazy(() =>
  import('./archive/v4_bright/AuthMotionShowcaseV4').then((m) => ({
    default: m.AuthMotionShowcaseV4,
  }))
);
const LazyV5 = React.lazy(() =>
  import('./archive/v5_morph_step2/AuthMotionShowcaseV5').then((m) => ({
    default: m.AuthMotionShowcaseV5,
  }))
);

export interface ShowcaseVersionHostProps {
  version: MotionVersionId;
  accentColor?: string;
  secondaryColor?: string;
  brandLogoUrl?: string;
  isActive: boolean;
  isPaused: boolean;
  onComplete: () => void;
}

/**
 * Renders the currently chosen React/SVG/GSAP/WebGL showcase version (`v1`..`v6`).
 * Keeps `v6` eager for zero startup overhead while lazy-loading archived `v1`..`v5`.
 */
export const ShowcaseVersionHost: React.FC<ShowcaseVersionHostProps> = ({
  version,
  accentColor = '#008689',
  secondaryColor = '#0ea5e9',
  brandLogoUrl,
  isActive,
  isPaused,
  onComplete,
}) => {
  if (version === 'v6') {
    return (
      <AuthMotionShowcase
        key="v6"
        accentColor={accentColor}
        secondaryColor={secondaryColor}
        brandLogoUrl={brandLogoUrl}
        isActive={isActive}
        isPaused={isPaused}
        onComplete={onComplete}
      />
    );
  }

  const isLight = version === 'v4' || version === 'v5';
  const fallbackBg = isLight ? 'bg-[#F8FAFC]' : 'bg-[#030712]';

  return (
    <Suspense fallback={<div className={`w-full h-full ${fallbackBg}`} />}>
      {version === 'v1' && (
        <LazyV1
          key="v1"
          accentColor={accentColor}
          secondaryColor={secondaryColor}
          isActive={isActive}
          isPaused={isPaused}
          onComplete={onComplete}
        />
      )}
      {version === 'v2' && (
        <LazyV2
          key="v2"
          accentColor={accentColor}
          secondaryColor={secondaryColor}
          brandLogoUrl={brandLogoUrl}
          isActive={isActive}
          isPaused={isPaused}
          onComplete={onComplete}
        />
      )}
      {version === 'v3' && (
        <LazyV3
          key="v3"
          accentColor={accentColor}
          secondaryColor={secondaryColor}
          brandLogoUrl={brandLogoUrl}
          isActive={isActive}
          isPaused={isPaused}
          onComplete={onComplete}
        />
      )}
      {version === 'v4' && (
        <LazyV4
          key="v4"
          accentColor={accentColor}
          secondaryColor={secondaryColor}
          brandLogoUrl={brandLogoUrl}
          isActive={isActive}
          isPaused={isPaused}
          onComplete={onComplete}
        />
      )}
      {version === 'v5' && (
        <LazyV5
          key="v5"
          accentColor={accentColor}
          secondaryColor={secondaryColor}
          brandLogoUrl={brandLogoUrl}
          isActive={isActive}
          isPaused={isPaused}
          onComplete={onComplete}
        />
      )}
    </Suspense>
  );
};
