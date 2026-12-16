import { useQuery, useQueryClient } from "@tanstack/react-query";

import { apiPatch } from "../api/client";
import { useChange, workerStatusQuery, workspaceQuery } from "../api/queries";
import type { WorkerStatus, Workspace } from "../api/types";
import { Button } from "../components/Button";
import { ChangeError, QueryView } from "../components/Feedback";
import { Field, TextAreaField } from "../components/Field";
import { Details, PageHeader, Panel } from "../components/Layout";
import { meQuery } from "../features/auth/api";
import { useMe } from "../features/auth/guards";
import { TeamPanel } from "../features/team/TeamPanel";

export function SettingsPage() {
  const me = useMe();
  const workspace = useQuery(workspaceQuery);
  const worker = useQuery(workerStatusQuery);

  return (
    <>
      <PageHeader title="Settings" />
      <div className="max-w-3xl space-y-6">
        <Panel title="Business">
          <QueryView query={workspace}>
            {(data) => <WorkspaceForm workspace={data} canEdit={me.role !== "member"} />}
          </QueryView>
        </Panel>
        <TeamPanel />
        <Panel title="System">
          <QueryView query={worker}>{(data) => <Details items={describe(data)} />}</QueryView>
        </Panel>
      </div>
    </>
  );
}

const EMAIL_MODES: Record<string, string> = {
  file: "Saved to a local folder. Nothing reaches customers.",
  smtp: "Sent to customers through your mail server.",
};

function describe(worker: WorkerStatus): [string, string][] {
  if (!worker.is_online) return [["Worker", "Not running"]];
  return [
    ["Worker", "Running"],
    ["Agents", worker.ai_model ? `On, using ${worker.ai_model}` : "Off: no AI key is set"],
    ["Approved emails", EMAIL_MODES[worker.email_backend ?? ""] ?? "Unknown"],
  ];
}

function WorkspaceForm({ workspace, canEdit }: { workspace: Workspace; canEdit: boolean }) {
  const queryClient = useQueryClient();
  const save = useChange((changes: Record<string, string>) =>
    apiPatch<Workspace>("/workspace", changes),
  );
  return (
    <form
      className="space-y-5"
      onSubmit={(event) => {
        event.preventDefault();
        const values = new FormData(event.currentTarget);
        save.mutate(
          {
            name: String(values.get("name")),
            business_instructions: String(values.get("business_instructions")),
          },
          // The sidebar shows the name from the signed-in person's details.
          { onSuccess: () => queryClient.invalidateQueries({ queryKey: meQuery.queryKey }) },
        );
      }}
    >
      <ChangeError error={save.error} />
      <Field
        label="Business name"
        name="name"
        required
        maxLength={120}
        disabled={!canEdit}
        defaultValue={workspace.name}
      />
      <TextAreaField
        label="Instructions for the agents"
        name="business_instructions"
        rows={10}
        maxLength={8000}
        disabled={!canEdit}
        defaultValue={workspace.business_instructions}
        hint="What you do, your hours, your tone, and any prices or links that replies may use. The agents may not use a price or link that is missing here."
      />
      {canEdit ? (
        <div className="flex items-center gap-4">
          <Button type="submit" disabled={save.isPending}>
            {save.isPending ? "Saving…" : "Save changes"}
          </Button>
          <span role="status" className="text-success">
            {save.isSuccess && "Saved"}
          </span>
        </div>
      ) : (
        <p className="text-muted">Only owners and admins can change this.</p>
      )}
    </form>
  );
}
