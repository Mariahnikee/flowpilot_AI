import type { ReactNode } from "react";

import { Button } from "../../components/Button";
import { usePageTitle } from "../../components/Layout";
import { fieldErrors } from "./fieldErrors";

interface AuthFormProps {
  title: string;
  submitLabel: string;
  isPending: boolean;
  error: Error | null;
  onSubmit: (values: Record<string, string>) => void;
  children: ReactNode;
  footer: ReactNode;
}

export function AuthForm(props: AuthFormProps) {
  const { error } = props;
  usePageTitle(props.title);
  // Field problems are shown next to their inputs instead.
  const hasFieldErrors = Object.keys(fieldErrors(error)).length > 0;

  return (
    <div className="mx-auto max-w-sm">
      <h1 className="text-2xl font-semibold tracking-tight">{props.title}</h1>
      <form
        className="mt-6 space-y-5"
        onSubmit={(event) => {
          event.preventDefault();
          const values = new FormData(event.currentTarget);
          props.onSubmit(Object.fromEntries([...values].map(([key, value]) => [key, String(value)])));
        }}
      >
        {error && (
          <p role="alert" className="rounded-md border border-danger bg-surface p-3 text-danger">
            {hasFieldErrors ? "Check the highlighted fields." : error.message}
          </p>
        )}
        {props.children}
        <Button type="submit" disabled={props.isPending} className="w-full">
          {props.isPending ? "Please wait…" : props.submitLabel}
        </Button>
      </form>
      <p className="mt-6 text-muted">{props.footer}</p>
    </div>
  );
}
