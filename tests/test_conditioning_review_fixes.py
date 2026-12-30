"""Regression tests of the problems found in the review of the meteor and
conditioned-fear change."""

from __future__ import annotations

import pytest

from config.config import ConditionedFearConfig, MeteorConfig, SimulationConfig
from src.environment.terrain import LooseSand
from src.model.model import MarsSimulation
from src.model.types import hex_to_rgb
from src.navigation.observation import _terrain_observation
from src.navigation.shelter import is_shelter
from tests.conftest import layout, make_model
from tests.test_conditioned_fear import SIGN, cue_model
from tests.test_meteor_events import beside

W = H = 12
BOULDER = (7, 5)


def _known_world(overrides, meteor, battery=None):
    model = make_model(
        W, H, terrain_layout=layout(W, H, overrides=overrides), num_rovers=1, seed=3,
        navigation_mode="emotional", mission_mode="goal_navigation", targets=((1, 10),),
        max_steps=200, meteor=meteor, conditioned_fear=ConditionedFearConfig(enabled=True),
    )
    rover = model.rovers()[0]
    model.grid.move_agent(rover, (5, 5))
    rover.path = [(5, 5)]
    for x in range(W):
        for y in range(H):
            rover.known_terrain[(x, y)] = _terrain_observation(rover, (x, y), model.terrain_at((x, y)))
            rover.look_at((x, y))
    if battery is not None:
        rover.battery = rover.battery_prev = battery
    return model, rover


def test_the_way_to_shelter_never_crosses_feared_ground():
    probe = make_model(W, H, terrain_layout=layout(W, H), num_rovers=1, seed=3)
    ring = probe.grid.get_neighborhood(BOULDER, include_center=False, radius=1)
    overrides = {BOULDER: "Boulders", **{cell: "LooseSand" for cell in ring}}
    meteor = MeteorConfig(enabled=True, trigger="manual", zone_radius=None, intensity=0.0,
                          warning_steps=1, duration_steps=10)
    model, rover = _known_world(overrides, meteor)
    sand = hex_to_rgb(LooseSand.color)
    rover.learn_fear(sand, intensity=1.0, source="self", source_position=rover.pos)
    model.environment.trigger_shower()
    for _ in range(8):
        model.step()
        assert rover.current_fear_intensity() < 0.5
    assert rover.fear_entries == 0
    # Sand next to boulders is no shelter either.
    assert not any(is_shelter(model, cell) for cell in ring)


def test_shelter_comes_before_solar_charging():
    meteor = MeteorConfig(enabled=True, trigger="manual", zone_radius=None, intensity=0.0,
                          warning_steps=1, duration_steps=10)
    model, rover = _known_world({BOULDER: "Boulders"}, meteor, battery=30.0)
    rover.learn_cue(SIGN, paired=True)
    model.environment.trigger_shower()
    for _ in range(8):
        model.step()
    assert is_shelter(model, rover.pos)
    assert rover.sheltering
    assert not rover.charging


def test_charging_goes_on_when_no_shelter_is_in_reach():
    meteor = MeteorConfig(enabled=True, trigger="manual", zone_radius=None, intensity=0.0,
                          warning_steps=1, duration_steps=10)
    model, rover = _known_world({}, meteor, battery=30.0)
    rover.learn_cue(SIGN, paired=True)
    assert not any(is_shelter(model, cell) for cell in model.traversable_cells)
    model.environment.trigger_shower()
    for _ in range(4):
        model.step()
    assert rover.sees_shower
    assert rover.charging and rover.pos == (5, 5)
    assert rover.battery > 30.0


def test_conditioned_stress_never_grades_terrain_fear():
    fears = []
    for trained in (False, True):
        model = cue_model(meteor=MeteorConfig(
            enabled=True, trigger="manual", zone_radius=None, intensity=0.0,
            cooldown_steps=30, warning_steps=5))
        rover = model.rovers()[0]
        if trained:
            for _ in range(20):
                rover.learn_cue(SIGN, paired=True)
        model.environment.trigger_warning_only()
        model.step()
        hazards = rover._apply_environment_hazards

        def terrain_accident(hazards=hazards, rover=rover):
            # Damage from the ground (not a meteor) while the sign is up.
            rover.hull_condition -= 14.5
            hazards()

        rover._apply_environment_hazards = terrain_accident
        model.step()
        fears.append(rover.fear_intensity(rover.current_signature()))
    assert fears[0] > 0
    assert fears[1] == pytest.approx(fears[0])


def test_a_hit_at_the_edge_of_the_zone_is_never_extinction():
    model = cue_model(meteor=MeteorConfig(
        enabled=True, trigger="manual", zone_center=(2, 2), zone_radius=2, intensity=6.0,
        warning_steps=2, duration_steps=6, splash_hull_damage=8.0), rover_at=(5, 2))
    rover = model.rovers()[0]
    model.environment.trigger_shower()
    for _ in range(14):
        model.step()
    assert rover.meteor_hits > 0
    assert rover.unpaired_trials == 0
    assert rover.cue_association() > 0


def test_events_never_merge_and_respect_the_cooldown():
    model = cue_model(meteor=MeteorConfig(
        enabled=True, trigger="manual", zone_radius=None, intensity=0.0,
        warning_steps=3, duration_steps=3, cooldown_steps=10))
    rover = model.rovers()[0]
    model.environment.trigger_warning_only()
    model.environment.trigger_shower()
    for _ in range(30):
        model.step()
    starts = [h["step"] for h in model.environment.history if h["type"] == "meteor_warning"]
    assert len(starts) == 2
    assert starts[1] - starts[0] >= 3 + 10  # warning, then the whole cooldown
    assert [t["type"] for t in rover.cue_trials] == ["unpaired", "paired"]


def test_one_shower_reaches_a_peer_once_by_radio():
    model = cue_model(mode="swarm_emotional", num_rovers=2, meteor=MeteorConfig(
        enabled=True, trigger="manual", zone_radius=None, intensity=0.0,
        warning_steps=2, duration_steps=4))
    a, b = model.rovers()
    model.environment.trigger_shower()
    for _ in range(10):
        if model.step_count == 3:
            model.environment.force_impact(beside(model, a.pos), 0.3)
        model.step()
    # b lived through the same shower: its own pairing is the one step for
    # this event, a's radio message (sent once) adds nothing on top.
    assert [t["type"] for t in a.cue_trials] == ["one_act"]
    assert [t["type"] for t in b.cue_trials] == ["paired"]


def test_a_hit_when_the_sign_is_already_feared_still_counts_as_a_trial():
    model = cue_model(meteor=MeteorConfig(
        enabled=True, trigger="manual", zone_radius=None, intensity=0.0,
        warning_steps=2, duration_steps=4))
    rover = model.rovers()[0]
    for _ in range(6):
        rover.learn_cue(SIGN, paired=True)
    before = rover.cue_association(SIGN)
    assert before >= model.config.homeostat.reimprint_below
    trials = len(rover.cue_trials)
    model.environment.trigger_shower()
    for _ in range(10):
        if model.step_count == 3:
            model.environment.force_impact(beside(model, rover.pos), 0.3)
        model.step()
    assert rover.meteor_hits == 1
    new = rover.cue_trials[trials:]
    assert [t["type"] for t in new] == ["paired"]
    assert new[0]["V_after"] > before


@pytest.mark.parametrize(
    "meteor, conditioned",
    [
        ({"zone_center": (500, 500)}, {}),
        ({"warning_steps": 0}, {}),
        ({"warning_steps": 3}, {"pairing_window_steps": 2}),
    ],
)
def test_settings_that_cannot_work_are_refused(meteor, conditioned):
    with pytest.raises(ValueError):
        SimulationConfig(
            width=10, height=10,
            meteor=MeteorConfig(enabled=True, trigger="manual", **meteor),
            conditioned_fear=ConditionedFearConfig(enabled=True, **conditioned),
        ).validate()


def test_meteors_leave_the_terrain_camera_noise_unchanged():
    def trace(**changes):
        model = MarsSimulation(config=SimulationConfig(
            width=30, height=30, seed=1, num_rovers=2, navigation_mode="emotional",
            max_steps=150, rgb_noise_sigma=6.0, **changes))
        steps = []
        while model.running:
            model.step()
            steps.append(tuple((r.pos, round(r.battery, 6)) for r in model.rovers()))
        return steps

    assert trace() == trace(meteor=MeteorConfig(enabled=True, trigger="manual"))


def test_a_terrain_alarm_after_the_sign_is_no_conditioning():
    """Contingency: only alarms caused by the meteors imprint the sign."""

    model = cue_model(meteor=MeteorConfig(
        enabled=True, trigger="manual", zone_radius=None, intensity=0.0, warning_steps=3))
    rover = model.rovers()[0]
    model.environment.trigger_warning_only()
    model.step()
    assert rover.sky_changed
    rover._imprint_sky(1.0)  # an alarm without meteors (e.g. a sand trap)
    assert rover.cue_association() == 0.0
    model.environment.force_impact(beside(model, rover.pos), 0.3)
    model.step()  # an alarm caused by a meteor while the sign is up
    assert rover.cue_association() > 0.5


@pytest.mark.parametrize("seed", range(6))
def test_camera_noise_never_makes_the_usual_sky_look_changed(seed):
    model = MarsSimulation(config=SimulationConfig(
        width=20, height=20, seed=seed, num_rovers=3, navigation_mode="swarm_emotional",
        max_steps=200, rgb_noise_sigma=8.0,
        meteor=MeteorConfig(enabled=True, trigger="manual"),
        conditioned_fear=ConditionedFearConfig(enabled=True)))
    while model.running:
        model.step()
        assert not any(r.sky_changed for r in model.rovers())
    assert all(not r.cue_memory and not r.cue_trials for r in model.rovers())


# ----------------------------------------------------------------------
# Second audit round (requirements, review, behaviour)
# ----------------------------------------------------------------------
def test_a_terrain_alarm_during_a_shower_does_not_imprint_the_sign():
    model = cue_model(meteor=MeteorConfig(
        enabled=True, trigger="manual", zone_radius=None, intensity=0.0,
        warning_steps=2, duration_steps=6))
    rover = model.rovers()[0]
    model.environment.trigger_shower()
    for _ in range(3):
        model.step()
    assert rover.sees_shower and rover.sky_memory
    rover._imprint_sky(1.0)  # e.g. an overturn while the meteors fall, no hit
    assert rover.cue_association() == 0.0 and rover.cue_imprints_one_act == 0


def test_a_lasting_meteor_alarm_imprints_the_sign_once_per_trial():
    model = cue_model(meteor=MeteorConfig(
        enabled=True, trigger="manual", zone_radius=None, intensity=0.0,
        warning_steps=2, duration_steps=6))
    rover = model.rovers()[0]
    model.environment.trigger_shower()
    for _ in range(3):
        model.step()
    rover.last_meteor_hit_step = model.step_count
    rover._imprint_sky(0.5)
    rover._imprint_sky(0.5)  # the next step of the same alarm
    assert rover.cue_imprints_one_act == 1
    assert rover.cue_association() == pytest.approx(0.5, abs=0.01)


def test_a_one_act_trial_counts_as_paired():
    model = cue_model(meteor=MeteorConfig(
        enabled=True, trigger="manual", zone_radius=None, intensity=0.0,
        warning_steps=2, duration_steps=4))
    rover = model.rovers()[0]
    model.environment.trigger_shower()
    for _ in range(12):
        if model.step_count == 3:
            model.environment.force_impact(beside(model, rover.pos), 0.3)
        model.step()
    assert rover.cue_imprints_one_act == 1
    assert rover.paired_trials == 1 and rover.unpaired_trials == 0


def test_a_meteor_hit_does_not_imprint_fear_of_the_ground():
    model = cue_model(meteor=MeteorConfig(
        enabled=True, trigger="manual", zone_radius=None, intensity=0.0,
        warning_steps=2, duration_steps=4))
    rover = model.rovers()[0]
    model.environment.trigger_shower()
    for _ in range(8):
        if model.step_count == 3:
            model.environment.force_impact(beside(model, rover.pos), 0.4)
        model.step()
    assert rover.meteor_hits >= 1
    assert not rover.anxiety_memory  # the safe ground never predicted the meteors
    assert rover.cue_association() > 0  # the sign did


def test_a_rover_out_of_reach_is_never_both_extinguished_and_paired():
    model = cue_model(meteor=MeteorConfig(
        enabled=True, trigger="manual", zone_center=(2, 2), zone_radius=1, intensity=0.0,
        warning_steps=2, duration_steps=8, impact_radius=1), rover_at=(9, 2), width=14, height=14)
    rover = model.rovers()[0]
    model.environment.trigger_shower()
    for _ in range(5):
        model.step()
    assert not rover.cue_trials  # still open while the shower falls elsewhere
    model.environment.force_impact(beside(model, rover.pos), 0.3)  # drove into the meteors
    model.step()
    for _ in range(8):
        model.step()
    assert [t["type"] for t in rover.cue_trials] == ["one_act"]
    assert rover.unpaired_trials == 0 and rover.paired_trials == 1


@pytest.mark.parametrize("order", ["peer_first", "peer_last"])
def test_radio_after_a_sign_outweighs_extinction_whatever_the_order(order):
    model = cue_model(mode="swarm_emotional", num_rovers=2, meteor=MeteorConfig(
        enabled=True, trigger="manual", zone_center=(2, 2), zone_radius=1, intensity=0.0,
        warning_steps=2, duration_steps=4, impact_radius=1), width=14, height=14)
    first, second = model.rovers()
    # The rover in the meteors steps before or after the one out of reach.
    inside, outside = (first, second) if order == "peer_first" else (second, first)
    model.grid.move_agent(inside, (2, 2))
    model.grid.move_agent(outside, (11, 11))
    model.environment.trigger_shower()
    for _ in range(12):
        model.step()
    assert [t["type"] for t in inside.cue_trials] == ["paired"]
    assert [t["type"] for t in outside.cue_trials] == ["radio"]
    assert outside.unpaired_trials == 0


def test_radio_from_several_peers_counts_one_shower_once():
    model = cue_model(mode="swarm_emotional", num_rovers=3, meteor=MeteorConfig(
        enabled=True, trigger="manual", zone_center=(2, 2), zone_radius=2, intensity=0.0,
        warning_steps=2, duration_steps=4, impact_radius=1), width=14, height=14)
    a, b, c = model.rovers()
    model.grid.move_agent(a, (2, 2))
    model.grid.move_agent(b, (3, 2))
    model.grid.move_agent(c, (11, 11))
    model.environment.trigger_shower()
    for _ in range(12):
        model.step()
    assert [t["type"] for t in c.cue_trials] == ["radio"]


@pytest.mark.parametrize("sigma", [10.0, 15.0, 20.0])
def test_camera_noise_does_not_split_the_learnt_sign(sigma):
    model = cue_model(meteor=MeteorConfig(
        enabled=True, trigger="manual", zone_radius=None, intensity=0.0,
        warning_steps=3, duration_steps=4, cooldown_steps=5), rgb_noise_sigma=sigma)
    rover = model.rovers()[0]
    expressed, seen = 0, 0
    for _ in range(6):
        model.environment.trigger_shower()
        for _ in range(14):
            model.step()
            if rover.sky_changed and rover.cue_association() > 0.3:
                seen += 1
                expressed += rover.cue_fear() > 0
    assert len(rover.cue_memory) == 1
    assert seen and expressed == seen


def test_the_rover_stays_alert_until_the_shower_ends():
    model = cue_model(meteor=MeteorConfig(
        enabled=True, trigger="manual", zone_center=(5, 5), zone_radius=1, intensity=0.0,
        warning_steps=1, duration_steps=6, impact_radius=0), rover_at=(5, 5), width=14, height=14)
    rover = model.rovers()[0]
    model.environment.trigger_shower()
    model.step()
    model.step()
    assert rover.sees_shower
    model.grid.move_agent(rover, (11, 11))  # out of reach on the way to a shelter
    model.step()
    assert rover.sees_shower  # still alert: does not turn back into the zone
    for _ in range(8):
        model.step()
    assert not rover.sees_shower


def test_an_inactive_rover_drops_its_shelter_state_and_hears_no_radio():
    model = cue_model(mode="swarm_emotional", num_rovers=2, meteor=MeteorConfig(
        enabled=True, trigger="manual", zone_radius=None, intensity=0.0,
        warning_steps=2, duration_steps=4))
    a, b = model.rovers()
    b.sheltering = b.sees_shower = True
    b.mission_status = "destroyed"
    b.is_destroyed = True
    model.environment.trigger_shower()
    for _ in range(3):
        model.step()
    model.environment.force_impact(beside(model, a.pos), 0.3)
    for _ in range(10):
        model.step()
    assert not b.sheltering and not b.sees_shower
    assert not b.cue_trials and b.cue_association() == 0.0
