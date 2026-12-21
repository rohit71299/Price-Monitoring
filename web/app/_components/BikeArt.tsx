/** Original SVG artwork: the hero motorcycle on a moving road, and a placeholder for listings without a photo. */

function BikeWheel({ cx, cy }: { cx: number; cy: number }) {
  return (
    <g>
      <circle cx={cx} cy={cy} r={46} fill="#0b0f19" />
      <circle cx={cx} cy={cy} r={37} fill="#1b2232" />
      <g className="wheel">
        <circle cx={cx} cy={cy} r={33} fill="none" stroke="url(#bike-rim)" strokeWidth={4} />
        {[0, 60, 120, 180, 240, 300].map((a) => (
          <rect
            key={a}
            x={cx - 2}
            y={cy - 32}
            width={4}
            height={26}
            rx={2}
            fill="#8b95a8"
            transform={`rotate(${a} ${cx} ${cy})`}
          />
        ))}
        <circle cx={cx} cy={cy} r={12} fill="#5b6577" />
        <circle cx={cx} cy={cy} r={5} fill="#c4ccd9" />
      </g>
    </g>
  );
}

export function HeroBike({ className = "" }: { className?: string }) {
  return (
    <svg viewBox="0 0 560 250" className={className} role="img" aria-label="Illustration of a motorcycle riding">
      <defs>
        <linearGradient id="tank" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#ff4d6d" />
          <stop offset="0.55" stopColor="#e11d48" />
          <stop offset="1" stopColor="#9f1239" />
        </linearGradient>
        <linearGradient id="chrome" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#f2f5fa" />
          <stop offset="1" stopColor="#8b95a8" />
        </linearGradient>
        <radialGradient id="bike-rim" cx="0.4" cy="0.35" r="0.7">
          <stop offset="0" stopColor="#f2f5fa" />
          <stop offset="1" stopColor="#9aa5b8" />
        </radialGradient>
        <radialGradient id="bike-beam" cx="0" cy="0.5" r="1">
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
      <ellipse cx="290" cy="214" rx="200" ry="8" fill="#000" opacity="0.45" />

      {/* headlight beam */}
      <path d="M418 98 L560 62 L560 150 Z" fill="url(#bike-beam)" />

      <g className="car-body">
        {/* swingarm and chain guard */}
        <path d="M150 168 L262 150" stroke="#2b3245" strokeWidth="12" strokeLinecap="round" />
        {/* exhaust */}
        <path d="M300 178 Q250 186 180 166" stroke="url(#chrome)" strokeWidth="9" fill="none" strokeLinecap="round" />
        <path d="M176 156 L118 146 Q106 152 112 164 L176 172 Z" fill="url(#chrome)" />
        {/* rear shock */}
        <path d="M196 112 L170 158" stroke="#f8c94a" strokeWidth="7" strokeLinecap="round" />
        {/* frame */}
        <path d="M372 92 L300 150 L232 118 Z" fill="none" stroke="#2b3245" strokeWidth="9" strokeLinejoin="round" />
        {/* engine */}
        <rect x="246" y="128" width="78" height="52" rx="12" fill="#3a4357" />
        <rect x="256" y="120" width="48" height="16" rx="5" fill="#5b6577" />
        {[136, 146, 156, 166].map((y) => (
          <rect key={y} x="252" y={y} width="66" height="3" rx="1.5" fill="#1f2434" opacity="0.7" />
        ))}
        <circle cx="308" cy="166" r="10" fill="url(#chrome)" />
        {/* rear fender and tail */}
        <path d="M108 120 Q140 100 200 104 L206 118 Q150 116 112 132 Z" fill="url(#tank)" />
        <rect x="102" y="118" width="12" height="8" rx="3" fill="#ffb020" />
        {/* seat */}
        <path d="M176 104 Q220 90 268 96 L268 108 Q220 106 180 114 Z" fill="#141a28" />
        {/* tank */}
        <path d="M258 98 Q280 70 336 72 Q366 74 372 96 L364 116 Q318 124 262 112 Z" fill="url(#tank)" />
        <path d="M284 84 Q318 74 352 82" stroke="#fff" strokeOpacity="0.4" strokeWidth="3" fill="none" strokeLinecap="round" />
        {/* forks */}
        <path d="M384 82 L424 170" stroke="url(#chrome)" strokeWidth="9" strokeLinecap="round" />
        <path d="M374 86 L412 168" stroke="#8b95a8" strokeWidth="5" strokeLinecap="round" opacity="0.7" />
        {/* front mudguard */}
        <path d="M384 132 Q424 112 466 136" stroke="url(#tank)" strokeWidth="8" fill="none" strokeLinecap="round" />
        {/* handlebar and mirror */}
        <path d="M352 62 Q370 58 392 70" stroke="#141a28" strokeWidth="6" fill="none" strokeLinecap="round" />
        <path d="M362 60 L354 40" stroke="#141a28" strokeWidth="3" strokeLinecap="round" />
        <ellipse cx="352" cy="36" rx="9" ry="6" fill="#5b6577" />
        {/* headlight */}
        <circle cx="404" cy="96" r="17" fill="#1f2434" />
        <circle cx="406" cy="96" r="12" fill="#fff6d6" />
      </g>

      <BikeWheel cx={150} cy={168} />
      <BikeWheel cx={428} cy={168} />
    </svg>
  );
}

/** Shown when a bike listing has no photo or it fails to load. */
export function BikePlaceholder({ className = "" }: { className?: string }) {
  return (
    <svg viewBox="0 0 160 100" className={className} aria-hidden>
      <rect width="160" height="100" fill="var(--surface-2)" />
      <g fill="none" stroke="var(--text-secondary)" strokeWidth="3" strokeLinejoin="round" strokeLinecap="round" opacity="0.45">
        <circle cx="45" cy="66" r="14" />
        <circle cx="117" cy="66" r="14" />
        <path d="M45 66 L68 58 L90 62 L104 38 L117 66" />
        <path d="M60 46 Q78 40 96 44 L92 54 Q76 56 62 52 Z" />
        <path d="M98 34 L110 32" />
      </g>
    </svg>
  );
}
