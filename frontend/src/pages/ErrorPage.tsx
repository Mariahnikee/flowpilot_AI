export function ErrorPage() {
  return (
    <main className="mx-auto max-w-5xl px-5 py-16">
      <h1 className="text-3xl font-semibold tracking-tight">This page could not be shown</h1>
      <p className="mt-3 text-muted">Something went wrong in the app. Reloading may fix it.</p>
      <button
        type="button"
        onClick={() => window.location.reload()}
        className="mt-6 rounded-md bg-accent px-4 py-2 font-medium text-white hover:bg-accent-strong"
      >
        Reload
      </button>
    </main>
  );
}
