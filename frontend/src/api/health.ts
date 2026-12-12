import { queryOptions } from "@tanstack/react-query";

import { apiFetch } from "./client";

interface ReadyResponse {
  status: "ok";
  database: "ok";
}

export const readinessQuery = queryOptions({
  queryKey: ["health", "ready"],
  queryFn: ({ signal }) => apiFetch<ReadyResponse>("/health/ready", { signal }),
});
