import React from 'react';

/**
 * Bé Sóc Tri Thức (Mùa Thu) — Vector SVG 2.5D phân khớp khép kín 100%, không rách viền:
 * - Đuôi bông xù vẫy chậm, hai chân bước nhẹ, hai tay ôm chồng sách + lá phong khẽ rung
 * - Đầu đeo kính tròn nghiêng chậm rãi + chớp mắt tự nhiên, đuôi khăn len đung đưa
 */
export const AutumnSquirrelMascotSVG: React.FC = () => (
  <svg
    viewBox="0 0 340 340"
    className="h-24 w-auto overflow-visible drop-shadow-[0_6px_12px_rgba(15,23,42,0.14)]"
    aria-hidden="true"
  >
    <defs>
      <radialGradient id="asOrangeFur" cx="40%" cy="30%" r="75%">
        <stop offset="0%" stopColor="#fb923c" />
        <stop offset="55%" stopColor="#ea580c" />
        <stop offset="100%" stopColor="#9a3412" />
      </radialGradient>
      <radialGradient id="asCream" cx="45%" cy="35%" r="72%">
        <stop offset="0%" stopColor="#fff7ed" />
        <stop offset="70%" stopColor="#fed7aa" />
        <stop offset="100%" stopColor="#fdba74" />
      </radialGradient>
      <linearGradient id="asGoldRim" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stopColor="#fef08a" />
        <stop offset="100%" stopColor="#b45309" />
      </linearGradient>
    </defs>

    <g className="mascot-stride-bob">
      {/* Lush fluffy curling squirrel tail behind left hip */}
      <g className="mascot-tail-sway" style={{ transformOrigin: '132px 264px' }}>
        <path
          d="M132 276 C66 286, 28 214, 34 142 C40 82, 108 66, 134 114 C150 144, 134 218, 136 266 Z"
          fill="url(#asOrangeFur)"
          stroke="#9a3412"
          strokeWidth="2"
        />
        <path
          d="M116 266 C74 268, 52 214, 58 158 C64 118, 96 112, 106 144 C112 164, 92 184, 106 218 Z"
          fill="url(#asCream)"
        />
      </g>

      {/* Left & right rounded orange feet */}
      <g className="mascot-leg-step" style={{ transformOrigin: '164px 282px' }}>
        <ellipse cx="160" cy="308" rx="21" ry="11" fill="url(#asOrangeFur)" stroke="#9a3412" strokeWidth="1.5" />
      </g>
      <g className="mascot-leg-step" style={{ transformOrigin: '220px 282px', animationDelay: '-1.3s' }}>
        <ellipse cx="222" cy="308" rx="21" ry="11" fill="url(#asOrangeFur)" stroke="#9a3412" strokeWidth="1.5" />
      </g>

      {/* Breathing squirrel torso + cream tummy + knit scarf */}
      <g className="mascot-breathe" style={{ transformOrigin: '190px 236px' }}>
        <ellipse cx="190" cy="240" rx="58" ry="64" fill="url(#asOrangeFur)" stroke="#9a3412" strokeWidth="1.8" />
        <ellipse cx="204" cy="252" rx="34" ry="48" fill="url(#asCream)" />

        {/* Striped knit scarf collar + dangling swaying tail */}
        <g className="mascot-scarf-sway" style={{ transformOrigin: '148px 186px' }}>
          <path d="M134 186 L114 236 L142 246 L160 192 Z" fill="#fed7aa" stroke="#9a3412" strokeWidth="1.5" />
          <path d="M126 206 L154 214 L148 228 L120 220 Z" fill="#c2410c" />
        </g>
        <path d="M136 168 C164 188, 218 188, 246 168 C248 184, 242 198, 224 202 C194 208, 160 206, 134 196 C128 186, 130 174, 136 168 Z" fill="#c2410c" stroke="#7c2d12" strokeWidth="1.5" />
        <rect x="160" y="178" width="12" height="24" rx="4" fill="#ffedd5" />
        <rect x="188" y="180" width="12" height="24" rx="4" fill="#ffedd5" />
        <rect x="216" y="176" width="12" height="24" rx="4" fill="#ffedd5" />
      </g>

      {/* Gently fluttering golden autumn maple leaf behind books */}
      <g className="mascot-leaf-flutter" style={{ transformOrigin: '266px 218px' }}>
        <path
          d="M276 234 L274 218 L254 212 L262 198 L250 184 L268 182 L276 162 L284 182 L302 184 L290 198 L298 212 L278 218 Z"
          fill="#f59e0b"
          stroke="#b45309"
          strokeWidth="1.8"
          strokeLinejoin="round"
        />
        <path d="M276 172 L276 226 M276 200 L262 192 M276 200 L290 192" stroke="#b45309" strokeWidth="1.5" strokeLinecap="round" />
      </g>

      {/* Arms cradling colorful hardcover books */}
      <g className="mascot-prop-tilt" style={{ transformOrigin: '166px 228px' }}>
        {/* Colorful 4-book stack */}
        <g transform="translate(184, 198)">
          <rect x="0" y="0" width="84" height="15" rx="4" fill="#881337" stroke="#4c0519" strokeWidth="1.3" />
          <rect x="6" y="3" width="32" height="9" rx="2" fill="#fffbeb" />
          <rect x="2" y="15" width="84" height="15" rx="4" fill="#3f6212" stroke="#1a2e05" strokeWidth="1.3" />
          <rect x="8" y="18" width="32" height="9" rx="2" fill="#fffbeb" />
          <rect x="0" y="30" width="84" height="15" rx="4" fill="#ca8a04" stroke="#713f12" strokeWidth="1.3" />
          <rect x="6" y="33" width="32" height="9" rx="2" fill="#fffbeb" />
          <rect x="2" y="45" width="84" height="15" rx="4" fill="#c2410c" stroke="#7c2d12" strokeWidth="1.3" />
          <rect x="8" y="48" width="32" height="9" rx="2" fill="#fffbeb" />
        </g>
        {/* Squirrel paw hugging the books */}
        <path d="M150 208 C148 228, 166 238, 194 234" stroke="url(#asOrangeFur)" strokeWidth="22" strokeLinecap="round" fill="none" />
        <ellipse cx="196" cy="232" rx="13" ry="10" fill="url(#asOrangeFur)" stroke="#9a3412" strokeWidth="1.4" />
      </g>

      {/* Scholarly Squirrel Head (glasses + blink + ears) */}
      <g className="mascot-head-look" style={{ transformOrigin: '196px 172px' }}>
        {/* Pointed squirrel ears */}
        <path d="M138 78 C128 32, 152 22, 166 64 Z" fill="url(#asOrangeFur)" stroke="#9a3412" strokeWidth="1.8" />
        <path d="M144 72 C139 44, 152 38, 159 64 Z" fill="url(#asCream)" />
        <path d="M244 74 C252 28, 228 20, 214 62 Z" fill="url(#asOrangeFur)" stroke="#9a3412" strokeWidth="1.8" />
        <path d="M238 68 C242 40, 230 36, 222 60 Z" fill="url(#asCream)" />

        {/* Chubby cheeks & dome */}
        <ellipse cx="196" cy="120" rx="76" ry="62" fill="url(#asOrangeFur)" stroke="#9a3412" strokeWidth="1.8" />
        <ellipse cx="164" cy="112" rx="34" ry="38" fill="url(#asCream)" opacity="0.88" />
        <ellipse cx="228" cy="112" rx="34" ry="38" fill="url(#asCream)" opacity="0.88" />
        <ellipse cx="196" cy="148" rx="68" ry="32" fill="url(#asCream)" />

        {/* Glossy blinking kawaii eyes */}
        <g className="mascot-eye-blink" style={{ transformOrigin: '196px 112px' }}>
          <circle cx="172" cy="112" r="12" fill="#29150e" />
          <circle cx="168" cy="108" r="4" fill="#ffffff" />
          <circle cx="220" cy="112" r="12" fill="#29150e" />
          <circle cx="216" cy="108" r="4" fill="#ffffff" />
        </g>

        {/* Golden scholarly round glasses */}
        <circle cx="172" cy="112" r="19" fill="none" stroke="url(#asGoldRim)" strokeWidth="3.5" />
        <circle cx="220" cy="112" r="19" fill="none" stroke="url(#asGoldRim)" strokeWidth="3.5" />
        <path d="M191 110 Q196 104 201 110" stroke="url(#asGoldRim)" strokeWidth="3" fill="none" />

        {/* Nose, smile, rosy cheeks, whiskers */}
        <ellipse cx="196" cy="128" rx="10" ry="6.5" fill="#7c2d12" />
        <path d="M178 142 Q188 152 196 142 Q204 152 214 142" stroke="#7c2d12" strokeWidth="3.2" fill="none" strokeLinecap="round" />
        <path d="M144 136 L112 134 M144 144 L112 148" stroke="#7c2d12" strokeWidth="2.4" strokeLinecap="round" />
        <path d="M248 136 L280 134 M248 144 L280 148" stroke="#7c2d12" strokeWidth="2.4" strokeLinecap="round" />
      </g>
    </g>
  </svg>
);

/**
 * Chim Cánh Cụt Mùa Đông (Winter Academic) — Vector SVG 2.5D phân khớp khép kín:
 * - Hai chân cam bước lạch bạch chậm rãi, hai cánh chim vỗ nhẹ nâng bông tuyết pha lê
 * - Đầu đội mũ len quả bông lắc nhẹ, chớp mắt tự nhiên, khăn quàng cổ ấm áp
 */
export const WinterPenguinMascotSVG: React.FC = () => (
  <svg
    viewBox="0 0 280 350"
    className="h-24 w-auto overflow-visible drop-shadow-[0_6px_12px_rgba(15,23,42,0.14)]"
    aria-hidden="true"
  >
    <defs>
      <radialGradient id="wpNavy" cx="38%" cy="30%" r="74%">
        <stop offset="0%" stopColor="#475569" />
        <stop offset="55%" stopColor="#334155" />
        <stop offset="100%" stopColor="#1e293b" />
      </radialGradient>
      <radialGradient id="wpCream" cx="46%" cy="34%" r="72%">
        <stop offset="0%" stopColor="#ffffff" />
        <stop offset="72%" stopColor="#f5efe6" />
        <stop offset="100%" stopColor="#e2d9cb" />
      </radialGradient>
      <radialGradient id="wpBeanie" cx="42%" cy="28%" r="76%">
        <stop offset="0%" stopColor="#e0f2fe" />
        <stop offset="55%" stopColor="#93c5fd" />
        <stop offset="100%" stopColor="#60a5fa" />
      </radialGradient>
      <linearGradient id="wpScarf" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stopColor="#bae6fd" />
        <stop offset="100%" stopColor="#7dd3fc" />
      </linearGradient>
      <linearGradient id="wpIce" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stopColor="#e0f2fe" />
        <stop offset="55%" stopColor="#60a5fa" />
        <stop offset="100%" stopColor="#2563eb" />
      </linearGradient>
    </defs>

    <g className="mascot-stride-bob">
      {/* Left & Right rounded orange penguin feet */}
      <g className="mascot-leg-step" style={{ transformOrigin: '104px 294px' }}>
        <ellipse cx="100" cy="316" rx="22" ry="11" fill="#f59e0b" stroke="#b45309" strokeWidth="1.5" />
      </g>
      <g className="mascot-leg-step" style={{ transformOrigin: '176px 294px', animationDelay: '-1.3s' }}>
        <ellipse cx="180" cy="316" rx="22" ry="11" fill="#f59e0b" stroke="#b45309" strokeWidth="1.5" />
      </g>

      {/* Breathing penguin tummy & knit winter scarf */}
      <g className="mascot-breathe" style={{ transformOrigin: '140px 248px' }}>
        <ellipse cx="140" cy="248" rx="74" ry="64" fill="url(#wpNavy)" />
        <ellipse cx="136" cy="256" rx="54" ry="52" fill="url(#wpCream)" />

        {/* Soft ice-blue knit scarf wrap + swaying end */}
        <g className="mascot-scarf-sway" style={{ transformOrigin: '188px 206px' }}>
          <rect x="174" y="198" width="24" height="44" rx="10" fill="url(#wpScarf)" stroke="#38bdf8" strokeWidth="1.5" />
        </g>
        <path
          d="M74 188 C108 206, 172 206, 206 188 C210 202, 206 216, 188 220 C156 226, 124 226, 92 220 C74 216, 70 202, 74 188 Z"
          fill="url(#wpScarf)"
          stroke="#38bdf8"
          strokeWidth="1.5"
        />
      </g>

      {/* Penguin Head + Beanie + Pom-pom + Natural Blink */}
      <g className="mascot-head-look" style={{ transformOrigin: '140px 186px' }}>
        <ellipse cx="140" cy="142" rx="68" ry="56" fill="url(#wpNavy)" />
        <ellipse cx="116" cy="150" rx="34" ry="40" fill="url(#wpCream)" />
        <ellipse cx="164" cy="150" rx="34" ry="40" fill="url(#wpCream)" />
        <ellipse cx="140" cy="176" rx="52" ry="20" fill="url(#wpCream)" />

        {/* Sparkling blinking eyes */}
        <g className="mascot-eye-blink" style={{ transformOrigin: '140px 146px' }}>
          <circle cx="114" cy="146" r="10.5" fill="#0f172a" />
          <circle cx="110.5" cy="142.5" r="3.6" fill="#ffffff" />
          <circle cx="166" cy="146" r="10.5" fill="#0f172a" />
          <circle cx="162.5" cy="142.5" r="3.6" fill="#ffffff" />
        </g>

        {/* Rosy cheeks & cute orange beak */}
        <ellipse cx="96" cy="162" rx="11" ry="6.5" fill="#fda4af" opacity="0.68" />
        <ellipse cx="184" cy="162" rx="11" ry="6.5" fill="#fda4af" opacity="0.68" />
        <path d="M126 158 C134 148, 146 148, 154 158 C148 172, 132 172, 126 158 Z" fill="#f59e0b" stroke="#b45309" strokeWidth="1.4" />

        {/* Cozy knitted pastel blue beanie & bouncy fluffy white pom-pom */}
        <g className="mascot-leaf-flutter" style={{ transformOrigin: '176px 56px' }}>
          <circle cx="176" cy="44" r="24" fill="#ffffff" stroke="#cbd5e1" strokeWidth="1.5" />
        </g>
        <path
          d="M74 114 C72 64, 114 48, 148 52 C188 56, 214 84, 208 122 C172 104, 108 100, 74 114 Z"
          fill="url(#wpBeanie)"
          stroke="#60a5fa"
          strokeWidth="1.6"
        />
        <path
          d="M66 116 C98 94, 184 98, 214 128 C216 142, 206 150, 194 146 C164 122, 112 118, 82 140 C68 142, 62 128, 66 116 Z"
          fill="#bae6fd"
          stroke="#60a5fa"
          strokeWidth="1.6"
        />
      </g>

      {/* Left & Right closed flippers smoothly attached behind/over shoulder curves */}
      <g className="mascot-wing-left" style={{ transformOrigin: '78px 220px' }}>
        <ellipse cx="68" cy="244" rx="18" ry="30" transform="rotate(28 68 244)" fill="url(#wpNavy)" />
      </g>
      <g className="mascot-wing-right" style={{ transformOrigin: '202px 220px' }}>
        <ellipse cx="206" cy="244" rx="18" ry="30" transform="rotate(-28 206 244)" fill="url(#wpNavy)" />
      </g>

      {/* Sparkling faceted crystal snowflake hovering & gently tilting in front */}
      <g transform="translate(136, 248)">
        <g className="mascot-prop-tilt" style={{ transformOrigin: '0px 0px' }}>
          {[0, 60, 120].map((deg) => (
            <g key={deg} transform={`rotate(${deg})`}>
              <line x1="0" y1="-34" x2="0" y2="34" stroke="url(#wpIce)" strokeWidth="6" strokeLinecap="round" />
              <path d="M-9 -20 L0 -28 L9 -20 M-9 20 L0 28 L9 20" stroke="#7dd3fc" strokeWidth="4" fill="none" strokeLinecap="round" />
            </g>
          ))}
          <circle cx="0" cy="0" r="7" fill="#ffffff" stroke="#38bdf8" strokeWidth="2.5" />
        </g>
      </g>
    </g>
  </svg>
);
