export function CloudLogo({
  provider,
  size = 40,
}: {
  provider: "aws" | "azure" | "gcp" | "oci";
  size?: number;
}) {
  if (provider === "aws") {
    return (
      <svg
        width={size}
        height={size}
        viewBox="0 0 48 48"
        fill="none"
        aria-label="Amazon Web Services logo"
      >
        <rect width="48" height="48" rx="12" fill="#F6F6F4" stroke="#E5E5E2" />
        <text
          x="24"
          y="25"
          textAnchor="middle"
          fontSize="13"
          fontWeight="800"
          fontFamily="Inter, system-ui, sans-serif"
          fill="#232F3E"
          letterSpacing="-0.5"
        >
          aws
        </text>
        <path
          d="M12 31.5c6.5 4.2 17.5 4.2 24 0"
          stroke="#FF9900"
          strokeWidth="2.4"
          strokeLinecap="round"
        />
        <path
          d="M33.2 29.8l3.3 1.4-1.5 3.1"
          stroke="#FF9900"
          strokeWidth="2.1"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    );
  }

  if (provider === "azure") {
    return (
      <svg
        width={size}
        height={size}
        viewBox="0 0 48 48"
        fill="none"
        aria-label="Microsoft Azure logo"
      >
        <rect width="48" height="48" rx="12" fill="#F6F6F4" stroke="#E5E5E2" />
        <path d="M26.5 11L15 35h7.6l9.4-18.8L26.5 11z" fill="#0078D4" />
        <path d="M24.2 22.8L18 35h19L27.2 14.5l-3 8.3z" fill="#50E6FF" opacity="0.88" />
        <path d="M22.6 35H37l-4.5-9.5-9.9 9.5z" fill="#0078D4" />
      </svg>
    );
  }

  if (provider === "gcp") {
    return (
      <svg
        width={size}
        height={size}
        viewBox="0 0 48 48"
        fill="none"
        aria-label="Google Cloud logo"
      >
        <rect width="48" height="48" rx="12" fill="#F6F6F4" stroke="#E5E5E2" />
        <path
          d="M30.8 20.5a8.5 8.5 0 0 0-15.6 1.2A6.2 6.2 0 0 0 15 34h16.5a6.5 6.5 0 0 0-.7-13.5Z"
          stroke="#4285F4"
          strokeWidth="2.6"
          strokeLinejoin="round"
        />
        <path d="M15.2 21.7A8.5 8.5 0 0 1 24 14" stroke="#EA4335" strokeWidth="2.6" strokeLinecap="round" />
        <path d="M30.8 20.5a8.5 8.5 0 0 0-6.8-6.5" stroke="#FBBC05" strokeWidth="2.6" strokeLinecap="round" />
        <path d="M15 34h12" stroke="#34A853" strokeWidth="2.6" strokeLinecap="round" />
      </svg>
    );
  }

  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 48 48"
      fill="none"
      aria-label="Oracle Cloud Infrastructure logo"
    >
      <rect width="48" height="48" rx="12" fill="#F6F6F4" stroke="#E5E5E2" />
      <rect
        x="11"
        y="17.5"
        width="26"
        height="13"
        rx="6.5"
        stroke="#C74634"
        strokeWidth="3.2"
      />
    </svg>
  );
}
