"""FastAPI/WebSocketのブラウザ操作面。"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from .game import GameManager


def create_app(manager: GameManager) -> FastAPI:
    app = FastAPI(title="Palmimo Daruma", version="0.1.0")
    web_dir = Path(__file__).resolve().parent.parent / "web"
    assets_dir = web_dir / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(web_dir / "index.html")

    @app.get("/play", include_in_schema=False)
    async def play() -> FileResponse:
        return FileResponse(web_dir / "index.html")

    @app.get("/app.js", include_in_schema=False)
    async def app_js() -> FileResponse:
        bundled = web_dir / "assets" / "index.js"
        return FileResponse(bundled if bundled.is_file() else web_dir / "app.js", media_type="text/javascript")

    @app.get("/styles.css", include_in_schema=False)
    async def styles_css() -> FileResponse:
        bundled = web_dir / "assets" / "index.css"
        return FileResponse(bundled if bundled.is_file() else web_dir / "styles.css", media_type="text/css")

    @app.get("/api/state")
    async def state() -> dict[str, Any]:
        return manager.snapshot()

    @app.get("/api/camera.jpg")
    async def camera_jpeg() -> Response:
        jpeg = manager.camera_jpeg()
        if jpeg is None:
            raise HTTPException(status_code=404, detail="カメラフレームはまだありません")
        return Response(content=jpeg, media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    @app.get("/api/out-capture.jpg")
    async def out_capture_jpeg() -> Response:
        jpeg = manager.out_capture_jpeg()
        if jpeg is None:
            raise HTTPException(status_code=404, detail="アウト時の顔キャプチャはまだありません")
        return Response(content=jpeg, media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    @app.post("/api/start")
    async def start() -> dict[str, Any]:
        manager.start()
        return manager.snapshot()

    @app.post("/api/pause")
    async def pause() -> dict[str, Any]:
        manager.pause()
        return manager.snapshot()

    @app.post("/api/resume")
    async def resume() -> dict[str, Any]:
        manager.resume()
        return manager.snapshot()

    @app.post("/api/reset")
    async def reset() -> dict[str, Any]:
        manager.reset()
        return manager.snapshot()

    @app.post("/api/emergency-stop")
    async def emergency_stop() -> dict[str, Any]:
        manager.emergency_stop()
        return manager.snapshot()

    @app.post("/api/players/{player_id}/goal")
    async def goal(player_id: str) -> dict[str, Any]:
        if not manager.mark_goal(player_id):
            raise HTTPException(status_code=404, detail="プレイヤーが見つかりません")
        return manager.snapshot()

    @app.patch("/api/settings")
    async def settings(payload: dict[str, object]) -> dict[str, Any]:
        try:
            updated = manager.update_settings(payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"settings": updated.__dict__, "state": manager.snapshot()}

    @app.websocket("/ws")
    async def websocket(websocket: WebSocket) -> None:
        await websocket.accept()
        try:
            while True:
                await websocket.send_json(manager.snapshot())
                await asyncio.sleep(0.25)
        except Exception:
            return

    return app
