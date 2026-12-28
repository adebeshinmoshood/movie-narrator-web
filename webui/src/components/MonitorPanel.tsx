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
  const { taskId, status, currentStep, logText, connected, cancelTask, continueTask, retryTask, error,  } = useTask()

  const isRunning = status === "running" || status === "cancelling"
  const canCancel = status === "running" || status === "paused"
  const isCancelling = status === "cancelling"
  const needsScriptApproval = status === "paused"
  const canRetry = status === "failed"
  return (
    <div className="mx-auto max-w-4xl space-y-4 px-4 py-8">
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
