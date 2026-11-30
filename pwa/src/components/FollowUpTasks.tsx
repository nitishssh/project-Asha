import { useState } from "react";
import type { FollowUpTask, HouseholdVisit, PersonaId } from "../types/asha";
import { generateUuidV4 } from "../lib/storage";

interface Props {
  ownerId: PersonaId;
  visits: HouseholdVisit[];
  tasks: FollowUpTask[];
  onCreate: (task: FollowUpTask) => void;
  onComplete: (id: string) => void;
}

export function FollowUpTasks({ ownerId, visits, tasks, onCreate, onComplete }: Props) {
  const [visitId, setVisitId] = useState("");
  const [dueDate, setDueDate] = useState("");
  const [note, setNote] = useState("");

  return (
    <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-4">
      <h3 className="font-bold text-slate-900">Follow-up tasks</h3>
      {visits.length > 0 && (
        <form className="flex flex-wrap items-end gap-3" onSubmit={(event) => {
          event.preventDefault();
          if (!visits.some((visit) => visit.id === visitId) || !dueDate || !note.trim()) return;
          onCreate({ id: generateUuidV4(), visitId, ownerId, dueDate, note: note.trim(), status: "open" });
          setVisitId("");
          setDueDate("");
          setNote("");
        }}>
          <label className="grid gap-1 text-sm">Visit
            <select className="rounded border p-2" required value={visitId} onChange={(event) => setVisitId(event.target.value)}>
              <option value="">Select a completed visit</option>
              {visits.map((visit) => <option key={visit.id} value={visit.id}>{visit.patient_name}</option>)}
            </select>
          </label>
          <label className="grid gap-1 text-sm">Due date
            <input className="rounded border p-2" type="date" required value={dueDate} onChange={(event) => setDueDate(event.target.value)} />
          </label>
          <label className="grid gap-1 text-sm">Task
            <input className="rounded border p-2" required maxLength={240} value={note} onChange={(event) => setNote(event.target.value)} />
          </label>
          <button className="min-h-[44px] rounded bg-slate-900 px-3 text-sm font-bold text-white" type="submit">Create follow-up</button>
        </form>
      )}
      {tasks.length === 0 ? <p className="text-sm text-slate-600">No follow-up tasks yet.</p> : (
        <ul className="space-y-2">
          {tasks.map((task) => (
            <li className="flex flex-wrap items-center justify-between gap-2 rounded border p-2 text-sm" key={task.id}>
              <div>
                <p className="font-medium">{task.note}</p>
                <p>{visits.find((visit) => visit.id === task.visitId)?.patient_name ?? task.visitId} · Owner {task.ownerId} · Due {task.dueDate} · {task.status === "open" ? "Open" : "Completed"}</p>
              </div>
              {task.status === "open" && (
                <button className="min-h-[44px] rounded border px-3" type="button" onClick={() => onComplete(task.id)}>Mark complete</button>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
