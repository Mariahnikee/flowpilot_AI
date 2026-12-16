/** How internal names and states are worded on screen. */

export type Tone = "neutral" | "progress" | "attention" | "success" | "danger";
type Label = readonly [text: string, tone: Tone];

export const LABELS = {
  enquiry: {
    received: ["New", "neutral"],
    processing: ["Processing", "progress"],
    awaiting_approval: ["Needs a decision", "attention"],
    completed: ["Completed", "success"],
    failed: ["Failed", "danger"],
  },
  lead: {
    new: ["New", "neutral"],
    contacted: ["Contacted", "progress"],
    qualified: ["Qualified", "attention"],
    won: ["Won", "success"],
    lost: ["Lost", "neutral"],
  },
  run: {
    queued: ["Waiting", "neutral"],
    running: ["Running", "progress"],
    succeeded: ["Succeeded", "success"],
    failed: ["Failed", "danger"],
  },
  step: {
    running: ["Running", "progress"],
    succeeded: ["Succeeded", "success"],
    failed: ["Failed", "danger"],
    blocked: ["Blocked by a rule", "attention"],
  },
  proposal: {
    pending: ["Needs a decision", "attention"],
    approved: ["Approved, sending", "progress"],
    executed: ["Done", "success"],
    rejected: ["Rejected", "neutral"],
    failed: ["Delivery problem", "danger"],
  },
} as const satisfies Record<string, Record<string, Label>>;

export type LabelGroup = keyof typeof LABELS;

export function labelFor(group: LabelGroup, value: string): Label {
  const labels: Record<string, Label> = LABELS[group];
  return labels[value] ?? [humanise(value), "neutral"];
}

/** "web_form" becomes "Web form". */
export function humanise(value: string): string {
  const text = value.replace(/[._]/g, " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export const PROPOSAL_KINDS = {
  send_reply: "Reply to customer",
  send_follow_up: "Follow-up email",
  create_follow_up_task: "Follow-up task",
  update_lead_status: "Lead status change",
} as const;

const AGENTS: Record<string, string> = {
  orchestrator_agent: "Orchestrator",
  classification_agent: "Classification agent",
  lead_management_agent: "Lead agent",
  response_agent: "Response agent",
  follow_up_agent: "Follow-up agent",
};

export const AGENT_OPTIONS = Object.entries(AGENTS);
export const agentName = (name: string) => AGENTS[name] ?? humanise(name);
