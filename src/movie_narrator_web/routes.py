# SPDX-FileCopyrightText: 2026 zcbacxc
# SPDX-License-Identifier: AGPL-3.0-or-later

"""REST API routes for task management."""

from __future__ import annotations

import asyncio
import json
import logging
import html
import math
import os
import re
import subprocess
import uuid
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from typing import Optional

from fastapi import APIRouter, Body, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse

from .models import CancelResponse, TaskCreateRequest, TaskCreateResponse, TaskStatusResponse
from .tasks import TaskManager
from .path_safety import resolve_managed_file
from .utils import (
    BGM_EXTENSIONS,
    MAX_BGM_SIZE,
    MAX_VIDEO_SIZE,
    VIDEO_EXTENSIONS,
    UploadError,
    save_upload,
    zip_artifacts,
)

_logger = logging.getLogger(__name__)


def create_router(manager: TaskManager, upload_dir: Path) -> APIRouter:
    """Create the REST API router with all endpoints."""
    router = APIRouter(prefix="/api")

    def _public_request_is_https() -> bool:
        return os.getenv("MN_PUBLIC_BASE_URL", "").lower().startswith("https://")

    def _require_publish_action_key(provided: str) -> None:
        expected = os.getenv("MN_PUBLISH_ACTION_KEY", "")
        if len(expected) < 32:
            raise HTTPException(status_code=503, detail="Set a random MN_PUBLISH_ACTION_KEY (32+ characters) on the backend before using publishing actions.")
        import hmac
        if not hmac.compare_digest(expected, provided):
            raise HTTPException(status_code=401, detail="Publishing access key is missing or incorrect.")

    @router.get("/tts/voices")
    async def list_edge_tts_voices():
        """Return the live Edge TTS voice catalog without invoking narration."""
        try:
            import edge_tts
        except ImportError as exc:
            raise HTTPException(
                status_code=503,
                detail="Edge TTS voice catalog is unavailable because edge-tts is not installed.",
            ) from exc

        try:
            voices = await asyncio.wait_for(edge_tts.list_voices(), timeout=15)
        except Exception as exc:
            # The voice catalog is a network lookup; keep failures actionable and
            # avoid leaking provider response details to the API caller.
            raise HTTPException(
                status_code=503,
                detail="Could not load the Edge TTS voice catalog. Check the network and retry.",
            ) from exc

        return {
            "voices": [
                {
                    "short_name": voice["ShortName"],
                    "friendly_name": voice.get("FriendlyName", voice["ShortName"]),
                    "locale": voice.get("Locale", ""),
                    "gender": voice.get("Gender", ""),
                }
                for voice in voices
                if isinstance(voice, dict) and voice.get("ShortName")
            ]
        }

    @router.post("/reference/analyze")
    async def analyze_reference_video(
        video: UploadFile = File(...),
        scene_threshold: float = Form(27.0),
    ):
        """Analyze a reference video's pacing and derive a compatible narration preset.

        This is an explicit, user-triggered local analysis. It does not call an
        LLM, create a narration task, or modify the user's provider settings.
        """
        if not math.isfinite(scene_threshold) or not 0 <= scene_threshold <= 100:
            raise HTTPException(status_code=422, detail="Scene threshold must be between 0 and 100.")
        if not video or not video.filename:
            raise HTTPException(status_code=422, detail="Upload a reference video.")
        try:
            reference_path = save_upload(
                video, upload_dir, prefix=f"reference_{uuid.uuid4().hex[:8]}_",
                max_size=MAX_VIDEO_SIZE,
                allowed_extensions=VIDEO_EXTENSIONS,
            )
        except UploadError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

        try:
            from movie_narrator.imitate import (
                analyze_reference, metrics_to_params, metrics_to_preset_name,
                format_analysis_report,
            )
            metrics = await asyncio.to_thread(
                analyze_reference, reference_path, scene_threshold=scene_threshold
            )
            return {
                "metrics": {
                    "duration_sec": metrics.duration_sec,
                    "sentence_count": metrics.sentence_count,
                    "transcript_segments": [
                        {"start": float(segment.get("start", 0.0)), "end": float(segment.get("end", 0.0)), "text": str(segment.get("text", "")).strip()}
                        for segment in metrics.transcript_segments
                        if isinstance(segment, dict) and str(segment.get("text", "")).strip()
                    ],
                    "transcription_status": metrics.transcription_status,
                    "transcription_backend": metrics.transcription_backend,
                    "detected_language": metrics.detected_language,
                    "transcription_error": metrics.transcription_error,
                    "scene_count": metrics.scene_count,
                    "sentences_per_minute": round(metrics.sentences_per_minute, 2),
                    "cuts_per_minute": round(metrics.cuts_per_minute, 2),
                    "avg_segment_duration": round(metrics.avg_segment_duration, 2),
                    "avg_scene_duration": round(metrics.avg_scene_duration, 2),
                },
                "preset": metrics_to_preset_name(metrics),
                "params": metrics_to_params(metrics),
                "report": format_analysis_report(metrics),
                "llm_calls": 0,
            }
        except (FileNotFoundError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except Exception as exc:
            _logger.exception("Reference video analysis failed")
            raise HTTPException(
                status_code=500,
                detail="Reference analysis failed. Check that FFmpeg and the optional scene/transcription dependencies are available.",
            ) from exc
        finally:
            Path(reference_path).unlink(missing_ok=True)

    def _llm_settings_payload():
        """Return active provider details without exposing API credentials."""
        from movie_narrator.config import get_settings

        settings = get_settings()
        provider = str(settings.llm_provider or "openrouter").strip().lower()
        model = (
            settings.openrouter_model or "deepseek/deepseek-v4.1-flash-1017"
            if provider == "openrouter"
            else settings.llm_model
        )
        api_key = (
            settings.openrouter_api_key or settings.llm_api_key
            if provider == "openrouter"
            else settings.llm_api_key
        )
        base_url = (
            settings.openrouter_base_url
            if provider == "openrouter"
            else settings.llm_base_url
        )
        return {
            "provider": provider,
            "model": str(model or ""),
            "base_url": str(base_url or ""),
            "api_key_configured": bool(api_key and str(api_key).strip() and str(api_key).strip() != "ollama"),
        }

    @router.get("/llm/provider")
    async def get_llm_provider():
        """Expose the active LLM provider/model without returning secrets."""
        return _llm_settings_payload()

    @router.post("/llm/provider")
    async def set_llm_provider(payload: dict = Body(...)):
        """Persist the provider/model overrides consumed by movie-narrator."""
        from movie_narrator.config import get_settings

        provider = str(payload.get("provider") or "").strip().lower()
        model = str(payload.get("model") or "").strip()
        if provider != "openrouter":
            raise HTTPException(
                status_code=422,
                detail="Movie Narrator is configured to use DeepSeek through OpenRouter only.",
            )
        # Pin the approved model; ignore client-supplied model IDs.
        model = "deepseek/deepseek-v4.1-flash-1017"

        user_dir = Path.home() / ".movie-narrator"
        user_dir.mkdir(parents=True, exist_ok=True)
        provider_path = user_dir / "llm_provider.txt"
        model_path = user_dir / "llm_model.txt"
        provider_path.write_text(provider + "\n", encoding="utf-8")
        model_path.write_text(model + "\n", encoding="utf-8")
        get_settings.cache_clear()
        return _llm_settings_payload()

    @router.post("/llm/test")
    async def test_llm_provider():
        """Check provider API availability via GET /models; this does not generate tokens."""
        from urllib.error import HTTPError, URLError
        from movie_narrator.config import get_settings

        settings = get_settings()
        provider = str(settings.llm_provider or "openrouter").strip().lower()
        if provider == "openrouter":
            base_url = str(settings.openrouter_base_url or "https://openrouter.ai/api/v1").rstrip("/")
            api_key = settings.openrouter_api_key or settings.llm_api_key
        else:
            base_url = str(settings.llm_base_url or "").rstrip("/")
            api_key = settings.llm_api_key

        if not base_url:
            raise HTTPException(status_code=400, detail="The provider base URL is not configured.")
        if not api_key or (provider != "ollama" and str(api_key).strip() == "ollama"):
            raise HTTPException(status_code=400, detail="The provider API key is not configured.")

        request = Request(
            base_url + "/models",
            headers={"Authorization": f"Bearer {api_key}", "Accept": "application/json"},
            method="GET",
        )
        try:
            with urlopen(request, timeout=15) as response:
                if response.status < 200 or response.status >= 300:
                    raise HTTPException(status_code=502, detail=f"Provider returned HTTP {response.status}.")
                return {"success": True, "provider": provider, "message": "Provider connection successful. No generation request was made."}
        except HTTPError as exc:
            if exc.code in (401, 403):
                detail = "Provider rejected the API key. Check the key in your local Movie Narrator configuration."
            else:
                detail = f"Provider endpoint returned HTTP {exc.code}."
            raise HTTPException(status_code=502, detail=detail) from None
        except (URLError, TimeoutError, OSError):
            raise HTTPException(status_code=502, detail="Could not reach the provider endpoint. Check your network and base URL.") from None

    @router.get("/tasks")
    async def list_tasks(limit: int = 100):
        """List persisted tasks so unfinished work survives browser/server restarts."""
        return {"tasks": manager.list_tasks(limit=limit)}

    @router.post("/tasks", response_model=TaskCreateResponse)
    async def create_task(
        movie: str = Form(...),
        style: str = Form("Balanced cinematic storyteller narration"),
        content_mode: str = Form("full_length"),
        duration: int = Form(60),
        voice: str = Form(""),
        format: str = Form("16:9"),
        library_dir: str = Form(""),
        research: bool = Form(False),
        no_bgm: bool = Form(False),
        no_clips: bool = Form(True),
        strict: bool = Form(False),
        subtitle_lang: str = Form(""),
        subtitle_mode: str = Form("original"),
        scene_threshold: Optional[float] = Form(None),
        match_min_score: Optional[float] = Form(None),
        translate_provider: str = Form(""),
        translate_retries: Optional[int] = Form(None),
        narration_preset: str = Form(""),
        lang: str = Form("en"),
        reference_params: str = Form(""),
        gemini_model: str = Form(""),
        video: Optional[UploadFile] = File(None),
        bgm: Optional[UploadFile] = File(None),
    ):
        # Save uploaded files with size + extension validation
        video_path = None
        bgm_path = None
        try:
            if video and video.filename:
                video_path = save_upload(
                    video, upload_dir, prefix="video_",
                    max_size=MAX_VIDEO_SIZE,
                    allowed_extensions=VIDEO_EXTENSIONS,
                )
            if bgm and bgm.filename:
                bgm_path = save_upload(
                    bgm, upload_dir, prefix="bgm_",
                    max_size=MAX_BGM_SIZE,
                    allowed_extensions=BGM_EXTENSIONS,
                )
        except UploadError as e:
            raise HTTPException(status_code=e.status_code, detail=e.message)

        request = TaskCreateRequest(
            movie=movie, style=style, content_mode=content_mode, duration=duration, voice=voice,
            format=format, library_dir=library_dir, research=research,
            no_bgm=no_bgm, no_clips=no_clips, strict=strict,
            subtitle_lang=subtitle_lang, subtitle_mode=subtitle_mode,
            scene_threshold=scene_threshold, match_min_score=match_min_score,
            translate_provider=translate_provider, translate_retries=translate_retries,
            narration_preset=narration_preset,
            lang=lang, reference_params=reference_params, gemini_model=gemini_model,
        )

        try:
            task_id = manager.create_task(request, video_path=video_path, bgm_path=bgm_path)
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e))

        return TaskCreateResponse(task_id=task_id, status="running")

    @router.get("/tasks/{task_id}", response_model=TaskStatusResponse)
    async def get_task(task_id: str):
        info = manager.get_task(task_id)
        if not info:
            raise HTTPException(status_code=404, detail="Task not found")
        return TaskStatusResponse(**info.to_status_dict())

    @router.post("/tasks/{task_id}/continue")
    async def continue_task(task_id: str):
        """Resume after the user has reviewed and approved the generated script."""
        if not manager.continue_task(task_id):
            raise HTTPException(status_code=409, detail="Task is not waiting for script approval.")
        return {"continued": True, "status": "running"}

    @router.post("/tasks/{task_id}/retry")
    async def retry_task(task_id: str):
        """Retry the failed stage from its saved checkpoint."""
        if not manager.retry_task(task_id):
            raise HTTPException(status_code=409, detail="Task has no safely retryable failed stage.")
        return {"retried": True, "status": "running"}

    @router.delete("/tasks/{task_id}", response_model=CancelResponse)
    async def cancel_task(task_id: str):
        cancelled = manager.cancel_task(task_id)
        if not cancelled:
            raise HTTPException(status_code=409, detail="Task not running or not found")
        return CancelResponse(cancelled=True)

    @router.get("/artifacts/{task_id}")
    async def download_artifacts(task_id: str):
        info = manager.get_task(task_id)
        if not info:
            raise HTTPException(status_code=404, detail="Task not found")
        if info.status == "running":
            raise HTTPException(status_code=409, detail="Task still running")

        artifacts = info.artifacts
        if not artifacts:
            raise HTTPException(status_code=404, detail="No artifacts available")

        # If single artifact, return directly
        if len(artifacts) == 1:
            return FileResponse(artifacts[0], filename=Path(artifacts[0]).name)

        # Multiple artifacts → zip
        zip_path = info.output_dir / "artifacts.zip"
        zip_artifacts(artifacts, zip_path)
        return FileResponse(str(zip_path), filename="artifacts.zip")

    @router.get("/video/{task_id}")
    async def download_video(task_id: str):
        """Stream the output video for inline playback."""
        info = manager.get_task(task_id)
        if not info:
            raise HTTPException(status_code=404, detail="Task not found")
        if not info.video_path:
            raise HTTPException(status_code=404, detail="No video available")
        p = Path(info.video_path)
        if not p.exists():
            raise HTTPException(status_code=404, detail="Video file not found")
        return FileResponse(str(p), media_type="video/mp4", filename=p.name)


    def _library_roots() -> list[Path]:
        return [manager._base_output_dir, upload_dir]

    @router.get("/library")
    async def library():
        """List regular files inside the task output and upload directories."""
        allowed = {
            ".mp4", ".mkv", ".mov", ".avi", ".webm", ".mp3", ".wav",
            ".srt", ".vtt", ".md", ".jpg", ".jpeg", ".png", ".json",
        }
        items: list[dict] = []
        seen: set[str] = set()
        for configured_root in _library_roots():
            root = Path(configured_root).expanduser().resolve()
            if not root.is_dir() or root.is_symlink():
                continue
            for current, dirs, files in __import__("os").walk(root, followlinks=False):
                current_path = Path(current)
                dirs[:] = [
                    name for name in dirs
                    if not (current_path / name).is_symlink()
                    and not name.startswith(".")
                ]
                for name in files:
                    candidate = current_path / name
                    if candidate.suffix.lower() not in allowed or candidate.is_symlink():
                        continue
                    try:
                        resolved = resolve_managed_file(candidate, [root])
                        stat = resolved.stat()
                    except (OSError, ValueError):
                        continue
                    key = str(resolved)
                    if key in seen:
                        continue
                    seen.add(key)
                    kind = "video" if resolved.suffix.lower() in {
                        ".mp4", ".mkv", ".mov", ".avi", ".webm"
                    } else "asset"
                    items.append({
                        "name": resolved.name,
                        "path": key,
                        "kind": kind,
                        "size": stat.st_size,
                        "modified": stat.st_mtime,
                    })
                    if len(items) >= 500:
                        break
                if len(items) >= 500:
                    break
            if len(items) >= 500:
                break
        items.sort(key=lambda item: item["modified"], reverse=True)
        return {"items": items}

    @router.post("/library/rename")
    async def rename_library_item(request: dict = Body(...)):
        raw_path = request.get("path")
        name = request.get("name")
        if not isinstance(raw_path, str) or not isinstance(name, str):
            raise HTTPException(status_code=422, detail="A file path and new name are required")
        safe_name = Path(name).name.strip()
        if (not safe_name or safe_name in {".", ".."} or safe_name != name.strip() or "/" in name or "\\\\" in name):
            raise HTTPException(status_code=422, detail="Use a file name without directory components")
        try:
            source = resolve_managed_file(raw_path, _library_roots())
        except ValueError:
            raise HTTPException(status_code=404, detail="Library item not found") from None
        destination = source.with_name(safe_name)
        if destination.exists() or destination.is_symlink():
            raise HTTPException(status_code=409, detail="A file with that name already exists")
        try:
            destination.relative_to(source.parent)
            source.rename(destination)
        except OSError:
            raise HTTPException(status_code=500, detail="Could not rename library item") from None
        return {"path": str(destination)}

    @router.post("/library/delete")
    async def delete_library_item(request: dict = Body(...)):
        raw_path = request.get("path")
        if not isinstance(raw_path, str):
            raise HTTPException(status_code=422, detail="A file path is required")
        if request.get("confirmed") is not True:
            raise HTTPException(status_code=409, detail="Destructive library deletion requires confirmed=true")
        try:
            target = resolve_managed_file(raw_path, _library_roots())
            target.unlink()
        except ValueError:
            raise HTTPException(status_code=404, detail="Library item not found") from None
        except OSError:
            raise HTTPException(status_code=500, detail="Could not delete library item") from None
        return {"deleted": str(target)}


    def _require_completed_task(task_id: str):
        info = manager.get_task(task_id)
        if not info:
            raise HTTPException(status_code=404, detail="Task not found")
        if info.status != "done":
            raise HTTPException(status_code=409, detail="Task must be completed before using this studio")
        return info

    def _task_output_root(info) -> Path:
        """Return an existing task directory proven to be inside the output root."""
        if not info:
            raise HTTPException(status_code=404, detail="Task not found")
        configured_base = Path(manager._base_output_dir).expanduser()
        cwd = Path.cwd().resolve()
        # The core CLI and web app can legitimately create task folders in
        # sibling output directories. Keep an explicit allow-list; never trust
        # info.output_dir as its own security root.
        configured_candidates = [configured_base]
        if not configured_base.is_absolute():
            configured_candidates.append(cwd / configured_base)
        configured_candidates.extend([
            cwd / "output",
            cwd.parent / "movie-narrator" / "output",
            cwd.parent / "movie-narrator-web" / "output",
        ])
        roots = []
        for item in configured_candidates:
            try:
                if item.is_symlink():
                    continue
                resolved_root = item.resolve(strict=True)
                if resolved_root.is_dir() and resolved_root not in roots:
                    roots.append(resolved_root)
            except (OSError, RuntimeError):
                continue
        candidate = Path(info.output_dir).expanduser()
        if not candidate.is_absolute():
            candidate = cwd / candidate
        for base in roots:
            try:
                relative = candidate.relative_to(base)
            except ValueError:
                continue
            current = base
            unsafe = False
            for part in relative.parts:
                current = current / part
                if current.is_symlink():
                    unsafe = True
                    break
            if unsafe:
                continue
            try:
                task_root = candidate.resolve(strict=True)
                task_root.relative_to(base)
            except (OSError, ValueError, RuntimeError):
                continue
            if task_root.is_dir():
                return task_root
        raise HTTPException(status_code=404, detail="Task output directory is outside the approved core/web output roots")

    def _task_video(info) -> Path:
        if not info or not info.video_path:
            raise HTTPException(status_code=404, detail="Task source video not found")
        task_root = _task_output_root(info)
        try:
            return resolve_managed_file(info.video_path, [task_root])
        except (OSError, ValueError):
            raise HTTPException(status_code=404, detail="Task video is outside its output directory") from None

    def _clips_root(info) -> Path:
        task_root = _task_output_root(info)
        root = task_root / "clips"
        if root.is_symlink():
            raise HTTPException(status_code=400, detail="Clip directory is unsafe")
        try:
            root.mkdir(mode=0o700, exist_ok=True)
            resolved = root.resolve(strict=True)
            resolved.relative_to(task_root)
        except (OSError, ValueError, RuntimeError):
            raise HTTPException(status_code=400, detail="Clip directory is unsafe") from None
        if not resolved.is_dir() or root.is_symlink():
            raise HTTPException(status_code=400, detail="Clip directory is unsafe")
        return resolved

    def _safe_output_path(info, filename: str) -> Path:
        root = _task_output_root(info)
        target = root / filename
        if target.is_symlink():
            raise HTTPException(status_code=400, detail="Output path is unsafe")
        try:
            target.resolve(strict=False).relative_to(root)
        except (OSError, ValueError):
            raise HTTPException(status_code=400, detail="Output path is outside the task directory") from None
        return target

    def _atomic_write_json(target: Path, payload: dict) -> None:
        if target.is_symlink():
            raise HTTPException(status_code=400, detail="Publishing package path is unsafe")
        temporary = target.with_name(f".{target.name}.{uuid.uuid4().hex}.tmp")
        try:
            with temporary.open("x", encoding="utf-8") as stream:
                json.dump(payload, stream, ensure_ascii=False, indent=2)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, target)
        except OSError:
            temporary.unlink(missing_ok=True)
            raise HTTPException(status_code=500, detail="Could not safely write output file") from None

    def _ffmpeg() -> str:
        from shutil import which
        binary = which("ffmpeg")
        if not binary:
            raise HTTPException(status_code=503, detail="FFmpeg is not installed or not on PATH")
        return binary

    def _ffprobe() -> str:
        from shutil import which
        binary = which("ffprobe")
        if not binary:
            raise HTTPException(status_code=503, detail="FFprobe is not installed or not on PATH")
        return binary

    def _run_media_command(command: list[str]) -> None:
        try:
            result = subprocess.run(
                command, capture_output=True, text=True, timeout=900, check=False
            )
        except subprocess.TimeoutExpired:
            raise HTTPException(status_code=504, detail="Media operation timed out") from None
        if result.returncode:
            raise HTTPException(
                status_code=500,
                detail="FFmpeg could not complete the media operation. Check the source file and FFmpeg installation.",
            )

    @router.get("/discovery")
    async def discover_movies(kind: str = "popular", query: str = "", page: int = 1):
        """Search TMDB without enabling paid research or invoking an LLM."""
        api_key = os.getenv("TMDB_API_KEY", "").strip()
        if not api_key:
            raise HTTPException(status_code=503, detail="Set TMDB_API_KEY to enable movie discovery")
        if kind not in {"popular", "trending", "search"}:
            raise HTTPException(status_code=422, detail="kind must be popular, trending, or search")
        page = max(1, min(int(page), 5))
        if kind == "search" and not query.strip():
            raise HTTPException(status_code=422, detail="A search query is required")
        if kind == "trending":
            endpoint = "https://api.themoviedb.org/3/trending/movie/week"
        elif kind == "search":
            endpoint = "https://api.themoviedb.org/3/search/movie"
        else:
            endpoint = "https://api.themoviedb.org/3/movie/popular"
        params = {"api_key": api_key, "page": page, "language": "en-US"}
        if kind == "search":
            params["query"] = query.strip()[:120]
        try:
            req = Request(endpoint + "?" + urlencode(params), headers={"Accept": "application/json"})
            with urlopen(req, timeout=12) as response:
                payload = json.loads(response.read(2_000_000).decode("utf-8"))
        except Exception:
            raise HTTPException(status_code=502, detail="TMDB could not be reached") from None
        return {
            "page": payload.get("page", page),
            "total_pages": min(payload.get("total_pages", 1), 5),
            "results": [
                {
                    "id": item.get("id"),
                    "title": item.get("title") or item.get("name") or "",
                    "overview": (item.get("overview") or "")[:1200],
                    "release_date": item.get("release_date") or "",
                    "poster_path": item.get("poster_path"),
                    "vote_average": item.get("vote_average"),
                }
                for item in payload.get("results", [])[:20]
                if isinstance(item, dict)
            ],
        }

    def _clip_manifest(info) -> tuple[Path, list[dict]]:
        root = _clips_root(info)
        manifest = root / "clips.json"
        if manifest.is_symlink():
            raise HTTPException(status_code=400, detail="Clip manifest is invalid")
        if not manifest.exists():
            return manifest, []
        try:
            manifest = resolve_managed_file(manifest, [root])
            if manifest.stat().st_size > 1_000_000:
                raise ValueError("manifest too large")
            data = json.loads(manifest.read_text(encoding="utf-8"))
            clips = data.get("clips", []) if isinstance(data, dict) else []
            if not isinstance(clips, list):
                raise ValueError("invalid clips list")
            return manifest, [item for item in clips if isinstance(item, dict)]
        except (OSError, ValueError, json.JSONDecodeError):
            raise HTTPException(status_code=400, detail="Clip manifest is corrupt or unsafe") from None

    def _save_clip_manifest(manifest: Path, clips: list[dict]) -> None:
        root = manifest.parent.resolve()
        if manifest.is_symlink() or manifest.parent.is_symlink():
            raise HTTPException(status_code=400, detail="Clip manifest is unsafe")
        temporary = root / f".clips-{uuid.uuid4().hex}.tmp"
        try:
            with temporary.open("x", encoding="utf-8") as stream:
                json.dump({"clips": clips}, stream, ensure_ascii=False, indent=2)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, manifest)
        except OSError:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
            raise HTTPException(status_code=500, detail="Could not save clip metadata") from None

    def _render_clip(source: Path, target: Path, start: float, end: float, aspect: str) -> None:
        duration = end - start
        if start < 0 or duration < 1 or duration > 600:
            raise HTTPException(status_code=422, detail="Clip must be between 1 and 600 seconds")
        if aspect not in {"9:16", "16:9", "1:1"}:
            raise HTTPException(status_code=422, detail="Unsupported clip aspect ratio")
        vf = {
            "9:16": "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920",
            "16:9": "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080",
            "1:1": "scale=1080:1080:force_original_aspect_ratio=increase,crop=1080:1080",
        }[aspect]
        _run_media_command([
            _ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
            "-ss", f"{start:.3f}", "-i", str(source), "-t", f"{duration:.3f}",
            "-vf", vf, "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "23", "-c:a", "aac", "-movflags", "+faststart", str(target),
        ])

    @router.get("/clips/{task_id}")
    async def list_task_clips(task_id: str):
        info = manager.get_task(task_id)
        if not info:
            raise HTTPException(status_code=404, detail="Task not found")
        _, clips = _clip_manifest(info)
        safe = []
        root = _clips_root(info)
        for item in clips:
            clip_id = item.get("id")
            if not isinstance(clip_id, str) or not re.fullmatch(r"[a-f0-9]{12}", clip_id):
                continue
            try:
                path = resolve_managed_file(root / f"{clip_id}.mp4", [root])
            except ValueError:
                continue
            safe.append({**{k: v for k, v in item.items() if k != "path"}, "path": str(path)})
        return {"clips": safe}

    @router.post("/clips/{task_id}")
    async def create_task_clips(task_id: str, request: dict = Body(...)):
        info = manager.get_task(task_id)
        info = _require_completed_task(task_id)
        source = _task_video(info)
        start = request.get("start")
        end = request.get("end")
        aspect = request.get("aspect", "9:16")
        if (isinstance(start, bool) or isinstance(end, bool)
                or not isinstance(start, (int, float)) or not isinstance(end, (int, float))
                or not math.isfinite(start) or not math.isfinite(end)):
            raise HTTPException(status_code=422, detail="Finite numeric start and end times are required")
        manifest, clips = _clip_manifest(info)
        if len(clips) >= 100:
            raise HTTPException(status_code=409, detail="This task already has 100 clips")
        clip_id = uuid.uuid4().hex[:12]
        root = _clips_root(info)
        target = root / f"{clip_id}.mp4"
        if target.exists() or target.is_symlink():
            raise HTTPException(status_code=409, detail="Clip output already exists")
        temporary = root / f".{clip_id}-{uuid.uuid4().hex}.mp4"
        try:
            _render_clip(source, temporary, float(start), float(end), aspect)
            os.replace(temporary, target)
        finally:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
        item = {"id": clip_id, "start": float(start), "end": float(end), "aspect": aspect, "name": str(request.get("name") or f"Clip {len(clips)+1}")[:100]}
        clips.append(item)
        _save_clip_manifest(manifest, clips)
        return {"clip": {**item, "path": str(target)}}

    @router.post("/clips/{task_id}/{clip_id}/regenerate")
    async def regenerate_task_clip(task_id: str, clip_id: str, request: dict = Body(...)):
        if not re.fullmatch(r"[a-f0-9]{12}", clip_id):
            raise HTTPException(status_code=404, detail="Clip not found")
        info = manager.get_task(task_id)
        info = _require_completed_task(task_id)
        source = _task_video(info)
        manifest, clips = _clip_manifest(info)
        item = next((x for x in clips if x.get("id") == clip_id), None)
        if not item:
            raise HTTPException(status_code=404, detail="Clip not found")
        start = request.get("start", item.get("start"))
        end = request.get("end", item.get("end"))
        aspect = request.get("aspect", item.get("aspect", "9:16"))
        if (isinstance(start, bool) or isinstance(end, bool)
                or not isinstance(start, (int, float)) or not isinstance(end, (int, float))
                or not math.isfinite(start) or not math.isfinite(end)):
            raise HTTPException(status_code=422, detail="Finite numeric start and end times are required")
        root = _clips_root(info)
        target = root / f"{clip_id}.mp4"
        if target.is_symlink():
            raise HTTPException(status_code=400, detail="Clip output is unsafe")
        temporary = root / f".{clip_id}-{uuid.uuid4().hex}.mp4"
        try:
            _render_clip(source, temporary, float(start), float(end), aspect)
            os.replace(temporary, target)
        finally:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
        item.update({"start": float(start), "end": float(end), "aspect": aspect})
        _save_clip_manifest(manifest, clips)
        return {"clip": {**item, "path": str(target)}}

    @router.delete("/clips/{task_id}/{clip_id}")
    async def delete_task_clip(task_id: str, clip_id: str, confirmed: bool = False):
        if confirmed is not True or not re.fullmatch(r"[a-f0-9]{12}", clip_id):
            raise HTTPException(status_code=409, detail="Explicit clip deletion confirmation is required")
        info = manager.get_task(task_id)
        if not info:
            raise HTTPException(status_code=404, detail="Task not found")
        manifest, clips = _clip_manifest(info)
        item = next((x for x in clips if x.get("id") == clip_id), None)
        if not item:
            raise HTTPException(status_code=404, detail="Clip not found")
        root = _clips_root(info)
        try:
            target = resolve_managed_file(root / f"{clip_id}.mp4", [root])
            target.unlink()
        except FileNotFoundError:
            pass
        except ValueError:
            raise HTTPException(status_code=400, detail="Clip path is unsafe") from None
        except OSError:
            raise HTTPException(status_code=500, detail="Could not delete clip file") from None
        clips = [x for x in clips if x.get("id") != clip_id]
        _save_clip_manifest(manifest, clips)
        return {"deleted": clip_id}

    @router.post("/thumbnail/{task_id}")
    async def create_task_thumbnail(task_id: str, request: dict = Body(default={})):
        info = manager.get_task(task_id)
        info = _require_completed_task(task_id)
        source = _task_video(info)
        timestamp = request.get("timestamp", 0)
        if (isinstance(timestamp, bool) or not isinstance(timestamp, (int, float))
                or not math.isfinite(timestamp) or timestamp < 0 or timestamp > 86400):
            raise HTTPException(status_code=422, detail="Thumbnail timestamp must be between 0 and 86400 seconds")
        # Clamp to the final decodable frame; seeking past EOF otherwise
        # produces a confusing FFmpeg failure for otherwise valid tasks.
        probe = subprocess.run([
            _ffprobe(), "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(source),
        ], capture_output=True, text=True, timeout=30, check=False)
        if probe.returncode == 0:
            try:
                duration = float(probe.stdout.strip())
                if math.isfinite(duration) and duration > 0:
                    timestamp = min(float(timestamp), max(0.0, duration - 0.05))
            except (TypeError, ValueError):
                pass
        output = _safe_output_path(info, "thumbnail.jpg")
        temporary = output.parent / f".thumbnail-{uuid.uuid4().hex}.jpg"
        try:
            _run_media_command([
                _ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
                "-ss", f"{float(timestamp):.3f}", "-i", str(source),
                "-frames:v", "1", "-vf", "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2",
                "-q:v", "2", str(temporary),
            ])
            os.replace(temporary, output)
        finally:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
        return {"thumbnail": str(output), "width": 1280, "height": 720}

    @router.get("/thumbnail/{task_id}/file")
    async def download_task_thumbnail(task_id: str):
        info = _require_completed_task(task_id)
        target = _safe_output_path(info, "thumbnail.jpg")
        try:
            safe_target = resolve_managed_file(target, [info.output_dir])
        except ValueError:
            raise HTTPException(status_code=404, detail="Thumbnail not found") from None
        return FileResponse(safe_target, media_type="image/jpeg", filename="movie-narrator-thumbnail.jpg")

    @router.get("/clips/{task_id}/{clip_id}/file")
    async def download_task_clip(task_id: str, clip_id: str):
        if not re.fullmatch(r"[a-f0-9]{12}", clip_id):
            raise HTTPException(status_code=404, detail="Clip not found")
        info = _require_completed_task(task_id)
        root = _clips_root(info)
        try:
            target = resolve_managed_file(root / f"{clip_id}.mp4", [root])
        except ValueError:
            raise HTTPException(status_code=404, detail="Clip not found") from None
        return FileResponse(target, media_type="video/mp4", filename=f"movie-narrator-clip-{clip_id}.mp4")

    from . import publishing as publishing_service

    @router.get("/publishing/package/{task_id}")
    async def publishing_package(task_id: str):
        info = _require_completed_task(task_id)
        video = _task_video(info)
        metadata = {
            "title": video.stem[:100],
            "description": "Created with Movie Narrator. Review all rights and platform requirements before publishing.",
            "tags": [], "video": str(video),
            "platforms": publishing_service.platform_status(),
        }
        package_path = _safe_output_path(info, "publishing_package.json")
        _atomic_write_json(package_path, metadata)
        return metadata

    @router.get("/publishing/platforms")
    async def publishing_platform_status():
        try:
            return publishing_service.platform_status()
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @router.get("/publishing/oauth/{platform}/start")
    async def publishing_oauth_start(platform: str):
        if platform not in {"youtube", "tiktok"}:
            raise HTTPException(status_code=404, detail="Unknown publishing platform")
        if not publishing_service.credentials_configured(platform):
            raise HTTPException(status_code=503, detail=f"Configure {platform.upper()} OAuth credentials, MN_PUBLISH_TOKEN_KEY, and MN_PUBLISH_STATE_SECRET in the backend environment first.")
        try:
            target = RedirectResponse(publishing_service.authorization_url(platform), status_code=302)
            state = target.headers.get("location", "")
            from urllib.parse import parse_qs, urlparse
            state_value = parse_qs(urlparse(state).query).get("state", [""])[0]
            target.set_cookie(f"mn_oauth_state_{platform}", state_value.rsplit(".", 1)[-1],
                              httponly=True, secure=_public_request_is_https(), samesite="lax", max_age=600)
            return target
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @router.get("/publishing/oauth/{platform}/callback", response_class=HTMLResponse)
    async def publishing_oauth_callback(platform: str, request: Request, code: str = "", state: str = "", error: str = ""):
        if platform not in {"youtube", "tiktok"}:
            raise HTTPException(status_code=404, detail="Unknown publishing platform")
        if error:
            return HTMLResponse(f"<h2>Account authorization was not completed</h2><p>{html.escape(error[:300])}</p>", status_code=400)
        try:
            browser_cookie = request.cookies.get(f"mn_oauth_state_{platform}", "")
            publishing_service.verify_state(state, platform, browser_cookie)
            if not code:
                raise RuntimeError("The provider did not return an authorization code.")
            publishing_service.exchange_code(platform, code)
            response = HTMLResponse("<h2>Movie Narrator account connected</h2><p>You can close this window and return to Direct Publish.</p>")
            response.delete_cookie(f"mn_oauth_state_{platform}")
            return response
        except Exception as exc:
            _logger.exception("Publishing OAuth callback failed for %s", platform)
            return HTMLResponse(f"<h2>Account connection failed</h2><p>{html.escape(str(exc)[:500])}</p>", status_code=400)

    @router.get("/publishing/tiktok/creator")
    async def publishing_tiktok_creator(publish_key: str = Header("", alias="X-MN-Publish-Key")):
        _require_publish_action_key(publish_key)
        try:
            return await asyncio.to_thread(publishing_service.tiktok_creator_info)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.get("/publishing/tiktok/status/{publish_id}")
    async def publishing_tiktok_status(publish_id: str, publish_key: str = Header("", alias="X-MN-Publish-Key")):
        _require_publish_action_key(publish_key)
        try:
            return await asyncio.to_thread(publishing_service.tiktok_publish_status, publish_id)
        except Exception as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @router.post("/publishing/upload/{platform}/{task_id}")
    async def publishing_upload(platform: str, task_id: str, payload: dict = Body(...), publish_key: str = Header("", alias="X-MN-Publish-Key")):
        _require_publish_action_key(publish_key)
        if platform not in {"youtube", "tiktok"}:
            raise HTTPException(status_code=404, detail="Unknown publishing platform")
        info = _require_completed_task(task_id)
        video = _task_video(info)
        title = str(payload.get("title") or video.stem)[:100]
        description = str(payload.get("description") or "")
        tags = payload.get("tags") if isinstance(payload.get("tags"), list) else []
        try:
            if platform == "youtube":
                privacy = str(payload.get("privacy") or "private")
                if privacy not in {"private", "unlisted", "public"}:
                    raise HTTPException(status_code=422, detail="Invalid YouTube privacy setting")
                result = await asyncio.to_thread(publishing_service.youtube_upload, video, title, description, [str(x) for x in tags], privacy)
                return {"platform": platform, "status": "published", "video_id": result.get("id"),
                        "url": f"https://youtu.be/{result.get('id')}" if result.get("id") else None}
            privacy = str(payload.get("privacy") or "")
            result = await asyncio.to_thread(publishing_service.tiktok_upload, video, description or title, privacy)
            return {"platform": platform, **result}
        except HTTPException:
            raise
        except Exception as exc:
            _logger.exception("Direct publishing failed for %s task %s", platform, task_id)
            raise HTTPException(status_code=502, detail=f"{platform.title()} publishing failed: {exc}") from exc

    return router
