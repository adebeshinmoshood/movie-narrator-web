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
import { ReferencePanel } from "@/components/ReferencePanel"
import { useWebSocket } from "@/hooks/useWebSocket"
import { createTask, getTask, cancelTask as cancelTaskApi, continueTask as continueTaskApi, retryTask as retryTaskApi } from "@/lib/api"
import type { FormSubmitData, TaskStatus, TaskStatusResponse, WsMessage } from "@/types"

type AppStatus = "idle" | TaskStatus
type AppSection = "create" | "monitor" | "library" | "discovery" | "clips" | "thumbnail" | "publishing" | "reference" | "settings"

const TASK_ID_STORAGE_KEY = "movie-narrator:last-task-id"

const DEFAULT_FORM: FormSubmitData = {
  movie: "",
  style: "Energetic, engaging, suspenseful movie recap",
  content_mode: "recap",
  duration: 60,
  voice: "",
  format: "16:9",
  library_dir: "",
  research: true,
  no_bgm: false,
  no_clips: false,
  strict: false,
  subtitle_lang: "",
  subtitle_mode: "original",
  narration_preset: "",
  translate_provider: "",
  lang: "en",
  reference_params: "",
}

export interface TaskContextValue {
  status: AppStatus
  taskId: string | null
  currentStep: string
  logText: string
  artifacts: string[]
  error: string | null
  videoPath: string | null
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
  const [formData, setFormData] = useState<FormSubmitData>(DEFAULT_FORM)
  const [section, setSection] = useState<AppSection>("create")

  useEffect(() => {
    const handleMovieSelection = (event: Event) => {
      const title = (event as CustomEvent<string>).detail
      if (typeof title === "string" && title.trim()) {
        setFormData((previous) => ({ ...previous, movie: title.trim() }))
        setSection("create")
      }
    }
    const handleReferencePreset = (event: Event) => {
      const detail = (event as CustomEvent<{ preset: string; params: Record<string, unknown> }>).detail
      if (detail && typeof detail.preset === "string" && detail.preset.trim()) {
        setFormData((previous) => ({
          ...previous,
          narration_preset: detail.preset.trim(),
          reference_params: JSON.stringify(detail.params || {}),
        }))
        setSection("create")
      }
    }
    window.addEventListener("mn:use-movie", handleMovieSelection)
    window.addEventListener("mn:use-reference-preset", handleReferencePreset)
    return () => {
      window.removeEventListener("mn:use-movie", handleMovieSelection)
      window.removeEventListener("mn:use-reference-preset", handleReferencePreset)
    }
  }, [])

  // Restore the most recent task after a page refresh. The backend manifest is
  // authoritative; localStorage stores only the opaque task ID, never task data.
  useEffect(() => {
    let active = true
    let savedTaskId: string | null = null
    try {
      savedTaskId = window.localStorage.getItem(TASK_ID_STORAGE_KEY)
    } catch {
      return
    }
    if (!savedTaskId) return
    getTask(savedTaskId).then((task) => {
      if (!active) return
      applyTaskSnapshot(task, {
        setTaskId, setStatus, setCurrentStep, setLogText, setArtifacts, setError, setVideoPath,
      })
      setSection("monitor")
    }).catch((err) => {
      if (!active) return
      if (err instanceof Error && err.message.startsWith("HTTP 404")) {
        try { window.localStorage.removeItem(TASK_ID_STORAGE_KEY) } catch {}
        return
      }
      // Keep the saved ID on transient server/network errors so a refresh can
      // restore the task later instead of silently losing the user's run.
      setTaskId(savedTaskId)
      setStatus("failed")
      setError(err instanceof Error ? `Could not restore saved task: ${err.message}` : "Could not restore saved task.")
      setSection("monitor")
    })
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
  }, [taskId, status])

  const onMessage = useCallback((msg: WsMessage) => {
    if (msg.type === "progress") {
      if (msg.step) setCurrentStep(msg.step)
      if (msg.log !== undefined) setLogText(msg.log)
    } else if (msg.type === "terminal") {
      if (msg.status) setStatus(msg.status)
      if (msg.artifacts) setArtifacts(msg.artifacts)
      if (msg.error !== undefined) setError(msg.error)
      if (msg.video_path !== undefined) setVideoPath(msg.video_path)
    }
  }, [])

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
    },
    [],
  )

  // "New Run" returns to the creation screen but deliberately keeps the last
  // task ID, so the Task Monitor remains available until a new task replaces it.
  const resetTask = useCallback(() => {
    setSection("create")
  }, [])

  const handleCancelTask = useCallback(() => {
    if (taskId) {
      sendCancel()
      cancelTaskApi(taskId).catch(() => {})
    }
  }, [taskId, sendCancel])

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

  const contextValue: TaskContextValue = {
    status, taskId, currentStep, logText, artifacts, error, videoPath,
    connected: displayConnected, formData, setFormData, startTask, resetTask,
    cancelTask: handleCancelTask, continueTask: handleContinueTask, retryTask: handleRetryTask,
  }

  return (
    <TaskContext.Provider value={contextValue}>
      <div className="flex min-h-screen flex-col bg-background">
        <Header />
        <nav className="flex flex-wrap gap-2 border-b border-border bg-surface/30 px-4 py-3 sm:px-6">
          {([
            ["create", "Create"],
            ["monitor", "Task Monitor"],
            ["library", "Media Library"],
            ["discovery", "Movie Discovery"],
            ["clips", "Clip Editor"],
            ["thumbnail", "Thumbnail Studio"],
            ["publishing", "Publishing Studio"],
            ["reference", "Reference Studio"],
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
              : section === "settings" ? <SettingsPanel /> : section === "reference" ? <ReferencePanel /> : <StudioPanels section={section as "library" | "discovery" | "clips" | "thumbnail" | "publishing"} />}
        </main>
        <Footer />
      </div>
    </TaskContext.Provider>
  )
}

export default App
