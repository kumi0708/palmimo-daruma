import cv2
import numpy as np

from daruma.game import GameManager
from daruma.model import CameraSnapshot, PoseLandmark, PoseObservation, Settings


class FakeCameraSource:
    def __init__(self, jpeg: bytes) -> None:
        self.jpeg = jpeg

    def read(self) -> list[PoseObservation]:
        return []

    def close(self) -> None:
        return None

    def telemetry(self) -> CameraSnapshot:
        return CameraSnapshot(source="test-camera", available=True)

    def latest_jpeg(self) -> bytes:
        return self.jpeg


def test_out_capture_crops_face_and_stores_it_in_memory() -> None:
    frame = np.zeros((240, 320, 3), dtype=np.uint8)
    frame[:, :, 1] = 180
    ok, encoded = cv2.imencode(".jpg", frame)
    assert ok

    manager = GameManager(Settings(mode="simulator", camera_input="synthetic"))
    manager.pose_source = FakeCameraSource(encoded.tobytes())
    observation = PoseObservation(
        landmarks={
            0: PoseLandmark(0.48, 0.25, visibility=0.95),
            2: PoseLandmark(0.45, 0.27, visibility=0.95),
            5: PoseLandmark(0.51, 0.27, visibility=0.95),
            7: PoseLandmark(0.44, 0.30, visibility=0.95),
            8: PoseLandmark(0.52, 0.30, visibility=0.95),
        },
        confidence=0.95,
        bbox=(0.35, 0.20, 0.30, 0.70),
    )

    try:
        manager._capture_out_player("PLAYER_01", observation)
        captured = manager.out_capture_jpeg()
        snapshot = manager.snapshot()

        assert captured is not None
        decoded = cv2.imdecode(np.frombuffer(captured, dtype=np.uint8), cv2.IMREAD_COLOR)
        assert decoded is not None
        assert decoded.shape[0] < frame.shape[0]
        assert decoded.shape[1] < frame.shape[1]
        assert snapshot["out_capture"] == {
            "player_id": "PLAYER_01",
            "available": True,
            "captured_at": snapshot["out_capture"]["captured_at"],
            "source": "test-camera",
        }
    finally:
        manager.shutdown()
