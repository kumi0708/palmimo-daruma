from daruma.model import PoseLandmark, PoseObservation
from daruma.motion import MotionDetector


def pose(offset_x: float = 0.0, wrist_y: float = 0.60) -> PoseObservation:
    points = {
        11: PoseLandmark(0.42 + offset_x, 0.32), 12: PoseLandmark(0.58 + offset_x, 0.32),
        13: PoseLandmark(0.37 + offset_x, 0.46), 14: PoseLandmark(0.63 + offset_x, 0.46),
        15: PoseLandmark(0.34 + offset_x, wrist_y), 16: PoseLandmark(0.66 + offset_x, wrist_y),
        23: PoseLandmark(0.43 + offset_x, 0.62), 24: PoseLandmark(0.57 + offset_x, 0.62),
        25: PoseLandmark(0.42 + offset_x, 0.80), 26: PoseLandmark(0.58 + offset_x, 0.80),
        27: PoseLandmark(0.41 + offset_x, 0.96), 28: PoseLandmark(0.59 + offset_x, 0.96),
    }
    return PoseObservation(points, 0.95, (0.2 + offset_x, 0.2, 0.6, 0.8))


def test_motion_uses_reference_pose_and_normalizes_body_motion() -> None:
    detector = MotionDetector()
    assert detector.calibrate("PLAYER_01", [pose(), pose(0.002)])
    score = detector.score("PLAYER_01", pose(offset_x=0.10))
    assert score.valid
    assert score.body_motion > 0.1
    assert score.total > 0.05


def test_low_visibility_is_not_a_valid_motion_score() -> None:
    detector = MotionDetector()
    reference = pose()
    assert detector.calibrate("PLAYER_01", [reference])
    hidden = PoseObservation({key: PoseLandmark(value.x, value.y, visibility=0.1) for key, value in reference.landmarks.items()}, 0.2, reference.bbox)
    assert not detector.score("PLAYER_01", hidden).valid
