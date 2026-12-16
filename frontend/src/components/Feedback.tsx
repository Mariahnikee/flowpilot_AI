import type { UseQueryResult } from "@tanstack/react-query";
import type { ReactNode } from "react";

import { ApiError } from "../api/client";
import { LoadError } from "./LoadError";

interface QueryViewProps<T> {
  query: UseQueryResult<T>;
  children: (data: T) => ReactNode;
}

/** Loading, error and success for one query. A failed refresh keeps the last good data. */
export function QueryView<T>({ query, children }: QueryViewProps<T>) {
  if (query.data !== undefined) {
    return (
      <>
        {query.isError && (
          <Notice tone="danger">Could not refresh. This may be out of date.</Notice>
        )}
        {children(query.data)}
      </>
    );
  }
  if (query.isError) return <LoadError error={query.error} onRetry={() => void query.refetch()} />;
  return (
    <p role="status" className="py-6 text-muted">
      Loading…
    </p>
  );
}

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="py-8 text-center">
      <p className="font-medium">{title}</p>
      {children && <div className="mx-auto mt-1 max-w-md text-muted">{children}</div>}
    </div>
  );
}

const NOTICE = {
  info: "border-line bg-accent-soft",
  attention: "border-warning bg-warning-soft",
  danger: "border-danger bg-danger-soft",
};

export function Notice({
  tone = "info",
  children,
}: {
  tone?: keyof typeof NOTICE;
  children: ReactNode;
}) {
  return (
    <div
      role={tone === "danger" ? "alert" : "status"}
      className={`mb-5 rounded-md border px-4 py-3 ${NOTICE[tone]}`}
    >
      {children}
    </div>
  );
}

/** Why a change failed. Shows nothing when there is no error. */
export function ChangeError({ error }: { error: Error | null }) {
  if (!error) return null;
  const details = error instanceof ApiError ? Object.values(error.fieldErrors) : [];
  return <Notice tone="danger">{details.length > 0 ? details.join(" ") : error.message}</Notice>;
}
