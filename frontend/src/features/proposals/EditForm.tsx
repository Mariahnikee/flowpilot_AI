import { useState } from "react";

import { apiPatch } from "../../api/client";
import { useChange } from "../../api/queries";
import type { Proposal } from "../../api/types";
import { Button } from "../../components/Button";
import { ChangeError } from "../../components/Feedback";
import { Field, TextAreaField } from "../../components/Field";
import { toLocalInput } from "../../lib/format";

export function EditForm({ proposal, onClose }: { proposal: Proposal; onClose: () => void }) {
  // The version this person started from. If someone else edits meanwhile, saving is refused
  // instead of silently replacing their work.
  const [version] = useState(proposal.version);
  const save = useChange((changes: Record<string, string>) =>
    apiPatch<Proposal>(`/proposals/${proposal.id}`, { version, changes }),
  );

  return (
    <form
      className="space-y-5"
      onSubmit={(event) => {
        event.preventDefault();
        const changes: Record<string, string> = {};
        for (const [key, value] of new FormData(event.currentTarget)) changes[key] = String(value);
        if (changes.due_at) changes.due_at = new Date(changes.due_at).toISOString();
        save.mutate(changes, { onSuccess: onClose });
      }}
    >
      <ChangeError error={save.error} />
      <Inputs proposal={proposal} />
      <div className="flex gap-3">
        <Button type="submit" disabled={save.isPending}>
          {save.isPending ? "Saving…" : "Save changes"}
        </Button>
        <Button variant="secondary" onClick={onClose}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

function Inputs({ proposal }: { proposal: Proposal }) {
  switch (proposal.kind) {
    case "send_reply":
    case "send_follow_up":
      return (
        <>
          <Field
            label="Subject"
            name="subject"
            required
            maxLength={200}
            defaultValue={proposal.payload.subject}
          />
          <TextAreaField
            label="Message"
            name="body"
            required
            rows={12}
            maxLength={5000}
            hint={`Goes to ${proposal.payload.to_email}. The recipient cannot be changed.`}
            defaultValue={proposal.payload.body}
          />
        </>
      );
    case "create_follow_up_task":
      return (
        <>
          <Field
            label="Task"
            name="title"
            required
            maxLength={200}
            defaultValue={proposal.payload.title}
          />
          <Field
            label="Due"
            name="due_at"
            type="datetime-local"
            required
            defaultValue={toLocalInput(proposal.payload.due_at)}
          />
          <TextAreaField
            label="Notes"
            name="notes"
            maxLength={2000}
            defaultValue={proposal.payload.notes}
          />
        </>
      );
    case "update_lead_status":
      return null; // Approved or rejected as it is.
  }
}
