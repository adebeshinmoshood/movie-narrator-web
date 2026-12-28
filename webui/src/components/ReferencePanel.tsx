import { useState } from "react"
import { API_BASE } from "@/lib/api"

type AnalysisResult = {
  metrics: {
    duration_sec: number
    sentence_count: number
    transcript_segments: Array<{ start: number; end: number; text: string }>
    transcription_status: string
    transcription_backend: string
    detected_language: string
    transcription_error: string
    scene_count: number
    sentences_per_minute: number
    cuts_per_minute: number
    avg_segment_duration: number
    avg_scene_duration: number
  }
  preset: string
  params: Record<string, number | string | boolean>
  report: string
  llm_calls: number
}

function formatTimestamp(seconds: number): string {
  const safe = Math.max(0, Number.isFinite(seconds) ? seconds : 0)
  const minutes = Math.floor(safe / 60)
  const remainder = safe - minutes * 60
  return String(minutes).padStart(2, "0") + ":" + remainder.toFixed(1).padStart(4, "0")
}

export function ReferencePanel() {
  const [file, setFile] = useState<File | null>(null)
  const [threshold, setThreshold] = useState("27")
  const [result, setResult] = useState<AnalysisResult | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")

  const analyze = async () => {
    if (!file) {
      setError("Choose a reference video first.")
      return
    }
    setBusy(true)
    setError("")
    setResult(null)
    const body = new FormData()
    body.append("video", file)
    body.append("scene_threshold", threshold)
    try {
      const response = await fetch(`${API_BASE}/api/reference/analyze`, { method: "POST", body })
      const payload = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(payload.detail || `HTTP ${response.status}`)
      setResult(payload as AnalysisResult)
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reference analysis failed.")
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6 px-4 py-8">
      <div>
        <h2 className="text-2xl font-semibold text-slate-50">Reference Studio</h2>
        <p className="mt-1 text-sm text-slate-400">
          Analyze an example narration video to measure its pacing, scene-cut density, and sentence rhythm.
        </p>
      </div>

      <section className="space-y-4 rounded-xl border border-slate-800 bg-surface/40 p-4">
        <label className="block text-sm text-slate-200">
          Reference video
          <input
            className="mt-2 block w-full rounded-lg border border-slate-700 bg-slate-900 p-2 text-sm"
            type="file"
            accept="video/mp4,video/x-matroska,video/quicktime,video/x-msvideo,video/webm,.mp4,.mkv,.mov,.avi,.webm"
            onChange={(event) => setFile(event.target.files?.[0] || null)}
          />
        </label>
        <label className="block max-w-xs text-sm text-slate-200">
          Scene detection threshold
          <input
            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 p-2"
            type="number"
            min="0"
            max="100"
            step="0.5"
            value={threshold}
            onChange={(event) => setThreshold(event.target.value)}
          />
        </label>
        <p className="text-xs text-slate-500">
          Analysis runs locally. Transcription and scene detection can take time on slower computers.
          It does not call your LLM provider or spend OpenRouter credits.
        </p>
        <button
          type="button"
          disabled={busy || !file || !Number.isFinite(Number(threshold)) || Number(threshold) < 0 || Number(threshold) > 100}
          onClick={() => void analyze()}
          className="rounded-lg bg-pink-600 px-4 py-2 text-sm font-medium text-white disabled:cursor-not-allowed disabled:opacity-50"
        >
          {busy ? "Analyzing reference…" : "Analyze reference"}
        </button>
      </section>

      {error && <p role="alert" className="rounded-lg border border-red-900 bg-red-950/40 p-3 text-sm text-red-300">{error}</p>}

      {result && <section className="space-y-4 rounded-xl border border-slate-800 p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="font-semibold text-slate-100">Analysis complete</h3>
            <p className="text-sm text-slate-400">Suggested preset: <span className="font-medium text-pink-300">{result.preset}</span></p>
          </div>
          <button
            type="button"
            onClick={() => window.dispatchEvent(new CustomEvent("mn:use-reference-preset", { detail: { preset: result.preset, params: result.params } }))}
            className="rounded-lg bg-pink-600 px-3 py-2 text-sm font-medium text-white"
          >
            Use preset in Create
          </button>
        </div>
        {result.metrics.transcription_status !== "ok" ? (
          <div role="status" className="rounded-lg border border-amber-800 bg-amber-950/30 p-3 text-sm text-amber-200">
            <p className="font-medium">
              {result.metrics.transcription_status === "no_speech"
                ? "No speech was detected in this video."
                : "Speech transcription is unavailable."}
            </p>
            {result.metrics.transcription_error && (
              <p className="mt-1 text-xs text-amber-300">{result.metrics.transcription_error}</p>
            )}
            <p className="mt-1 text-xs text-amber-300">
              Install the optional speech-recognition dependencies to measure narration rhythm.
              Scene detection results are still available.
            </p>
          </div>
        ) : (
          <p className="text-xs text-emerald-300">
            Speech detected{result.metrics.detected_language ? ` · Language: ${result.metrics.detected_language}` : ""}
            {result.metrics.transcription_backend ? ` · ${result.metrics.transcription_backend}` : ""}
          </p>
        )}
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          {[
            ["Duration", `${result.metrics.duration_sec.toFixed(1)} sec`],
            ["Speech segments", String(result.metrics.sentence_count)],
            ["Scenes", String(result.metrics.scene_count)],
            ["Sentences / min", result.metrics.sentences_per_minute.toFixed(1)],
            ["Cuts / min", result.metrics.cuts_per_minute.toFixed(1)],
            ["Avg. segment", `${result.metrics.avg_segment_duration.toFixed(2)} sec`],
          ].map(([label, value]) => (
            <div key={label} className="rounded-lg bg-slate-900/70 p-3">
              <p className="text-xs text-slate-500">{label}</p>
              <p className="mt-1 text-lg font-semibold text-slate-100">{value}</p>
            </div>
          ))}
        </div>
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h4 className="text-sm font-medium text-slate-200">Detected narration sentences</h4>
            <span className="text-xs text-slate-500">{result.metrics.transcript_segments.length} transcript segments</span>
          </div>
          {result.metrics.transcript_segments.length > 0 ? (
            <ol className="max-h-96 space-y-2 overflow-y-auto rounded-lg border border-slate-800 bg-slate-950/60 p-3">
              {result.metrics.transcript_segments.map((segment, index) => (
                <li key={String(segment.start) + "-" + index} className="flex gap-3 border-b border-slate-800/70 pb-2 last:border-0 last:pb-0">
                  <span className="shrink-0 font-mono text-xs text-pink-300">{formatTimestamp(segment.start)}–{formatTimestamp(segment.end)}</span>
                  <p className="min-w-0 text-sm leading-relaxed text-slate-200">{segment.text}</p>
                </li>
              ))}
            </ol>
          ) : (
            <p className="rounded-lg border border-slate-800 bg-slate-950/40 p-3 text-sm text-slate-500">No sentence transcript is available for this reference video.</p>
          )}
        </div>
        <div>
          <h4 className="mb-2 text-sm font-medium text-slate-200">Derived pipeline parameters</h4>
          <pre className="overflow-auto rounded-lg bg-slate-950 p-3 text-xs text-slate-300">{JSON.stringify(result.params, null, 2)}</pre>
        </div>
        <details className="rounded-lg border border-slate-800 p-3">
          <summary className="cursor-pointer text-sm text-slate-300">Full analysis report</summary>
          <pre className="mt-3 whitespace-pre-wrap text-xs text-slate-400">{result.report}</pre>
        </details>
      </section>}
    </div>
  )
}
