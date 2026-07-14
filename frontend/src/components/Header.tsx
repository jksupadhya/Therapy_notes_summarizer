export default function Header({ title, subtitle }: { title: string; subtitle?: string }) {
  return (
    <div className="page-header" role="banner">
      <svg width="30" height="30" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <path
          d="M12 21s-6.5-4.35-9-8.5C1.3 9.6 2.6 6 6 6c2 0 3.2 1.1 4 2.3C10.8 7.1 12 6 14 6c3.4 0 4.7 3.6 3 6.5C18.5 16.65 12 21 12 21z"
          stroke="#fff"
          strokeWidth="1.6"
          strokeLinejoin="round"
          fill="rgba(255,255,255,0.12)"
        />
      </svg>
      <div>
        <div className="title">{title}</div>
        {subtitle && <div className="subtitle">{subtitle}</div>}
      </div>
    </div>
  );
}
