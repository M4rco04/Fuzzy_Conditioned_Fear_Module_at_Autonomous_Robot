"""Sudden changes of the environment: four hazards with a warning signal.

Every hazard is the same phase machine (``HazardEvents``):

    idle -> warning (``warning_steps``) -> active (``duration_steps``)
         -> cooldown (``cooldown_steps``) -> idle

or, for a false alarm, ``warning -> cooldown``: the signal without the
danger. ``MarsSimulation.step`` calls :meth:`HazardEvents.tick` of each
hazard at the start of every step, before the rovers act.

=========  =====================  ===================================
hazard     warning signal         danger
=========  =====================  ===================================
meteor     sign in the sky        impacts in a zone (``EnvironmentEvents``)
storm      darkened, violet sky   lightning strikes (``StormEvents``)
rockfall   tremor of the ground   rocks on a gorge floor (``RockfallEvents``)
collapse   tilt, cracking         the rim breaks off (``CollapseEvents``)
=========  =====================  ===================================

A rover takes the damage of the meteor impacts of a step where it is at the
end of its move (``Pioneer3DXAgent``). Lightning, rocks and a collapsing edge
hit it where it stands when they come, at the start of the step, before it
can react: only a rover that already fears the signal acts in time for the
first blow.

Each hazard draws from its own random stream (``[seed, 2]`` meteors and
``[seed, 3]`` the camera noise of the sky, ``[seed, 4]`` storms, ``[seed, 5]``
rockfalls, ``[seed, 6]`` collapses), so switching one on changes neither the
terrain nor the random outcomes of the rovers and of the other hazards. The
two sky hazards never show their signals at once: one starts only when the
other is neither warning nor active (one sign per sky event).
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, ClassVar

import numpy as np

from src.environment.relief import (
    gorge_floor_cells,
    is_wall,
    long_walls,
    rim_cells,
    wall_foot_cells,
)
from src.environment.terrain import Boulders, SteepSlope
from src.model.types import RGB, Position, hex_distance
from src.navigation.shelter import is_shelter

if TYPE_CHECKING:  # pragma: no cover
    from src.model.model import MarsSimulation

PHASES = ("idle", "warning", "shower", "cooldown")


@dataclass(frozen=True)
class Impact:
    position: Position
    power: float


@dataclass(frozen=True)
class Strike:
    """A lightning strike; ``rover_id``: the rover in the open that drew it."""

    position: Position
    rover_id: int | None = None


@dataclass(frozen=True)
class RockHit:
    """Rocks hitting a cell at the foot of a wall; ``boulder``: they stayed
    there as a large boulder."""

    position: Position
    boulder: bool = False


class HazardEvents:
    """Phase machine of one sudden hazard (base of the four hazards)."""

    # Attribute of ``SimulationConfig`` and prefix of the event names.
    NAME: ClassVar[str] = "hazard"
    # Name of the phase in which the danger is under way.
    ACTIVE: ClassVar[str] = "active"
    # Random stream ``[seed, STREAM]``.
    STREAM: ClassVar[int] = 0
    # The signal is a sign in the sky (one sky event at a time).
    SKY: ClassVar[bool] = False

    def __init__(self, model: MarsSimulation) -> None:
        self.model = model
        self.config = getattr(model.config, self.NAME)
        self.enabled = bool(self.config.enabled)
        self.rng = np.random.default_rng([int(model.seed), self.STREAM])
        self.phase = "idle"
        self.phase_step = 0
        self.cooldown_left = 0
        self.false_alarm = False
        self.center: Position | None = None
        self.radius: int | None = None
        # Id of the current (or last) event; one counter for all hazards.
        self.event_id = 0
        self.event_start_step: int | None = None
        self.active_start_step: int | None = None
        # Requested event starts: (false alarm = signal without danger,
        # centre of the zone or None for ``zone_center``).
        self._pending: deque[tuple[bool, Position | None]] = deque()
        self._zone_cells: list[Position] = []
        # Complete history (the model's event deque keeps only the last 64).
        self.history: list[dict[str, Any]] = []
        self.events = 0
        self.false_alarms = 0

    # ------------------------------------------------------------------
    # Names of the recorded events
    # ------------------------------------------------------------------
    @property
    def warning_event(self) -> str:
        return f"{self.NAME}_warning"

    @property
    def start_event(self) -> str:
        return f"{self.NAME}_start"

    @property
    def end_event(self) -> str:
        return f"{self.NAME}_end"

    @property
    def false_alarm_end_event(self) -> str:
        return f"{self.NAME}_false_alarm_end"

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    @property
    def cs_active(self) -> bool:
        """The warning signal is on in this step."""

        return self.phase == "warning"

    @property
    def active(self) -> bool:
        """The danger is under way in this step."""

        return self.phase == self.ACTIVE

    @property
    def zone_cells(self) -> tuple[Position, ...]:
        return tuple(self._zone_cells)

    def in_zone(self, position: Position | None, margin: int = 0) -> bool:
        """True when ``position`` lies in the zone of the current event."""

        if position is None or self.center is None:
            return False
        if self.radius is None:
            return True
        return hex_distance(tuple(position), self.center) <= self.radius + margin

    @property
    def busy(self) -> bool:
        """An event is under way, cooling down or already waiting to start."""

        return self.phase != "idle" or bool(self._pending)

    def state(self) -> dict[str, Any]:
        """JSON-friendly state for snapshots."""

        return {
            "enabled": self.enabled,
            "phase": self.phase,
            "cs_active": self.cs_active,
            "active": self.active,
            "false_alarm": bool(self.false_alarm and self.phase == "warning"),
            "center": list(self.center) if self.center is not None else None,
            "radius": self.radius,
            "event_id": self.event_id,
            "events": self.events,
            "false_alarms": self.false_alarms,
            "cooldown_left": int(self.cooldown_left) if self.phase == "cooldown" else 0,
        }

    # ------------------------------------------------------------------
    # Manual triggers (API, tests)
    # ------------------------------------------------------------------
    def trigger_event(self, center: Position | None = None) -> None:
        """Start a warning followed by the danger at the next step.

        ``center``: middle of the zone, e.g. the cell of the rover the viewer
        follows (None = ``zone_center`` of the configuration).
        """

        self._pending.append((False, center))

    def trigger_false_alarm(self, center: Position | None = None) -> None:
        """Start a warning without the danger (false alarm) at the next step."""

        self._pending.append((True, center))

    # ------------------------------------------------------------------
    # Clock
    # ------------------------------------------------------------------
    def tick(self, model: MarsSimulation) -> None:
        """Advance the phase for the step ``model.step_count``."""

        self._begin_step()
        if not self.enabled:
            return
        self._forced_effects()
        step = int(model.step_count)
        cfg = self.config

        if self.phase == "warning":
            self.phase_step += 1
            if self.phase_step >= int(cfg.warning_steps):
                if self.false_alarm:
                    self._record(self.false_alarm_end_event)
                    self._enter_cooldown()
                else:
                    self._start_active()
        elif self.phase == self.ACTIVE:
            self.phase_step += 1
            if self.phase_step >= int(cfg.duration_steps):
                self._record(self.end_event)
                self._enter_cooldown()
        elif self.phase == "cooldown":
            self.cooldown_left -= 1
            if self.cooldown_left <= 0:
                self.phase = "idle"

        if cfg.trigger == "scheduled":
            if step in cfg.schedule:
                self.trigger_event()
            if step in cfg.false_alarm_schedule:
                self.trigger_false_alarm()

        if self.phase in ("idle", "cooldown"):
            # A waiting event starts only after the cooldown (one trial per
            # event; two events never merge into one long signal).
            if self._pending and self.phase == "idle" and self._can_start():
                self._start_warning(*self._pending.popleft())
            elif cfg.trigger == "random" and self.phase == "idle" and self._can_start():
                self._random_start()

        if self.phase == self.ACTIVE:
            self._active_step()

    # ------------------------------------------------------------------
    # Hooks of the hazards
    # ------------------------------------------------------------------
    def _begin_step(self) -> None:
        """Forget the effects of the previous step."""

    def _forced_effects(self) -> None:
        """Effects forced into this step (tests, scripted scenarios)."""

    def _active_step(self) -> None:
        """Draw the danger of this step."""

    def _on_active(self) -> None:
        """The danger begins (the warning is over)."""

    def _can_start(self) -> bool:
        """A sky event starts only while the other sky hazard shows nothing."""

        if not self.SKY:
            return True
        for other in getattr(self.model, "hazards", {}).values():
            if other is not self and other.SKY and other.phase in ("warning", other.ACTIVE):
                return False
        return True

    def _random_start(self) -> None:
        if float(self.rng.random()) < float(self.config.rate_per_step):
            false_alarm = float(self.rng.random()) < float(self.config.false_alarm_probability)
            self._start_warning(false_alarm)

    def _center_candidates(self) -> list[Position]:
        """Cells a random zone centre is drawn from."""

        return sorted(self.model.traversable_cells) or [(0, 0)]

    def _zone_universe(self) -> list[Position]:
        """Cells that can belong to a zone (in a fixed order)."""

        model = self.model
        return [(x, y) for x in range(model.grid.width) for y in range(model.grid.height)]

    def _snap(self, position: Position) -> Position | None:
        """Centre of a zone requested at ``position``."""

        return position

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------
    def _start_warning(self, false_alarm: bool, center: Position | None = None) -> None:
        self._choose_zone(center)
        if self.center is None:
            # Nowhere on this map can the hazard happen (no steep walls).
            return
        next_id = getattr(self.model, "next_event_id", None)
        self.event_id = next_id() if next_id is not None else self.event_id + 1
        self.false_alarm = bool(false_alarm)
        self.event_start_step = int(self.model.step_count)
        self.active_start_step = None
        self.phase = "warning"
        self.phase_step = 0
        self._record(
            self.warning_event,
            position=self.center,
            radius=self.radius,
            false_alarm=self.false_alarm,
        )
        if int(self.config.warning_steps) <= 0:
            if self.false_alarm:
                self._record(self.false_alarm_end_event)
                self._enter_cooldown()
            else:
                self._start_active()

    def _start_active(self) -> None:
        self.phase = self.ACTIVE
        self.phase_step = 0
        self.events += 1
        self.active_start_step = int(self.model.step_count)
        self._record(self.start_event, position=self.center, radius=self.radius)
        self._on_active()

    def _enter_cooldown(self) -> None:
        if self.false_alarm:
            self.false_alarms += 1
        cooldown = int(self.config.cooldown_steps)
        self.phase = "cooldown" if cooldown > 0 else "idle"
        self.cooldown_left = cooldown
        self.phase_step = 0

    def _choose_zone(self, center: Position | None = None) -> None:
        cfg = self.config
        model = self.model
        if center is not None:
            center = self._snap(tuple(center))  # type: ignore[arg-type]
        elif isinstance(cfg.zone_center, tuple):
            center = self._snap(tuple(cfg.zone_center))  # type: ignore[arg-type]
        elif cfg.zone_center == "rover":
            active = [r for r in model.rovers() if r.is_active and r.pos is not None]
            if active:
                center = self._snap(tuple(active[int(self.rng.integers(len(active)))].pos))
        if center is None:
            cells = self._center_candidates()
            if cells:
                center = cells[int(self.rng.integers(len(cells)))]
        self.center = center
        self.radius = None if cfg.zone_radius is None else int(cfg.zone_radius)
        if center is None:
            self._zone_cells = []
            return
        self._zone_cells = [
            cell
            for cell in self._zone_universe()
            if self.radius is None or hex_distance(cell, center) <= self.radius
        ]

    def _record(self, event_type: str, **payload: Any) -> None:
        payload.setdefault("event_id", self.event_id)
        self.model.record_event(event_type, **payload)
        entry = {"type": event_type, "step": int(self.model.step_count)}
        entry.update(payload)
        self.history.append(entry)


class EnvironmentEvents(HazardEvents):
    """Meteor showers: a warning sign in the sky, then impacts in a zone.

    The name is kept from the time meteors were the only hazard
    (``model.environment``).
    """

    NAME = "meteor"
    ACTIVE = "shower"
    STREAM = 2
    SKY = True

    def __init__(self, model: MarsSimulation) -> None:
        super().__init__(model)
        # Camera noise of the sky readings: its own stream, so the sky
        # leaves the terrain camera readings of the rovers unchanged.
        self.sky_rng = np.random.default_rng([int(model.seed), 3])
        self.impacts_this_step: list[Impact] = []
        # Impacts forced into the next step (tests, scripted scenarios).
        self._forced: list[tuple[Position, float]] = []
        self.impacts_total = 0

    @property
    def start_event(self) -> str:
        return "meteor_shower_start"

    @property
    def end_event(self) -> str:
        return "meteor_shower_end"

    @property
    def shower_active(self) -> bool:
        return self.phase == "shower"

    @property
    def showers(self) -> int:
        return self.events

    @property
    def shower_start_step(self) -> int | None:
        return self.active_start_step

    @property
    def sky_signature(self) -> RGB:
        """True colour of the sky in this step (rovers read it with noise)."""

        if self.cs_active:
            return tuple(self.config.sky_signature)  # type: ignore[return-value]
        return tuple(self.config.calm_sky_signature)  # type: ignore[return-value]

    def state(self) -> dict[str, Any]:
        state = super().state()
        state.update(
            {
                "shower_active": self.shower_active,
                "impact_radius": int(self.config.impact_radius),
                "direct_hull_damage": float(self.config.direct_hull_damage),
                "splash_hull_damage": float(self.config.splash_hull_damage),
                "shelter_protection": float(self.config.shelter_protection),
                "sky_color": "#{:02x}{:02x}{:02x}".format(*self.sky_signature),
                "showers": self.showers,
                "impacts_total": self.impacts_total,
            }
        )
        return state

    def trigger_shower(self, center: Position | None = None) -> None:
        """Start a warning followed by a shower at the next step."""

        self.trigger_event(center)

    def trigger_warning_only(self, center: Position | None = None) -> None:
        """Start a warning without a shower (false alarm) at the next step."""

        self.trigger_false_alarm(center)

    def force_impact(self, position: Position, power: float = 0.2) -> None:
        """Make an impact hit ``position`` in the next step, in any phase."""

        self._forced.append((tuple(position), float(power)))  # type: ignore[arg-type]

    def add_impact(self, position: Position, power: float = 0.2) -> Impact:
        """Add an impact to the current step (tests, scripted scenarios)."""

        impact = Impact(tuple(position), float(power))  # type: ignore[arg-type]
        self.impacts_this_step.append(impact)
        self.impacts_total += 1
        self._record("meteor_impact", position=impact.position, power=impact.power)
        return impact

    def _begin_step(self) -> None:
        self.impacts_this_step = []

    def _forced_effects(self) -> None:
        forced, self._forced = self._forced, []
        for position, power in forced:
            self.add_impact(position, power)

    def _active_step(self) -> None:
        count = int(self.rng.poisson(float(self.config.intensity)))
        if not self._zone_cells:
            return
        for _ in range(count):
            position = self._zone_cells[int(self.rng.integers(len(self._zone_cells)))]
            power = float(self.rng.uniform(0.12, 0.26))
            if float(self.rng.random()) < 0.1:
                power = float(self.rng.uniform(0.3, 0.4))
            self.add_impact(position, power)


class StormEvents(HazardEvents):
    """Electrical storms: the sky darkens, then lightning strikes a zone.

    A strike comes down on a random cell of the zone; a rover in the open
    within ``attraction_radius`` of that cell is the highest point around and
    draws it (the nearest one; on a tie the lower id). A rover in a shelter
    draws nothing: the boulders next to it are higher.
    """

    NAME = "storm"
    STREAM = 4
    SKY = True

    def __init__(self, model: MarsSimulation) -> None:
        super().__init__(model)
        self.strikes_this_step: list[Strike] = []
        self._forced: list[Position] = []
        self.strikes_total = 0

    @property
    def sky_signature(self) -> RGB | None:
        """Colour of the storm sky while it warns or rages, else None."""

        if self.phase in ("warning", self.ACTIVE):
            return tuple(self.config.sky_signature)  # type: ignore[return-value]
        return None

    def danger_in_reach(self, position: Position | None) -> bool:
        """Lightning comes down where it can hit ``position`` (zone + ground
        current)."""

        return self.active and self.in_zone(position, margin=int(self.config.strike_radius))

    def state(self) -> dict[str, Any]:
        state = super().state()
        sky = self.sky_signature
        state.update(
            {
                "sky_color": None if sky is None else "#{:02x}{:02x}{:02x}".format(*sky),
                "strike_radius": int(self.config.strike_radius),
                "attraction_radius": int(self.config.attraction_radius),
                "strikes_total": self.strikes_total,
                "strikes": [
                    {"position": list(strike.position), "rover_id": strike.rover_id}
                    for strike in self.strikes_this_step
                ],
            }
        )
        return state

    def force_strike(self, position: Position) -> None:
        """Make lightning come down at ``position`` in the next step, in any
        phase (a rover in the open next to it draws it, as in a storm)."""

        self._forced.append(tuple(position))  # type: ignore[arg-type]

    def add_strike(self, position: Position, rover_id: int | None = None) -> Strike:
        strike = Strike(tuple(position), rover_id)  # type: ignore[arg-type]
        self.strikes_this_step.append(strike)
        self.strikes_total += 1
        self._record("lightning_strike", position=strike.position, rover_id=rover_id)
        return strike

    def _begin_step(self) -> None:
        self.strikes_this_step = []

    def _forced_effects(self) -> None:
        forced, self._forced = self._forced, []
        if forced:
            exposed = self._exposed_rovers()
            for position in forced:
                self._strike(position, exposed)

    def _exposed_rovers(self) -> list[tuple[int, Position]]:
        model = self.model
        return [
            (int(rover.unique_id), tuple(rover.pos))
            for rover in model.rovers()
            if rover.is_active and rover.pos is not None and not is_shelter(model, rover.pos)
        ]

    def _drawn_by(
        self, position: Position, exposed: list[tuple[int, Position]] | None = None
    ) -> int | None:
        """The rover in the open that draws a strike at ``position``."""

        reach = int(self.config.attraction_radius)
        near = [
            (hex_distance(cell, position), rover_id)
            for rover_id, cell in (exposed if exposed is not None else self._exposed_rovers())
            if hex_distance(cell, position) <= reach
        ]
        return min(near)[1] if near else None

    def _strike(self, position: Position, exposed: list[tuple[int, Position]]) -> Strike:
        """Lightning coming down at ``position``: on the rover in the open
        that draws it, if there is one."""

        rover_id = self._drawn_by(position, exposed)
        if rover_id is not None:
            position = dict(exposed)[rover_id]
        return self.add_strike(position, rover_id)

    def _active_step(self) -> None:
        count = int(self.rng.poisson(float(self.config.intensity)))
        if not self._zone_cells or count <= 0:
            return
        exposed = self._exposed_rovers()
        for _ in range(count):
            position = self._zone_cells[int(self.rng.integers(len(self._zone_cells)))]
            self._strike(position, exposed)


class _WallHazard(HazardEvents):
    """A hazard of the steep walls: its zones lie in gorges or on a rim.

    With the random trigger it starts under a rover: every step a rover
    stands on a cell of ``trigger_cells`` (the gorge floor, the rim), an
    event starts there with ``rate_per_step``.
    """

    # What a map needs for the hazard (message of the viewer and the API).
    NEEDS: ClassVar[str] = "steep walls"

    def __init__(self, model: MarsSimulation) -> None:
        super().__init__(model)
        self._cells_version = -1
        self._cells: list[Position] = []
        self._cell_set: frozenset[Position] = frozenset()
        self._trigger: frozenset[Position] = frozenset()

    def _neighbours(self, position: Position) -> list[Position]:
        return list(
            self.model.grid.get_neighborhood(tuple(position), include_center=False, radius=1)
        )

    def _all_cells(self) -> list[Position]:
        model = self.model
        return [(x, y) for x in range(model.grid.width) for y in range(model.grid.height)]

    def _find_cells(self) -> tuple[set[Position], set[Position]]:
        """(cells of the zones, cells where a rover sets the hazard off)."""

        raise NotImplementedError

    def _refresh(self) -> None:
        version = int(getattr(self.model, "terrain_version", 0))
        if version != self._cells_version:
            cells, trigger = self._find_cells()
            self._cells = sorted(cells)
            self._cell_set = frozenset(self._cells)
            self._trigger = frozenset(trigger)
            self._cells_version = version

    def wall_cells(self) -> tuple[list[Position], frozenset[Position]]:
        """Cells where the hazard can happen, for the present terrain."""

        self._refresh()
        return self._cells, self._cell_set

    def trigger_cells(self) -> frozenset[Position]:
        """Cells where a rover sets the hazard off (random trigger)."""

        self._refresh()
        return self._trigger

    @property
    def available(self) -> bool:
        """The map has places where the hazard can happen."""

        return bool(self.wall_cells()[0])

    def _random_start(self) -> None:
        trigger = self.trigger_cells()
        for rover in self.model.rovers():
            if not rover.is_active or rover.pos is None or tuple(rover.pos) not in trigger:
                continue
            if float(self.rng.random()) < float(self.config.rate_per_step):
                false_alarm = (
                    float(self.rng.random()) < float(self.config.false_alarm_probability)
                )
                self._start_warning(false_alarm, tuple(rover.pos))
                return

    def _center_candidates(self) -> list[Position]:
        return list(self.wall_cells()[0])

    def _zone_universe(self) -> list[Position]:
        return list(self.wall_cells()[0])

    def _snap(self, position: Position) -> Position | None:
        cells, cell_set = self.wall_cells()
        if position in cell_set:
            return position
        if not cells:
            return None
        return min(cells, key=lambda cell: (hex_distance(cell, position), cell))

    def _near_zone(self, position: Position | None, margin: int) -> bool:
        if position is None or not self._zone_cells:
            return False
        position = tuple(position)  # type: ignore[assignment]
        return any(hex_distance(position, cell) <= margin for cell in self._zone_cells)

    def state(self) -> dict[str, Any]:
        state = super().state()
        # Computed only for an enabled hazard (the walls of the map are
        # searched once per terrain version).
        state["available"] = bool(self.enabled and self.available)
        state["zone"] = [list(cell) for cell in self._zone_cells] if self.phase != "idle" else []
        return state


class RockfallEvents(_WallHazard):
    """Rock avalanches in gorges: the ground trembles, then rocks fall from
    the gorge walls onto the foot of the walls.

    With the random trigger the rocks come down over a rover at the bottom
    of a gorge (``trigger_cells``), never beside a lone rock: a steep block
    or the slip face of a dune is no wall of a gorge.
    """

    NAME = "rockfall"
    STREAM = 5
    NEEDS = "a gorge (steep walls on both sides)"

    def __init__(self, model: MarsSimulation) -> None:
        super().__init__(model)
        self.rocks_this_step: list[RockHit] = []
        self._forced: list[Position] = []
        self.rocks_total = 0
        self.boulders_left = 0

    def _find_cells(self) -> tuple[set[Position], set[Position]]:
        model = self.model
        config = self.config
        cells = self._all_cells()
        walls = long_walls(cells, model.terrain_at, self._neighbours, int(config.wall_min_cells))
        floor = gorge_floor_cells(cells, model.terrain_at, walls, int(config.gorge_width))
        foot = wall_foot_cells(walls, model.terrain_at, self._neighbours, int(config.runout_cells))
        return foot & floor, floor

    def signal_at(self, position: Position | None) -> bool:
        """The tremor is felt at ``position`` (warning and fall)."""

        if self.phase not in ("warning", self.ACTIVE):
            return False
        return self._near_zone(position, int(self.config.tremor_radius))

    def danger_in_reach(self, position: Position | None) -> bool:
        """Rocks fall where they can hit ``position`` (zone + one cell)."""

        return self.active and self._near_zone(position, 1)

    def damage(self, distance: int) -> float:
        """Hull a rover loses to rocks ``distance`` cells away."""

        if distance <= 0:
            return float(self.config.direct_hull_damage)
        if distance == 1:
            return float(self.config.splash_hull_damage)
        return 0.0

    def state(self) -> dict[str, Any]:
        state = super().state()
        state.update(
            {
                "rocks_total": self.rocks_total,
                "boulders_left": self.boulders_left,
                "tremor_radius": int(self.config.tremor_radius),
                "rocks": [
                    {"position": list(hit.position), "boulder": hit.boulder}
                    for hit in self.rocks_this_step
                ],
            }
        )
        return state

    def force_rock(self, position: Position) -> None:
        """Make rocks hit ``position`` in the next step, in any phase."""

        self._forced.append(tuple(position))  # type: ignore[arg-type]

    def _add_rock(self, position: Position, boulder: bool = False) -> RockHit:
        hit = RockHit(tuple(position), boulder)  # type: ignore[arg-type]
        self.rocks_this_step.append(hit)
        self.rocks_total += 1
        self._record("rock_impact", position=hit.position, boulder=boulder)
        return hit

    def _begin_step(self) -> None:
        self.rocks_this_step = []

    def _forced_effects(self) -> None:
        forced, self._forced = self._forced, []
        for position in forced:
            self._add_rock(position)

    def _can_leave_boulder(self, position: Position) -> bool:
        model = self.model
        terrain = model.terrain_at(position)
        if terrain is None or not terrain.traversable or is_wall(terrain):
            return False
        if model.rover_at(position) is not None:
            return False
        # Never on a goal: the mission would become impossible.
        return all(rover.target != position for rover in model.rovers())

    def _active_step(self) -> None:
        chance = float(self.config.hit_probability)
        stays = float(self.config.boulder_probability)
        for position in list(self._zone_cells):
            if float(self.rng.random()) >= chance:
                continue
            boulder = (
                self._can_leave_boulder(position) and float(self.rng.random()) < stays
            )
            self._add_rock(position, boulder)
            if boulder:
                self.boulders_left += 1
                self.model.change_terrain(position, Boulders, cause="rockfall")


class CollapseEvents(_WallHazard):
    """Edge collapses: the rim tilts and cracks, then a stretch breaks off.

    With the random trigger the edge gives way under a rover: every step a
    rover stands on the rim, a collapse starts there with ``rate_per_step``.
    The stretch becomes steep slope at the start of the collapse; a rover on
    it falls with it (``falls_at``), in its own step.
    """

    NAME = "collapse"
    STREAM = 6

    def __init__(self, model: MarsSimulation) -> None:
        super().__init__(model)
        self.collapsed_cells: list[Position] = []
        self.cells_collapsed_total = 0

    def _find_cells(self) -> tuple[set[Position], set[Position]]:
        model = self.model
        rim = rim_cells(self._all_cells(), model.terrain_at, self._neighbours)
        return rim, rim

    def signal_at(self, position: Position | None) -> bool:
        """The ground tilts and cracks under ``position`` (warning)."""

        if self.phase != "warning":
            return False
        return self._near_zone(position, int(self.config.tilt_radius))

    def danger_in_reach(self, position: Position | None) -> bool:
        """The edge breaks off on or next to ``position``."""

        return self.active and self._near_zone(position, 1)

    def falls_at(self, position: Position | None) -> bool:
        """A rover at ``position`` falls with the edge in this step."""

        return (
            self.active
            and self.phase_step == 0
            and position is not None
            and tuple(position) in self.collapsed_cells
        )

    def state(self) -> dict[str, Any]:
        state = super().state()
        state.update(
            {
                "tilt_radius": int(self.config.tilt_radius),
                "cells_collapsed_total": self.cells_collapsed_total,
                "collapsed": (
                    [list(cell) for cell in self.collapsed_cells]
                    if self.active and self.phase_step == 0
                    else []
                ),
            }
        )
        return state

    def _on_active(self) -> None:
        model = self.model
        self.collapsed_cells = []
        for position in list(self._zone_cells):
            terrain = model.terrain_at(position)
            if terrain is None or is_wall(terrain) or not terrain.traversable:
                continue
            walls = [
                model.terrain_at(cell)
                for cell in self._neighbours(position)
                if is_wall(model.terrain_at(cell))
            ]
            # The broken edge slides down to the wall: it becomes part of the
            # slope, as steep as the wall, between its old height and the
            # wall's.
            slope = max([float(terrain.slope)] + [float(wall.slope) for wall in walls])
            low = min([float(terrain.elevation)] + [float(wall.elevation) for wall in walls])
            elevation = 0.5 * (float(terrain.elevation) + low)
            model.change_terrain(
                position, SteepSlope, elevation=elevation, slope=slope, cause="collapse"
            )
            self.collapsed_cells.append(position)
        self.cells_collapsed_total += len(self.collapsed_cells)


HAZARD_CLASSES: dict[str, type[HazardEvents]] = {
    "meteor": EnvironmentEvents,
    "storm": StormEvents,
    "rockfall": RockfallEvents,
    "collapse": CollapseEvents,
}


__all__ = [
    "HAZARD_CLASSES",
    "PHASES",
    "CollapseEvents",
    "EnvironmentEvents",
    "HazardEvents",
    "Impact",
    "RockHit",
    "RockfallEvents",
    "StormEvents",
    "Strike",
]
