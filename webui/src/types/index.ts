export interface FormSubmitData {
  movie: string;
  style: string;
  content_mode: "full_length";
  duration: number;
  voice: string;
  format: "16:9" | "9:16";
  library_dir: string;
  research: boolean;
  no_bgm: boolean;
  no_clips: boolean;
  strict: boolean;
  subtitle_lang: string;
  subtitle_mode: "original" | "translated" | "bilingual";
  narration_preset: string;
  scene_threshold?: number;
  match_min_score?: number;
  translate_provider: string;
  translate_retries?: number;
  lang: "zh" | "en";
  reference_params: string;
  gemini_model: string;
}

export type TaskStatus = "running" | "cancelling" | "paused" | "done" | "failed" | "cancelled";

export interface TaskSummary {
  task_id: string;
  status: TaskStatus;
  current_step?: string;
  error?: string;
  artifacts?: string[];
  video_path?: string;
}

export interface TaskCreateResponse {
  task_id: string;
  status: string;
}

export interface TaskStatusResponse {
  task_id: string;
  status: TaskStatus;
  current_step?: string;
  log?: string;
  error?: string;
  artifacts?: string[];
  video_path?: string;
}

export interface WsMessage {
  type: "progress" | "terminal" | "heartbeat";
  step?: string;
  version?: number;
  log?: string;
  status?: TaskStatus;
  error?: string;
  artifacts?: string[];
  video_path?: string;
}

// Pipeline steps for progress timeline — must match runner.py STEPS list
export const PIPELINE_STEPS = [
  "resolve_video",
  "prepare_assets",
  "research_plot",
  "extract_trailer_evidence",
  "detect_scenes",
  "enrich_research",
  "generate_script",
  "export_script_md",
  "generate_voice",
  "align_audio",
  "match_clips",
  "mix_bgm",
  "translate_subtitles",
  "generate_subtitle",
  "run_qa_gate",
  "render_video",
  "validate_deliverable",
  "export_clips",
] as const;

export type PipelineStep = typeof PIPELINE_STEPS[number];

// Narration presets — must match presets/registry.py
// Note: "" (empty) and "douyin-fast" are functionally equivalent
// (douyin-fast is the default). We only show "douyin-fast" to avoid
// confusion; empty value is used internally as "no selection".
export const NARRATION_PRESETS = [
  { value: "douyin-fast", label: "Fast-paced short-form", description: "18 lines × 3.3s, rapid cuts, strong visual variety" },
  { value: "mainstream-dry", label: "Mainstream narration", description: "12 lines × 5s, slower cuts, measured storytelling" },
  { value: "bilibili-long", label: "Long-form commentary", description: "8 lines × 7.5s, grouped scenes, polished narration" },
] as const;
