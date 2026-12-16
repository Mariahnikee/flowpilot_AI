import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";

import type { Proposal } from "../../api/types";
import { fakeApi, renderAt, requestBody, signedIn } from "../../test/app";

const proposal: Proposal = {
  id: "p1",
  kind: "send_reply",
  status: "pending",
  proposed_by: "response_agent",
  rationale: "They asked how design works.",
  payload: { to_email: "dan@example.com", subject: "Your kitchen", body: "Hi Dan, thanks." },
  original_payload: { to_email: "dan@example.com", subject: "Your kitchen", body: "Hi Dan." },
  version: 2,
  created_at: "2026-12-13T09:00:00Z",
  decided_at: null,
  decided_by_name: null,
  decision_note: null,
  executed_at: null,
  error_message: null,
  enquiry: { id: "e1", subject: "New kitchen", body: "How does it work?", customer_name: "Dan" },
  delivery: null,
};

const LIST = "GET /api/proposals?status=pending&limit=25&offset=0";
const ONE = "GET /api/proposals/p1";
const page = { items: [proposal], total: 1 };
const loaded = { ...signedIn(), [LIST]: [200, page], [ONE]: [200, proposal] } as const;

test("approving sends the version on screen, then shows who approved it", async () => {
  const api = fakeApi({ ...loaded, "POST /api/proposals/p1/approve": [200, proposal] });
  renderAt("/app/approvals/p1");
  expect(await screen.findByText("Hi Dan, thanks.")).toBeInTheDocument();
  expect(screen.getByText("How does it work?")).toBeInTheDocument();
  expect(screen.getByText("dan@example.com")).toBeInTheDocument();

  const approved = {
    ...proposal,
    status: "executed",
    decided_by_name: "Amara Cole",
    decided_at: "2026-12-13T10:00:00Z",
    delivery: { status: "sent", attempts: 1, sent_at: null, delivered_via: "file", error_message: null },
  };
  api.set({ [ONE]: [200, approved], [LIST]: [200, { items: [], total: 0 }] });
  await userEvent.click(screen.getByRole("button", { name: "Approve and send" }));

  expect(requestBody(api, "POST", "/api/proposals/p1/approve")).toEqual({ version: 2 });
  const record = await screen.findByRole("list", { name: "Sign-off record" });
  await waitFor(() => expect(within(record).getByText("Amara Cole")).toBeInTheDocument());
  // Saved to a file is not the same as sent, and the page must not pretend it is.
  expect(within(record).getByText("Saved locally")).toBeInTheDocument();
  expect(screen.getByText(/did not reach the customer/i)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Approve and send" })).not.toBeInTheDocument();
});

test("an approval that came too late explains why", async () => {
  const error = { code: "proposal_changed", message: "Someone edited this after you opened it." };
  fakeApi({ ...loaded, "POST /api/proposals/p1/approve": [409, { error }] });
  renderAt("/app/approvals/p1");
  await userEvent.click(await screen.findByRole("button", { name: "Approve and send" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(error.message);
});

test("rejecting asks for an optional reason", async () => {
  const api = fakeApi({ ...loaded, "POST /api/proposals/p1/reject": [200, proposal] });
  renderAt("/app/approvals/p1");
  await userEvent.click(await screen.findByRole("button", { name: "Reject" }));
  await userEvent.type(screen.getByLabelText(/why are you rejecting/i), "Wrong tone");
  await userEvent.click(screen.getByRole("button", { name: "Reject" }));
  expect(requestBody(api, "POST", "/api/proposals/p1/reject")).toEqual({
    version: 2,
    note: "Wrong tone",
  });
});

test("members can edit but are not offered a decision", async () => {
  const api = fakeApi({
    ...loaded,
    ...signedIn("member"),
    "PATCH /api/proposals/p1": [200, proposal],
  });
  renderAt("/app/approvals/p1");
  expect(await screen.findByText(/only owners and admins can approve/i)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /approve|reject/i })).not.toBeInTheDocument();

  await userEvent.click(screen.getByRole("button", { name: "Edit" }));
  const message = screen.getByLabelText("Message");
  await userEvent.clear(message);
  await userEvent.type(message, "Better");
  await userEvent.click(screen.getByRole("button", { name: "Save changes" }));
  expect(requestBody(api, "PATCH", "/api/proposals/p1")).toEqual({
    version: 2,
    changes: { subject: "Your kitchen", body: "Better" },
  });
});

test("the agent's original text can be compared with the edited one", async () => {
  fakeApi(loaded);
  renderAt("/app/approvals/p1");
  await userEvent.click(await screen.findByRole("button", { name: "Show what the agent wrote" }));
  expect(screen.getByText("Hi Dan.")).toBeInTheDocument();
});

test.each([
  ["unknown", "This email may or may not have been sent", true],
  ["failed", "This email was not sent", false],
])("a delivery problem (%s) offers only truthful choices", async (status, title, canConfirm) => {
  const failed = {
    ...proposal,
    status: "failed",
    error_message: "The mail server refused it (code 550).",
    delivery: { status, attempts: 1, sent_at: null, delivered_via: null, error_message: null },
  };
  fakeApi({ ...loaded, [ONE]: [200, failed] });
  renderAt("/app/approvals/p1");
  expect(await screen.findByRole("heading", { name: title })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Send again" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "It was sent" }) !== null).toBe(canConfirm);
});
