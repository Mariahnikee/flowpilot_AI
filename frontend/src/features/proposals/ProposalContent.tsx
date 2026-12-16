import { useState } from "react";
import { Link } from "react-router";

import type { EmailPayload, Proposal } from "../../api/types";
import { Details } from "../../components/Layout";
import { StatusBadge } from "../../components/StatusBadge";
import { formatDateTime } from "../../lib/format";

export function ProposalContent({ proposal }: { proposal: Proposal }) {
  const [showOriginal, setShowOriginal] = useState(false);
  const content = showOriginal
    ? ({ ...proposal, payload: proposal.original_payload } as Proposal)
    : proposal;
  return (
    <>
      <Content proposal={content} />
      {proposal.version > 1 && (
        <button
          type="button"
          onClick={() => setShowOriginal(!showOriginal)}
          className="mt-4 text-accent underline"
        >
          {showOriginal ? "Show the edited version" : "Show what the agent wrote"}
        </button>
      )}
    </>
  );
}

function Content({ proposal }: { proposal: Proposal }) {
  switch (proposal.kind) {
    case "send_reply":
    case "send_follow_up":
      return <EmailPreview email={proposal.payload} />;
    case "create_follow_up_task":
      return (
        <Details
          items={[
            ["Task", proposal.payload.title],
            ["Due", formatDateTime(proposal.payload.due_at)],
            [
              "Notes",
              <span key="notes" className="whitespace-pre-wrap">
                {proposal.payload.notes || "None"}
              </span>,
            ],
          ]}
        />
      );
    case "update_lead_status":
      return (
        <Details
          items={[
            [
              "Lead",
              <Link
                key="lead"
                to={`/app/leads/${proposal.payload.lead_id}`}
                className="text-accent underline"
              >
                Open lead record
              </Link>,
            ],
            ["From", <StatusBadge key="from" group="lead" value={proposal.payload.from_status} />],
            ["To", <StatusBadge key="to" group="lead" value={proposal.payload.to_status} />],
          ]}
        />
      );
  }
}

function EmailPreview({ email }: { email: EmailPayload }) {
  return (
    <>
      <Details
        items={[
          ["To", email.to_email],
          ["Subject", <span key="subject" className="font-medium">{email.subject}</span>],
        ]}
      />
      <p className="mt-4 max-w-prose border-t border-line pt-4 break-words whitespace-pre-wrap">
        {email.body}
      </p>
    </>
  );
}
