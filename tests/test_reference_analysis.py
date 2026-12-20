from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from movie_narrator_web.server import create_app


def test_reference_analysis_returns_style_metrics_without_llm(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    metrics = SimpleNamespace(
        duration_sec=90.0,
        sentence_count=18,
        transcription_status="ok",
        transcription_backend="faster-whisper",
        detected_language="en",
        transcription_error="",
        scene_count=24,
        sentences_per_minute=12.0,
        cuts_per_minute=16.0,
        avg_segment_duration=5.0,
        avg_scene_duration=3.75,
    )
    with patch("movie_narrator.imitate.analyze_reference", return_value=metrics) as analyze, \
         patch("movie_narrator.imitate.metrics_to_params", return_value={"match_topk": 8}), \
         patch("movie_narrator.imitate.metrics_to_preset_name", return_value="douyin-fast"), \
         patch("movie_narrator.imitate.format_analysis_report", return_value="Reference analysis"):
        with TestClient(create_app()) as client:
            response = client.post(
                "/api/reference/analyze",
                files={"video": ("reference.mp4", b"mock-video", "video/mp4")},
                data={"scene_threshold": "27"},
            )

    assert response.status_code == 200
    payload = response.json()
    assert payload["preset"] == "douyin-fast"
    assert payload["params"] == {"match_topk": 8}
    assert payload["metrics"]["duration_sec"] == 90.0
    assert payload["metrics"]["transcription_status"] == "ok"
    assert payload["metrics"]["detected_language"] == "en"
    assert payload["llm_calls"] == 0
    analyze.assert_called_once()
    assert not list((tmp_path / "output" / "_uploads").glob("reference_*"))


def test_reference_analysis_rejects_invalid_threshold(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    with TestClient(create_app()) as client:
        response = client.post(
            "/api/reference/analyze",
            files={"video": ("reference.mp4", b"mock-video", "video/mp4")},
            data={"scene_threshold": "101"},
        )
    assert response.status_code == 422
    assert "between 0 and 100" in response.json()["detail"]


def test_reference_analysis_rejects_non_video_upload(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    with TestClient(create_app()) as client:
        response = client.post(
            "/api/reference/analyze",
            files={"video": ("payload.exe", b"not-a-video", "application/octet-stream")},
        )
    assert response.status_code == 415
