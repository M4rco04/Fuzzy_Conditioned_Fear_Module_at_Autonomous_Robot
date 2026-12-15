"""Solar charging on safe ground, and leaving the shade of a dust storm."""

from __future__ import annotations

import pytest

from config.config import SimulationConfig
from src.navigation.board import HexGridBoard
from src.navigation.energy import drain_per_move
from src.navigation.registry import create_strategy
from src.navigation.types import NavigationDecision
from tests.conftest import add_rover, layout, make_model


class FirstMove:
    def choose_next(self, rover, observation):
        actions = HexGridBoard(rover.model).actions(observation.position, observation)
        return NavigationDecision(actions[0], "test move") if actions else None

    def statistics(self):
        return {}


def _rover(terrain: str, battery: float, **overrides):
    model = make_model(
        width=6,
        height=6,
        terrain_layout=layout(6, 6, terrain=terrain),
        num_rovers=0,
        seed=4,
        **overrides,
    )
    rover = add_rover(model, (2, 2), strategy=FirstMove())
    rover.battery = battery
    return rover


def test_low_battery_on_safe_ground_charges_until_stop_level():
    rover = _rover("SafeRegolith", 20.0)
    start = rover.pos
    rover.step()
    assert rover.pos == start
    assert rover.mission_status == "charging"
    assert rover.battery == 25.0

    while rover.charging:
        rover.step()
        assert rover.pos == start
    assert rover.battery == rover.model.config.solar_charge_stop
    assert rover.mission_status == "active"

    rover.step()
    assert rover.pos != start  # drives on after charging


def test_no_charging_in_shadow_or_when_disabled():
    shadow = _rover("DeepShadow", 20.0)
    shadow.step()
    assert shadow.charging_steps == 0

    disabled = _rover("SafeRegolith", 20.0, solar_charging=False)
    disabled.step()
    assert disabled.charging_steps == 0


def test_charged_battery_does_not_stop_the_rover():
    rover = _rover("SafeRegolith", 80.0)
    start = rover.pos
    rover.step()
    assert rover.pos != start
    assert rover.charging_steps == 0


def test_low_battery_rover_heads_to_nearest_safe_cell():
    # Rover in shadow; one safe cell two steps to the east.
    terrain = layout(8, 8, terrain="DeepShadow", overrides={(5, 3): "SafeRegolith"})
    model = make_model(width=8, height=8, terrain_layout=terrain, num_rovers=0, seed=4)
    strategy = create_strategy("online", model.config)
    rover = add_rover(model, (3, 3), navigation_mode="online", strategy=strategy)
    rover._face(rover.pos, (5, 3))  # cameras look east
    rover.battery = 25.0

    for _ in range(4):
        rover.step()
        if rover.pos == (5, 3):
            break
    assert rover.pos == (5, 3)
    rover.step()
    assert rover.mission_status == "charging"


# ----------------------------------------------------------------------
# Near a dust storm the panels give a fifth of their power
# ----------------------------------------------------------------------
STORM = (1, 2)
RESERVE = SimulationConfig().solar_reserve
MODES = ["online", "emotional", "fuzzy", "swarm_emotional", "hybrid"]


def _storm_rover(battery, *, mode="online", at=(2, 2), terrain=None, width=16, **overrides):
    """Safe ground with one storm cell; the camera sees everything around."""

    cells = layout(width, 5, overrides={STORM: "DustStorm", **(terrain or {})})
    model = make_model(
        width=width,
        height=5,
        terrain_layout=cells,
        num_rovers=0,
        seed=4,
        rgb_fov_deg=360.0,
        rgb_noise_sigma=0.0,
        **overrides,
    )
    rover = add_rover(
        model, at, navigation_mode=mode, strategy=create_strategy(mode, model.config)
    )
    rover.battery = battery
    rover.moves = 60  # so far one move has cost (100 - battery) / 60
    assert model.dust_shaded(at)
    return model, rover


def _step_until(rover, done, limit=200):
    for _ in range(limit):
        if done():
            return
        rover.step()
    raise AssertionError(f"not reached: {rover.mission_status}, battery {rover.battery}")


@pytest.mark.parametrize("mode", MODES)
def test_the_rover_leaves_the_dust_shade_to_charge(mode):
    model, rover = _storm_rover(35.0, mode=mode)
    _step_until(rover, lambda: rover.charging, limit=5)
    assert not model.dust_shaded(rover.pos)
    assert rover.dust_shaded_charging_steps == 0
    _step_until(rover, lambda: not rover.charging)
    assert rover.battery == model.config.solar_charge_stop  # a full charge in the sun


def test_a_weak_rover_charges_in_the_shade_only_to_get_out():
    model, rover = _storm_rover(12.0)
    rover.step()
    assert rover.charging and rover.pos == (2, 2)
    # Two moves to the sun at the price of a move so far, plus the reserve.
    assert rover.charge_until == pytest.approx(2 * 88.0 / 60 + RESERVE)
    _step_until(rover, lambda: not rover.charging)
    assert rover.battery < model.config.solar_charge_start
    _step_until(rover, lambda: rover.charging, limit=5)
    assert not model.dust_shaded(rover.pos)


def test_without_sunlit_ground_the_rover_searches_before_it_settles():
    # The whole map lies in the shade, as far as the rover can tell.
    _, searching = _storm_rover(35.0, dust_shading_radius=20)
    searching.step()
    assert searching.pos != (2, 2) and not searching.charging

    model, tired = _storm_rover(RESERVE, dust_shading_radius=20)
    tired.step()
    assert tired.pos == (2, 2) and tired.charging
    assert tired.charge_until == model.config.solar_charge_start
    _step_until(tired, lambda: not tired.charging)
    tired.step()
    assert tired.pos != (2, 2)  # searches on with what it has


def test_a_searching_rover_keeps_the_battery_for_the_way_back():
    # Safe ground only at the western edge, in the shade; the rest is sand.
    sand = {(x, y): "LooseSand" for x in range(4, 40) for y in range(5)}
    _, rover = _storm_rover(
        39.0, terrain=sand, width=40, dust_shading_radius=20, sand_stuck_probability=0.0
    )
    _step_until(rover, lambda: rover.charging_trip == "shade")
    assert rover.pos[0] > 4  # had gone out to search
    assert rover.battery > 0.8 * RESERVE
    _step_until(rover, lambda: rover.charging)
    assert rover.pos[0] <= 3
    assert rover.battery > 0.5 * RESERVE


def test_no_turning_back_on_the_way_to_the_sun():
    """On its way the rover may use the reserve: a costly cell does not send
    it back to the shade."""

    model, rover = _storm_rover(24.0)
    rover.step()
    assert rover.charging_trip == "sun"
    rover.battery = RESERVE  # the first cell was costly
    _step_until(rover, lambda: rover.charging, limit=3)
    assert not model.dust_shaded(rover.pos)


def test_the_panels_tell_the_rover_about_a_storm_it_has_not_seen():
    model, rover = _storm_rover(35.0, at=(3, 2), vision_range=1, lidar_range=0)
    rover.step()
    assert (3, 2) in rover.dim_cells
    assert all(cell.terrain_type != "DustStorm" for cell in rover.known_terrain.values())
    _step_until(rover, lambda: rover.charging, limit=6)
    assert not model.dust_shaded(rover.pos)
    assert rover.dust_shaded_charging_steps == 0


def test_the_price_of_a_move_counts_the_charged_energy():
    _, rover = _storm_rover(30.0)
    rover.moves = 100
    rover.energy_charged = 50.0
    assert drain_per_move(rover) == pytest.approx((100.0 + 50.0 - 30.0) / 100)
    rover.moves = 1  # a trap at the very start does not make every move dear
    assert drain_per_move(rover) == pytest.approx(120.0 / 20)


def test_the_reserve_must_fit_below_the_charging_level():
    with pytest.raises(ValueError, match="solar_reserve"):
        SimulationConfig(solar_reserve=41.0).validate()
