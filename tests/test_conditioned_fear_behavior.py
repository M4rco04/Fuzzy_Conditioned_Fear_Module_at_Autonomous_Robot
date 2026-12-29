"""Conditioned fear changes behaviour: shelter, slowing down, roles of the
variants."""

from __future__ import annotations

import pytest

from config.config import ConditionedFearConfig, MeteorConfig
from src.model.types import hex_distance
from src.navigation.shelter import is_shelter
from tests.conftest import layout, make_model

SIGN = MeteorConfig().sky_signature
BOULDERS = {(7, 4): "Boulders", (7, 5): "Boulders"}


def world(
    mode="emotional",
    *,
    showers=(),
    false_alarms=(),
    conditioned=True,
    seed=11,
    boulders=None,
    **meteor,
):
    settings = {
        "enabled": True,
        "trigger": "scheduled",
        "schedule": tuple(showers),
        "false_alarm_schedule": tuple(false_alarms),
        "warning_steps": 3,
        "duration_steps": 3,
        "cooldown_steps": 4,
        "intensity": 0.0,
        "zone_center": (4, 4),
        "zone_radius": 20,
    }
    settings.update(meteor)
    model = make_model(
        width=16,
        height=12,
        terrain_layout=layout(16, 12, overrides=BOULDERS if boulders is None else boulders),
        num_rovers=0,
        seed=seed,
        navigation_mode=mode,
        # Many consecutive goals keep the rover driving (with a 360-degree
        # camera an exploration would end as soon as the map is seen).
        mission_mode="goal_navigation",
        goal_waypoints=500,
        goal_min_hazard_cells=0,
        goal_requires_detour=False,
        max_steps=400,
        vision_range=6,
        rgb_fov_deg=360.0,
        solar_charging=False,
        fear_decay=0.0,
        meteor=MeteorConfig(**settings),
        conditioned_fear=ConditionedFearConfig(enabled=conditioned),
    )
    return model


def place(model, position=(3, 4), mode="emotional"):
    from src.agents.rover import Pioneer3DXAgent
    from src.navigation.registry import create_strategy

    rover = Pioneer3DXAgent(
        0,
        model,
        strategy=create_strategy(mode, model.config, model.seed),
        navigation_mode=mode,
        mission_mode="goal_navigation",
    )
    model.schedule.add(rover)
    model.grid.place_agent(rover, position)
    model._rover_by_id[rover.unique_id] = rover
    rover.path = [position]
    rover.visited = {position}
    rover.current_terrain_type = model.terrain_at(position).terrain_type
    model._assign_targets()
    model.running = True
    model.termination_reason = None
    return rover


def condition(rover, trials=3):
    for _ in range(trials):
        rover.learn_cue(SIGN, paired=True)


def shelter_events(model, rover, start, end):
    return [
        e
        for e in model.event_log
        if e["type"] == "shelter_sought" and e["rover_id"] == rover.unique_id and start <= e["step"] <= end
    ]


def run(model, steps):
    for _ in range(steps):
        if not model.running:
            break
        model.step()


def nearest_shelter_distance(model, position):
    return min(
        hex_distance(position, cell)
        for cell in model.traversable_cells
        if is_shelter(model, cell)
    )


def test_conditioned_sign_alone_sends_the_rover_to_a_shelter():
    # A long warning, so the rover has time to get to the shelter.
    model = world(false_alarms=(4,), warning_steps=8)
    rover = place(model)
    condition(rover)  # V = 0.73 > response_threshold 0.5
    run(model, 3)
    assert not is_shelter(model, rover.pos)
    start = nearest_shelter_distance(model, rover.pos)
    distances = []
    for _ in range(8):  # warning steps 4..11
        model.step()
        assert model.environment.cs_active
        distances.append(nearest_shelter_distance(model, rover.pos))
    events = shelter_events(model, rover, 4, 11)
    assert events and events[0]["step"] == 4
    assert all(e["type"] != "meteor_impact" for e in model.environment.history)
    assert distances[0] < start
    assert distances == sorted(distances, reverse=True)
    assert distances[-1] == 0
    assert is_shelter(model, rover.pos)
    assert rover.sheltering
    assert "sheltering" in rover.last_action_reason


def _path(model, rover, steps):
    run(model, steps)
    return list(rover.path)


def test_the_sign_means_nothing_before_conditioning():
    signed = world(false_alarms=(4, 20))
    plain = world(trigger="manual")
    a = place(signed)
    b = place(plain)
    assert _path(signed, a, 30) == _path(plain, b, 30)
    assert a.shelter_steps == 0
    assert a.cue_association() == 0.0


def test_partial_fear_slows_the_rover_down():
    model = world(false_alarms=(4,))
    rover = place(model)
    rover.learn_cue(SIGN, paired=True, one_act=0.3)  # between 0.25 and 0.5
    run(model, 3)
    moves_before = rover.moves
    run(model, 3)  # warning
    assert rover.moves - moves_before <= 2
    assert rover.shelter_steps == 0
    assert rover.strategy.statistics()["slow_waits"] >= 1


def test_extinguished_sign_no_longer_sends_the_rover_to_shelter():
    model = world(false_alarms=(4, 20, 36, 52))
    rover = place(model)
    condition(rover, trials=1)  # one pairing is enough: V = 0.75
    run(model, 60)
    # Two signs alone still send it to shelter (V 0.75, then 0.6) and bring
    # the association below the response threshold (0.48).
    assert shelter_events(model, rover, 4, 7)
    assert shelter_events(model, rover, 20, 23)
    for start in (36, 52):
        assert not shelter_events(model, rover, start, start + 3)
    assert rover.cue_association() < 0.5
    assert rover.unpaired_trials == 4


@pytest.mark.parametrize("conditioned", [True, False])
def test_meteors_alone_trigger_no_flight(conditioned):
    """Without conditioned fear of the sign there is no flight to the rocks,
    even while meteors fall within reach."""

    model = world(showers=(4,), conditioned=conditioned)
    rover = place(model)
    run(model, 9)  # warning 4-6, shower 7-9
    assert rover.sees_shower and rover.cue_fear() == 0.0
    assert not shelter_events(model, rover, 0, 9)
    assert rover.shelter_steps == 0


def test_the_evoked_fear_keeps_the_rover_in_shelter_until_the_shower_ends():
    """The sign goes out when the meteors come; the fear it raised, its
    stress and the flight last until the danger is over."""

    model = world(showers=(4,), warning_steps=8, duration_steps=6)
    rover = place(model)
    condition(rover, trials=1)
    run(model, 11)  # warning 4-11
    assert is_shelter(model, rover.pos) and rover.sheltering
    for _ in range(6):  # shower 12-17
        model.step()
        assert rover.sees_shower and not rover.sky_changed
        assert rover.cue_fear() >= 0.5
        assert rover.sheltering and is_shelter(model, rover.pos)
        assert rover.stress_level > rover.last_core_stress
    run(model, 1)
    assert rover.cue_fear() == 0.0 and not rover.sheltering


def test_a_hit_that_imprints_the_sign_triggers_the_flight_in_the_same_shower():
    """The stress alarm of a hit teaches the sign in one act; from then on
    its conditioned fear sends the rover to the rocks, also in this shower."""

    model = world(showers=(4,), duration_steps=8)
    rover = place(model)
    run(model, 7)
    assert not rover.sheltering
    rover.learn_cue(SIGN, paired=True, one_act=1.0)  # as _imprint_sky does
    run(model, 1)
    assert rover.sees_shower and rover.cue_fear() >= 0.5
    assert rover.shelter_state is not None


def test_without_a_shelter_in_reach_the_rover_drives_on():
    """Waiting in the open protects from nothing: with no shelter known
    within reach the rover goes on with its mission (and looks for one)."""

    model = world(showers=(4,), boulders={}, duration_steps=8)
    rover = place(model)
    condition(rover, trials=1)
    run(model, 8)  # warning at steps 4-6, meteors from step 7
    assert model.environment.shower_active and rover.sees_shower
    before = len(rover.path)
    run(model, 5)
    assert model.environment.shower_active
    assert rover.shelter_state == "no_shelter"
    assert len(rover.path) > before
    assert rover.shelter_steps == 0
    assert not shelter_events(model, rover, 0, model.step_count)


def test_online_ignores_the_sign():
    model = world("online", false_alarms=(4,), showers=(20,))
    rover = place(model, mode="online")
    run(model, 30)
    assert rover.shelter_steps == 0
    assert rover.cue_association() == 0.0


def test_fuzzy_knows_nothing_of_the_sky_and_never_learns():
    """The expert rules value the terrain; the fuzzy rover has no fear
    module. It shelters neither on the sign alone nor while meteors fall
    and learns nothing."""

    alarms = tuple(4 + 12 * k for k in range(5))
    model = world("fuzzy", false_alarms=alarms, showers=(70,), cooldown_steps=4)
    rover = place(model, mode="fuzzy")
    assert rover.strategy.hazard_response(rover) == "none"
    run(model, 66)
    assert model.environment.false_alarms == len(alarms)
    run(model, 8)  # warning 70-72, shower 73-75
    assert model.environment.shower_active and rover.sees_shower
    run(model, 1)
    assert not shelter_events(model, rover, 0, 75)
    assert rover.shelter_steps == 0
    assert rover.cue_association() == 0.0
    assert rover.cue_trials == []


def test_hybrid_without_meteors_drives_exactly_like_fuzzy():
    """The hybrid rover is the fuzzy rover plus a learnt sky response: with
    no sky events it takes the same route, step for step."""

    from config.config import SimulationConfig
    from src.model.model import MarsSimulation

    for mission in ("exploration", "goal_navigation"):
        for seed in (1, 2):
            routes = []
            for mode in ("fuzzy", "hybrid"):
                model = MarsSimulation(config=SimulationConfig(
                    width=30, height=30, max_steps=150, exploration_budget=150, seed=seed,
                    num_rovers=1, navigation_mode=mode, mission_mode=mission,
                ))
                assert not model.config.meteor.enabled
                while model.running:
                    model.step()
                routes.append([(list(r.path), r.battery, r.hull_condition) for r in model.rovers()])
            assert routes[0] == routes[1], (mission, seed)


def test_hybrid_learns_the_sign_and_forgets_it():
    """Terrain by the fuzzy rules, the sky by conditioning: one shower teaches
    the sign (one-trial learning), signs without a shower weaken it again."""

    model = world("hybrid", showers=(4,), false_alarms=(20, 36, 52))
    rover = place(model, mode="hybrid")
    assert rover.sky_fear_enabled and not rover.terrain_fear_enabled
    run(model, 19)  # the shower at 7-9, after its warning
    assert rover.paired_trials == 1
    assert rover.cue_association() >= 0.5
    run(model, 4)  # the sign alone at 20-22 now sends it to shelter
    assert shelter_events(model, rover, 20, 22)
    run(model, 14)  # the time of a shower passes without one; again at 36
    # The fear is evoked again; whether a shelter is in reach depends on where
    # the rover is.
    assert model.environment.cs_active and rover.cue_fear() >= 0.5
    assert rover.shelter_state in {"seeking", "in_shelter", "no_shelter"}
    run(model, 17)
    assert rover.unpaired_trials == 2
    assert rover.cue_association() < 0.5
    run(model, 10)
    assert not shelter_events(model, rover, 52, 54)
    assert rover.unpaired_trials == 3
    assert len(rover.anxiety_memory) == 0 and rover.fear_events_own == 0


def test_the_measures_count_learnt_signals_and_reactions_to_the_sign_alone():
    from src.analytics.metrics import hazard_rover_measures

    model = world(false_alarms=(4,))
    rover = place(model)
    measures = hazard_rover_measures(rover)
    assert measures["signals_learnt"] == 0 and measures["meteor_signal_reactions"] == 0
    condition(rover, trials=1)
    run(model, 8)
    assert shelter_events(model, rover, 4, 7)
    measures = hazard_rover_measures(rover)
    assert measures["sky_sign_learnt"] == 1 and measures["signals_learnt"] == 1
    assert measures["storm_sky_learnt"] == 0
    assert measures["meteor_signal_reactions"] == 1


def test_a_shelter_while_meteors_fall_is_no_reaction_to_the_sign():
    from src.analytics.metrics import hazard_rover_measures

    model = world("hybrid", showers=(1,), warning_steps=1, duration_steps=8)
    rover = place(model, position=(5, 4), mode="hybrid")
    run(model, 2)
    assert rover.sees_shower and not shelter_events(model, rover, 0, 2)
    condition(rover, trials=1)  # learnt only while meteors already fall
    run(model, 2)
    assert shelter_events(model, rover, 3, 4)
    measures = hazard_rover_measures(rover)
    assert measures["meteor_signal_reactions"] == 0
