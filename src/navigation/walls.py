"""Getting away from steep walls: the response to rocks and breaking edges.

Rocks fall onto the foot of a steep wall and an edge breaks off at its rim,
so the place to be when the ground trembles or tilts is away from the walls.
The rover looks for it in the terrain it knows: the nearest known cell with
no known steep slope within ``clearance`` cells (``relief.wall_distance``).
The reflex is triggered by the conditioned fear of the tremor or the tilt, not
by the rocks or the breaking edge alone.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from typing import Any

from src.environment.relief import wall_distance
from src.model.types import Position, squeezed


def _neighbours(model: Any) -> Callable[[Position], list[Position]]:
    def get(position: Position) -> list[Position]:
        return list(model.grid.get_neighborhood(tuple(position), include_center=False, radius=1))

    return get


def clear_of_walls(rover: Any, position: Position, clearance: int) -> bool:
    """No steep slope the rover knows lies within ``clearance`` cells."""

    known = rover.known_terrain
    return (
        wall_distance(tuple(position), known.get, _neighbours(rover.model), int(clearance))
        is None
    )


def path_away_from_walls(
    rover: Any,
    clearance: int,
    radius: int,
    passable: Callable[[Any], bool] | None = None,
) -> list[Position] | None:
    """Shortest drivable path over known cells to the nearest known cell clear
    of the walls (``[start]`` when the rover already stands on one), or None
    when there is none within ``radius`` moves. ``passable(info)`` can exclude
    known cells (feared ground) from the path and as its end."""

    model = rover.model
    start = tuple(rover.pos)
    if clear_of_walls(rover, start, clearance):
        return [start]
    neighbours = _neighbours(model)
    parents: dict[Position, Position | None] = {start: None}
    queue: deque[tuple[Position, int]] = deque([(start, 0)])
    while queue:
        cell, depth = queue.popleft()
        if depth >= radius:
            continue
        for nxt in neighbours(cell):
            if nxt in parents:
                continue
            info = rover.known_terrain.get(nxt)
            if info is None or not getattr(info, "traversable", False):
                continue
            if squeezed(cell, nxt, model.is_boulder):
                continue
            if passable is not None and not passable(info):
                continue
            parents[nxt] = cell
            if clear_of_walls(rover, nxt, clearance):
                path = [nxt]
                while parents[path[-1]] is not None:
                    path.append(parents[path[-1]])  # type: ignore[arg-type]
                return list(reversed(path))
            queue.append((nxt, depth + 1))
    return None


__all__ = ["clear_of_walls", "path_away_from_walls"]
