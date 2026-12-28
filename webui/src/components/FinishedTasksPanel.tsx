import { CheckCircle2, FolderOpen } from "lucide-react"
import { useTask } from "@/hooks/useTask"

export function FinishedTasksPanel() {
  const { tasks, selectTask } = useTask()
  const finished = tasks.filter((task) => task.status === "done")
  return <section className="mx-auto max-w-4xl space-y-4 px-4 py-8">
    <header><h2 className="text-2xl font-semibold text-slate-100">Finished Tasks</h2><p className="mt-1 text-sm text-slate-400">Successfully completed tasks are retained here with their output files and task records.</p></header>
    {finished.length === 0 ? <div className="rounded-xl border border-slate-800 p-6 text-center text-sm text-slate-400">No finished tasks yet.</div> :
      <div className="space-y-2">{finished.map((task) => <button key={task.task_id} type="button" onClick={() => selectTask(task.task_id)} className="flex w-full items-center justify-between gap-3 rounded-xl border border-emerald-900/60 bg-slate-900/60 p-4 text-left hover:border-emerald-600">
        <span className="min-w-0"><span className="flex items-center gap-2 text-sm font-medium text-emerald-300"><CheckCircle2 className="h-4 w-4" /> {task.task_id}</span><span className="mt-1 block truncate text-xs text-slate-400">{task.current_step || "Completed successfully"}</span></span>
        <span className="flex shrink-0 items-center gap-1 text-xs text-slate-300"><FolderOpen className="h-3.5 w-3.5" /> View record</span>
      </button>)}</div>}
  </section>
}
