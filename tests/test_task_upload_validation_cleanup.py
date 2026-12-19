from pathlib import Path

import pytest

from movie_narrator_web.models import TaskCreateRequest
from movie_narrator_web.tasks import TaskManager


def test_invalid_task_cleans_temporary_upload_and_partial_task_copy(tmp_path):
    upload = tmp_path / "incoming.mp4"
    upload.write_bytes(b"uploaded video")
    bgm = tmp_path / "incoming.mp3"
    bgm.write_bytes(b"uploaded audio")

    manager = TaskManager(base_output_dir=str(tmp_path / "output"))

    with pytest.raises(ValueError, match="Movie name is required"):
        manager.create_task(
            TaskCreateRequest(movie=""),
            video_path=str(upload),
            bgm_path=str(bgm),
        )

    assert not upload.exists()
    assert not bgm.exists()
    retained_copies = list((tmp_path / "output").rglob("source_video.mp4"))
    assert retained_copies == []
