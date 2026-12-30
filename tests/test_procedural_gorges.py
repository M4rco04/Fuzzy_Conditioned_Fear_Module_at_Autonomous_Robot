"""Procedural gorge generation, height and connectivity tests."""

from __future__ import annotations

import hashlib
import json
import math

import numpy as np
import pytest

from config.config import SimulationConfig
from server.terrain_data import terrain_payload_from_model
from src.environment.gorges import ELEVATION_UNIT_M, hex_cartesian
from src.environment.terrain import SteepSlope
from src.model.model import MarsSimulation


def make_gorge(seed: int = 42, width: int = 50, height: int = 50, **changes):
    config = SimulationConfig(
        width=width,
        height=height,
        num_rovers=0,
        seed=seed,
        map_source="procedural",
        procedural_gorges_enabled=True,
        **changes,
    )
    return MarsSimulation(config)


def test_gorge_determinism_variation_and_disabled_hash():
    a = make_gorge(42)
    b = make_gorge(42)
    c = make_gorge(43)
    assert a._procedural_generator.gorge_report == b._procedural_generator.gorge_report
    assert any(
        type(a.terrain_at(position)).__name__
        != type(c.terrain_at(position)).__name__
        for position in a._terrain_by_pos
    )

    base = SimulationConfig(seed=42, map_source="procedural")
    restored = SimulationConfig.from_dict(base.to_dict())
    assert restored.config_hash() == base.config_hash()


@pytest.mark.parametrize(
    ("size", "seed", "extent"),
    [(20, 0, "full"), (50, 17, "full"), (50, 29, "partial"), (50, 34, "full")],
)
def test_a_layout_that_cannot_be_finished_is_replaced_by_the_next_one(size, seed, extent):
    first, second = (
        make_gorge(seed, size, size, procedural_gorge_extent=extent)._procedural_generator
        for _ in range(2)
    )
    assert first.gorge_report["layout_attempts"] > 1
    assert np.array_equal(first.final_height_m, second.final_height_m)
    assert np.array_equal(first.gorge_layout.role, second.gorge_layout.role)


def test_disabled_procedural_output_matches_pre_gorge_baseline():
    config = SimulationConfig(
        width=50,
        height=50,
        num_rovers=0,
        seed=13,
        map_source="procedural",
    )
    model = MarsSimulation(config)
    elevation = np.asarray([
        [model.terrain_at((x, y)).elevation for y in range(50)]
        for x in range(50)
    ], dtype=np.float64)
    slope = np.asarray([
        [model.terrain_at((x, y)).slope for y in range(50)]
        for x in range(50)
    ], dtype=np.float64)
    terrain_types = [
        [type(model.terrain_at((x, y))).__name__ for y in range(50)]
        for x in range(50)
    ]

    # Covers every setting outside the gorges, so a new setting changes it. Recorded
    # again when the meteor and conditioned-fear settings were merged, and when the
    # impact field, the unconditioned response to a shower and the charging reserve
    # came, when the impact field grew to 3 cells, and when storms, rockfalls, edge
    # collapses and the set chance of a fall on a steep slope came (the innate
    # response renamed the unconditioned response), when the learning rate of
    # conditioned fear rose to one-trial learning (0.35 -> 0.75), and when rocks
    # came to fall only at the bottom of a gorge (0.005 -> 0.02 per step there,
    # gorge width and wall length), and when strong fears of the terrain came to
    # fade slower (fear_persistence 0.8), and when the unconditioned_response
    # setting went (only conditioned fear triggers the flight; the map itself
    # stayed the same).
    assert config.config_hash() == "542ca89716ce28f0"
    assert hashlib.sha256(elevation.tobytes()).hexdigest() == (
        "c2f119f94a569a0c361b44f12e74331ae699d879f0ae5ed7cb3ce84ad71f11df"
    )
    assert hashlib.sha256(slope.tobytes()).hexdigest() == (
        "87da6242ca33664a2acebdd5f2add309815099f060af94712cd9ff9cd25c6703"
    )
    terrain_type_json = json.dumps(terrain_types, separators=(",", ":"))
    assert hashlib.sha256(terrain_type_json.encode()).hexdigest() == (
        "96ae738e26381db27238aa14e62eda5d74792da353904bd742dfbb4d8abc93e6"
    )


@pytest.mark.parametrize("extent", ["full", "partial"])
def test_gorge_layout_roles_and_connectivity(extent):
    model = make_gorge(42, procedural_gorge_extent=extent)
    generator = model._procedural_generator
    layout = generator.gorge_layout
    role_counts = layout.report["role_counts"]
    assert role_counts["floor"] > 0
    assert role_counts["wall"] > 0
    assert role_counts["ramp"] > 0
    assert layout.report["area_fraction"] <= 0.35

    traversable = {
        position
        for position, patch in model._terrain_by_pos.items()
        if patch.traversable
    }
    for position in floor_positions(layout):
        assert position in traversable

    for x in range(model.grid.width):
        for y in range(model.grid.height):
            patch = model.terrain_at((x, y))
            role = int(layout.role[x, y])
            if role == 1:
                assert isinstance(patch, SteepSlope)
                assert 30.0 <= patch.slope <= 42.0
            if role == 3:
                assert type(patch).__name__ == "SafeRegolith"
                assert patch.traversable

    report = generator.gorge_report
    assert all(report["checks"].values())


def floor_positions(layout):
    positions = set()
    for x in range(layout.role.shape[0]):
        for y in range(layout.role.shape[1]):
            if layout.role[x, y] == 2:
                positions.add((x, y))
    return positions


def test_hex_cartesian_neighbours_have_one_distance():
    d = 50.0
    center = (10, 10)
    offsets = (
        (-1, 0),
        (1, 0),
        (0, -1),
        (0, 1),
        (-1, 1),
        (1, 1),
    )
    centre_xy = hex_cartesian(center, d)
    for dx, dy in offsets:
        neighbor_xy = hex_cartesian((center[0] + dx, center[1] + dy), d)
        distance = math.hypot(
            neighbor_xy[0] - centre_xy[0],
            neighbor_xy[1] - centre_xy[1],
        )
        assert distance == pytest.approx(d)


def test_gorge_height_depth_and_slopes():
    model = make_gorge(42)
    generator = model._procedural_generator
    layout = generator.gorge_layout
    floor = floor_positions(layout)
    walls = [
        (x, y)
        for x in range(layout.role.shape[0])
        for y in range(layout.role.shape[1])
        if layout.role[x, y] == 1
    ]
    plateau = [
        (x, y)
        for x in range(layout.role.shape[0])
        for y in range(layout.role.shape[1])
        if layout.role[x, y] == 0
    ]
    plateau_mean = np.mean([
        model.terrain_at(position).elevation
        for position in plateau
    ])
    floor_mean = np.mean([
        model.terrain_at(position).elevation
        for position in floor
    ])
    depth = (plateau_mean - floor_mean) * ELEVATION_UNIT_M
    assert depth >= 0.9 * generator.gorge_report["depth_m"]
    assert walls


@pytest.mark.parametrize("depth_m", [0.0, 10.0])
def test_gorge_depth_validation(depth_m):
    with pytest.raises(ValueError):
        make_gorge(42, procedural_gorge_depth_m=depth_m)


def test_gorge_small_map_validation():
    with pytest.raises(ValueError):
        SimulationConfig(
            width=15,
            height=15,
            num_rovers=0,
            map_source="procedural",
            procedural_gorges_enabled=True,
        ).validate()


def test_gorge_large_depth_increases_wall_thickness():
    model = make_gorge(
        42,
        procedural_gorge_depth_m=180.0,
    )
    report = model._procedural_generator.gorge_report
    assert report["applied_wall_thickness"] >= 2


@pytest.mark.parametrize(
    ("size", "seed", "extent", "wall_thickness"),
    [
        (20, 0, "full", 1),
        (20, 1, "partial", 2),
        (50, 2, "full", 2),
        (50, 3, "partial", 1),
    ],
)
def test_gorge_dimensions_and_wall_thickness(size, seed, extent, wall_thickness):
    model = make_gorge(
        seed,
        width=size,
        height=size,
        procedural_gorge_extent=extent,
        procedural_gorge_wall_thickness=wall_thickness,
    )
    generator = model._procedural_generator
    heights = generator.final_height_m
    roles = generator.gorge_layout.role

    assert heights.shape == (size, size)
    assert heights.min() == pytest.approx(0.0, abs=1e-9)
    assert generator.gorge_report["applied_wall_thickness"] >= wall_thickness
    assert all(generator.gorge_report["checks"].values())
    assert heights[roles == 0].min() - heights[roles == 2].max() >= (
        0.5 * generator.gorge_report["depth_used_m"]
    )
    for x in range(size):
        for y in range(size):
            for nx, ny in generator._neighbours(x, y):
                assert abs(heights[x, y] - heights[nx, ny]) <= (
                    generator.cell_m * math.tan(math.radians(42.0)) + 1e-6
                )


def test_gorge_payload_contains_metre_heights_and_roles():
    model = make_gorge(42)
    payload = terrain_payload_from_model(model)
    assert payload["elevation_unit_m"] == ELEVATION_UNIT_M
    assert len(payload["gorge_role"]) == payload["width"] * payload["height"]
    assert all("elevation_m" in cell for cell in payload["cells"])
    assert all("height_m" in cell for cell in payload["cells"])
    assert all(
        cell["height_m"] == pytest.approx(cell["elevation_m"])
        for cell in payload["cells"]
    )
    assert payload["height_min_m"] == 0.0
    assert payload["view_metres_per_unit"] == 20.0
    assert payload["cell_m"] == 50.0


def test_non_gorge_payload_keeps_its_existing_shape():
    model = MarsSimulation(
        SimulationConfig(
            width=16,
            height=16,
            num_rovers=0,
            seed=42,
            map_source="procedural",
        )
    )
    payload = terrain_payload_from_model(model)

    assert set(payload) == {"width", "height", "cells", "shelters"}
    assert set(payload["cells"][0]) == {
        "x",
        "y",
        "type",
        "color",
        "elevation",
        "elevation_m",
        "slope",
    }


def test_fixed_gorge_height_reference_and_neighbor_steps():
    model = make_gorge(7)
    generator = model._procedural_generator
    layout = generator.gorge_layout
    heights = generator.final_height_m
    assert heights.min() == pytest.approx(0.0, abs=1e-9)
    floor_positions = [
        (x, y)
        for x in range(50)
        for y in range(50)
        if layout.role[x, y] == 2
    ]
    plateau_positions = [
        (x, y)
        for x in range(50)
        for y in range(50)
        if layout.role[x, y] == 0
    ]
    assert any(
        layout.role[int(position[0]), int(position[1])] == 2
        for position in np.argwhere(np.abs(heights) <= 1e-9)
    )
    min_plateau = min(heights[position] for position in plateau_positions)
    max_floor = max(heights[position] for position in floor_positions)
    depth_used = generator.gorge_report["depth_used_m"]
    assert min_plateau - max_floor >= 0.5 * depth_used

    d = generator.cell_m
    max_step = d * math.tan(math.radians(42.0))
    for x in range(50):
        for y in range(50):
            for nx, ny in generator._neighbours(x, y):
                assert abs(heights[x, y] - heights[nx, ny]) <= max_step + 1e-6


def test_fixed_gorge_ramps_are_bounded_and_monotone():
    model = make_gorge(7)
    generator = model._procedural_generator
    layout = generator.gorge_layout
    heights = generator.final_height_m
    d = generator.cell_m
    depth_m = generator.gorge_report["depth_used_m"]
    ramp_limit = min(18.0, generator.gorge_ramp_max_slope_deg)
    n_min = max(
        1,
        math.ceil(
            depth_m
            / (d * math.tan(math.radians(ramp_limit)))
        ),
    )
    max_ramp_step = d * math.tan(math.radians(ramp_limit))

    assert layout.ramps
    for path in layout.ramps:
        assert n_min <= len(path) <= 3 * n_min
        values = [heights[x, y] for x, y in path]
        assert all(
            values[index + 1] > values[index]
            for index in range(len(values) - 1)
        )
        assert all(
            abs(values[index + 1] - values[index]) <= max_ramp_step + 1e-6
            for index in range(len(values) - 1)
        )


@pytest.mark.parametrize(
    ("seed", "extent"),
    [
        (seed, extent)
        for seed in range(20)
        for extent in ("full", "partial")
    ],
)
def test_gorge_floor_edges_and_ramp_landings(seed, extent):
    model = make_gorge(seed, procedural_gorge_extent=extent)
    generator = model._procedural_generator
    layout = generator.gorge_layout
    heights = generator.final_height_m
    roles = layout.role

    assert heights.min() == pytest.approx(0.0, abs=1e-9)
    assert np.all(heights >= -1e-9)
    assert any(
        roles[int(x), int(y)] == 2
        for x, y in np.argwhere(np.abs(heights) <= 1e-9)
    )
    floor = heights[roles == 2]
    plateau = heights[roles == 0]
    depth_m = generator.gorge_report["depth_used_m"]
    assert plateau.min() - floor.max() >= 0.5 * depth_m

    floor_slope_limit = math.tan(math.radians(5.0))
    neighbor_step_limit = generator.cell_m * math.tan(math.radians(42.0))
    max_neighbor_step = 0.0
    structural_wall_edges = 0
    for position in layout.limiter_flanks:
        assert roles[position] == 1
        assert isinstance(model.terrain_at(position), SteepSlope)
    for x in range(model.grid.width):
        for y in range(model.grid.height):
            for nx, ny in generator._neighbours(x, y):
                position = (x, y)
                neighbor = (nx, ny)
                max_neighbor_step = max(
                    max_neighbor_step,
                    abs(heights[x, y] - heights[nx, ny]),
                )
                base_roles = {
                    int(layout.base_role[position]),
                    int(layout.base_role[neighbor]),
                }
                if (
                    base_roles in ({0, 1}, {1, 2})
                    and position not in layout.limiter_flanks
                    and neighbor not in layout.limiter_flanks
                    and roles[position] != 3
                    and roles[neighbor] != 3
                ):
                    if base_roles == {0, 1}:
                        plateau = (
                            position
                            if layout.base_role[position] == 0
                            else neighbor
                        )
                        wall = neighbor if plateau == position else position
                        assert heights[plateau] > heights[wall]
                    else:
                        floor = (
                            position
                            if layout.base_role[position] == 2
                            else neighbor
                        )
                        wall = neighbor if floor == position else position
                        assert heights[wall] > heights[floor]
                    edge_slope = math.degrees(
                        math.atan(
                            abs(heights[position] - heights[neighbor])
                            / generator.cell_m
                        )
                    )
                    assert 30.0 <= edge_slope <= 42.0 + 1e-6
                    structural_wall_edges += 1
                if roles[x, y] == 1:
                    assert isinstance(model.terrain_at((x, y)), SteepSlope)
                if roles[x, y] != 2:
                    continue
                if roles[nx, ny] == 2:
                    assert abs(heights[x, y] - heights[nx, ny]) <= (
                        generator.cell_m * floor_slope_limit + 1e-6
                    )
    assert max_neighbor_step <= neighbor_step_limit + 1e-6
    assert structural_wall_edges > 0

    ramp_limit = min(18.0, generator.gorge_ramp_max_slope_deg)
    n_min = math.ceil(
        depth_m
        / (generator.cell_m * math.tan(math.radians(ramp_limit)))
    )
    max_ramp_step = generator.cell_m * math.tan(math.radians(ramp_limit))
    ramped_regions = set()
    for path in layout.ramps:
        assert n_min <= len(path) <= 3 * n_min
        assert roles[path[0]] == 2
        assert roles[path[-1]] == 0
        assert path[0] in generator._neighbours(*path[1])
        assert path[-1] in generator._neighbours(*path[-2])
        assert roles[path[1]] == 3
        assert roles[path[-2]] == 3
        assert any(
            abs(heights[path[0]] - heights[position]) <= 1e-9
            for position in generator._neighbours(*path[1])
            if roles[position] == 2
        )
        values = [heights[position] for position in path]
        assert all(
            values[index + 1] > values[index]
            for index in range(len(values) - 1)
        )
        assert all(
            values[index + 1] - values[index] <= max_ramp_step + 1e-6
            for index in range(len(values) - 1)
        )
        assert all(
            type(model.terrain_at(position)).__name__ == "SafeRegolith"
            for position in path[1:-1]
        )
        ramped_regions.add(int(layout.region_id[path[-1]]))

    plateau_regions = {
        int(region)
        for region in np.unique(layout.region_id)
        if region > 0
    }
    assert plateau_regions <= ramped_regions
    assert all(generator.gorge_report["checks"].values())
