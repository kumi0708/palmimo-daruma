"""Pose Landmarker入力と姿勢差分による動作判定。"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .model import (
    LEFT_HIP,
    LEFT_SHOULDER,
    MOTION_JOINTS,
    PoseLandmark,
    PoseObservation,
    RIGHT_HIP,
    RIGHT_SHOULDER,
)


@dataclass(frozen=True)
class MotionScore:
    body_motion: float = 0.0
    joint_motion: float = 0.0
    total: float = 0.0
    valid: bool = False


class MotionDetector:
    """基準姿勢を固定し、身体移動と関節移動を分離してスコア化する。"""

    def __init__(self, body_weight: float = 0.6, joint_weight: float = 0.4) -> None:
        self.body_weight = body_weight
        self.joint_weight = joint_weight
        self._references: dict[str, PoseObservation] = {}

    def calibrate(self, player_id: str, observations: list[PoseObservation]) -> bool:
        valid = [item for item in observations if item.confidence > 0.5]
        if not valid:
            return False
        # 複数フレームの中央値で、一時的な検出ノイズを基準姿勢に残しにくくする。
        joint_ids = set.intersection(*(set(item.landmarks) for item in valid))
        averaged: dict[int, PoseLandmark] = {}
        for joint_id in joint_ids:
            points = [item.landmarks[joint_id] for item in valid]
            averaged[joint_id] = PoseLandmark(
                x=_median(point.x for point in points),
                y=_median(point.y for point in points),
                z=_median(point.z for point in points),
                visibility=_median(point.visibility for point in points),
            )
        self._references[player_id] = PoseObservation(
            landmarks=averaged,
            confidence=_median(item.confidence for item in valid),
            bbox=valid[-1].bbox,
        )
        return True

    def score(self, player_id: str, current: PoseObservation) -> MotionScore:
        reference = self._references.get(player_id)
        if reference is None:
            return MotionScore()
        common = set(reference.landmarks) & set(current.landmarks)
        if not common:
            return MotionScore()

        ref_center = _body_center(reference.landmarks)
        current_center = _body_center(current.landmarks)
        torso = max(_torso_length(reference.landmarks), 1e-4)
        body_motion = _distance(ref_center, current_center) / torso

        joint_deltas: list[tuple[float, float]] = []
        for joint_id in MOTION_JOINTS:
            if joint_id not in common:
                continue
            ref_relative = _subtract(reference.landmarks[joint_id], ref_center)
            current_relative = _subtract(current.landmarks[joint_id], current_center)
            visibility = min(reference.landmarks[joint_id].visibility, current.landmarks[joint_id].visibility)
            if visibility >= 0.5:
                joint_deltas.append((_distance(ref_relative, current_relative) / torso, visibility))
        if not joint_deltas:
            return MotionScore(body_motion=body_motion, total=body_motion * self.body_weight, valid=False)

        # 手足だけの局所的な動きを見落とさないため、加重平均と上位半分の平均を合わせる。
        weighted = sum(delta * visibility for delta, visibility in joint_deltas) / sum(
            visibility for _, visibility in joint_deltas
        )
        ranked = sorted((delta for delta, _ in joint_deltas), reverse=True)
        upper_mean = sum(ranked[: max(1, len(ranked) // 2)]) / max(1, len(ranked) // 2)
        joint_motion = max(weighted, upper_mean)
        total = self.body_weight * body_motion + self.joint_weight * joint_motion
        return MotionScore(body_motion, joint_motion, total, True)


class MediaPipePoseDetector:
    """MediaPipe Pose LandmarkerのVIDEOモードAdapter。

    モデルファイルはリポジトリに同梱せず、``--pose-model``で指定する。これにより
    PortalのSimulator Modeはモデルなしでも起動でき、Hardware Modeでは公式モデルを
    配置した環境だけで骨格推定を有効化できる。
    """

    def __init__(self, model_path: str, num_poses: int = 4) -> None:
        path = Path(model_path)
        if not path.is_file():
            raise FileNotFoundError(f"Pose Landmarkerモデルがありません: {path}")
        try:
            import cv2
            import mediapipe as mp
        except ImportError as exc:
            raise RuntimeError("Hardware Modeの骨格認識にはmediapipeとopencv-pythonが必要です") from exc

        self._cv2 = cv2
        self._mp = mp
        base_options = mp.tasks.BaseOptions(model_asset_path=str(path))
        options = mp.tasks.vision.PoseLandmarkerOptions(
            base_options=base_options,
            running_mode=mp.tasks.vision.RunningMode.VIDEO,
            num_poses=num_poses,
            min_pose_detection_confidence=0.5,
            min_pose_presence_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        self._landmarker = mp.tasks.vision.PoseLandmarker.create_from_options(options)
        self._timestamp_ms = 0
        self.last_inference_ms = 0.0

    def detect(self, bgr_frame: Any, timestamp_ms: int | None = None) -> list[PoseObservation]:
        rgb_frame = self._cv2.cvtColor(bgr_frame, self._cv2.COLOR_BGR2RGB)
        image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb_frame)
        self._timestamp_ms = max(self._timestamp_ms + 1, timestamp_ms or 0)
        started = time.perf_counter()
        result = self._landmarker.detect_for_video(image, self._timestamp_ms)
        self.last_inference_ms = (time.perf_counter() - started) * 1000.0
        observations: list[PoseObservation] = []
        for landmarks in result.pose_landmarks:
            points = {
                index: PoseLandmark(point.x, point.y, point.z, point.visibility or 0.0)
                for index, point in enumerate(landmarks)
            }
            visible = [point for point in points.values() if point.visibility >= 0.5]
            if not visible:
                continue
            xs = [point.x for point in visible]
            ys = [point.y for point in visible]
            observations.append(
                PoseObservation(
                    landmarks=points,
                    confidence=sum(point.visibility for point in visible) / len(visible),
                    bbox=(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)),
                )
            )
        return observations

    def close(self) -> None:
        self._landmarker.close()


def _median(values: Any) -> float:
    ordered = sorted(float(value) for value in values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2.0


def _body_center(landmarks: dict[int, PoseLandmark]) -> tuple[float, float, float]:
    points = [landmarks[index] for index in (LEFT_SHOULDER, RIGHT_SHOULDER, LEFT_HIP, RIGHT_HIP) if index in landmarks]
    if not points:
        return (0.0, 0.0, 0.0)
    return (
        sum(point.x for point in points) / len(points),
        sum(point.y for point in points) / len(points),
        sum(point.z for point in points) / len(points),
    )


def _torso_length(landmarks: dict[int, PoseLandmark]) -> float:
    shoulders = [landmarks[index] for index in (LEFT_SHOULDER, RIGHT_SHOULDER) if index in landmarks]
    hips = [landmarks[index] for index in (LEFT_HIP, RIGHT_HIP) if index in landmarks]
    if len(shoulders) != 2 or len(hips) != 2:
        return 1.0
    shoulder_center = (
        (shoulders[0].x + shoulders[1].x) / 2,
        (shoulders[0].y + shoulders[1].y) / 2,
        (shoulders[0].z + shoulders[1].z) / 2,
    )
    hip_center = (
        (hips[0].x + hips[1].x) / 2,
        (hips[0].y + hips[1].y) / 2,
        (hips[0].z + hips[1].z) / 2,
    )
    return max(_distance(shoulder_center, hip_center), 1e-4)


def _subtract(point: PoseLandmark, center: tuple[float, float, float]) -> tuple[float, float, float]:
    return (point.x - center[0], point.y - center[1], point.z - center[2])


def _distance(first: tuple[float, float, float], second: tuple[float, float, float]) -> float:
    return math.sqrt(sum((left - right) ** 2 for left, right in zip(first, second)))
