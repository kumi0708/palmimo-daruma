"""Palmimo SDK AdapterとSimulator用Mock Adapter。"""

from __future__ import annotations

import logging
import time
from dataclasses import replace
from typing import Any, Protocol

from .model import RobotSnapshot, Settings

LOGGER = logging.getLogger(__name__)


class RobotInterface(Protocol):
    """ゲームロジックが必要とする最小のロボット操作面。SDKそのものではない。"""

    def initialize(self) -> None: ...
    def turn_back(self) -> None: ...
    def turn_front(self) -> None: ...
    def look(self, pitch: float = 0.0, yaw: float = 0.0) -> None: ...
    def set_expression(self, expression: str) -> None: ...
    def speak(self, text: str) -> None: ...
    def play_motion(self, motion: str, seconds: float = 0.5) -> None: ...
    def stop(self) -> None: ...
    def shutdown(self) -> None: ...
    def snapshot(self) -> RobotSnapshot: ...


class MockRobotAdapter:
    """ブラウザのSimulator Modeで使うロボット状態モデル。"""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._state = RobotSnapshot(mode="simulator")

    def initialize(self) -> None:
        self._state = replace(self._state, connected=True, motion="idle")
        LOGGER.info("[SIM] Palmimo initialized")

    def turn_back(self) -> None:
        self._state = replace(self._state, body_direction="back", motion="rotate_left")
        self._wait_motion(0.2)

    def turn_front(self) -> None:
        self._state = replace(self._state, body_direction="front", motion="rotate_right")
        self._wait_motion(0.2)

    def look(self, pitch: float = 0.0, yaw: float = 0.0) -> None:
        self._state = replace(self._state, neck_pitch=pitch, neck_yaw=yaw)

    def set_expression(self, expression: str) -> None:
        self._state = replace(self._state, expression=expression.lower())

    def speak(self, text: str) -> None:
        if self._settings.volume <= 0:
            return
        self._state = replace(self._state, speaking=True)
        LOGGER.info("[SIM][VOICE %d%%] %s", self._settings.volume, text)
        self._state = replace(self._state, speaking=False)

    def play_motion(self, motion: str, seconds: float = 0.5) -> None:
        self._state = replace(self._state, motion=motion)
        self._wait_motion(seconds)

    def stop(self) -> None:
        self._state = replace(self._state, motion="idle")

    def shutdown(self) -> None:
        self.stop()
        self._state = replace(self._state, connected=False)

    def snapshot(self) -> RobotSnapshot:
        return replace(self._state)

    @staticmethod
    def _wait_motion(seconds: float) -> None:
        time.sleep(min(seconds, 0.5))


class PalmimoRobotAdapter:
    """公式 ``Palmimo`` Facadeだけを使うHardware Mode Adapter。

    SDKには任意角度の胴体旋回APIがないため、旋回は公式の
    ``rotate_left``/``rotate_right``を設定時間だけ``run``する。正確な180度を
    前提にせず、実機キャリブレーションで秒数を調整できるようにしている。
    """

    def __init__(self, settings: Settings) -> None:
        from palmimo_sdk import (
            DynamixelDriver,
            FaceDisplay,
            HeadCamera,
            Palmimo,
            Speaker,
            SpeakerConfig,
        )

        self._settings = settings
        self.camera = HeadCamera()
        self._robot = Palmimo(
            driver=DynamixelDriver(),
            display=FaceDisplay(),
            speaker=Speaker(SpeakerConfig(lang="ja")),
            camera=self.camera,
            fps=60,
        )
        self._state = RobotSnapshot(mode="hardware")

    def initialize(self) -> None:
        self._robot.connect()
        self._state = replace(self._state, connected=True)

    def turn_back(self) -> None:
        self._robot.rotate_left()
        self._robot.run(seconds=1.0)
        self._state = replace(self._state, body_direction="back", motion="rotate_left")

    def turn_front(self) -> None:
        self._robot.rotate_right()
        self._robot.run(seconds=1.0)
        self._state = replace(self._state, body_direction="front", motion="rotate_right")

    def look(self, pitch: float = 0.0, yaw: float = 0.0) -> None:
        self._robot.look(pitch=pitch, yaw=yaw)
        self._state = replace(self._state, neck_pitch=pitch, neck_yaw=yaw)

    def set_expression(self, expression: str) -> None:
        self._robot.set_expression(expression)
        self._state = replace(self._state, expression=expression.lower())

    def speak(self, text: str) -> None:
        if self._settings.volume <= 0:
            return
        self._robot.say(text, lang="ja")

    def play_motion(self, motion: str, seconds: float = 0.5) -> None:
        self._robot.set_motion(motion)
        self._robot.run(seconds=seconds)
        self._state = replace(self._state, motion=motion)

    def stop(self) -> None:
        self._robot.stop()
        self._robot.run(seconds=0.5)
        self._state = replace(self._state, motion="idle")

    def shutdown(self) -> None:
        self._robot.disconnect()
        self._state = replace(self._state, connected=False, motion="idle")

    def snapshot(self) -> RobotSnapshot:
        return replace(self._state)
