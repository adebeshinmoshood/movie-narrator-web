import { Clock3, PlayCircle, RefreshCw } from "lucide-react"
import { useTask } from "@/hooks/useTask"

export function SavedTasksPanel() {
  const { tasks, selectTask } = useTask()
  const saved = tasks.filter((task) => ["paused", "running", "cancelling"].includes(task.status))
  return <section className="mx-auto max-w-4xl space-y-4 px-4 py-8">
    <header><h2 className="text-2xl font-semibold text-slate-100">Saved Tasks</h2><p className="mt-1 text-sm text-slate-400">Paused, running and interrupted work stays here until it is completed or cancelled. Open a task to inspect it and continue when available.</p></header>
    {saved.length === 0 ? <div className="rounded-xl border border-slate-800 p-6 text-center text-sm text-slate-400">No unfinished saved tasks.</div> :
      <div className="space-y-2">{saved.map((task) => <button key={task.task_id} type="button" onClick={() => selectTask(task.task_id)} className="flex w-full items-center justify-between gap-3 rounded-xl border border-slate-700 bg-slate-900/60 p-4 text-left hover:border-sky-500">
        <span className="min-w-0"><span className="flex items-center gap-2 text-sm font-medium text-sky-300"><Clock3 className="h-4 w-4" /> {task.task_id}</span><span className="mt-1 block truncate text-xs text-slate-400">{task.current_step || "Saved task"}</span></span>
        <span className="flex shrink-0 items-center gap-1 text-xs text-slate-300"><PlayCircle className="h-3.5 w-3.5" /> Open task</span>
      </button>)}</div>}
    <p className="text-xs text-slate-500"><RefreshCw className="mr-1 inline h-3 w-3" /> Task records are restored from the backend task manifests.</p>
  </section>
}
