import { useEffect, useState } from "react"

type ProviderSettings = {
  provider: "openrouter" | "ollama" | "openai"
  model: string
  base_url: string
  api_key_configured: boolean
}

export function SettingsPanel() {
  const [provider, setProvider] = useState<ProviderSettings["provider"]>("openrouter")
  const [model, setModel] = useState("deepseek/deepseek-v4.1-flash-1017")
  const [keyConfigured, setKeyConfigured] = useState(false)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [testing, setTesting] = useState(false)
  const [message, setMessage] = useState("")
  const [error, setError] = useState("")

  const load = async () => {
    setLoading(true)
    setError("")
    try {
      const response = await fetch("/api/llm/provider", { cache: "no-store" })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || "Could not load AI settings.")
      setProvider(data.provider)
      setModel(data.model)
      setKeyConfigured(Boolean(data.api_key_configured))
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load AI settings.")
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { void load() }, [])

  const save = async () => {
    setSaving(true); setError(""); setMessage("")
    try {
      const response = await fetch("/api/llm/provider", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ provider, model: model.trim() }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || "Could not save AI settings.")
      setProvider(data.provider)
      setModel(data.model)
      setKeyConfigured(Boolean(data.api_key_configured))
      setMessage("AI provider and model saved. New tasks will use this configuration.")
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save AI settings.")
    } finally {
      setSaving(false)
    }
  }

  const test = async () => {
    setTesting(true); setError(""); setMessage("")
    try {
      const response = await fetch("/api/llm/test", { method: "POST" })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || "Connection test failed.")
      setMessage(data.message || "Provider connection successful.")
    } catch (err) {
      setError(err instanceof Error ? err.message : "Connection test failed.")
    } finally {
      setTesting(false)
    }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6 px-4 py-8">
      <div>
        <h2 className="text-2xl font-semibold text-slate-50">Settings</h2>
        <p className="mt-1 text-sm text-slate-400">Choose the AI provider and model used for movie narration.</p>
      </div>

      <section className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/40 p-5">
        <div>
          <h3 className="font-semibold text-slate-100">AI Provider</h3>
          <p className="mt-1 text-xs text-slate-400">OpenRouter is the production provider. Ollama remains available as an optional local provider.</p>
        </div>

        {loading ? <p className="text-sm text-slate-400">Loading current configuration…</p> : <>
          <label className="block space-y-1 text-sm text-slate-300">
            <span>Provider</span>
            <select value={provider} onChange={event => setProvider(event.target.value as ProviderSettings["provider"])} className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100">
              <option value="openrouter">OpenRouter</option>
              <option value="ollama">Ollama (local)</option>
              <option value="openai">OpenAI-compatible API</option>
            </select>
          </label>

          <label className="block space-y-1 text-sm text-slate-300">
            <span>Model ID</span>
            <input value={provider === "openrouter" ? "deepseek/deepseek-v4.1-flash-1017" : model} onChange={event => setModel(event.target.value)} readOnly={provider === "openrouter"} spellCheck={false} className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-sm text-slate-100" />
          </label>

          <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 text-sm">
            <div className="flex items-center justify-between gap-3">
              <span className="text-slate-400">API key</span>
              <span className={keyConfigured ? "text-emerald-400" : "text-amber-400"}>{keyConfigured ? "Configured · hidden" : "Not detected"}</span>
            </div>
            <p className="mt-1 text-xs text-slate-500">Your key stays in the local Movie Narrator configuration and is never displayed here.</p>
          </div>

          <div className="flex flex-wrap gap-2">
            <button onClick={save} disabled={saving || !model.trim()} className="rounded-lg bg-pink-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-50">{saving ? "Saving…" : "Save settings"}</button>
            <button onClick={test} disabled={testing || loading} className="rounded-lg border border-slate-700 px-4 py-2 text-sm text-slate-200 disabled:opacity-50">{testing ? "Testing…" : "Test connection"}</button>
            <button onClick={() => void load()} disabled={loading} className="rounded-lg border border-slate-700 px-4 py-2 text-sm text-slate-300 disabled:opacity-50">Reload</button>
          </div>
          <p className="text-xs text-slate-500">OpenRouter is locked to the project's DeepSeek model. The connection test checks the provider's model-list endpoint only; it does not generate narration or consume model output tokens.</p>
        </>}
        {message && <p role="status" className="text-sm text-emerald-400">{message}</p>}
        {error && <p role="alert" className="text-sm text-red-400">{error}</p>}
      </section>

      <section className="rounded-xl border border-slate-800 p-5">
        <h3 className="font-semibold text-slate-100">Narration language</h3>
        <p className="mt-1 text-sm text-slate-400">Narration output is fixed to English, independently of the interface language.</p>
      </section>
    </div>
  )
}
