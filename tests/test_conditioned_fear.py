"""Conditioned fear of the sky sign: learning rules and trials."""

from __future__ import annotations

import math

import pytest

from config.config import ConditionedFearConfig, MeteorConfig, SimulationConfig
from src.environment.terrain import TerrainPatch
from src.model.types import hex_to_rgb
from tests.test_meteor_events import meteor_model

SIGN = MeteorConfig().sky_signature


def cue_model(
    *,
    alpha=0.35,
    beta=0.2,
    mode="emotional",
    meteor=None,
    fear_decay=0.0,
    stress_gain=40.0,
    cue_decay=0.0,
    **kwargs,
):
    meteor = meteor or MeteorConfig(enabled=True, trigger="manual")
    return meteor_model(
        meteor,
        navigation_mode=mode,
        fear_decay=fear_decay,
        conditioned_fear=ConditionedFearConfig(
            enabled=True,
            learning_rate=alpha,
            extinction_rate=beta,
            stress_gain=stress_gain,
            decay=cue_decay,
        ),
        **kwargs,
    )


# ----------------------------------------------------------------------
# Learning rules
# ----------------------------------------------------------------------
@pytest.mark.parametrize("alpha", [0.2, 0.35, 0.5])
def test_acquisition_follows_rescorla_wagner(alpha):
    model = cue_model(alpha=alpha)
    rover = model.rovers()[0]
    previous = 0.0
    for n in range(1, 8):
        before, after = rover.learn_cue(SIGN, paired=True)
        assert before == pytest.approx(previous, abs=1e-12)
        assert after == pytest.approx(1 - (1 - alpha) ** n, abs=1e-9)
        assert previous < after <= 1.0
        previous = after
    assert rover.cue_association(SIGN) == pytest.approx(previous, abs=1e-9)
    assert rover.paired_trials == 7


def _trials_to(model_alpha, threshold=0.5):
    model = cue_model(alpha=model_alpha)
    rover = model.rovers()[0]
    n = 0
    while rover.cue_association(SIGN) < threshold:
        rover.learn_cue(SIGN, paired=True)
        n += 1
    return n


def test_faster_learning_rate_crosses_the_threshold_sooner():
    assert _trials_to(0.5) < _trials_to(0.35) < _trials_to(0.2)


@pytest.mark.parametrize("beta", [0.1, 0.2, 0.4])
def test_extinction_is_geometric(beta):
    model = cue_model(alpha=0.5, beta=beta)
    rover = model.rovers()[0]
    for _ in range(3):
        rover.learn_cue(SIGN, paired=True)
    v0 = rover.cue_association(SIGN)
    for k in range(1, 6):
        _, after = rover.learn_cue(SIGN, paired=False)
        assert after == pytest.approx(v0 * (1 - beta) ** k, abs=1e-9)
    assert rover.unpaired_trials == 5


def _extinction_trials(beta, threshold=0.5):
    model = cue_model(alpha=0.5, beta=beta)
    rover = model.rovers()[0]
    for _ in range(3):
        rover.learn_cue(SIGN, paired=True)
    n = 0
    while rover.cue_association(SIGN) >= threshold:
        rover.learn_cue(SIGN, paired=False)
        n += 1
        assert n < 100
    return n


def test_extinction_rate_zero_keeps_and_larger_rate_extinguishes_faster():
    model = cue_model(alpha=0.5, beta=0.0)
    rover = model.rovers()[0]
    rover.learn_cue(SIGN, paired=True)
    for _ in range(10):
        rover.learn_cue(SIGN, paired=False)
    assert rover.cue_association(SIGN) == pytest.approx(0.5)
    assert _extinction_trials(0.4) < _extinction_trials(0.2) < _extinction_trials(0.1)


def test_no_response_before_conditioning_or_without_the_sign():
    model = cue_model()
    rover = model.rovers()[0]
    model.environment.trigger_shower()
    model.step()  # the sign is visible now
    assert rover.sky_changed
    assert rover.cue_fear() == 0.0  # V = 0: the sign is neutral
    rover.learn_cue(rover.sky_reading, paired=True, one_act=1.0)
    assert rover.cue_fear() == pytest.approx(1.0)
    rover.sky_changed = False
    assert rover.cue_fear() == 0.0  # no sign, no fear, whatever V is


def test_noisy_sign_readings_match_the_association_only():
    model = cue_model()
    rover = model.rovers()[0]
    rover.learn_cue(SIGN, paired=True, one_act=1.0)
    sigma = model.config.rgb_noise_sigma
    for _ in range(200):
        assert rover.cue_association(rover._sensor_signature(SIGN, sigma)) == 1.0
    assert rover.cue_association(MeteorConfig().calm_sky_signature) == 0.0
    for cls in TerrainPatch.__subclasses__():
        assert rover.cue_association(hex_to_rgb(cls.color)) == 0.0


def test_cue_memory_is_not_a_terrain_fear():
    model = cue_model()
    rover = model.rovers()[0]
    rover.learn_cue(SIGN, paired=True, one_act=1.0)
    assert rover.anxiety_memory == {}
    assert rover.fear_map() == {}
    assert rover.fear_intensity(SIGN) == 0.0


def test_time_decay_applies_like_terrain_fear():
    # None: the association fades like the terrain fears (fear_decay).
    model = cue_model(fear_decay=0.01, cue_decay=None)
    rover = model.rovers()[0]
    rover.learn_cue(SIGN, paired=True, one_act=1.0)
    model.step_count += 100
    assert rover.cue_association(SIGN) == pytest.approx(0.3679, abs=1e-3)


def test_the_association_has_its_own_slower_decay():
    assert ConditionedFearConfig().decay < SimulationConfig().fear_decay
    model = cue_model(fear_decay=0.01, cue_decay=0.001)
    rover = model.rovers()[0]
    rover.learn_cue(SIGN, paired=True, one_act=1.0)
    model.step_count += 100
    assert rover.cue_association(SIGN) == pytest.approx(math.exp(-0.1), abs=1e-9)
    # Terrain fears keep fear_decay, slowed down for strong fears
    # (fear_persistence); the association fades plainly exponentially.
    rover.learn_fear(rover.current_signature(), intensity=1.0, source="self")
    model.step_count += 100
    fade, persistence = math.exp(-1.0), model.config.fear_persistence
    expected = fade / (1.0 - persistence + persistence * fade)
    assert rover.fear_intensity(rover.current_signature()) == pytest.approx(expected, abs=1e-6)
    assert expected > math.exp(-1.0)


@pytest.mark.parametrize(
    "changes",
    [
        {"learning_rate": 1.5},
        {"extinction_rate": -0.1},
        {"response_threshold": 2.0},
        {"slowdown_threshold": 0.8, "response_threshold": 0.5},
        {"stress_gain": -1.0},
        {"pairing_window_steps": 0},
        {"shelter_search_radius": -1},
        {"decay": -0.001},
    ],
)
def test_conditioned_fear_config_validation(changes):
    with pytest.raises(ValueError):
        ConditionedFearConfig(**changes).validate()


def test_conditioned_fear_config_round_trip():
    config = SimulationConfig(
        meteor=MeteorConfig(enabled=True),
        conditioned_fear=ConditionedFearConfig(
            enabled=True, learning_rate=0.4, extinction_rate=0.1, pairing_window_steps=5
        ),
    )
    assert SimulationConfig.from_dict(config.to_dict()) == config


# ----------------------------------------------------------------------
# Trials in the running simulation
# ----------------------------------------------------------------------
def scheduled(showers=(), false_alarms=(), **changes):
    base = {
        "enabled": True,
        "trigger": "scheduled",
        "schedule": tuple(showers),
        "false_alarm_schedule": tuple(false_alarms),
        "warning_steps": 3,
        "duration_steps": 3,
        "cooldown_steps": 4,
        "intensity": 0.0,
        "zone_center": (4, 4),
    }
    base.update(changes)
    return MeteorConfig(**base)


def run(model, steps):
    for _ in range(steps):
        model.step()


def test_paired_showers_build_the_association():
    model = cue_model(meteor=scheduled(showers=(5, 20, 35)), rover_at=(4, 4))
    rover = model.rovers()[0]
    run(model, 50)
    paired = [t for t in rover.cue_trials if t["type"] == "paired"]
    assert len(paired) == 3
    assert [t["V_after"] for t in paired] == sorted(t["V_after"] for t in paired)
    assert rover.cue_association() == pytest.approx(1 - 0.65**3, abs=1e-9)
    assert rover.cue_association() >= 0.5
    imprints = [e for e in model.environment.history if e["type"] == "meteor_impact"]
    assert imprints == []  # learned without a single impact (gradual way)


def test_one_hit_imprints_the_sign_in_one_act():
    model = cue_model(meteor=scheduled(showers=(5,)), rover_at=(4, 4))
    rover = model.rovers()[0]
    run(model, 8)  # warning 5-7, shower starts at 8
    assert model.environment.phase == "shower"
    model.environment.force_impact((4, 5))  # next to the rover: it survives
    run(model, 6)
    assert not rover.is_destroyed
    one_act = [t for t in rover.cue_trials if t["type"] == "one_act"]
    assert len(one_act) == 1
    assert one_act[0]["V_after"] >= model.config.homeostat.acute_min_intensity
    # No gradual increment on top of the one-act imprint of the same trial.
    assert [t["type"] for t in rover.cue_trials] == ["one_act"]
    assert rover.cue_association() >= 0.5


def test_false_alarms_extinguish_and_a_new_shower_reacquires():
    model = cue_model(
        meteor=scheduled(showers=(5, 20, 35, 140), false_alarms=(50, 65, 80, 95, 110, 125)),
        rover_at=(4, 4),
    )
    rover = model.rovers()[0]
    run(model, 49)
    acquired = rover.cue_association()
    assert acquired >= 0.5
    run(model, 90)
    unpaired = [t for t in rover.cue_trials if t["type"] == "unpaired"]
    assert len(unpaired) == 6
    assert rover.cue_association() == pytest.approx(acquired * 0.8**6, abs=1e-9)
    assert rover.cue_association() < 0.5
    extinguished = rover.cue_association()
    run(model, 15)
    assert rover.cue_trials[-1]["type"] == "paired"
    assert rover.cue_association() > extinguished


def test_shower_outside_the_rovers_zone_counts_as_unpaired():
    model = cue_model(
        meteor=scheduled(showers=(5,), zone_center=(0, 0), zone_radius=1),
        rover_at=(6, 6),
    )
    rover = model.rovers()[0]
    rover.learn_cue(SIGN, paired=True, one_act=0.6)
    run(model, 15)
    assert rover.cue_trials[-1]["type"] == "unpaired"


def test_controls_do_not_learn():
    for mode in ("online", "fuzzy"):
        model = cue_model(mode=mode, meteor=scheduled(showers=(5, 20, 35)), rover_at=(4, 4))
        rover = model.rovers()[0]
        run(model, 50)
        assert rover.cue_association() == 0.0
        assert rover.cue_trials == []


def test_conditioned_sign_raises_stress_but_never_imprints_terrain():
    # A gain above s_crit: counted as a loss it would raise an alarm.
    model = cue_model(meteor=scheduled(false_alarms=(5,)), rover_at=(4, 4), stress_gain=80.0)
    rover = model.rovers()[0]
    rover.learn_cue(SIGN, paired=True, one_act=1.0)
    run(model, 6)
    assert rover.sky_changed
    assert rover.last_instant_stress >= model.config.conditioned_fear.stress_gain - 1e-9
    assert rover.last_instant_stress >= model.config.homeostat.s_crit
    run(model, 10)
    types = [e["type"] for e in model.events_snapshot()]
    assert "fear_imprint" not in types
    assert rover.anxiety_memory == {}


def test_swarm_shares_the_association_by_radio():
    meteor = scheduled(showers=(5,), zone_center=(1, 1), zone_radius=0)

    def two_rovers(share):
        model = cue_model(
            mode="swarm_emotional",
            meteor=meteor,
            num_rovers=2,
            swarm_share_fear=share,
            width=8,
            height=8,
        )
        a, b = model.rovers()
        model.grid.move_agent(a, (1, 1))
        model.grid.move_agent(b, (5, 5))
        return model, a, b

    model, a, b = two_rovers(True)
    run(model, 15)
    assert next(t["type"] for t in a.cue_trials) == "paired"
    radio = [t for t in b.cue_trials if t["type"] == "radio"]
    assert len(radio) == 1
    record = next(iter(b.cue_memory.values()))
    assert record.source == "radio"
    alpha = model.config.conditioned_fear.learning_rate
    assert radio[0]["V_after"] == pytest.approx(alpha * model.config.radio_fear_gain)

    model, a, b = two_rovers(False)
    run(model, 15)
    assert a.cue_trials
    assert b.cue_memory == {}


def test_alarms_under_a_calm_sky_never_condition_the_sky():
    model = cue_model(meteor=MeteorConfig(enabled=True, trigger="manual"), rover_at=(4, 4))
    rover = model.rovers()[0]
    for _ in range(2):
        model.environment.force_impact((4, 5))  # alarm, sky as usual
        model.step()
    assert rover.critical_events == 2 and not rover.is_destroyed
    assert rover.cue_memory == {}
    assert rover.cue_trials == []


def test_a_lasting_alarm_imprints_the_sign_once():
    meteor = MeteorConfig(enabled=True, trigger="manual", warning_steps=6, intensity=0.0)
    model = cue_model(meteor=meteor, rover_at=(4, 4))
    rover = model.rovers()[0]
    model.environment.trigger_warning_only()
    model.step()
    assert rover.sky_changed
    for _ in range(2):  # two alarms in a row while the sign is up
        model.environment.force_impact((4, 5))
        model.step()
    assert rover.critical_events == 2 and not rover.is_destroyed
    one_act = [t for t in rover.cue_trials if t["type"] == "one_act"]
    assert len(one_act) == 1
    assert rover.cue_association() >= model.config.homeostat.reimprint_below
