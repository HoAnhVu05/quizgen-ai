import React from 'react';

/**
 * Bé Lân Múa Tết (Xuân Đinh Mùi) — Vector SVG 2.5D phân khớp khép kín 100%, không rách viền:
 * - Đầu gật gù nghiêng chậm rãi + chớp mắt tự nhiên + tua hoa mai rung nhẹ
 * - Hai tay vẫy & nhún múa lệch nhịp, hai chân bước chậm rãi, đuôi phất sau lưng, thân thở nhẹ
 */
export const SpringLionMascotSVG: React.FC = () => (
  <svg
    viewBox="0 0 320 340"
    className="h-24 w-auto overflow-visible drop-shadow-[0_6px_12px_rgba(15,23,42,0.14)]"
    aria-hidden="true"
  >
    <defs>
      <radialGradient id="slRedRobe" cx="40%" cy="30%" r="75%">
        <stop offset="0%" stopColor="#ef4444" />
        <stop offset="55%" stopColor="#dc2626" />
        <stop offset="100%" stopColor="#991b1b" />
      </radialGradient>
      <radialGradient id="slCreamFur" cx="42%" cy="30%" r="72%">
        <stop offset="0%" stopColor="#fffdf7" />
        <stop offset="68%" stopColor="#fef3c7" />
        <stop offset="100%" stopColor="#e7d3a6" />
      </radialGradient>
      <radialGradient id="slPeachPaw" cx="38%" cy="32%" r="72%">
        <stop offset="0%" stopColor="#fde6cf" />
        <stop offset="70%" stopColor="#f5c095" />
        <stop offset="100%" stopColor="#d99364" />
      </radialGradient>
      <linearGradient id="slGold" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stopColor="#fef08a" />
        <stop offset="50%" stopColor="#f59e0b" />
        <stop offset="100%" stopColor="#b45309" />
      </linearGradient>
      <radialGradient id="slTongue" cx="50%" cy="30%" r="70%">
        <stop offset="0%" stopColor="#fda4af" />
        <stop offset="100%" stopColor="#e11d48" />
      </radialGradient>
    </defs>

    <g className="mascot-stride-bob">
      {/* Swaying peacock-flame lion tail anchored behind waist */}
      <g className="mascot-tail-sway" style={{ transformOrigin: '205px 248px' }}>
        <path
          d="M200 246 C228 248, 250 232, 260 212"
          stroke="#991b1b"
          strokeWidth="10"
          strokeLinecap="round"
          fill="none"
        />
        <path
          d="M254 218 C248 190, 272 174, 286 190 C294 204, 280 234, 254 226 Z"
          fill="url(#slGold)"
          stroke="#b45309"
          strokeWidth="1.8"
        />
        <path d="M258 216 C257 200, 270 190, 277 200 C282 210, 272 224, 258 216 Z" fill="#dc2626" />
        <ellipse cx="268" cy="206" rx="5" ry="7" fill="#0d9488" />
      </g>

      {/* Left & Right rounded stepping feet/trousers hidden cleanly under jacket hem */}
      <g className="mascot-leg-step" style={{ transformOrigin: '132px 266px' }}>
        <rect x="116" y="256" width="32" height="44" rx="15" fill="url(#slRedRobe)" />
        <ellipse cx="132" cy="296" rx="18" ry="8" fill="#fbbf24" />
        <ellipse cx="130" cy="308" rx="19" ry="13" fill="url(#slPeachPaw)" stroke="#c27a4e" strokeWidth="1.5" />
      </g>
      <g className="mascot-leg-step" style={{ transformOrigin: '186px 266px', animationDelay: '-1.3s' }}>
        <rect x="170" y="256" width="32" height="44" rx="15" fill="url(#slRedRobe)" />
        <ellipse cx="186" cy="296" rx="18" ry="8" fill="#fbbf24" />
        <ellipse cx="188" cy="308" rx="19" ry="13" fill="url(#slPeachPaw)" stroke="#c27a4e" strokeWidth="1.5" />
      </g>

      {/* Left waving arm (closed rounded sleeve + golden fur cuff + paw pads) */}
      <g className="mascot-arm-wave" style={{ transformOrigin: '112px 218px' }}>
        <path
          d="M116 218 C92 214, 70 198, 56 178"
          stroke="url(#slRedRobe)"
          strokeWidth="26"
          strokeLinecap="round"
          fill="none"
        />
        <ellipse cx="64" cy="186" rx="16" ry="11" transform="rotate(-35 64 186)" fill="#fcd34d" stroke="#d97706" strokeWidth="1.4" />
        <circle cx="48" cy="166" r="19" fill="url(#slPeachPaw)" stroke="#c27a4e" strokeWidth="1.5" />
        <ellipse cx="48" cy="169" rx="7" ry="5" fill="#fb7185" opacity="0.85" />
        <circle cx="40" cy="158" r="3" fill="#fb7185" opacity="0.85" />
        <circle cx="48" cy="155" r="3" fill="#fb7185" opacity="0.85" />
        <circle cx="56" cy="158" r="3" fill="#fb7185" opacity="0.85" />
      </g>

      {/* Plump breathing crimson & gold lion tunic torso */}
      <g className="mascot-breathe" style={{ transformOrigin: '160px 232px' }}>
        {/* Shoulder cape accent */}
        <path d="M98 206 C84 226, 90 256, 118 258 Z" fill="url(#slRedRobe)" stroke="#fef3c7" strokeWidth="3" />
        <path d="M222 206 C236 226, 230 256, 202 258 Z" fill="url(#slRedRobe)" stroke="#fef3c7" strokeWidth="3" />

        <path
          d="M110 202 C106 232, 108 266, 124 274 C146 280, 174 280, 196 274 C212 266, 214 232, 210 202 Z"
          fill="url(#slRedRobe)"
          stroke="#f59e0b"
          strokeWidth="2.5"
        />
        {/* Golden collar & frog buttons */}
        <path d="M126 196 C140 222, 180 222, 194 196 C182 214, 138 214, 126 196 Z" fill="url(#slGold)" />
        <line x1="160" y1="216" x2="160" y2="274" stroke="#f59e0b" strokeWidth="2.5" />
        <rect x="148" y="226" width="24" height="4" rx="2" fill="#fde047" />
        <rect x="148" y="240" width="24" height="4" rx="2" fill="#fde047" />
        <rect x="148" y="254" width="24" height="4" rx="2" fill="#fde047" />
      </g>

      {/* Right swinging front paw */}
      <g className="mascot-arm-front" style={{ transformOrigin: '196px 218px' }}>
        <path
          d="M202 216 C204 232, 194 244, 180 246"
          stroke="url(#slRedRobe)"
          strokeWidth="24"
          strokeLinecap="round"
          fill="none"
        />
        <ellipse cx="186" cy="242" rx="14" ry="10" transform="rotate(20 186 242)" fill="#fcd34d" stroke="#d97706" strokeWidth="1.4" />
        <circle cx="174" cy="252" r="17" fill="url(#slPeachPaw)" stroke="#c27a4e" strokeWidth="1.5" />
        <ellipse cx="174" cy="255" rx="6" ry="4.5" fill="#fb7185" opacity="0.85" />
        <circle cx="167" cy="246" r="2.6" fill="#fb7185" opacity="0.85" />
        <circle cx="174" cy="244" r="2.6" fill="#fb7185" opacity="0.85" />
        <circle cx="181" cy="246" r="2.6" fill="#fb7185" opacity="0.85" />
      </g>

      {/* Expressive Dancing Lion Head (closed rounded silhouette) */}
      <g className="mascot-head-look" style={{ transformOrigin: '160px 186px' }}>
        {/* Golden mane side tufts */}
        <path d="M72 114 C56 122, 58 144, 74 148 C62 158, 66 176, 86 176 Z" fill="url(#slGold)" />
        <path d="M248 114 C264 122, 262 144, 246 148 C258 158, 254 176, 234 176 Z" fill="url(#slGold)" />

        {/* Fluffy round lion ears */}
        <circle cx="96" cy="70" r="28" fill="url(#slCreamFur)" stroke="#d6bc8b" strokeWidth="1.8" />
        <circle cx="96" cy="72" r="16" fill="#fb7185" opacity="0.65" />
        <circle cx="224" cy="70" r="28" fill="url(#slCreamFur)" stroke="#d6bc8b" strokeWidth="1.8" />
        <circle cx="224" cy="72" r="16" fill="#fb7185" opacity="0.65" />

        {/* Festive golden striped horn */}
        <path d="M146 56 C148 22, 172 22, 174 56 Z" fill="url(#slRedRobe)" stroke="#fde047" strokeWidth="2" />
        <ellipse cx="160" cy="40" rx="11" ry="3.5" fill="#fde047" />
        <ellipse cx="160" cy="28" rx="7" ry="6" fill="url(#slGold)" />
        <ellipse cx="160" cy="57" rx="18" ry="6" fill="url(#slCreamFur)" />

        {/* Crimson lion mask dome */}
        <ellipse cx="160" cy="126" rx="84" ry="70" fill="url(#slRedRobe)" stroke="#b45309" strokeWidth="2" />

        {/* Forehead pearl mirror */}
        <circle cx="160" cy="84" r="15" fill="#fde047" stroke="#b45309" strokeWidth="1.8" />
        <circle cx="160" cy="84" r="9.5" fill="#fffbeb" />
        <circle cx="157" cy="81" r="3" fill="#ffffff" />

        {/* Wide joyful open mouth & happy pink tongue */}
        <ellipse cx="160" cy="162" rx="52" ry="30" fill="#5c0b12" stroke="#fffbeb" strokeWidth="4" />
        <path d="M126 168 Q160 150 194 168 Q186 188 160 188 Q134 188 126 168 Z" fill="url(#slTongue)" />
        <path d="M124 148 Q160 138 196 148" stroke="#ffffff" strokeWidth="5" strokeLinecap="round" fill="none" />

        {/* Fluffy white fur brows */}
        <path
          d="M78 120 C76 90, 118 80, 138 104 C122 108, 102 122, 78 120 Z"
          fill="url(#slCreamFur)"
          stroke="#e7d3a6"
          strokeWidth="1.5"
        />
        <path
          d="M242 120 C244 90, 202 80, 182 104 C198 108, 218 122, 242 120 Z"
          fill="url(#slCreamFur)"
          stroke="#e7d3a6"
          strokeWidth="1.5"
        />

        {/* Big glossy eyes with natural blink */}
        <g className="mascot-eye-blink" style={{ transformOrigin: '160px 124px' }}>
          <circle cx="116" cy="124" r="22" fill="#fffbeb" stroke="#78350f" strokeWidth="2" />
          <circle cx="118" cy="124" r="15" fill="#29150e" />
          <circle cx="113" cy="118" r="5" fill="#ffffff" />
          <circle cx="123" cy="130" r="2.4" fill="#ffffff" />

          <circle cx="204" cy="124" r="22" fill="#fffbeb" stroke="#78350f" strokeWidth="2" />
          <circle cx="202" cy="124" r="15" fill="#29150e" />
          <circle cx="197" cy="118" r="5" fill="#ffffff" />
          <circle cx="207" cy="130" r="2.4" fill="#ffffff" />
        </g>

        {/* Gold embroidered nose bridge */}
        <rect x="144" y="108" width="32" height="24" rx="12" fill="url(#slGold)" stroke="#991b1b" strokeWidth="2" />
        <circle cx="140" cy="122" r="8" fill="#dc2626" stroke="#fde047" strokeWidth="2" />
        <circle cx="180" cy="122" r="8" fill="#dc2626" stroke="#fde047" strokeWidth="2" />

        {/* Fluffy white fur beard & cheeks hugging mouth cleanly */}
        <ellipse cx="160" cy="192" rx="48" ry="15" fill="url(#slCreamFur)" />
        <ellipse cx="94" cy="148" rx="26" ry="16" fill="url(#slCreamFur)" />
        <ellipse cx="226" cy="148" rx="26" ry="16" fill="url(#slCreamFur)" />

        {/* Apricot blossom hairpin & gentle swaying red silk tassel */}
        <g transform="translate(234, 118)">
          <g className="mascot-leaf-flutter" style={{ transformOrigin: '0px 6px' }}>
            <path d="M-4 6 L8 36 L-2 32 L-10 38 Z" fill="#dc2626" stroke="#fde047" strokeWidth="1.2" />
          </g>
          <circle cx="0" cy="-10" r="7.5" fill="#fde047" stroke="#d97706" strokeWidth="1" />
          <circle cx="10" cy="-3" r="7.5" fill="#fde047" stroke="#d97706" strokeWidth="1" />
          <circle cx="6" cy="9" r="7.5" fill="#fde047" stroke="#d97706" strokeWidth="1" />
          <circle cx="-6" cy="9" r="7.5" fill="#fde047" stroke="#d97706" strokeWidth="1" />
          <circle cx="-10" cy="-3" r="7.5" fill="#fde047" stroke="#d97706" strokeWidth="1" />
          <circle cx="0" cy="0" r="5" fill="#f59e0b" />
        </g>
      </g>
    </g>
  </svg>
);

/**
 * Chú Vịt Mùa Hạ (Tropical Summer) — Vector SVG 2.5D phân khớp khép kín:
 * - Hai chân cam bước chậm, vẫy cánh trái chào, tay phải ôm ván lướt sóng đung đưa
 * - Đầu lắc lư vui vẻ, kính râm bóng bẩy, hoa dâm bụt khẽ rung, miệng cười rạng rỡ
 */
export const SummerDuckMascotSVG: React.FC = () => (
  <svg
    viewBox="0 0 320 340"
    className="h-24 w-auto overflow-visible drop-shadow-[0_6px_12px_rgba(15,23,42,0.14)]"
    aria-hidden="true"
  >
    <defs>
      <radialGradient id="sdYellow" cx="38%" cy="30%" r="74%">
        <stop offset="0%" stopColor="#fef08a" />
        <stop offset="55%" stopColor="#facc15" />
        <stop offset="100%" stopColor="#eab308" />
      </radialGradient>
      <linearGradient id="sdBeak" x1="0%" y1="0%" x2="0%" y2="100%">
        <stop offset="0%" stopColor="#fbbf24" />
        <stop offset="100%" stopColor="#ea580c" />
      </linearGradient>
      <linearGradient id="sdTeal" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stopColor="#22d3ee" />
        <stop offset="60%" stopColor="#06b6d4" />
        <stop offset="100%" stopColor="#0e7490" />
      </linearGradient>
      <linearGradient id="sdLens" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stopColor="#164e63" />
        <stop offset="100%" stopColor="#083344" />
      </linearGradient>
      <radialGradient id="sdHibiscus" cx="40%" cy="35%" r="70%">
        <stop offset="0%" stopColor="#fda4af" />
        <stop offset="100%" stopColor="#f43f5e" />
      </radialGradient>
    </defs>

    <g className="mascot-stride-bob">
      {/* Left & right rounded orange duck feet stepping cleanly under belly */}
      <g className="mascot-leg-step" style={{ transformOrigin: '116px 282px' }}>
        <ellipse cx="114" cy="306" rx="22" ry="11" fill="url(#sdBeak)" />
      </g>
      <g className="mascot-leg-step" style={{ transformOrigin: '176px 282px', animationDelay: '-1.3s' }}>
        <ellipse cx="178" cy="306" rx="22" ry="11" fill="url(#sdBeak)" />
      </g>

      {/* Left waving rounded wing arm anchored under body edge */}
      <g className="mascot-arm-wave" style={{ transformOrigin: '94px 212px' }}>
        <ellipse cx="78" cy="240" rx="18" ry="38" transform="rotate(24 78 240)" fill="url(#sdYellow)" stroke="#ca8a04" strokeWidth="1.5" />
      </g>

      {/* Plump breathing sunny yellow belly */}
      <g className="mascot-breathe" style={{ transformOrigin: '146px 244px' }}>
        <ellipse cx="146" cy="244" rx="68" ry="60" fill="url(#sdYellow)" stroke="#ca8a04" strokeWidth="1.5" />
        <ellipse cx="136" cy="232" rx="34" ry="26" fill="#fef9c3" opacity="0.45" />
      </g>

      {/* Happy Duck Head with sunglasses & hibiscus */}
      <g className="mascot-head-look" style={{ transformOrigin: '146px 186px' }}>
        {/* Cute top feathers */}
        <ellipse cx="142" cy="40" rx="8" ry="18" transform="rotate(-14 142 40)" fill="url(#sdYellow)" />
        <ellipse cx="154" cy="42" rx="7" ry="15" transform="rotate(14 154 42)" fill="url(#sdYellow)" />

        {/* Round head */}
        <ellipse cx="146" cy="128" rx="84" ry="74" fill="url(#sdYellow)" stroke="#ca8a04" strokeWidth="1.5" />

        {/* Smiling happy curved eyes + natural wink-pulse */}
        <g className="mascot-eye-blink" style={{ transformOrigin: '146px 124px' }}>
          <path d="M98 128 Q112 112 126 128" stroke="#713f12" strokeWidth="5.5" strokeLinecap="round" fill="none" />
          <path d="M166 128 Q180 112 194 128" stroke="#713f12" strokeWidth="5.5" strokeLinecap="round" fill="none" />
        </g>

        {/* Rosy coral cheeks */}
        <ellipse cx="90" cy="148" rx="18" ry="14" fill="#fb7185" opacity="0.58" />
        <ellipse cx="202" cy="148" rx="18" ry="14" fill="#fb7185" opacity="0.58" />

        {/* Cheerful orange duck beak */}
        <path d="M114 146 C126 132, 166 132, 178 146 C172 172, 120 172, 114 146 Z" fill="#dc2626" opacity="0.7" />
        <path d="M108 144 C122 128, 170 128, 184 144 C172 154, 120 154, 108 144 Z" fill="url(#sdBeak)" stroke="#c2410c" strokeWidth="1.5" />
        <path d="M116 154 C130 172, 162 172, 176 154 C162 162, 130 162, 116 154 Z" fill="url(#sdBeak)" />

        {/* Cool turquoise sunglasses perched on forehead */}
        <g transform="translate(146, 86)">
          <path d="M-76 14 L-62 0 M76 14 L62 0" stroke="#0891b2" strokeWidth="7" strokeLinecap="round" />
          <rect x="-66" y="-14" width="132" height="10" rx="5" fill="url(#sdTeal)" />
          <rect x="-62" y="-12" width="54" height="38" rx="14" fill="url(#sdLens)" stroke="url(#sdTeal)" strokeWidth="5.5" />
          <rect x="8" y="-12" width="54" height="38" rx="14" fill="url(#sdLens)" stroke="url(#sdTeal)" strokeWidth="5.5" />
          {/* Glossy reflection */}
          <path d="M-50 -4 L-32 18" stroke="#ffffff" strokeWidth="4" strokeLinecap="round" opacity="0.35" />
          <path d="M20 -4 L38 18" stroke="#ffffff" strokeWidth="4" strokeLinecap="round" opacity="0.35" />
        </g>

        {/* Swaying coral hibiscus blossom */}
        <g transform="translate(210, 66)">
          <g className="mascot-leaf-flutter" style={{ transformOrigin: '0px 8px' }}>
            <circle cx="-10" cy="-6" r="10" fill="url(#sdHibiscus)" />
            <circle cx="8" cy="-10" r="10" fill="url(#sdHibiscus)" />
            <circle cx="14" cy="6" r="10" fill="url(#sdHibiscus)" />
            <circle cx="0" cy="14" r="10" fill="url(#sdHibiscus)" />
            <circle cx="-12" cy="8" r="10" fill="url(#sdHibiscus)" />
            <circle cx="2" cy="2" r="5" fill="#fef08a" />
          </g>
        </g>
      </g>

      {/* Right wing hugging gently tilted surfboard */}
      <g className="mascot-prop-tilt" style={{ transformOrigin: '210px 218px' }}>
        <ellipse cx="204" cy="236" rx="16" ry="30" transform="rotate(-18 204 236)" fill="url(#sdYellow)" stroke="#ca8a04" strokeWidth="1.5" />
        <g transform="translate(242, 224) rotate(12)">
          <path
            d="M0,-96 C26,-60 32,20 20,76 C12,96 -12,96 -20,76 C-32,20 -26,-60 0,-96 Z"
            fill="url(#sdTeal)"
            stroke="#0e7490"
            strokeWidth="2"
          />
          <line x1="0" y1="-92" x2="0" y2="88" stroke="#ffffff" strokeWidth="6" strokeLinecap="round" opacity="0.92" />
        </g>
      </g>
    </g>
  </svg>
);
