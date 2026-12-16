import { useState } from "react";

import { apiPost } from "../../api/client";
import { useChange } from "../../api/queries";
import type { Invitation, Role } from "../../api/types";
import { Button } from "../../components/Button";
import { ChangeError } from "../../components/Feedback";
import { Field, SelectField } from "../../components/Field";
import { humanise } from "../../lib/labels";

export function InviteForm({ roles }: { roles: Role[] }) {
  const invite = useChange((body: { email: string; role: string }) =>
    apiPost<Invitation & { token: string }>("/workspace/invitations", body),
  );
  return (
    <>
      <h3 className="font-medium">Invite someone</h3>
      <form
        className="mt-3 space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          const form = event.currentTarget;
          const values = new FormData(form);
          invite.mutate(
            { email: String(values.get("email")), role: String(values.get("role")) },
            { onSuccess: () => form.reset() },
          );
        }}
      >
        <ChangeError error={invite.error} />
        <div className="grid gap-4 sm:grid-cols-[1fr_10rem]">
          <Field label="Their email" name="email" type="email" required autoComplete="off" />
          <SelectField
            label="Role"
            name="role"
            options={roles.map((role) => [role, humanise(role)] as const)}
          />
        </div>
        <Button type="submit" variant="secondary" disabled={invite.isPending}>
          {invite.isPending ? "Creating…" : "Create invitation link"}
        </Button>
      </form>
      {invite.data && <InviteLink invitation={invite.data} />}
    </>
  );
}

function InviteLink({ invitation }: { invitation: Invitation & { token: string } }) {
  const [copied, setCopied] = useState<"yes" | "failed" | null>(null);
  // After "#", so browsers never send the secret part to a server or in a Referer header.
  const link = `${window.location.origin}/join#${invitation.token}`;

  async function copy() {
    try {
      await navigator.clipboard.writeText(link);
      setCopied("yes");
    } catch {
      setCopied("failed");
    }
  }

  return (
    <div className="mt-4 rounded-md border border-line bg-accent-soft p-4">
      <p>
        Send this link to <strong>{invitation.email}</strong> yourself. It is not emailed, works
        once, and is shown only now.
      </p>
      <div className="mt-3 flex flex-wrap gap-3">
        <input
          readOnly
          aria-label="Invitation link"
          value={link}
          onFocus={(event) => event.target.select()}
          className="min-h-10 min-w-0 flex-1 rounded-md border border-field bg-surface px-3"
        />
        <Button onClick={() => void copy()}>Copy link</Button>
      </div>
      <p role="status" className="mt-2 text-sm">
        {copied === "yes" && "Copied"}
        {copied === "failed" && "Could not copy. Select the link and copy it yourself."}
      </p>
    </div>
  );
}
