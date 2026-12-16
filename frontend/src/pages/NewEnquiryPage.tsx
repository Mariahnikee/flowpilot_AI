import { useNavigate } from "react-router";

import { apiPost } from "../api/client";
import { useChange } from "../api/queries";
import type { Enquiry } from "../api/types";
import { Button, ButtonLink } from "../components/Button";
import { ChangeError } from "../components/Feedback";
import { Field, SelectField, TextAreaField } from "../components/Field";
import { PageHeader } from "../components/Layout";
import { fieldErrors } from "../features/auth/fieldErrors";

const CHANNELS = [
  ["email", "Email"],
  ["web_form", "Web form"],
  ["phone", "Phone"],
  ["other", "Other"],
] as const;

export function NewEnquiryPage() {
  const navigate = useNavigate();
  const create = useChange((body: Record<string, unknown>) => apiPost<Enquiry>("/enquiries", body));
  const errors = fieldErrors(create.error);

  return (
    <div className="max-w-2xl">
      <PageHeader
        title="Add an enquiry"
        intro="It joins the agents' queue as soon as you save."
      />
      {Object.keys(errors).length === 0 && <ChangeError error={create.error} />}
      <form
        className="space-y-5"
        onSubmit={(event) => {
          event.preventDefault();
          const values = [...new FormData(event.currentTarget)].map(
            // An empty optional field means "unknown", which the API expects as null.
            ([key, value]) => [key, String(value).trim() || null],
          );
          create.mutate(Object.fromEntries(values) as Record<string, unknown>, {
            onSuccess: (enquiry) => void navigate(`/app/enquiries/${enquiry.id}`),
          });
        }}
      >
        <Field label="Subject" name="subject" required maxLength={200} error={errors.subject} />
        <TextAreaField
          label="Message"
          name="body"
          required
          rows={8}
          maxLength={10_000}
          hint="Paste what the customer wrote, or note what they said on the phone."
          error={errors.body}
        />
        <SelectField
          label="How it arrived"
          name="channel"
          options={CHANNELS}
          error={errors.channel}
        />
        <fieldset className="space-y-5 border-t border-line pt-5">
          <legend className="float-left mb-3 w-full font-semibold">Customer, if known</legend>
          <Field
            label="Name"
            name="customer_name"
            maxLength={120}
            autoComplete="off"
            error={errors.customer_name}
          />
          <Field
            label="Email"
            name="customer_email"
            type="email"
            autoComplete="off"
            hint="Needed to reply. The agents also look for one in the message."
            error={errors.customer_email}
          />
          <Field
            label="Phone"
            name="customer_phone"
            type="tel"
            autoComplete="off"
            error={errors.customer_phone}
          />
        </fieldset>
        <div className="flex gap-3">
          <Button type="submit" disabled={create.isPending}>
            {create.isPending ? "Saving…" : "Save enquiry"}
          </Button>
          <ButtonLink to="/app/enquiries" variant="secondary">
            Cancel
          </ButtonLink>
        </div>
      </form>
    </div>
  );
}
