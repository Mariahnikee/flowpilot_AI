import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { apiPost } from "../../api/client";
import { useChange, workerStatusQuery } from "../../api/queries";
import type { Proposal } from "../../api/types";
import { Button } from "../../components/Button";
import { ChangeError } from "../../components/Feedback";
import { TextAreaField } from "../../components/Field";

const APPROVE_LABELS = {
  send_reply: "Approve and send",
  send_follow_up: "Approve and send",
  create_follow_up_task: "Approve and create task",
  update_lead_status: "Approve and update lead",
} as const;

interface DecisionBarProps {
  proposal: Proposal;
  canDecide: boolean;
  onEdit?: () => void;
}

export function DecisionBar({ proposal, canDecide, onEdit }: DecisionBarProps) {
  const [isRejecting, setIsRejecting] = useState(false);
  const { data: worker } = useQuery(workerStatusQuery);
  const decide = useChange(({ action, note }: { action: "approve" | "reject"; note?: string }) =>
    apiPost<Proposal>(`/proposals/${proposal.id}/${action}`, { version: proposal.version, note }),
  );
  const isEmail = proposal.kind === "send_reply" || proposal.kind === "send_follow_up";
  const isOnlySaved = isEmail && worker?.email_backend === "file";
  const approveLabel = isOnlySaved ? "Approve and save" : APPROVE_LABELS[proposal.kind];

  if (isRejecting) {
    return (
      <form
        className="mt-6 space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          const note = String(new FormData(event.currentTarget).get("note") ?? "").trim();
          decide.mutate({ action: "reject", note: note || undefined });
        }}
      >
        <ChangeError error={decide.error} />
        <TextAreaField
          label="Why are you rejecting this? (optional)"
          name="note"
          rows={3}
          maxLength={1000}
          hint="Kept with the proposal. The agents see it if they work on this customer again."
        />
        <div className="flex gap-3">
          <Button type="submit" variant="danger" disabled={decide.isPending}>
            Reject
          </Button>
          <Button variant="secondary" onClick={() => setIsRejecting(false)}>
            Back
          </Button>
        </div>
      </form>
    );
  }

  return (
    <div className="sticky bottom-0 mt-6 border-t border-line bg-canvas py-4">
      <ChangeError error={decide.error} />
      <div className="flex flex-wrap gap-3">
        {canDecide && (
          <Button disabled={decide.isPending} onClick={() => decide.mutate({ action: "approve" })}>
            {decide.isPending ? "Approving…" : approveLabel}
          </Button>
        )}
        {onEdit && (
          <Button variant="secondary" onClick={onEdit} disabled={decide.isPending}>
            Edit
          </Button>
        )}
        {canDecide && (
          <Button variant="danger" onClick={() => setIsRejecting(true)} disabled={decide.isPending}>
            Reject
          </Button>
        )}
      </div>
      {!canDecide && (
        <p className="mt-3 text-muted">Only owners and admins can approve or reject.</p>
      )}
      {canDecide && isOnlySaved && (
        <p className="mt-3 text-muted">
          Real sending is turned off. Approving saves this email to a local folder.
        </p>
      )}
    </div>
  );
}
