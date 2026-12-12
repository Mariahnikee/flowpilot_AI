import { SystemStatus } from "../components/SystemStatus";

export function HomePage() {
  return (
    <>
      <h1 className="max-w-2xl text-3xl font-semibold tracking-tight text-balance sm:text-4xl">
        AI agents draft the work. Your team approves it.
      </h1>
      <p className="mt-4 mb-10 max-w-xl text-lg text-muted">
        FlowPilot AI is in development. This page shows whether the app can reach its services.
      </p>
      <SystemStatus />
    </>
  );
}
