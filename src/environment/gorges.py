"""Pure procedural gorge layout helpers for the procedural terrain generator."""

from __future__ import annotations

import math
import random
from collections import deque
from dataclasses import dataclass, field

import numpy as np

from src.model.types import cube_coordinates

ELEVATION_UNIT_M = 10.0


@dataclass(frozen=True)
class GorgeParams:
    extent: str = "full"
    length_fraction: float = 0.6
    trunk_count: int = 1
    meander: float = 0.5
    branch_probability: float = 0.5
    max_branch_depth: int = 2
    trunk_width: int = 3
    branch_width: int = 2
    wall_thickness: int = 1
    min_separation: int = 3
    max_area_fraction: float = 0.35
    ramp_spacing: int = 14
    ramp_width: int = 2
    ramp_geometry: str = "gradual"


@dataclass
class GorgeLayout:
    role: np.ndarray
    base_role: np.ndarray
    region_id: np.ndarray
    centerlines: list[list[tuple[int, int]]]
    widths: dict[int, int]
    edges: list[tuple[list[tuple[int, int]], int]]
    junctions: list[tuple[int, int]]
    ramps: list[list[tuple[int, int]]]
    branch_count: int
    branches: list[tuple[int, int, int]]
    report: dict
    limiter_flanks: set[tuple[int, int]] = field(default_factory=set)


def neighbour_offsets(position: tuple[int, int]) -> tuple[tuple[int, int], ...]:
    x, _ = position
    if x & 1:
        return ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (1, -1))
    return ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, 1), (1, 1))


def neighbours(
    position: tuple[int, int],
    width: int,
    height: int,
) -> list[tuple[int, int]]:
    x, y = position
    return [
        (x + dx, y + dy)
        for dx, dy in neighbour_offsets(position)
        if 0 <= x + dx < width and 0 <= y + dy < height
    ]


def hex_cartesian(position: tuple[int, int], d: float) -> tuple[float, float]:
    q, r, _ = cube_coordinates(position)
    return (
        d * (q + r / 2.0),
        d * math.sqrt(3.0) / 2.0 * r,
    )


def floor_cells_for_centerline(
    width: int,
    height: int,
    centerline: list[tuple[int, int]],
    floor_width: int,
    d: float,
) -> set[tuple[int, int]]:
    if not centerline:
        return set()
    radius = max(d * 0.5, d * floor_width / 2.0)
    points = [hex_cartesian(p, d) for p in centerline]
    floor: set[tuple[int, int]] = set()
    for x in range(width):
        for y in range(height):
            point = hex_cartesian((x, y), d)
            if any(
                math.hypot(point[0] - cx, point[1] - cy) <= radius
                for cx, cy in points
            ):
                floor.add((x, y))
    return floor


def _dilate(
    floor: set[tuple[int, int]],
    width: int,
    height: int,
    layers: int,
) -> set[tuple[int, int]]:
    current = set(floor)
    for _ in range(layers):
        next_layer = set(current)
        for position in current:
            next_layer.update(neighbours(position, width, height))
        current = next_layer
    return current - floor


def _components(
    positions: set[tuple[int, int]],
    width: int,
    height: int,
) -> list[set[tuple[int, int]]]:
    unseen = set(positions)
    result: list[set[tuple[int, int]]] = []
    while unseen:
        start = next(iter(unseen))
        component = {start}
        queue = deque([start])
        unseen.remove(start)
        while queue:
            position = queue.popleft()
            for neighbor in neighbours(position, width, height):
                if neighbor in unseen:
                    unseen.remove(neighbor)
                    component.add(neighbor)
                    queue.append(neighbor)
        result.append(component)
    return result


def _meandering_centerline(
    width: int,
    height: int,
    params: GorgeParams,
    rng: random.Random,
    noise,
    orientation: str | None = None,
) -> list[tuple[int, int]]:
    orientation = orientation or rng.choice(("horizontal", "vertical", "diagonal"))
    length_fraction = params.length_fraction if params.extent == "partial" else 1.0
    larger = max(width, height)
    target = max(8, round(larger * length_fraction))

    if orientation == "horizontal":
        y = rng.randint(max(4, height // 4), max(4, 3 * height // 4))
        points = [(0, y)] if params.extent == "full" else [(rng.randint(0, max(0, width // 4)), y)]
        heading = 0.0
    elif orientation == "vertical":
        x = rng.randint(max(4, width // 4), max(4, 3 * width // 4))
        points = [(x, 0)] if params.extent == "full" else [(x, rng.randint(0, max(0, height // 4)))]
        heading = math.pi / 2
    else:
        if width >= height:
            points = [(0, rng.randint(2, max(2, height // 3)))]
            heading = math.atan2(height / 2.0, width)
        else:
            points = [(rng.randint(2, max(2, width // 3)), 0)]
            heading = math.atan2(height, width / 2.0)

    step_count = target if params.extent == "partial" else larger
    for index in range(step_count):
        progress = (index + 1) / max(1, step_count)
        noise_value = noise([progress, points[-1][0] / max(1, width)])
        heading += params.meander * 0.18 * noise_value
        heading += params.meander * rng.uniform(-0.14, 0.14)
        dx = math.cos(heading)
        dy = math.sin(heading)

        if orientation == "horizontal":
            dx = max(dx, 0.25)
        elif orientation == "vertical":
            dy = max(dy, 0.25)

        cx, cy = points[-1]
        nx = round(cx + dx)
        ny = round(cy + dy)
        nx = max(0, min(width - 1, nx))
        ny = max(0, min(height - 1, ny))
        if (nx, ny) != points[-1]:
            points.append((nx, ny))
        if params.extent == "full":
            if orientation == "horizontal" and nx >= width - 1:
                break
            if orientation == "vertical" and ny >= height - 1:
                break
            if orientation == "diagonal" and (nx >= width - 1 or ny >= height - 1):
                break

    if params.extent == "full":
        cx, cy = points[-1]
        if orientation == "horizontal" and cx < width - 1:
            points.append((width - 1, cy))
        elif orientation == "vertical" and cy < height - 1:
            points.append((cx, height - 1))
    return points


def _branch_centerline(
    width: int,
    height: int,
    parent: list[tuple[int, int]],
    depth: int,
    params: GorgeParams,
    rng: random.Random,
    noise,
) -> tuple[list[tuple[int, int]], tuple[int, int] | None]:
    if len(parent) < 5:
        return [], None
    index = rng.randint(max(2, len(parent) // 4), min(len(parent) - 2, 3 * len(parent) // 4))
    start = parent[index]
    before = parent[max(0, index - 1)]
    after = parent[min(len(parent) - 1, index + 1)]
    base_angle = math.atan2(after[1] - before[1], after[0] - before[0])
    angle = base_angle + rng.choice((-1, 1)) * math.radians(rng.uniform(30, 70))
    branch_length = rng.uniform(0.25, 0.60) * len(parent)
    points = [start]
    for step in range(max(3, round(branch_length))):
        progress = (step + 1) / max(1, branch_length)
        angle += rng.uniform(-0.10, 0.10) * params.meander
        angle += 0.06 * params.meander * float(noise([progress, depth / 4.0]))
        cx, cy = points[-1]
        nx = round(cx + math.cos(angle))
        ny = round(cy + math.sin(angle))
        nx = max(0, min(width - 1, nx))
        ny = max(0, min(height - 1, ny))
        if (
            0 <= nx < width
            and 0 <= ny < height
            and (nx, ny) != points[-1]
        ):
            points.append((nx, ny))
    return points, start


def build_gorge_layout(
    width: int,
    height: int,
    params: GorgeParams,
    rng: random.Random,
    neighbours,
    noise,
    d: float = 50.0,
) -> GorgeLayout:
    """Build a deterministic, loop-free gorge floor/wall/plateau layout."""
    if width < 16 or height < 16:
        raise ValueError("Gorge generation requires a map at least 16x16 cells")

    role = np.zeros((width, height), dtype=np.int8)
    region_id = np.full((width, height), -1, dtype=np.int32)
    centerlines: list[list[tuple[int, int]]] = []
    edges: list[tuple[list[tuple[int, int]], int]] = []
    junctions: list[tuple[int, int]] = []
    branches: list[tuple[int, int, int]] = []
    all_floor: set[tuple[int, int]] = set()

    for trunk_index in range(params.trunk_count):
        centerline = _meandering_centerline(width, height, params, rng, noise)
        if not centerline:
            continue
        centerlines.append(centerline)
        edges.append((centerline, params.trunk_width))
        trunk_floor = floor_cells_for_centerline(
            width, height, centerline, params.trunk_width, d
        )
        all_floor.update(trunk_floor)

    branch_count = 0

    def add_branches(parent: list[tuple[int, int]], depth: int) -> None:
        nonlocal branch_count
        if depth > params.max_branch_depth:
            return
        if rng.random() >= params.branch_probability * (0.6 ** depth):
            return
        branch, junction = _branch_centerline(
            width,
            height,
            parent,
            depth,
            params,
            rng,
            noise,
        )
        if not branch:
            return
        branch = [
            (max(0, min(width - 1, x)), max(0, min(height - 1, y)))
            for x, y in branch
        ]
        branch_floor = floor_cells_for_centerline(
            width, height, branch, max(1, params.branch_width - depth), d
        )
        branch_floor.update(
            branch_floor
        )
        allowed_wall = _dilate(branch_floor, width, height, params.wall_thickness)
        overlap = (all_floor | allowed_wall) & branch_floor
        if overlap and junction is not None:
            overlap.discard(junction)
        if len(branch_floor) / (width * height) + len(all_floor) / (width * height) > params.max_area_fraction:
            return
        all_floor.update(branch_floor)
        centerlines.append(branch)
        edges.append((branch, max(1, params.branch_width - depth)))
        if junction is not None:
            junctions.append(junction)
        branches.append((branch_count, depth, len(branch)))
        branch_count += 1
        add_branches(branch, depth + 1)

    for centerline in centerlines:
        add_branches(centerline, 1)

    floor_components = _components(all_floor, width, height)
    if len(floor_components) > 1:
        main_component = max(floor_components, key=len)
        for component in floor_components:
            if component is main_component:
                continue
            first = next(iter(main_component))
            second = min(
                component,
                key=lambda position: math.hypot(
                    position[0] - first[0],
                    position[1] - first[1],
                ),
            )
            steps = max(
                abs(second[0] - first[0]),
                abs(second[1] - first[1]),
                1,
            )
            for step in range(steps + 1):
                fraction = step / steps
                x = round(first[0] + (second[0] - first[0]) * fraction)
                y = round(first[1] + (second[1] - first[1]) * fraction)
                all_floor.add((x, y))

    for floor in all_floor:
        role[floor] = 2

    wall = set()
    for floor_position in all_floor:
        for neighbor in neighbours(floor_position, width, height):
            if neighbor not in all_floor:
                wall.add(neighbor)
    for _ in range(max(0, params.wall_thickness - 1)):
        next_wall = set(wall)
        for position in wall:
            for neighbor in neighbours(position, width, height):
                if neighbor not in all_floor:
                    next_wall.add(neighbor)
        wall = next_wall
    wall.difference_update(all_floor)
    for position in wall:
        role[position] = 1

    plateau_positions = {
        (x, y)
        for x in range(width)
        for y in range(height)
        if role[x, y] == 0
    }
    plateau_components = _components(plateau_positions, width, height)
    for component in plateau_components:
        if len(component) < 8:
            for position in component:
                role[position] = 1

    plateau_positions = {
        (x, y)
        for x in range(width)
        for y in range(height)
        if role[x, y] == 0
    }
    region_components = _components(plateau_positions, width, height)
    for region_index, component in enumerate(region_components, start=1):
        for position in component:
            region_id[position] = region_index

    base_role = role.copy()
    ramps: list[list[tuple[int, int]]] = []

    report = {
        "branch_count": branch_count,
        "ramp_count": len(ramps),
        "role_counts": {
            "plateau": int(np.count_nonzero(role == 0)),
            "wall": int(np.count_nonzero(role == 1)),
            "floor": int(np.count_nonzero(role == 2)),
            "ramp": int(np.count_nonzero(role == 3)),
        },
        "area_fraction": float(
            (np.count_nonzero(role == 1) + np.count_nonzero(role == 2))
            / (width * height)
        ),
    }
    return GorgeLayout(
        role=role,
        base_role=base_role,
        region_id=region_id,
        centerlines=centerlines,
        widths={index: edge[1] for index, edge in enumerate(edges)},
        edges=edges,
        junctions=junctions,
        ramps=ramps,
        branch_count=branch_count,
        branches=branches,
        report=report,
    )


__all__ = [
    "ELEVATION_UNIT_M",
    "GorgeLayout",
    "GorgeParams",
    "build_gorge_layout",
    "hex_cartesian",
    "neighbours",
]
