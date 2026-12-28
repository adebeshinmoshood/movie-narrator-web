const MODELS = ["gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite"]

export function SettingsPanel() {
  return <div className="mx-auto max-w-3xl space-y-6 px-4 py-8">
    <div><h2 className="text-2xl font-semibold text-slate-50">Narration settings</h2><p className="mt-1 text-sm text-slate-400">The web application is dedicated to full-length video narration.</p></div>
    <section className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/40 p-5">
      <h3 className="font-semibold text-slate-100">Gemini video analysis</h3>
      <p className="text-sm leading-6 text-slate-400">Gemini analyzes the complete uploaded source and returns the timestamped storyteller script. The selected model can be changed for each generation on the Create screen.</p>
      <div className="space-y-2">{MODELS.map((model) => <div key={model} className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/50 px-3 py-2"><span className="font-mono text-sm text-slate-200">{model}</span><span className="text-xs text-slate-500">Available for selection</span></div>)}</div>
      <p className="text-xs leading-5 text-slate-500">The Create screen sends the selected model with each task. Movie Narrator retries temporary service errors on that same model and never switches models automatically.</p>
    </section>
    <section className="space-y-2 rounded-xl border border-slate-800 p-5"><h3 className="font-semibold text-slate-100">Speech and rendering</h3><p className="text-sm leading-6 text-slate-400">Choose the speech provider in the backend environment: keep MiMo with <code>MN_TTS_PROVIDER=mimo</code>, or use ElevenLabs with <code>MN_TTS_PROVIDER=elevenlabs</code>, <code>MN_ELEVENLABS_API_KEY</code>, and an ElevenLabs voice ID in the Create screen's Voice field. ElevenLabs uses the <code>eleven_v4</code> model by default; set <code>MN_ELEVENLABS_TTS_MODEL</code> to change it. Credentials stay in the backend environment and are never sent to the browser. English remains the narration language.</p><p className="text-sm leading-6 text-slate-400">The source video always remains at 1.00x. Narration may be accelerated only as needed from 1.00x to 1.10x; background music remains at 1.00x. If the narration still cannot fit, rendering stops and reports how much speech must be shortened.</p></section>
    <section className="space-y-2 rounded-xl border border-slate-800 p-5"><h3 className="font-semibold text-slate-100">Workflow</h3><p className="text-sm leading-6 text-slate-400">One workflow only: full-length narration. Movie breakdown, trailer generation, clip creation, discovery, thumbnail studio, publishing studio, and reference studio are removed from the primary interface.</p></section>
  </div>
}
