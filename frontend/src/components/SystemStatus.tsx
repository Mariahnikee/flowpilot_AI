import { useQuery } from "@tanstack/react-query";

import { ApiError } from "../api/client";
import { readinessQuery } from "../api/health";

export function SystemStatus() {
  const { isPending, isFetching, error, refetch } = useQuery(readinessQuery);

  return (
    <section
      aria-labelledby="status-heading"
      className="max-w-xl rounded-lg border border-line bg-surface p-5"
    >
      <h2 id="status-heading" className="font-semibold">
        System status
      </h2>
      <div role="status" className="mt-2">
        {isPending ? (
          <p className="text-muted">Checking the API and database…</p>
        ) : error ? (
          <>
            <p className="font-medium text-danger">Not ready</p>
            <p className="mt-1 text-muted">{error.message}</p>
            {error instanceof ApiError && error.requestId && (
              <p className="mt-1 text-sm break-all text-muted">Reference: {error.requestId}</p>
            )}
          </>
        ) : (
          <p className="font-medium text-success">API and database are connected</p>
        )}
      </div>
      {!isPending && (
        <button
          type="button"
          onClick={() => void refetch()}
          disabled={isFetching}
          className="mt-4 rounded-md bg-accent px-4 py-2 font-medium text-white hover:bg-accent-strong disabled:opacity-60"
        >
          {isFetching ? "Checking…" : "Check again"}
        </button>
      )}
    </section>
  );
}
