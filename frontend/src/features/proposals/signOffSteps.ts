import type { Proposal } from "../../api/types";
import type { SignOffStep } from "../../components/SignOff";
import { agentName } from "../../lib/labels";

export function signOffSteps(proposal: Proposal): SignOffStep[] {
  const { status, delivery } = proposal;
  const drafted: SignOffStep = {
    action: "Proposed",
    by: agentName(proposal.proposed_by),
    at: proposal.created_at,
    state: "done",
  };
  const decision = { by: proposal.decided_by_name, at: proposal.decided_at };
  if (status === "pending") return [drafted, { action: "Waiting for a decision", state: "waiting" }];
  if (status === "rejected") return [drafted, { action: "Rejected", ...decision, state: "done" }];

  return [drafted, { action: "Approved", ...decision, state: "done" }, outcome()];

  function outcome(): SignOffStep {
    if (status === "failed") {
      const action = delivery?.status === "unknown" ? "May not have been sent" : "Not sent";
      return { action, state: "problem" };
    }
    if (status === "approved") {
      const isRetrying = (delivery?.attempts ?? 0) > 0 && delivery?.status === "queued";
      return { action: isRetrying ? "Trying again soon" : "Waiting to be sent", state: "waiting" };
    }
    const at = proposal.executed_at;
    if (!delivery) return { action: "Carried out", at, state: "done" };
    if (delivery.delivered_via === "file") return { action: "Saved locally", at, state: "done" };
    if (delivery.delivered_via === "confirmed_by_person") {
      return { action: "Confirmed as sent", at, state: "done" };
    }
    return { action: "Sent", at, state: "done" };
  }
}
