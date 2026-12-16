import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router";

import { runQuery } from "../api/queries";
import type { AgentRun, ToolCall, WorkflowRunDetails } from "../api/types";
import { EmptyState, Notice, QueryView } from "../components/Feedback";
import { PageHeader } from "../components/Layout";
import { StatusBadge } from "../components/StatusBadge";
import { When } from "../components/When";
import { formatDuration, formatNumber } from "../lib/format";
import { agentName, humanise } from "../lib/labels";

export function RunPage() {
  const { runId = "" } = useParams();
  const query = useQuery(runQuery(runId));
  return <QueryView query={query}>{(run) => <Run run={run} />}</QueryView>;
}

function Run({ run }: { run: WorkflowRunDetails }) {
  return (
    <>
      <PageHeader
        title={run.kind === "follow_up" ? "Follow-up check" : "Workflow run"}
        intro={
          <>
            <Link to={`/app/enquiries/${run.enquiry_id}`} className="text-accent underline">
              {run.enquiry_subject}
            </Link>
            <span className="mt-1 flex flex-wrap items-center gap-x-4">
              <StatusBadge group="run" value={run.status} />
              <span>
                Added <When at={run.created_at} />
              </span>
              <span>
                {run.attempts === 1 ? "1 attempt" : `${run.attempts} attempts`}
              </span>
            </span>
          </>
        }
      />
      {run.error_message && (
        <Notice tone={run.status === "failed" ? "danger" : "attention"}>
          {run.status === "queued" ? "It will be tried again. " : ""}
          {run.error_message}
        </Notice>
      )}
      {run.agent_runs.length === 0 ? (
        <EmptyState title="No agent has started yet">
          The steps appear here as they happen.
        </EmptyState>
      ) : (
        <ol className="space-y-4">
          {run.agent_runs.map((agentRun) => (
            <AgentStep key={agentRun.id} run={agentRun} />
          ))}
        </ol>
      )}
    </>
  );
}

function AgentStep({ run }: { run: AgentRun }) {
  const summary = run.output?.summary ?? run.output?.intent;
  return (
    <li className="rounded-lg border border-line bg-surface p-5">
      <div className="flex flex-wrap items-center justify-between gap-x-4">
        <h2 className="font-semibold">{agentName(run.agent_name)}</h2>
        <StatusBadge group="step" value={run.status} />
      </div>
      <p className="text-sm text-muted">
        {run.model}, {formatDuration(run.latency_ms)}
        {run.input_tokens !== null &&
          `, ${formatNumber(run.input_tokens)} tokens in, ${formatNumber(run.output_tokens ?? 0)} out`}
      </p>
      {typeof summary === "string" && <p className="mt-3 break-words">{summary}</p>}
      {run.error_message && (
        <p className="mt-3 break-words text-danger">{run.error_message}</p>
      )}
      {run.tool_calls.length > 0 && (
        <ul className="mt-4 divide-y divide-line border-t border-line">
          {run.tool_calls.map((call) => (
            <ToolStep key={call.id} call={call} />
          ))}
        </ul>
      )}
    </li>
  );
}

function ToolStep({ call }: { call: ToolCall }) {
  return (
    <li>
      <details className="group py-2">
        <summary className="flex min-h-8 cursor-pointer flex-wrap items-center justify-between gap-x-4">
          <span>{humanise(call.tool_name)}</span>
          <span className="flex items-center gap-4">
            <StatusBadge group="step" value={call.status} />
            <span className="text-sm text-muted">{formatDuration(call.latency_ms)}</span>
          </span>
        </summary>
        {call.error_message && <p className="mt-2 break-words text-danger">{call.error_message}</p>}
        <Json title="Arguments" value={call.arguments} />
        {call.result && <Json title="Result" value={call.result} />}
      </details>
    </li>
  );
}

function Json({ title, value }: { title: string; value: Record<string, unknown> }) {
  return (
    <>
      <p className="mt-3 text-sm text-muted">{title}</p>
      <pre className="mt-1 max-h-72 overflow-auto rounded-md bg-canvas p-3 text-sm break-words whitespace-pre-wrap">
        {JSON.stringify(value, null, 2)}
      </pre>
    </>
  );
}
