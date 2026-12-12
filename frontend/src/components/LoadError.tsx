import { ApiError } from "../api/client";
import { Button } from "./Button";

export function LoadError({ error, onRetry }: { error: Error; onRetry: () => void }) {
  return (
    <div role="alert">
      <p className="font-medium text-danger">This could not be loaded</p>
      <p className="mt-1 text-muted">{error.message}</p>
      {error instanceof ApiError && error.requestId && (
        <p className="mt-1 text-sm break-all text-muted">Reference: {error.requestId}</p>
      )}
      <Button className="mt-4" onClick={onRetry}>
        Try again
      </Button>
    </div>
  );
}
