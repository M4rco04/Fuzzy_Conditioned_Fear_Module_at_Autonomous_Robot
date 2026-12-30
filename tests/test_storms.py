"""Electrical storms: the darkened sky, lightning, the shelter by the rocks
and the conditioned fear of the storm sky."""

from __future__ import annotations

import pytest

from config.config import (
    ConditionedFearConfig,
    MeteorConfig,
    SimulationConfig,
    StormConfig,
)
from src.navigation.shelter import is_shelter
from tests.conftest import layout, make_model
from tests.test_conditioned_fear_behavior import place, run

STORM_SIGN = StormConfig().sky_signature
METEOR_SIGN = MeteorConfig().sky_signature
CALM = MeteorConfig().calm_sky_signature
BOULDERS = {(7, 4): "Boulders", (7, 5): "Boulders"}


def world(
    mode="emotional",
    *,
    storms=(),
    false_alarms=(),
    conditioned=True,
    seed=11,
    boulders=None,
    meteor=None,
    **storm,
):
    settings = {
        "enabled": True,
        "trigger": "scheduled",
        "schedule": tuple(storms),
        "false_alarm_schedule": tuple(false_alarms),
        "warning_steps": 3,
        "duration_steps": 3,
        "cooldown_steps": 4,
        "intensity": 0.0,
        "zone_center": (4, 4),
        "zone_radius": 20,
    }
    settings.update(storm)
    extra = {}
    if meteor is not None:
        extra["meteor"] = MeteorConfig(**meteor)
    return make_model(
        width=16,
        height=12,
        terrain_layout=layout(16, 12, overrides=BOULDERS if boulders is None else boulders),
        num_rovers=0,
        seed=seed,
        navigation_mode=mode,
        mission_mode="goal_navigation",
        goal_waypoints=500,
        goal_min_hazard_cells=0,
        goal_requires_detour=False,
        max_steps=400,
        vision_range=6,
        rgb_fov_deg=360.0,
        solar_charging=False,
        fear_decay=0.0,
        storm=StormConfig(**settings),
        conditioned_fear=ConditionedFearConfig(enabled=conditioned),
        **extra,
    )


def events(model, kind, rover=None, start=0, end=10**9):
    return [
        e
        for e in model.event_log
        if e["type"] == kind
        and start <= e["step"] <= end
        and (rover is None or e.get("rover_id") == rover.unique_id)
    ]


def test_the_new_hazards_are_off_by_default():
    config = SimulationConfig()
    assert not config.storm.enabled
    assert not config.rockfall.enabled
    assert not config.collapse.enabled
    assert not config.hazards_enabled
    model = make_model(width=10, height=10, terrain_layout=layout(10, 10))
    assert not model.hazards_enabled and not model.sky_enabled
    assert list(model.hazards) == ["meteor", "storm", "rockfall", "collapse"]


def test_the_storm_darkens_the_sky_while_it_warns_and_rages():
    model = world(storms=(4,))
    place(model)
    skies = {}
    for _ in range(12):
        model.step()
        skies[model.step_count] = (model.storm.phase, model.sky_signature())
    for step in (1, 2, 3, 10, 11, 12):
        assert skies[step][1] == CALM
    for step in (4, 5, 6):
        assert skies[step] == ("warning", STORM_SIGN)
    for step in (7, 8, 9):
        assert skies[step] == ("active", STORM_SIGN)
    kinds = [(e["type"], e["step"]) for e in model.storm.history]
    assert kinds == [("storm_warning", 4), ("storm_start", 7), ("storm_end", 10)]
    assert model.sky_event() is model.storm


def test_the_two_sky_hazards_never_show_their_signs_at_once():
    meteor = {
        "enabled": True,
        "trigger": "scheduled",
        "schedule": (4,),
        "warning_steps": 3,
        "duration_steps": 3,
        "cooldown_steps": 4,
        "intensity": 0.0,
        "zone_center": (4, 4),
        "zone_radius": 20,
    }
    model = world(storms=(5,), meteor=meteor)
    place(model)
    showing = []
    for _ in range(25):
        model.step()
        signs = [
            name
            for name in ("meteor", "storm")
            if model.hazards[name].phase in ("warning", model.hazards[name].ACTIVE)
        ]
        assert len(signs) <= 1, (model.step_count, signs)
        showing.append(tuple(signs))
    # The storm waited for the shower to end (steps 7-9) and began at 10.
    assert model.storm.history[0]["type"] == "storm_warning"
    assert model.storm.history[0]["step"] == 10
    assert model.storm.event_id > model.environment.event_id


def test_lightning_comes_down_on_a_rover_in_the_open():
    model = world(trigger="manual")
    rover = place(model, (3, 4))
    assert not is_shelter(model, rover.pos)
    hull = rover.hull_condition
    # A strike next to the rover: it is the highest point around and draws it.
    model.storm.force_strike((4, 4))
    model.step()
    strike = model.storm.history[-1]
    assert strike["type"] == "lightning_strike"
    assert strike["rover_id"] == rover.unique_id
    assert tuple(strike["position"]) == (3, 4)
    stats = rover.hazard_stats["storm"]
    assert stats["direct_hits"] == 1
    assert hull - rover.hull_condition == pytest.approx(35.0)
    assert stats["damage"] == pytest.approx(35.0 + 15.0)
    assert events(model, "lightning_hit", rover)


def test_a_rover_by_the_rocks_draws_no_lightning_and_is_covered():
    model = world(trigger="manual")
    shelter = (6, 4)
    rover = place(model, shelter)
    assert is_shelter(model, rover.pos)
    hull = rover.hull_condition
    model.storm.force_strike((5, 4))
    model.step()
    strike = model.storm.history[-1]
    assert strike["rover_id"] is None and tuple(strike["position"]) == (5, 4)
    stats = rover.hazard_stats["storm"]
    assert stats["direct_hits"] == 0 and stats["hits"] == 1
    # Ground current of a strike one cell away (6 hull, 2 battery), of which
    # the rocks let 20 % through.
    assert hull - rover.hull_condition == pytest.approx(6.0 * 0.2)
    assert stats["damage"] == pytest.approx((6.0 + 2.0) * 0.2)


def test_lightning_sends_the_rover_to_the_rocks_only_with_conditioned_fear():
    """The storm itself triggers no flight; the fear of its sky does, and it
    lasts while lightning strikes (the dark sky is over by then)."""

    for learnt in (False, True):
        model = world(storms=(4,), duration_steps=6)
        rover = place(model)
        if learnt:
            rover.learn_cue(STORM_SIGN, paired=True)
        run(model, 9)  # warning 4-6, lightning in reach from 7
        assert rover.sees_storm
        assert bool(events(model, "shelter_sought", rover)) == learnt
        assert rover.sheltering == learnt


def test_the_storm_sky_is_learnt_apart_from_the_meteor_sign():
    """One storm teaches the darkened sky (one-trial learning); the meteor
    sign stays neutral and skies without lightning extinguish the fear."""

    model = world(storms=(4,), false_alarms=(20, 36, 52))
    rover = place(model)
    run(model, 19)
    assert rover.paired_trials == 1
    assert rover.cue_association(STORM_SIGN) >= 0.5
    assert rover.cue_association(METEOR_SIGN) == 0.0
    # The storm sky alone (a false alarm) now sends the rover to the rocks,
    # twice (V 0.75, then 0.6); after that it is below the threshold.
    run(model, 4)
    assert events(model, "shelter_sought", rover, 20, 22)
    run(model, 40)
    second = rover.cue_trials[2]  # the sign at 36: fear evoked, V 0.6
    assert second["type"] == "unpaired" and second["V_before"] >= 0.5
    assert rover.unpaired_trials == 3
    assert rover.cue_association(STORM_SIGN) < 0.5
    assert not events(model, "shelter_sought", rover, 52, 54)


def test_the_fuzzy_rover_ignores_the_storm_and_learns_nothing():
    """No fear module: lightning within reach does not send the fuzzy rover
    to the rocks, and it learns nothing."""

    model = world("fuzzy", storms=(4, 20), false_alarms=(36,))
    rover = place(model, mode="fuzzy")
    assert rover.strategy.hazard_response(rover) == "none"
    run(model, 8)  # lightning in reach from step 7
    assert rover.sees_storm
    run(model, 32)
    assert not events(model, "shelter_sought", rover)
    assert rover.shelter_steps == 0
    assert rover.cue_association() == 0.0 and rover.cue_trials == []
