import { Link } from "react-router";

interface TabsProps {
  label: string;
  /** The search parameter these links set. */
  name: string;
  path: string;
  current: string;
  tabs: readonly (readonly [value: string, label: string])[];
}

/** Links rather than ARIA tabs: each view has its own address. */
export function Tabs({ label, name, path, current, tabs }: TabsProps) {
  return (
    <nav aria-label={label} className="mb-4">
      <ul className="flex flex-wrap gap-1.5">
        {tabs.map(([value, text]) => (
          <li key={value}>
            <Link
              to={{ pathname: path, search: value ? `?${name}=${value}` : "" }}
              aria-current={value === current ? "page" : undefined}
              className={`flex min-h-9 items-center rounded-md border px-3 text-sm ${
                value === current
                  ? "border-accent bg-accent font-medium text-white"
                  : "border-line bg-surface hover:border-muted"
              }`}
            >
              {text}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
