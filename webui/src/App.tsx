import {
  createContext,
  useState,
  useCallback,
  useEffect,
  type Dispatch,
  type SetStateAction,
} from "react"
import { Header } from "@/components/Header"
import { Footer } from "@/components/Footer"
import { CreatePanel } from "@/components/CreatePanel"
import { MonitorPanel } from "@/components/MonitorPanel"
import { StudioPanels } from "@/components/StudioPanels"
import { SettingsPanel } from "@/components/SettingsPanel"
import { DirectPublishPanel } from "@/components/DirectPublishPanel"
import { FailedTasksPanel } from "@/components/FailedTasksPanel"
import { SavedTasksPanel } from "@/components/SavedTasksPanel"
import { CancelledTasksPanel } from "@/components/CancelledTasksPanel"
import { FinishedTasksPanel } from "@/components/FinishedTasksPanel"
import { useWebSocket } from "@/hooks/useWebSocket"
import { createTask, getTask, getTasks, cancelTask as cancelTaskApi, continueTask as continueTaskApi, retryTask as retryTaskApi } from "@/lib/api"
import type { FormSubmitData, TaskStatus, TaskStatusResponse, TaskSummary, WsMessage } from "@/types"

type AppStatus = "idle" | TaskStatus
type AppSection = "create" | "monitor" | "saved" | "cancelled" | "finished" | "failed" | "library" | "publish" | "settings"

const TASK_ID_STORAGE_KEY = "movie-narrator:last-task-id"

const DEFAULT_FORM: FormSubmitData = {
  movie: "",
  style: "Balanced cinematic storyteller narration",
  content_mode: "full_length",
  duration: 60,
  voice: "",
  format: "16:9",
  library_dir: "",
  research: false,
  no_bgm: false,
  no_clips: true,
  strict: false,
  subtitle_lang: "",
  subtitle_mode: "original",
  narration_preset: "",
  translate_provider: "",
  lang: "en",
  reference_params: "",
  gemini_model: "gemini-3.8-flash",
}

export interface TaskContextValue {
  status: AppStatus
  taskId: string | null
  currentStep: string
  logText: string
  artifacts: string[]
  error: string | null
  videoPath: string | null
  tasks: TaskSummary[]
  selectTask: (id: string) => void
  connected: boolean
  formData: FormSubmitData
  setFormData: Dispatch<SetStateAction<FormSubmitData>>
  startTask: (data: FormSubmitData, video?: File, bgm?: File) => Promise<void>
  resetTask: () => void
  cancelTask: () => void
  continueTask: () => void
  retryTask: () => void
}

export const TaskContext = createContext<TaskContextValue | null>(null)

function applyTaskSnapshot(
  task: TaskStatusResponse,
  setters: {
    setTaskId: (value: string | null) => void
    setStatus: (value: AppStatus) => void
    setCurrentStep: (value: string) => void
    setLogText: (value: string) => void
    setArtifacts: (value: string[]) => void
    setError: (value: string | null) => void
    setVideoPath: (value: string | null) => void
  },
) {
  setters.setTaskId(task.task_id)
  setters.setStatus(task.status)
  setters.setCurrentStep(task.current_step || "")
  setters.setLogText(task.log || "")
  setters.setArtifacts(task.artifacts || [])
  setters.setError(task.error || null)
  setters.setVideoPath(task.video_path || null)
}

export function App() {
  const [status, setStatus] = useState<AppStatus>("idle")
  const [taskId, setTaskId] = useState<string | null>(null)
  const [currentStep, setCurrentStep] = useState("")
  const [logText, setLogText] = useState("")
  const [artifacts, setArtifacts] = useState<string[]>([])
  const [error, setError] = useState<string | null>(null)
  const [videoPath, setVideoPath] = useState<string | null>(null)
  const [tasks, setTasks] = useState<TaskSummary[]>([])
  const [formData, setFormData] = useState<FormSubmitData>(DEFAULT_FORM)
  const [section, setSection] = useState<AppSection>("create")

  const refreshTaskList = useCallback(async () => {
    try {
      const items = await getTasks()
      setTasks(items)
      return items
    } catch {
      return []
    }
  }, [])

  // Restore the most recent task and every saved task after a refresh.
  // The backend task manifests are authoritative; the monitor list is rebuilt
  // from disk and does not depend on a single browser-stored task ID.
  useEffect(() => {
    let active = true
    let savedTaskId: string | null = null
    try {
      savedTaskId = window.localStorage.getItem(TASK_ID_STORAGE_KEY)
    } catch {}
    getTasks().then(async (items) => {
      if (!active) return
      setTasks(items)
      const saved = items.find((item) => item.task_id === savedTaskId)
      const preferred =
        (saved && saved.status === "running" ? saved : undefined) ||
        items.find((item) => item.status === "running")
      if (!preferred) {
        if (saved?.status === "paused") setSection("saved")
        else if (saved?.status === "cancelled") setSection("cancelled")
        else if (saved?.status === "done") setSection("finished")
        else if (saved?.status === "failed" || items.some((item) => item.status === "failed")) setSection("failed")
        else setSection("create")
        return
      }
      try {
        const task = await getTask(preferred.task_id)
        if (!active) return
        applyTaskSnapshot(task, {
          setTaskId, setStatus, setCurrentStep, setLogText, setArtifacts, setError, setVideoPath,
        })
        try { window.localStorage.setItem(TASK_ID_STORAGE_KEY, task.task_id) } catch {}
        setSection("monitor")
      } catch (err) {
        if (!active) return
        setTaskId(preferred.task_id)
        setStatus(preferred.status)
        setError(err instanceof Error ? `Could not restore saved task: ${err.message}` : "Could not restore saved task.")
        setSection("monitor")
      }
    }).catch(() => {})
    return () => { active = false }
  }, [])

  // REST polling is a fallback to WebSocket streaming. It keeps the monitor
  // current when a browser/proxy rejects or drops the WebSocket connection.
  useEffect(() => {
    if (!taskId || status !== "running") return
    let active = true
    const poll = async () => {
      try {
        const task = await getTask(taskId)
        if (active) {
          applyTaskSnapshot(task, {
            setTaskId, setStatus, setCurrentStep, setLogText, setArtifacts, setError, setVideoPath,
          })
          if (task.status === "failed") setSection("failed")
          else if (task.status === "done") setSection("finished")
          else if (task.status === "cancelled") setSection("cancelled")
          else if (task.status === "paused") setSection("saved")
          void refreshTaskList()
        }
      } catch {
        // A transient polling error must not discard the currently displayed task.
      }
    }
    void poll()
    const timer = window.setInterval(() => { void poll() }, 2000)
    return () => {
      active = false
      window.clearInterval(timer)
    }
  }, [taskId, status, refreshTaskList])

  const onMessage = useCallback((msg: WsMessage) => {
    if (msg.type === "progress") {
      if (msg.step) setCurrentStep(msg.step)
      if (msg.log !== undefined) setLogText(msg.log)
    } else if (msg.type === "terminal") {
      if (msg.status) {
        setStatus(msg.status)
        if (msg.status === "failed") setSection("failed")
        else if (msg.status === "done") setSection("finished")
        else if (msg.status === "cancelled") setSection("cancelled")
        else if (msg.status === "paused") setSection("saved")
      }
      if (msg.artifacts) setArtifacts(msg.artifacts)
      if (msg.error !== undefined) setError(msg.error)
      if (msg.video_path !== undefined) setVideoPath(msg.video_path)
      void refreshTaskList()
    }
  }, [refreshTaskList])

  const wsTaskId = status === "running" ? taskId : null
  const { connected, sendCancel } = useWebSocket(wsTaskId, onMessage)
  const displayConnected = status === "running" && connected

  const startTask = useCallback(
    async (data: FormSubmitData, video?: File, bgm?: File) => {
      setFormData(data)
      const res = await createTask({ ...data, lang: "en" }, video, bgm)
      try { window.localStorage.setItem(TASK_ID_STORAGE_KEY, res.task_id) } catch {}
      setTaskId(res.task_id)
      setStatus("running")
      setCurrentStep("")
      setLogText("")
      setArtifacts([])
      setError(null)
      setVideoPath(null)
      setSection("monitor")
      void refreshTaskList()
    },
    [refreshTaskList],
  )

  // "New Run" returns to creation without deleting any saved task.
  // Task Monitor can always reopen unfinished or completed task records.
  const resetTask = useCallback(() => {
    setSection("create")
  }, [])

  const handleCancelTask = useCallback(() => {
    if (!taskId) return
    sendCancel()
    cancelTaskApi(taskId).then(async () => {
      const task = await getTask(taskId)
      applyTaskSnapshot(task, {
        setTaskId, setStatus, setCurrentStep, setLogText, setArtifacts, setError, setVideoPath,
      })
      setSection("cancelled")
      void refreshTaskList()
    }).catch((err) => {
      setError(err instanceof Error ? err.message : "Could not cancel task")
    })
  }, [taskId, sendCancel, refreshTaskList])

  const handleContinueTask = useCallback(() => {
    if (!taskId) return
    continueTaskApi(taskId).then(() => {
      setStatus("running")
      setError(null)
    }).catch((err) => setError(err instanceof Error ? err.message : "Could not continue task"))
  }, [taskId])

  const handleRetryTask = useCallback(() => {
    if (!taskId) return
    retryTaskApi(taskId).then(() => {
      setStatus("running")
      setError(null)
    }).catch((err) => setError(err instanceof Error ? err.message : "Could not retry failed stage"))
  }, [taskId])

  const selectTask = useCallback((id: string) => {
    getTask(id).then((task) => {
      applyTaskSnapshot(task, {
        setTaskId, setStatus, setCurrentStep, setLogText, setArtifacts, setError, setVideoPath,
      })
      try { window.localStorage.setItem(TASK_ID_STORAGE_KEY, id) } catch {}
      if (task.status === "running" || task.status === "cancelling") setSection("monitor")
      else if (task.status === "paused") setSection("saved")
      else if (task.status === "cancelled") setSection("cancelled")
      else if (task.status === "done") setSection("finished")
      else if (task.status === "failed") setSection("failed")
    }).catch((err) => {
      setError(err instanceof Error ? err.message : "Could not open saved task")
    })
  }, [])

  const contextValue: TaskContextValue = {
    status, taskId, currentStep, logText, artifacts, error, videoPath,
    connected: displayConnected, tasks, selectTask, formData, setFormData, startTask, resetTask,
    cancelTask: handleCancelTask, continueTask: handleContinueTask, retryTask: handleRetryTask,
  }

  return (
    <TaskContext.Provider value={contextValue}>
      <div className="flex min-h-screen flex-col bg-background">
        <Header />
        <nav className="flex flex-wrap gap-2 border-b border-border bg-surface/30 px-4 py-3 sm:px-6">
          {([
            ["create", "Create narration"],
            ["monitor", "Task Monitor"],
            ["saved", `Saved Tasks (${tasks.filter((task) => ["paused", "running", "cancelling"].includes(task.status)).length})`],
            ["cancelled", `Cancelled Tasks (${tasks.filter((task) => task.status === "cancelled").length})`],
            ["finished", `Finished Tasks (${tasks.filter((task) => task.status === "done").length})`],
            ["failed", `Failed Tasks (${tasks.filter((task) => task.status === "failed").length})`],
            ["library", "Media Library"],
            ["publish", "Direct Publish"],
            ["settings", "Settings"],
          ] as const).map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setSection(key)}
              className={`rounded-lg px-3 py-2 text-sm transition-colors ${section === key ? "bg-pink-500/15 text-pink-300" : "text-slate-400 hover:bg-surface hover:text-slate-100"}`}
            >
              {label}
            </button>
          ))}
        </nav>
        <main className="flex-1">
          {section === "create"
            ? <CreatePanel />
            : section === "monitor"
              ? taskId ? <MonitorPanel /> : (
                <div className="mx-auto max-w-4xl px-4 py-12 text-center text-slate-400">
                  No saved task yet. Start a task from Create and it will appear here.
                </div>
              )
              : section === "saved" ? <SavedTasksPanel />
              : section === "cancelled" ? <CancelledTasksPanel />
              : section === "finished" ? <FinishedTasksPanel />
              : section === "failed" ? <FailedTasksPanel />
              : section === "publish" ? <DirectPublishPanel taskId={taskId} taskStatus={status} />
              : section === "settings" ? <SettingsPanel /> : <StudioPanels section="library" />}
        </main>
        <Footer />
      </div>
    </TaskContext.Provider>
  )
}

export default App
