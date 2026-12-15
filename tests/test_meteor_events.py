"""Meteor showers: phases, triggers, impacts and damage."""

from __future__ import annotations

from itertools import pairwise

import pytest

from config.config import MeteorConfig, SimulationConfig
from src.analytics.metrics import collect_episode_metrics, collect_rover_metrics
from src.model.model import MarsSimulation
from src.model.types import hex_distance
from src.navigation.shelter import is_shelter
from src.navigation.types import NavigationDecision
from tests.conftest import layout, make_model


class HoldStrategy:
    """Stands still and stays active (the rover only takes what falls)."""

    def choose_next(self, rover, observation):
        return NavigationDecision(None, "holding position", "waiting")


def hold_factory(mode, config, seed):
    return HoldStrategy()


def meteor_model(meteor: MeteorConfig, *, overrides=None, rover_at=None, **kwargs):
    width = kwargs.pop("width", 8)
    height = kwargs.pop("height", 8)
    model = make_model(
        width=width,
        height=height,
        terrain_layout=layout(width, height, overrides=overrides),
        num_rovers=kwargs.pop("num_rovers", 1),
        seed=kwargs.pop("seed", 3),
        strategy_factory=hold_factory,
        max_steps=kwargs.pop("max_steps", 200),
        meteor=meteor,
        **kwargs,
    )
    if rover_at is not None:
        rover = model.rovers()[0]
        model.grid.move_agent(rover, rover_at)
        rover.path = [rover_at]
    return model


def beside(model, position):
    """A cell next to ``position``: a hit there hurts, but does not destroy."""

    return model.grid.get_neighborhood(position, include_center=False, radius=1)[0]


def run_phases(model, steps):
    phases = {}
    for _ in range(steps):
        model.step()
        phases[model.step_count] = model.environment.phase
    return phases


def test_scheduled_phases_follow_the_timeline():
    model = meteor_model(
        MeteorConfig(
            enabled=True, trigger="scheduled", schedule=(10,), warning_steps=3, duration_steps=5
        )
    )
    phases = run_phases(model, 25)
    assert all(phases[s] == "idle" for s in range(1, 10))
    assert all(phases[s] == "warning" for s in (10, 11, 12))
    assert all(phases[s] == "shower" for s in range(13, 18))
    assert all(phases[s] == "cooldown" for s in range(18, 26))
    kinds = [e["type"] for e in model.environment.history if e["type"] != "meteor_impact"]
    assert kinds == ["meteor_warning", "meteor_shower_start", "meteor_shower_end"]
    starts = {e["type"]: e["step"] for e in model.environment.history}
    assert starts["meteor_warning"] == 10
    assert starts["meteor_shower_start"] == 13
    assert starts["meteor_shower_end"] == 18


def test_false_alarm_schedule_gives_sign_without_impacts():
    model = meteor_model(
        MeteorConfig(
            enabled=True,
            trigger="scheduled",
            false_alarm_schedule=(10,),
            warning_steps=3,
            intensity=50.0,
        )
    )
    phases = run_phases(model, 20)
    assert all(phases[s] == "warning" for s in (10, 11, 12))
    assert phases[13] == "cooldown"
    assert "shower" not in phases.values()
    types = [e["type"] for e in model.environment.history]
    assert "meteor_impact" not in types
    assert types == ["meteor_warning", "meteor_false_alarm_end"]
    assert model.environment.false_alarms == 1


def _real_model(seed, meteor):
    config = SimulationConfig(
        width=30,
        height=30,
        seed=seed,
        num_rovers=2,
        navigation_mode="online",
        max_steps=80,
        meteor=meteor,
    )
    model = MarsSimulation(config=config)
    for _ in range(80):
        if not model.running:
            break
        model.step()
    return model


def test_random_trigger_is_deterministic_and_leaves_the_world_unchanged():
    meteor = MeteorConfig(enabled=True, trigger="random", rate_per_step=0.2, cooldown_steps=5)
    first = _real_model(4, meteor)
    second = _real_model(4, meteor)
    impacts = [e for e in first.environment.history if e["type"] == "meteor_impact"]
    assert impacts, "the rate should start at least one shower in 80 steps"
    assert first.environment.history == second.environment.history
    other = _real_model(5, meteor)
    assert other.environment.history != first.environment.history

    plain = MarsSimulation(
        config=SimulationConfig(width=30, height=30, seed=4, num_rovers=2, navigation_mode="online")
    )
    assert first.terrain_hash() == plain.terrain_hash()
    assert first.spawn_positions == plain.spawn_positions


def test_cooldown_is_respected_at_full_rate():
    model = meteor_model(
        MeteorConfig(
            enabled=True,
            trigger="random",
            rate_per_step=1.0,
            warning_steps=1,
            duration_steps=2,
            cooldown_steps=10,
            intensity=0.0,
        )
    )
    run_phases(model, 60)
    warnings = [e["step"] for e in model.environment.history if e["type"] == "meteor_warning"]
    assert len(warnings) >= 3
    # warning 1 + shower 2 + cooldown 10 steps; the next sign starts on the
    # first idle step.
    gaps = [b - a for a, b in pairwise(warnings)]
    assert all(gap == 1 + 2 + 10 for gap in gaps)


def test_manual_triggers():
    model = meteor_model(
        MeteorConfig(enabled=True, trigger="manual", warning_steps=2, duration_steps=2)
    )
    run_phases(model, 5)
    assert model.environment.history == []
    model.environment.trigger_shower()
    model.step()
    assert model.environment.phase == "warning"
    assert model.environment.cs_active
    run_phases(model, 2)
    assert model.environment.phase == "shower"
    run_phases(model, 2)
    assert model.environment.phase == "cooldown"

    model.environment.cooldown_left = 0
    model.environment.phase = "idle"
    model.environment.trigger_warning_only()
    phases = run_phases(model, 4)
    assert list(phases.values())[:2] == ["warning", "warning"]
    assert list(phases.values())[2] == "cooldown"
    assert model.environment.false_alarms == 1


def test_disabled_events_do_nothing():
    model = meteor_model(MeteorConfig(enabled=False, trigger="scheduled", schedule=(2,)))
    model.environment.trigger_shower()
    run_phases(model, 10)
    assert model.environment.phase == "idle"
    assert model.environment.history == []


def _hit(model, position, steps=1):
    rover = model.rovers()[0]
    before = rover.hull_condition
    for _ in range(steps):
        model.environment.force_impact(position)
        model.step()
    return rover, before - rover.hull_condition


def _hit_event(model):
    return [e for e in model.events_snapshot() if e["type"] == "meteor_hit"][-1]


def test_a_central_hit_destroys_the_rover():
    model = meteor_model(MeteorConfig(enabled=True, trigger="manual"), rover_at=(4, 4))
    rover, lost = _hit(model, (4, 4))
    assert lost == pytest.approx(100.0)
    assert rover.is_destroyed and rover.mission_status == "destroyed"
    assert rover.loss_cause == "meteor"
    assert rover.status_reason == "destroyed by a meteorite"
    assert rover.central_meteor_hits == 1
    assert collect_rover_metrics(rover)["loss_cause"] == "meteor"
    assert collect_episode_metrics(model)["lost_to_meteors"] == 1


@pytest.mark.parametrize(
    "impact, damage",
    # one, two, three and four cells away
    [((4, 5), 35.0), ((4, 6), 35.0 / 4), ((4, 7), 35.0 / 9), ((4, 8), 0.0)],
)
def test_the_damage_falls_with_the_square_of_the_distance(impact, damage):
    model = meteor_model(MeteorConfig(enabled=True, trigger="manual"), rover_at=(4, 4), height=10)
    assert hex_distance((4, 4), impact) == impact[1] - 4
    rover, lost = _hit(model, impact)
    assert lost == pytest.approx(damage, abs=1e-9)
    assert not rover.is_destroyed
    assert rover.meteor_hits == int(damage > 0) and rover.central_meteor_hits == 0
    if damage:
        assert _hit_event(model)["distance"] == impact[1] - 4


def test_a_shelter_takes_most_of_the_damage():
    meteor = MeteorConfig(enabled=True, trigger="manual")
    model = meteor_model(meteor, rover_at=(4, 4), overrides={(4, 5): "Boulders"})
    rover, lost = _hit(model, (4, 4))
    assert lost == pytest.approx(100.0 * 0.2, abs=1e-9)
    assert not rover.is_destroyed  # survives even a hit on its own cell
    assert _hit_event(model)["sheltered"] is True


def test_only_large_boulders_make_a_shelter():
    meteor = MeteorConfig(enabled=True, trigger="manual")
    wall = meteor_model(meteor, rover_at=(4, 4), overrides={(4, 5): "SteepSlope"})
    assert not is_shelter(wall, (4, 4))
    rover, _ = _hit(wall, (4, 4))
    assert rover.is_destroyed  # a steep wall gives no cover
    boulders = meteor_model(meteor, rover_at=(4, 4), overrides={(4, 5): "Boulders"})
    assert is_shelter(boulders, (4, 4))


def test_a_near_miss_is_an_alarm_and_several_destroy():
    model = meteor_model(MeteorConfig(enabled=True, trigger="manual"), rover_at=(4, 4))
    rover, _ = _hit(model, (4, 5))
    assert rover.last_instant_stress >= 4.0 * 35.0 - 1e-9  # w_hull_damage * damage
    assert rover.last_instant_stress >= model.config.homeostat.s_crit
    _hit(model, (4, 5), steps=2)
    assert rover.is_destroyed and rover.loss_cause == "meteor"


@pytest.mark.parametrize("impact", [(4, 6), (4, 7)])  # two and three cells away
def test_a_hit_two_or_three_cells_away_is_felt_but_no_alarm(impact):
    model = meteor_model(MeteorConfig(enabled=True, trigger="manual"), rover_at=(4, 4))
    rover, _ = _hit(model, impact)
    assert 0.0 < rover.last_instant_stress < model.config.homeostat.s_crit


def test_hits_land_while_charging_and_digging():
    meteor = MeteorConfig(enabled=True, trigger="manual")
    model = meteor_model(meteor, rover_at=(4, 4))
    rover = model.rovers()[0]
    rover.battery = 20.0  # below solar_charge_start on safe ground
    _, lost = _hit(model, (4, 5))
    assert rover.charging_steps == 1
    assert lost == pytest.approx(35.0, abs=1e-9)

    model = meteor_model(meteor, rover_at=(4, 4))
    rover = model.rovers()[0]
    rover.is_digging = True
    _, lost = _hit(model, (4, 5))
    assert rover.dig_steps == 1
    assert lost == pytest.approx(35.0, abs=1e-9)


def test_sky_sign_must_differ_from_terrain_colours():
    with pytest.raises(ValueError, match="too close to the colour"):
        SimulationConfig(
            meteor=MeteorConfig(enabled=True, sky_signature=(230, 204, 128))
        ).validate()
    SimulationConfig(meteor=MeteorConfig(enabled=True)).validate()


@pytest.mark.parametrize(
    "changes",
    [
        {"trigger": "sometimes"},
        {"rate_per_step": 1.5},
        {"duration_steps": 0},
        {"warning_steps": -1},
        {"intensity": -1.0},
        {"shelter_protection": 2.0},
        {"schedule": (0,)},
        {"zone_center": "nowhere"},
    ],
)
def test_meteor_config_validation(changes):
    with pytest.raises(ValueError):
        MeteorConfig(**changes).validate()


def test_meteor_config_round_trip():
    config = SimulationConfig(
        meteor=MeteorConfig(
            enabled=True, trigger="scheduled", schedule=(5, 9), zone_center=(2, 3)
        )
    )
    assert SimulationConfig.from_dict(config.to_dict()) == config
