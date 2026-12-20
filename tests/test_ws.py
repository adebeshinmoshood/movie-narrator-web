from types import SimpleNamespace

from fastapi.testclient import TestClient

from movie_narrator_web import server


class _Console:
    def snapshot(self):
        return 1, "▶ generate_script...", "generate_script"


class _Manager:
    def __init__(self, status="done"):
        self.info = SimpleNamespace(
            status=status,
            console=_Console(),
            to_status_dict=lambda: {
                "error": None,
                "artifacts": [],
                "video_path": None,
            },
        )

    def get_task(self, task_id):
        return self.info if task_id == "task-123" else None

    def cancel_task(self, task_id):
        return True


def test_task_websocket_sends_initial_snapshot_and_terminal_state(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    manager = _Manager(status="done")
    monkeypatch.setattr(server, "TaskManager", lambda: manager)

    with TestClient(server.create_app()) as client:
        with client.websocket_connect("/ws/task/task-123") as websocket:
            progress = websocket.receive_json()
            terminal = websocket.receive_json()

    assert progress == {
        "type": "progress",
        "step": "generate_script",
        "version": 1,
        "log": "▶ generate_script...",
    }
    assert terminal["type"] == "terminal"
    assert terminal["status"] == "done"


def test_task_websocket_reports_missing_task(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(server, "TaskManager", lambda: _Manager())

    with TestClient(server.create_app()) as client:
        with client.websocket_connect("/ws/task/missing") as websocket:
            message = websocket.receive_json()

    assert message["type"] == "terminal"
    assert message["status"] == "failed"
    assert message["error"] == "Task not found"
