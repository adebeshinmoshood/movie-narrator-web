import { useEffect, useState } from "react"
import { API_BASE } from "@/lib/api"

type PlatformStatus = { configured?: boolean; connected?: boolean; upload_enabled?: boolean }
type PublishPackage = { title?: string; description?: string; tags?: string[]; video?: string; platforms?: { youtube?: PlatformStatus; tiktok?: PlatformStatus } }
type Props = { taskId: string | null; taskStatus: string }

async function request(path: string, init?: RequestInit) {
  const response = await fetch(`${API_BASE}${path}`, init)
  const payload = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(payload.detail || `HTTP ${response.status}`)
  return payload
}

export function DirectPublishPanel({ taskId, taskStatus }: Props) {
  const [platform, setPlatform] = useState<"youtube" | "tiktok">("youtube")
  const [data, setData] = useState<PublishPackage | null>(null)
  const [status, setStatus] = useState<Record<string, PlatformStatus>>({})
  const [privacyOptions, setPrivacyOptions] = useState<string[]>([])
  const [privacy, setPrivacy] = useState("private")
  const [tiktokPublishId, setTiktokPublishId] = useState("")
  const [publishKey, setPublishKey] = useState(() => {
    try {
      const match = document.cookie.match(/(?:^|; )mn_publish_action_key=([^;]*)/)
      return match ? decodeURIComponent(match[1]) : ""
    } catch { return "" }
  })
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState("")
  const [error, setError] = useState("")

  const refreshStatus = async () => setStatus(await request("/api/publishing/platforms"))
  useEffect(() => { refreshStatus().catch(e => setError(e.message)); }, [])

  const loadPackage = async () => {
    if (!taskId || taskStatus !== "done") return
    setBusy(true); setError(""); setMessage("")
    try { setData(await request(`/api/publishing/package/${encodeURIComponent(taskId)}`)); setMessage("Completed video and metadata loaded.") }
    catch (e) { setError(e instanceof Error ? e.message : "Could not load video.") } finally { setBusy(false) }
  }

  const connect = () => { window.location.assign(`${API_BASE}/api/publishing/oauth/${platform}/start`) }
  const loadTikTokCreator = async () => {
    setBusy(true); setError("")
    try { const info = await request("/api/publishing/tiktok/creator", { headers: { "X-MN-Publish-Key": publishKey } }); const options = Array.isArray(info.privacy_level_options) ? info.privacy_level_options : []; setPrivacyOptions(options); setPrivacy(options[0] || ""); setMessage(`TikTok account ready: ${info.creator_username || info.creator_nickname || "authorized creator"}. Choose one of the returned privacy levels.`) }
    catch (e) { setError(e instanceof Error ? e.message : "Could not load TikTok creator settings.") } finally { setBusy(false) }
  }

  const publish = async () => {
    if (!taskId || !data) return
    setBusy(true); setError(""); setMessage("")
    try {
      const result = await request(`/api/publishing/upload/${platform}/${encodeURIComponent(taskId)}`, { method: "POST", headers: { "Content-Type": "application/json", "X-MN-Publish-Key": publishKey }, body: JSON.stringify({ title: data.title, description: data.description, tags: data.tags || [], privacy }) })
      if (platform === "tiktok" && result.publish_id) setTiktokPublishId(String(result.publish_id))
      setMessage(platform === "youtube" ? `YouTube upload completed: ${result.url || result.video_id || "video uploaded"}` : `TikTok upload submitted. Publish ID: ${result.publish_id || "received"}. Check processing status below.`)
      await refreshStatus()
    } catch (e) { setError(e instanceof Error ? e.message : "Publishing failed.") } finally { setBusy(false) }
  }

  const checkTikTokStatus = async () => {
    if (!tiktokPublishId) return
    setBusy(true); setError("")
    try { const result = await request(`/api/publishing/tiktok/status/${encodeURIComponent(tiktokPublishId)}`, { headers: { "X-MN-Publish-Key": publishKey } }); setMessage(`TikTok status: ${result.status || result}`) }
    catch (e) { setError(e instanceof Error ? e.message : "Could not check TikTok status.") }
    finally { setBusy(false) }
  }

  const platformState = status[platform] || {}
  const connected = Boolean(platformState.connected && platformState.upload_enabled)
  return <section className="mx-auto max-w-3xl space-y-5 px-4 py-6">
    <header><h2 className="text-xl font-semibold text-slate-100">Direct Publish</h2><p className="mt-1 text-sm text-slate-400">Authorize your own platform account, review metadata and privacy, then upload the completed video from the Movie Narrator backend.</p></header>
    <div className="space-y-3 rounded-xl border border-slate-800 p-4">
      <label className="block text-sm text-slate-300">Publishing access key<input type="password" autoComplete="off" value={publishKey} onChange={e => {
        const value = e.target.value
        setPublishKey(value)
        const secure = location.protocol === "https:" ? "; Secure" : ""
        document.cookie = `mn_publish_action_key=${encodeURIComponent(value)}; Path=/; SameSite=Strict${secure}`
      }} placeholder="Enter MN_PUBLISH_ACTION_KEY" className="mt-1 w-full rounded border border-slate-700 bg-slate-950 p-2" /></label>
      <p className="text-xs text-slate-500">This key is kept in a browser session cookie for this hostname and reused across pages and ports on the same hostname.</p>
      <label className="block text-sm text-slate-300">Publishing platform<select className="mt-1 w-full rounded border border-slate-700 bg-slate-950 p-2" value={platform} onChange={e => { setPlatform(e.target.value as "youtube" | "tiktok"); setPrivacyOptions([]); setError(""); setMessage("") }}><option value="youtube">YouTube</option><option value="tiktok">TikTok</option></select></label>
      <div className="rounded-lg bg-slate-900 p-3 text-sm"><p className="font-medium text-slate-200">{platform === "youtube" ? "YouTube account" : "TikTok account"}</p><p className="mt-1 text-slate-400">{connected ? "Connected and ready to publish" : "Not connected. Configure the platform OAuth credentials on the backend, then authorize your account."}</p><p className="mt-1 text-xs text-slate-500">Credentials: {platformState.configured ? "Detected" : "Not configured"} · Account: {connected ? "Connected" : "Not connected"}</p></div>
      <div className="flex flex-wrap gap-2"><button type="button" disabled={!platformState.configured || busy} onClick={connect} className="rounded-lg border border-slate-700 px-4 py-2 text-sm disabled:opacity-50">{connected ? "Reconnect account" : "Connect account"}</button><button type="button" disabled={!taskId || taskStatus !== "done" || busy} onClick={loadPackage} className="rounded-lg bg-pink-600 px-4 py-2 text-sm font-medium disabled:opacity-50">{busy ? "Working…" : "Load completed video"}</button>{platform === "tiktok" && connected && <button type="button" disabled={busy} onClick={loadTikTokCreator} className="rounded-lg border border-slate-700 px-4 py-2 text-sm disabled:opacity-50">Load TikTok privacy options</button>}</div>
      {!platformState.configured && <p className="text-xs text-amber-300">Backend environment must include {platform === "youtube" ? "MN_YOUTUBE_CLIENT_ID and MN_YOUTUBE_CLIENT_SECRET" : "MN_TIKTOK_CLIENT_KEY and MN_TIKTOK_CLIENT_SECRET"}, plus MN_PUBLISH_TOKEN_KEY, MN_PUBLISH_STATE_SECRET and MN_PUBLISH_ACTION_KEY (all on the backend).</p>}
    </div>
    {data && <div className="space-y-3 rounded-xl border border-slate-800 p-4">
      <label className="block text-sm text-slate-300">Video title<input maxLength={100} className="mt-1 w-full rounded border border-slate-700 bg-slate-950 p-2" value={data.title || ""} onChange={e => setData(v => v ? {...v,title:e.target.value} : v)} /></label>
      <label className="block text-sm text-slate-300">Description / caption<textarea rows={5} className="mt-1 w-full rounded border border-slate-700 bg-slate-950 p-2" value={data.description || ""} onChange={e => setData(v => v ? {...v,description:e.target.value} : v)} /></label>
      {platform === "youtube" && <label className="block text-sm text-slate-300">Tags<input className="mt-1 w-full rounded border border-slate-700 bg-slate-950 p-2" value={(data.tags || []).join(", ")} onChange={e => setData(v => v ? {...v,tags:e.target.value.split(",").map(x=>x.trim()).filter(Boolean)} : v)} /></label>}
      <label className="block text-sm text-slate-300">Visibility<select className="mt-1 w-full rounded border border-slate-700 bg-slate-950 p-2" value={privacy} onChange={e => setPrivacy(e.target.value)}>{platform === "youtube" ? <><option value="private">Private</option><option value="unlisted">Unlisted</option><option value="public">Public</option></> : privacyOptions.length ? privacyOptions.map(option => <option key={option} value={option}>{option}</option>) : <option value="">Load creator privacy options first</option>}</select></label>
      <button type="button" disabled={!connected || busy || !taskId || taskStatus !== "done" || (platform === "tiktok" && !privacyOptions.includes(privacy))} onClick={publish} className="rounded-lg bg-pink-600 px-4 py-2 text-sm font-semibold disabled:opacity-50">{busy ? "Publishing…" : `Publish to ${platform === "youtube" ? "YouTube" : "TikTok"}`}</button>
      {platform === "tiktok" && tiktokPublishId && <button type="button" disabled={busy} onClick={checkTikTokStatus} className="ml-2 rounded-lg border border-slate-700 px-4 py-2 text-sm disabled:opacity-50">Check TikTok post status</button>}
      <p className="text-xs text-slate-500">Publishing uses the server-side OAuth token store. TikTok direct posts are subject to app approval/audit and may be private-only until approved.</p>
    </div>}
    {error && <p role="alert" className="rounded border border-red-900 bg-red-950/40 p-3 text-sm text-red-300">{error}</p>}{message && <p role="status" className="rounded border border-slate-700 p-3 text-sm text-slate-300">{message}</p>}
  </section>
}
