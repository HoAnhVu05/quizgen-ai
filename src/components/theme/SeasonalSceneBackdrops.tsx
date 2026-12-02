import React from 'react';
import { SystemThemeId } from '../../types/theme';

/**
 * Bối cảnh thu nhỏ (diorama) & bạn đồng hành chuyển động nhẹ theo từng mùa/ngày lễ.
 * Thiết kế mở viền mềm (không đóng khung hộp chữ nhật), hòa mượt vào nền Sidebar.
 */
export const SeasonalSceneBackdrop: React.FC<{ themeId: SystemThemeId }> = ({ themeId }) => {
  switch (themeId) {
    case 'spring':
      return <SpringTetBackdrop />;
    case 'summer':
      return <SummerBeachBackdrop />;
    case 'autumn':
      return <AutumnStudyBackdrop />;
    case 'winter':
      return <WinterSnowBackdrop />;
    case 'victory_30_4':
      return <VictoryLotusBackdrop />;
    case 'national_day_2_9':
      return <NationalDayFestivalBackdrop />;
    default:
      return null;
  }
};

const SpringTetBackdrop: React.FC = () => (
  <svg viewBox="0 0 260 116" className="w-full h-full overflow-visible" aria-hidden="true">
    <defs>
      <linearGradient id="sbSpringGround" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stopColor="#fde68a" stopOpacity="0.55" />
        <stop offset="100%" stopColor="#fef3c7" stopOpacity="0.15" />
      </linearGradient>
    </defs>

    {/* Soft curved spring mound */}
    <path d="M4 106 Q75 88 135 96 Q198 104 256 92 L256 116 L4 116 Z" fill="url(#sbSpringGround)" />

    {/* Left apricot blossom branch + swaying hanging red lantern */}
    <g className="mascot-leaf-flutter" style={{ transformOrigin: '8px 62px', animationDuration: '6s' }}>
      <path d="M2 74 Q22 52 44 38" stroke="#78350f" strokeWidth="3.2" strokeLinecap="round" fill="none" />
      <path d="M18 58 Q30 60 40 52" stroke="#78350f" strokeWidth="2" strokeLinecap="round" fill="none" />
      <circle cx="28" cy="48" r="5" fill="#fde047" />
      <circle cx="42" cy="38" r="5.5" fill="#facc15" />
      <circle cx="38" cy="52" r="4.5" fill="#fde047" />
      <circle cx="16" cy="59" r="4" fill="#fb7185" />
    </g>
    <g className="scene-lantern-swing" style={{ transformOrigin: '34px 6px' }}>
      <line x1="34" y1="6" x2="34" y2="18" stroke="#b45309" strokeWidth="1.2" />
      <ellipse cx="34" cy="26" rx="9" ry="11" fill="#dc2626" stroke="#fde047" strokeWidth="1.3" />
      <line x1="34" y1="37" x2="34" y2="45" stroke="#f59e0b" strokeWidth="1.6" />
    </g>

    {/* Right peach blossom branch + lantern */}
    <g className="mascot-leaf-flutter" style={{ transformOrigin: '252px 58px', animationDuration: '6.4s', animationDelay: '-2s' }}>
      <path d="M258 72 Q238 48 214 34" stroke="#78350f" strokeWidth="3" strokeLinecap="round" fill="none" />
      <circle cx="216" cy="35" r="5.5" fill="#fda4af" />
      <circle cx="230" cy="46" r="5" fill="#fb7185" />
      <circle cx="242" cy="56" r="4.5" fill="#fda4af" />
    </g>
    <g className="scene-lantern-swing" style={{ transformOrigin: '226px 4px', animationDelay: '-2.2s' }}>
      <line x1="226" y1="4" x2="226" y2="16" stroke="#b45309" strokeWidth="1.2" />
      <ellipse cx="226" cy="24" rx="8" ry="10" fill="#dc2626" stroke="#fde047" strokeWidth="1.3" />
      <line x1="226" y1="34" x2="226" y2="41" stroke="#f59e0b" strokeWidth="1.5" />
    </g>

    {/* Gently falling petals */}
    <ellipse cx="78" cy="20" rx="3" ry="2" fill="#fda4af" className="scene-fall-slow" />
    <ellipse cx="176" cy="14" rx="3" ry="2" fill="#fde047" className="scene-fall-slow" style={{ animationDelay: '-3.5s' }} />

    {/* Flying spring swallow pair */}
    <g className="scene-bird-glide" style={{ transformOrigin: '164px 20px' }}>
      <path d="M154 20 Q160 13 166 19 Q172 13 178 20" stroke="#334155" strokeWidth="2" fill="none" strokeLinecap="round" />
      <path d="M180 26 Q184 21 188 25 Q192 21 196 26" stroke="#475569" strokeWidth="1.6" fill="none" strokeLinecap="round" />
    </g>

    {/* Companion: Cute Chibi Tet Bunny cheering with a lucky red envelope */}
    <g transform="translate(214, 78)">
      <g className="scene-buddy-cheer">
        <ellipse cx="-5" cy="-14" rx="4" ry="10" transform="rotate(-10 -5 -14)" fill="#fff7ed" stroke="#d6d3d1" strokeWidth="1" />
        <ellipse cx="5" cy="-14" rx="4" ry="10" transform="rotate(10 5 -14)" fill="#fff7ed" stroke="#d6d3d1" strokeWidth="1" />
        <ellipse cx="0" cy="14" rx="11" ry="11" fill="#dc2626" stroke="#fde047" strokeWidth="1.2" />
        <circle cx="0" cy="0" r="10.5" fill="#fff7ed" stroke="#d6d3d1" strokeWidth="1" />
        <circle cx="-3.5" cy="-1" r="1.5" fill="#1e293b" />
        <circle cx="3.5" cy="-1" r="1.5" fill="#1e293b" />
        <ellipse cx="-6" cy="2" rx="2.2" ry="1.3" fill="#fda4af" />
        <ellipse cx="6" cy="2" rx="2.2" ry="1.3" fill="#fda4af" />
        {/* Tiny red lucky envelope */}
        <rect x="-15" y="6" width="8" height="11" rx="1.5" transform="rotate(-18 -11 11)" fill="#ef4444" stroke="#fde047" strokeWidth="1" />
      </g>
    </g>

    {/* Mini festive drum on left */}
    <g transform="translate(36, 92)">
      <line x1="-8" y1="8" x2="-11" y2="16" stroke="#78350f" strokeWidth="2" />
      <line x1="8" y1="8" x2="11" y2="16" stroke="#78350f" strokeWidth="2" />
      <ellipse cx="0" cy="2" rx="12" ry="9" fill="#dc2626" stroke="#fbbf24" strokeWidth="1.5" />
      <ellipse cx="0" cy="-2" rx="9" ry="5" fill="#fef3c7" />
    </g>
  </svg>
);

const SummerBeachBackdrop: React.FC = () => (
  <svg viewBox="0 0 260 116" className="w-full h-full overflow-visible" aria-hidden="true">
    <defs>
      <linearGradient id="sbOcean" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stopColor="#38bdf8" stopOpacity="0.48" />
        <stop offset="100%" stopColor="#06b6d4" stopOpacity="0.18" />
      </linearGradient>
      <linearGradient id="sbSand" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stopColor="#fde68a" stopOpacity="0.82" />
        <stop offset="100%" stopColor="#fef9c3" stopOpacity="0.22" />
      </linearGradient>
    </defs>

    {/* Warm sun spinning slowly top-left */}
    <g transform="translate(40, 24)">
      <g className="scene-sun-spin">
        {[0, 45, 90, 135, 180, 225, 270, 315].map((a) => (
          <line
            key={a}
            x1="0"
            y1="-16"
            x2="0"
            y2="-21"
            transform={`rotate(${a})`}
            stroke="#fbbf24"
            strokeWidth="2.2"
            strokeLinecap="round"
          />
        ))}
      </g>
      <circle cx="0" cy="0" r="11" fill="#fde047" />
    </g>

    {/* Drifting puffy cloud */}
    <g transform="translate(132, 20)">
      <g className="scene-cloud-drift">
        <ellipse cx="0" cy="4" rx="18" ry="8" fill="#ffffff" opacity="0.9" />
        <circle cx="-6" cy="-1" r="8" fill="#ffffff" opacity="0.95" />
        <circle cx="6" cy="0" r="7" fill="#ffffff" opacity="0.95" />
      </g>
    </g>

    {/* Rippling turquoise sea horizon */}
    <g className="scene-wave-drift">
      <path d="M-16 86 Q40 78 96 86 T208 86 T300 86 L300 116 L-16 116 Z" fill="url(#sbOcean)" />
    </g>

    {/* Warm golden sandy shore */}
    <path d="M4 98 Q84 86 156 96 Q216 104 256 94 L256 116 L4 116 Z" fill="url(#sbSand)" />

    {/* Swaying tropical palm tree on left */}
    <g transform="translate(26, 98)">
      <path d="M0 0 Q6 -30 -4 -58" stroke="#92400e" strokeWidth="5" strokeLinecap="round" fill="none" />
      <g className="mascot-leaf-flutter" style={{ transformOrigin: '-4px -58px', animationDuration: '5.6s' }}>
        <path d="M-4 -58 Q-24 -68 -30 -52" stroke="#16a34a" strokeWidth="5" strokeLinecap="round" fill="none" />
        <path d="M-4 -58 Q16 -72 24 -56" stroke="#22c55e" strokeWidth="5" strokeLinecap="round" fill="none" />
        <path d="M-4 -58 Q-12 -80 4 -78" stroke="#4ade80" strokeWidth="4.5" strokeLinecap="round" fill="none" />
      </g>
    </g>

    {/* Beach umbrella on right */}
    <g transform="translate(226, 94) rotate(-8)">
      <line x1="0" y1="0" x2="0" y2="-40" stroke="#78350f" strokeWidth="2.5" strokeLinecap="round" />
      <path d="M-24 -36 Q0 -56 24 -36 Z" fill="#06b6d4" />
      <path d="M-12 -36 Q0 -55 12 -36 Z" fill="#ffffff" opacity="0.88" />
    </g>

    {/* Companion: Cute Red Beach Crab scuttling gently along the shore */}
    <g transform="translate(206, 98)">
      <g className="scene-crab-scuttle">
        <path d="M-9 2 L-14 7 M-6 4 L-9 9 M9 2 L14 7 M6 4 L9 9" stroke="#dc2626" strokeWidth="1.8" strokeLinecap="round" />
        <path d="M-10 -4 C-16 -10, -14 -16, -9 -13 M10 -4 C16 -10, 14 -16, 9 -13" stroke="#ef4444" strokeWidth="2.6" strokeLinecap="round" fill="none" />
        <ellipse cx="0" cy="0" rx="10" ry="7" fill="#ef4444" />
        <circle cx="-3.5" cy="-4" r="1.4" fill="#ffffff" />
        <circle cx="3.5" cy="-4" r="1.4" fill="#ffffff" />
        <circle cx="-3.5" cy="-4" r="0.7" fill="#0f172a" />
        <circle cx="3.5" cy="-4" r="0.7" fill="#0f172a" />
      </g>
    </g>
  </svg>
);

const AutumnStudyBackdrop: React.FC = () => (
  <svg viewBox="0 0 260 116" className="w-full h-full overflow-visible" aria-hidden="true">
    <defs>
      <linearGradient id="sbAutumnGround" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stopColor="#fdba74" stopOpacity="0.6" />
        <stop offset="100%" stopColor="#ffedd5" stopOpacity="0.16" />
      </linearGradient>
    </defs>

    {/* Soft autumn hill */}
    <path d="M4 102 Q72 88 136 96 Q204 104 256 90 L256 116 L4 116 Z" fill="url(#sbAutumnGround)" />

    {/* Warm maple tree swaying on left */}
    <g transform="translate(30, 96)">
      <path d="M0 0 Q2 -26 0 -46" stroke="#7c2d12" strokeWidth="5.5" strokeLinecap="round" fill="none" />
      <g className="mascot-leaf-flutter" style={{ transformOrigin: '0px -46px', animationDuration: '6.2s' }}>
        <circle cx="-12" cy="-54" r="16" fill="#ea580c" opacity="0.92" />
        <circle cx="10" cy="-56" r="15" fill="#f59e0b" opacity="0.92" />
        <circle cx="0" cy="-68" r="17" fill="#d97706" opacity="0.95" />
      </g>
      {/* Cute mini mushrooms by tree root */}
      <rect x="12" y="-7" width="3.5" height="7" rx="1" fill="#fef3c7" />
      <path d="M8 -6 Q13.8 -14 19.5 -6 Z" fill="#dc2626" />
    </g>

    {/* Warm glowing street lantern on right */}
    <g transform="translate(234, 96)">
      <line x1="0" y1="0" x2="0" y2="-56" stroke="#57534e" strokeWidth="2.5" />
      <line x1="0" y1="-56" x2="-10" y2="-56" stroke="#57534e" strokeWidth="2" />
      <circle cx="-10" cy="-49" r="9" fill="#fde047" opacity="0.28" className="mascot-sparkle-pulse" />
      <rect x="-13.5" y="-54" width="7" height="9" rx="2" fill="#fef08a" stroke="#78350f" strokeWidth="1.2" />
    </g>

    {/* Falling golden maple leaves */}
    <path d="M86 16 L90 22 L84 24 Z" fill="#f59e0b" className="scene-fall-slow" />
    <path d="M168 18 L173 24 L166 25 Z" fill="#ea580c" className="scene-fall-slow" style={{ animationDelay: '-3.8s' }} />

    {/* Companion: Cute Mini Hedgehog Scholar reading a tiny open book */}
    <g transform="translate(206, 86)">
      <g className="scene-buddy-cheer" style={{ animationDuration: '4.8s' }}>
        {/* Spiky warm chestnut back + tiny round ears */}
        <ellipse cx="4" cy="2" rx="14" ry="12" fill="#9a3412" />
        <circle cx="-7" cy="-5" r="3" fill="#fed7aa" stroke="#9a3412" strokeWidth="1" />
        <circle cx="7" cy="-5" r="3" fill="#fed7aa" stroke="#9a3412" strokeWidth="1" />
        <ellipse cx="0" cy="4" rx="11" ry="9.5" fill="#fed7aa" />
        <circle cx="-4" cy="2" r="1.4" fill="#29150e" />
        <circle cx="3" cy="2" r="1.4" fill="#29150e" />
        <circle cx="-0.5" cy="5" r="1.8" fill="#7c2d12" />
        {/* Tiny open book */}
        <path d="M-12 9 L-1 12 L10 9 L10 15 L-1 17 L-12 15 Z" fill="#ffffff" stroke="#b45309" strokeWidth="1.2" />
      </g>
    </g>
  </svg>
);

const WinterSnowBackdrop: React.FC = () => (
  <svg viewBox="0 0 260 116" className="w-full h-full overflow-visible" aria-hidden="true">
    <defs>
      <linearGradient id="sbSnowMound" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stopColor="#dbeafe" stopOpacity="0.88" />
        <stop offset="100%" stopColor="#eff6ff" stopOpacity="0.22" />
      </linearGradient>
    </defs>

    {/* Curved snowbanks */}
    <path d="M4 102 Q72 86 144 96 Q204 104 256 90 L256 116 L4 116 Z" fill="url(#sbSnowMound)" />

    {/* Snow-dusted pine trees */}
    <g transform="translate(28, 96)">
      <rect x="-3" y="-12" width="6" height="12" fill="#78350f" />
      <polygon points="0,-64 -20,-34 20,-34" fill="#0f766e" />
      <polygon points="0,-46 -24,-12 24,-12" fill="#115e59" />
      <path d="M-10 -48 Q0 -43 10 -48 L0 -64 Z" fill="#ffffff" opacity="0.92" />
      <circle cx="-6" cy="-26" r="2" fill="#fde047" className="mascot-sparkle-pulse" />
      <circle cx="8" cy="-20" r="2" fill="#38bdf8" className="mascot-sparkle-pulse" style={{ animationDelay: '-1.5s' }} />
    </g>

    <g transform="translate(236, 94) scale(0.82)">
      <rect x="-3" y="-12" width="6" height="12" fill="#78350f" />
      <polygon points="0,-58 -18,-30 18,-30" fill="#0f766e" />
      <polygon points="0,-42 -22,-10 22,-10" fill="#115e59" />
      <path d="M-8 -44 Q0 -40 8 -44 L0 -58 Z" fill="#ffffff" opacity="0.92" />
    </g>

    {/* Gentle falling snow */}
    <circle cx="72" cy="14" r="2.6" fill="#93c5fd" className="scene-fall-slow" />
    <circle cx="156" cy="10" r="2.2" fill="#bae6fd" className="scene-fall-slow" style={{ animationDelay: '-2.6s' }} />
    <circle cx="192" cy="18" r="2.5" fill="#93c5fd" className="scene-fall-slow" style={{ animationDelay: '-4.9s' }} />

    {/* Companion: Cute Mini Snowman waving twig arms */}
    <g transform="translate(204, 84)">
      <g className="scene-buddy-cheer">
        <line x1="-10" y1="2" x2="-20" y2="-6" stroke="#78350f" strokeWidth="2" strokeLinecap="round" />
        <line x1="10" y1="2" x2="20" y2="-5" stroke="#78350f" strokeWidth="2" strokeLinecap="round" />
        <circle cx="0" cy="8" r="12" fill="#ffffff" stroke="#bae6fd" strokeWidth="1.4" />
        <circle cx="0" cy="-6" r="9" fill="#ffffff" stroke="#bae6fd" strokeWidth="1.4" />
        {/* Cozy scarf & beanie */}
        <rect x="-7" y="0" width="14" height="4" rx="2" fill="#ef4444" />
        <path d="M-8 -11 Q0 -21 8 -11 Z" fill="#2563eb" />
        <circle cx="-3" cy="-7" r="1.2" fill="#0f172a" />
        <circle cx="3" cy="-7" r="1.2" fill="#0f172a" />
        <polygon points="0,-5 6,-4 0,-3" fill="#f97316" />
      </g>
    </g>
  </svg>
);

const VictoryLotusBackdrop: React.FC = () => (
  <svg viewBox="0 0 260 116" className="w-full h-full overflow-visible" aria-hidden="true">
    <defs>
      <linearGradient id="sbLake" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stopColor="#99f6e4" stopOpacity="0.45" />
        <stop offset="100%" stopColor="#ccfbf1" stopOpacity="0.12" />
      </linearGradient>
    </defs>

    {/* Warm sunrise halo */}
    <circle cx="130" cy="84" r="46" fill="#fef08a" opacity="0.34" />

    {/* Peaceful lotus lake ripples */}
    <g className="scene-wave-drift">
      <path d="M-10 96 Q68 88 134 96 T274 96 L274 116 L-10 116 Z" fill="url(#sbLake)" />
    </g>

    {/* Left lotus pad & blooming lotus bud */}
    <g transform="translate(38, 98)">
      <g className="mascot-leaf-flutter" style={{ transformOrigin: '0px 0px', animationDuration: '6s' }}>
        <ellipse cx="0" cy="4" rx="22" ry="6" fill="#10b981" opacity="0.72" />
        <path d="M-8 0 Q0 -18 8 0 Z" fill="#f472b6" />
        <path d="M-12 2 Q-4 -12 0 2 Z" fill="#f9a8d4" />
      </g>
    </g>

    {/* Right lotus pad & bud */}
    <g transform="translate(222, 98)">
      <g className="mascot-leaf-flutter" style={{ transformOrigin: '0px 0px', animationDelay: '-2.5s', animationDuration: '6s' }}>
        <ellipse cx="0" cy="4" rx="20" ry="6" fill="#10b981" opacity="0.72" />
        <path d="M-7 0 Q0 -16 7 0 Z" fill="#f472b6" />
      </g>
    </g>

    {/* Companion: Second smaller Peace Dove gliding gracefully on left sky */}
    <g transform="translate(54, 34)">
      <g className="scene-bird-glide">
        <path d="M-12 0 C-18 -10, -28 -8, -24 2 C-18 5, -12 3, -8 2 Z" fill="#f8fafc" stroke="#94a3b8" strokeWidth="1.2" />
        <path d="M4 -2 C10 -12, 20 -10, 16 0 C10 3, 4 2, 0 1 Z" fill="#f8fafc" stroke="#94a3b8" strokeWidth="1.2" />
        <ellipse cx="-2" cy="2" rx="8" ry="6" fill="#ffffff" stroke="#94a3b8" strokeWidth="1.2" />
        <circle cx="5" cy="-2" r="5" fill="#ffffff" stroke="#94a3b8" strokeWidth="1.2" />
        <polygon points="9,-2 13,-1 9,0" fill="#f59e0b" />
      </g>
    </g>

    {/* Distant birds */}
    <path d="M198 28 Q203 22 208 27 Q213 22 218 28" stroke="#64748b" strokeWidth="1.6" fill="none" strokeLinecap="round" className="scene-bird-glide" style={{ animationDelay: '-3s' }} />
  </svg>
);

const NationalDayFestivalBackdrop: React.FC = () => (
  <svg viewBox="0 0 260 116" className="w-full h-full overflow-visible" aria-hidden="true">
    <defs>
      <linearGradient id="sbFestGround" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stopColor="#fecaca" stopOpacity="0.48" />
        <stop offset="100%" stopColor="#fef2f2" stopOpacity="0.12" />
      </linearGradient>
    </defs>

    {/* Soft festive red-gold plaza curve */}
    <path d="M4 102 Q76 88 134 96 Q204 104 256 92 L256 116 L4 116 Z" fill="url(#sbFestGround)" />

    {/* Swaying festival lanterns left & right */}
    <g className="scene-lantern-swing" style={{ transformOrigin: '28px 6px' }}>
      <line x1="28" y1="6" x2="28" y2="18" stroke="#b45309" strokeWidth="1.2" />
      <ellipse cx="28" cy="26" rx="9" ry="11" fill="#dc2626" stroke="#fde047" strokeWidth="1.4" />
      <polygon points="28,22 29.2,25 32.4,25.2 29.9,27 30.8,30 28,28.2 25.2,30 26.1,27 23.6,25.2 26.8,25" fill="#fde047" />
    </g>
    <g className="scene-lantern-swing" style={{ transformOrigin: '232px 6px', animationDelay: '-2.5s' }}>
      <line x1="232" y1="6" x2="232" y2="18" stroke="#b45309" strokeWidth="1.2" />
      <ellipse cx="232" cy="26" rx="9" ry="11" fill="#dc2626" stroke="#fde047" strokeWidth="1.4" />
      <polygon points="232,22 233.2,25 236.4,25.2 233.9,27 234.8,30 232,28.2 229.2,30 230.1,27 227.6,25.2 230.8,25" fill="#fde047" />
    </g>

    {/* Gentle celebratory fireworks bursts */}
    <g transform="translate(64, 26)">
      <g className="scene-firework-pop">
        {[0, 60, 120, 180, 240, 300].map((d) => (
          <line key={d} x1="0" y1="-4" x2="0" y2="-10" transform={`rotate(${d})`} stroke="#facc15" strokeWidth="1.8" strokeLinecap="round" />
        ))}
      </g>
    </g>
    <g transform="translate(194, 22)">
      <g className="scene-firework-pop" style={{ animationDelay: '-2.4s' }}>
        {[0, 60, 120, 180, 240, 300].map((d) => (
          <line key={d} x1="0" y1="-4" x2="0" y2="-9" transform={`rotate(${d})`} stroke="#fb7185" strokeWidth="1.8" strokeLinecap="round" />
        ))}
      </g>
    </g>

    {/* Companion: Cute Mini Star Buddy waving a tiny Vietnam flag */}
    <g transform="translate(210, 82)">
      <g className="scene-buddy-cheer">
        {/* Tiny waving flag */}
        <g className="mascot-arm-wave" style={{ transformOrigin: '-8px 4px' }}>
          <line x1="-10" y1="8" x2="-16" y2="-12" stroke="#b45309" strokeWidth="1.8" strokeLinecap="round" />
          <rect x="-32" y="-16" width="17" height="11" rx="1.5" fill="#dc2626" stroke="#fde047" strokeWidth="0.9" />
          <polygon points="-23.5,-13.5 -22.6,-11 -20,-10.8 -22,-9.2 -21.3,-6.8 -23.5,-8.2 -25.7,-6.8 -25,-9.2 -27,-10.8 -24.4,-11" fill="#fde047" />
        </g>
        <polygon
          points="0,-16 4.5,-5.5 16,-4.5 7,3 9.8,14 0,8 -9.8,14 -7,3 -16,-4.5 -4.5,-5.5"
          fill="#facc15"
          stroke="#b45309"
          strokeWidth="1.4"
          strokeLinejoin="round"
        />
        <circle cx="-3.2" cy="-2" r="1.4" fill="#1e293b" />
        <circle cx="3.2" cy="-2" r="1.4" fill="#1e293b" />
        <path d="M-2.2 1.5 Q0 4 2.2 1.5" stroke="#7c2d12" strokeWidth="1.3" fill="none" strokeLinecap="round" />
      </g>
    </g>
  </svg>
);
