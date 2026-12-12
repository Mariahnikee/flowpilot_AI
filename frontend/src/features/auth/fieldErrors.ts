import { ApiError } from "../../api/client";

export function fieldErrors(error: Error | null): Readonly<Record<string, string>> {
  return error instanceof ApiError ? error.fieldErrors : {};
}
