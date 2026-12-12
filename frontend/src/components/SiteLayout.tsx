import { Link, Outlet } from "react-router";

import { AccountNav } from "./AccountNav";

export function SiteLayout() {
  return (
    <div className="flex min-h-dvh flex-col">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:m-2 focus:bg-surface focus:p-2"
      >
        Skip to content
      </a>
      <header className="border-b border-line bg-surface">
        <div className="mx-auto flex h-16 w-full max-w-5xl items-center justify-between gap-4 px-5">
          <Link to="/" className="flex items-center gap-2.5 text-lg font-semibold tracking-tight whitespace-nowrap">
            <img src="/favicon.svg" alt="" className="size-7" />
            FlowPilot AI
          </Link>
          <AccountNav />
        </div>
      </header>
      <main id="main" className="mx-auto w-full max-w-5xl flex-1 px-5 py-12 sm:py-16">
        <Outlet />
      </main>
    </div>
  );
}
