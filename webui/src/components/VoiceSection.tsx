import { useEffect, useMemo, useState } from "react"
import { Mic } from "lucide-react"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { useI18n } from "@/i18n"
import { getEdgeTtsVoices, type EdgeTtsVoice } from "@/lib/api"
import type { FormSubmitData } from "@/types"

interface VoiceSectionProps {
  data: FormSubmitData
  onChange: (field: keyof FormSubmitData, value: string | number | boolean) => void
}

export function VoiceSection({ data, onChange }: VoiceSectionProps) {
  const { t } = useI18n()
  const [voices, setVoices] = useState<EdgeTtsVoice[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(false)
  const [retry, setRetry] = useState(0)

  useEffect(() => {
    let active = true
    setLoading(true)
    setError(false)
    getEdgeTtsVoices()
      .then((items) => {
        if (active) setVoices(items)
      })
      .catch(() => {
        if (active) setError(true)
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [retry])

  const sortedVoices = useMemo(
    () => [...voices].sort((a, b) =>
      a.locale.localeCompare(b.locale) || a.short_name.localeCompare(b.short_name)
    ),
    [voices],
  )

  return (
    <div className="space-y-2">
      <Label htmlFor="voice-name" className="flex items-center gap-1.5 text-slate-200">
        <Mic className="h-4 w-4 text-pink-500" strokeWidth={1.5} />
        {t("voice.name")}
      </Label>
      <Input
        id="voice-name"
        list="edge-tts-voice-options"
        value={data.voice}
        onChange={(e) => onChange("voice", e.target.value)}
        placeholder={loading ? "Loading Edge TTS voices…" : t("voice.placeholder")}
      />
      <datalist id="edge-tts-voice-options">
        {sortedVoices.map((voice) => (
          <option key={voice.short_name} value={voice.short_name}>
            {voice.friendly_name} — {voice.locale}, {voice.gender}
          </option>
        ))}
      </datalist>
      {loading && <p className="text-xs text-slate-400" role="status">Loading available Edge TTS voices…</p>}
      {error && (
        <p className="text-xs text-amber-400" role="status">
          Voice list unavailable. You can still enter a voice name manually.{" "}
          <button type="button" className="underline underline-offset-2" onClick={() => setRetry((n) => n + 1)}>
            Retry
          </button>
        </p>
      )}
      <p className="text-xs text-slate-400">{t("voice.hint")}</p>
    </div>
  )
}
