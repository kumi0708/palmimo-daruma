from daruma.game import _synthetic_pose
from daruma.tracking import PlayerTracker


def test_tracker_keeps_ids_when_people_move() -> None:
    tracker = PlayerTracker(max_players=4)
    first = tracker.update([_synthetic_pose(0.25), _synthetic_pose(0.75)], 0.0)
    second = tracker.update([_synthetic_pose(0.27), _synthetic_pose(0.73)], 0.1)
    assert [item.player_id for item in first if item.visible] == ["PLAYER_01", "PLAYER_02"]
    assert [item.player_id for item in second if item.visible] == ["PLAYER_01", "PLAYER_02"]


def test_tracker_does_not_use_observation_order_as_identity() -> None:
    tracker = PlayerTracker(max_players=4)
    first = tracker.update([_synthetic_pose(0.25), _synthetic_pose(0.75)], 0.0)
    second = tracker.update([_synthetic_pose(0.75), _synthetic_pose(0.25)], 0.1)
    assert first[0].player_id == "PLAYER_01"
    assert second[0].player_id == "PLAYER_01"
    assert second[0].observation is not None
    assert second[0].observation.bbox[0] < 0.5
    assert second[1].player_id == "PLAYER_02"
    assert second[1].observation is not None
    assert second[1].observation.bbox[0] > 0.5
