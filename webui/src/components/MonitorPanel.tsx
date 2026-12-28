import { X, Wifi, WifiOff, Play, RotateCcw } from "lucide-react"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Separator } from "@/components/ui/separator"
import { ProgressTimeline } from "@/components/ProgressTimeline"
import { LogStream } from "@/components/LogStream"
import { ResultPanel } from "@/components/ResultPanel"
import { useTask } from "@/hooks/useTask"
import { useI18n } from "@/i18n"

export function MonitorPanel() {
  const { t } = useI18n()
  const { taskId, status, currentStep, logText, connected, cancelTask, continueTask, retryTask, error, tasks, selectTask } = useTask()

  const isRunning = status === "running" || status === "cancelling"
  const canCancel = status === "running" || status === "paused"
  const isCancelling = status === "cancelling"
  const needsScriptApproval = status === "paused"
  const canRetry = status === "failed"
  const monitorTasks = tasks.filter((task) => task.status !== "failed")

  return (
    <div className="mx-auto max-w-4xl space-y-4 px-4 py-8">
      {monitorTasks.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>Saved tasks ({monitorTasks.length})</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-2">
              {monitorTasks.map((task) => (
                <button
                  key={task.task_id}
                  type="button"
                  onClick={() => selectTask(task.task_id)}
                  className={`flex w-full items-center justify-between gap-3 rounded-lg border px-3 py-2 text-left text-sm transition-colors ${
                    task.task_id === taskId
                      ? "border-pink-500/50 bg-pink-500/10"
                      : "border-border bg-surface/40 hover:bg-surface"
                  }`}
                >
                  <span className="min-w-0">
                    <span className="block truncate font-mono text-xs">{task.task_id}</span>
                    <span className="block truncate text-xs text-slate-400">{task.current_step || "Waiting for task update"}</span>
                  </span>
                  <span className={`shrink-0 text-xs ${
                    task.status === "done" ? "text-emerald-400" :
                    task.status === "failed" ? "text-amber-300" :
                    task.status === "cancelled" ? "text-slate-500" : "text-sky-300"
                  }`}>{task.status}</span>
                </button>
              ))}
            </div>
            <p className="mt-3 text-xs text-slate-500">
              Failed tasks are kept separately in Failed Tasks. Other saved tasks remain available across refreshes and server restarts.
            </p>
          </CardContent>
        </Card>
      )}
      {/* Header card */}
      <Card>
        <CardHeader>
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <CardTitle>{t("monitor.title")}</CardTitle>
              {taskId && (
                <span className="rounded-full border border-border bg-surface px-2 py-0.5 font-mono text-xs text-slate-400">
                  {taskId}
                </span>
              )}
            </div>
            <div className="flex items-center gap-3">
              {/* A closed socket is expected after a task reaches a terminal state. */}
              {isRunning && (
                <div className="flex items-center gap-1.5 text-xs">
                  {connected ? (
                    <>
                      <Wifi className="h-3.5 w-3.5 text-green-400" strokeWidth={1.5} />
                      <span className="text-green-400">{t("monitor.connected")}</span>
                    </>
                  ) : (
                    <>
                      <WifiOff className="h-3.5 w-3.5 text-slate-400" strokeWidth={1.5} />
                      <span className="text-slate-400">Reconnecting…</span>
                    </>
                  )}
                </div>
              )}

              {/* Cancel button */}
              {canCancel && (
                <Button variant="destructive" size="sm" onClick={cancelTask}>
                  <X className="mr-1.5 h-4 w-4" strokeWidth={1.5} />
                  {t("monitor.cancel")}
                </Button>
              )}
              {isCancelling && (
                <span className="text-xs text-amber-300">Stopping task…</span>
              )}
            </div>
          </div>
        </CardHeader>
        <CardContent className="space-y-6">
          {needsScriptApproval && (
            <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-4 space-y-2">
              <p className="font-medium text-emerald-300">Script ready for review</p>
              <p className="text-sm text-slate-300">Review the exported script in the log and output files. Voice generation and rendering have not started.</p>
              <Button onClick={continueTask}>
                <Play className="mr-2 h-4 w-4" /> Approve script & Continue
              </Button>
            </div>
          )}
          {canRetry && (
            <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-4 space-y-2">
              <p className="font-medium text-amber-300">A pipeline stage failed</p>
              <p className="text-sm text-slate-300">Retry only the failed stage from its saved checkpoint.</p>
              <Button onClick={retryTask}>
                <RotateCcw className="mr-2 h-4 w-4" /> Retry failed stage
              </Button>
            </div>
          )}
          {error && <p className="text-sm text-red-400 whitespace-pre-wrap">{error}</p>}

          {/* Progress timeline */}
          <ProgressTimeline currentStep={currentStep} status={status} />

          <Separator />

          {/* Log stream */}
          <div className="overflow-hidden rounded-card border border-border">
            <LogStream logText={logText} />
          </div>

          <Separator />

          {/* Result panel */}
          <ResultPanel />
        </CardContent>
      </Card>
    </div>
  )
}
