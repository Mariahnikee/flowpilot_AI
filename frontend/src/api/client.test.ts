import { expect, test, vi } from "vitest";

import { apiFetch } from "./client";

function stubFetch(response: Response | Error) {
  const mock = vi.fn<typeof fetch>();
  if (response instanceof Response) mock.mockResolvedValue(response);
  else mock.mockRejectedValue(response);
  vi.stubGlobal("fetch", mock);
  return mock;
}

test("returns the parsed body from an /api path", async () => {
  const mock = stubFetch(Response.json({ status: "ok" }));
  await expect(apiFetch("/health/live")).resolves.toEqual({ status: "ok" });
  expect(mock.mock.calls[0]?.[0]).toBe("/api/health/live");
});

test("turns the API error shape into an ApiError", async () => {
  stubFetch(
    Response.json(
      { error: { code: "database_unavailable", message: "Down.", request_id: "req-1" } },
      { status: 503 },
    ),
  );
  await expect(apiFetch("/health/ready")).rejects.toMatchObject({
    status: 503,
    code: "database_unavailable",
    message: "Down.",
    requestId: "req-1",
  });
});

test("handles an error page that is not JSON", async () => {
  stubFetch(new Response("<html>Bad gateway</html>", { status: 502 }));
  await expect(apiFetch("/x")).rejects.toMatchObject({ status: 502, code: "unexpected_response" });
});

test("rejects a successful response whose body is not JSON", async () => {
  stubFetch(new Response("<html>Sign in to Wi-Fi</html>", { status: 200 }));
  await expect(apiFetch("/x")).rejects.toMatchObject({ status: 200, code: "unexpected_response" });
});

test("accepts an empty 204", async () => {
  stubFetch(new Response(null, { status: 204 }));
  await expect(apiFetch("/x")).resolves.toBeUndefined();
});

test("reports a connection failure with status 0", async () => {
  stubFetch(new TypeError("Failed to fetch"));
  await expect(apiFetch("/x")).rejects.toMatchObject({ status: 0, code: "network_error" });
});

test("passes a caller's cancellation through unchanged", async () => {
  const controller = new AbortController();
  controller.abort();
  const abort = new DOMException("Aborted", "AbortError");
  stubFetch(abort);
  await expect(apiFetch("/x", { signal: controller.signal })).rejects.toBe(abort);
});
