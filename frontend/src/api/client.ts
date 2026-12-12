interface ErrorEnvelope {
  error: { code: string; message: string; request_id?: string | null };
}

/** Any failed API call. `status` is 0 when the server could not be reached. */
export class ApiError extends Error {
  override readonly name = "ApiError";

  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly requestId?: string,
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
    const { code, message, request_id } = body.error;
    throw new ApiError(response.status, code, message, request_id ?? undefined);
  }
  throw new ApiError(response.status, "unexpected_response", "The server is not responding properly.");
}
