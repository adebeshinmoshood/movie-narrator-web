import { useState } from "react"
import { Sparkles, Loader2 } from "lucide-react"
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Separator } from "@/components/ui/separator"
import { MovieSection } from "@/components/MovieSection"
import { VoiceSection } from "@/components/VoiceSection"
import { PresetSection } from "@/components/PresetSection"
import { AssetsSection } from "@/components/AssetsSection"
import { SubtitlesSection } from "@/components/SubtitlesSection"
import { AdvancedSection } from "@/components/AdvancedSection"
import { useTask } from "@/hooks/useTask"
import { useI18n } from "@/i18n"
import type { FormSubmitData } from "@/types"

export function CreatePanel() {
  const { t } = useI18n()
  const { startTask, formData, setFormData } = useTask()
  const [videoFile, setVideoFile] = useState<File | null>(null)
  const [bgmFile, setBgmFile] = useState<File | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [submitError, setSubmitError] = useState<string | null>(null)

  const handleChange = (field: keyof FormSubmitData, value: string | number | boolean | undefined) => {
    setFormData((prev) => ({ ...prev, [field]: value }))
  }

  const handleSubmit = async () => {
    if (!formData.movie.trim()) return
    if (formData.content_mode !== "recap" && !videoFile) {
      setSubmitError(t("create.videoRequired"))
      return
    }
    setSubmitting(true)
    setSubmitError(null)
    try {
      await startTask(formData, videoFile ?? undefined, bgmFile ?? undefined)
    } catch (err) {
      setSubmitError(err instanceof Error ? err.message : t("create.submitError"))
    } finally {
      setSubmitting(false)
    }
  }

  const canSubmit = formData.movie.trim().length > 0 && !submitting

  return (
    <div className="mx-auto max-w-2xl px-4 py-8">
      <Card>
        <CardHeader>
          <CardTitle>{t("create.title")}</CardTitle>
          <CardDescription>
            {t("create.description")}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-6">
          {formData.reference_params && (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-pink-500/30 bg-pink-500/5 p-3 text-sm">
              <div>
                <p className="font-medium text-pink-200">Reference style profile applied</p>
                <p className="mt-1 text-xs text-slate-400">Validated pacing and scene-matching parameters will override only this task's defaults.</p>
              </div>
              <button
                type="button"
                className="rounded border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:bg-slate-800"
                onClick={() => setFormData((previous) => ({ ...previous, reference_params: "" }))}
              >
                Clear profile
              </button>
            </div>
          )}
          {/* Movie section */}
          <MovieSection data={formData} onChange={handleChange} />

          <Separator />

          {/* Voice section */}
          <VoiceSection data={formData} onChange={handleChange} />

          <Separator />

          {/* Preset section */}
          <PresetSection data={formData} onChange={handleChange} />

          <Separator />

          {/* Assets section (accordion) */}
          <AssetsSection
            data={formData}
            videoFile={videoFile}
            bgmFile={bgmFile}
            onChange={handleChange}
            onVideoChange={setVideoFile}
            onBgmChange={setBgmFile}
          />

          <Separator />

          {/* Subtitles section (accordion) */}
          <SubtitlesSection data={formData} onChange={handleChange} />

          <Separator />

          {/* Advanced section (accordion) */}
          <AdvancedSection data={formData} onChange={handleChange} />

          {/* Error message */}
          {submitError && (
            <div className="rounded-input border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-400">
              {submitError}
            </div>
          )}

          {/* Submit button */}
          <Button
            size="lg"
            className="w-full text-base"
            disabled={!canSubmit}
            onClick={handleSubmit}
          >
            {submitting ? (
              <>
                <Loader2 className="mr-2 h-4 w-4 animate-spin" strokeWidth={1.5} />
                {t("create.submitting")}
              </>
            ) : (
              <>
                <Sparkles className="mr-2 h-4 w-4" strokeWidth={1.5} />
                {t("create.submit")}
              </>
            )}
          </Button>
        </CardContent>
      </Card>
    </div>
  )
}
