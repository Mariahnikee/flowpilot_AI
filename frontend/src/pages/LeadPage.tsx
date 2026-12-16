import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router";

import { apiPatch } from "../api/client";
import { enquiriesQuery, leadQuery, tasksQuery, useChange } from "../api/queries";
import type { Lead } from "../api/types";
import { Button } from "../components/Button";
import { ChangeError, EmptyState, QueryView } from "../components/Feedback";
import { Field, SelectField, TextAreaField } from "../components/Field";
import { Details, PageHeader, Panel } from "../components/Layout";
import { StatusBadge } from "../components/StatusBadge";
import { When } from "../components/When";
import { TaskList } from "../features/tasks/TaskList";
import { LABELS } from "../lib/labels";

const STATUSES = Object.entries(LABELS.lead).map(([value, [text]]) => [value, text] as const);

export function LeadPage() {
  const { leadId = "" } = useParams();
  const query = useQuery(leadQuery(leadId));
  return <QueryView query={query}>{(lead) => <LeadDetails key={lead.id} lead={lead} />}</QueryView>;
}

function LeadDetails({ lead }: { lead: Lead }) {
  const [isEditing, setIsEditing] = useState(false);
  const enquiries = useQuery(enquiriesQuery({ lead_id: lead.id }));
  const tasks = useQuery(tasksQuery({ lead_id: lead.id }));

  return (
    <>
      <PageHeader
        title={lead.full_name}
        intro={<StatusBadge group="lead" value={lead.status} />}
      />
      <div className="grid items-start gap-6 lg:grid-cols-[3fr_2fr]">
        <Panel
          title="Details"
          action={
            !isEditing && (
              <Button variant="secondary" onClick={() => setIsEditing(true)}>
                Edit
              </Button>
            )
          }
        >
          {isEditing ? (
            <LeadForm lead={lead} onClose={() => setIsEditing(false)} />
          ) : (
            <Details
              items={[
                ["Email", lead.email ?? "Unknown"],
                ["Phone", lead.phone ?? "Unknown"],
                ["Company", lead.company ?? "Not set"],
                ["Added", <When key="added" at={lead.created_at} />],
                ["Last changed", <When key="changed" at={lead.updated_at} />],
                [
                  "Notes",
                  <span key="notes" className="whitespace-pre-wrap">
                    {lead.notes || "None"}
                  </span>,
                ],
              ]}
            />
          )}
        </Panel>
        <div className="space-y-6">
          <Panel title="Enquiries">
            <QueryView query={enquiries}>
              {({ items }) =>
                items.length === 0 ? (
                  <EmptyState title="No linked enquiries" />
                ) : (
                  <ul className="space-y-3">
                    {items.map((enquiry) => (
                      <li key={enquiry.id}>
                        <Link
                          to={`/app/enquiries/${enquiry.id}`}
                          className="font-medium break-words text-accent hover:underline"
                        >
                          {enquiry.subject}
                        </Link>
                        <p className="text-sm">
                          <StatusBadge group="enquiry" value={enquiry.status} />
                        </p>
                      </li>
                    ))}
                  </ul>
                )
              }
            </QueryView>
          </Panel>
          {tasks.data && tasks.data.items.length > 0 && (
            <Panel title="Follow-up tasks">
              <TaskList tasks={tasks.data.items} />
            </Panel>
          )}
        </div>
      </div>
    </>
  );
}

function LeadForm({ lead, onClose }: { lead: Lead; onClose: () => void }) {
  const save = useChange((changes: Record<string, string | null>) =>
    apiPatch<Lead>(`/leads/${lead.id}`, changes),
  );
  return (
    <form
      className="space-y-5"
      onSubmit={(event) => {
        event.preventDefault();
        const values = new FormData(event.currentTarget);
        const text = (name: string) => String(values.get(name) ?? "").trim();
        save.mutate(
          {
            full_name: text("full_name"),
            company: text("company") || null,
            status: text("status"),
            notes: text("notes"),
          },
          { onSuccess: onClose },
        );
      }}
    >
      <ChangeError error={save.error} />
      <Field label="Name" name="full_name" required maxLength={120} defaultValue={lead.full_name} />
      <Field label="Company" name="company" maxLength={120} defaultValue={lead.company ?? ""} />
      <SelectField label="Status" name="status" options={STATUSES} defaultValue={lead.status} />
      <TextAreaField label="Notes" name="notes" maxLength={10_000} defaultValue={lead.notes} />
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
