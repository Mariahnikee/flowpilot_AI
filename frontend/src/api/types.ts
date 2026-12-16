/** Shapes returned by the API. They mirror backend/app/schemas. */

export interface Page<T> {
  items: T[];
  total: number;
}

export type Role = "owner" | "admin" | "member";
export type Level = "low" | "medium" | "high";
export type EnquiryStatus =
  | "received"
  | "processing"
  | "awaiting_approval"
  | "completed"
  | "failed";
export type LeadStatus = "new" | "contacted" | "qualified" | "won" | "lost";
export type RunStatus = "queued" | "running" | "succeeded" | "failed";
export type StepStatus = "running" | "succeeded" | "failed" | "blocked";
export type ProposalStatus = "pending" | "rejected" | "approved" | "executed" | "failed";
export type DeliveryStatus = "queued" | "sending" | "sent" | "failed" | "unknown";

export interface Enquiry {
  id: string;
  channel: "email" | "web_form" | "phone" | "other";
  status: EnquiryStatus;
  subject: string;
  body: string;
  customer_name: string | null;
  customer_email: string | null;
  customer_phone: string | null;
  lead_id: string | null;
  category: string | null;
  intent: string | null;
  urgency: Level | null;
  priority: Level | null;
  created_at: string;
}

export interface Lead {
  id: string;
  full_name: string;
  email: string | null;
  phone: string | null;
  company: string | null;
  status: LeadStatus;
  notes: string;
  created_at: string;
  updated_at: string;
}

export interface Task {
  id: string;
  enquiry_id: string | null;
  lead_id: string | null;
  title: string;
  notes: string;
  due_at: string;
  status: "open" | "done";
}

export interface EmailPayload {
  to_email: string;
  subject: string;
  body: string;
}

export interface TaskPayload {
  title: string;
  notes: string;
  due_at: string;
}

export interface LeadStatusPayload {
  lead_id: string;
  from_status: LeadStatus;
  to_status: LeadStatus;
}

interface ProposalBase {
  id: string;
  status: ProposalStatus;
  proposed_by: string;
  rationale: string;
  version: number;
  created_at: string;
  decided_at: string | null;
  decided_by_name: string | null;
  decision_note: string | null;
  executed_at: string | null;
  error_message: string | null;
  enquiry: { id: string; subject: string; body: string; customer_name: string | null } | null;
  delivery: {
    status: DeliveryStatus;
    attempts: number;
    sent_at: string | null;
    delivered_via: string | null;
    error_message: string | null;
  } | null;
}

type ProposalOf<Kind, Payload> = ProposalBase & {
  kind: Kind;
  payload: Payload;
  original_payload: Payload;
};

export type Proposal =
  | ProposalOf<"send_reply" | "send_follow_up", EmailPayload>
  | ProposalOf<"create_follow_up_task", TaskPayload>
  | ProposalOf<"update_lead_status", LeadStatusPayload>;

export interface WorkflowRun {
  id: string;
  enquiry_id: string;
  enquiry_subject: string;
  kind: "enquiry" | "follow_up";
  status: RunStatus;
  attempts: number;
  error_code: string | null;
  error_message: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface ToolCall {
  id: string;
  tool_name: string;
  status: StepStatus;
  arguments: Record<string, unknown>;
  result: Record<string, unknown> | null;
  error_message: string | null;
  latency_ms: number | null;
}

export interface AgentRun {
  id: string;
  workflow_run_id: string;
  agent_name: string;
  model: string;
  status: StepStatus;
  output: Record<string, unknown> | null;
  error_message: string | null;
  input_tokens: number | null;
  output_tokens: number | null;
  latency_ms: number | null;
  created_at: string;
  enquiry_id: string | null;
  enquiry_subject: string | null;
  tool_calls: ToolCall[];
}

export interface WorkflowRunDetails extends WorkflowRun {
  agent_runs: AgentRun[];
}

export interface AgentSummary {
  agent_name: string;
  runs: number;
  succeeded: number;
  failed: number;
  average_latency_ms: number | null;
  input_tokens: number;
  output_tokens: number;
}

export interface AuditEvent {
  id: string;
  actor_type: "user" | "agent" | "system";
  actor_name: string;
  action: string;
  entity_type: string;
  entity_id: string;
  data: Record<string, unknown>;
  created_at: string;
}

export interface Overview {
  total_enquiries: number;
  processed_enquiries: number;
  pending_approvals: number;
  delivery_problems: number;
  active_workflows: number;
  succeeded_workflows: number;
  failed_workflows: number;
  success_rate: number | null;
  overdue: Enquiry[];
}

export interface WorkerStatus {
  is_online: boolean;
  email_backend: string | null;
  ai_model: string | null;
}

export interface Workspace {
  id: string;
  name: string;
  business_instructions: string;
}

export interface Member {
  id: string;
  email: string;
  full_name: string;
  role: Role;
  is_active: boolean;
}

export interface Invitation {
  id: string;
  email: string;
  role: Role;
  expires_at: string;
}
