import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, NavLink, Outlet } from "react-router";

import { overviewQuery, workerStatusQuery } from "../api/queries";
import { useMe } from "../features/auth/guards";
import { AccountNav } from "./AccountNav";
import { SkipLink } from "./SkipLink";

const LINKS = [
  ["/app", "Overview"],
  ["/app/approvals", "Approvals"],
  ["/app/enquiries", "Enquiries"],
  ["/app/leads", "Leads"],
  ["/app/activity", "Agent activity"],
  ["/app/history", "History"],
  ["/app/settings", "Settings"],
] as const;

export function AppLayout() {
  const me = useMe();
  const [isOpen, setIsOpen] = useState(false);

  return (
    <div className="min-h-dvh md:grid md:grid-cols-[15rem_1fr]">
      <SkipLink />
      <header className="border-b border-line bg-surface md:sticky md:top-0 md:flex md:h-dvh md:flex-col md:border-r md:border-b-0">
        <div className="flex min-h-16 items-center justify-between gap-3 px-4">
          <Link to="/app" className="flex min-w-0 items-center gap-2.5 font-semibold">
            <img src="/favicon.svg" alt="" className="size-7 shrink-0" />
            <span className="truncate">{me.workspace.name}</span>
          </Link>
          <button
            type="button"
            aria-expanded={isOpen}
            aria-controls="app-nav"
            onClick={() => setIsOpen(!isOpen)}
            className="min-h-10 rounded-md border border-line px-3 font-medium md:hidden"
          >
            Menu
          </button>
        </div>
        <div
          id="app-nav"
          className={`${isOpen ? "flex" : "hidden"} flex-1 flex-col justify-between gap-6 px-2 pb-4 md:flex`}
        >
          <nav aria-label="Main">
            <ul className="space-y-0.5">
              {LINKS.map(([to, label]) => (
                <li key={to}>
                  <NavLink
                    to={to}
                    end={to === "/app"}
                    onClick={() => setIsOpen(false)}
                    className={({ isActive }) =>
                      `flex min-h-10 items-center justify-between rounded-md px-3 ${
                        isActive
                          ? "bg-accent-soft font-medium text-accent-strong"
                          : "hover:bg-canvas"
                      }`
                    }
                  >
                    {label}{" "}
                    {to === "/app/approvals" && <PendingCount />}
                  </NavLink>
                </li>
              ))}
            </ul>
          </nav>
          <div className="border-t border-line px-3 pt-4">
            <p className="truncate text-sm">{me.user.full_name}</p>
            <p className="mb-3 truncate text-sm text-muted">{me.user.email}</p>
            <AccountNav />
          </div>
        </div>
      </header>
      <main id="main" className="min-w-0 px-4 py-6 sm:px-8 sm:py-8">
        <div className="mx-auto max-w-6xl">
          <WorkerWarning />
          <Outlet context={me} />
        </div>
      </main>
    </div>
  );
}

function PendingCount() {
  const { data } = useQuery(overviewQuery);
  if (!data?.pending_approvals) return null;
  return (
    <span className="rounded-full bg-warning px-2 text-sm font-medium text-white tabular-nums">
      {data.pending_approvals} <span className="sr-only">waiting</span>
    </span>
  );
}

/** Says plainly when the background work is not happening, instead of looking idle. */
function WorkerWarning() {
  const { data } = useQuery(workerStatusQuery);
  if (!data || (data.is_online && data.ai_model)) return null;
  return (
    <div
      role="status"
      className="mb-6 rounded-md border border-warning bg-warning-soft px-4 py-3"
    >
      <p className="font-medium">
        {data.is_online ? "The agents are turned off" : "The background worker is not running"}
      </p>
      <p className="mt-0.5">
        {data.is_online
          ? "No AI key is set, so new enquiries wait. Approved emails are still handled."
          : "Enquiries and approved emails wait until it starts. See the README for the command."}
      </p>
    </div>
  );
}
