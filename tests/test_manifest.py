from pathlib import Path
import tomllib


def test_portal_manifest_has_required_devices_and_parameters() -> None:
    manifest = tomllib.loads((Path(__file__).parents[1] / "palmimo.toml").read_text(encoding="utf-8"))
    assert manifest["schema"] == 1
    assert manifest["name"] == "palmimo-daruma"
    assert set(manifest["devices"]) == {"motor_display", "camera", "audio"}
    assert set(manifest["params"]["play_mode"]["choices"]) == {"simple_solo", "solo", "multiplayer", "survival", "time_attack", "practice"}
    assert manifest["params"]["goal_mode"]["choices"] == ["manual", "image_line", "external_camera"]
    assert "main.py" in manifest["command"]
