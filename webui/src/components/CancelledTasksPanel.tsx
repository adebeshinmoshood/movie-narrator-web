import { Ban, FolderOpen } from "lucide-react"
import { useTask } from "@/hooks/useTask"

export function CancelledTasksPanel() {
  const { tasks, selectTask } = useTask()
  const cancelled = tasks.filter((task) => task.status === "cancelled")
  return <section className="mx-auto max-w-4xl space-y-4 px-4 py-8">
    <header><h2 className="text-2xl font-semibold text-slate-100">Cancelled Tasks</h2><p className="mt-1 text-sm text-slate-400">Cancelled runs are retained separately from active and failed work. Open a record to inspect its saved logs and available artifacts.</p></header>
    {cancelled.length === 0 ? <div className="rounded-xl border border-slate-800 p-6 text-center text-sm text-slate-400">No cancelled tasks.</div> :
      <div className="space-y-2">{cancelled.map((task) => <button key={task.task_id} type="button" onClick={() => selectTask(task.task_id)} className="flex w-full items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4 text-left hover:border-slate-500">
        <span className="min-w-0"><span className="flex items-center gap-2 text-sm font-medium text-slate-200"><Ban className="h-4 w-4 text-slate-400" /> {task.task_id}</span><span className="mt-1 block truncate text-xs text-slate-400">{task.current_step || "Cancelled"}</span></span>
        <span className="flex shrink-0 items-center gap-1 text-xs text-slate-300"><FolderOpen className="h-3.5 w-3.5" /> Inspect</span>
      </button>)}</div>}
  </section>
}
