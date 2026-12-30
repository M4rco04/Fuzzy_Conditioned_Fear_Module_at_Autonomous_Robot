"""Where rocks fall and where edges break: gorges, and the rim of steep walls.

A steep wall is a cell of steep slope. Rocks come down in a gorge: from its
walls onto its floor. The bottom of a gorge (``gorge_floor_cells``) is a
traversable cell with a wall higher than it on both sides, along one of the
three axes of the hex grid; a wall there is a connected stretch of steep
slope (``long_walls``), not a lone steep block or the slip face of a dune.
The rocks land on the foot of the gorge walls: the cells of the floor within
``runout`` cells of a wall cell that lie lower than it (``wall_foot_cells``;
rock avalanche, ``RockfallConfig``). The rim is the top edge: the
traversable cells next to a wall cell that lie higher than it, where the edge
can break off (edge collapse, ``CollapseConfig``).

On the real maps the relief is synthetic and a steep-slope cell lies higher
than all its neighbours, so no cell is higher than a wall: there every
traversable neighbour of a wall counts as its rim (and lies at its foot).
The gorges there are the dry ravines of the Atacama and the small craters of
Mars, whose walls stand around a sandy floor.

A rover does not know these zones. What it can tell from the terrain it has
seen is how far a cell lies from a known wall (``wall_distance``); its
reaction to a tremor or a tilt is to get away from the walls.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Iterable
from typing import Any

from src.environment.terrain import TerrainType
from src.model.types import Position, cube_coordinates, from_cube

TerrainLookup = Callable[[Position], Any]
Neighbours = Callable[[Position], list[Position]]


def is_wall(info: Any) -> bool:
    """A steep slope (a terrain patch or what a rover knows of a cell)."""

    value = getattr(info, "terrain_type", None)
    if value is None:
        return False
    return TerrainType(value) == TerrainType.STEEP_SLOPE


def _traversable(info: Any) -> bool:
    return info is not None and bool(getattr(info, "traversable", False))


def _within(start: Position, radius: int, neighbours: Neighbours) -> list[Position]:
    """Cells within ``radius`` moves of ``start`` (without it)."""

    seen = {start}
    found: list[Position] = []
    frontier = [start]
    for _ in range(radius):
        nxt: list[Position] = []
        for cell in frontier:
            for other in neighbours(cell):
                if other not in seen:
                    seen.add(other)
                    found.append(other)
                    nxt.append(other)
        frontier = nxt
    return found


def wall_foot_cells(
    cells: Iterable[Position],
    terrain_at: TerrainLookup,
    neighbours: Neighbours,
    runout: int = 1,
) -> set[Position]:
    """Traversable cells within ``runout`` of a wall cell and lower than it."""

    foot: set[Position] = set()
    for wall in cells:
        info = terrain_at(wall)
        if not is_wall(info):
            continue
        height = float(info.elevation)
        for cell in _within(wall, max(1, int(runout)), neighbours):
            other = terrain_at(cell)
            if _traversable(other) and not is_wall(other) and float(other.elevation) < height:
                foot.add(cell)
    return foot


def rim_cells(
    cells: Iterable[Position],
    terrain_at: TerrainLookup,
    neighbours: Neighbours,
) -> set[Position]:
    """Traversable cells next to a wall cell and higher than it (the edge).

    When no cell lies higher than a wall (synthetic relief of the real maps),
    every traversable neighbour of a wall is its rim.
    """

    rim: set[Position] = set()
    beside: set[Position] = set()
    for wall in cells:
        info = terrain_at(wall)
        if not is_wall(info):
            continue
        height = float(info.elevation)
        for cell in neighbours(wall):
            other = terrain_at(cell)
            if not _traversable(other) or is_wall(other):
                continue
            beside.add(cell)
            if float(other.elevation) > height:
                rim.add(cell)
    return rim or beside


# The three axes of the hex grid, as steps of the cube coordinates (q, r).
HEX_AXES = ((1, 0), (0, 1), (1, -1))


def long_walls(
    cells: Iterable[Position],
    terrain_at: TerrainLookup,
    neighbours: Neighbours,
    min_cells: int,
) -> set[Position]:
    """Steep-slope cells in connected stretches of at least ``min_cells``:
    the walls of gorges and craters. A smaller cluster is a rock (a lone
    steep block, the slip face of a dune): nothing falls from it."""

    seen: set[Position] = set()
    walls: set[Position] = set()
    for start in cells:
        if start in seen or not is_wall(terrain_at(start)):
            continue
        seen.add(start)
        stretch = [start]
        stack = [start]
        while stack:
            cell = stack.pop()
            for other in neighbours(cell):
                if other not in seen and is_wall(terrain_at(other)):
                    seen.add(other)
                    stretch.append(other)
                    stack.append(other)
        if len(stretch) >= max(1, int(min_cells)):
            walls.update(stretch)
    return walls


def _wall_rises(
    start: Position,
    axis: tuple[int, int],
    height: float,
    walls: set[Position],
    terrain_at: TerrainLookup,
    width: int,
) -> bool:
    """Along ``axis`` from ``start`` a wall higher than ``height`` stands
    within ``width`` cells (past any lone rock; not past the map's edge)."""

    q, r, _ = cube_coordinates(start)
    dq, dr = axis
    for distance in range(1, int(width) + 1):
        cell = from_cube(q + dq * distance, r + dr * distance)
        info = terrain_at(cell)
        if info is None:
            return False
        if cell in walls:
            return float(info.elevation) > height
    return False


def gorge_floor_cells(
    cells: Iterable[Position],
    terrain_at: TerrainLookup,
    walls: set[Position],
    width: int,
) -> set[Position]:
    """The bottom of the gorges: traversable cells with a wall (``walls``,
    see ``long_walls``) higher than them on both sides along one of the three
    hex axes, each at most ``width`` cells away. A floor up to ``width - 1``
    cells wide counts whole."""

    floor: set[Position] = set()
    for cell in cells:
        info = terrain_at(cell)
        if not _traversable(info) or is_wall(info):
            continue
        height = float(info.elevation)
        for dq, dr in HEX_AXES:
            if _wall_rises(cell, (dq, dr), height, walls, terrain_at, width) and _wall_rises(
                cell, (-dq, -dr), height, walls, terrain_at, width
            ):
                floor.add(cell)
                break
    return floor


def wall_distance(
    start: Position,
    terrain_at: TerrainLookup,
    neighbours: Neighbours,
    limit: int,
) -> int | None:
    """Moves from ``start`` to the nearest wall cell, if within ``limit``."""

    if is_wall(terrain_at(start)):
        return 0
    seen = {start}
    queue: deque[tuple[Position, int]] = deque([(start, 0)])
    while queue:
        cell, depth = queue.popleft()
        if depth >= limit:
            continue
        for other in neighbours(cell):
            if other in seen:
                continue
            seen.add(other)
            if is_wall(terrain_at(other)):
                return depth + 1
            queue.append((other, depth + 1))
    return None


__all__ = [
    "HEX_AXES",
    "gorge_floor_cells",
    "is_wall",
    "long_walls",
    "rim_cells",
    "wall_distance",
    "wall_foot_cells",
]
