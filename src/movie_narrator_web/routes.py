# SPDX-FileCopyrightText: 2026 zcbacxc
# SPDX-License-Identifier: AGPL-3.0-or-later

"""REST API routes for task management."""

from __future__ import annotations

import asyncio

from pathlib import Path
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

    return router
