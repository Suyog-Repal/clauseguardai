/** Two lines of text and one marked line between them. */
export function Logo({ size = 26 }: { size?: number }) {
  return <svg width={size} height={size} viewBox="0 0 26 26" aria-hidden><rect width="26" height="26" rx="4" fill="#f1ece8" />
    <path d="M6 7.5h14M6 18.5h9" stroke="#35202f" strokeWidth="2.4" /><path d="M6 13h14" stroke="#a3608c" strokeWidth="4.5" /></svg>
}
