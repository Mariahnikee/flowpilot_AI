import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, RouterProvider } from "react-router";
import { expect, test, vi } from "vitest";

import { routes } from "./routes";

function renderAt(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={createMemoryRouter(routes, { initialEntries: [path] })} />
    </QueryClientProvider>,
  );
}

test("shows loading, then that services are connected", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json({ status: "ok", database: "ok" })));
  renderAt("/");
  expect(screen.getByText(/checking the api/i)).toBeInTheDocument();
  expect(await screen.findByText(/api and database are connected/i)).toBeInTheDocument();
});

test("shows the failure with its reference, and recovers on retry", async () => {
  const down = { code: "database_unavailable", message: "The database is unreachable." };
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockResolvedValueOnce(
        Response.json({ error: { ...down, request_id: "req-42" } }, { status: 503 }),
      )
      .mockResolvedValueOnce(Response.json({ status: "ok", database: "ok" })),
  );
  renderAt("/");
  expect(await screen.findByText("The database is unreachable.")).toBeInTheDocument();
  expect(screen.getByText(/req-42/)).toBeInTheDocument();

  await userEvent.click(screen.getByRole("button", { name: "Check again" }));
  expect(await screen.findByText(/api and database are connected/i)).toBeInTheDocument();
});

test("unknown addresses get a page with a way home", () => {
  renderAt("/nope");
  expect(screen.getByRole("heading", { name: "Page not found" })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /go to the home page/i })).toHaveAttribute("href", "/");
});
