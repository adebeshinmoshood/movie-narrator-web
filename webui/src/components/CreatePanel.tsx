import { useRef, useState } from "react"
import { Film, FileVideo, Loader2, Sparkles, Upload, X } from "lucide-react"
import { useTask } from "@/hooks/useTask"
import type { FormSubmitData } from "@/types"

const GEMINI_MODELS = [
  { value: "gemini-3.8-flash", label: "Gemini 3.8 Flash · Recommended" },
  { value: "gemini-3.7-flash", label: "Gemini 3.7 Flash" },
  { value: "gemini-3.6-flash", label: "Gemini 3.6 Flash" },
  { value: "gemini-3.5-flash-lite", label: "Gemini 3.5 Flash-Lite · Lightweight" },
]
const STYLES = [
  { value: "Balanced cinematic storyteller narration", label: "Balanced storyteller", hint: "Natural, engaging storytelling for any genre" },
  { value: "Action narration: energetic, vivid, precise and fast-paced", label: "Action", hint: "Dynamic movement, fights and high-energy moments" },
  { value: "Comedy narration: witty, playful and well-timed, strictly grounded in visible events", label: "Comedy", hint: "Playful delivery without inventing jokes or dialogue" },
  { value: "Cinematic narration: immersive, polished and dramatic", label: "Cinematic", hint: "Atmosphere, momentum and dramatic flow" },
  { value: "Emotional narration: warm, empathetic and expressive", label: "Emotional", hint: "Character moments and emotional beats" },
  { value: "Suspense narration: tense, gripping and carefully paced", label: "Suspense", hint: "Build tension without revealing later events early" },
  { value: "Documentary narration: clear, factual and measured", label: "Documentary", hint: "Grounded, informative and precise" },
  { value: "Anime-style narration: expressive, energetic and vivid, without inventing lore", label: "Anime-style", hint: "Expressive delivery while respecting what the video shows" },
]

export function CreatePanel() {
  const { startTask, formData, setFormData } = useTask()
  const inputRef = useRef<HTMLInputElement>(null)
  const [videoFile, setVideoFile] = useState<File | null>(null)
  const [bgmFile, setBgmFile] = useState<File | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState("")

  const update = (patch: Partial<FormSubmitData>) => setFormData(previous => ({ ...previous, ...patch, content_mode: "full_length", research: false, no_clips: true, lang: "en" }))
  const chooseVideo = (file: File | null) => {
    setVideoFile(file)
    if (file && !formData.movie.trim()) {
      const title = file.name.replace(/\.[^.]+$/, "").replace(/[._-]+/g, " ").trim()
      update({ movie: title || "My Video" })
    }
  }
  const submit = async () => {
    if (!videoFile) { setError("Choose a source video first."); return }
    const movie = formData.movie.trim() || videoFile.name.replace(/\.[^.]+$/, "")
    setSubmitting(true); setError("")
    try {
      await startTask({ ...formData, movie, content_mode: "full_length", research: false, no_clips: true, lang: "en" }, videoFile, bgmFile || undefined)
    } catch (e) { setError(e instanceof Error ? e.message : "Could not start narration.") }
    finally { setSubmitting(false) }
  }

  return <div className="mx-auto max-w-3xl space-y-6 px-4 py-8">
    <div className="space-y-2">
      <div className="flex items-center gap-2 text-pink-300"><Film className="h-5 w-5"/><span className="text-xs font-semibold uppercase tracking-[.2em]">Movie Narrator</span></div>
      <h2 className="text-3xl font-bold tracking-tight text-slate-50">Turn the entire video into a story.</h2>
      <p className="max-w-2xl text-sm leading-6 text-slate-400">Upload a video. Gemini watches the complete footage and writes the timestamped narration. The configured speech provider (including Xiaomi MiMo when enabled) handles voice generation; the existing render pipeline produces the finished video.</p>
    </div>

    <section className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/50 p-5 sm:p-6">
      <div>
        <h3 className="font-semibold text-slate-100">1. Source video</h3>
        <p className="mt-1 text-xs text-slate-400">Full-length narration is automatic. No movie breakdown or trailer mode.</p>
      </div>
      <input ref={inputRef} type="file" accept="video/*,.mp4,.mkv,.mov,.webm,.avi" className="hidden" onChange={e => chooseVideo(e.target.files?.[0] || null)} />
      <button type="button" onClick={() => inputRef.current?.click()} onDragOver={e => e.preventDefault()} onDrop={e => { e.preventDefault(); chooseVideo(e.dataTransfer.files?.[0] || null) }} className="flex min-h-36 w-full flex-col items-center justify-center gap-3 rounded-xl border border-dashed border-slate-600 bg-slate-950/60 px-4 py-6 text-center transition hover:border-pink-500 hover:bg-pink-500/5">
        {videoFile ? <><FileVideo className="h-8 w-8 text-pink-400"/><span className="max-w-full truncate text-sm font-medium text-slate-100">{videoFile.name}</span><span className="text-xs text-slate-400">{(videoFile.size / 1024 / 1024).toFixed(1)} MB · Click to replace</span></> : <><Upload className="h-8 w-8 text-slate-400"/><span className="text-sm font-medium text-slate-200">Choose or drop your video here</span><span className="text-xs text-slate-500">MP4, MKV, MOV, WEBM, AVI</span></>}
      </button>
      {videoFile && <button type="button" onClick={() => { setVideoFile(null); if (inputRef.current) inputRef.current.value = "" }} className="inline-flex items-center gap-1 text-xs text-slate-400 hover:text-red-300"><X className="h-3 w-3"/>Remove video</button>}
      <label className="block space-y-1.5 text-sm text-slate-300">Video title<input value={formData.movie} onChange={e => update({ movie: e.target.value })} placeholder="Automatically taken from the filename" className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2.5 text-slate-100 outline-none focus:border-pink-500"/></label>
    </section>

    <section className="space-y-3 rounded-2xl border border-slate-800 bg-slate-900/50 p-5 sm:p-6">
      <div><h3 className="font-semibold text-slate-100">2. Background music (optional)</h3><p className="mt-1 text-xs text-slate-400">Choose your own music file. It will be uploaded with this task and passed to the existing background-music pipeline.</p></div>
      <input id="mn-bgm-file" type="file" accept="audio/*,.mp3,.wav,.m4a,.aac,.ogg,.flac" className="block w-full text-sm text-slate-300 file:mr-3 file:rounded-lg file:border-0 file:bg-slate-800 file:px-4 file:py-2 file:text-slate-200 hover:file:bg-slate-700" onChange={e => setBgmFile(e.target.files?.[0] || null)} />
      {bgmFile && <div className="flex items-center justify-between gap-3 rounded-lg border border-slate-700 bg-slate-950/60 p-3"><span className="min-w-0 truncate text-xs text-slate-300">Selected: {bgmFile.name} · {(bgmFile.size / 1024 / 1024).toFixed(1)} MB</span><button type="button" onClick={() => { setBgmFile(null); const input = document.getElementById("mn-bgm-file") as HTMLInputElement | null; if (input) input.value = "" }} className="shrink-0 text-xs text-red-300">Remove</button></div>}
    </section>

    <section className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/50 p-5 sm:p-6">
      <div><h3 className="font-semibold text-slate-100">3. Narration style</h3><p className="mt-1 text-xs text-slate-400">Choose how the story should be told. Visual facts and event order remain grounded in the source.</p></div>
      <div className="grid gap-2 sm:grid-cols-2">{STYLES.map(style => <button key={style.label} type="button" onClick={() => update({ style: style.value })} className={`rounded-xl border p-3 text-left transition ${formData.style === style.value ? "border-pink-500 bg-pink-500/10" : "border-slate-700 bg-slate-950/40 hover:border-slate-500"}`}><span className="block text-sm font-medium text-slate-100">{style.label}</span><span className="mt-1 block text-xs leading-5 text-slate-400">{style.hint}</span></button>)}</div>
    </section>

    <section className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/50 p-5 sm:p-6">
      <div><h3 className="font-semibold text-slate-100">4. Voice and video</h3><p className="mt-1 text-xs text-slate-400">Use the configured speech provider and preserve the existing audio and rendering pipeline.</p></div>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="space-y-1.5 text-sm text-slate-300">Voice<input value={formData.voice} onChange={e => update({ voice: e.target.value })} placeholder="Use configured default" className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2.5 text-slate-100"/></label>
        <label className="space-y-1.5 text-sm text-slate-300">Video format<select value={formData.format} onChange={e => update({ format: e.target.value as "16:9" | "9:16" })} className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2.5 text-slate-100"><option value="16:9">Landscape · 16:9</option><option value="9:16">Vertical · 9:16</option></select></label>
      </div>
    </section>

    <section className="space-y-3 rounded-2xl border border-slate-800 bg-slate-900/50 p-5 sm:p-6">
      <div><h3 className="font-semibold text-slate-100">5. Gemini video model</h3><p className="mt-1 text-xs text-slate-400">Choose the exact Gemini model for this generation. The selected model is locked for the entire analysis.</p></div>
      <select value={formData.gemini_model} onChange={e => update({ gemini_model: e.target.value })} className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2.5 text-sm text-slate-100">{GEMINI_MODELS.map(model => <option key={model.value} value={model.value}>{model.label}</option>)}</select>
      <p className="text-xs leading-5 text-slate-500">Temporary 503 / high-demand errors are retried on the selected model. Movie Narrator never silently switches to another model.</p>
    </section>

    {error && <p role="alert" className="rounded-lg border border-red-900 bg-red-950/40 p-3 text-sm text-red-300">{error}</p>}
    <button type="button" onClick={submit} disabled={submitting || !videoFile} className="flex w-full items-center justify-center rounded-xl bg-pink-600 px-5 py-4 text-base font-semibold text-white transition hover:bg-pink-500 disabled:cursor-not-allowed disabled:opacity-50">{submitting ? <><Loader2 className="mr-2 h-5 w-5 animate-spin"/>Starting full-length narration…</> : <><Sparkles className="mr-2 h-5 w-5"/>Generate full-length narration</>}</button>
  </div>
}
