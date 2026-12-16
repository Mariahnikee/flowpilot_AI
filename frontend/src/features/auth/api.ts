import { queryOptions, useMutation, useQueryClient } from "@tanstack/react-query";

import { ApiError, apiFetch, apiPost } from "../../api/client";

export interface Me {
  user: { id: string; email: string; full_name: string };
  workspace: { id: string; name: string };
  role: "owner" | "admin" | "member";
}

export interface LoginInput {
  email: string;
  password: string;
}

export interface SignUpInput extends LoginInput {
  full_name: string;
  workspace_name: string;
}

/** Resolves to null when nobody is signed in; only real failures are errors. */
export const meQuery = queryOptions({
  queryKey: ["me"],
  staleTime: 60_000,
  queryFn: async ({ signal }): Promise<Me | null> => {
    try {
      return await apiFetch<Me>("/auth/me", { signal });
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) return null;
      throw error;
    }
  },
});

function useSignedIn<Input>(path: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: Input) => apiPost<Me>(path, input),
    onSuccess: (me) => queryClient.setQueryData(meQuery.queryKey, me),
  });
}

export const useLogIn = () => useSignedIn<LoginInput>("/auth/login");
export const useAcceptInvitation = () =>
  useSignedIn<{ token: string; full_name: string; password: string }>("/auth/accept-invitation");
export const useSignUp = () => useSignedIn<SignUpInput>("/auth/register");

export function useLogOut() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => apiPost<undefined>("/auth/logout"),
    onSuccess: async () => {
      await queryClient.cancelQueries();
      queryClient.setQueryData(meQuery.queryKey, null);
      // Drop the rest, so the next person on this browser sees none of it. clear() would
      // also detach the mounted `me` query, leaving the old workspace on screen.
      queryClient.removeQueries({ predicate: ({ queryKey }) => queryKey[0] !== "me" });
    },
  });
}
