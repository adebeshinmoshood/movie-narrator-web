# SPDX-FileCopyrightText: 2026 zcbacxc
# SPDX-License-Identifier: AGPL-3.0-or-later

"""REST API routes for task management."""

from __future__ import annotations

import asyncio
import json
import math
import os
import re
import subprocess
import uuid
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from typing import Optional

from fastapi import APIRouter, Body, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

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


def create_router(manager: TaskManager, upload_dir: Path) -> APIRouter:
    """Create the REST API router with all endpoints."""
    router = APIRouter(prefix="/api")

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

    @router.post("/tasks", response_model=TaskCreateResponse)
    async def create_task(
        movie: str = Form(...),
        style: str = Form("热血搞笑"),
        duration: int = Form(60),
        voice: str = Form(""),
        format: str = Form("16:9"),
        library_dir: str = Form(""),
        research: bool = Form(False),
        no_bgm: bool = Form(False),
        no_clips: bool = Form(False),
        strict: bool = Form(False),
        subtitle_lang: str = Form(""),
        subtitle_mode: str = Form("original"),
        scene_threshold: Optional[float] = Form(None),
        match_min_score: Optional[float] = Form(None),
        translate_provider: str = Form(""),
        translate_retries: Optional[int] = Form(None),
        narration_preset: str = Form(""),
        lang: str = Form("zh"),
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
            movie=movie, style=style, duration=duration, voice=voice,
            format=format, library_dir=library_dir, research=research,
            no_bgm=no_bgm, no_clips=no_clips, strict=strict,
            subtitle_lang=subtitle_lang, subtitle_mode=subtitle_mode,
            scene_threshold=scene_threshold, match_min_score=match_min_score,
            translate_provider=translate_provider, translate_retries=translate_retries,
            narration_preset=narration_preset,
            lang=lang,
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


    def _task_output_root(info) -> Path:
        """Return an existing task directory proven to be inside the output root."""
        if not info:
            raise HTTPException(status_code=404, detail="Task not found")
        configured_base = Path(manager._base_output_dir).expanduser()
        if configured_base.is_symlink():
            raise HTTPException(status_code=404, detail="Task output directory is unsafe")
        base = configured_base.resolve()
        candidate = Path(info.output_dir).expanduser()
        if not candidate.is_absolute():
            candidate = Path.cwd() / candidate
        try:
            relative = candidate.relative_to(base)
        except ValueError:
            raise HTTPException(status_code=404, detail="Task output directory is outside the managed output root") from None
        current = base
        for part in relative.parts:
            current = current / part
            if current.is_symlink():
                raise HTTPException(status_code=404, detail="Task output directory contains a symbolic link")
        try:
            task_root = candidate.resolve(strict=True)
            task_root.relative_to(base)
        except (OSError, ValueError, RuntimeError):
            raise HTTPException(status_code=404, detail="Task output directory is outside the managed output root") from None
        if not task_root.is_dir():
            raise HTTPException(status_code=404, detail="Task output directory is unavailable")
        return task_root

    def _task_video(info) -> Path:
        if not info or not info.video_path:
            raise HTTPException(status_code=404, detail="Task source video not found")
        task_root = _task_output_root(info)
        try:
            return resolve_managed_file(info.video_path, [task_root])
        except ValueError:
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

    def _require_completed_task(info) -> None:
        if not info or info.status != "done":
            raise HTTPException(status_code=409, detail="Task must be completed successfully before using this studio")

    def _ffmpeg() -> str:
        from shutil import which
        binary = which("ffmpeg")
        if not binary:
            raise HTTPException(status_code=503, detail="FFmpeg is not installed or not on PATH")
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
        params = {"api_key": api_key, "page": page}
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
        if manifest.is_symlink() or root.is_symlink():
            raise HTTPException(status_code=400, detail="Clip manifest is unsafe")
        temporary = root / f".clips-{uuid.uuid4().hex}.tmp"
        try:
            temporary.write_text(json.dumps({"clips": clips}, ensure_ascii=False, indent=2), encoding="utf-8")
            if temporary.is_symlink():
                raise OSError("temporary manifest unexpectedly became a symbolic link")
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
        _require_completed_task(info)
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
        _require_completed_task(info)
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
        except ValueError:
            pass
        except OSError:
            raise HTTPException(status_code=500, detail="Could not delete clip file") from None
        clips = [x for x in clips if x.get("id") != clip_id]
        _save_clip_manifest(manifest, clips)
        return {"deleted": clip_id}

    @router.post("/thumbnail/{task_id}")
    async def create_task_thumbnail(task_id: str, request: dict = Body(default={})):
        info = manager.get_task(task_id)
        _require_completed_task(info)
        source = _task_video(info)
        timestamp = request.get("timestamp", 0)
        if (isinstance(timestamp, bool) or not isinstance(timestamp, (int, float))
                or not math.isfinite(timestamp) or timestamp < 0 or timestamp > 86400):
            raise HTTPException(status_code=422, detail="Thumbnail timestamp must be between 0 and 86400 seconds")
        task_root = _task_output_root(info)
        output = task_root / "thumbnail.jpg"
        if output.is_symlink():
            raise HTTPException(status_code=400, detail="Thumbnail output path is unsafe")
        temporary = task_root / f".thumbnail-{uuid.uuid4().hex}.jpg"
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

    @router.get("/publishing/package/{task_id}")
    async def publishing_package(task_id: str):
        info = manager.get_task(task_id)
        _require_completed_task(info)
        video = _task_video(info)
        metadata = {
            "title": video.stem[:100],
            "description": "Created with Movie Narrator. Review all rights and platform requirements before publishing.",
            "tags": [],
            "video": str(video),
            "platforms": {
                "youtube": {"configured": bool(os.getenv("MN_YOUTUBE_CLIENT_ID") and os.getenv("MN_YOUTUBE_CLIENT_SECRET")), "upload_enabled": False},
                "tiktok": {"configured": bool(os.getenv("MN_TIKTOK_CLIENT_KEY") and os.getenv("MN_TIKTOK_CLIENT_SECRET")), "upload_enabled": False},
            },
            "note": "Direct publishing is disabled until OAuth state validation, secure token storage, and resumable upload confirmation are configured.",
        }
        task_root = _task_output_root(info)
        package_path = task_root / "publishing_package.json"
        if package_path.is_symlink():
            raise HTTPException(status_code=400, detail="Publishing package output path is unsafe")
        temporary = task_root / f".publishing-package-{uuid.uuid4().hex}.tmp"
        try:
            temporary.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(temporary, package_path)
        except OSError:
            raise HTTPException(status_code=500, detail="Could not write publishing package") from None
        finally:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
        return metadata

    @router.get("/publishing/platforms")
    async def publishing_platform_status():
        return {
            "youtube": {"configured": bool(os.getenv("MN_YOUTUBE_CLIENT_ID") and os.getenv("MN_YOUTUBE_CLIENT_SECRET")), "connected": False, "upload_enabled": False},
            "tiktok": {"configured": bool(os.getenv("MN_TIKTOK_CLIENT_KEY") and os.getenv("MN_TIKTOK_CLIENT_SECRET")), "connected": False, "upload_enabled": False},
        }

    return router
