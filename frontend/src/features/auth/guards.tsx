import { useQuery } from "@tanstack/react-query";
import { Navigate, Outlet, useLocation, useOutletContext } from "react-router";

import { LoadError } from "../../components/LoadError";
import { meQuery, type Me } from "./api";

const HOME = "/app";

/** Only paths inside the app are followed, so a crafted link cannot redirect elsewhere. */
function returnPath(state: unknown): string {
  const from = (state as { from?: unknown } | null)?.from;
  return typeof from === "string" && /^\/app(\/|$)/.test(from) ? from : HOME;
}

export function RequireAuth() {
  const location = useLocation();
  const { data: me, isPending, error, refetch } = useQuery(meQuery);

  if (isPending) {
    return (
      <p role="status" className="p-8">
        Loading your workspace…
      </p>
    );
  }
  if (error) {
    return (
      <main className="p-8">
        <LoadError error={error} onRetry={() => void refetch()} />
      </main>
    );
  }
  if (!me) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  return <Outlet context={me} />;
}

/** The signed-in user. Only valid in routes inside RequireAuth. */
export const useMe = () => useOutletContext<Me>();

/** Sign-in pages: anyone already signed in goes straight to the app. */
export function SignedOutOnly() {
  const location = useLocation();
  const { data: me } = useQuery(meQuery);
  return me ? <Navigate to={returnPath(location.state)} replace /> : <Outlet />;
}
