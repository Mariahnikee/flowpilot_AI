import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";

import { overviewQuery, proposalsQuery, tasksQuery } from "../api/queries";
import type { Overview } from "../api/types";
import { ButtonLink } from "../components/Button";
import { EmptyState, QueryView } from "../components/Feedback";
import { PageHeader, Panel } from "../components/Layout";
import { When } from "../components/When";
import { useMe } from "../features/auth/guards";
import { TaskList } from "../features/tasks/TaskList";
import { formatNumber } from "../lib/format";
import { PROPOSAL_KINDS } from "../lib/labels";

const SHOWN = 5;

export function OverviewPage() {
  const me = useMe();
  const overview = useQuery(overviewQuery);
  const waiting = useQuery(proposalsQuery({ status: "pending", limit: SHOWN }));
  const tasks = useQuery(tasksQuery({ status: "open", limit: SHOWN }));

  return (
    <>
      <PageHeader
        title="Overview"
        intro={`What needs you at ${me.workspace.name}`}
        action={<ButtonLink to="/app/enquiries/new">Add an enquiry</ButtonLink>}
      />
      <div className="grid items-start gap-6 lg:grid-cols-[3fr_2fr]">
        <Panel
          title="Waiting for a decision"
          action={
            <Link to="/app/approvals" className="text-accent underline">
              All approvals
            </Link>
          }
        >
          <QueryView query={waiting}>
            {({ items }) =>
              items.length === 0 ? (
                <EmptyState title="Nothing to approve">
                  Drafts and suggestions from the agents appear here.
                </EmptyState>
              ) : (
                <ul className="divide-y divide-line">
                  {items.map((proposal) => (
                    <li key={proposal.id} className="py-3 first:pt-0 last:pb-0">
                      <Link
                        to={`/app/approvals/${proposal.id}`}
                        className="font-medium break-words text-accent hover:underline"
                      >
                        {proposal.enquiry?.subject ?? PROPOSAL_KINDS[proposal.kind]}
                      </Link>
                      <p className="text-sm text-muted">
                        {PROPOSAL_KINDS[proposal.kind]}, <When at={proposal.created_at} />
                      </p>
                    </li>
                  ))}
                </ul>
              )
            }
          </QueryView>
        </Panel>
        <Panel title="Open tasks">
          <QueryView query={tasks}>
            {({ items }) =>
              items.length === 0 ? (
                <EmptyState title="No open tasks">Approved follow-up tasks appear here.</EmptyState>
              ) : (
                <TaskList tasks={items} showSource />
              )
            }
          </QueryView>
        </Panel>
      </div>
      <div className="mt-6">
        <QueryView query={overview}>{(data) => <Figures data={data} />}</QueryView>
      </div>
    </>
  );
}

function Figures({ data }: { data: Overview }) {
  const finished = data.succeeded_workflows + data.failed_workflows;
  const figures: [label: string, value: string, note: string, to: string][] = [
    ["Total enquiries", formatNumber(data.total_enquiries), "received so far", "/app/enquiries"],
    [
      "Processed enquiries",
      formatNumber(data.processed_enquiries),
      "handled by the agents",
      "/app/history?status=succeeded",
    ],
    [
      "Pending approvals",
      formatNumber(data.pending_approvals),
      "waiting for a person",
      "/app/approvals",
    ],
    [
      "Active workflows",
      formatNumber(data.active_workflows),
      "waiting or running",
      "/app/history",
    ],
    [
      "Failed workflows",
      formatNumber(data.failed_workflows),
      "gave up after retrying",
      "/app/history?status=failed",
    ],
    [
      "Automation success rate",
      data.success_rate === null ? "No data" : `${Math.round(data.success_rate * 100)}%`,
      data.success_rate === null
        ? "no workflow has finished"
        : `${data.succeeded_workflows} of ${finished} finished workflows`,
      "/app/activity",
    ],
  ];
  return (
    <>
      {data.delivery_problems > 0 && (
        <p role="status" className="mb-6 rounded-md border border-danger bg-danger-soft px-4 py-3">
          {data.delivery_problems === 1
            ? "1 approved email has a delivery problem. "
            : `${data.delivery_problems} approved emails have delivery problems. `}
          <Link to="/app/approvals?status=failed" className="font-medium underline">
            Sort it out
          </Link>
        </p>
      )}
      {data.overdue.length > 0 && (
        <Panel title="Customers waiting too long" className="mb-6">
          <ul className="divide-y divide-line">
            {data.overdue.map((enquiry) => (
              <li
                key={enquiry.id}
                className="flex flex-wrap justify-between gap-x-4 py-3 first:pt-0 last:pb-0"
              >
                <Link
                  to={`/app/enquiries/${enquiry.id}`}
                  className="font-medium break-words text-accent hover:underline"
                >
                  {enquiry.subject}
                </Link>
                <span className="text-muted">
                  Received <When at={enquiry.created_at} />, no reply sent
                </span>
              </li>
            ))}
          </ul>
        </Panel>
      )}
      <section aria-labelledby="figures" className="rounded-lg border border-line bg-surface">
        <h2 id="figures" className="border-b border-line px-5 py-4 font-semibold">
          All time
        </h2>
        <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-b-lg bg-line lg:grid-cols-3">
          {figures.map(([label, value, note, to]) => (
            <div key={label} className="bg-surface px-5 py-4">
              <dt className="text-sm text-muted">
                <Link to={to} className="hover:underline">
                  {label}
                </Link>
              </dt>
              <dd className="mt-1 text-2xl font-semibold tabular-nums">{value}</dd>
              <dd className="text-sm text-muted">{note}</dd>
            </div>
          ))}
        </dl>
      </section>
    </>
  );
}
