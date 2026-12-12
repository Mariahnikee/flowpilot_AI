import { useQuery } from "@tanstack/react-query";
import { Link, useLocation } from "react-router";

import { meQuery, useLogOut } from "../features/auth/api";
import { Button } from "./Button";

export function AccountNav() {
  const { data: me } = useQuery(meQuery);
  const logOut = useLogOut();
  const inApp = useLocation().pathname.startsWith("/app");

  if (me === undefined) return null; // Loading or failed: we do not know who this is yet.
  if (!me) {
    return (
      <Link to="/login" className="font-medium text-accent hover:underline">
        Sign in
      </Link>
    );
  }
  return (
    <div className="flex items-center gap-4">
      {logOut.isError && (
        <span role="alert" className="text-sm text-danger">
          Could not sign out
        </span>
      )}
      {!inApp && (
        <Link to="/app" className="font-medium text-accent hover:underline">
          Workspace
        </Link>
      )}
      <Button variant="secondary" onClick={() => logOut.mutate()} disabled={logOut.isPending}>
        Sign out
      </Button>
    </div>
  );
}
