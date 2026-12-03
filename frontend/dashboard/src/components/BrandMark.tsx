/**
 * Emblema geométrico oficial de NexoFlow (nodos conectados con pulso Signal Ember).
 */
export function BrandMark({ className = "h-8 w-8" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 36 36"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
    >
      <rect width="36" height="36" rx="8" fill="#18181C" />
      <rect x="0.5" y="0.5" width="35" height="35" rx="7.5" stroke="white" strokeOpacity="0.12" />
      <path
        d="M10.5 23.5V12.5L18 18L25.5 12.5V23.5"
        stroke="#FAFAFA"
        strokeWidth="1.9"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle cx="10.5" cy="12.5" r="2.2" fill="#FAFAFA" />
      <circle cx="10.5" cy="23.5" r="2.2" fill="#71717A" />
      <circle cx="25.5" cy="12.5" r="2.2" fill="#FAFAFA" />
      <circle cx="25.5" cy="23.5" r="2.2" fill="#F97316" />
      <circle cx="18" cy="18" r="2.3" fill="#F97316" />
    </svg>
  );
}
