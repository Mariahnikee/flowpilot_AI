import {
  keepPreviousData,
  queryOptions,
  useMutation,
  useQueryClient,
} from "@tanstack/react-query";

import { apiFetch, queryString } from "./client";
import type {
  AgentRun,
  AgentSummary,
  AuditEvent,
  Enquiry,
  Invitation,
  Lead,
  Member,
  Overview,
  Page,
  Proposal,
  Task,
  WorkerStatus,
  WorkflowRun,
  WorkflowRunDetails,
  Workspace,
} from "./types";

export const PAGE_SIZE = 25;
/** The worker changes data in the background, so lists look again while they are open. */
const REFRESH_MS = 10_000;

type Params = Record<string, string | number | undefined>;

function list<T>(path: string, params: Params) {
  const url = path + queryString(params);
  return queryOptions({
    queryKey: [path, params],
    queryFn: ({ signal }) => apiFetch<Page<T>>(url, { signal }),
    refetchInterval: REFRESH_MS,
    placeholderData: keepPreviousData, // Keeps the old page visible while the next loads.
  });
}

function one<T>(path: string, refetchInterval: number | false = false) {
  return queryOptions({
    queryKey: [path],
    queryFn: ({ signal }) => apiFetch<T>(path, { signal }),
    refetchInterval,
  });
}

export const overviewQuery = one<Overview>("/overview", REFRESH_MS);
export const workerStatusQuery = one<WorkerStatus>("/worker-status", REFRESH_MS);

export const enquiriesQuery = (params: Params) => list<Enquiry>("/enquiries", params);
export const enquiryQuery = (id: string) => one<Enquiry>(`/enquiries/${id}`, REFRESH_MS);

export const leadsQuery = (params: Params) => list<Lead>("/leads", params);
export const leadQuery = (id: string) => one<Lead>(`/leads/${id}`);
export const tasksQuery = (params: Params) => list<Task>("/tasks", params);

export const proposalsQuery = (params: Params) => list<Proposal>("/proposals", params);
export const proposalQuery = (id: string) => one<Proposal>(`/proposals/${id}`, REFRESH_MS);

export const runsQuery = (params: Params) => list<WorkflowRun>("/workflow-runs", params);
export const runQuery = (id: string) => one<WorkflowRunDetails>(`/workflow-runs/${id}`, REFRESH_MS);
export const agentRunsQuery = (params: Params) => list<AgentRun>("/agent-runs", params);
export const agentSummaryQuery = one<AgentSummary[]>("/agent-summary", REFRESH_MS);
export const auditQuery = (params: Params) => list<AuditEvent>("/audit-events", params);

export const workspaceQuery = one<Workspace>("/workspace");
export const membersQuery = one<Member[]>("/workspace/members");
export const invitationsQuery = one<Invitation[]>("/workspace/invitations");

/**
 * A change that can affect several screens: approving a reply changes the proposal, the
 * enquiry, the counts and the audit trail. Everything is reloaded, even after an error,
 * because "someone else already decided" means this screen is out of date.
 */
export function useChange<Input, Output>(change: (input: Input) => Promise<Output>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: change,
    onSettled: () =>
      queryClient.invalidateQueries({ predicate: ({ queryKey }) => queryKey[0] !== "me" }),
  });
}
