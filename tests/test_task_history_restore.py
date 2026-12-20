"""Regression tests for restart-safe task history."""

import json
from unittest.mock import MagicMock

from movie_narrator_web.tasks import TaskManager


def test_task_manager_restores_terminal_task_from_manifest(tmp_path):
    task_id = "012345abcdef"
    task_dir = tmp_path / "A Movie" / task_id
    task_dir.mkdir(parents=True)
    artifact = task_dir / "script.md"
    artifact.write_text("saved script", encoding="utf-8")
    (task_dir / "task.json").write_text(json.dumps({
        "task_id": task_id,
        "status": "failed",
        "error": "Pipeline stopped",
        "artifacts": [str(artifact)],
        "video_path": None,
        "current_step": "generate_script",
        "log": "Script generation started",
    }), encoding="utf-8")

    manager = TaskManager(base_output_dir=str(tmp_path))
    restored = manager.get_task(task_id)

    assert restored is not None
    assert restored.status == "failed"
    assert restored.error == "Pipeline stopped"
    assert restored.artifacts == [str(artifact.resolve())]
    status = restored.to_status_dict()
    assert status["current_step"] == "generate_script"
    assert "Script generation started" in status["log"]


def test_task_manager_restore_rejects_artifacts_outside_task_directory(tmp_path):
    task_id = "abcdef012345"
    task_dir = tmp_path / "A Movie" / task_id
    task_dir.mkdir(parents=True)
    outside = tmp_path / "private.txt"
    outside.write_text("must not be exposed", encoding="utf-8")
    (task_dir / "task.json").write_text(json.dumps({
        "task_id": task_id,
        "status": "done",
        "artifacts": [str(outside)],
        "video_path": str(outside),
        "current_step": "render_video",
        "log": "",
    }), encoding="utf-8")

    manager = TaskManager(base_output_dir=str(tmp_path))
    restored = manager.get_task(task_id)

    assert restored is not None
    assert restored.artifacts == []
    assert restored.video_path is None


def test_task_manager_marks_interrupted_task_failed(tmp_path):
    task_id = "fedcba987654"
    task_dir = tmp_path / "A Movie" / task_id
    task_dir.mkdir(parents=True)
    (task_dir / "task.json").write_text(json.dumps({
        "task_id": task_id, "status": "running", "artifacts": [],
    }), encoding="utf-8")

    restored = TaskManager(base_output_dir=str(tmp_path)).get_task(task_id)
    assert restored is not None
    assert restored.status == "failed"
    assert "interrupted" in restored.error.lower()


def test_retry_recovers_missing_failed_step_from_pipeline_checkpoint(tmp_path, monkeypatch):
    task_id = "123456abcdef"
    task_dir = tmp_path / "A Movie" / task_id
    task_dir.mkdir(parents=True)
    (task_dir / "pipeline_state.json").write_text("checkpoint", encoding="utf-8")
    (task_dir / "task.json").write_text(json.dumps({
        "task_id": task_id,
        "status": "failed",
        "error": "Script judge returned empty response",
        "artifacts": [],
        "video_path": None,
        "retry_step": None,
        "current_step": "generate_script",
        "log": "Script generation failed",
    }), encoding="utf-8")

    monkeypatch.setattr(
        "movie_narrator_web.tasks.load_pipeline_state",
        lambda path: (object(), "detect_scenes"),
    )
    monkeypatch.setattr(
        "movie_narrator_web.tasks.next_step_after",
        lambda completed: "enrich_research",
    )
    manager = TaskManager(base_output_dir=str(tmp_path))
    manager._executor.submit = MagicMock()

    assert manager.retry_task(task_id) is True
    restored = manager.get_task(task_id)
    assert restored is not None
    assert restored.retry_step == "enrich_research"
    manager._executor.submit.assert_called_once_with(
        manager._continue_task, task_id, True
    )
