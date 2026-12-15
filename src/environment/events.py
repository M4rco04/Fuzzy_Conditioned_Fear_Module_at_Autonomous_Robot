"""Sudden changes of the environment: meteor showers.

The terrain of the simulation is static; the only thing that changes in
time is the sky and what falls from it. An event is

    idle -> warning (``warning_steps``) -> shower (``duration_steps``)
         -> cooldown (``cooldown_steps``) -> idle

or, for a false alarm, ``warning -> cooldown``: the warning sign in the sky
without a shower. ``MarsSimulation.step`` calls :meth:`EnvironmentEvents.tick`
at the start of every step, before the rovers act; a rover takes the damage
of the impacts of this step in its own step (``Pioneer3DXAgent``), so the
homeostat sees it.

The events draw from their own random stream (``[seed, 2]``), so switching
them on changes neither the terrain nor the rovers' random outcomes.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import numpy as np

from src.model.types import RGB, Position, hex_distance

if TYPE_CHECKING:  # pragma: no cover
    from src.model.model import MarsSimulation

PHASES = ("idle", "warning", "shower", "cooldown")


@dataclass(frozen=True)
class Impact:
    position: Position
    power: float


class EnvironmentEvents:
    """Phase machine of meteor showers and the impacts of the current step."""

    def __init__(self, model: MarsSimulation) -> None:
        self.model = model
        self.config = model.config.meteor
        self.enabled = bool(self.config.enabled)
        self.rng = np.random.default_rng([int(model.seed), 2])
        # Camera noise of the sky readings: its own stream, so meteors leave
        # the terrain camera readings of the rovers unchanged.
        self.sky_rng = np.random.default_rng([int(model.seed), 3])
        self.phase = "idle"
        self.phase_step = 0
        self.cooldown_left = 0
        self.false_alarm = False
        self.center: Position | None = None
        self.radius: int | None = None
        self.event_id = 0
        self.event_start_step: int | None = None
        self.shower_start_step: int | None = None
        self.impacts_this_step: list[Impact] = []
        # Requested event starts: (false alarm = sign without shower, centre
        # of the zone or None for ``zone_center``).
        self._pending: deque[tuple[bool, Position | None]] = deque()
        # Impacts forced into the next step (tests, scripted scenarios).
        self._forced: list[tuple[Position, float]] = []
        self._zone_cells: list[Position] = []
        # Complete history (the model's event deque keeps only the last 64).
        self.history: list[dict[str, Any]] = []
        self.showers = 0
        self.false_alarms = 0
        self.impacts_total = 0

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    @property
    def cs_active(self) -> bool:
        """The warning sign is visible in the sky in this step."""

        return self.phase == "warning"

    @property
    def shower_active(self) -> bool:
        return self.phase == "shower"

    @property
    def sky_signature(self) -> RGB:
        """True colour of the sky in this step (rovers read it with noise)."""

        if self.cs_active:
            return tuple(self.config.sky_signature)  # type: ignore[return-value]
        return tuple(self.config.calm_sky_signature)  # type: ignore[return-value]

    def in_zone(self, position: Position | None, margin: int = 0) -> bool:
        """True when ``position`` lies in the zone of the current event."""

        if position is None or self.center is None:
            return False
        if self.radius is None:
            return True
        return hex_distance(tuple(position), self.center) <= self.radius + margin

    def state(self) -> dict[str, Any]:
        """JSON-friendly state for snapshots."""

        return {
            "enabled": self.enabled,
            "phase": self.phase,
            "cs_active": self.cs_active,
            "shower_active": self.shower_active,
            "center": list(self.center) if self.center is not None else None,
            "radius": self.radius,
            "impact_radius": int(self.config.impact_radius),
            "direct_hull_damage": float(self.config.direct_hull_damage),
            "splash_hull_damage": float(self.config.splash_hull_damage),
            "shelter_protection": float(self.config.shelter_protection),
            "event_id": self.event_id,
            "sky_color": "#{:02x}{:02x}{:02x}".format(*self.sky_signature),
            "showers": self.showers,
            "false_alarms": self.false_alarms,
            "impacts_total": self.impacts_total,
        }

    # ------------------------------------------------------------------
    # Manual triggers (API, tests)
    # ------------------------------------------------------------------
    @property
    def busy(self) -> bool:
        """An event is under way, cooling down or already waiting to start."""

        return self.phase != "idle" or bool(self._pending)

    def trigger_shower(self, center: Position | None = None) -> None:
        """Start a warning followed by a shower at the next step.

        ``center``: middle of the zone, e.g. the cell of the rover the viewer
        follows (None = ``zone_center`` of the configuration).
        """

        self._pending.append((False, center))

    def trigger_warning_only(self, center: Position | None = None) -> None:
        """Start a warning without a shower (false alarm) at the next step."""

        self._pending.append((True, center))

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

    # ------------------------------------------------------------------
    # Clock
    # ------------------------------------------------------------------
    def tick(self, model: MarsSimulation) -> None:
        """Advance the phase for the step ``model.step_count`` and draw impacts."""

        self.impacts_this_step = []
        if not self.enabled:
            return
        forced, self._forced = self._forced, []
        for position, power in forced:
            self.add_impact(position, power)
        step = int(model.step_count)
        cfg = self.config

        if self.phase == "warning":
            self.phase_step += 1
            if self.phase_step >= int(cfg.warning_steps):
                if self.false_alarm:
                    self._record("meteor_false_alarm_end")
                    self._enter_cooldown()
                else:
                    self._start_shower()
        elif self.phase == "shower":
            self.phase_step += 1
            if self.phase_step >= int(cfg.duration_steps):
                self._record("meteor_shower_end")
                self._enter_cooldown()
        elif self.phase == "cooldown":
            self.cooldown_left -= 1
            if self.cooldown_left <= 0:
                self.phase = "idle"

        if cfg.trigger == "scheduled":
            if step in cfg.schedule:
                self.trigger_shower()
            if step in cfg.false_alarm_schedule:
                self.trigger_warning_only()

        if self.phase in ("idle", "cooldown"):
            # A waiting event starts only after the cooldown (one trial per
            # event; two events never merge into one long sign).
            if self._pending and self.phase == "idle":
                self._start_warning(*self._pending.popleft())
            elif (
                cfg.trigger == "random"
                and self.phase == "idle"
                and float(self.rng.random()) < float(cfg.rate_per_step)
            ):
                false_alarm = float(self.rng.random()) < float(cfg.false_alarm_probability)
                self._start_warning(false_alarm)

        if self.phase == "shower":
            self._draw_impacts()

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------
    def _start_warning(self, false_alarm: bool, center: Position | None = None) -> None:
        self.event_id += 1
        self.false_alarm = bool(false_alarm)
        self.event_start_step = int(self.model.step_count)
        self.shower_start_step = None
        self._choose_zone(center)
        self.phase = "warning"
        self.phase_step = 0
        self._record(
            "meteor_warning",
            position=self.center,
            radius=self.radius,
            false_alarm=self.false_alarm,
        )
        if int(self.config.warning_steps) <= 0:
            if self.false_alarm:
                self._record("meteor_false_alarm_end")
                self._enter_cooldown()
            else:
                self._start_shower()

    def _start_shower(self) -> None:
        self.phase = "shower"
        self.phase_step = 0
        self.showers += 1
        self.shower_start_step = int(self.model.step_count)
        self._record("meteor_shower_start", position=self.center, radius=self.radius)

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
            center = tuple(center)  # type: ignore[assignment]
        elif isinstance(cfg.zone_center, tuple):
            center = tuple(cfg.zone_center)  # type: ignore[assignment]
        elif cfg.zone_center == "rover":
            active = [r for r in model.rovers() if r.is_active and r.pos is not None]
            if active:
                center = tuple(active[int(self.rng.integers(len(active)))].pos)
        if center is None:
            cells = sorted(model.traversable_cells) or [(0, 0)]
            center = cells[int(self.rng.integers(len(cells)))]
        self.center = center
        self.radius = None if cfg.zone_radius is None else int(cfg.zone_radius)
        self._zone_cells = [
            (x, y)
            for x in range(model.grid.width)
            for y in range(model.grid.height)
            if self.radius is None or hex_distance((x, y), center) <= self.radius
        ]

    def _draw_impacts(self) -> None:
        count = int(self.rng.poisson(float(self.config.intensity)))
        if not self._zone_cells:
            return
        for _ in range(count):
            position = self._zone_cells[int(self.rng.integers(len(self._zone_cells)))]
            power = float(self.rng.uniform(0.12, 0.26))
            if float(self.rng.random()) < 0.1:
                power = float(self.rng.uniform(0.3, 0.4))
            self.add_impact(position, power)

    def _record(self, event_type: str, **payload: Any) -> None:
        payload.setdefault("event_id", self.event_id)
        self.model.record_event(event_type, **payload)
        entry = {"type": event_type, "step": int(self.model.step_count)}
        entry.update(payload)
        self.history.append(entry)


__all__ = ["PHASES", "EnvironmentEvents", "Impact"]
