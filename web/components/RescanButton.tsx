'use client';

interface RescanButtonProps {
  // Triggers `POST /api/scan` (a multi-second full ensemble rescan).
  onScan: () => void;
  disabled?: boolean;
}

/** Pill button in the station-list header that kicks off a full ensemble rescan. */
export function RescanButton({ onScan, disabled = false }: RescanButtonProps) {
  return (
    <button type="button" className="rescan" disabled={disabled} onClick={onScan}>
      <svg
        width="12"
        height="12"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
      >
        <path d="M20 12a8 8 0 1 1-2.34-5.66" />
        <path d="M20 4v5h-5" />
      </svg>
      Rescan
    </button>
  );
}
