// One local inline icon set on a 24 px grid with a 1.75 stroke. Decorative unless labelled.
import type { ReactNode } from "react";

function Icon({ children, className = "size-5" }: { children: ReactNode; className?: string }) {
  return (
    <svg aria-hidden="true" focusable="false" viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth={1.75} strokeLinecap="round" strokeLinejoin="round" className={className}>
      {children}
    </svg>
  );
}

type P = { className?: string };
export const LibraryIcon = (p: P) => <Icon {...p}><path d="M4 5.5A1.5 1.5 0 0 1 5.5 4H9v16H5.5A1.5 1.5 0 0 1 4 18.5z" /><path d="M9 4h4v16H9z" /><path d="m14.5 5.2 3.4-.9 3 11.6-3.4.9z" /></Icon>;
export const ImportIcon = (p: P) => <Icon {...p}><path d="M12 4v11" /><path d="m7.5 10.5 4.5 4.5 4.5-4.5" /><path d="M5 19h14" /></Icon>;
export const LearningIcon = (p: P) => <Icon {...p}><path d="M12 5 3 9.5 12 14l9-4.5z" /><path d="M7 11.5v4.2c0 1.3 2.2 2.8 5 2.8s5-1.5 5-2.8v-4.2" /></Icon>;
export const HomeIcon = (p: P) => <Icon {...p}><path d="M4 11 12 4.5l8 6.5" /><path d="M6 9.5V20h12V9.5" /><path d="M10 20v-5.5h4V20" /></Icon>;
export const SparkIcon = (p: P) => <Icon {...p}><path d="M12 3.5 13.8 10 20.5 12l-6.7 2-1.8 6.5-1.8-6.5L3.5 12l6.7-2z" /></Icon>;
export const DataIcon =(p: P) => <Icon {...p}><ellipse cx="12" cy="6" rx="7" ry="2.5" /><path d="M5 6v6c0 1.4 3.1 2.5 7 2.5s7-1.1 7-2.5V6" /><path d="M5 12v6c0 1.4 3.1 2.5 7 2.5s7-1.1 7-2.5v-6" /></Icon>;
export const GraphIcon = (p: P) => <Icon {...p}><circle cx="6" cy="7" r="2.5" /><circle cx="18" cy="6" r="2" /><circle cx="15" cy="18" r="3" /><path d="M8.4 7.6 16 6.4" /><path d="m7.6 9 5.6 7" /><path d="m17.6 8 -1.8 7.1" /></Icon>;
export const SearchIcon =(p: P) => <Icon {...p}><circle cx="11" cy="11" r="6.5" /><path d="m16 16 4 4" /></Icon>;
export const FilterIcon = (p: P) => <Icon {...p}><path d="M4 6h16" /><path d="M7 12h10" /><path d="M10 18h4" /></Icon>;
export const BackIcon = (p: P) => <Icon {...p}><path d="M15 5 8 12l7 7" /></Icon>;
export const CloseIcon = (p: P) => <Icon {...p}><path d="M6 6l12 12M18 6 6 18" /></Icon>;
export const AlertIcon = (p: P) => <Icon {...p}><path d="M12 4 2.8 19.5h18.4z" /><path d="M12 10v4" /><path d="M12 17.2v.1" /></Icon>;
export const LockIcon = (p: P) => <Icon {...p}><rect x="5" y="10.5" width="14" height="9.5" rx="2" /><path d="M8 10.5V8a4 4 0 0 1 8 0v2.5" /></Icon>;
export const InboxIcon = (p: P) => <Icon {...p}><path d="M4 13 6.5 5h11L20 13v5.5a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 18.5z" /><path d="M4 13h4.5l1 2h5l1-2H20" /></Icon>;
export const ExternalIcon = (p: P) => <Icon {...p}><path d="M14 5h5v5" /><path d="M19 5 11 13" /><path d="M17 14v4.5a1.5 1.5 0 0 1-1.5 1.5h-10A1.5 1.5 0 0 1 4 18.5v-10A1.5 1.5 0 0 1 5.5 7H10" /></Icon>;
export const CheckIcon = (p: P) => <Icon {...p}><path d="m5 12.5 4.5 4.5L19 7.5" /></Icon>;
export const ImageIcon = (p: P) => <Icon {...p}><rect x="3.5" y="5" width="17" height="14" rx="2" /><circle cx="9" cy="10" r="1.6" /><path d="m4 17 5-4.5 3.5 3 3-2.5 4.5 4" /></Icon>;
export const KeyIcon = (p: P) => <Icon {...p}><circle cx="8" cy="15" r="4" /><path d="m11 12 8.5-8.5" /><path d="m16.5 6.5 2.5 2.5" /><path d="m14 9 2 2" /></Icon>;
export const FileIcon = (p: P) => <Icon {...p}><path d="M7 3.5h7l4 4v13H7z" /><path d="M14 3.5v4h4" /></Icon>;
export const StarIcon = (p: P) => <Icon {...p}><path d="m12 3.8 2.5 5.2 5.7.8-4.1 4 1 5.6-5.1-2.7-5.1 2.7 1-5.6-4.1-4 5.7-.8z" /></Icon>;
export const MoreIcon = (p: P) => <Icon {...p}><path d="M5 12h.01M12 12h.01M19 12h.01" strokeWidth={2.6} /></Icon>;
export const SunIcon = (p: P) => <Icon {...p}><circle cx="12" cy="12" r="4" /><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4" /></Icon>;
export const MoonIcon = (p: P) => <Icon {...p}><path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z" /></Icon>;
export const FitIcon = (p: P) => <Icon {...p}><path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5" /></Icon>;
export const PlusIcon = (p: P) => <Icon {...p}><path d="M12 5v14M5 12h14" /></Icon>;
export const MinusIcon = (p: P) => <Icon {...p}><path d="M5 12h14" /></Icon>;
export const FocusIcon = (p: P) => <Icon {...p}><circle cx="12" cy="12" r="3" /><path d="M12 2.5v4M12 17.5v4M2.5 12h4M17.5 12h4" /></Icon>;
export const RefreshIcon = (p: P) => <Icon {...p}><path d="M4 12a8 8 0 1 0 2.5-5.8" /><path d="M4 4v4.5h4.5" /></Icon>;
export const ChevronUpIcon = (p: P) => <Icon {...p}><path d="m6 15 6-6 6 6" /></Icon>;
export const ChevronDownIcon = (p: P) => <Icon {...p}><path d="m6 9 6 6 6-6" /></Icon>;
export const ResearchIcon = (p: P) => <Icon {...p}><path d="M10 3v6l-5 9a2 2 0 0 0 1.8 3h10.4a2 2 0 0 0 1.8-3l-5-9V3" /><path d="M8 3h8M7.5 15h9" /></Icon>;
export const HelpIcon = (p: P) => <Icon {...p}><circle cx="12" cy="12" r="9" /><path d="M9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.7.4-1 1-1 1.7" /><path d="M12 17h.01" /></Icon>;
