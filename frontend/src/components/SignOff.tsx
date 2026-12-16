import { formatDateTime } from "../lib/format";

export interface SignOffStep {
  action: string;
  by?: string | null;
  at?: string | null;
  state: "done" | "waiting" | "problem";
}

const MARKS = {
  done: ["border-success bg-success", "Done"],
  waiting: ["border-muted bg-surface", "Waiting"],
  problem: ["border-danger bg-danger", "Problem"],
} as const;

/** Who wrote it, who approved it and what happened: the record behind every action. */
export function SignOff({ steps }: { steps: SignOffStep[] }) {
  return (
    <ol className="flex flex-col gap-4 sm:flex-row sm:gap-0" aria-label="Sign-off record">
      {steps.map(({ action, by, at, state }, index) => {
        const [mark, text] = MARKS[state];
        return (
          <li key={action} className="relative flex-1 pl-6 sm:pt-6 sm:pr-4 sm:pl-0">
            {index < steps.length - 1 && (
              <span
                aria-hidden="true"
                className="absolute top-4 -bottom-4 left-[5px] w-px bg-line sm:top-[5px] sm:right-0 sm:bottom-auto sm:left-3 sm:h-px sm:w-auto"
              />
            )}
            <span
              aria-hidden="true"
              className={`absolute top-1 left-0 size-[11px] rounded-full border-2 sm:top-0 ${mark}`}
            />
            <span className="sr-only">{text}: </span>
            <span className="block font-medium">{action}</span>
            {by && <span className="block text-sm text-muted">{by}</span>}
            {at && (
              <time dateTime={at} className="block text-sm text-muted">
                {formatDateTime(at)}
              </time>
            )}
          </li>
        );
      })}
    </ol>
  );
}
