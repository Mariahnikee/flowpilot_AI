import { useId, type ComponentProps, type ReactNode } from "react";

interface Shared {
  label: string;
  hint?: string;
  error?: string;
}

const CONTROL =
  "block w-full rounded-md border border-field bg-surface px-3 aria-invalid:border-danger disabled:bg-canvas disabled:text-muted";

interface ControlProps {
  id: string;
  "aria-invalid": true | undefined;
  "aria-describedby": string | undefined;
}

function Labelled({
  label,
  hint,
  error,
  children,
}: Shared & { children: (control: ControlProps) => ReactNode }) {
  const id = useId();
  const note = error ?? hint;
  return (
    <div>
      <label htmlFor={id} className="mb-1.5 block font-medium">
        {label}
      </label>
      {children({
        id,
        "aria-invalid": error ? true : undefined,
        "aria-describedby": note ? `${id}-note` : undefined,
      })}
      {note && (
        <p id={`${id}-note`} className={`mt-1.5 text-sm ${error ? "text-danger" : "text-muted"}`}>
          {note}
        </p>
      )}
    </div>
  );
}

export function Field({ label, hint, error, ...input }: Shared & ComponentProps<"input">) {
  return (
    <Labelled label={label} hint={hint} error={error}>
      {(control) => <input {...control} className={`${CONTROL} min-h-11`} {...input} />}
    </Labelled>
  );
}

export function TextAreaField({
  label,
  hint,
  error,
  ...input
}: Shared & ComponentProps<"textarea">) {
  return (
    <Labelled label={label} hint={hint} error={error}>
      {(control) => <textarea rows={6} {...control} className={`${CONTROL} py-2.5`} {...input} />}
    </Labelled>
  );
}

interface SelectFieldProps extends Shared, ComponentProps<"select"> {
  options: readonly (readonly [value: string, label: string])[];
}

export function SelectField({ label, hint, error, options, ...input }: SelectFieldProps) {
  return (
    <Labelled label={label} hint={hint} error={error}>
      {(control) => (
        <select {...control} className={`${CONTROL} min-h-11`} {...input}>
          {options.map(([value, text]) => (
            <option key={value} value={value}>
              {text}
            </option>
          ))}
        </select>
      )}
    </Labelled>
  );
}
