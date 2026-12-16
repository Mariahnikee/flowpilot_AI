import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";

import { agentRunsQuery, agentSummaryQuery } from "../api/queries";
import { EmptyState, QueryView } from "../components/Feedback";
import { PageHeader } from "../components/Layout";
import { FilterBar, Pager, SelectFilter } from "../components/ListControls";
import { StatusBadge } from "../components/StatusBadge";
import { Table } from "../components/Table";
import { When } from "../components/When";
import { formatDuration, formatNumber } from "../lib/format";
import { AGENT_OPTIONS, agentName, LABELS } from "../lib/labels";
import { useListParams } from "../lib/useListParams";

// An agent run is never "blocked"; only its tool calls are.
const STATUSES = Object.entries(LABELS.step)
  .filter(([value]) => value !== "blocked")
  .map(([value, [text]]) => [value, text] as const);

export function ActivityPage() {
  const { filters, page, request, setFilter, setPage } = useListParams("agent_name", "status");
  const summary = useQuery(agentSummaryQuery);
  const runs = useQuery(agentRunsQuery(request));
  const isFiltered = Boolean(filters.agent_name || filters.status);

  return (
    <>
      <PageHeader
        title="Agent activity"
        intro="What each agent did, how long it took and how many tokens it used."
      />
      <QueryView query={summary}>
        {(agents) =>
          agents.length > 0 && (
            <div className="mb-8">
              <h2 className="mb-3 font-semibold">By agent, all time</h2>
              <Table
                caption="Totals by agent"
                columns={[
                  { label: "Agent" },
                  { label: "Runs", numeric: true },
                  { label: "Failed", numeric: true },
                  { label: "Average time", numeric: true, wide: true },
                  { label: "Tokens in", numeric: true, wide: true },
                  { label: "Tokens out", numeric: true, wide: true },
                ]}
                rows={agents}
                rowKey={(agent) => agent.agent_name}
                cells={(agent) => [
                  agentName(agent.agent_name),
                  formatNumber(agent.runs),
                  formatNumber(agent.failed),
                  formatDuration(agent.average_latency_ms),
                  formatNumber(agent.input_tokens),
                  formatNumber(agent.output_tokens),
                ]}
              />
            </div>
          )
        }
      </QueryView>
      <h2 className="mb-3 font-semibold">Runs</h2>
      <FilterBar>
        <SelectFilter
          label="Agent"
          value={filters.agent_name}
          onChange={(value) => setFilter("agent_name", value)}
          options={AGENT_OPTIONS as [string, string][]}
        />
        <SelectFilter
          label="Result"
          value={filters.status}
          onChange={(value) => setFilter("status", value)}
          options={STATUSES}
        />
      </FilterBar>
      <QueryView query={runs}>
        {({ items, total }) =>
          items.length === 0 ? (
            <EmptyState title={isFiltered ? "No runs match" : "The agents have not run yet"}>
              {isFiltered ? "Try another agent or result." : "Runs appear here as enquiries are processed."}
            </EmptyState>
          ) : (
            <>
              <Table
                caption="Agent runs, newest first"
                columns={[
                  { label: "Agent" },
                  { label: "Result" },
                  { label: "Time", numeric: true, wide: true },
                  { label: "Tokens", numeric: true, wide: true },
                  { label: "When", wide: true },
                ]}
                rows={items}
                rowKey={(run) => run.id}
                cells={(run) => [
                  <>
                    <Link
                      to={`/app/history/${run.workflow_run_id}`}
                      className="font-medium text-accent hover:underline"
                    >
                      {agentName(run.agent_name)}
                    </Link>
                    <p className="text-sm break-words text-muted">{run.enquiry_subject}</p>
                  </>,
                  <StatusBadge key="status" group="step" value={run.status} />,
                  formatDuration(run.latency_ms),
                  run.input_tokens === null
                    ? "Not recorded"
                    : formatNumber(run.input_tokens + (run.output_tokens ?? 0)),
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
