import { useMe } from "../features/auth/guards";

export function WorkspaceHomePage() {
  const { user, workspace, role } = useMe();
  const details = [
    ["Signed in as", `${user.full_name} (${user.email})`],
    ["Your role", role.charAt(0).toUpperCase() + role.slice(1)],
  ];
  return (
    <>
      <h1 className="text-3xl font-semibold tracking-tight">{workspace.name}</h1>
      <dl className="mt-6 max-w-xl divide-y divide-line rounded-lg border border-line bg-surface px-5">
        {details.map(([term, value]) => (
          <div key={term} className="grid gap-1 py-4 sm:grid-cols-[8rem_1fr]">
            <dt className="text-muted">{term}</dt>
            <dd className="break-words">{value}</dd>
          </div>
        ))}
      </dl>
    </>
  );
}
