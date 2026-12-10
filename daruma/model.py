"""ゲーム状態と人物姿勢データの型定義。

このモジュールはPalmimo SDKやWebフレームワークに依存しない。ゲームロジックを
カメラ・ロボット・ブラウザから分離し、Simulator ModeとHardware Modeで共有する。
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class GameState(str, Enum):
    IDLE = "IDLE"
    PLAYER_REGISTRATION = "PLAYER_REGISTRATION"
    READY = "READY"
    TURN_BACK = "TURN_BACK"
    CHANTING = "CHANTING"
    TURN_FRONT = "TURN_FRONT"
    CALIBRATION = "CALIBRATION"
    JUDGING = "JUDGING"
    ROUND_RESULT = "ROUND_RESULT"
    GAME_CLEAR = "GAME_CLEAR"
    GAME_OVER = "GAME_OVER"
    TIME_UP = "TIME_UP"
    PAUSED = "PAUSED"
    ERROR = "ERROR"
    EMERGENCY_STOP = "EMERGENCY_STOP"


class PlayerStatus(str, Enum):
    WAITING = "WAITING"
    SAFE = "SAFE"
    MOVING = "MOVING"
    OUT = "OUT"
    GOAL = "GOAL"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class DifficultyConfig:
    motion_threshold: float
    grace_ms: int
    monitoring_seconds: float
    motion_duration_ms: int
    feint_probability: float


DIFFICULTIES: dict[str, DifficultyConfig] = {
    "easy": DifficultyConfig(0.05, 1000, 2.0, 300, 0.00),
    "normal": DifficultyConfig(0.03, 600, 3.0, 200, 0.15),
    "hard": DifficultyConfig(0.015, 300, 5.0, 150, 0.35),
    "oni": DifficultyConfig(0.008, 200, 7.0, 100, 0.60),
}


@dataclass(frozen=True)
class Settings:
    mode: str = "simulator"
    play_mode: str = "solo"
    difficulty: str = "normal"
    player_count: int = 1
    game_time: int = 60
    motion_threshold: float = 0.03
    volume: int = 70
    port: int = 8000
    pose_model: str = "models/pose_landmarker_lite.task"
    camera_input: str = "synthetic"
    camera_device: int = 0
    goal_mode: str = "manual"
    goal_line_x: float = 0.85
    seed: int = 2026
    body_weight: float = 0.6
    joint_weight: float = 0.4

    @property
    def difficulty_config(self) -> DifficultyConfig:
        base = DIFFICULTIES[self.difficulty]
        return DifficultyConfig(
            motion_threshold=self.motion_threshold,
            grace_ms=base.grace_ms,
            monitoring_seconds=base.monitoring_seconds,
            motion_duration_ms=base.motion_duration_ms,
            feint_probability=base.feint_probability,
        )


@dataclass(frozen=True)
class PoseLandmark:
    x: float
    y: float
    z: float = 0.0
    visibility: float = 1.0


@dataclass(frozen=True)
class PoseObservation:
    landmarks: dict[int, PoseLandmark]
    confidence: float
    bbox: tuple[float, float, float, float]


@dataclass
class PlayerSnapshot:
    id: str
    status: PlayerStatus = PlayerStatus.WAITING
    confidence: float = 0.0
    bounding_box: dict[str, float] = field(default_factory=dict)
    motion_score: float = 0.0
    body_motion_score: float = 0.0
    joint_motion_score: float = 0.0
    visible: bool = False
    last_seen_at: float = 0.0
    goal_reached: bool = False
    landmarks: list[dict[str, float]] = field(default_factory=list)


@dataclass
class CameraSnapshot:
    source: str = "synthetic"
    available: bool = False
    fps: float = 0.0
    inference_ms: float = 0.0
    pose_count: int = 0
    frame_width: int = 0
    frame_height: int = 0
    last_frame_at: float = 0.0


@dataclass
class OutCaptureSnapshot:
    player_id: str | None = None
    available: bool = False
    captured_at: float = 0.0
    source: str = "none"


@dataclass
class RobotSnapshot:
    mode: str = "simulator"
    connected: bool = False
    expression: str = "idle"
    body_direction: str = "front"
    neck_pitch: float = 0.0
    neck_yaw: float = 0.0
    motion: str = "idle"
    speaking: bool = False


@dataclass
class GameSnapshot:
    state: GameState = GameState.IDLE
    mode: str = "simulator"
    message: str = "待機中"
    round_number: int = 0
    elapsed_seconds: float = 0.0
    remaining_seconds: float = 0.0
    active_player: str | None = None
    players: list[PlayerSnapshot] = field(default_factory=list)
    robot: RobotSnapshot = field(default_factory=RobotSnapshot)
    camera: CameraSnapshot = field(default_factory=CameraSnapshot)
    out_capture: OutCaptureSnapshot = field(default_factory=OutCaptureSnapshot)
    history: list[dict[str, Any]] = field(default_factory=list)
    updated_at: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return _jsonable(asdict(self))


def _jsonable(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {key: _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value


# MediaPipe Pose Landmarker の33点のうち、動作判定で使う関節。
LEFT_SHOULDER = 11
RIGHT_SHOULDER = 12
LEFT_ELBOW = 13
RIGHT_ELBOW = 14
LEFT_WRIST = 15
RIGHT_WRIST = 16
LEFT_HIP = 23
RIGHT_HIP = 24
LEFT_KNEE = 25
RIGHT_KNEE = 26
LEFT_ANKLE = 27
RIGHT_ANKLE = 28
MOTION_JOINTS = (
    LEFT_SHOULDER,
    RIGHT_SHOULDER,
    LEFT_ELBOW,
    RIGHT_ELBOW,
    LEFT_WRIST,
    RIGHT_WRIST,
    LEFT_HIP,
    RIGHT_HIP,
    LEFT_KNEE,
    RIGHT_KNEE,
    LEFT_ANKLE,
    RIGHT_ANKLE,
)
