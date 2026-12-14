"""The warning sign before a shower, as the rover's camera reads it."""

from __future__ import annotations

from config.config import MeteorConfig
from src.environment.terrain import TerrainPatch
from src.model.types import hex_to_rgb, rgb_distance
from src.navigation.observation import build_observation
from tests.test_meteor_events import meteor_model

MANUAL = MeteorConfig(enabled=True, trigger="manual", warning_steps=3, duration_steps=2)


def test_rover_sees_the_sky_change_only_during_the_warning():
    model = meteor_model(MANUAL)
    rover = model.rovers()[0]
    for _ in range(4):
        model.step()
        assert rover.sky_reading is not None
        assert not rover.sky_changed
    model.environment.trigger_shower()
    seen = []
    for _ in range(7):
        model.step()
        seen.append((model.environment.phase, rover.sky_changed, rover.sees_shower))
    assert [s[1] for s in seen if s[0] == "warning"] == [True, True, True]
    assert not any(s[1] for s in seen if s[0] != "warning")
    assert [s[2] for s in seen if s[0] == "shower"] == [True, True]
    # The sky readings of the last steps are kept with the short-term memory;
    # only a changed sky is kept as a circumstance.
    # The last five steps: warning, shower, shower, cooldown, cooldown.
    assert len(rover.sky_memory) == len(rover.short_term_memory) == 5
    memory = list(rover.sky_memory)
    assert memory[0] is not None
    assert memory[1:] == [None, None, None, None]


def test_noisy_sign_readings_are_recognised_and_never_confused():
    model = meteor_model(MANUAL)
    rover = model.rovers()[0]
    tolerance = model.config.fear_rgb_tolerance
    sign = MANUAL.sky_signature
    others = [hex_to_rgb(cls.color) for cls in TerrainPatch.__subclasses__()]
    others.append(MANUAL.calm_sky_signature)
    for _ in range(300):
        reading = rover._sensor_signature(sign, model.config.rgb_noise_sigma)
        assert rgb_distance(reading, sign) <= tolerance
        assert all(rgb_distance(reading, other) > tolerance for other in others)


def test_observation_carries_the_sky():
    model = meteor_model(MANUAL)
    rover = model.rovers()[0]
    model.environment.trigger_shower()
    model.step()
    observation = build_observation(rover)
    assert observation.sky_changed is True
    assert observation.sky_reading == rover.sky_reading
    assert observation.cue_fear == 0.0


def test_no_sky_without_meteors():
    model = meteor_model(MeteorConfig(enabled=False))
    rover = model.rovers()[0]
    model.step()
    assert rover.read_sky() is None
    assert rover.sky_reading is None
    assert not rover.sky_changed
