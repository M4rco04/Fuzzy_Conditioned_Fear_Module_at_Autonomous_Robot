"""Height composition and bounded ramp paths for procedural gorges."""

from __future__ import annotations

import math
from collections import deque

import numpy as np

from src.environment.gorges import GorgeLayout, hex_cartesian


class GorgeLayoutError(RuntimeError):
    """The layout cannot be finished, e.g. a plateau has no room for a ramp."""


def _find_ramp_path(
    generator,
    role: np.ndarray,
    region_id: np.ndarray,
    foot: tuple[int, int],
    target_length: int,
    direction: tuple[float, float],
    target_region: int | None = None,
    minimum_progress: float | None = None,
) -> list[tuple[int, int]] | None:
    queue = deque([(foot, [foot], None)])
    seen = {foot}
    while queue:
        position, path, active_region = queue.popleft()
        x, y = position
        current_role = int(role[x, y])
        if (
            current_role == 0
            and len(path) >= target_length
            and (target_region is None or active_region == target_region)
        ):
            return path
        for neighbor in generator._neighbours(*position):
            nx, ny = neighbor
            neighbor_role = int(role[nx, ny])
            current_world = hex_cartesian(position, generator.cell_m)
            neighbor_world = hex_cartesian(neighbor, generator.cell_m)
            progress = (
                (neighbor_world[0] - current_world[0]) * direction[0]
                + (neighbor_world[1] - current_world[1]) * direction[1]
            )
            progress_limit = (
                generator.cell_m * math.cos(math.radians(30.0))
                if minimum_progress is None
                else minimum_progress
            )
            if progress < progress_limit:
                continue
            next_region = active_region
            if current_role == 2 or current_role == 1:
                if neighbor_role not in (0, 1):
                    continue
            elif current_role == 0:
                if neighbor_role != 0:
                    continue
                if int(region_id[nx, ny]) != active_region:
                    continue
            else:
                continue
            if neighbor_role == 0:
                next_region = int(region_id[nx, ny])
                if target_region is not None and next_region != target_region:
                    continue
            if neighbor in seen:
                continue
            seen.add(neighbor)
            queue.append((neighbor, [*path, neighbor], next_region))
    return None


def _ramp_paths(
    generator,
    layout: GorgeLayout,
    role: np.ndarray,
    depth_m: float,
) -> tuple[list[list[tuple[int, int]]], int, int]:
    step_limit = generator.cell_m * math.tan(
        math.radians(min(18.0, generator.gorge_ramp_max_slope_deg))
    )
    n_min = max(1, math.ceil(depth_m / step_limit))
    base_range = float(np.ptp(generator.base_elevation)) * 10.0
    needed_edges = math.ceil((depth_m + base_range) / step_limit)
    target_length = min(3 * n_min, max(n_min + 1, needed_edges + 1))

    floor_boundary = [
        (x, y)
        for x in range(generator.width)
        for y in range(generator.height)
        if role[x, y] == 2
        and any(role[nx, ny] == 1 for nx, ny in generator._neighbours(x, y))
    ]
    if not floor_boundary:
        raise GorgeLayoutError("Gorge layout has no floor-to-wall boundary")

    paths: list[list[tuple[int, int]]] = []
    used_feet: set[tuple[int, int]] = set()

    def add_path(
        foot: tuple[int, int],
        direction: tuple[float, float],
        region: int | None = None,
    ) -> None:
        if foot in used_feet:
            return
        path = _find_ramp_path(
            generator,
            role,
            layout.region_id,
            foot,
            target_length,
            direction,
            region,
        )
        if path is None:
            return
        if any(role[x, y] == 3 for x, y in path[1:-1]):
            return
        used_feet.add(foot)
        for x, y in path[1:-1]:
            role[x, y] = 3
        paths.append(path)

    for centerline in layout.centerlines:
        for candidate_index in range(
            0,
            len(centerline),
            max(1, generator.gorge_ramp_spacing),
        ):
            candidate = centerline[candidate_index]
            before = centerline[max(0, candidate_index - 1)]
            after = centerline[min(len(centerline) - 1, candidate_index + 1)]
            before_world = hex_cartesian(before, generator.cell_m)
            after_world = hex_cartesian(after, generator.cell_m)
            tangent = (
                after_world[0] - before_world[0],
                after_world[1] - before_world[1],
            )
            tangent_length = math.hypot(*tangent)
            if tangent_length <= 1e-9:
                continue
            normal = (-tangent[1] / tangent_length, tangent[0] / tangent_length)
            candidate_world = hex_cartesian(candidate, generator.cell_m)
            for side in (-1.0, 1.0):
                direction = (normal[0] * side, normal[1] * side)
                side_feet = [
                    cell
                    for cell in floor_boundary
                    if (
                        (hex_cartesian(cell, generator.cell_m)[0] - candidate_world[0])
                        * direction[0]
                        + (hex_cartesian(cell, generator.cell_m)[1] - candidate_world[1])
                        * direction[1]
                    ) >= -generator.cell_m
                ]
                if not side_feet:
                    continue
                foot = min(
                    side_feet,
                    key=lambda cell: (
                        (cell[0] - candidate[0]) ** 2
                        + (cell[1] - candidate[1]) ** 2,
                        cell,
                    ),
                )
                add_path(foot, direction)

    regions = sorted(
        int(region)
        for region in np.unique(layout.region_id)
        if region > 0
    )
    for region in regions:
        if any(int(layout.region_id[path[-1]]) == region for path in paths):
            continue
        plateau = np.argwhere(layout.region_id == region)
        candidates = sorted(
            floor_boundary,
            key=lambda cell: min(
                (cell[0] - int(x)) ** 2 + (cell[1] - int(y)) ** 2
                for x, y in plateau
            ),
        )
        for foot in candidates:
            previous_count = len(paths)
            foot_world = hex_cartesian(foot, generator.cell_m)
            target_world = min(
                (hex_cartesian((int(x), int(y)), generator.cell_m) for x, y in plateau),
                key=lambda point: math.hypot(
                    point[0] - foot_world[0],
                    point[1] - foot_world[1],
                ),
            )
            dx = target_world[0] - foot_world[0]
            dy = target_world[1] - foot_world[1]
            length = math.hypot(dx, dy) or 1.0
            add_path(foot, (dx / length, dy / length), region)
            if len(paths) > previous_count:
                break

    return paths, n_min, target_length


def _repair_region_ramp(
    generator,
    role: np.ndarray,
    height_m: np.ndarray,
    pinned: set[tuple[int, int]],
    region_id: np.ndarray,
    target_region: int,
    depth_m: float,
    diagnostics: dict[str, int],
) -> list[tuple[int, int]] | None:
    step_limit = generator.cell_m * math.tan(
        math.radians(min(18.0, generator.gorge_ramp_max_slope_deg))
    )
    n_min = max(1, math.ceil(depth_m / step_limit))
    plateau = [
        (int(x), int(y))
        for x, y in np.argwhere(region_id == target_region)
    ]
    floor_boundary = [
        (x, y)
        for x in range(generator.width)
        for y in range(generator.height)
        if role[x, y] == 2
        and any(role[nx, ny] == 1 for nx, ny in generator._neighbours(x, y))
    ]
    if not plateau or not floor_boundary:
        return None

    base_range = float(np.ptp(generator.base_elevation)) * 10.0
    target_length = min(
        3 * n_min,
        max(n_min + 1, math.ceil((depth_m + base_range) / step_limit) + 1),
    )
    max_step = generator.cell_m * math.tan(math.radians(42.0))
    stats = {
        "feet_considered": 0,
        "paths_not_found": 0,
        "paths_too_long": 0,
        "paths_overlap_ramp": 0,
        "paths_too_steep": 0,
        "paths_conflict_with_pinned_cells": 0,
    }
    for foot in sorted(
        floor_boundary,
        key=lambda cell: min(
            (cell[0] - x) ** 2 + (cell[1] - y) ** 2 for x, y in plateau
        ),
    )[:64]:
        stats["feet_considered"] += 1
        foot_world = hex_cartesian(foot, generator.cell_m)
        target_world = min(
            (hex_cartesian(position, generator.cell_m) for position in plateau),
            key=lambda point: math.hypot(
                point[0] - foot_world[0],
                point[1] - foot_world[1],
            ),
        )
        dx = target_world[0] - foot_world[0]
        dy = target_world[1] - foot_world[1]
        direction_length = math.hypot(dx, dy) or 1.0
        path = _find_ramp_path(
            generator,
            role,
            region_id,
            foot,
            target_length,
            (dx / direction_length, dy / direction_length),
            target_region,
            minimum_progress=-generator.cell_m,
        )
        if path is None:
            stats["paths_not_found"] += 1
            continue
        if len(path) > 3 * n_min:
            stats["paths_too_long"] += 1
            continue
        if any(role[x, y] == 3 for x, y in path[1:-1]):
            stats["paths_overlap_ramp"] += 1
            continue
        height_difference = float(height_m[path[-1]] - height_m[foot])
        if (
            height_difference <= 0.0
            or height_difference / (len(path) - 1) > step_limit + 1e-6
        ):
            stats["paths_too_steep"] += 1
            continue
        ramp_cells = set(path)
        step = height_difference / (len(path) - 1)
        compatible = True
        for index, position in enumerate(path):
            ramp_height = float(height_m[foot]) + step * index
            for neighbor in generator._neighbours(*position):
                if neighbor in ramp_cells:
                    continue
                difference = ramp_height - float(height_m[neighbor])
                if difference > max_step + 1e-6 or (
                    neighbor in pinned and difference < -max_step - 1e-6
                ):
                    compatible = False
                    break
            if not compatible:
                break
        if compatible:
            diagnostics.update(stats)
            return path
        stats["paths_conflict_with_pinned_cells"] += 1
    diagnostics.update(stats)
    return None


def compose_gorge_heights(
    generator,
    layout: GorgeLayout,
    base_elevation: np.ndarray,
    requested_depth_m: float,
    wall_thickness: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Build gorge heights in metres and the final terrain slope attributes."""
    role = np.array(layout.base_role, copy=True)
    layout.role = role
    base_m = np.asarray(base_elevation, dtype=np.float64) * 10.0
    floor_positions = [
        (x, y)
        for x in range(generator.width)
        for y in range(generator.height)
        if role[x, y] == 2
    ]
    wall_positions = [
        (x, y)
        for x in range(generator.width)
        for y in range(generator.height)
        if role[x, y] == 1
    ]
    if not floor_positions or not wall_positions:
        raise GorgeLayoutError("Gorge layout must contain floor and wall cells")

    wall_slope = max(30.0, min(42.0, generator.gorge_wall_slope_deg))
    minimum_depth = (wall_thickness + 1) * generator.cell_m * math.tan(
        math.radians(wall_slope)
    )
    base_range = float(np.ptp(base_m))
    depth_m = max(float(requested_depth_m), minimum_depth, 2.0 * base_range)
    wall_step = depth_m / (wall_thickness + 1)
    floor_step = generator.cell_m * math.tan(math.radians(5.0))
    height_m = np.array(base_m, copy=True)

    # Lift the plateau by the selected depth; the floor is a gently varied,
    # damped reference level derived from the lowest unshifted base elevation.
    plateau_lift_m = depth_m
    floor_reference_m = float(base_m.min())
    floor_variation_m = min(
        floor_step * 0.2,
        abs(generator.gorge_depth_variation) * depth_m,
    )
    for x, y in floor_positions:
        wx = x / max(1, generator.width - 1)
        wy = y / max(1, generator.height - 1)
        variation = float(generator.gorge_noise([wx * 0.35, wy * 0.35]))
        height_m[x, y] = floor_reference_m + variation * floor_variation_m
    height_m[role == 0] = base_m[role == 0] + plateau_lift_m

    distance = np.full((generator.width, generator.height), -1, dtype=np.int32)
    queue = deque()
    for position in floor_positions:
        distance[position] = 0
        queue.append(position)
    while queue:
        position = queue.popleft()
        next_distance = int(distance[position]) + 1
        for neighbor in generator._neighbours(*position):
            if role[neighbor] == 1 and distance[neighbor] < 0:
                distance[neighbor] = next_distance
                queue.append(neighbor)
    for x, y in wall_positions:
        layer = max(1, int(distance[x, y]))
        height_m[x, y] = floor_reference_m + layer * wall_step

    layout.ramps = []
    paths, n_min, ramp_path_length = _ramp_paths(
        generator,
        layout,
        role,
        depth_m,
    )
    for path in paths:
        foot_height = float(height_m[path[0]])
        exit_height = float(height_m[path[-1]])
        for index, (x, y) in enumerate(path[1:-1], start=1):
            fraction = index / (len(path) - 1)
            height_m[x, y] = foot_height + (exit_height - foot_height) * fraction
        layout.ramps.append(path)
    floor_positions = [
        (x, y)
        for x in range(generator.width)
        for y in range(generator.height)
        if role[x, y] == 2
    ]
    ramp_positions = {
        (x, y)
        for x in range(generator.width)
        for y in range(generator.height)
        if role[x, y] == 3
    }
    ramp_exits = {path[-1] for path in paths}
    pinned = set(floor_positions) | ramp_positions | ramp_exits
    original_height_m = np.array(height_m, copy=True)
    max_step = generator.cell_m * math.tan(math.radians(42.0))
    max_iterations = 4 * (generator.width + generator.height)
    role_changed_positions: set[tuple[int, int]] = set()
    limiter_flanks: set[tuple[int, int]] = set()
    converged = False

    def run_limiter() -> None:
        nonlocal converged
        for _ in range(max_iterations):
            changed = False
            for x in range(generator.width):
                for y in range(generator.height):
                    position = (x, y)
                    if position in pinned:
                        continue
                    relaxed = min(
                        float(height_m[position]),
                        *(
                            float(height_m[neighbor]) + max_step
                            for neighbor in generator._neighbours(*position)
                        ),
                    )
                    if relaxed + 1e-9 < height_m[position]:
                        height_m[position] = relaxed
                        changed = True
            if not changed:
                converged = True
                return
        raise GorgeLayoutError("Gorge slope limiter did not converge")

    def fix_roles() -> None:
        for x in range(generator.width):
            for y in range(generator.height):
                position = (x, y)
                if role[position] in (2, 3) or position in ramp_exits:
                    continue
                changed_by_limiter = (
                    original_height_m[position] - height_m[position] > 1.0
                )
                if changed_by_limiter:
                    limiter_flanks.add(position)
                downhill = max(
                    (
                        float(height_m[position] - height_m[neighbor])
                        for neighbor in generator._neighbours(*position)
                    ),
                    default=0.0,
                )
                if changed_by_limiter or downhill >= generator.cell_m * math.tan(
                    math.radians(30.0)
                ):
                    if role[position] != 1:
                        role_changed_positions.add(position)
                    role[position] = 1

    def find_regions() -> np.ndarray:
        regions = np.full(
            (generator.width, generator.height), -1, dtype=np.int32
        )
        region = 0
        for x in range(generator.width):
            for y in range(generator.height):
                if role[x, y] != 0 or regions[x, y] >= 0:
                    continue
                region += 1
                regions[x, y] = region
                queue = deque([(x, y)])
                while queue:
                    position = queue.popleft()
                    for neighbor in generator._neighbours(*position):
                        if role[neighbor] == 0 and regions[neighbor] < 0:
                            regions[neighbor] = region
                            queue.append(neighbor)
        return regions

    run_limiter()
    fix_roles()
    region_id = find_regions()
    small_region_wall_cells = 0
    for _ in range(generator.width * generator.height):
        covered_regions = {
            int(region_id[path[-1]])
            for path in paths
            if role[path[-1]] == 0
        }
        missing_regions = sorted(
            int(region)
            for region in np.unique(region_id)
            if region >= 0 and int(region) not in covered_regions
        )
        if not missing_regions:
            break
        region_cells = np.argwhere(region_id == missing_regions[0])
        if len(region_cells) < n_min:
            for x, y in region_cells:
                position = (int(x), int(y))
                role[position] = 1
                role_changed_positions.add(position)
                small_region_wall_cells += 1
            region_id = find_regions()
            continue
        repair_diagnostics: dict[str, int] = {}
        path = _repair_region_ramp(
            generator,
            role,
            height_m,
            pinned,
            region_id,
            missing_regions[0],
            depth_m,
            repair_diagnostics,
        )
        if path is None:
            raise GorgeLayoutError(
                f"Could not add a bounded ramp to plateau region "
                f"{missing_regions[0]}: {repair_diagnostics}"
            )
        foot_height = float(height_m[path[0]])
        exit_height = float(height_m[path[-1]])
        if exit_height <= foot_height:
            raise GorgeLayoutError("Repaired ramp exit must be above its floor foot")
        for index, (x, y) in enumerate(path[1:-1], start=1):
            fraction = index / (len(path) - 1)
            height_m[x, y] = foot_height + (exit_height - foot_height) * fraction
            role[x, y] = 3
            pinned.add((x, y))
            limiter_flanks.discard((x, y))
        paths.append(path)
        layout.ramps.append(path)
        ramp_exits.add(path[-1])
        pinned.add(path[-1])
        run_limiter()
        fix_roles()
        region_id = find_regions()
    else:
        raise GorgeLayoutError("Could not cover every plateau region with a ramp")
    layout.region_id = region_id
    layout.limiter_flanks = limiter_flanks
    ramp_path_indices = {
        position: (path_index, cell_index)
        for path_index, path in enumerate(paths)
        for cell_index, position in enumerate(path)
    }
    role_changes = len(role_changed_positions)

    max_difference = 0.0
    max_edge = None
    for x in range(generator.width):
        for y in range(generator.height):
            for nx, ny in generator._neighbours(x, y):
                difference = abs(float(height_m[x, y] - height_m[nx, ny]))
                if difference > max_difference:
                    max_difference = difference
                    max_edge = ((x, y), (nx, ny))
    if max_difference > max_step + 1e-6:
        edge_ramp_index = ramp_path_indices.get(max_edge[0]) or ramp_path_indices.get(
            max_edge[1]
        )
        edge_path = paths[edge_ramp_index[0]] if edge_ramp_index else None
        raise GorgeLayoutError(
            f"Gorge slope limiter left a {max_difference:.6f} m step "
            f"between {max_edge}: "
            f"heights={height_m[max_edge[0][0], max_edge[0][1]]:.6f},"
            f"{height_m[max_edge[1][0], max_edge[1][1]]:.6f}; "
            f"roles={role[max_edge[0][0], max_edge[0][1]]},"
            f"{role[max_edge[1][0], max_edge[1][1]]}; "
            f"ramp_indices={ramp_path_indices.get(max_edge[0])},"
            f"{ramp_path_indices.get(max_edge[1])}; "
            f"path={edge_path}"
        )

    floor_minimum = min(float(height_m[position]) for position in floor_positions)
    height_shift_m = floor_minimum
    height_m -= height_shift_m
    if height_m.min() < -1e-9:
        raise GorgeLayoutError("Gorge heights must be non-negative after shifting")
    minimum_positions = np.argwhere(np.abs(height_m) <= 1e-9)
    if not any(role[int(x), int(y)] == 2 for x, y in minimum_positions):
        raise GorgeLayoutError("Gorge global minimum must lie on a floor cell")

    slope = np.array(generator._base_slope, copy=True)
    for x in range(generator.width):
        for y in range(generator.height):
            same_role_steps = [
                math.degrees(
                    math.atan(
                        abs(float(height_m[x, y] - height_m[nx, ny]))
                        / generator.cell_m
                    )
                )
                for nx, ny in generator._neighbours(x, y)
                if role[nx, ny] == role[x, y]
            ]
            if role[x, y] == 1:
                slope[x, y] = float(np.clip(max(same_role_steps, default=wall_slope), 30.0, 42.0))
            elif role[x, y] == 2:
                slope[x, y] = float(np.clip(max(same_role_steps, default=2.0), 2.0, 9.5))
            elif role[x, y] == 3:
                slope[x, y] = float(
                    np.clip(
                        max(same_role_steps, default=2.0),
                        2.0,
                        min(18.0, generator.gorge_ramp_max_slope_deg),
                    )
                )

    counts = {
        "plateau": int(np.count_nonzero(role == 0)),
        "wall": int(np.count_nonzero(role == 1)),
        "floor": int(np.count_nonzero(role == 2)),
        "ramp": int(np.count_nonzero(role == 3)),
    }
    report = layout.report
    report.update({
        "enabled": True,
        "depth_m": float(depth_m),
        "depth_used_m": float(depth_m),
        "plateau_lift_m": float(plateau_lift_m),
        "gorge_height_shift_m": float(height_shift_m),
        "applied_wall_thickness": int(wall_thickness),
        "n_min": int(n_min),
        "ramp_path_length_cells": int(ramp_path_length),
        "limiter_role_changes": int(role_changes),
        "small_plateau_regions_reclassified": int(small_region_wall_cells),
        "limiter_role_change_fraction": role_changes / (generator.width * generator.height),
        "limiter_max_neighbor_step_m": float(max_difference),
        "limiter_converged": converged,
        "ramp_count": len(paths),
        "role_counts": counts,
    })
    return height_m, slope
