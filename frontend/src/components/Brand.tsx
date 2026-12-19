import { Link } from "react-router-dom";

export function NimbusMark({
  size = 32,
  inverted = false,
}: {
  size?: number;
  inverted?: boolean;
}) {
  const bg = inverted ? "#FFFFFF" : "#181818";
  const fg = inverted ? "#181818" : "#FFFFFF";
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 40 40"
      fill="none"
      aria-hidden="true"
      className="shrink-0"
    >
      <rect width="40" height="40" rx="20" fill={bg} />
      <path
        d="M13.5 25.5h13.2a4.8 4.8 0 0 0 .7-9.55A6.75 6.75 0 0 0 14.3 14.2a4.5 4.5 0 0 0-.8 11.3Z"
        stroke={fg}
        strokeWidth="2.1"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M15.5 21.5h9"
        stroke={fg}
        strokeWidth="1.9"
        strokeLinecap="round"
        opacity="0.65"
      />
    </svg>
  );
}

export function Brand({
  to = "/",
  showWordmark = true,
  size = 32,
  className = "",
}: {
  to?: string;
  showWordmark?: boolean;
  size?: number;
  className?: string;
}) {
  return (
    <Link
      to={to}
      className={`inline-flex items-center gap-2.5 text-[#181818] font-bold tracking-tight ${className}`}
      aria-label="Nimbus home"
    >
      <NimbusMark size={size} />
      {showWordmark && <span className="text-lg leading-none">Nimbus</span>}
    </Link>
  );
}
