"""Rock avalanches and edge collapses: the hazards of the steep walls.

The world: a gorge. Steep walls along x = 2 and x = 8 stand between its low
floor (x = 3 to 7; the foot of the walls at x = 3 and x = 7) and the high
plateau beyond them (x < 2 and x > 8; the rim at x = 1 and x = 9). A rover
low on battery charges where it stands, so it stays at the foot or on the rim
unless a hazard reaction takes it away (the reactions come before charging).
"""

from __future__ import annotations

import pytest

from config.config import (
    CollapseConfig,
    ConditionedFearConfig,
    RockfallConfig,
    SimulationConfig,
)
from src.environment.relief import wall_distance
from src.environment.terrain import Boulders, SafeRegolith, SteepSlope, TerrainType
from src.model.types import cube_coordinates, from_cube
from tests.conftest import layout, make_model
from tests.test_conditioned_fear_behavior import place, run

WIDTH, HEIGHT, WALL = 16, 12, 8
# The other wall of the gorge.
FAR_WALL = WALL - 6
FOOT = (WALL - 1, 5)
RIM = (WALL + 1, 5)
# Rows where both axes across the gorge stay on the map (the bottom of the
# gorge, as the rules find it, ends a row or two short of the map's edge).
FLOOR_ROWS = range(2, HEIGHT - 1)


def wall_layout(foot=0.0, wall=10.0, rim=20.0, gorge=True):
    """The gorge; ``gorge=False``: the wall along x = WALL alone, with the
    low plain on its left."""

    result = {}
    for x in range(WIDTH):
        for y in range(HEIGHT):
            if x == WALL or (gorge and x == FAR_WALL):
                result[(x, y)] = (SteepSlope, wall, 40.0)
            elif x < WALL and (not gorge or x > FAR_WALL):
                result[(x, y)] = (SafeRegolith, foot, 0.0)
            else:
                result[(x, y)] = (SafeRegolith, rim, 0.0)
    return result


def world(mode="emotional", *, conditioned=True, rockfall=None, collapse=None, **overrides):
    settings = {
        "width": WIDTH,
        "height": HEIGHT,
        "terrain_layout": wall_layout(),
        "num_rovers": 0,
        "seed": 3,
        "navigation_mode": mode,
        "mission_mode": "goal_navigation",
        "goal_waypoints": 500,
        "goal_min_hazard_cells": 0,
        "goal_requires_detour": False,
        "max_steps": 400,
        "vision_range": 6,
        "rgb_fov_deg": 360.0,
        "solar_charging": True,
        "solar_charge_rate": 0.1,
        "fear_decay": 0.0,
        "conditioned_fear": ConditionedFearConfig(enabled=conditioned, decay=0.0),
    }
    if rockfall is not None:
        settings["rockfall"] = RockfallConfig(
            **{"enabled": True, "trigger": "manual", "cooldown_steps": 2, **rockfall}
        )
    if collapse is not None:
        settings["collapse"] = CollapseConfig(
            **{"enabled": True, "trigger": "manual", "cooldown_steps": 2, **collapse}
        )
    settings.update(overrides)
    return make_model(**settings)


def charging_rover(model, position, mode="emotional"):
    rover = place(model, position, mode=mode)
    rover.battery = 20.0  # below solar_charge_start: it charges here
    return rover


def move(model, rover, position):
    """The mission brings the rover back to ``position`` (tests)."""

    model.grid.move_agent(rover, position)
    rover.path.append(position)
    rover.charging = False


def events(model, kind, rover=None, start=0, end=10**9):
    return [
        e
        for e in model.event_log
        if e["type"] == kind
        and start <= e["step"] <= end
        and (rover is None or e.get("rover_id") == rover.unique_id)
    ]


def wall_moves(model, position):
    return wall_distance(
        position,
        model.terrain_at,
        lambda cell: list(model.grid.get_neighborhood(cell, include_center=False, radius=1)),
        10,
    )


# ----------------------------------------------------------------------
# Where the walls are dangerous
# ----------------------------------------------------------------------
def test_rocks_fall_in_the_gorge_and_edges_break_at_the_rim():
    """Rocks land on the foot of the gorge walls; a rover sets them off
    anywhere on the floor; the edge breaks on the rim (the plateau)."""

    model = world(rockfall={}, collapse={})
    foot = set(model.rockfall.wall_cells()[0])
    floor = model.rockfall.trigger_cells()
    assert {x for x, _ in foot} == {FAR_WALL + 1, WALL - 1}
    assert {(x, y) for x in (FAR_WALL + 1, WALL - 1) for y in FLOOR_ROWS} <= foot
    assert {x for x, _ in floor} == set(range(FAR_WALL + 1, WALL))
    assert {(x, y) for x in range(FAR_WALL + 1, WALL) for y in FLOOR_ROWS} <= floor
    assert foot <= floor
    rim = set(model.collapse.wall_cells()[0])
    assert rim == {(x, y) for x in (FAR_WALL - 1, WALL + 1) for y in range(HEIGHT)}
    longer = world(rockfall={"runout_cells": 2})
    assert {x for x, _ in longer.rockfall.wall_cells()[0]} == {
        FAR_WALL + 1, FAR_WALL + 2, WALL - 2, WALL - 1,
    }


def test_no_rocks_fall_beside_a_single_wall_or_a_lone_rock():
    """A wall with open ground in front of it is no gorge, and a lone steep
    block is no wall: a rover beside them sets off no rocks."""

    single = world(rockfall={}, collapse={}, terrain_layout=wall_layout(gorge=False))
    assert not single.rockfall.available and not single.rockfall.trigger_cells()
    assert single.collapse.available
    # Two lone blocks, three cells from a rover on one axis of the grid.
    between = (WALL - 3, 5)
    q, r, _ = cube_coordinates(between)
    rocks = layout(WIDTH, HEIGHT)
    for block in (from_cube(q - 3, r), from_cube(q + 3, r)):
        rocks[block] = (SteepSlope, 10.0, 40.0)
    lone = world(rockfall={}, terrain_layout=rocks)
    assert not lone.rockfall.available and not lone.rockfall.trigger_cells()
    # Counted as walls, the two blocks would make the cell between them the
    # floor of a gorge.
    walls = world(rockfall={"wall_min_cells": 1}, terrain_layout=rocks)
    assert between in walls.rockfall.trigger_cells()


def test_on_synthetic_relief_both_sides_of_a_wall_count():
    """On the real maps a steep cell lies higher than all its neighbours:
    every neighbour of a wall is then its rim, and the floor between two
    walls still lies at their foot."""

    model = world(rockfall={}, collapse={}, terrain_layout=wall_layout(rim=0.0))
    feet = {x for x, _ in model.rockfall.wall_cells()[0]}
    assert feet == {FAR_WALL + 1, WALL - 1}
    sides = {(x, y) for x in (FAR_WALL - 1, FAR_WALL + 1, WALL - 1, WALL + 1) for y in range(HEIGHT)}
    assert set(model.collapse.wall_cells()[0]) == sides


def test_a_map_without_walls_has_no_wall_hazards():
    from server.simulation_runtime import SimulationRuntime

    model = world(rockfall={}, collapse={}, terrain_layout=layout(WIDTH, HEIGHT))
    place(model, (3, 3))
    assert not model.rockfall.available and not model.collapse.available
    model.rockfall.trigger_event((3, 3))
    model.step()
    assert model.rockfall.phase == "idle" and model.rockfall.events == 0
    runtime = SimulationRuntime(model.config)
    runtime.session.model = model
    with pytest.raises(ValueError, match="steep walls"):
        runtime.trigger_hazard("rockfall")


# ----------------------------------------------------------------------
# Rock avalanche
# ----------------------------------------------------------------------
def test_rocks_hit_the_rover_where_it_stood_and_leave_boulders():
    model = world(
        conditioned=False,
        rockfall={"zone_radius": 1, "hit_probability": 1.0, "boulder_probability": 1.0},
    )
    rover = charging_rover(model, FOOT)
    hull = rover.hull_condition
    model.rockfall.trigger_event(rover.pos)
    run(model, 2)  # the ground trembles
    assert rover.ground_cues["tremor"].felt
    assert rover.hazard_stats["rockfall"]["hits"] == 0
    run(model, 1)  # rocks: on the rover's cell and on both its neighbours
    stats = rover.hazard_stats["rockfall"]
    assert stats["direct_hits"] == 1 and stats["hits"] == 3
    assert hull - rover.hull_condition == pytest.approx(30.0 + 2 * 8.0)
    assert events(model, "rock_hit", rover)
    # Large boulders stay where no rover stands; the terrain changed.
    left = {(change["x"], change["y"]) for change in model.terrain_changes}
    assert left == {(WALL - 1, 4), (WALL - 1, 6)}
    assert all(change["cause"] == "rockfall" for change in model.terrain_changes)
    assert all(isinstance(model.terrain_at(cell), Boulders) for cell in left)
    assert model.terrain_version == 2 and model.rockfall.boulders_left == 2
    assert FOOT not in left


def test_falling_rocks_alone_do_not_take_the_rover_away():
    """No learnt tremor, no conditioned fear, no flight."""

    model = world(rockfall={"zone_radius": 1, "hit_probability": 0.0})
    rover = charging_rover(model, (WALL - 2, 5))
    model.rockfall.trigger_event(FOOT)
    run(model, 2)  # the tremor means nothing to it: it goes on charging
    assert rover.pos == (WALL - 2, 5) and rover.charging
    run(model, 1)  # rocks fall next to it
    assert rover.sees_rockfall
    assert not events(model, "away_sought", rover) and rover.pos == (WALL - 2, 5)


def test_the_fear_of_the_tremor_holds_until_the_rocks_stop():
    model = world(rockfall={"zone_radius": 1, "hit_probability": 0.0, "duration_steps": 6})
    rover = charging_rover(model, (WALL - 2, 5))
    rover.learn_ground_cue("tremor", paired=True)
    model.rockfall.trigger_event(FOOT)
    run(model, 2)
    assert events(model, "away_sought", rover)
    # Past the run-out of the rocks and the cell they splash.
    run(model, 2)
    assert model.rockfall.active and wall_moves(model, rover.pos) > 2
    if rover.sees_rockfall:
        assert rover.ground_cue_fear() >= 0.5


def test_the_fuzzy_rover_stays_under_falling_rocks():
    """No fear module: rocks falling next to the
    fuzzy rover do not take it away from the wall."""

    model = world("fuzzy", rockfall={"zone_radius": 1, "hit_probability": 0.0})
    rover = charging_rover(model, (WALL - 2, 5), mode="fuzzy")
    assert rover.strategy.hazard_response(rover) == "none"
    model.rockfall.trigger_event(FOOT)
    run(model, 3)  # tremor, then rocks next to it
    assert rover.sees_rockfall
    run(model, 2)
    assert not events(model, "away_sought", rover)
    assert rover.pos == (WALL - 2, 5)


def test_the_tremor_is_felt_near_the_rocks_only():
    model = world(rockfall={"zone_radius": 0})
    charging_rover(model, (WALL - 4, 5))
    model.rockfall.trigger_event(FOOT)
    model.step()
    assert model.rockfall.signal_at(FOOT)
    assert model.rockfall.signal_at((WALL - 3, 5))  # two cells away
    assert not model.rockfall.signal_at((WALL - 5, 5))
    assert not model.rockfall.signal_at((WALL - 1, 10))


def test_the_tremor_is_learnt_and_a_tremor_without_rocks_unlearnt():
    """After one rockfall the rover leaves the foot on the tremor alone
    (one-trial learning); getting away in time does not extinguish the fear
    (it sees the rocks fall where it stood), tremors followed by nothing do."""

    model = world(
        rockfall={
            "zone_radius": 1,
            "hit_probability": 1.0,
            "boulder_probability": 0.0,
            # Light rocks: no alarm, so the tremor is learnt by the
            # Rescorla-Wagner step alone (no imprint in one act).
            "direct_hull_damage": 5.0,
            "splash_hull_damage": 2.0,
        }
    )
    rover = charging_rover(model, FOOT)
    trembling = []

    def event(false_alarm=False):
        move(model, rover, FOOT)
        start = model.step_count + 1
        if false_alarm:
            model.rockfall.trigger_false_alarm(FOOT)
        else:
            model.rockfall.trigger_event(FOOT)
        run(model, 9)
        trembling.append(bool(events(model, "away_sought", rover, start, start + 1)))
        return rover.ground_association("tremor")

    assert event() == pytest.approx(0.75)
    assert trembling == [False]  # only the falling rocks moved it
    assert rover.ground_cues["tremor"].paired_trials == 1
    # From the second rockfall on the tremor alone takes it away; the rocks
    # it sees fall still pair.
    hits = rover.hazard_stats["rockfall"]["hits"]
    second = event()
    assert trembling[-1]
    assert rover.hazard_stats["rockfall"]["hits"] == hits  # not hit this time
    assert second == pytest.approx(0.9375)
    # Tremors without rocks: the fear falls below the response threshold.
    values = [event(True), event(True), event(True), event(True)]
    assert values == pytest.approx([0.75, 0.6, 0.48, 0.384])
    assert trembling[-4:] == [True, True, True, False]
    assert rover.ground_cues["tremor"].unpaired_trials == 4
    assert rover.false_alarm_away_steps >= 2
    extinction = events(model, "cue_extinction", rover)
    assert extinction and all(e["signal"] == "tremor" for e in extinction)


def test_a_boulder_left_by_rocks_is_read_anew_by_the_cameras():
    from src.model.types import rgb_distance
    from src.navigation.observation import build_observation

    model = world(rockfall={"zone_radius": 0, "hit_probability": 1.0, "boulder_probability": 1.0})
    rover = charging_rover(model, (WALL - 3, 5))
    for _ in range(5):
        build_observation(rover)  # it looks at the foot of the wall
    assert rover.known_terrain[FOOT].terrain_type == TerrainType.SAFE_REGOLITH.value
    assert rover._reading_sums[FOOT][0] == 5
    model.rockfall.trigger_event(FOOT)
    run(model, 3)
    assert isinstance(model.terrain_at(FOOT), Boulders)
    build_observation(rover)
    assert rover.known_terrain[FOOT].terrain_type == TerrainType.BOULDERS.value
    # One reading of the boulder, not a mean with the five of the regolith.
    assert rover._reading_sums[FOOT][0] == 1
    boulder = model.terrain_at(FOOT).optical_signature
    regolith = model.terrain_at((WALL - 2, 5)).optical_signature
    seen = rover.perceived[FOOT]
    assert rgb_distance(seen, boulder) < rgb_distance(seen, regolith)


# ----------------------------------------------------------------------
# Edge collapse
# ----------------------------------------------------------------------
@pytest.mark.parametrize("mode", ["emotional", "fuzzy"])
def test_a_rover_that_does_not_fear_the_tilt_falls_with_the_edge(mode):
    model = world(mode, collapse={}, overturn_recovery_probability=0.0)
    rover = charging_rover(model, RIM, mode=mode)
    model.collapse.trigger_event(rover.pos)
    run(model, 2)  # tilt and cracking
    assert rover.ground_cues["tilt"].felt and rover.pos == RIM
    run(model, 1)  # the edge breaks off under it
    assert isinstance(model.terrain_at(RIM), SteepSlope)
    assert RIM in model.collapse.collapsed_cells
    assert rover.hazard_stats["collapse"]["falls"] == 1
    assert events(model, "collapse_fall", rover)
    assert rover.is_overturned and rover.mission_status == "overturned"
    assert rover.loss_cause == "collapse"
    assert rover.hull_condition == pytest.approx(70.0)
    if mode == "emotional":
        # One act: the tilt felt just before the fall is imprinted.
        assert rover.ground_cues["tilt"].imprints_one_act == 1
        assert rover.ground_association("tilt") >= 0.5
        imprint = events(model, "cue_imprint", rover)
        assert imprint and imprint[0]["signal"] == "tilt"
    else:
        assert rover.ground_association("tilt") == 0.0


def test_the_feared_tilt_alone_takes_the_rover_off_the_rim():
    model = world(collapse={}, overturn_recovery_probability=0.0)
    rover = charging_rover(model, RIM)
    rover.learn_ground_cue("tilt", paired=True, one_act=0.9)
    model.collapse.trigger_event(rover.pos)
    run(model, 1)
    away = events(model, "away_sought", rover)
    assert away and away[0]["step"] == 1
    assert "ground tilting" in away[0]["reason"]
    run(model, 2)
    assert model.collapse.history[-1]["type"] == "collapse_start"
    assert RIM in model.collapse.collapsed_cells
    assert rover.pos not in model.collapse.collapsed_cells
    assert rover.hazard_stats["collapse"]["falls"] == 0
    assert not rover.is_overturned
    # The edge broke off where it stood: the tilt still forecast the danger.
    run(model, 2)
    assert rover.ground_association("tilt") > 0.9


def test_rocks_start_to_fall_over_a_rover_at_the_bottom_of_a_gorge_only():
    model = world(rockfall={"trigger": "random", "rate_per_step": 1.0})
    rover = charging_rover(model, (WALL + 4, 5))  # on the plateau
    model.step()
    assert model.rockfall.phase == "idle"
    model.grid.move_agent(rover, (WALL - 3, 5))  # in the middle of the floor
    model.step()
    assert model.rockfall.phase == "warning"
    assert model.rockfall.center in model.rockfall.wall_cells()[1]
    assert rover.ground_cues["tremor"].felt


def test_the_edge_gives_way_under_rovers_on_the_rim_only():
    model = world(collapse={"trigger": "random", "rate_per_step": 1.0})
    inland = charging_rover(model, (WALL - 4, 5))
    model.step()
    assert model.collapse.phase == "idle"
    model.grid.move_agent(inland, RIM)
    model.step()
    assert model.collapse.phase == "warning"
    assert model.collapse.center == RIM


# ----------------------------------------------------------------------
# Steep slopes
# ----------------------------------------------------------------------
@pytest.mark.parametrize("chance, falls", [(0.0, False), (1.0, True)])
def test_a_set_chance_of_a_fall_on_a_steep_slope(chance, falls):
    model = world(steep_slope_fall_probability=chance)
    rover = place(model, (WALL - 1, 5))
    model.terrain_at((WALL, 5)).apply_effect(rover)
    assert rover.is_overturned is falls


def test_steep_slopes_fall_by_the_physics_without_the_knob():
    assert SimulationConfig().steep_slope_fall_probability is None
    with pytest.raises(ValueError):
        SimulationConfig(steep_slope_fall_probability=1.5).validate()
