"""Palmimo Portalのエントリーポイント。"""

from __future__ import annotations

import argparse
import logging
import os
import time

from daruma.game import GameManager
from daruma.model import DIFFICULTIES, Settings
from daruma.server import create_app

LOGGER = logging.getLogger("palmimo_daruma")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Palmimo Daruma Webアプリ")
    parser.add_argument("--mode", choices=("simulator", "hardware"), default="simulator")
    parser.add_argument(
        "--play-mode",
        choices=("simple_solo", "solo", "multiplayer", "survival", "time_attack", "practice"),
        default="solo",
    )
    parser.add_argument("--difficulty", choices=tuple(DIFFICULTIES), default="normal")
    parser.add_argument("--player-count", type=int, default=1)
    parser.add_argument("--game-time", type=int, default=60)
    parser.add_argument("--motion-threshold", type=float, default=0.03)
    parser.add_argument("--volume", type=int, default=70)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--pose-model", default="models/pose_landmarker_lite.task")
    parser.add_argument("--camera-input", choices=("synthetic", "webcam"), default="synthetic")
    parser.add_argument("--camera-device", type=int, default=0)
    parser.add_argument("--goal-mode", choices=("manual", "image_line", "external_camera"), default="manual")
    parser.add_argument("--goal-line-x", type=float, default=0.85)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--no-web", action="store_true", help="WebサーバーなしでSimulatorを自動実行する開発用オプション")
    parser.add_argument("--autostart", action="store_true", help="起動時にゲームを開始する")
    args = parser.parse_args()
    if not 1 <= args.player_count <= 4:
        parser.error("--player-count は1から4の範囲で指定してください")
    if args.play_mode in {"simple_solo", "solo"}:
        args.player_count = 1
    if args.game_time < 1:
        parser.error("--game-time は1以上で指定してください")
    if not 0.0 < args.motion_threshold <= 1.0:
        parser.error("--motion-threshold は0より大きく1以下で指定してください")
    if not 0 <= args.volume <= 100:
        parser.error("--volume は0から100の範囲で指定してください")
    if not 0.0 < args.goal_line_x < 1.0:
        parser.error("--goal-line-x は0から1の間で指定してください")
    if not 1024 <= args.port <= 65535:
        parser.error("--port は1024から65535の範囲で指定してください")
    return args


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = parse_args()
    settings = Settings(
        mode=args.mode,
        play_mode=args.play_mode,
        difficulty=args.difficulty,
        player_count=args.player_count,
        game_time=args.game_time,
        motion_threshold=args.motion_threshold,
        volume=args.volume,
        port=args.port,
        pose_model=args.pose_model,
        camera_input=args.camera_input,
        camera_device=args.camera_device,
        goal_mode=args.goal_mode,
        goal_line_x=args.goal_line_x,
        seed=args.seed,
    )
    manager = GameManager(settings)
    LOGGER.info("app id: %s", os.environ.get("PALMIMO_APP_ID", "(Portalの外で実行中)"))

    try:
        if args.no_web or args.autostart:
            manager.start()
        if args.no_web:
            deadline = time.monotonic() + settings.game_time + 10
            while time.monotonic() < deadline:
                snapshot = manager.snapshot()
                if snapshot["state"] in ("GAME_CLEAR", "GAME_OVER", "TIME_UP", "ERROR"):
                    break
                time.sleep(0.2)
            return

        import uvicorn

        app = create_app(manager)
        uvicorn.run(app, host=args.host, port=args.port, log_level="info")
    finally:
        manager.shutdown()


if __name__ == "__main__":
    main()
