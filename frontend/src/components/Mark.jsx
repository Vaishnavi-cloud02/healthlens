export default function Mark({ className = "h-7 w-7" }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true">
      <circle cx="16" cy="16" r="10" fill="none" stroke="#2DD4BF" strokeWidth="1.6" />
      <path d="M6 16h20" stroke="#E8F1F8" strokeWidth="1.4" />
      <path
        d="M16 7.5c2.6 2.3 4 5.2 4 8.5s-1.4 6.2-4 8.5c-2.6-2.3-4-5.2-4-8.5s1.4-6.2 4-8.5z"
        fill="none"
        stroke="#E8F1F8"
        strokeWidth="1.4"
      />
    </svg>
  );
}
