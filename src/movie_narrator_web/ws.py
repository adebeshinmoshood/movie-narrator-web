# SPDX-FileCopyrightText: 2026 zcbacxc
# SPDX-License-Identifier: AGPL-3.0-or-later

"""WebSocket endpoint for real-time progress streaming."""

from __future__ import annotations

import asyncio
import json
import logging
import time

from fastapi import WebSocket, WebSocketDisconnect

from .tasks import TaskManager

_logger = logging.getLogger(__name__)
HEARTBEAT_INTERVAL_SECONDS = 10.0


async def task_ws_endpoint(websocket: WebSocket, task_id: str, manager: TaskManager) -> None:
    """WebSocket handler: push console snapshots to connected clients."""
    await websocket.accept()

    info = manager.get_task(task_id)
    if not info:
        await websocket.send_json({"type": "terminal", "status": "failed", "error": "Task not found"})
        await websocket.close()
        return

    last_version = -1
    last_heartbeat = time.monotonic()

    try:
        while True:
            # Check for client messages (subscribe/cancel)
            try:
                msg = await asyncio.wait_for(websocket.receive_text(), timeout=0.2)
                try:
                    data = json.loads(msg)
                    if data.get("action") == "cancel":
                        manager.cancel_task(task_id)
                except (json.JSONDecodeError, TypeError):
                    pass  # ignore malformed client messages
            except asyncio.TimeoutError:
                pass

            # Push a snapshot immediately on connect, then whenever the
            # console changes. This also synchronizes clients that reconnect
            # after missing one or more progress messages.
            version, text, step = info.console.snapshot()
            if version != last_version:
                last_version = version
                await websocket.send_json({
                    "type": "progress",
                    "step": step,
                    "version": version,
                    "log": text,
                })
                last_heartbeat = time.monotonic()
            elif time.monotonic() - last_heartbeat >= HEARTBEAT_INTERVAL_SECONDS:
                # Keep long-running, quiet pipeline stages from appearing idle
                # to browsers and intermediaries.
                await websocket.send_json({"type": "heartbeat"})
                last_heartbeat = time.monotonic()

            # Check terminal state
            if info.status in ("done", "failed", "cancelled", "paused"):
                status_dict = info.to_status_dict()
                await websocket.send_json({
                    "type": "terminal",
                    "status": info.status,
                    "error": status_dict.get("error"),
                    "artifacts": status_dict.get("artifacts", []),
                    "video_path": status_dict.get("video_path"),
                })
                break

    except WebSocketDisconnect:
        return
    except (RuntimeError, OSError):
        # A browser may close between polling and send_json(). A dropped
        # monitor must not interrupt or fail the background pipeline task.
        _logger.debug("Task WebSocket disconnected: %s", task_id, exc_info=True)
        return
