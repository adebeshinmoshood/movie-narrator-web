import type { FormSubmitData, TaskCreateResponse, TaskStatusResponse, TaskSummary } from "@/types"

export const API_BASE = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "")

export async function createTask(data: FormSubmitData, video?: File, bgm?: File): Promise<TaskCreateResponse> {
  const formData = new FormData()
  Object.entries(data).forEach(([key, value]) => {
    if (typeof value === "boolean") formData.append(key, value ? "true" : "false")
    else if (value !== undefined && value !== null) formData.append(key, String(value))
  })
  if (video) formData.append("video", video)
  if (bgm) formData.append("bgm", bgm)
  const res = await fetch(`${API_BASE}/api/tasks`, { method: "POST", body: formData })
  if (!res.ok) { const err = await res.json().catch(() => ({ detail: res.statusText })); throw new Error(err.detail || `HTTP ${res.status}`) }
  return res.json()
}

export async function getTasks(): Promise<TaskSummary[]> {
  const res = await fetch(`${API_BASE}/api/tasks`, { cache: "no-store" })
  if (!res.ok) { const err = await res.json().catch(() => ({ detail: res.statusText })); throw new Error(err.detail || `HTTP ${res.status}`) }
  const payload = await res.json()
  return Array.isArray(payload.tasks) ? payload.tasks : []
}

export async function getTask(taskId: string): Promise<TaskStatusResponse> {
  const res = await fetch(`${API_BASE}/api/tasks/${taskId}`, { cache: "no-store" })
  if (!res.ok) { const err = await res.json().catch(() => ({ detail: res.statusText })); throw new Error(`HTTP ${res.status}: ${err.detail || res.statusText}`) }
  return res.json()
}

export async function continueTask(taskId: string): Promise<void> {
  const res = await fetch(`${API_BASE}/api/tasks/${taskId}/continue`, { method: "POST" })
  if (!res.ok) { const err = await res.json().catch(() => ({ detail: res.statusText })); throw new Error(err.detail || `HTTP ${res.status}`) }
}

export async function retryTask(taskId: string): Promise<void> {
  const res = await fetch(`${API_BASE}/api/tasks/${taskId}/retry`, { method: "POST" })
  if (!res.ok) { const err = await res.json().catch(() => ({ detail: res.statusText })); throw new Error(err.detail || `HTTP ${res.status}`) }
}

export async function cancelTask(taskId: string): Promise<void> {
  const res = await fetch(`${API_BASE}/api/tasks/${taskId}`, { method: "DELETE" })
  if (!res.ok) { const err = await res.json().catch(() => ({ detail: res.statusText })); throw new Error(err.detail || `HTTP ${res.status}`) }
}

export function getArtifactUrl(taskId: string): string { return `${API_BASE}/api/artifacts/${taskId}` }
export function getVideoUrl(taskId: string): string { return `${API_BASE}/api/video/${taskId}` }
export function getWsUrl(taskId: string): string {
  const configured = (import.meta.env.VITE_WS_BASE_URL || "").replace(/\/$/, "")
  if (configured) return `${configured}/ws/task/${taskId}`
  const proto = location.protocol === "https:" ? "wss:" : "ws:"
  return `${proto}//${location.host}/ws/task/${taskId}`
}

export interface EdgeTtsVoice { short_name: string; friendly_name: string; locale: string; gender: string }
export async function getEdgeTtsVoices(): Promise<EdgeTtsVoice[]> {
  const res = await fetch(`${API_BASE}/api/tts/voices`, { cache: "no-store" })
  if (!res.ok) { const err = await res.json().catch(() => ({ detail: res.statusText })); throw new Error(err.detail || `HTTP ${res.status}`) }
  const payload = await res.json()
  return Array.isArray(payload.voices) ? payload.voices : []
}
