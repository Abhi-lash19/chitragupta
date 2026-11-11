// The Chitragupta mark (approved v2 direction): the Devanagari headline (shirorekha) with the stem and bowl of च,
// whose stroke ends in a graph node. The wordmark hangs from the same headline. Decorative: the link carries the name.
export function Mark({ className = "size-9" }: { className?: string }) {
  return (
    <svg aria-hidden="true" focusable="false" viewBox="0 0 40 40" fill="none" stroke="currentColor" strokeWidth={3.4}
      strokeLinecap="round" strokeLinejoin="round" className={className}>
      <path d="M4 8h32" />
      <path d="M28 8v25" />
      <path d="M28 18H15.5c-5.5 0-8 5-5.5 9" />
      <circle cx="14" cy="30" r="4.6" className="fill-gold" />
    </svg>
  );
}

export function Wordmark({ className = "" }: { className?: string }) {
  return <span className={`border-t-2 border-current pt-1 font-serif text-xl font-semibold leading-none ${className}`}>Chitragupta</span>;
}
