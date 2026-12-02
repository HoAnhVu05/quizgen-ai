import React from 'react';

/**
 * Linh vật Chim Bồ Câu Hòa Bình & Đóa Sen Hồng (Chủ đề 30/4) dạng SVG phân khớp đa động tác:
 * - Vỗ hai cánh độc lập, nghiêng đầu + chớp mắt tự nhiên, cành ô-liu đung đưa
 * - Đóa sen & dải lụa đỏ nâng đỡ nhịp nhàng, hai ngôi sao vàng nhấp nháy
 */
export const VictoryDoveMascotSVG: React.FC = () => (
  <svg
    viewBox="0 0 360 300"
    className="h-24 w-auto overflow-visible drop-shadow-[0_6px_12px_rgba(15,23,42,0.14)]"
    aria-hidden="true"
  >
    <defs>
      <radialGradient id="vdLotusOuter" cx="50%" cy="28%" r="72%">
        <stop offset="0%" stopColor="#ffd1e1" />
        <stop offset="55%" stopColor="#f472b6" />
        <stop offset="100%" stopColor="#be185d" />
      </radialGradient>
      <radialGradient id="vdLotusInner" cx="50%" cy="22%" r="76%">
        <stop offset="0%" stopColor="#fff0f5" />
        <stop offset="50%" stopColor="#f9a8d4" />
        <stop offset="100%" stopColor="#db2777" />
      </radialGradient>
      <linearGradient id="vdGold3d" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stopColor="#fef08a" />
        <stop offset="45%" stopColor="#facc15" />
        <stop offset="100%" stopColor="#ca8a04" />
      </linearGradient>
      <linearGradient id="vdRibbonRed" x1="0%" y1="0%" x2="100%" y2="85%">
        <stop offset="0%" stopColor="#ef4444" />
        <stop offset="55%" stopColor="#dc2626" />
        <stop offset="100%" stopColor="#991b1b" />
      </linearGradient>
      <radialGradient id="vdDoveBody" cx="35%" cy="28%" r="75%">
        <stop offset="0%" stopColor="#ffffff" />
        <stop offset="68%" stopColor="#f1f5f9" />
        <stop offset="100%" stopColor="#cbd5e1" />
      </radialGradient>
      <linearGradient id="vdLeafGreen" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stopColor="#34d399" />
        <stop offset="100%" stopColor="#047857" />
      </linearGradient>
    </defs>

    {/* Twinkling background stars */}
    <g className="mascot-sparkle-pulse" style={{ transformOrigin: '88px 82px' }}>
      <polygon
        points="88,68 92,77 101,78 94,84 96,93 88,88 80,93 82,84 75,78 84,77"
        fill="url(#vdGold3d)"
      />
    </g>
    <g
      className="mascot-sparkle-pulse"
      style={{ transformOrigin: '274px 78px', animationDelay: '-2.1s' }}
    >
      <polygon
        points="274,66 277,73 285,74 279,79 281,86 274,82 267,86 269,79 263,74 271,73"
        fill="url(#vdGold3d)"
      />
    </g>

    {/* Crimson victory ribbon & blooming lotus cradle */}
    <g className="mascot-prop-tilt" style={{ transformOrigin: '180px 236px' }}>
      <path
        d="M44 232 C96 280, 264 280, 316 232 C288 214, 266 212, 246 224 C212 244, 148 244, 114 224 C94 212, 72 214, 44 232 Z"
        fill="url(#vdRibbonRed)"
        stroke="#fde047"
        strokeWidth="2.5"
        strokeLinejoin="round"
      />
      <path d="M90 224 C60 208, 54 176, 74 164 C96 172, 116 200, 126 226 Z" fill="url(#vdLeafGreen)" />
      <path d="M270 224 C300 208, 306 176, 286 164 C264 172, 244 200, 234 226 Z" fill="url(#vdLeafGreen)" />

      {/* Outer petals gently breathe open/shut */}
      <g className="mascot-wing-left" style={{ transformOrigin: '180px 236px', animationDuration: '5.5s' }}>
        <path d="M180 236 C134 238, 90 212, 92 172 C122 174, 154 198, 180 236 Z" fill="url(#vdLotusOuter)" />
      </g>
      <g className="mascot-wing-right" style={{ transformOrigin: '180px 236px', animationDuration: '5.5s' }}>
        <path d="M180 236 C226 238, 270 212, 268 172 C238 174, 206 198, 180 236 Z" fill="url(#vdLotusOuter)" />
      </g>
      <path d="M180 236 C138 224, 116 178, 136 138 C158 158, 174 194, 180 236 Z" fill="url(#vdLotusInner)" />
      <path d="M180 236 C222 224, 244 178, 224 138 C202 158, 186 194, 180 236 Z" fill="url(#vdLotusInner)" />
      <path d="M180 236 C154 200, 154 142, 180 112 C206 142, 206 200, 180 236 Z" fill="url(#vdLotusInner)" />
    </g>

    {/* Articulated Chibi White Peace Dove */}
    <g transform="translate(180, 118)">
      <g className="mascot-stride-bob" style={{ animationDuration: '3.4s' }}>
      {/* Little golden dove feet */}
      <g className="mascot-leg-step" style={{ transformOrigin: '-9px 34px', animationDuration: '3.2s' }}>
        <path d="M-12 34 L-15 44 M-9 35 L-9 45 M-6 34 L-4 43" stroke="#f59e0b" strokeWidth="2.6" strokeLinecap="round" />
      </g>
      <g className="mascot-leg-step" style={{ transformOrigin: '9px 34px', animationDuration: '3.2s', animationDelay: '-1.6s' }}>
        <path d="M6 34 L4 43 M9 35 L9 45 M12 34 L15 44" stroke="#f59e0b" strokeWidth="2.6" strokeLinecap="round" />
      </g>

      {/* Left & Right flapping curved feathered wings */}
      <g className="mascot-wing-left" style={{ transformOrigin: '-12px 2px', animationDuration: '3.2s' }}>
        <path
          d="M-12 -2 C-34 -46, -82 -44, -84 -16 C-85 -3, -72 6, -58 6 C-66 14, -52 20, -34 14 C-24 12, -16 10, -8 8 Z"
          fill="url(#vdDoveBody)"
          stroke="#cbd5e1"
          strokeWidth="1.5"
          strokeLinejoin="round"
        />
      </g>
      <g className="mascot-wing-right" style={{ transformOrigin: '12px 2px', animationDuration: '3.2s' }}>
        <path
          d="M12 -2 C34 -46, 82 -44, 84 -16 C85 -3, 72 6, 58 6 C66 14, 52 20, 34 14 C24 12, 16 10, 8 8 Z"
          fill="url(#vdDoveBody)"
          stroke="#cbd5e1"
          strokeWidth="1.5"
          strokeLinejoin="round"
        />
      </g>

      {/* Breathing body + chest star */}
      <g className="mascot-breathe" style={{ transformOrigin: '0px 14px' }}>
        <ellipse cx="0" cy="14" rx="28" ry="25" fill="url(#vdDoveBody)" />
        <polygon
          points="0,3 3.2,10 10.6,10.8 5,15.6 6.6,22.8 0,19 -6.6,22.8 -5,15.6 -10.6,10.8 -3.2,10"
          fill="url(#vdGold3d)"
          stroke="#b45309"
          strokeWidth="1"
        />
      </g>

      {/* Head with curious slow tilt, blink, and bobbing olive sprig */}
      <g className="mascot-head-look" style={{ transformOrigin: '0px -6px' }}>
        <circle cx="0" cy="-16" r="22" fill="url(#vdDoveBody)" />
        <g className="mascot-eye-blink" style={{ transformOrigin: '0px -19px' }}>
          <circle cx="-8.5" cy="-19" r="3.6" fill="#1e293b" />
          <circle cx="-9.5" cy="-20.2" r="1.3" fill="#ffffff" />
          <circle cx="8.5" cy="-19" r="3.6" fill="#1e293b" />
          <circle cx="7.5" cy="-20.2" r="1.3" fill="#ffffff" />
        </g>
        <ellipse cx="-14" cy="-12" rx="4.2" ry="2.5" fill="#fda4af" opacity="0.72" />
        <ellipse cx="14" cy="-12" rx="4.2" ry="2.5" fill="#fda4af" opacity="0.72" />
        <path d="M-4 -12 L4 -12 L0 -6 Z" fill="#f59e0b" />
        <g className="mascot-leaf-flutter" style={{ transformOrigin: '3px -9px' }}>
          <path d="M3 -9 C14 -6, 22 -14, 28 -22" stroke="#15803d" strokeWidth="2.2" fill="none" strokeLinecap="round" />
          <ellipse cx="18" cy="-14" rx="5" ry="2.6" transform="rotate(-35 18 -14)" fill="#22c55e" />
          <ellipse cx="26" cy="-20" rx="5" ry="2.6" transform="rotate(-15 26 -20)" fill="#4ade80" />
        </g>
      </g>
      </g>
    </g>
  </svg>
);

/**
 * Linh vật Bé Sao Vàng Quốc Khánh 2/9 dạng SVG phân khớp đa động tác:
 * - Bước chân đi tuần tra chậm rãi, vẫy hai tay chào mừng, đầu gật gù & chớp mắt
 * - Khăn quàng đỏ và dải cờ tổ quốc phấp phới nhẹ theo nhịp
 */
export const NationalDayStarMascotSVG: React.FC = () => (
  <svg
    viewBox="0 0 360 320"
    className="h-24 w-auto overflow-visible drop-shadow-[0_6px_12px_rgba(15,23,42,0.14)]"
    aria-hidden="true"
  >
    <defs>
      <radialGradient id="ndStarMascot" cx="38%" cy="32%" r="72%">
        <stop offset="0%" stopColor="#fef9c3" />
        <stop offset="38%" stopColor="#facc15" />
        <stop offset="85%" stopColor="#eab308" />
        <stop offset="100%" stopColor="#b45309" />
      </radialGradient>
      <linearGradient id="ndScarfRed" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stopColor="#ef4444" />
        <stop offset="60%" stopColor="#dc2626" />
        <stop offset="100%" stopColor="#991b1b" />
      </linearGradient>
      <linearGradient id="ndFlagWave" x1="0%" y1="0%" x2="100%" y2="65%">
        <stop offset="0%" stopColor="#f87171" />
        <stop offset="45%" stopColor="#dc2626" />
        <stop offset="100%" stopColor="#991b1b" />
      </linearGradient>
    </defs>

    {/* Flowing celebratory crimson banner wave */}
    <g className="mascot-scarf-sway" style={{ transformOrigin: '60px 160px', animationDuration: '6.2s' }}>
      <path
        d="M46 164 C66 80, 232 50, 310 102 C286 146, 280 182, 296 218 C220 174, 110 208, 46 164 Z"
        fill="url(#ndFlagWave)"
        stroke="#fde047"
        strokeWidth="2.5"
        strokeLinejoin="round"
      />
    </g>

    {/* Festive twinkling sparks */}
    <circle cx="76" cy="76" r="5" fill="#fde047" className="mascot-sparkle-pulse" style={{ transformOrigin: '76px 76px' }} />
    <circle cx="290" cy="74" r="6" fill="#fde047" className="mascot-sparkle-pulse" style={{ transformOrigin: '290px 74px', animationDelay: '-1.8s' }} />
    <circle cx="308" cy="138" r="4" fill="#fca5a5" className="mascot-sparkle-pulse" style={{ transformOrigin: '308px 138px', animationDelay: '-3.1s' }} />

    {/* Articulated Chibi Golden Star */}
    <g transform="translate(180, 176)">
      <g className="mascot-stride-bob">
      {/* Stepping little red-gold sneakers at star lower points */}
      <g className="mascot-leg-step" style={{ transformOrigin: '-42px 72px' }}>
        <path d="M-44 68 L-48 92" stroke="#ca8a04" strokeWidth="10" strokeLinecap="round" />
        <ellipse cx="-52" cy="96" rx="15" ry="9" fill="#dc2626" stroke="#fde047" strokeWidth="2" />
      </g>
      <g className="mascot-leg-step" style={{ transformOrigin: '42px 72px', animationDelay: '-1.3s' }}>
        <path d="M44 68 L48 92" stroke="#ca8a04" strokeWidth="10" strokeLinecap="round" />
        <ellipse cx="52" cy="96" rx="15" ry="9" fill="#dc2626" stroke="#fde047" strokeWidth="2" />
      </g>

      {/* Left waving arm */}
      <g className="mascot-arm-wave" style={{ transformOrigin: '-54px -4px' }}>
        <path d="M-54 -4 C-86 -18, -104 -46, -92 -56 C-82 -64, -70 -44, -52 -20 Z" fill="url(#ndStarMascot)" stroke="#ca8a04" strokeWidth="2" />
      </g>

      {/* Right swinging arm */}
      <g className="mascot-arm-front" style={{ transformOrigin: '54px 0px', animationDuration: '4.4s' }}>
        <path d="M54 0 C82 14, 96 38, 84 48 C74 56, 60 36, 48 16 Z" fill="url(#ndStarMascot)" stroke="#ca8a04" strokeWidth="2" />
      </g>

      {/* Breathing Star Torso */}
      <g className="mascot-breathe" style={{ transformOrigin: '0px 0px' }}>
        <path
          d="M0,-102 C10,-102 20,-52 27,-42 C35,-34 90,-36 94,-26 C98,-16 52,16 48,26 C44,37 64,84 56,90 C48,96 8,66 0,66 C-8,66 -48,96 -56,90 C-64,84 -44,37 -48,26 C-52,16 -98,-16 -94,-26 C-90,-36 -35,-34 -27,-42 C-20,-52 -10,-102 0,-102 Z"
          fill="url(#ndStarMascot)"
          stroke="#ca8a04"
          strokeWidth="2.5"
          strokeLinejoin="round"
        />
        <ellipse cx="-14" cy="-54" rx="14" ry="8" transform="rotate(-20 -14 -54)" fill="#ffffff" opacity="0.45" />

        {/* Scarf collar + animated swaying ribbon tail */}
        <path d="M-32 18 C-12 30, 12 30, 32 18 C28 32, 14 38, 0 38 C-14 38, -28 32, -32 18 Z" fill="url(#ndScarfRed)" />
        <g className="mascot-scarf-sway" style={{ transformOrigin: '10px 28px' }}>
          <path d="M10 28 L34 56 L16 62 L3 34 Z" fill="url(#ndScarfRed)" />
        </g>

        {/* Expressive blinking face with gentle head tilt */}
        <g className="mascot-head-look" style={{ transformOrigin: '0px -12px' }}>
          <g className="mascot-eye-blink" style={{ transformOrigin: '0px -12px' }}>
            <circle cx="-18" cy="-12" r="7" fill="#1e293b" />
            <circle cx="-20.5" cy="-14.5" r="2.5" fill="#ffffff" />
            <circle cx="18" cy="-12" r="7" fill="#1e293b" />
            <circle cx="15.5" cy="-14.5" r="2.5" fill="#ffffff" />
          </g>
          <ellipse cx="-30" cy="0" rx="8" ry="4.5" fill="#fb7185" opacity="0.65" />
          <ellipse cx="30" cy="0" rx="8" ry="4.5" fill="#fb7185" opacity="0.65" />
          <path d="M-10 0 Q0 11 10 0" stroke="#7c2d12" strokeWidth="3.5" fill="none" strokeLinecap="round" />
        </g>
      </g>
      </g>
    </g>
  </svg>
);
