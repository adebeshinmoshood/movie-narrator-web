from __future__ import annotations

import time
from pathlib import Path
from types import SimpleNamespace

from movie_narrator_web.models import TaskCreateRequest
from movie_narrator_web.tasks import TaskManager


def test_task_manager_preserves_uploaded_video_when_pipeline_fails(monkeypatch, tmp_path):
    """A failed task removes its temporary upload but retains its task-owned source."""
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    uploaded_video = upload_dir / "incoming.mp4"
    uploaded_bytes = b"test video payload"
    uploaded_video.write_bytes(uploaded_bytes)

    captured = {}

    def fake_build_context(**kwargs):
        captured["video"] = kwargs["video"]
        assert Path(kwargs["video"]).is_file(), "pipeline must receive the retained task-owned upload"
        return SimpleNamespace(
            video_path=None,
            audio_path=None,
            services=SimpleNamespace(),
        )

    def fake_run_pipeline(ctx, controller=None):
        raise RuntimeError("simulated pipeline failure")

    monkeypatch.setattr("movie_narrator.contract.build_context", fake_build_context)
    monkeypatch.setattr("movie_narrator.contract.run_pipeline", fake_run_pipeline)

    manager = TaskManager(base_output_dir=str(tmp_path / "output"))
    task_id = manager.create_task(
        TaskCreateRequest(movie="Upload Retention Test"),
        video_path=str(uploaded_video),
    )

    deadline = time.monotonic() + 5
    info = manager.get_task(task_id)
    while info.status == "running" and time.monotonic() < deadline:
        time.sleep(0.01)

    assert info.status == "failed"
    assert not uploaded_video.exists(), "temporary request upload should be cleaned up"

    retained_video = Path(captured["video"])
    assert retained_video.name == "source_video.mp4"
    assert retained_video.parent == info.output_dir
    assert retained_video.read_bytes() == uploaded_bytes
