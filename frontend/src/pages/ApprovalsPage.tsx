import { useQuery } from "@tanstack/react-query";
import { NavLink, Outlet, useMatch, useSearchParams } from "react-router";

import { proposalsQuery } from "../api/queries";
import { EmptyState, QueryView } from "../components/Feedback";
import { PageHeader, usePageTitle } from "../components/Layout";
import { Pager } from "../components/ListControls";
import { Tabs } from "../components/Tabs";
import { When } from "../components/When";
import { useMe } from "../features/auth/guards";
import { agentName, PROPOSAL_KINDS } from "../lib/labels";
import { useListParams } from "../lib/useListParams";

const TABS = [
  ["", "Waiting"],
  ["failed", "Delivery problems"],
  ["approved", "Sending"],
  ["executed", "Done"],
  ["rejected", "Rejected"],
] as const;

const EMPTY: Record<string, string> = {
  "": "Nothing to approve",
  failed: "No delivery problems",
  approved: "Nothing is being sent",
  executed: "Nothing done yet",
  rejected: "Nothing rejected",
};

/** The list on the left, the open proposal on the right. On a phone, one at a time. */
export function ApprovalsPage() {
  const me = useMe();
  const { filters, page, request, setPage } = useListParams("status");
  const query = useQuery(proposalsQuery({ ...request, status: filters.status || "pending" }));
  const isOpen = useMatch("/app/approvals/:proposalId") !== null;
  const search = useSearchParams()[0].toString();

  return (
    <div className="grid items-start gap-x-8 lg:grid-cols-[20rem_1fr]">
      <div className={isOpen ? "hidden lg:block" : ""}>
        <PageHeader title="Approvals" intro="Nothing is sent or changed until someone approves it." />
        <Tabs label="Show" name="status" tabs={TABS} current={filters.status} path="/app/approvals" />
        <QueryView query={query}>
          {({ items, total }) =>
            items.length === 0 ? (
              <EmptyState title={EMPTY[filters.status] ?? "Nothing here"} />
            ) : (
              <>
                <ul className="divide-y divide-line overflow-hidden rounded-lg border border-line bg-surface">
                  {items.map((proposal) => (
                    <li key={proposal.id}>
                      <NavLink
                        to={{ pathname: `/app/approvals/${proposal.id}`, search }}
                        className={({ isActive }) =>
                          `block px-4 py-3 -outline-offset-2 ${isActive ? "bg-accent-soft" : "hover:bg-canvas"}`
                        }
                      >
                        <span className="block font-medium break-words">
                          {proposal.enquiry?.subject ?? "No enquiry"}
                        </span>
                        <span className="block text-sm">{PROPOSAL_KINDS[proposal.kind]}</span>
                        <span className="block text-sm text-muted">
                          {agentName(proposal.proposed_by)}, <When at={proposal.created_at} />
                        </span>
                      </NavLink>
                    </li>
                  ))}
                </ul>
                <Pager page={page} total={total} onChange={setPage} />
              </>
            )
          }
        </QueryView>
      </div>
      <div className={isOpen ? "min-w-0" : "hidden lg:block"}>
        <Outlet context={me} />
      </div>
    </div>
  );
}

export function NoProposalOpen() {
  usePageTitle("Approvals");
  return <p className="py-24 text-center text-muted">Choose a proposal to read it.</p>;
}
