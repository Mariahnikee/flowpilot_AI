import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router";

import { apiPost } from "../api/client";
import { enquiryQuery, proposalsQuery, runsQuery, tasksQuery, useChange } from "../api/queries";
import type { Enquiry, WorkflowRun } from "../api/types";
import { Button } from "../components/Button";
import { ChangeError, EmptyState, QueryView } from "../components/Feedback";
import { Details, PageHeader, Panel } from "../components/Layout";
import { StatusBadge } from "../components/StatusBadge";
import { When } from "../components/When";
import { TaskList } from "../features/tasks/TaskList";
import { humanise, PROPOSAL_KINDS } from "../lib/labels";

export function EnquiryPage() {
  const { enquiryId = "" } = useParams();
  const enquiry = useQuery(enquiryQuery(enquiryId));
  return <QueryView query={enquiry}>{(data) => <EnquiryDetails enquiry={data} />}</QueryView>;
}

function EnquiryDetails({ enquiry }: { enquiry: Enquiry }) {
  const runs = useQuery(runsQuery({ enquiry_id: enquiry.id }));
  const proposals = useQuery(proposalsQuery({ enquiry_id: enquiry.id }));
  const tasks = useQuery(tasksQuery({ enquiry_id: enquiry.id }));

  return (
    <>
      <PageHeader
        title={enquiry.subject}
        intro={
          <span className="flex flex-wrap items-center gap-x-4">
            <StatusBadge group="enquiry" value={enquiry.status} />
            <span>
              Received <When at={enquiry.created_at} /> by {humanise(enquiry.channel).toLowerCase()}
            </span>
          </span>
        }
        action={runs.data && <ProcessButton enquiry={enquiry} runs={runs.data.items} />}
      />
      <div className="grid items-start gap-6 lg:grid-cols-[3fr_2fr]">
        <div className="space-y-6">
          <Panel title="Message">
            <p className="break-words whitespace-pre-wrap">{enquiry.body}</p>
          </Panel>
          <Panel title="What the agents proposed">
            <QueryView query={proposals}>
              {({ items }) =>
                items.length === 0 ? (
                  <EmptyState title="No proposals yet" />
                ) : (
                  <ul className="divide-y divide-line">
                    {items.map((proposal) => (
                      <li
                        key={proposal.id}
                        className="flex flex-wrap justify-between gap-x-4 py-3 first:pt-0 last:pb-0"
                      >
                        <Link
                          to={`/app/approvals/${proposal.id}`}
                          className="font-medium text-accent hover:underline"
                        >
                          {PROPOSAL_KINDS[proposal.kind]}
                        </Link>
                        <StatusBadge group="proposal" value={proposal.status} />
                      </li>
                    ))}
                  </ul>
                )
              }
            </QueryView>
          </Panel>
          {tasks.data && tasks.data.items.length > 0 && (
            <Panel title="Follow-up tasks">
              <TaskList tasks={tasks.data.items} />
            </Panel>
          )}
        </div>
        <div className="space-y-6">
          <Panel title="Customer">
            <Details
              items={[
                ["Name", enquiry.customer_name ?? "Unknown"],
                ["Email", enquiry.customer_email ?? "Unknown"],
                ["Phone", enquiry.customer_phone ?? "Unknown"],
                [
                  "Lead",
                  enquiry.lead_id ? (
                    <Link to={`/app/leads/${enquiry.lead_id}`} className="text-accent underline">
                      Open lead record
                    </Link>
                  ) : (
                    "Not linked"
                  ),
                ],
              ]}
            />
          </Panel>
          <Panel title="Classification">
            {enquiry.category ? (
              <Details
                items={[
                  ["Category", humanise(enquiry.category)],
                  ["Priority", enquiry.priority ? humanise(enquiry.priority) : "Not set"],
                  ["Urgency", enquiry.urgency ? humanise(enquiry.urgency) : "Not set"],
                  ["Intent", enquiry.intent ?? "Not set"],
                ]}
              />
            ) : (
              <p className="text-muted">Not classified yet.</p>
            )}
          </Panel>
          <Panel title="Workflow runs">
            <QueryView query={runs}>
              {({ items }) =>
                items.length === 0 ? (
                  <p className="text-muted">The agents have not run on this enquiry.</p>
                ) : (
                  <ul className="space-y-3">
                    {items.map((run) => (
                      <li key={run.id}>
                        <div className="flex flex-wrap justify-between gap-x-4">
                          <Link to={`/app/history/${run.id}`} className="text-accent underline">
                            <When at={run.created_at} />
                          </Link>
                          <StatusBadge group="run" value={run.status} />
                        </div>
                        {run.error_message && (
                          <p className="text-sm text-muted">{run.error_message}</p>
                        )}
                      </li>
                    ))}
                  </ul>
                )
              }
            </QueryView>
          </Panel>
        </div>
      </div>
    </>
  );
}

const PROCESS_LABELS: Partial<Record<Enquiry["status"], string>> = {
  received: "Process now",
  failed: "Try again",
  completed: "Process again",
};

function ProcessButton({ enquiry, runs }: { enquiry: Enquiry; runs: WorkflowRun[] }) {
  const start = useChange(() => apiPost(`/enquiries/${enquiry.id}/process`));
  const label = PROCESS_LABELS[enquiry.status];
  const isActive = runs.some((run) => run.status === "queued" || run.status === "running");
  if (!label || isActive) return null;
  return (
    <div>
      <Button
        variant="secondary"
        disabled={start.isPending}
        onClick={() => start.mutate(undefined)}
      >
        {start.isPending ? "Starting…" : label}
      </Button>
      <div className="mt-3 max-w-sm empty:hidden">
        <ChangeError error={start.error} />
      </div>
    </div>
  );
}
