import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from movie_narrator_web.routes import create_router


class FakeManager:
    def __init__(self, output_dir: Path, info):
        self._base_output_dir = output_dir
        self.info = info

    def get_task(self, task_id: str):
        return self.info if task_id == "task-1" else None


def make_client(tmp_path: Path, status: str = "done"):
    output = tmp_path / "task-output"
    output.mkdir()
    source = output / "source.mp4"
    source.write_bytes(b"video")
    info = SimpleNamespace(
        status=status,
        output_dir=output,
        video_path=source,
    )
    manager = FakeManager(tmp_path, info)
    app = FastAPI()
    app.include_router(create_router(manager, tmp_path / "uploads"))
    return TestClient(app), output


@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [
        ("post", "/api/clips/task-1", {"start": 0, "end": 5}),
        ("post", "/api/thumbnail/task-1", {"timestamp": 0}),
        ("get", "/api/publishing/package/task-1", None),
    ],
)
@pytest.mark.parametrize("status", ["failed", "cancelled", "running"])
def test_studio_media_requires_successfully_completed_task(tmp_path, method, path, payload, status):
    client, _ = make_client(tmp_path, status=status)
    response = getattr(client, method)(path, json=payload) if payload is not None else client.get(path)
    assert response.status_code == 409


@pytest.mark.parametrize("filename,endpoint", [
    ("thumbnail.jpg", "/api/thumbnail/task-1"),
    ("publishing_package.json", "/api/publishing/package/task-1"),
])
def test_generated_output_symlink_is_rejected(tmp_path, filename, endpoint):
    client, output = make_client(tmp_path)
    outside = tmp_path / "outside.txt"
    outside.write_text("must remain unchanged")
    try:
        (output / filename).symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("Symlinks are unavailable on this platform")
    response = client.post(endpoint, json={"timestamp": 0}) if "thumbnail" in endpoint else client.get(endpoint)
    assert response.status_code == 400
    assert outside.read_text() == "must remain unchanged"


def test_clip_delete_reports_filesystem_errors(tmp_path, monkeypatch):
    client, output = make_client(tmp_path)
    clip_root = output / "clips"
    clip_root.mkdir()
    clip_id = "a1b2c3d4e5f6"
    (clip_root / "clips.json").write_text(
        '{"clips":[{"id":"a1b2c3d4e5f6","start":0,"end":5,"aspect":"9:16","name":"Clip"}]}',
        encoding="utf-8",
    )
    clip_path = clip_root / (clip_id + ".mp4")
    clip_path.write_bytes(b"clip")
    original_unlink = Path.unlink

    def failing_unlink(path, *args, **kwargs):
        if path == clip_path:
            raise PermissionError("denied")
        return original_unlink(path, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", failing_unlink)
    response = client.delete("/api/clips/task-1/" + clip_id + "?confirmed=true")
    assert response.status_code == 500
    assert clip_path.exists()

def test_task_output_outside_managed_root_is_rejected(tmp_path):
    base = tmp_path / "managed"
    base.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    source = outside / "source.mp4"
    source.write_bytes(b"video")
    info = SimpleNamespace(status="done", output_dir=outside, video_path=source)
    manager = FakeManager(base, info)
    app = FastAPI()
    app.include_router(create_router(manager, tmp_path / "uploads"))

    response = TestClient(app).get("/api/clips/task-1")
    assert response.status_code == 404


def test_symlinked_task_output_root_is_rejected(tmp_path):
    base = tmp_path / "managed"
    base.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    source = outside / "source.mp4"
    source.write_bytes(b"video")
    linked_root = base / "task-output"
    try:
        linked_root.symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("Symlinks are unavailable on this platform")
    info = SimpleNamespace(status="done", output_dir=linked_root, video_path=source)
    manager = FakeManager(base, info)
    app = FastAPI()
    app.include_router(create_router(manager, tmp_path / "uploads"))

    response = TestClient(app).get("/api/clips/task-1")
    assert response.status_code == 404


def test_symlinked_clips_directory_is_rejected(tmp_path):
    client, output = make_client(tmp_path)
    outside = tmp_path / "outside-clips"
    outside.mkdir()
    try:
        (output / "clips").symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("Symlinks are unavailable on this platform")

    response = client.get("/api/clips/task-1")
    assert response.status_code == 400


@pytest.mark.parametrize(
    "payload",
    [
        {"start": True, "end": 5},
        {"start": 0, "end": False},
        {"start": float("nan"), "end": 5},
        {"start": 0, "end": float("inf")},
    ],
)
def test_clip_creation_rejects_boolean_and_non_finite_times(tmp_path, payload):
    client, _ = make_client(tmp_path)
    response = client.post(
        "/api/clips/task-1",
        content=json.dumps(payload, allow_nan=True),
        headers={"content-type": "application/json"},
    )
    assert response.status_code == 422


def test_thumbnail_rejects_boolean_and_non_finite_timestamp(tmp_path):
    client, _ = make_client(tmp_path)
    for timestamp in (True, float("nan"), float("inf")):
        response = client.post(
            "/api/thumbnail/task-1",
            content=json.dumps({"timestamp": timestamp}, allow_nan=True),
            headers={"content-type": "application/json"},
        )
        assert response.status_code == 422
