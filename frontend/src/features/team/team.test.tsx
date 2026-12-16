import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";

import type { Role } from "../../api/types";
import { EMPTY_PAGE, fakeApi, me, renderAt, requestBody, signedIn, signedOut } from "../../test/app";

const TOKEN = "t".repeat(43);
const people = [
  { id: "u1", email: "ada@example.com", full_name: "Ada Obi", role: "owner", is_active: true },
  { id: "u2", email: "bo@example.com", full_name: "Bo Lee", role: "admin", is_active: true },
  { id: "u3", email: "cy@example.com", full_name: "Cy Ray", role: "member", is_active: true },
];

const settings = (role: Role, myId = "u1") =>
  ({
    ...signedIn(role, myId),
    "GET /api/workspace": [200, { id: "w1", name: "Obi Studio", business_instructions: "Be kind." }],
    "GET /api/workspace/members": [200, people],
    "GET /api/workspace/invitations": [200, []],
  }) as const;

test("an invitation link is shown once, with the secret after the #", async () => {
  const api = fakeApi({
    ...settings("owner"),
    "POST /api/workspace/invitations": [
      201,
      { id: "i1", email: "di@example.com", role: "admin", expires_at: "2026-12-20T09:00:00Z", token: TOKEN },
    ],
  });
  renderAt("/app/settings");
  await userEvent.type(await screen.findByLabelText("Their email"), "di@example.com");
  await userEvent.selectOptions(screen.getByLabelText("Role"), "Admin");
  await userEvent.click(screen.getByRole("button", { name: "Create invitation link" }));
  const link = await screen.findByLabelText("Invitation link");
  expect(link).toHaveValue(`${window.location.origin}/join#${TOKEN}`);
  expect(requestBody(api, "POST", "/api/workspace/invitations")).toEqual({
    email: "di@example.com",
    role: "admin",
  });
});

test("people are only offered changes their role allows", async () => {
  fakeApi(settings("admin", "u2"));
  renderAt("/app/settings");
  await screen.findByText("Cy Ray");
  // Only the member: not the owner, and not the admin's own account.
  expect(screen.getAllByRole("button", { name: "Turn off access" })).toHaveLength(1);
  expect(screen.queryByLabelText("Role of Cy Ray")).not.toBeInTheDocument();
});

test("members see settings but cannot change them", async () => {
  fakeApi(settings("member", "u3"));
  renderAt("/app/settings");
  expect(await screen.findByLabelText("Business name")).toBeDisabled();
  expect(screen.queryByText("Invite someone")).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /save|turn off/i })).not.toBeInTheDocument();
});

test("an invited person joins and lands in the workspace", async () => {
  const api = fakeApi({
    ...signedIn(),
    ...signedOut,
    "GET /api/proposals?status=pending&limit=5": [200, EMPTY_PAGE],
    "GET /api/tasks?status=open&limit=5": [200, EMPTY_PAGE],
    "POST /api/auth/invitation": [200, { email: "di@example.com", workspace_name: "Obi Studio" }],
    "POST /api/auth/accept-invitation": [201, me("admin")],
  });
  const router = renderAt(`/join#${TOKEN}`);
  expect(await screen.findByRole("heading", { name: "Join Obi Studio" })).toBeInTheDocument();
  expect(screen.getByLabelText("Email")).toHaveValue("di@example.com");
  await userEvent.type(screen.getByLabelText("Your name"), "Di Fox");
  await userEvent.type(screen.getByLabelText("Password"), "correct-horse-battery");
  await userEvent.click(screen.getByRole("button", { name: "Join workspace" }));
  await waitFor(() => expect(router.state.location.pathname).toBe("/app"));
  expect(requestBody(api, "POST", "/api/auth/accept-invitation")).toEqual({
    token: TOKEN,
    full_name: "Di Fox",
    password: "correct-horse-battery",
  });
});

test("a used or expired link says what to do next", async () => {
  const error = { code: "invitation_invalid", message: "Expired." };
  fakeApi({ ...signedOut, "POST /api/auth/invitation": [404, { error }] });
  renderAt(`/join#${TOKEN}`);
  expect(await screen.findByText(/ask the person who invited you/i)).toBeInTheDocument();
});
