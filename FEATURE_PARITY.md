# Core Engine / Web Feature Parity

This document tracks the user-facing capabilities exposed by the core `movie-narrator` engine and their web integration. CLI-only maintenance commands are not automatically exposed as end-user controls; destructive, expensive, or infrastructure-dependent operations require explicit controls and safeguards.

## Parity checklist

| Core capability | Web status | Notes |
|---|---|---|
| Standard recap pipeline | Available | Create panel and task monitor |
| Trailer breakdown | Available | Uploaded source video and trailer mode |
| Full-length narration | Available | Uploaded source video and full-length mode |
| Narration presets | Available | Built-in presets exposed in Create |
| Voice selection | Available | Edge TTS catalog and configured voices |
| Subtitle language / translated / bilingual modes | Available | Create form controls |
| Scene and clip matching controls | Partial | Advanced controls expose selected parameters, not the complete engine schema |
| BGM and custom audio | Partial | Upload / disable controls; not every engine mix parameter is exposed |
| Script review checkpoint | Available | Task pauses for approval before TTS |
| Task cancel / continue / retry | Available | Task monitor and REST API |
| Task history recovery | Available | Persisted task manifests and last-task restore |
| Media library | Available | List, rename, delete with path-safety checks |
| Movie discovery | Available | Search and popular movie discovery |
| Clip editor | Available | Create, regenerate, and delete clips |
| Thumbnail studio | Available | Extract a thumbnail frame |
| Publishing package | Partial | Metadata package only; direct platform upload is deliberately disabled pending OAuth/token/upload safeguards |
| Reference-video analysis | Available | Reference Studio measures duration, sentence density, cut density, and scene pacing locally |
| Reference-style pipeline overrides | Available | Analyzed preset and schema-validated parameters can be applied to the next narration task |
| Multi-candidate race / winner scoring | Missing | Core `race.py` supports 1–6 candidates, scoring, and optional promotion; web execution needs bounded resource/cost controls |
| YAML workflow loading / merging | Missing | Core workflow schema/load/merge modules are not yet exposed as a web workflow editor |
| Plugin discovery / plugin lifecycle | Missing | Core plugin contracts and discovery exist; web plugin management is not exposed |
| Provider registry / governance | Partial | LLM provider selection/test exists; complete provider registry and governance are not exposed |
| Cloud task API / remote workers | Missing | Core cloud API, worker, remote queue, storage, and lifecycle modules are not integrated into the local web app |
| Batch jobs / schedules / webhooks | Missing | Core cloud endpoints exist; no local web management UI |
| Pause / resume at arbitrary pipeline step | Partial | Script-approval pause exists; general pipeline pause/resume controls are not exposed |
| DAG inspection / selective step rerun | Missing | Core DAG and rerun facilities are not exposed in the web task monitor |
| Cost ledger / usage summaries | Partial | Core tracks LLM/TTS usage; web task UI does not yet provide a complete cost dashboard |
| QA / deliverable quality reports | Partial | Core QA gates run in the pipeline; web UI does not yet present the full structured report |
| Tracing / metrics / health diagnostics | Partial | Basic health endpoint and task logs exist; core tracing/metrics dashboards are not integrated |
| Resource / GPU / cache management | Missing | Core diagnostics and resource utilities are not exposed as a web administration panel |
| Cloud deployment / Helm | Not applicable to local desktop UI | Core deployment assets remain in the engine repository |

## Implementation order

1. Complete and validate Reference Studio, including safe parameter handoff to the normal pipeline.
2. Add a non-default, explicitly confirmed multi-candidate race workflow with clear runtime and provider-cost warnings.
3. Expose YAML workflow import, validation, preview, and safe application without overriding global Settings.
4. Add engine diagnostics, structured QA/cost summaries, and DAG/step visibility to Task Monitor.
5. Add plugin/provider registry controls with clear optional-dependency and credential boundaries.
6. Integrate batch, scheduling, webhooks, and remote workers only where the local app can provide secure configuration, authentication, and lifecycle controls.

## Safety and compatibility rules

- Preserve existing `.env`, provider, model, retry, narration, and rendering defaults. A web form value is an override only when the user explicitly supplies it.
- Never start multi-candidate generation, remote jobs, or rendering as a side effect of opening a panel or running a connection check.
- Validate every user-supplied workflow parameter against the core engine schema before passing it to `build_context`.
- Keep uploaded media inside managed directories, enforce size/extension limits, and clean temporary uploads on both success and failure.
- Do not expose provider API keys, OAuth tokens, or raw secrets in API responses or logs.
- Keep publishing upload disabled until OAuth state validation, secure token storage, and resumable-upload confirmation are implemented.
