import { Clapperboard, Palette, Clock, Monitor, Film } from "lucide-react"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Slider } from "@/components/ui/slider"
import { useI18n } from "@/i18n"
import type { FormSubmitData } from "@/types"

interface MovieSectionProps {
  data: FormSubmitData
  onChange: (field: keyof FormSubmitData, value: string | number | boolean) => void
}

export function MovieSection({ data, onChange }: MovieSectionProps) {
  const { t } = useI18n()
  return (
    <div className="space-y-5">
      {/* Movie name */}
      <div className="space-y-2">
        <Label className="flex items-center gap-1.5 text-slate-200">
          <Clapperboard className="h-4 w-4 text-pink-500" strokeWidth={1.5} />
          {t("movie.name")} <span className="text-pink-500">*</span>
        </Label>
        <Input
          value={data.movie}
          onChange={(e) => onChange("movie", e.target.value)}
          placeholder={t("movie.name.placeholder")}
          className="h-12 text-base"
        />
      </div>

      {/* Narration mode */}
      <div className="space-y-2">
        <Label className="flex items-center gap-1.5 text-slate-200">
          <Film className="h-4 w-4 text-pink-500" strokeWidth={1.5} />
          {t("movie.mode")}
        </Label>
        <div className="grid gap-2 sm:grid-cols-3">
          {([
            ["recap", t("movie.mode.recap"), t("movie.mode.recap.desc")],
            ["trailer", t("movie.mode.trailer"), t("movie.mode.trailer.desc")],
            ["full_length", t("movie.mode.fullLength"), t("movie.mode.fullLength.desc")],
          ] as const).map(([value, label, description]) => (
            <button
              key={value}
              type="button"
              onClick={() => onChange("content_mode", value)}
              className={`rounded-input border px-3 py-3 text-left transition-colors ${data.content_mode === value ? "border-pink-500 bg-pink-500/10 text-pink-300" : "border-border bg-surface text-slate-300 hover:bg-slate-700/50"}`}
            >
              <span className="block text-sm font-medium">{label}</span>
              <span className="mt-1 block text-xs text-slate-400">{description}</span>
            </button>
          ))}
        </div>
      </div>

      {/* Style */}
      <div className="space-y-2">
        <Label className="flex items-center gap-1.5 text-slate-200">
          <Palette className="h-4 w-4 text-pink-500" strokeWidth={1.5} />
          {t("movie.style")}
        </Label>
        <Input
          value={data.style}
          onChange={(e) => onChange("style", e.target.value)}
          placeholder={t("movie.style.placeholder")}
        />
      </div>

      {/* Duration */}
      <div className="space-y-2">
        <div className="flex items-center justify-between">
          <Label className="flex items-center gap-1.5 text-slate-200">
            <Clock className="h-4 w-4 text-pink-500" strokeWidth={1.5} />
            {t("movie.duration")}
          </Label>
          {data.content_mode !== "full_length" && (
            <span className="text-sm font-medium text-pink-400">
              {Math.floor(data.duration / 60)}:{String(data.duration % 60).padStart(2, "0")}
            </span>
          )}
        </div>
        {data.content_mode === "full_length" ? (
          <p className="rounded-input border border-border bg-surface px-3 py-2 text-sm text-slate-400">{t("movie.duration.auto")}</p>
        ) : (
          <>
            <Slider
              value={data.duration}
              min={30}
              max={1200}
              step={5}
              onValueChange={(v) => onChange("duration", v)}
            />
            <div className="flex justify-between text-xs text-slate-400">
              <span>30s</span>
              <span>20:00 (1200s)</span>
            </div>
          </>
        )}
      </div>

      {/* Format */}
      <div className="space-y-2">
        <Label className="flex items-center gap-1.5 text-slate-200">
          <Monitor className="h-4 w-4 text-pink-500" strokeWidth={1.5} />
          {t("movie.format")}
        </Label>
        <div className="flex gap-2">
          {(["16:9", "9:16"] as const).map((fmt) => (
            <button
              key={fmt}
              type="button"
              onClick={() => onChange("format", fmt)}
              className={`flex flex-1 items-center justify-center gap-2 rounded-input border px-4 py-2.5 text-sm font-medium transition-colors ${
                data.format === fmt
                  ? "border-pink-500 bg-pink-500/10 text-pink-400"
                  : "border-border bg-surface text-slate-300 hover:bg-slate-700/50"
              }`}
            >
              <span className="font-mono">{fmt}</span>
              {fmt === "16:9" ? t("movie.format.horizontal") : t("movie.format.vertical")}
            </button>
          ))}
        </div>
      </div>
    </div>
  )
}
