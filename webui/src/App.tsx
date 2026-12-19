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
import { useWebSocket } from "@/hooks/useWebSocket"
import { createTask, cancelTask as cancelTaskApi, continueTask as continueTaskApi, retryTask as retryTaskApi } from "@/lib/api"
import type { FormSubmitData, TaskStatus, WsMessage } from "@/types"

type AppStatus = "idle" | TaskStatus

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

export function App() {
  const [status, setStatus] = useState<AppStatus>("idle")
  const [taskId, setTaskId] = useState<string | null>(null)
  const [currentStep, setCurrentStep] = useState("")
  const [logText, setLogText] = useState("")
  const [artifacts, setArtifacts] = useState<string[]>([])
  const [error, setError] = useState<string | null>(null)
  const [videoPath, setVideoPath] = useState<string | null>(null)
  const [formData, setFormData] = useState<FormSubmitData>(DEFAULT_FORM)
  const [section, setSection] = useState<"create" | "library" | "discovery" | "clips" | "thumbnail" | "publishing" | "settings">("create")

  useEffect(() => {
    const handleMovieSelection = (event: Event) => {
      const title = (event as CustomEvent<string>).detail
      if (typeof title === "string" && title.trim()) {
        setFormData((previous) => ({ ...previous, movie: title.trim() }))
        setSection("create")
      }
    }
    window.addEventListener("mn:use-movie", handleMovieSelection)
    return () => window.removeEventListener("mn:use-movie", handleMovieSelection)
  }, [])

  // Stable onMessage callback — only depends on stable setState functions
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

  // Only keep WebSocket active while the task is running.
  // When the task reaches a terminal state, pass null so the hook
  // tears down the connection and stops initiating new ones.
  const wsTaskId = status === "running" ? taskId : null
  const { connected, sendCancel } = useWebSocket(wsTaskId, onMessage)

  // Only surface the connected indicator while the task is running;
  // prevents flicker from residual reconnection attempts after completion.
  const displayConnected = status === "running" && connected

  const startTask = useCallback(
    async (data: FormSubmitData, video?: File, bgm?: File) => {
      // Persist form data so "New Run" preserves user input
      setFormData(data)
      // Narration output is always English, independently of the UI language.
      const res = await createTask({ ...data, lang: "en" }, video, bgm)
      setTaskId(res.task_id)
      setStatus("running")
      setCurrentStep("")
      setLogText("")
      setArtifacts([])
      setError(null)
      setVideoPath(null)
    },
    [],
  )

  const resetTask = useCallback(() => {
    setStatus("idle")
    setTaskId(null)
    setCurrentStep("")
    setLogText("")
    setArtifacts([])
    setError(null)
    setVideoPath(null)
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
    status,
    taskId,
    currentStep,
    logText,
    artifacts,
    error,
    videoPath,
    connected: displayConnected,
    formData,
    setFormData,
    startTask,
    resetTask,
    cancelTask: handleCancelTask,
    continueTask: handleContinueTask,
    retryTask: handleRetryTask,
  }

  return (
    <TaskContext.Provider value={contextValue}>
      <div className="flex min-h-screen flex-col bg-background">
        <Header />
        <nav className="flex flex-wrap gap-2 border-b border-border bg-surface/30 px-4 py-3 sm:px-6">
          {([
            ["create", "Create"],
            ["library", "Media Library"],
            ["discovery", "Movie Discovery"],
            ["clips", "Clip Editor"],
            ["thumbnail", "Thumbnail Studio"],
            ["publishing", "Publishing Studio"],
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
            ? status === "idle" ? <CreatePanel /> : <MonitorPanel />
            : section === "settings" ? <SettingsPanel /> : <StudioPanels section={section} />}
        </main>
        <Footer />
      </div>
    </TaskContext.Provider>
  )
}

export default App
