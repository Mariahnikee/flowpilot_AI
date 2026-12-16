import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams, useSearchParams } from "react-router";

import { proposalQuery } from "../api/queries";
import type { Proposal } from "../api/types";
import { Notice, QueryView } from "../components/Feedback";
import { PageHeader, Panel } from "../components/Layout";
import { SignOff } from "../components/SignOff";
import { useMe } from "../features/auth/guards";
import { DecisionBar } from "../features/proposals/DecisionBar";
import { DeliveryProblem } from "../features/proposals/DeliveryProblem";
import { EditForm } from "../features/proposals/EditForm";
import { ProposalContent } from "../features/proposals/ProposalContent";
import { signOffSteps } from "../features/proposals/signOffSteps";
import { PROPOSAL_KINDS } from "../lib/labels";

export function ProposalPage() {
  const { proposalId = "" } = useParams();
  const query = useQuery(proposalQuery(proposalId));
  const search = useSearchParams()[0].toString();

  return (
    <>
      <Link
        to={{ pathname: "/app/approvals", search }}
        className="mb-4 inline-block text-accent underline lg:hidden"
      >
        Back to the list
      </Link>
      <QueryView query={query}>
        {(proposal) => <Review key={proposal.id} proposal={proposal} />}
      </QueryView>
    </>
  );
}

function Review({ proposal }: { proposal: Proposal }) {
  const { role } = useMe();
  const canDecide = role !== "member";
  const [isEditing, setIsEditing] = useState(false);
  const isPending = proposal.status === "pending";
  const canEdit = isPending && proposal.kind !== "update_lead_status";

  return (
    <article>
      <PageHeader
        level={2}
        title={PROPOSAL_KINDS[proposal.kind]}
        intro={
          proposal.enquiry && (
            <>
              For{" "}
              <Link to={`/app/enquiries/${proposal.enquiry.id}`} className="text-accent underline">
                {proposal.enquiry.subject}
              </Link>
            </>
          )
        }
      />
      <div className="mb-6 rounded-lg border border-line bg-surface p-5">
        <SignOff steps={signOffSteps(proposal)} />
      </div>
      {proposal.delivery?.delivered_via === "file" && (
        <Notice tone="attention">
          This email was saved to a local folder and did not reach the customer, because real
          sending is turned off.
        </Notice>
      )}
      {proposal.status === "failed" && (
        <DeliveryProblem proposal={proposal} canDecide={canDecide} />
      )}
      {proposal.enquiry && (
        <Panel title="The customer wrote" className="mb-6">
          <p className="max-h-72 overflow-y-auto break-words whitespace-pre-wrap">
            {proposal.enquiry.body}
          </p>
        </Panel>
      )}
      <Panel title={proposal.version > 1 ? "Proposal, edited" : "Proposal"}>
        {isEditing && isPending ? (
          <EditForm proposal={proposal} onClose={() => setIsEditing(false)} />
        ) : (
          <ProposalContent proposal={proposal} />
        )}
        {proposal.rationale && (
          <p className="mt-5 border-t border-line pt-4 text-muted">
            <span className="font-medium text-ink">Why: </span>
            {proposal.rationale}
          </p>
        )}
      </Panel>
      {proposal.decision_note && (
        <p className="mt-4">
          <span className="font-medium">Note: </span>
          {proposal.decision_note}
        </p>
      )}
      {isPending && !isEditing && (
        <DecisionBar
          proposal={proposal}
          canDecide={canDecide}
          onEdit={canEdit ? () => setIsEditing(true) : undefined}
        />
      )}
    </article>
  );
}
