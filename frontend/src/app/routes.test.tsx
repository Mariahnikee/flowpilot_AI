import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";

import { EMPTY_PAGE, fakeApi, NO_OVERVIEW, renderAt, requestBody, signedIn, signedOut } from "../test/app";

const OVERVIEW_LISTS = {
  "GET /api/proposals?status=pending&limit=5": [200, EMPTY_PAGE],
  "GET /api/tasks?status=open&limit=5": [200, EMPTY_PAGE],
} as const;

test("the landing page offers sign-up, and labels its example as an illustration", () => {
  fakeApi(signedOut);
  renderAt("/");
  expect(screen.getByRole("link", { name: "Create a workspace" })).toHaveAttribute(
    "href",
    "/signup",
  );
  expect(screen.getByText(/an illustration with made-up people/i)).toBeInTheDocument();
});

test.each(["/nope", "/app/nope"])("unknown address %s gets a way home", async (path) => {
  fakeApi(signedIn());
  renderAt(path);
  expect(await screen.findByRole("heading", { name: "Page not found" })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /go to the home page/i })).toHaveAttribute("href", "/");
});

test("an empty overview shows no success rate instead of inventing one", async () => {
  fakeApi({ ...signedIn(), ...OVERVIEW_LISTS });
  renderAt("/app");
  expect(await screen.findByText("No data")).toBeInTheDocument();
  expect(screen.getByText("Nothing to approve")).toBeInTheDocument();
  expect(screen.queryByText(/%/)).not.toBeInTheDocument();
});

test("the overview shows real figures and delivery problems", async () => {
  const overview = {
    ...NO_OVERVIEW,
    total_enquiries: 12,
    succeeded_workflows: 3,
    failed_workflows: 1,
    success_rate: 0.75,
    delivery_problems: 1,
    pending_approvals: 2,
  };
  fakeApi({ ...signedIn(), ...OVERVIEW_LISTS, "GET /api/overview": [200, overview] });
  renderAt("/app");
  expect(await screen.findByText("75%")).toBeInTheDocument();
  expect(screen.getByText("3 of 4 finished workflows")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Sort it out" })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Approvals 2 waiting" })).toBeInTheDocument();
});

test.each([
  [{ is_online: false, email_backend: null, ai_model: null }, "The background worker is not running"],
  [{ is_online: true, email_backend: "file", ai_model: null }, "The agents are turned off"],
])("says when background work is not happening", async (status, message) => {
  fakeApi({ ...signedIn(), ...OVERVIEW_LISTS, "GET /api/worker-status": [200, status] });
  renderAt("/app");
  expect(await screen.findByText(message)).toBeInTheDocument();
});

test("filters live in the address and go back to page one", async () => {
  const lead = {
    id: "l1",
    full_name: "Helen Marsh",
    email: "helen@example.com",
    phone: null,
    company: null,
    status: "won",
    notes: "",
    created_at: "2026-12-13T09:00:00Z",
    updated_at: "2026-12-13T09:00:00Z",
  };
  fakeApi({
    ...signedIn(),
    "GET /api/leads?limit=25&offset=25": [200, { items: [lead], total: 30 }],
    "GET /api/leads?status=won&limit=25&offset=0": [200, EMPTY_PAGE],
  });
  const router = renderAt("/app/leads?page=2");
  expect(await screen.findByText("Page 2 of 2")).toBeInTheDocument();
  const table = screen.getByRole("table", { name: /leads/i });
  expect(within(table).getByRole("link", { name: "Helen Marsh" })).toBeInTheDocument();

  await userEvent.selectOptions(screen.getByLabelText("Status"), "Won");
  expect(await screen.findByText("No leads match")).toBeInTheDocument();
  expect(router.state.location.search).toBe("?status=won");
});

test("adding an enquiry sends unknown details as unknown", async () => {
  const api = fakeApi({
    ...signedIn(),
    "POST /api/enquiries": [201, { id: "e9" }],
    "GET /api/enquiries/e9": [404, { error: { code: "x", message: "Not loaded in this test." } }],
  });
  const router = renderAt("/app/enquiries/new");
  await userEvent.type(await screen.findByLabelText("Subject"), "Tiles");
  await userEvent.type(screen.getByLabelText("Message"), "Do you sell tiles?");
  await userEvent.click(screen.getByRole("button", { name: "Save enquiry" }));
  await waitFor(() => expect(router.state.location.pathname).toBe("/app/enquiries/e9"));
  expect(requestBody(api, "POST", "/api/enquiries")).toEqual({
    subject: "Tiles",
    body: "Do you sell tiles?",
    channel: "email",
    customer_name: null,
    customer_email: null,
    customer_phone: null,
  });
});
