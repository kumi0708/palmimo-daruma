"""Palmimo Darumaの状態機械とゲームループ。"""

from __future__ import annotations

import logging
import json
import random
import threading
import time
from collections import deque
from dataclasses import replace
from pathlib import Path
from typing import Any, Callable, Protocol

from .model import (
    DIFFICULTIES,
    CameraSnapshot,
    GameSnapshot,
    GameState,
    OutCaptureSnapshot,
    PlayerSnapshot,
    PlayerStatus,
    PoseLandmark,
    PoseObservation,
    RobotSnapshot,
    Settings,
)
from .motion import MediaPipePoseDetector, MotionDetector
from .robot import MockRobotAdapter, PalmimoRobotAdapter, RobotInterface
from .tracking import PlayerTracker

LOGGER = logging.getLogger(__name__)


class PoseSource(Protocol):
    def read(self) -> list[PoseObservation]: ...
    def close(self) -> None: ...
    def telemetry(self) -> CameraSnapshot: ...
    def latest_jpeg(self) -> bytes | None: ...


class SimulatorPoseSource:
    """実機なしでプレイヤー登録・校正・判定を通せる固定姿勢ソース。"""

    def __init__(self, player_count: int, seed: int) -> None:
        self.player_count = player_count
        self.random = random.Random(seed)

    def read(self) -> list[PoseObservation]:
        observations: list[PoseObservation] = []
        for index in range(self.player_count):
            center_x = 0.25 + index * (0.5 / max(1, self.player_count - 1)) if self.player_count > 1 else 0.5
            observations.append(_synthetic_pose(center_x))
        return observations

    def close(self) -> None:
        return None

    def telemetry(self) -> CameraSnapshot:
        return CameraSnapshot(source="synthetic", available=False, pose_count=self.player_count)

    def latest_jpeg(self) -> bytes | None:
        return None


class CameraPoseSource:
    """Palmimo HeadCameraとMediaPipe Pose Landmarkerをつなぐソース。"""

    def __init__(self, robot: PalmimoRobotAdapter, model_path: str, max_players: int) -> None:
        self.robot = robot
        self._source = FramePoseSource(
            source_name="palmimo_camera",
            reader=self.robot.camera.read,
            model_path=model_path,
            max_players=max_players,
        )

    def read(self) -> list[PoseObservation]:
        return self._source.read()

    def close(self) -> None:
        self._source.close()

    def telemetry(self) -> CameraSnapshot:
        return self._source.telemetry()

    def latest_jpeg(self) -> bytes | None:
        return self._source.latest_jpeg()


class OpenCVCameraPoseSource:
    """Windows/macOSのWebカメラをSimulator Modeで利用するPoseSource。"""

    def __init__(self, device: int, model_path: str, max_players: int) -> None:
        import cv2

        self._cv2 = cv2
        self.capture = cv2.VideoCapture(device)
        if not self.capture.isOpened():
            self.capture.release()
            raise RuntimeError(f"Webカメラを開けません: device={device}")
        self._source = FramePoseSource(
            source_name=f"webcam:{device}",
            reader=self.capture.read,
            model_path=model_path,
            max_players=max_players,
        )

    def read(self) -> list[PoseObservation]:
        return self._source.read()

    def close(self) -> None:
        self._source.close()
        self.capture.release()

    def telemetry(self) -> CameraSnapshot:
        return self._source.telemetry()

    def latest_jpeg(self) -> bytes | None:
        return self._source.latest_jpeg()


class FramePoseSource:
    """フレーム取得、Pose Landmarker推論、JPEGスナップショット、性能計測の共通部。"""

    def __init__(
        self,
        source_name: str,
        reader: Callable[[], tuple[bool, Any]],
        model_path: str,
        max_players: int,
    ) -> None:
        import cv2

        self._cv2 = cv2
        self._reader = reader
        self._detector = MediaPipePoseDetector(model_path, num_poses=max_players)
        self._source_name = source_name
        self._lock = threading.Lock()
        self._jpeg: bytes | None = None
        self._last_frame_time = 0.0
        self._fps = 0.0
        self._frame_width = 0
        self._frame_height = 0
        self._pose_count = 0

    def read(self) -> list[PoseObservation]:
        ok, frame = self._reader()
        if not ok or frame is None:
            return []
        now = time.monotonic()
        if self._last_frame_time:
            instant_fps = 1.0 / max(now - self._last_frame_time, 1e-6)
            self._fps = instant_fps if not self._fps else self._fps * 0.85 + instant_fps * 0.15
        self._last_frame_time = now
        self._frame_height, self._frame_width = frame.shape[:2]
        observations = self._detector.detect(frame, int(now * 1000))
        self._pose_count = len(observations)
        ok_jpeg, encoded = self._cv2.imencode(".jpg", frame, [int(self._cv2.IMWRITE_JPEG_QUALITY), 82])
        if ok_jpeg:
            with self._lock:
                self._jpeg = encoded.tobytes()
        return observations

    def close(self) -> None:
        self._detector.close()

    def telemetry(self) -> CameraSnapshot:
        return CameraSnapshot(
            source=self._source_name,
            available=self._last_frame_time > 0,
            fps=round(self._fps, 2),
            inference_ms=round(self._detector.last_inference_ms, 2),
            pose_count=self._pose_count,
            frame_width=self._frame_width,
            frame_height=self._frame_height,
            last_frame_at=self._last_frame_time,
        )

    def latest_jpeg(self) -> bytes | None:
        with self._lock:
            return self._jpeg


class GameManager:
    """状態遷移を一元管理し、Web/APIとロボット制御を仲介する。"""

    def __init__(self, settings: Settings) -> None:
        if settings.play_mode == "simple_solo":
            settings = replace(settings, player_count=1)
        self.settings = settings
        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._started_at = 0.0
        self._state_started_at = 0.0
        self._round_deadline = 0.0
        self._calibration: dict[str, list[PoseObservation]] = {}
        self._motion_detector = MotionDetector(settings.body_weight, settings.joint_weight)
        self._tracker = PlayerTracker(settings.player_count)
        self._players: dict[str, PlayerSnapshot] = {}
        self._scores: dict[str, int] = {}
        self._history: deque[dict[str, str | float]] = deque(maxlen=100)
        self._pending_settings: Settings | None = None
        self._random = random.Random(settings.seed)
        self._voice_patterns = _load_voice_patterns()
        self._out_capture_jpeg: bytes | None = None
        self._snapshot = GameSnapshot(mode=settings.mode, robot=RobotSnapshot(mode=settings.mode))
        self.robot: RobotInterface
        self.pose_source: PoseSource

        if settings.mode == "hardware":
            self.robot = PalmimoRobotAdapter(settings)
            model_path = str(Path(model_path_for(settings)).resolve())
            try:
                self.pose_source = CameraPoseSource(self.robot, model_path, settings.player_count)
            except (FileNotFoundError, RuntimeError) as exc:
                LOGGER.warning("Pose Landmarkerを初期化できません。判定はUNKNOWNになります: %s", exc)
                self.pose_source = EmptyPoseSource()
        else:
            self.robot = MockRobotAdapter(settings)
            if settings.camera_input == "webcam":
                model_path = str(Path(model_path_for(settings)).resolve())
                try:
                    self.pose_source = OpenCVCameraPoseSource(
                        settings.camera_device,
                        model_path,
                        settings.player_count,
                    )
                except (FileNotFoundError, RuntimeError) as exc:
                    LOGGER.warning("Webカメラ入力を初期化できません: %s", exc)
                    self.pose_source = EmptyPoseSource(source="webcam")
            else:
                self.pose_source = SimulatorPoseSource(settings.player_count, settings.seed)

        self.robot.initialize()
        self._snapshot.camera = self.pose_source.telemetry()
        self._transition(GameState.IDLE, "待機中")

    def start(self) -> None:
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            if self._pending_settings is not None and self._snapshot.state in {
                GameState.IDLE,
                GameState.GAME_CLEAR,
                GameState.GAME_OVER,
                GameState.TIME_UP,
            }:
                self._apply_pending_settings()
                self._tracker = PlayerTracker(self.settings.player_count)
            self._stop_event.clear()
            self._pause_event.clear()
            self._started_at = time.monotonic()
            self._thread = threading.Thread(target=self._run, name="daruma-game", daemon=True)
            self._thread.start()

    def pause(self) -> None:
        with self._lock:
            if self._snapshot.state in (GameState.IDLE, GameState.GAME_CLEAR, GameState.GAME_OVER, GameState.TIME_UP):
                return
            self._pause_event.set()
            self._transition(GameState.PAUSED, "一時停止中")

    def resume(self) -> None:
        with self._lock:
            if not self._pause_event.is_set():
                return
            self._pause_event.clear()
            self._transition(self._snapshot.history[-1].get("from", GameState.READY), "再開")

    def reset(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=2.0)
        with self._lock:
            self._stop_event.clear()
            self._pause_event.clear()
            self._players.clear()
            self._scores.clear()
            self._calibration.clear()
            self._tracker = PlayerTracker(self.settings.player_count)
            self._motion_detector = MotionDetector(self.settings.body_weight, self.settings.joint_weight)
            self._snapshot = GameSnapshot(mode=self.settings.mode, robot=self.robot.snapshot())
            self._out_capture_jpeg = None
            self._transition(GameState.IDLE, "待機中")

    def emergency_stop(self) -> None:
        self._stop_event.set()
        with self._lock:
            try:
                self.robot.stop()
            finally:
                self._transition(GameState.EMERGENCY_STOP, "緊急停止しました")

    def mark_goal(self, player_id: str) -> bool:
        with self._lock:
            player = self._players.get(player_id)
            if player is None:
                return False
            player.status = PlayerStatus.GOAL
            player.goal_reached = True
            self._scores[player_id] = self._scores.get(player_id, 0) + 1
            self.robot.speak(self._random.choice(self._voice_patterns.get("goal", ["おめでとう！"])))
            return True

    def update_settings(self, values: dict[str, object]) -> Settings:
        """Webからの変更を次ラウンド用に保持する。"""
        with self._lock:
            candidate = self.settings.__dict__.copy()
            for key in (
                "difficulty",
                "motion_threshold",
                "volume",
                "game_time",
                "play_mode",
                "goal_mode",
                "goal_line_x",
            ):
                if key in values:
                    candidate[key] = values[key]
            if candidate["difficulty"] not in DIFFICULTIES:
                raise ValueError("difficultyが不正です")
            candidate["motion_threshold"] = float(candidate["motion_threshold"])
            candidate["volume"] = int(candidate["volume"])
            candidate["game_time"] = int(candidate["game_time"])
            candidate["goal_line_x"] = float(candidate["goal_line_x"])
            if candidate["play_mode"] not in {
                "simple_solo",
                "solo",
                "multiplayer",
                "survival",
                "time_attack",
                "practice",
            }:
                raise ValueError("play_mode is invalid")
            if candidate["play_mode"] == "simple_solo":
                candidate["player_count"] = 1
            if candidate["goal_mode"] not in {"manual", "image_line", "external_camera"}:
                raise ValueError("goal_mode is invalid")
            if not 0.0 < candidate["motion_threshold"] <= 1.0:
                raise ValueError("motion_thresholdが不正です")
            if not 0.0 < candidate["goal_line_x"] < 1.0:
                raise ValueError("goal_line_x is invalid")
            self._pending_settings = Settings(**candidate)
            return self._pending_settings

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            now = time.monotonic()
            snapshot = self._snapshot
            snapshot.elapsed_seconds = max(0.0, now - self._started_at) if self._started_at else 0.0
            snapshot.remaining_seconds = max(0.0, self.settings.game_time - snapshot.elapsed_seconds)
            snapshot.players = list(self._players.values())
            snapshot.robot = self.robot.snapshot()
            snapshot.camera = self.pose_source.telemetry()
            snapshot.updated_at = time.time()
            return snapshot.to_dict()

    def camera_jpeg(self) -> bytes | None:
        return self.pose_source.latest_jpeg()

    def out_capture_jpeg(self) -> bytes | None:
        with self._lock:
            return self._out_capture_jpeg

    def shutdown(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=2.0)
        self.pose_source.close()
        self.robot.shutdown()

    def _run(self) -> None:
        try:
            self._transition(GameState.PLAYER_REGISTRATION, "プレイヤーを認識しています")
            self._register_players()
            self.robot.speak(self._random.choice(self._voice_patterns.get("start", ["始めるよ！"])))
            self._transition(GameState.READY, "準備完了")
            time.sleep(2.0)
            while not self._stop_event.is_set():
                if self._pause_event.is_set():
                    time.sleep(0.1)
                    continue
                if time.monotonic() - self._started_at >= self.settings.game_time:
                    self._transition(GameState.TIME_UP, "時間切れ")
                    break
                self._play_round()
                if any(player.status == PlayerStatus.GOAL for player in self._players.values()):
                    self._transition(GameState.GAME_CLEAR, "goal reached")
                    break
                if all(player.status in (PlayerStatus.OUT, PlayerStatus.GOAL) for player in self._players.values()):
                    self._transition(GameState.GAME_OVER, "全員がゴールまたはアウトになりました")
                    break
                if any(player.status == PlayerStatus.GOAL for player in self._players.values()):
                    self._transition(GameState.GAME_CLEAR, "ゴール達成")
                    break
            self.robot.stop()
        except Exception as exc:  # ループの例外をPortalログとWebに残す。
            LOGGER.exception("ゲームループでエラー")
            self._transition(GameState.ERROR, f"エラー: {exc}")

    def _register_players(self) -> None:
        observations = self.pose_source.read()
        tracked = self._tracker.update(observations, time.monotonic())
        with self._lock:
            for item in tracked[: self.settings.player_count]:
                self._players[item.player_id] = PlayerSnapshot(
                    id=item.player_id,
                    status=PlayerStatus.SAFE,
                    confidence=item.observation.confidence if item.observation else 0.0,
                    bounding_box=_bbox_dict(item.observation),
                    visible=item.visible,
                    last_seen_at=item.last_seen_at,
                )
                self._scores[item.player_id] = 0
        if not self._players:
            raise RuntimeError("プレイヤーを認識できませんでした")

    def _play_round(self) -> None:
        self._snapshot.round_number += 1
        self._transition(GameState.TURN_BACK, "Palmimoが後ろを向きます")
        self.robot.set_expression("thinking")
        self.robot.turn_back()
        if self._stop_event.is_set():
            return

        self._transition(GameState.CHANTING, "だるまさんがころんだ")
        self.robot.set_expression("happy")
        self.robot.speak(self._chant())
        # フェイントはPalmimoの旋回中だけに限定し、判定中のカメラ揺れを避ける。
        feint = self._choose_feint()
        if feint == "peek":
            self.robot.look(yaw=0.2)
            time.sleep(0.25)
            self.robot.look()
        elif feint == "pause":
            time.sleep(0.45)
        elif feint == "slow":
            time.sleep(1.8)
        elif feint == "fast":
            time.sleep(0.7)
        else:
            time.sleep(1.2)
        self._transition(GameState.TURN_FRONT, "Palmimoが振り返ります")
        self.robot.turn_front()
        self.robot.stop()

        self._transition(GameState.CALIBRATION, "カメラを安定させています")
        self._calibration.clear()
        calibration_deadline = time.monotonic() + 0.8
        while time.monotonic() < calibration_deadline and not self._stop_event.is_set():
            tracked = self._tracker.update(self.pose_source.read(), time.monotonic())
            for item in tracked:
                if item.observation:
                    self._calibration.setdefault(item.player_id, []).append(item.observation)
            time.sleep(0.05)
        for player_id, frames in self._calibration.items():
            self._motion_detector.calibrate(player_id, frames)

        self._transition(GameState.JUDGING, "動きを判定中")
        judging_deadline = time.monotonic() + self.settings.difficulty_config.monitoring_seconds
        sustained: dict[str, float] = {}
        while time.monotonic() < judging_deadline and not self._stop_event.is_set():
            now = time.monotonic()
            for item in self._tracker.update(self.pose_source.read(), now):
                self._update_player_score(item.player_id, item.observation, item.visible, now, sustained)
            time.sleep(0.05)

        self._transition(GameState.ROUND_RESULT, "ラウンド結果")
        self.robot.set_expression("angry" if any(player.status == PlayerStatus.OUT for player in self._players.values()) else "happy")
        if not any(player.status == PlayerStatus.OUT for player in self._players.values()):
            self.robot.speak(self._random.choice(self._voice_patterns.get("safe", ["なかなかやるね"])))
        time.sleep(0.5)
        self._apply_pending_settings()

    def _update_player_score(
        self,
        player_id: str,
        observation: PoseObservation | None,
        visible: bool,
        now: float,
        sustained: dict[str, float],
    ) -> None:
        player = self._players.get(player_id)
        if player is None or player.status in (PlayerStatus.OUT, PlayerStatus.GOAL):
            return
        self._snapshot.active_player = player_id
        if not visible or observation is None:
            player.status = PlayerStatus.UNKNOWN
            player.visible = False
            return
        score = self._motion_detector.score(player_id, observation)
        player.visible = True
        player.confidence = observation.confidence
        player.last_seen_at = now
        player.bounding_box = _bbox_dict(observation)
        player.landmarks = _landmarks_list(observation)
        player.motion_score = score.total
        player.body_motion_score = score.body_motion
        player.joint_motion_score = score.joint_motion
        if score.valid and score.total >= self.settings.difficulty_config.motion_threshold:
            sustained.setdefault(player_id, now)
            player.status = PlayerStatus.MOVING
            if (
                self.settings.play_mode != "practice"
                and now - sustained[player_id] >= self.settings.difficulty_config.motion_duration_ms / 1000
            ):
                player.status = PlayerStatus.OUT
                self._capture_out_player(player_id, observation)
                self.robot.set_expression("angry")
                self.robot.look(yaw=0.25)
                self.robot.speak(
                    self._random.choice(self._voice_patterns["moving"]).format(
                        player=player_id.replace("PLAYER_", "プレイヤー")
                    )
                )
        else:
            sustained.pop(player_id, None)
            player.status = PlayerStatus.SAFE
        if self.settings.goal_mode == "image_line" and self._crossed_image_goal(observation):
            self.mark_goal(player_id)

    def _crossed_image_goal(self, observation: PoseObservation) -> bool:
        """画像座標のゴールライン判定。単眼カメラから実距離は推定しない。"""
        ankle_ids = (27, 28)
        ankles = [observation.landmarks[index].x for index in ankle_ids if index in observation.landmarks]
        return bool(ankles) and max(ankles) >= self.settings.goal_line_x

    def _capture_out_player(self, player_id: str, observation: PoseObservation) -> None:
        """アウト判定時の顔領域をメモリ上へ一時保持する。画像は保存・送信しない。"""
        jpeg = self.pose_source.latest_jpeg()
        if jpeg is None:
            return
        try:
            import cv2
            import numpy as np

            frame = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv2.IMREAD_COLOR)
            if frame is None:
                return
            height, width = frame.shape[:2]
            face_points = [
                point
                for index, point in observation.landmarks.items()
                if index <= 10 and point.visibility >= 0.35
            ]
            if len(face_points) >= 2:
                xs = [point.x for point in face_points]
                ys = [point.y for point in face_points]
                x0, x1 = min(xs), max(xs)
                y0, y1 = min(ys), max(ys)
                padding_x = max(x1 - x0, 0.04) * 0.55
                padding_y = max(y1 - y0, 0.05) * 0.7
            else:
                x, y, box_width, box_height = observation.bbox
                x0, x1 = x, x + box_width
                y0, y1 = y, y + box_height * 0.45
                padding_x = box_width * 0.08
                padding_y = box_height * 0.06
            left = max(0, int((x0 - padding_x) * width))
            top = max(0, int((y0 - padding_y) * height))
            right = min(width, int((x1 + padding_x) * width))
            bottom = min(height, int((y1 + padding_y) * height))
            if right <= left or bottom <= top:
                return
            crop = frame[top:bottom, left:right]
            ok, encoded = cv2.imencode(".jpg", crop, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
            if not ok:
                return
            self._out_capture_jpeg = encoded.tobytes()
            with self._lock:
                self._snapshot.out_capture = OutCaptureSnapshot(
                    player_id=player_id,
                    available=True,
                    captured_at=time.time(),
                    source=self.pose_source.telemetry().source,
                )
        except Exception:
            LOGGER.exception("アウト時の顔キャプチャに失敗しました")

    def _apply_pending_settings(self) -> None:
        if self._pending_settings is not None:
            self.settings = self._pending_settings
            self._pending_settings = None

    def _transition(self, state: GameState | str, message: str) -> None:
        if isinstance(state, str):
            state = GameState(state)
        with self._lock:
            previous = self._snapshot.state
            self._snapshot.state = state
            self._snapshot.message = message
            self._state_started_at = time.monotonic()
            self._history.append({"from": previous.value, "to": state.value, "message": message, "at": time.time()})
            self._snapshot.history = list(self._history)
        LOGGER.info("state %s -> %s: %s", previous.value, state.value, message)

    def _chant(self) -> str:
        return self._random.choice(self._voice_patterns["chant"])

    def _choose_feint(self) -> str:
        probability = self.settings.difficulty_config.feint_probability
        if self._random.random() > probability:
            return "normal"
        choices = ("fast", "slow", "pause", "peek")
        return self._random.choice(choices)


class EmptyPoseSource:
    def __init__(self, source: str = "unavailable") -> None:
        self.source = source

    def read(self) -> list[PoseObservation]:
        return []

    def close(self) -> None:
        return None

    def telemetry(self) -> CameraSnapshot:
        return CameraSnapshot(source=self.source, available=False)

    def latest_jpeg(self) -> bytes | None:
        return None


def model_path_for(settings: Settings) -> str:
    return settings.pose_model


def _synthetic_pose(center_x: float) -> PoseObservation:
    points = {
        11: PoseLandmark(center_x - 0.08, 0.32, visibility=0.95),
        12: PoseLandmark(center_x + 0.08, 0.32, visibility=0.95),
        13: PoseLandmark(center_x - 0.13, 0.46, visibility=0.9),
        14: PoseLandmark(center_x + 0.13, 0.46, visibility=0.9),
        15: PoseLandmark(center_x - 0.16, 0.60, visibility=0.9),
        16: PoseLandmark(center_x + 0.16, 0.60, visibility=0.9),
        23: PoseLandmark(center_x - 0.07, 0.62, visibility=0.95),
        24: PoseLandmark(center_x + 0.07, 0.62, visibility=0.95),
        25: PoseLandmark(center_x - 0.08, 0.80, visibility=0.9),
        26: PoseLandmark(center_x + 0.08, 0.80, visibility=0.9),
        27: PoseLandmark(center_x - 0.09, 0.96, visibility=0.9),
        28: PoseLandmark(center_x + 0.09, 0.96, visibility=0.9),
    }
    return PoseObservation(points, confidence=0.94, bbox=(center_x - 0.18, 0.25, 0.36, 0.75))


def _bbox_dict(observation: PoseObservation | None) -> dict[str, float]:
    if observation is None:
        return {}
    x, y, width, height = observation.bbox
    return {"x": x, "y": y, "width": width, "height": height}


def _landmarks_list(observation: PoseObservation) -> list[dict[str, float]]:
    points = [{"x": 0.0, "y": 0.0, "z": 0.0, "visibility": 0.0} for _ in range(33)]
    for index, point in observation.landmarks.items():
        if 0 <= index < len(points):
            points[index] = {
                "x": point.x,
                "y": point.y,
                "z": point.z,
                "visibility": point.visibility,
            }
    return points


def _load_voice_patterns() -> dict[str, list[str]]:
    path = Path(__file__).resolve().parent.parent / "config" / "voice_patterns.json"
    fallback = {
        "chant": ["だるまさんがころんだ！"],
        "moving": ["{player}、アウト！"],
    }
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        patterns = {key: list(value) for key, value in data.items() if isinstance(value, list) and value}
        for key, value in fallback.items():
            patterns.setdefault(key, value)
        return patterns
    except (OSError, json.JSONDecodeError):
        return fallback
