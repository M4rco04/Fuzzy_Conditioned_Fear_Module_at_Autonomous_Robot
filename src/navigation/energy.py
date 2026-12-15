"""Low-battery behaviour: find a place in the sun and charge there.

A rover whose battery is below ``solar_charge_start`` needs safe regolith to
stand on while it charges (``Pioneer3DXAgent._charge_step``). Within
``dust_shading_radius`` of a dust storm the panels give only a fifth of their
power, so the rover does not settle there while it can still leave:

1. It knows safe ground in the sun and the battery covers the way there with
   ``solar_reserve`` to spare: it drives there and charges fully.
2. That ground is too far: it charges in the shade only as much as the way
   takes, and leaves.
3. It knows no ground in the sun: it carries on with the mission, which
   uncovers new terrain, as long as the battery covers the way back to the
   nearest safe ground in the shade with ``solar_reserve`` to spare. Then it
   charges there up to ``solar_charge_start`` and searches on.

The rover does not know the future: the battery for a way is its length times
what a move has cost this rover so far. Where the shade is, it knows from the
storm cells it has seen and from the current its own panels gave.
"""

from __future__ import annotations

import heapq
import math
from collections.abc import Callable
from dataclasses import dataclass

from src.model.types import Position, squeezed
from src.navigation.board import HexGridBoard
from src.navigation.costs import TerrainCost, mean_cost
from src.navigation.types import NavigationDecision, Observation, TerrainObservation

SAFE_TERRAIN = "SafeRegolith"
DUST_TERRAIN = "DustStorm"
# The mean cost of a move needs a few moves to mean something: after a sand
# trap right at the start the rover would expect every move to cost as much.
MIN_MOVES = 20


@dataclass(frozen=True)
class ChargingPlace:
    position: Position
    moves: int
    cost: float
    # None: the rover already stands there.
    first_step: Position | None


def needs_charging(rover) -> bool:
    config = rover.model.config
    return bool(
        config.solar_charging
        and config.solar_charge_rate > 0
        and rover.battery < config.solar_charge_start
    )


def drain_per_move(rover) -> float:
    """Battery one move has cost this rover so far, with all its mishaps."""

    used = 100.0 + rover.energy_charged - rover.battery
    return max(0.0, used) / max(MIN_MOVES, rover.moves)


def known_shade(rover) -> set[Position]:
    """Cells where, as far as the rover knows, a dust storm dims the light."""

    shade = set(rover.dim_cells)
    radius = int(rover.model.config.dust_shading_radius)
    for position, cell in rover.known_terrain.items():
        if cell.terrain_type == DUST_TERRAIN:
            shade.update(
                rover.model.grid.get_neighborhood(position, include_center=True, radius=radius)
            )
    return shade


def nearest_charging_places(
    rover,
    observation: Observation,
    board: HexGridBoard,
    fear_cost: Callable[[TerrainObservation], float] | None = None,
    terrain_cost: TerrainCost = mean_cost,
) -> tuple[ChargingPlace | None, ChargingPlace | None]:
    """Cheapest known safe cells ``(in the sun, in the shade)``.

    The way leads only through cells the rover knows. The search ends at the
    first cell in the sun: a place in the shade that lies farther is no use.
    """

    known = rover.known_terrain
    start = observation.position
    first_actions = board.actions(start, observation)
    blocked = board.known_blocker(observation, known)
    shade = known_shade(rover)
    in_shade: ChargingPlace | None = None

    distance: dict[Position, float] = {start: 0.0}
    moves: dict[Position, int] = {start: 0}
    first_step: dict[Position, Position] = {}
    queue: list[tuple[float, Position]] = [(0.0, start)]
    while queue:
        cost_so_far, position = heapq.heappop(queue)
        if cost_so_far > distance.get(position, math.inf):
            continue
        info = known.get(position)
        if info is not None and info.terrain_type == SAFE_TERRAIN:
            place = ChargingPlace(
                position, moves[position], cost_so_far, first_step.get(position)
            )
            if position not in shade:
                return place, in_shade
            in_shade = in_shade or place
        neighbours = first_actions if position == start else board.neighbors(position)
        for neighbour in neighbours:
            cell = known.get(neighbour)
            if cell is None or not cell.traversable:
                continue
            if neighbour in observation.lidar_obstacles:
                continue
            if squeezed(position, neighbour, blocked):
                continue
            step_cost = terrain_cost(cell)
            if fear_cost is not None:
                step_cost += fear_cost(cell)
            new_cost = cost_so_far + step_cost
            if new_cost < distance.get(neighbour, math.inf):
                distance[neighbour] = new_cost
                moves[neighbour] = moves[position] + 1
                first_step[neighbour] = (
                    neighbour if position == start else first_step[position]
                )
                heapq.heappush(queue, (new_cost, neighbour))
    return None, in_shade


def seek_charging_spot(
    rover,
    observation: Observation,
    board: HexGridBoard,
    fear_cost: Callable[[TerrainObservation], float] | None = None,
    terrain_cost: TerrainCost = mean_cost,
) -> NavigationDecision | None:
    """What a rover with a low battery does now (see the module text).

    Returns the first step towards a charging place, ``status="charging"`` to
    charge right here in the shade, or ``None``: charging is not needed, no
    place is known, or the battery still allows looking for a better one, so
    the strategy goes on with its normal behaviour. ``fear_cost`` (extra cost
    of a known cell) lets emotional and fuzzy strategies avoid terrain they
    fear or distrust.
    """

    if not needs_charging(rover):
        return None
    sun, shade = nearest_charging_places(rover, observation, board, fear_cost, terrain_cost)
    config = rover.model.config
    drain = drain_per_move(rover)
    reserve = float(config.solar_reserve)

    if sun is not None:
        if sun.first_step is None:
            return None  # already there: charging starts by itself
        # On the way the reserve is there to be used: no turning back halfway.
        spare = 0.0 if rover.charging_trip == "sun" else reserve
        needed = sun.moves * drain + spare
        if shade is None or rover.battery >= needed:
            return _go_to(sun, "low battery: heading to safe ground to charge", "to_sun")
        until = min(needed, float(config.solar_charge_stop))
    elif shade is None or (rover.charging_trip != "shade" and rover.battery > shade.moves * drain + reserve):
        # No place known, or (case 3) the battery still covers the way back to the shade.
        return None
    else:
        until = float(config.solar_charge_start)
    if shade.first_step is None:
        return NavigationDecision(
            None, "charging in the dust shade to get out of it", "charging", {"charge_until": until}
        )
    return _go_to(shade, "low battery: heading back to safe ground in the dust shade", "to_shade")


def _go_to(place: ChargingPlace, reason: str, trip: str) -> NavigationDecision:
    return NavigationDecision(
        place.first_step, reason, "moving", {"route_cost": place.cost, trip: 1.0}
    )


__all__ = [
    "ChargingPlace",
    "drain_per_move",
    "known_shade",
    "nearest_charging_places",
    "needs_charging",
    "seek_charging_spot",
]
