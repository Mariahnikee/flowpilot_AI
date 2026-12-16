import { labelFor, type LabelGroup, type Tone } from "../lib/labels";

const DOTS: Record<Tone, string> = {
  neutral: "border-2 border-muted",
  progress: "bg-accent",
  attention: "bg-warning",
  success: "bg-success",
  danger: "bg-danger",
};
const TEXT: Record<Tone, string> = {
  neutral: "text-muted",
  progress: "text-accent",
  attention: "text-warning",
  success: "text-success",
  danger: "text-danger",
};

export function StatusBadge({ group, value }: { group: LabelGroup; value: string }) {
  const [text, tone] = labelFor(group, value);
  return (
    <span className={`inline-flex items-center gap-2 text-sm font-medium ${TEXT[tone]}`}>
      <span aria-hidden="true" className={`size-2 shrink-0 rounded-full ${DOTS[tone]}`} />
      {text}
    </span>
  );
}
