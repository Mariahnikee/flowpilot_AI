import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";

import { auditQuery, runsQuery } from "../api/queries";
import type { AuditEvent } from "../api/types";
import { EmptyState, QueryView } from "../components/Feedback";
import { PageHeader } from "../components/Layout";
import { FilterBar, Pager, SelectFilter } from "../components/ListControls";
import { StatusBadge } from "../components/StatusBadge";
import { Table } from "../components/Table";
import { Tabs } from "../components/Tabs";
import { When } from "../components/When";
import { formatDateTime } from "../lib/format";
import { agentName, humanise, LABELS, PROPOSAL_KINDS } from "../lib/labels";
import { useListParams } from "../lib/useListParams";

const TABS = [
  ["", "Workflow runs"],
  ["audit", "Audit trail"],
] as const;
const STATUSES = Object.entries(LABELS.run).map(([value, [text]]) => [value, text] as const);

export function HistoryPage() {
  const { filters } = useListParams("view");
  const isAudit = filters.view === "audit";
  return (
    <>
      <PageHeader
        title="History"
        intro={
          isAudit
            ? "Who did what, and when. Records cannot be edited or deleted."
            : "Every time the agents worked on an enquiry."
        }
      />
      <Tabs label="View" name="view" tabs={TABS} current={filters.view} path="/app/history" />
      {isAudit ? <AuditTrail /> : <Runs />}
    </>
  );
}

function Runs() {
  const { filters, page, request, setFilter, setPage } = useListParams("status");
  const query = useQuery(runsQuery(request));
  return (
    <>
      <FilterBar>
        <SelectFilter
          label="Result"
          value={filters.status}
          onChange={(value) => setFilter("status", value)}
          options={STATUSES}
        />
      </FilterBar>
      <QueryView query={query}>
        {({ items, total }) =>
          items.length === 0 ? (
            <EmptyState title={filters.status ? "No runs match" : "No workflow runs yet"}>
              A run starts when an enquiry is added.
            </EmptyState>
          ) : (
            <>
              <Table
                caption="Workflow runs, newest first"
                columns={[
                  { label: "Enquiry" },
                  { label: "Type", wide: true },
                  { label: "Attempts", numeric: true, wide: true },
                  { label: "Result" },
                  { label: "Added", wide: true },
                ]}
                rows={items}
                rowKey={(run) => run.id}
                cells={(run) => [
                  <>
                    <Link
                      to={`/app/history/${run.id}`}
                      className="font-medium break-words text-accent hover:underline"
                    >
                      {run.enquiry_subject}
                    </Link>
                    {run.error_message && (
                      <p className="text-sm text-muted">{run.error_message}</p>
                    )}
                  </>,
                  run.kind === "follow_up" ? "Follow-up check" : "New enquiry",
                  run.attempts,
                  <StatusBadge key="status" group="run" value={run.status} />,
                  <When key="when" at={run.created_at} />,
                ]}
              />
              <Pager page={page} total={total} onChange={setPage} />
            </>
          )
        }
      </QueryView>
    </>
  );
}

type ProposalKind = keyof typeof PROPOSAL_KINDS;

const LINKS: Record<string, string> = {
  enquiry: "/app/enquiries",
  lead: "/app/leads",
  proposal: "/app/approvals",
};

function AuditTrail() {
  const { page, request, setPage } = useListParams();
  const query = useQuery(auditQuery(request));
  return (
    <QueryView query={query}>
      {({ items, total }) => (
        <>
          <Table
            caption="Audit trail, newest first"
            columns={[{ label: "Action" }, { label: "Who" }, { label: "When", wide: true }]}
            rows={items}
            rowKey={(event) => event.id}
            cells={(event) => [
              <EventSummary key="event" event={event} />,
              event.actor_type === "agent" ? agentName(event.actor_name) : event.actor_name,
              formatDateTime(event.created_at),
            ]}
          />
          <Pager page={page} total={total} onChange={setPage} />
        </>
      )}
    </QueryView>
  );
}

/** Skips empty values and ids, and words the rest for reading. */
function describeData(data: AuditEvent["data"]): string {
  return Object.entries(data)
    .filter(([key]) => !key.endsWith("_id"))
    .map(([key, value]) => [key, Array.isArray(value) ? value.join(", ") : value] as const)
    .filter(([, value]) => value !== null && value !== "" && typeof value !== "object")
    .map(([key, value]) => {
      if (typeof value === "boolean") return `${humanise(key)}: ${value ? "yes" : "no"}`;
      const text = String(value);
      const kind = key === "kind" && text in PROPOSAL_KINDS;
      return `${humanise(key)}: ${kind ? PROPOSAL_KINDS[text as ProposalKind] : text}`;
    })
    .join("; ");
}

function EventSummary({ event }: { event: AuditEvent }) {
  const base = LINKS[event.entity_type];
  const details = describeData(event.data);
  // "Sent" would be untrue for an email that only went to the local folder.
  const isOnlySaved = event.action === "email.sent" && event.data.via === "file";
  const action = isOnlySaved ? "Email saved locally, not sent" : humanise(event.action);
  return (
    <>
      {base ? (
        <Link to={`${base}/${event.entity_id}`} className="font-medium text-accent hover:underline">
          {action}
        </Link>
      ) : (
        <span className="font-medium">{action}</span>
      )}
      {details && <p className="text-sm break-words text-muted">{details}</p>}
    </>
  );
}
