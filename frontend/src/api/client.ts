interface ErrorEnvelope {
  error: {
    code: string;
    message: string;
    request_id?: string | null;
    details?: { field: string; message: string }[];
  };
}

/** Any failed API call. `status` is 0 when the server could not be reached. */
export class ApiError extends Error {
  override readonly name = "ApiError";

  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly requestId?: string,
    /** Messages by field name, for showing next to form inputs. */
    readonly fieldErrors: Readonly<Record<string, string>> = {},
  ) {
    super(message);
  }
}

const TIMEOUT_MS = 15_000;

function isErrorEnvelope(body: unknown): body is ErrorEnvelope {
  const error = (body as ErrorEnvelope | null)?.error;
  return typeof error?.code === "string" && typeof error.message === "string";
}

/** A proxy in front of the API can answer with HTML or an empty body. */
function parseJson(text: string): unknown {
  try {
    return JSON.parse(text);
  } catch {
    return undefined;
  }
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const timeout = AbortSignal.timeout(TIMEOUT_MS);
  const signal = init.signal ? AbortSignal.any([init.signal, timeout]) : timeout;

  let response: Response;
  let text: string;
  try {
    response = await fetch(`/api${path}`, { ...init, signal });
    text = await response.text();
  } catch (cause) {
    if (init.signal?.aborted) throw cause; // The caller cancelled; that is not an error.
    throw new ApiError(0, "network_error", "Could not reach the server. Check your connection.");
  }

  if (response.status === 204) return undefined as T;
  const body = parseJson(text);
  if (response.ok && body !== undefined) return body as T;
  if (isErrorEnvelope(body)) {
    const { code, message, request_id, details = [] } = body.error;
    const fieldErrors = Object.fromEntries(
      details.map((detail) => [detail.field.replace(/^body\./, ""), detail.message]),
    );
    throw new ApiError(response.status, code, message, request_id ?? undefined, fieldErrors);
  }
  throw new ApiError(response.status, "unexpected_response", "The server is not responding properly.");
}

function send<T>(method: string, path: string, body?: unknown): Promise<T> {
  return apiFetch<T>(path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}

export const apiPost = <T>(path: string, body?: unknown) => send<T>("POST", path, body);
export const apiPatch = <T>(path: string, body: unknown) => send<T>("PATCH", path, body);
export const apiDelete = (path: string) => send<undefined>("DELETE", path);

/** Builds "?a=1&b=2", leaving out empty values. */
export function queryString(params: Record<string, string | number | undefined>): string {
  const entries = Object.entries(params).flatMap(([key, value]) =>
    value === undefined || value === "" ? [] : [[key, String(value)]],
  );
  return entries.length ? `?${new URLSearchParams(entries).toString()}` : "";
}
