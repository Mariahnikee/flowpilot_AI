import { useQuery } from "@tanstack/react-query";

import { ButtonLink } from "../components/Button";
import { usePageTitle } from "../components/Layout";
import { SignOff } from "../components/SignOff";
import { meQuery } from "../features/auth/api";

const STEPS = [
  [
    "An enquiry arrives",
    "It is saved at once and put in a queue, so nothing is lost if a service is down.",
  ],
  [
    "Specialist agents prepare the work",
    "One classifies the message, one finds or creates the lead, one drafts the reply and one plans the follow-up.",
  ],
  [
    "A person decides",
    "You see the customer's message next to the draft. Approve it, edit it or reject it.",
  ],
  [
    "The approved action happens once",
    "Two people clicking at the same time, or a retry after a failure, cannot act twice.",
  ],
] as const;

const LIMITS = [
  ["Agents cannot send anything.", "They can only suggest. They have no tool for sending email."],
  [
    "Drafts cannot invent prices or links.",
    "Anything missing from your business instructions is blocked before you see it.",
  ],
  [
    "You approve exactly what you read.",
    "If a colleague edits the draft after you open it, your approval is refused.",
  ],
  ["Every step is on record.", "Who proposed, edited, approved or sent it, and when."],
] as const;

export function HomePage() {
  usePageTitle("AI agents draft the work, your team approves it");
  const { data: me } = useQuery(meQuery);

  return (
    <>
      <section className="grid items-center gap-x-14 gap-y-12 lg:grid-cols-[5fr_6fr]">
        <div>
          <h1 className="text-4xl leading-tight font-semibold tracking-tight text-balance sm:text-5xl">
            AI agents draft the work. Your team approves it.
          </h1>
          <p className="mt-5 max-w-lg text-lg text-muted">
            FlowPilot reads customer enquiries, updates your leads and writes the replies. Nothing
            leaves your business until a person signs it off.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            {me ? (
              <ButtonLink to="/app">Open {me.workspace.name}</ButtonLink>
            ) : (
              <>
                <ButtonLink to="/signup">Create a workspace</ButtonLink>
                <ButtonLink to="/login" variant="secondary">
                  Sign in
                </ButtonLink>
              </>
            )}
          </div>
        </div>
        <Example />
      </section>

      <section aria-labelledby="how" className="mt-24">
        <h2 id="how" className="text-2xl font-semibold tracking-tight">
          From message to action
        </h2>
        <ol className="mt-8 grid gap-x-10 gap-y-8 sm:grid-cols-2">
          {STEPS.map(([title, text], index) => (
            <li key={title} className="grid grid-cols-[2rem_1fr] border-t border-line pt-5">
              <span aria-hidden="true" className="font-semibold text-accent tabular-nums">
                {index + 1}
              </span>
              <div>
                <h3 className="font-semibold">{title}</h3>
                <p className="mt-1 text-muted">{text}</p>
              </div>
            </li>
          ))}
        </ol>
      </section>

      <section aria-labelledby="limits" className="mt-24 rounded-lg bg-accent-strong px-6 py-10 text-white sm:px-10">
        <h2 id="limits" className="text-2xl font-semibold tracking-tight">
          What the agents are not allowed to do
        </h2>
        <dl className="mt-6 grid gap-x-10 gap-y-6 sm:grid-cols-2">
          {LIMITS.map(([title, text]) => (
            <div key={title}>
              <dt className="font-semibold">{title}</dt>
              <dd className="mt-1 text-white/80">{text}</dd>
            </div>
          ))}
        </dl>
      </section>

      <p className="mt-16 border-t border-line pt-6 text-sm text-muted">
        FlowPilot AI is a portfolio project. Use made-up customer details, not real ones.
      </p>
    </>
  );
}

/** Written by hand to show the idea. It says so, because it is not real agent output. */
function Example() {
  return (
    <figure>
      <div className="rounded-lg border border-line bg-surface">
        <div className="border-b border-line p-5">
          <p className="text-sm text-muted">Customer</p>
          <p className="mt-1">
            We have just bought a small flat and want to replace the kitchen. How does the design
            process work?
          </p>
        </div>
        <div className="p-5">
          <p className="text-sm text-muted">Draft reply</p>
          <p className="mt-1">
            Hi Daniel, congratulations on the new flat. We start with a free 30-minute design call.
            If you send us the room measurements, we can prepare some ideas first.
          </p>
        </div>
        <div className="border-t border-line p-5">
          <SignOff
            steps={[
              { action: "Proposed", by: "Response agent", state: "done" },
              { action: "Approved", by: "Amara Cole", state: "done" },
              { action: "Sent", by: "Once", state: "done" },
            ]}
          />
        </div>
      </div>
      <figcaption className="mt-3 text-sm text-muted">
        An illustration with made-up people.
      </figcaption>
    </figure>
  );
}
