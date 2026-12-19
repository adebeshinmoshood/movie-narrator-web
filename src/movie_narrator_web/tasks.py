# SPDX-FileCopyrightText: 2026 zcbacxc
# SPDX-License-Identifier: AGPL-3.0-or-later

"""TaskManager — create/query/cancel pipeline tasks.

Single-task at a time (ThreadPoolExecutor max_workers=1). Each task
runs build_context + run_pipeline in a background thread, with a
WebSocketConsole and TaskController for progress streaming and cancel.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, Optional

from movie_narrator.contract import PipelineCancelled, sanitize_filename
from movie_narrator.pipeline.errors import PipelinePaused
from .console import WebSocketConsole
from .controller import TaskController
from .form import form_to_context_args, validate_form
from .models import TaskCreateRequest
from .utils import collect_artifacts

_logger = logging.getLogger(__name__)


def _install_checkpoint_cost_tracker_compat() -> None:
    """Make the core runner's checkpoint serialization safe for CostTracker.

    CostTracker owns a threading.Lock, which Pydantic cannot JSON-serialize.
    Temporarily omit only that lock while saving, then rebuild the tracker
    from its recorded call data when a checkpoint is loaded.
    """
    from movie_narrator.pipeline import runner

    if getattr(runner, "_web_cost_tracker_compat", False):
        return

    original_save = runner._save_pipeline_state
    original_load = runner._load_pipeline_state

    def save_with_serializable_tracker(ctx, completed_step):
        tracker = getattr(ctx, "cost_tracker", None)
        lock = getattr(tracker, "_lock", None)
        if tracker is not None and lock is not None:
            tracker._lock = None
        try:
            return original_save(ctx, completed_step)
        finally:
            if tracker is not None and lock is not None:
                tracker._lock = lock

    def load_with_cost_tracker(state_path):
        ctx, completed_step = original_load(state_path)
        tracker_data = getattr(ctx, "cost_tracker", None)
        if isinstance(tracker_data, dict):
            from movie_narrator.utils.cost_tracker import (
                CostTracker, LLMCallRecord, TTSCallRecord,
            )
            tracker = CostTracker()
            tracker.llm_calls = [
                LLMCallRecord(**item) for item in tracker_data.get("llm_calls", [])
                if isinstance(item, dict)
            ]
            tracker.tts_calls = [
                TTSCallRecord(**item) for item in tracker_data.get("tts_calls", [])
                if isinstance(item, dict)
            ]
            ctx.cost_tracker = tracker
        return ctx, completed_step

    runner._save_pipeline_state = save_with_serializable_tracker
    runner._load_pipeline_state = load_with_cost_tracker
    runner._web_cost_tracker_compat = True


class TaskInfo:
    """Runtime state for a single task."""

    def __init__(self, task_id: str, output_dir: Path) -> None:
        self.task_id = task_id
        self.output_dir = output_dir
        self.console = WebSocketConsole()
        self.controller = TaskController()
        self.status: str = "running"  # running | paused | done | failed | cancelled
        self.error: Optional[str] = None
        self.artifacts: list[str] = []
        self.video_path: Optional[str] = None
        self.context = None
        self.retry_step: Optional[str] = None
        self.upload_paths: list[str] = []  # files to clean up after completion
        self._lock = threading.Lock()

    def set_terminal(self, status: str, error: Optional[str] = None) -> None:
        with self._lock:
            if self.status == "cancelling" and status != "cancelled":
                status = "cancelled"
                error = None
            self.status = status
            self.error = error
        self.persist_state()

    def persist_state(self) -> None:
        """Atomically save a small task manifest for restart recovery."""
        with self._lock:
            payload = {
                "task_id": self.task_id,
                "status": self.status,
                "error": self.error,
                "artifacts": list(self.artifacts),
                "video_path": self.video_path,
                "retry_step": self.retry_step,
            }
        _, log_text, current_step = self.console.snapshot()
        payload["log"] = log_text[-200000:]
        payload["current_step"] = current_step
        temporary = self.output_dir / "task.json.tmp"
        manifest = self.output_dir / "task.json"
        try:
            temporary.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            os.replace(temporary, manifest)
        except OSError:
            _logger.exception("Could not persist task state for %s", self.task_id)
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass

    def to_status_dict(self) -> dict:
        with self._lock:
            # Extract current_step from console snapshot (the pipeline
            # runner updates it via console.step(), not via update_step()).
            _, log_text, step = self.console.snapshot()
            return {
                "task_id": self.task_id,
                "status": self.status,
                "current_step": step,
                "log": log_text,
                "error": self.error,
                "artifacts": self.artifacts,
                "video_path": self.video_path,
            }


class TaskManager:
    """Manages pipeline tasks — single concurrent task."""

    def __init__(self, base_output_dir: str = "output") -> None:
        self._tasks: Dict[str, TaskInfo] = {}
        self._executor = ThreadPoolExecutor(max_workers=1)
        self._base_output_dir = Path(base_output_dir)
        self._lock = threading.Lock()

    def create_task(
        self,
        request: TaskCreateRequest,
        video_path: Optional[str] = None,
        bgm_path: Optional[str] = None,
    ) -> str:
        """Create and start a new task. Returns task_id."""
        task_id = uuid.uuid4().hex[:12]
        output_dir = self._base_output_dir / sanitize_filename(request.movie) / task_id
        output_dir.mkdir(parents=True, exist_ok=True)

        # Uploaded files are temporary request assets. Keep the original paths
        # for cleanup, but copy the source video into the task directory so a
        # failed/cancelled task can still be inspected or retried.
        persistent_video_path: Optional[str] = None
        try:
            if video_path:
                source_video = Path(video_path)
                if not source_video.is_file():
                    raise FileNotFoundError(f"Uploaded source video not found: {source_video}")
                persistent_video = output_dir / f"source_video{source_video.suffix.lower()}"
                persistent_video_path = str(persistent_video)
                if source_video.resolve() != persistent_video.resolve():
                    shutil.copy2(source_video, persistent_video)

            form_data = request.to_form_data(
                video_path=persistent_video_path,
                bgm_path=bgm_path,
            )
            errors = validate_form(form_data)
            if errors:
                raise ValueError("; ".join(errors))
        except Exception:
            # A request that fails before the worker is submitted still owns
            # its temporary uploads. Remove those and any partial task copy.
            if persistent_video_path:
                Path(persistent_video_path).unlink(missing_ok=True)
            for temporary_path in (video_path, bgm_path):
                if temporary_path:
                    Path(temporary_path).unlink(missing_ok=True)
            raise

        info = TaskInfo(task_id, output_dir)
        # Only the request-scoped originals are temporary. The task-owned
        # source video intentionally remains in output_dir after completion.
        if video_path:
            info.upload_paths.append(video_path)
        if bgm_path:
            info.upload_paths.append(bgm_path)
        with self._lock:
            self._tasks[task_id] = info

        # Persist the initial state so a restart can identify interrupted tasks.
        info.persist_state()

        # Submit to thread pool
        self._executor.submit(self._run_task, task_id, form_data, output_dir)
        return task_id

    def _run_task(self, task_id: str, form_data, output_dir: Path) -> None:
        """Run the pipeline and pause after exporting the script for review."""
        info = self._tasks[task_id]
        info.console.clear()
        ctx = None
        try:
            if info.controller.is_cancelled():
                raise PipelineCancelled()

            from movie_narrator.contract import build_context, run_pipeline

            kwargs = form_to_context_args(form_data)
            kwargs["output_dir"] = str(output_dir)
            kwargs["services"] = None
            ctx = build_context(**kwargs)
            info.context = ctx
            ctx.services.console = info.console
            # Human review checkpoint: never start TTS until the user continues.
            if hasattr(ctx, "metadata"):
                ctx.metadata["pause_at"] = "export_script_md"
            _install_checkpoint_cost_tracker_compat()
            run_pipeline(ctx, controller=info.controller)
            if info.controller.is_cancelled():
                raise PipelineCancelled()
            info.artifacts = collect_artifacts(ctx, output_dir)
            info.video_path = str(ctx.video_path) if ctx.video_path else None
            info.context = None
            self._cleanup_request_uploads(info)
            info.set_terminal("done")
        except PipelinePaused:
            info.artifacts = collect_artifacts(ctx, output_dir) if ctx is not None else []
            info.retry_step = None
            self._cleanup_request_uploads(info)
            info.set_terminal("paused")
        except PipelineCancelled:
            self._cleanup_request_uploads(info)
            info.set_terminal("cancelled")
        except Exception as e:
            if info.controller.is_cancelled():
                self._cleanup_request_uploads(info)
                info.set_terminal("cancelled")
                return
            if ctx is not None and callable(getattr(ctx, "model_dump", None)):
                info.context = ctx
                try:
                    from movie_narrator.pipeline.runner import _save_pipeline_state, ordered_step_names
                    _, _, failed_step = info.console.snapshot()
                    names = ordered_step_names()
                    index = names.index(failed_step) if failed_step in names else 0
                    info.retry_step = failed_step if failed_step in names else names[0]
                    previous = names[max(0, index - 1)]
                    _save_pipeline_state(ctx, previous)
                except Exception:
                    _logger.exception("Could not save task checkpoint after failure")
            import traceback
            # Clean request-scoped uploads before publishing the terminal state;
            # callers observing failed/cancelled must not race this cleanup.
            self._cleanup_request_uploads(info)
            info.set_terminal("failed", f"{e}" + "\\n" + traceback.format_exc())
        finally:
            self._cleanup_request_uploads(info)

    @staticmethod
    def _cleanup_request_uploads(info: TaskInfo) -> None:
        for p in info.upload_paths:
            try:
                Path(p).unlink(missing_ok=True)
            except Exception:
                _logger.debug("Could not remove temporary upload %s", p, exc_info=True)
        info.upload_paths.clear()


    def continue_task(self, task_id: str) -> bool:
        """Continue a script-reviewed task from the next pipeline step."""
        info = self.get_task(task_id)
        if info is None or info.status != "paused":
            return False
        with info._lock:
            info.status = "running"
            info.error = None
        info.persist_state()
        self._executor.submit(self._continue_task, task_id, False)
        return True

    def retry_task(self, task_id: str) -> bool:
        """Retry only the failed pipeline step using its saved context checkpoint."""
        info = self.get_task(task_id)
        if info is None or info.status != "failed" or not info.retry_step:
            return False
        with info._lock:
            info.status = "running"
            info.error = None
        info.persist_state()
        self._executor.submit(self._continue_task, task_id, True)
        return True

    def _continue_task(self, task_id: str, retry: bool) -> None:
        info = self._tasks[task_id]
        try:
            from movie_narrator.contract import run_pipeline
            from movie_narrator.pipeline.runner import (
                _load_pipeline_state, _save_pipeline_state, _next_step_after,
                ordered_step_names, prepare_rerun,
            )
            ctx = info.context
            state_path = info.output_dir / "pipeline_state.json"
            completed_step = "export_script_md"
            if ctx is None:
                if not state_path.is_file():
                    raise RuntimeError("Saved pipeline checkpoint is missing; this task cannot be resumed safely.")
                ctx, completed_step = _load_pipeline_state(state_path)
                info.context = ctx
            ctx.services.console = info.console
            info.controller.reset()

            if retry:
                failed_step = info.retry_step
                if not failed_step:
                    raise RuntimeError("No failed stage is available to retry.")
                names = ordered_step_names()
                index = names.index(failed_step)
                previous = names[max(0, index - 1)]
                prepare_rerun(ctx, previous, failed_step)
                start_step = failed_step
            else:
                ctx.metadata.pop("pause_at", None)
                start_step = _next_step_after("export_script_md")
                if not start_step:
                    raise RuntimeError("No pipeline step exists after script export.")

            _install_checkpoint_cost_tracker_compat()
            run_pipeline(ctx, controller=info.controller, start_step=start_step)
            info.artifacts = collect_artifacts(ctx, info.output_dir)
            info.video_path = str(ctx.video_path) if ctx.video_path else None
            info.context = None
            info.retry_step = None
            info.set_terminal("done")
        except PipelinePaused:
            info.artifacts = collect_artifacts(info.context, info.output_dir) if info.context is not None else []
            info.retry_step = None
            info.set_terminal("paused")
        except PipelineCancelled:
            info.set_terminal("cancelled")
        except Exception as e:
            if info.context is not None:
                try:
                    _, _, failed_step = info.console.snapshot()
                    from movie_narrator.pipeline.runner import _save_pipeline_state, ordered_step_names
                    names = ordered_step_names()
                    index = names.index(failed_step) if failed_step in names else 0
                    info.retry_step = failed_step if failed_step in names else names[0]
                    _save_pipeline_state(info.context, names[max(0, index - 1)])
                except Exception:
                    _logger.exception("Could not save retry checkpoint")
            import traceback
            info.set_terminal("failed", f"{e}\
{traceback.format_exc()}")

    def get_task(self, task_id: str) -> Optional[TaskInfo]:
        with self._lock:
            known = self._tasks.get(task_id)
        return known if known is not None else self.load_task(task_id)

    def load_task(self, task_id: str) -> Optional[TaskInfo]:
        """Restore a saved task while restricting all paths to its task directory."""
        if not re.fullmatch(r"[a-f0-9]{12}", task_id):
            return None
        base = self._base_output_dir.resolve()
        if not base.is_dir():
            return None
        for index, movie_dir in enumerate(base.iterdir()):
            if index >= 500:
                break
            if movie_dir.is_symlink() or not movie_dir.is_dir():
                continue
            task_dir = movie_dir / task_id
            if task_dir.is_symlink() or not task_dir.is_dir():
                continue
            try:
                task_root = task_dir.resolve(strict=True)
                if not task_root.is_relative_to(base):
                    continue
            except OSError:
                continue
            manifest = task_dir / "task.json"
            if manifest.is_symlink() or not manifest.is_file():
                continue
            try:
                if manifest.stat().st_size > 1_000_000:
                    continue
                payload = json.loads(manifest.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if not isinstance(payload, dict) or payload.get("task_id") != task_id:
                continue
            status = payload.get("status")
            if not isinstance(status, str):
                continue
            error = payload.get("error")
            if status == "running":
                status, error = "failed", "Task was interrupted when the server stopped."
            elif status == "cancelling":
                status, error = "cancelled", "Task was cancelled when the server stopped."
            if status not in {"done", "failed", "cancelled", "paused"}:
                continue

            def safe_file(raw: object) -> Optional[str]:
                if not isinstance(raw, str) or not raw:
                    return None
                candidate = Path(raw)
                if not candidate.is_absolute():
                    candidate = task_dir / candidate
                try:
                    resolved = candidate.resolve(strict=True)
                    if resolved.is_relative_to(task_root) and resolved.is_file():
                        return str(resolved)
                except (OSError, RuntimeError, ValueError):
                    return None
                return None

            info = TaskInfo(task_id, task_dir)
            info.status = status
            info.error = error if isinstance(error, str) else None
            saved_log = payload.get("log")
            saved_step = payload.get("current_step")
            info.console.restore(saved_log[-200000:] if isinstance(saved_log, str) else "", saved_step if isinstance(saved_step, str) else "")
            saved_artifacts = payload.get("artifacts")
            if isinstance(saved_artifacts, list):
                info.artifacts = [
                    valid for item in saved_artifacts[:500]
                    if (valid := safe_file(item)) is not None
                ]
            info.video_path = safe_file(payload.get("video_path"))
            saved_retry_step = payload.get("retry_step")
            info.retry_step = saved_retry_step if isinstance(saved_retry_step, str) else None
            if info.video_path is None:
                for candidate in sorted(task_dir.glob("*.mp4"), reverse=True):
                    info.video_path = safe_file(str(candidate))
                    if info.video_path:
                        break
            if not info.artifacts:
                info.artifacts = [str(p.resolve()) for p in task_dir.iterdir() if p.is_file() and not p.is_symlink() and p.name not in {"task.json", "task.json.tmp"}]
            with self._lock:
                return self._tasks.setdefault(task_id, info)
        return None

    def cancel_task(self, task_id: str) -> bool:
        info = self.get_task(task_id)
        if info is None:
            return False
        with info._lock:
            if info.status in {"done", "failed", "cancelled"}:
                return False
            if info.status == "cancelling":
                return True
            info.status = "cancelling"
            info.controller.cancel()
        info.persist_state()
        return True
