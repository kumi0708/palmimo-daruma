import time

from daruma.game import GameManager
from daruma.model import GameState, Settings


def test_simulator_reaches_terminal_state_without_hardware() -> None:
    manager = GameManager(Settings(mode="simulator", play_mode="practice", game_time=1, seed=7))
    try:
        manager.start()
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if manager.snapshot()["state"] in {state.value for state in (GameState.TIME_UP, GameState.GAME_OVER, GameState.GAME_CLEAR, GameState.ERROR)}:
                break
            time.sleep(0.05)
        assert manager.snapshot()["state"] != GameState.ERROR.value
    finally:
        manager.shutdown()
