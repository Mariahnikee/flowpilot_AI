import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";

import { fakeApi, renderAt, signedOut } from "../test/app";

const ready = { status: "ok", database: "ok" };

test("shows loading, then that services are connected", async () => {
  fakeApi({ ...signedOut, "GET /api/health/ready": [200, ready] });
  renderAt("/");
  expect(screen.getByText(/checking the api/i)).toBeInTheDocument();
  expect(await screen.findByText(/api and database are connected/i)).toBeInTheDocument();
});

test("shows the failure with its reference, and recovers on retry", async () => {
  const error = {
    code: "database_unavailable",
    message: "The database is unreachable.",
    request_id: "req-42",
  };
  fakeApi({ ...signedOut, "GET /api/health/ready": [503, { error }] });
  renderAt("/");
  expect(await screen.findByText("The database is unreachable.")).toBeInTheDocument();
  expect(screen.getByText(/req-42/)).toBeInTheDocument();

  fakeApi({ ...signedOut, "GET /api/health/ready": [200, ready] });
  await userEvent.click(screen.getByRole("button", { name: "Check again" }));
  expect(await screen.findByText(/api and database are connected/i)).toBeInTheDocument();
});

test("unknown addresses get a page with a way home", () => {
  fakeApi(signedOut);
  renderAt("/nope");
  expect(screen.getByRole("heading", { name: "Page not found" })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /go to the home page/i })).toHaveAttribute("href", "/");
});
