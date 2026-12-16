import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";

import { EMPTY_PAGE, fakeApi, me as makeMe, renderAt, requestBody, signedIn, signedOut } from "../../test/app";

const me = makeMe();
const overview = {
  ...signedIn(),
  "GET /api/proposals?status=pending&limit=5": [200, EMPTY_PAGE],
  "GET /api/tasks?status=open&limit=5": [200, EMPTY_PAGE],
} as const;

async function fillLogin() {
  await userEvent.type(await screen.findByLabelText("Email"), "ada@example.com");
  await userEvent.type(screen.getByLabelText("Password"), "correct-horse-battery");
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
}

test("a signed-out visitor is sent to sign in, then back to the app", async () => {
  const api = fakeApi({ ...overview, ...signedOut, "POST /api/auth/login": [200, me] });
  const router = renderAt("/app");
  expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();

  await fillLogin();
  expect(await screen.findByRole("heading", { name: "Overview" })).toBeInTheDocument();
  expect(router.state.location.pathname).toBe("/app");
  expect(requestBody(api, "POST", "/api/auth/login")).toEqual({
    email: "ada@example.com",
    password: "correct-horse-battery",
  });
});

test("a wrong password is announced and the form stays filled in", async () => {
  const error = { code: "invalid_credentials", message: "The email or password is incorrect." };
  fakeApi({ ...signedOut, "POST /api/auth/login": [401, { error }] });
  renderAt("/login");
  await fillLogin();
  expect(await screen.findByRole("alert")).toHaveTextContent(error.message);
  expect(screen.getByLabelText("Email")).toHaveValue("ada@example.com");
});

test("sign-up shows a server field error next to its input", async () => {
  const error = {
    code: "validation_error",
    message: "The request is not valid.",
    details: [{ field: "body.email", message: "That address is not valid." }],
  };
  fakeApi({ ...signedOut, "POST /api/auth/register": [422, { error }] });
  renderAt("/signup");
  await userEvent.type(await screen.findByLabelText("Your name"), "Ada Obi");
  await userEvent.type(screen.getByLabelText("Business name"), "Obi Studio");
  await userEvent.type(screen.getByLabelText("Email"), "ada@example.com");
  await userEvent.type(screen.getByLabelText("Password"), "correct-horse-battery");
  await userEvent.click(screen.getByRole("button", { name: "Create workspace" }));

  expect(await screen.findByText("That address is not valid.")).toBeInTheDocument();
  expect(screen.getByLabelText("Email")).toBeInvalid();
  expect(screen.getByLabelText("Email")).toHaveAccessibleDescription("That address is not valid.");
});

test("signing out leaves the app", async () => {
  fakeApi({ ...overview, "POST /api/auth/logout": [204] });
  renderAt("/app");
  await userEvent.click(await screen.findByRole("button", { name: "Sign out" }));
  expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
  expect(screen.queryByText("Obi Studio")).not.toBeInTheDocument();
});

test("a server failure offers a retry instead of the sign-in page", async () => {
  fakeApi({ "GET /api/auth/me": [502] });
  renderAt("/app");
  expect(await screen.findByRole("button", { name: "Try again" })).toBeInTheDocument();
  expect(screen.queryByLabelText("Password")).not.toBeInTheDocument();
});
