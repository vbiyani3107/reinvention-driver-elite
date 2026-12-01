export function LogoMark({ size = 30 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" role="img" aria-label="Nexlara">
      <defs>
        <linearGradient id="nx-grad" x1="0" y1="1" x2="1" y2="0">
          <stop offset="0" stopColor="#6d5dfc" />
          <stop offset="1" stopColor="#14c8b4" />
        </linearGradient>
      </defs>
      <rect width="48" height="48" rx="12" fill="url(#nx-grad)" />
      {/* An "N" whose last stroke rises into an approval tick. */}
      <path d="M13 34V14l13 15.5L35.5 13" fill="none" stroke="#fff" strokeWidth="5" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="35.5" cy="34" r="3.2" fill="#fff" />
    </svg>
  );
}

export default function Logo({ size = 30, sub = "Deal Assistant", light = true }) {
  return (
    <span className="logo">
      <LogoMark size={size} />
      <span className="logo-words">
        <span className="logo-name" style={{ color: light ? "#fff" : "var(--ink)" }}>Nexlara</span>
        {sub && <span className="logo-sub">{sub}</span>}
      </span>
    </span>
  );
}
