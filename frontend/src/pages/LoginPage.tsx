import { Link, useLocation } from "react-router";

import { Field } from "../components/Field";
import { useLogIn } from "../features/auth/api";
import { AuthForm } from "../features/auth/AuthForm";
import { fieldErrors } from "../features/auth/fieldErrors";

export function LoginPage() {
  const { state } = useLocation();
  const logIn = useLogIn();
  const errors = fieldErrors(logIn.error);

  return (
    <AuthForm
      title="Sign in"
      submitLabel="Sign in"
      isPending={logIn.isPending}
      error={logIn.error}
      onSubmit={({ email = "", password = "" }) => logIn.mutate({ email, password })}
      footer={
        <>
          New to FlowPilot?{" "}
          <Link to="/signup" state={state} className="font-medium text-accent underline">
            Create a workspace
          </Link>
        </>
      }
    >
      <Field label="Email" name="email" type="email" autoComplete="email" required error={errors.email} />
      <Field
        label="Password"
        name="password"
        type="password"
        autoComplete="current-password"
        required
        error={errors.password}
      />
    </AuthForm>
  );
}
