import { Link } from "react-router";

import { apiPatch } from "../../api/client";
import { useChange } from "../../api/queries";
import type { Task } from "../../api/types";
import { ChangeError } from "../../components/Feedback";
import { formatDateTime } from "../../lib/format";

export function TaskList({ tasks, showSource = false }: { tasks: Task[]; showSource?: boolean }) {
  const change = useChange((task: Task) =>
    apiPatch<Task>(`/tasks/${task.id}`, { status: task.status === "open" ? "done" : "open" }),
  );
  return (
    <>
      <ChangeError error={change.error} />
      <ul className="divide-y divide-line">
        {tasks.map((task) => {
          const isLate = task.status === "open" && new Date(task.due_at) < new Date();
          return (
            <li key={task.id} className="flex gap-3 py-3 first:pt-0 last:pb-0">
              <input
                type="checkbox"
                id={`task-${task.id}`}
                checked={task.status === "done"}
                disabled={change.isPending}
                onChange={() => change.mutate(task)}
                className="mt-1 size-4 shrink-0 accent-accent"
              />
              <div className="min-w-0">
                <label
                  htmlFor={`task-${task.id}`}
                  className={`break-words ${task.status === "done" ? "text-muted line-through" : "font-medium"}`}
                >
                  {task.title}
                </label>
                {task.notes && <p className="text-sm break-words text-muted">{task.notes}</p>}
                <p className={`text-sm ${isLate ? "text-danger" : "text-muted"}`}>
                  {isLate ? "Was due" : "Due"} {formatDateTime(task.due_at)}
                  {showSource && task.enquiry_id && (
                    <>
                      {" "}
                      <Link to={`/app/enquiries/${task.enquiry_id}`} className="text-accent underline">
                        Open enquiry
                      </Link>
                    </>
                  )}
                </p>
              </div>
            </li>
          );
        })}
      </ul>
    </>
  );
}
