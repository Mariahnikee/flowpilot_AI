import { apiPost } from "../../api/client";
import { useChange } from "../../api/queries";
import type { Proposal } from "../../api/types";
import { Button } from "../../components/Button";
import { ChangeError } from "../../components/Feedback";

type Action = "resend" | "confirm_sent" | "dismiss";

export function DeliveryProblem({
  proposal,
  canDecide,
}: {
  proposal: Proposal;
  canDecide: boolean;
}) {
  const resolve = useChange((action: Action) =>
    apiPost<Proposal>(`/proposals/${proposal.id}/delivery`, { action }),
  );
  const isUncertain = proposal.delivery?.status === "unknown";

  return (
    <section
      aria-labelledby="delivery-problem"
      className="mb-6 rounded-lg border border-danger bg-danger-soft p-5"
    >
      <h2 id="delivery-problem" className="font-semibold">
        {isUncertain ? "This email may or may not have been sent" : "This email was not sent"}
      </h2>
      <p className="mt-1">
        {isUncertain
          ? "The connection broke while it was being sent. Check your mail account's sent folder or logs first, because sending again could reach the customer twice."
          : proposal.error_message}
      </p>
      <div className="mt-4 empty:hidden">
        <ChangeError error={resolve.error} />
      </div>
      {canDecide ? (
        <div className="mt-4 flex flex-wrap gap-3">
          <Button onClick={() => resolve.mutate("resend")} disabled={resolve.isPending}>
            Send again
          </Button>
          {isUncertain && (
            <Button
              variant="secondary"
              onClick={() => resolve.mutate("confirm_sent")}
              disabled={resolve.isPending}
            >
              It was sent
            </Button>
          )}
          <Button
            variant="secondary"
            onClick={() => resolve.mutate("dismiss")}
            disabled={resolve.isPending}
          >
            Close without sending
          </Button>
        </div>
      ) : (
        <p className="mt-3">An owner or admin can sort this out.</p>
      )}
    </section>
  );
}
