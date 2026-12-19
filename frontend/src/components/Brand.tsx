import { Link } from "react-router-dom";
export function Brand() {
  return (
    <Link to="/" className="brand" aria-label="NimbusIQ home">
      <svg width="38" height="34" viewBox="0 0 42 36" fill="none" aria-hidden>
        <path
          d="M12 30a9 9 0 0 1-1-18 12 12 0 0 1 23 3 8 8 0 0 1-1 15h-6"
          stroke="#2458ec"
          strokeWidth="4.6"
          strokeLinecap="round"
        />
        <path
          d="m9 25 7-7 5 5 9-9m-7 0h7v7"
          stroke="#2458ec"
          strokeWidth="3.2"
          strokeLinejoin="round"
          strokeLinecap="round"
        />
      </svg>
      Nimbus<span>IQ</span>
    </Link>
  );
}
