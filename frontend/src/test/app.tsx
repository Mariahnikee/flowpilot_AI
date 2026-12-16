import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { vi } from "vitest";

import type { Overview, Role } from "../api/types";
import { routes } from "../app/routes";
import type { Me } from "../features/auth/api";

type Reply = readonly [status: number, body?: unknown];
type Replies = Readonly<Record<string, Reply>>;

/** Answers by "METHOD /path?query". Any request a test did not expect fails loudly. */
export function fakeApi(initial: Replies) {
  let replies = initial;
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
  return {
    mock,
    /** Changes some replies, as if the server's data had changed. */
    set: (changes: Replies) => {
      replies = { ...replies, ...changes };
    },
  };
}

export function requestBody(api: ReturnType<typeof fakeApi>, method: string, url: string): unknown {
  const call = api.mock.mock.calls.find(
    ([calledUrl, init]) => calledUrl === url && init?.method === method,
  );
  if (!call) throw new Error(`${method} ${url} was never called`);
  return JSON.parse(String(call[1]?.body));
}

export const EMPTY_PAGE = { items: [], total: 0 };

export const NO_OVERVIEW: Overview = {
  total_enquiries: 0,
  processed_enquiries: 0,
  pending_approvals: 0,
  delivery_problems: 0,
  active_workflows: 0,
  succeeded_workflows: 0,
  failed_workflows: 0,
  success_rate: null,
  overdue: [],
};

export const me = (role: Role = "owner", id = "u1"): Me => ({
  user: { id, email: "ada@example.com", full_name: "Ada Obi" },
  workspace: { id: "w1", name: "Obi Studio" },
  role,
});

export const signedOut: Replies = {
  "GET /api/auth/me": [401, { error: { code: "not_authenticated", message: "Please sign in." } }],
};

/** A signed-in person, plus what the app's frame loads on every page. */
export const signedIn = (role?: Role, id?: string): Replies => ({
  "GET /api/auth/me": [200, me(role, id)],
  "GET /api/overview": [200, NO_OVERVIEW],
  "GET /api/worker-status": [200, { is_online: true, email_backend: "smtp", ai_model: "m" }],
});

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
