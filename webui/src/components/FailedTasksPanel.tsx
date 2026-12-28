import { RotateCcw, AlertTriangle } from "lucide-react"
import { useTask } from "@/hooks/useTask"

export function FailedTasksPanel() {
  const { tasks, selectTask } = useTask()
  const failed = tasks.filter((task) => task.status === "failed")
  return <section className="mx-auto max-w-4xl space-y-4 px-4 py-8">
    <header><h2 className="text-2xl font-semibold text-slate-100">Failed Tasks</h2><p className="mt-1 text-sm text-slate-400">Failed runs are retained with their saved checkpoints. Select one to inspect the error and retry the failed stage.</p></header>
    {failed.length === 0 ? <div className="rounded-xl border border-slate-800 p-6 text-center text-sm text-slate-400">No failed tasks. Failed runs will appear here and remain saved until completed or cancelled.</div> :
      <div className="space-y-2">{failed.map((task) => <button key={task.task_id} type="button" onClick={() => selectTask(task.task_id)} className="flex w-full items-center justify-between gap-3 rounded-xl border border-amber-900/60 bg-slate-900/60 p-4 text-left hover:border-amber-600">
        <span className="min-w-0"><span className="flex items-center gap-2 text-sm font-medium text-amber-300"><AlertTriangle className="h-4 w-4"/> {task.task_id}</span><span className="mt-1 block truncate text-xs text-slate-400">{task.current_step || "Failed pipeline stage"}</span><span className="mt-1 block line-clamp-2 text-xs text-red-300">{task.error || "Task failed. Open to inspect details."}</span></span>
        <span className="flex shrink-0 items-center gap-1 text-xs text-slate-300"><RotateCcw className="h-3.5 w-3.5"/> Inspect / retry</span>
      </button>)}</div>}
  </section>
}
