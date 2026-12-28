# SPDX-FileCopyrightText: 2026 zcbacxc
# SPDX-License-Identifier: AGPL-3.0-or-later

"""FastAPI application factory."""

from __future__ import annotations

from pathlib import Path
import os

from fastapi import FastAPI, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from . import __version__

from .routes import create_router
from .tasks import TaskManager
from .ws import task_ws_endpoint


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(title="Movie Narrator Web API", version=__version__)

    # CORS for local development and an explicitly configured Vercel frontend.
    configured_origins = [item.strip().rstrip("/") for item in os.getenv("MN_CORS_ORIGINS", "").split(",") if item.strip()]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(dict.fromkeys(["http://localhost:5173", "http://127.0.0.1:5173", *configured_origins])),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Shared persistent task store, independent of the process working directory.
    output_dir = Path(os.getenv("MN_OUTPUT_DIR", "output")).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    upload_dir = output_dir / "_uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    manager = TaskManager(base_output_dir=str(output_dir))

    # Routes
    app.include_router(create_router(manager, upload_dir))

    # WebSocket
    @app.websocket("/ws/task/{task_id}")
    async def ws_endpoint(websocket: WebSocket, task_id: str):
        await task_ws_endpoint(websocket, task_id, manager)

    # Health check
    @app.get("/api/health")
    async def health():
        return {"status": "ok"}

    # Serve built frontend (production)
    # Vite builds to this directory (see webui/vite.config.ts build.outDir).
    # When installed via pip, this is included as package data.
    static_dir = Path(__file__).parent / "static"
    if static_dir.exists():
        app.mount("/", StaticFiles(directory=str(static_dir), html=True), name="static")

    return app
