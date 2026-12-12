import { Link, useLocation } from "react-router";

import { Field } from "../components/Field";
import { useSignUp } from "../features/auth/api";
import { AuthForm } from "../features/auth/AuthForm";
import { fieldErrors } from "../features/auth/fieldErrors";

export function SignUpPage() {
  const { state } = useLocation();
  const signUp = useSignUp();
  const errors = fieldErrors(signUp.error);

  return (
    <AuthForm
      title="Create a workspace"
      submitLabel="Create workspace"
      isPending={signUp.isPending}
      error={signUp.error}
      onSubmit={({ full_name = "", workspace_name = "", email = "", password = "" }) =>
        signUp.mutate({ full_name, workspace_name, email, password })
      }
      footer={
        <>
          Already have an account?{" "}
          <Link to="/login" state={state} className="font-medium text-accent underline">
            Sign in
          </Link>
        </>
      }
    >
      <Field
        label="Your name"
        name="full_name"
        autoComplete="name"
        required
        maxLength={120}
        error={errors.full_name}
      />
      <Field
        label="Business name"
        name="workspace_name"
        autoComplete="organization"
        required
        maxLength={120}
        error={errors.workspace_name}
      />
      <Field label="Email" name="email" type="email" autoComplete="email" required error={errors.email} />
      <Field
        label="Password"
        name="password"
        type="password"
        autoComplete="new-password"
        required
        minLength={12}
        maxLength={128}
        hint="At least 12 characters. A few random words work well."
        error={errors.password}
      />
    </AuthForm>
  );
}
