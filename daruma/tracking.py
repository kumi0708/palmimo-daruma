"""顔認証を使わない、セッション内の簡易プレイヤートラッカー。"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .model import PoseObservation


@dataclass(frozen=True)
class TrackedObservation:
    player_id: str
    observation: PoseObservation | None
    visible: bool
    last_seen_at: float


class PlayerTracker:
    """バウンディングボックス中心・サイズだけでIDを近傍マッチングする。"""

    def __init__(self, max_players: int = 4, max_missing_seconds: float = 2.0) -> None:
        self.max_players = max_players
        self.max_missing_seconds = max_missing_seconds
        self._tracks: dict[str, tuple[PoseObservation, float]] = {}
        self._next_id = 1

    def update(self, observations: list[PoseObservation], now: float) -> list[TrackedObservation]:
        unmatched = set(range(len(observations)))
        result: dict[str, TrackedObservation] = {}

        ranked: list[tuple[float, str, int]] = []
        for player_id, (previous, _) in self._tracks.items():
            for index, current in enumerate(observations):
                ranked.append((_distance(_center(previous), _center(current)), player_id, index))
        for distance, player_id, index in sorted(ranked):
            if index not in unmatched or player_id in result:
                continue
            previous, _ = self._tracks[player_id]
            current = observations[index]
            limit = max(0.10, 0.9 * max(previous.bbox[2], current.bbox[2]))
            if distance > limit:
                continue
            self._tracks[player_id] = (current, now)
            result[player_id] = TrackedObservation(player_id, current, True, now)
            unmatched.remove(index)

        while unmatched and len(self._tracks) < self.max_players:
            index = unmatched.pop()
            player_id = f"PLAYER_{self._next_id:02d}"
            self._next_id += 1
            current = observations[index]
            self._tracks[player_id] = (current, now)
            result[player_id] = TrackedObservation(player_id, current, True, now)

        for player_id, (previous, last_seen) in list(self._tracks.items()):
            if player_id in result:
                continue
            if now - last_seen <= self.max_missing_seconds:
                result[player_id] = TrackedObservation(player_id, None, False, last_seen)
            else:
                del self._tracks[player_id]

        return [result[player_id] for player_id in sorted(result)]


def _center(observation: PoseObservation) -> tuple[float, float]:
    x, y, width, height = observation.bbox
    return (x + width / 2, y + height / 2)


def _distance(first: tuple[float, float], second: tuple[float, float]) -> float:
    return math.hypot(first[0] - second[0], first[1] - second[1])
