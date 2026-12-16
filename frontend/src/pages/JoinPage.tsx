import { useQuery } from "@tanstack/react-query";
import { Link, useLocation, useNavigate } from "react-router";

import { apiPost } from "../api/client";
import { Field } from "../components/Field";
import { LoadError } from "../components/LoadError";
import { usePageTitle } from "../components/Layout";
import { ApiError } from "../api/client";
import { meQuery, useAcceptInvitation } from "../features/auth/api";
import { AuthForm } from "../features/auth/AuthForm";
import { fieldErrors } from "../features/auth/fieldErrors";

interface InvitationDetails {
  email: string;
  workspace_name: string;
}

export function JoinPage() {
  usePageTitle("Join a workspace");
  const token = useLocation().hash.slice(1);
  const { data: me } = useQuery(meQuery);
  const invitation = useQuery({
    queryKey: ["invitation", token],
    queryFn: () => apiPost<InvitationDetails>("/auth/invitation", { token }),
    enabled: token.length >= 20,
    staleTime: Infinity,
  });

  if (me) {
    return (
      <Message title="You are already signed in">
        Sign out first to accept this invitation as someone else, or{" "}
        <Link to="/app" className="text-accent underline">
          go to {me.workspace.name}
        </Link>
        .
      </Message>
    );
  }
  const isInvalid =
    token.length < 20 ||
    (invitation.error instanceof ApiError && [404, 422].includes(invitation.error.status));
  if (isInvalid) {
    return (
      <Message title="This invitation does not work">
        It may have expired, been cancelled or been used already. Ask the person who invited you
        for a new link.
      </Message>
    );
  }
  if (invitation.error) {
    return <LoadError error={invitation.error} onRetry={() => void invitation.refetch()} />;
  }
  if (!invitation.data) return <p role="status">Checking your invitation…</p>;
  return <JoinForm token={token} invitation={invitation.data} />;
}

function JoinForm({ token, invitation }: { token: string; invitation: InvitationDetails }) {
  const navigate = useNavigate();
  const accept = useAcceptInvitation();
  const errors = fieldErrors(accept.error);
  return (
    <AuthForm
      title={`Join ${invitation.workspace_name}`}
      submitLabel="Join workspace"
      isPending={accept.isPending}
      error={accept.error}
      onSubmit={({ full_name = "", password = "" }) =>
        accept.mutate(
          { token, full_name, password },
          { onSuccess: () => void navigate("/app", { replace: true }) },
        )
      }
      footer="You can sign in with this email and password from now on."
    >
      <Field label="Email" type="email" value={invitation.email} readOnly autoComplete="username" />
      <Field
        label="Your name"
        name="full_name"
        autoComplete="name"
        required
        maxLength={120}
        error={errors.full_name}
      />
      <Field
        label="Password"
        name="password"
        type="password"
        autoComplete="new-password"
        required
        minLength={12}
        maxLength={128}
        hint="At least 12 characters. A few random words work well."
        error={errors.password}
      />
    </AuthForm>
  );
}

function Message({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="mx-auto max-w-md">
      <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
      <p className="mt-3 text-muted">{children}</p>
    </div>
  );
}
