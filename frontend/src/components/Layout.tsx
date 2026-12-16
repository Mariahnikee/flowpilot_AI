import { useEffect, type ReactNode } from "react";

interface PageHeaderProps {
  title: string;
  intro?: ReactNode;
  action?: ReactNode;
  /** 2 for a detail shown beside a list that already has the page heading. */
  level?: 1 | 2;
}

export function PageHeader({ title, intro, action, level = 1 }: PageHeaderProps) {
  usePageTitle(title);
  const Heading = `h${level}` as const;
  return (
    <header className="mb-6 flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
      <div className="min-w-0">
        <Heading className="text-2xl font-semibold tracking-tight break-words">{title}</Heading>
        {intro && <div className="mt-1 text-muted">{intro}</div>}
      </div>
      {action}
    </header>
  );
}

export function usePageTitle(title: string) {
  useEffect(() => {
    document.title = `${title} | FlowPilot AI`;
  }, [title]);
}

interface PanelProps {
  title: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}

export function Panel({ title, action, children, className = "" }: PanelProps) {
  return (
    <section className={`rounded-lg border border-line bg-surface ${className}`}>
      <div className="flex min-h-14 flex-wrap items-center justify-between gap-x-4 gap-y-1 border-b border-line px-5 py-2">
        <h2 className="font-semibold">{title}</h2>
        {action}
      </div>
      <div className="p-5">{children}</div>
    </section>
  );
}

export function Details({ items }: { items: [term: string, value: ReactNode][] }) {
  return (
    <dl className="space-y-3">
      {items.map(([term, value]) => (
        <div key={term} className="grid gap-0.5 sm:grid-cols-[8rem_1fr] sm:gap-4">
          <dt className="text-muted">{term}</dt>
          <dd className="min-w-0 break-words">{value}</dd>
        </div>
      ))}
    </dl>
  );
}
