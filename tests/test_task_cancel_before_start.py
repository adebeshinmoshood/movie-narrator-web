from __future__ import annotations

import threading
import time

from movie_narrator_web.models import TaskCreateRequest
from movie_narrator_web.tasks import TaskManager


def test_cancel_requested_while_task_is_queued_is_not_reset(monkeypatch, tmp_path):
    gate = threading.Event()
    started = threading.Event()

    def blocker():
        started.set()
        gate.wait(timeout=5)

    manager = TaskManager(base_output_dir=str(tmp_path / "output"))
    manager._executor.submit(blocker)
    assert started.wait(timeout=2)

    def unexpected_build_context(**kwargs):
        raise AssertionError("pipeline must not start after queued cancellation")

    monkeypatch.setattr("movie_narrator.contract.build_context", unexpected_build_context)

    upload = tmp_path / "queued.mp4"
    upload.write_bytes(b"queued video")
    task_id = manager.create_task(
        TaskCreateRequest(movie="Queued Cancel Test"),
        video_path=str(upload),
    )

    assert manager.cancel_task(task_id) is True
    info = manager.get_task(task_id)
    assert info.status == "cancelling"

    gate.set()
    deadline = time.monotonic() + 5
    while info.status not in {"cancelled", "failed", "done"} and time.monotonic() < deadline:
        time.sleep(0.01)

    assert info.status == "cancelled"
    assert not upload.exists()
    assert (info.output_dir / "source_video.mp4").is_file()
    manager._executor.shutdown(wait=True)
