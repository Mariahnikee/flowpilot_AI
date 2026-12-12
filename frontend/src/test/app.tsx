import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { vi } from "vitest";

import { routes } from "../app/routes";

type Reply = [status: number, body?: unknown];

/** Answers by "METHOD /path". Any request a test did not expect fails loudly. */
export function fakeApi(replies: Record<string, Reply>) {
  const mock = vi.fn<typeof fetch>((url, init) => {
    const key = `${init?.method ?? "GET"} ${String(url)}`;
    const reply = replies[key];
    if (!reply) throw new Error(`Unexpected request: ${key}`);
    const [status, body] = reply;
    return Promise.resolve(
      new Response(body === undefined ? null : JSON.stringify(body), { status }),
    );
  });
  vi.stubGlobal("fetch", mock);
  return mock;
}

export const signedOut: Record<string, Reply> = {
  "GET /api/auth/me": [401, { error: { code: "not_authenticated", message: "Please sign in." } }],
};

export function renderAt(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return router;
}
