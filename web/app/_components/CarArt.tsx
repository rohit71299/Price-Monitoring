/** Original SVG artwork: the hero SUV on a moving road, and a placeholder for listings without a photo. */

function Wheel({ cx, cy }: { cx: number; cy: number }) {
  return (
    <g>
      <circle cx={cx} cy={cy} r={31} fill="#0b0f19" />
      <circle cx={cx} cy={cy} r={24} fill="#1b2232" />
      <g className="wheel">
        <circle cx={cx} cy={cy} r={19} fill="url(#rim)" />
        {[0, 72, 144, 216, 288].map((a) => (
          <rect
            key={a}
            x={cx - 2.5}
            y={cy - 17}
            width={5}
            height={13}
            rx={2}
            fill="#5b6577"
            transform={`rotate(${a} ${cx} ${cy})`}
          />
        ))}
        <circle cx={cx} cy={cy} r={5} fill="#8b95a8" />
      </g>
    </g>
  );
}

export function HeroCar({ className = "" }: { className?: string }) {
  return (
    <svg viewBox="0 0 560 250" className={className} role="img" aria-label="Illustration of an SUV driving">
      <defs>
        <linearGradient id="body" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#ff4d6d" />
          <stop offset="0.55" stopColor="#e11d48" />
          <stop offset="1" stopColor="#9f1239" />
        </linearGradient>
        <linearGradient id="glass" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#9cc3ff" stopOpacity="0.95" />
          <stop offset="0.5" stopColor="#355a9c" />
          <stop offset="1" stopColor="#1a2b4d" />
        </linearGradient>
        <radialGradient id="rim" cx="0.4" cy="0.35" r="0.7">
          <stop offset="0" stopColor="#f2f5fa" />
          <stop offset="1" stopColor="#9aa5b8" />
        </radialGradient>
        <radialGradient id="beam" cx="0" cy="0.5" r="1">
          <stop offset="0" stopColor="#fff3c4" stopOpacity="0.55" />
          <stop offset="1" stopColor="#fff3c4" stopOpacity="0" />
        </radialGradient>
      </defs>

      {/* road */}
      <rect x="0" y="212" width="560" height="38" fill="#0d1730" opacity="0.9" />
      <g className="road-dashes">
        {Array.from({ length: 9 }, (_, i) => (
          <rect key={i} x={i * 80} y="229" width="44" height="4" rx="2" fill="#f8c94a" opacity="0.8" />
        ))}
      </g>
      <ellipse cx="270" cy="212" rx="225" ry="9" fill="#000" opacity="0.45" />

      {/* headlight beam */}
      <path d="M492 134 L560 108 L560 176 Z" fill="url(#beam)" />

      <g className="car-body">
        {/* body */}
        <path
          d="M46 168 Q44 138 74 128 L150 114 Q182 70 238 64 L360 64 Q398 66 424 104 L470 116 Q500 124 502 150 L503 170 Q503 186 486 188 L64 188 Q46 188 46 168 Z"
          fill="url(#body)"
        />
        {/* roof rails */}
        <rect x="222" y="56" width="134" height="5" rx="2.5" fill="#2b3245" />
        {/* windows */}
        <path d="M168 114 Q194 80 238 76 L304 76 L304 114 Z" fill="url(#glass)" />
        <path d="M316 76 L356 76 Q384 78 404 114 L316 114 Z" fill="url(#glass)" />
        <path d="M188 104 Q205 86 236 82 L250 82 L214 108 Z" fill="#fff" opacity="0.25" />
        {/* pillars and door lines */}
        <rect x="304" y="74" width="12" height="42" fill="#7f1d38" />
        <path d="M310 118 L310 182" stroke="#7f1d38" strokeWidth="2" />
        <path d="M200 120 L200 180" stroke="#7f1d38" strokeWidth="2" opacity="0.6" />
        {/* shoulder highlight */}
        <path d="M80 132 Q260 116 492 130" stroke="#fff" strokeOpacity="0.35" strokeWidth="3" fill="none" />
        {/* handles */}
        <rect x="236" y="128" width="20" height="4" rx="2" fill="#7f1d38" />
        <rect x="336" y="128" width="20" height="4" rx="2" fill="#7f1d38" />
        {/* lights */}
        <path d="M474 124 L500 134 L499 146 L470 140 Z" fill="#fff6d6" />
        <rect x="46" y="138" width="10" height="20" rx="3" fill="#ffb020" />
        {/* bumpers / cladding */}
        <path d="M46 172 L120 172 L120 188 L64 188 Q46 188 46 172 Z" fill="#1f2434" />
        <path d="M430 172 L503 172 L503 174 Q503 188 486 188 L430 188 Z" fill="#1f2434" />
        <rect x="120" y="180" width="310" height="8" fill="#1f2434" />
        {/* wheel arches */}
        <path d="M86 188 A50 50 0 0 1 186 188 Z" fill="#1a1f2e" />
        <path d="M368 188 A50 50 0 0 1 468 188 Z" fill="#1a1f2e" />
      </g>

      <Wheel cx={136} cy={186} />
      <Wheel cx={418} cy={186} />
    </svg>
  );
}

/** Shown when a listing has no photo or it fails to load. */
export function CarPlaceholder({ className = "" }: { className?: string }) {
  return (
    <svg viewBox="0 0 160 100" className={className} aria-hidden>
      <rect width="160" height="100" fill="var(--surface-2)" />
      <g fill="none" stroke="var(--text-secondary)" strokeWidth="3" strokeLinejoin="round" opacity="0.45">
        <path d="M22 66 Q22 56 32 54 L52 50 Q62 36 80 35 L108 35 Q118 36 126 48 L138 51 Q146 54 146 62 L146 68 L22 68 Z" />
        <circle cx="50" cy="68" r="9" fill="var(--surface-2)" />
        <circle cx="120" cy="68" r="9" fill="var(--surface-2)" />
      </g>
    </svg>
  );
}
