"""Stateful simulation runtime used by the local web API."""

from __future__ import annotations

import threading
from typing import Any

from config.config import SimulationConfig
from server.terrain_data import terrain_payload_from_model
from src.simulation.session import SimulationSession, snapshot_to_dict


class EventBusyError(RuntimeError):
    """A manual meteor trigger while another sky event is under way."""


class SimulationRuntime:
    """Owns one session, serializes access and caches the terrain payload."""

    def __init__(self, config: SimulationConfig) -> None:
        self.config = config
        self._lock = threading.RLock()
        self.session = SimulationSession(config)
        self._terrain_cache: dict[str, Any] | None = None
        self._terrain_seed: int | None = None

    def reset(self, seed: int | None = None) -> dict[str, Any]:
        with self._lock:
            previous_seed = getattr(self.session, "model", None)
            previous_seed = previous_seed.seed if previous_seed is not None else None
            snapshot = self.session.reset(seed=seed)
            new_seed = self.session.model.seed
            if new_seed != previous_seed or self._terrain_cache is None:
                self._terrain_cache = None
                self._terrain_seed = None
            return snapshot_to_dict(snapshot)

    def step(self) -> dict[str, Any]:
        with self._lock:
            return snapshot_to_dict(self.session.step())

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return snapshot_to_dict(self.session.snapshot())

    def trigger_meteor(
        self, *, false_alarm: bool = False, rover_id: int | None = None
    ) -> dict[str, Any]:
        """Start a sky warning (with or without a shower) and run one step.

        The zone lies around the rover ``rover_id`` (None: where the
        configuration puts it). Raises ``ValueError`` when meteor showers are
        disabled or there is no such rover.
        """

        with self._lock:
            environment = self.session.model.environment
            if not environment.enabled:
                raise ValueError(
                    "Meteor showers are disabled; start the server without --no-meteors"
                )
            center = None
            if rover_id is not None:
                rovers = {r.unique_id: r for r in self.session.model.rovers()}
                if rover_id not in rovers:
                    raise ValueError(f"There is no rover {rover_id}")
                center = rovers[rover_id].pos
            if not self.session.running:
                raise EventBusyError(
                    "The simulation has finished; reset it to trigger a sky event"
                )
            if environment.busy:
                left = (
                    f", {environment.cooldown_left} steps left"
                    if environment.phase == "cooldown"
                    else ""
                )
                raise EventBusyError(
                    f"A sky event is under way (phase {environment.phase}{left}); "
                    "wait until it is over"
                )
            if false_alarm:
                environment.trigger_warning_only(center)
            else:
                environment.trigger_shower(center)
            return snapshot_to_dict(self.session.step())

    def terrain_payload(self) -> dict[str, Any]:
        with self._lock:
            seed = self.session.model.seed
            if self._terrain_cache is None or self._terrain_seed != seed:
                self._terrain_cache = terrain_payload_from_model(
                    self.session.model
                )
                self._terrain_seed = seed
            return self._terrain_cache

    def metadata(self) -> dict[str, Any]:
        from src.navigation.registry import available_strategies

        with self._lock:
            return {
                "config": self.session.config.to_dict(),
                "config_hash": self.session.config.config_hash(),
                "strategies": available_strategies(),
                "running": self.session.running,
                "step": self.session.model.step_count,
            }


__all__ = ["SimulationRuntime"]
