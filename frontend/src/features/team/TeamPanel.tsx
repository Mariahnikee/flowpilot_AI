import { useQuery } from "@tanstack/react-query";

import { apiDelete, apiPatch } from "../../api/client";
import { invitationsQuery, membersQuery, useChange } from "../../api/queries";
import type { Member, Role } from "../../api/types";
import { Button } from "../../components/Button";
import { ChangeError, QueryView } from "../../components/Feedback";
import { Panel } from "../../components/Layout";
import { humanise } from "../../lib/labels";
import { formatDateTime } from "../../lib/format";
import { useMe } from "../auth/guards";
import { InviteForm } from "./InviteForm";

/** Matches the rules in backend/app/services/team.py, which are what actually decide. */
export const manageableRoles = (role: Role): Role[] =>
  role === "owner" ? ["member", "admin"] : role === "admin" ? ["member"] : [];

export function TeamPanel() {
  const me = useMe();
  const members = useQuery(membersQuery);
  const roles = manageableRoles(me.role);
  return (
    <Panel title="Team">
      <QueryView query={members}>
        {(items) => (
          <ul className="divide-y divide-line">
            {items.map((member) => (
              <MemberRow
                key={member.id}
                member={member}
                isMe={member.id === me.user.id}
                roles={member.id === me.user.id ? [] : roles}
              />
            ))}
          </ul>
        )}
      </QueryView>
      {roles.length > 0 && (
        <div className="mt-5 border-t border-line pt-5">
          <InviteForm roles={roles} />
          <Invitations roles={roles} />
        </div>
      )}
    </Panel>
  );
}

function MemberRow({ member, isMe, roles }: { member: Member; isMe: boolean; roles: Role[] }) {
  const change = useChange((body: { role?: Role; is_active?: boolean }) =>
    apiPatch<Member>(`/workspace/members/${member.id}`, body),
  );
  const canManage = roles.includes(member.role);
  return (
    <li className="py-4 first:pt-0">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <p className="font-medium break-words">
            {member.full_name}
            {isMe && <span className="font-normal text-muted"> (you)</span>}
          </p>
          <p className="text-sm break-all text-muted">{member.email}</p>
          {!member.is_active && <p className="text-sm text-danger">Access turned off</p>}
        </div>
        {canManage ? (
          <div className="flex flex-wrap items-center gap-3">
            {roles.length > 1 && (
              <select
                aria-label={`Role of ${member.full_name}`}
                value={member.role}
                disabled={change.isPending}
                onChange={(event) => change.mutate({ role: event.target.value as Role })}
                className="min-h-10 rounded-md border border-field bg-surface px-3"
              >
                {roles.map((role) => (
                  <option key={role} value={role}>
                    {humanise(role)}
                  </option>
                ))}
              </select>
            )}
            <Button
              variant="secondary"
              disabled={change.isPending}
              onClick={() => change.mutate({ is_active: !member.is_active })}
            >
              {member.is_active ? "Turn off access" : "Turn on access"}
            </Button>
          </div>
        ) : (
          <span className="text-muted">{humanise(member.role)}</span>
        )}
      </div>
      <div className="mt-3 empty:hidden">
        <ChangeError error={change.error} />
      </div>
    </li>
  );
}

function Invitations({ roles }: { roles: Role[] }) {
  const query = useQuery(invitationsQuery);
  const cancel = useChange((id: string) => apiDelete(`/workspace/invitations/${id}`));
  if (query.isError) return <ChangeError error={query.error} />;
  if (!query.data?.length) return null;
  return (
    <div className="mt-6">
      <h3 className="font-medium">Invited, not joined yet</h3>
      <div className="mt-3 empty:hidden">
        <ChangeError error={cancel.error} />
      </div>
      <ul className="mt-2 divide-y divide-line">
        {query.data.map((invitation) => (
          <li key={invitation.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
            <div className="min-w-0">
              <p className="break-all">{invitation.email}</p>
              <p className="text-sm text-muted">
                {humanise(invitation.role)}, link works until {formatDateTime(invitation.expires_at)}
              </p>
            </div>
            {roles.includes(invitation.role) && (
              <Button
                variant="secondary"
                aria-label={`Cancel invitation for ${invitation.email}`}
                disabled={cancel.isPending}
                onClick={() => cancel.mutate(invitation.id)}
              >
                Cancel
              </Button>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}
