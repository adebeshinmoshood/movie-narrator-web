import { useEffect, useState } from "react"
import { useTask } from "@/hooks/useTask"
import { API_BASE } from "@/lib/api"

type Section = "library" | "discovery" | "clips" | "thumbnail" | "publishing"

type LibraryItem = { name: string; path: string; kind: string; size: number }
type MovieItem = { id: number; title: string; overview: string; release_date: string; poster_path: string | null; vote_average: number | null }
type ClipItem = { id: string; name: string; start: number; end: number; aspect: string; path: string }

async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
  })
  const payload = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(payload.detail || `HTTP ${response.status}`)
  return payload as T
}

export function StudioPanels({ section }: { section: Section }) {
  const { taskId, status } = useTask()
  const [items, setItems] = useState<LibraryItem[]>([])
  const [movies, setMovies] = useState<MovieItem[]>([])
  const [clips, setClips] = useState<ClipItem[]>([])
  const [query, setQuery] = useState("")
  const [start, setStart] = useState("0")
  const [end, setEnd] = useState("30")
  const [timestamp, setTimestamp] = useState("0")
  const [aspect, setAspect] = useState("9:16")
  const [message, setMessage] = useState("")
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const [packageData, setPackageData] = useState<Record<string, unknown> | null>(null)
  const [thumbnailReady, setThumbnailReady] = useState(false)

  useEffect(() => { setThumbnailReady(false) }, [taskId])

  useEffect(() => {
    if (section !== "library") return
    api<{items: LibraryItem[]}>("/api/library").then(data => setItems(data.items)).catch(e => setError(e.message))
  }, [section])

  useEffect(() => {
    if (section !== "clips" || !taskId || status !== "done") {
      setClips([])
      return
    }
    api<{clips: ClipItem[]}>("/api/clips/" + taskId).then(data => setClips(data.clips)).catch(e => setError(e.message))
  }, [section, taskId, status])

  const run = async (action: () => Promise<void>) => {
    setBusy(true); setError(""); setMessage("")
    try { await action() } catch (e) { setError(e instanceof Error ? e.message : "Request failed") }
    finally { setBusy(false) }
  }

  const loadMovies = async (path: string) => {
    const data = await api<{ results?: unknown }>(path)
    // Never let an unexpected API response replace the list state with undefined.
    setMovies(Array.isArray(data?.results) ? data.results as MovieItem[] : [])
  }

  const requireTask = () => {
    if (!taskId || status !== "done") throw new Error("A successfully completed task is required for this studio.")
    return taskId
  }

  return (
    <div className="mx-auto max-w-5xl space-y-5 px-4 py-8">
      <div>
        <h2 className="text-2xl font-semibold text-slate-50">
          {section === "library" ? "Media Library" : section === "discovery" ? "Movie Discovery" : section === "clips" ? "Clip Editor" : section === "thumbnail" ? "Thumbnail Studio" : "Publishing Studio"}
        </h2>
        <p className="mt-1 text-sm text-slate-400">Manage generated media and prepare content without starting a new narration run.</p>
      </div>

      {section === "library" && <div className="space-y-3">
        <button className="rounded-lg border border-slate-700 px-3 py-2 text-sm" onClick={() => run(async () => setItems((await api<{items: LibraryItem[]}>("/api/library")).items))}>Refresh library</button>
        {items.map(item => <div key={item.path} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-800 p-3">
          <div><div className="font-medium text-slate-100">{item.name}</div><div className="max-w-xl truncate text-xs text-slate-500">{item.path}</div></div>
          <div className="flex gap-2">
            <button className="rounded border border-slate-700 px-2 py-1 text-xs" onClick={() => run(async () => { const name = window.prompt("New file name", item.name); if (!name) return; await api("/api/library/rename", {method:"POST", body:JSON.stringify({path:item.path,name})}); setItems((await api<{items:LibraryItem[]}>("/api/library")).items) })}>Rename</button>
            <button className="rounded border border-red-900 px-2 py-1 text-xs text-red-300" onClick={() => run(async () => { if (!window.confirm(`Delete ${item.name}?`)) return; await api("/api/library/delete", {method:"POST", body:JSON.stringify({path:item.path,confirmed:true})}); setItems((await api<{items:LibraryItem[]}>("/api/library")).items) })}>Delete</button>
          </div>
        </div>)}
        {!items.length && <p className="text-sm text-slate-500">No generated media found yet.</p>}
      </div>}

      {section === "discovery" && <div className="space-y-4">
        <form className="flex gap-2" onSubmit={e => {e.preventDefault(); run(() => loadMovies(`/api/discovery?kind=search&query=${encodeURIComponent(query)}`))}}>
          <input className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2" value={query} onChange={e=>setQuery(e.target.value)} placeholder="Search movies" />
          <button className="rounded-lg bg-pink-600 px-4 py-2 text-sm font-medium" disabled={busy || !query.trim()}>Search</button>
        </form>
        <button className="text-sm text-pink-400" onClick={() => run(() => loadMovies("/api/discovery?kind=popular"))}>Load popular movies</button>
        <div className="grid gap-3 sm:grid-cols-2">
          {movies.map(movie => <article key={movie.id} className="rounded-xl border border-slate-800 p-4">
            <h3 className="font-semibold text-slate-100">{movie.title}</h3><p className="mt-1 text-xs text-slate-500">{movie.release_date} · Rating {movie.vote_average ?? "—"}</p>
            <p className="mt-3 text-sm text-slate-300">{movie.overview || "No overview available."}</p>
            <button className="mt-3 text-sm text-pink-400" onClick={() => window.dispatchEvent(new CustomEvent("mn:use-movie", {detail:movie.title}))}>Use movie title</button>
          </article>)}
        </div>
      </div>}

      {section === "clips" && <div className="space-y-4">
        <div className="max-w-xl space-y-3 rounded-xl border border-slate-800 p-4">
          <p className="text-sm text-slate-400">Create an MP4 clip from a successfully completed task.</p>
          <label className="block text-sm">Start (seconds)<input className="mt-1 w-full rounded border border-slate-700 bg-slate-900 p-2" type="number" min="0" step="0.1" value={start} onChange={e=>setStart(e.target.value)} /></label>
          <label className="block text-sm">End (seconds)<input className="mt-1 w-full rounded border border-slate-700 bg-slate-900 p-2" type="number" min="1" step="0.1" value={end} onChange={e=>setEnd(e.target.value)} /></label>
          <label className="block text-sm">Aspect ratio<select className="mt-1 w-full rounded border border-slate-700 bg-slate-900 p-2" value={aspect} onChange={e=>setAspect(e.target.value)}><option>9:16</option><option>16:9</option><option>1:1</option></select></label>
          <button disabled={busy || !taskId || status !== "done" || !Number.isFinite(Number(start)) || !Number.isFinite(Number(end)) || Number(start) < 0 || Number(end) - Number(start) < 1 || Number(end) - Number(start) > 600} className="rounded-lg bg-pink-600 px-4 py-2 text-sm disabled:opacity-50" onClick={() => run(async () => {const id=requireTask(); const result=await api<{clip:ClipItem}>('/api/clips/'+id,{method:'POST',body:JSON.stringify({start:Number(start),end:Number(end),aspect})}); setClips(previous=>[...previous,result.clip]); setMessage("Clip created.")})}>Create clip</button>
          <button disabled={busy || !taskId || status !== "done"} className="ml-2 rounded-lg border border-slate-700 px-4 py-2 text-sm disabled:opacity-50" onClick={() => run(async () => {const id=requireTask(); setClips((await api<{clips:ClipItem[]}>("/api/clips/"+id)).clips)})}>Refresh clips</button>
        </div>
        <div className="space-y-3">
          <h3 className="font-medium text-slate-100">Created clips</h3>
          {!clips.length && <p className="text-sm text-slate-500">No clips for this task yet.</p>}
          {clips.map(clip => <article key={clip.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 p-3">
            <div className="min-w-0 flex-1"><p className="font-medium text-slate-100">{clip.name}</p><p className="text-xs text-slate-500">{clip.start}s–{clip.end}s · {clip.aspect}</p><video className="mt-2 max-h-64 max-w-full rounded-lg bg-black" controls preload="metadata" src={"/api/clips/" + taskId + "/" + clip.id + "/file"} /></div>
            <div className="flex gap-2">
              <button disabled={busy || status !== "done"} className="rounded border border-slate-700 px-3 py-1 text-xs disabled:opacity-50" onClick={() => run(async () => {const id=requireTask(); const result=await api<{clip:ClipItem}>("/api/clips/"+id+"/"+clip.id+"/regenerate",{method:"POST",body:JSON.stringify({})}); setClips(previous=>previous.map(item=>item.id===clip.id?result.clip:item)); setMessage("Clip regenerated.")})}>Regenerate</button>
              <button disabled={busy} className="rounded border border-red-900 px-3 py-1 text-xs text-red-300 disabled:opacity-50" onClick={() => run(async () => {if(!window.confirm("Delete "+clip.name+"?")) return; const id=requireTask(); await api("/api/clips/"+id+"/"+clip.id+"?confirmed=true",{method:"DELETE"}); setClips(previous=>previous.filter(item=>item.id!==clip.id)); setMessage("Clip deleted.")})}>Delete</button>
            </div>
          </article>)}
        </div>
      </div>}

      {section === "thumbnail" && <div className="max-w-xl space-y-3 rounded-xl border border-slate-800 p-4">
        <p className="text-sm text-slate-400">Extract a 1280 × 720 thumbnail frame from a completed task.</p>
        <label className="block text-sm">Timestamp (seconds)<input className="mt-1 w-full rounded border border-slate-700 bg-slate-900 p-2" type="number" min="0" value={timestamp} onChange={e=>setTimestamp(e.target.value)} /></label>
        <button disabled={busy || !taskId || status !== "done" || !Number.isFinite(Number(timestamp)) || Number(timestamp) < 0} className="rounded-lg bg-pink-600 px-4 py-2 text-sm disabled:opacity-50" onClick={() => run(async () => {const id=requireTask(); await api<{thumbnail:string}>('/api/thumbnail/'+id,{method:'POST',body:JSON.stringify({timestamp:Number(timestamp)})}); setThumbnailReady(true); setMessage("Thumbnail generated.")})}>Generate thumbnail</button>
        {thumbnailReady && taskId && <div className="space-y-2"><img className="w-full rounded-lg border border-slate-700" src={"/api/thumbnail/" + taskId + "/file"} alt="Generated 1280 by 720 thumbnail frame" /><a className="text-sm text-pink-400 underline" href={"/api/thumbnail/" + taskId + "/file"} download>Download thumbnail</a></div>}
      </div>}

      {section === "publishing" && <div className="space-y-3 rounded-xl border border-slate-800 p-4">
        <p className="text-sm text-slate-300">Prepare a publishing metadata package for a completed video.</p>
        <p className="text-xs text-amber-300">Direct publishing requires your own approved YouTube/TikTok developer app credentials and account authorization. This patch does not bypass platform approval or create credentials.</p>
        <button disabled={busy || !taskId} className="rounded-lg bg-pink-600 px-4 py-2 text-sm disabled:opacity-50" onClick={() => run(async () => {const id=requireTask(); setPackageData(await api<Record<string,unknown>>('/api/publishing/package/'+id)); setMessage("Publishing package generated.")})}>Generate publishing package</button>
        {packageData && <div className="space-y-2"><label className="block text-sm text-slate-300">Title<input className="mt-1 w-full rounded border border-slate-700 bg-slate-950 p-2" value={String(packageData.title || "")} maxLength={100} onChange={e=>setPackageData(previous=>previous?{...previous,title:e.target.value}:previous)} /></label><label className="block text-sm text-slate-300">Description<textarea className="mt-1 w-full rounded border border-slate-700 bg-slate-950 p-2" rows={5} value={String(packageData.description || "")} onChange={e=>setPackageData(previous=>previous?{...previous,description:e.target.value}:previous)} /></label><label className="block text-sm text-slate-300">Tags (comma-separated)<input className="mt-1 w-full rounded border border-slate-700 bg-slate-950 p-2" value={Array.isArray(packageData.tags)?packageData.tags.join(", "):""} onChange={e=>setPackageData(previous=>previous?{...previous,tags:e.target.value.split(",").map(tag=>tag.trim()).filter(Boolean)}:previous)} /></label><button className="rounded-lg border border-slate-700 px-3 py-2 text-sm" onClick={() => {const blob=new Blob([JSON.stringify(packageData,null,2)],{type:"application/json"});const url=URL.createObjectURL(blob);const link=document.createElement("a");link.href=url;link.download="movie-narrator-publishing-package.json";link.click();URL.revokeObjectURL(url)}}>Download metadata package</button><pre className="overflow-auto rounded bg-slate-950 p-3 text-xs text-slate-300">{JSON.stringify(packageData,null,2)}</pre></div>}
      </div>}

      {error && <p role="alert" className="rounded border border-red-900 bg-red-950/40 p-3 text-sm text-red-300">{error}</p>}
      {message && <p className="rounded border border-emerald-900 bg-emerald-950/30 p-3 text-sm text-emerald-300">{message}</p>}
    </div>
  )
}
