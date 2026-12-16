import { Link } from "react-router";

import { usePageTitle } from "../components/Layout";

export function NotFoundPage() {
  usePageTitle("Page not found");
  return (
    <>
      <h1 className="text-3xl font-semibold tracking-tight">Page not found</h1>
      <p className="mt-3 text-muted">The address may be wrong, or the page may have moved.</p>
      <Link to="/" className="mt-6 inline-block font-medium text-accent underline">
        Go to the home page
      </Link>
    </>
  );
}
