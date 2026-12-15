"""Shelter from meteor showers.

A shelter is the end of standing in the open: firm safe ground (safe
regolith) next to large boulders, which cover part of the sky. A steep
slope gives no cover, and loose sand, slopes, ventifacts, shadow or dust
are never a shelter. Bielecki et al.
(2017): an animal attacked by a bird of prey in the open learns to avoid
open spaces. In a shelter a rover takes ``1 - shelter_protection`` of the
impact damage.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from src.environment.terrain import TerrainType
from src.model.types import Position, squeezed

if TYPE_CHECKING:  # pragma: no cover
    from src.model.model import MarsSimulation

# Only large boulders give cover.
COVER_TERRAIN = frozenset({TerrainType.BOULDERS})


def _terrain_type(info: Any) -> TerrainType | None:
    # Terrain patches carry the enum, observations its string value; the
    # enum hashes by name, so normalise before set membership.
    value = getattr(info, "terrain_type", None)
    return None if value is None else TerrainType(value)


def is_shelter_by(
    position: Position,
    terrain_type_at: Callable[[Position], TerrainType | None],
    neighbours: Callable[[Position], list[Position]],
) -> bool:
    """Shelter test on any map (true terrain or what a rover knows)."""

    if terrain_type_at(position) != TerrainType.SAFE_REGOLITH:
        return False
    return any(terrain_type_at(cell) in COVER_TERRAIN for cell in neighbours(position))


def _neighbours(model: MarsSimulation) -> Callable[[Position], list[Position]]:
    def get(position: Position) -> list[Position]:
        return list(model.grid.get_neighborhood(tuple(position), include_center=False, radius=1))

    return get


def is_shelter(model: MarsSimulation, position: Position | None) -> bool:
    """True terrain: is ``position`` a shelter (used for the damage)?"""

    if position is None:
        return False
    return is_shelter_by(
        tuple(position),
        lambda cell: _terrain_type(model.terrain_at(cell)),
        _neighbours(model),
    )


def known_shelter(rover: Any, position: Position) -> bool:
    """Is ``position`` a shelter according to the terrain the rover knows?"""

    known = rover.known_terrain
    return is_shelter_by(
        tuple(position),
        lambda cell: _terrain_type(known.get(cell)),
        _neighbours(rover.model),
    )


def path_to_shelter(
    rover: Any,
    radius: int,
    passable: Callable[[Any], bool] | None = None,
) -> list[Position] | None:
    """Shortest drivable path over known cells to the nearest known shelter.

    ``passable(info)`` can exclude known cells (e.g. feared ground) from the
    path and as the shelter. Returns ``[start, ..., shelter]`` (``[start]``
    when the rover already is in one) or ``None`` when no known shelter lies
    within ``radius`` moves.
    """

    model = rover.model
    start = tuple(rover.pos)
    here = rover.known_terrain.get(start)
    if known_shelter(rover, start) and (
        passable is None or here is None or passable(here)
    ):
        return [start]
    parents: dict[Position, Position | None] = {start: None}
    queue: deque[tuple[Position, int]] = deque([(start, 0)])
    neighbours = _neighbours(model)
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
            if known_shelter(rover, nxt):
                path = [nxt]
                while parents[path[-1]] is not None:
                    path.append(parents[path[-1]])  # type: ignore[arg-type]
                return list(reversed(path))
            queue.append((nxt, depth + 1))
    return None


__all__ = [
    "COVER_TERRAIN",
    "is_shelter",
    "is_shelter_by",
    "known_shelter",
    "path_to_shelter",
]
