"""Stateful simulation runtime used by the local web API."""

from __future__ import annotations

import threading
from typing import Any

from config.config import SimulationConfig
from server.terrain_data import terrain_payload_from_model
from src.simulation.session import SimulationSession, snapshot_to_dict


class EventBusyError(RuntimeError):
    """A manual hazard trigger while an event of that kind is under way."""


# Hazards the viewer can start, with the words its messages use.
HAZARD_LABELS = {
    "meteor": ("Meteor showers", "--meteors"),
    "storm": ("Storms", "--storms"),
    "rockfall": ("Rockfalls", "--rockfalls"),
    "collapse": ("Edge collapses", "--collapses"),
}


class SimulationRuntime:
    """Owns one session, serializes access and caches the terrain payload."""

    def __init__(self, config: SimulationConfig) -> None:
        self.config = config
        self._lock = threading.RLock()
        self.session = SimulationSession(config)
        self._terrain_cache: dict[str, Any] | None = None
        # (seed, terrain version) the cached payload was made for: rocks and
        # collapsing edges change the terrain during a run.
        self._terrain_seed: tuple[int, int] | None = None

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
        """Start a sky warning (with or without a shower) and run one step."""

        return self.trigger_hazard("meteor", false_alarm=false_alarm, rover_id=rover_id)

    def trigger_hazard(
        self, kind: str, *, false_alarm: bool = False, rover_id: int | None = None
    ) -> dict[str, Any]:
        """Start a warning of hazard ``kind`` (with or without its danger) and
        run one step.

        The zone lies around the rover ``rover_id`` (None: where the
        configuration puts it); a rockfall goes to the foot of the gorge wall
        nearest to it, a collapse to the nearest rim. Raises ``ValueError`` when the
        hazard is disabled, cannot happen on this map or there is no such
        rover, and ``EventBusyError`` while an event of that kind (for the sky:
        any sky event) is under way.
        """

        if kind not in HAZARD_LABELS:
            raise ValueError(f"Unknown hazard {kind!r}; one of {sorted(HAZARD_LABELS)}")
        label, flag = HAZARD_LABELS[kind]
        with self._lock:
            model = self.session.model
            hazard = model.hazards[kind]
            if not hazard.enabled:
                raise ValueError(f"{label} are disabled; start the server without --no-{flag[2:]}")
            if getattr(hazard, "available", True) is False:
                needs = getattr(hazard, "NEEDS", "steep walls")
                raise ValueError(f"{label} need {needs}, and this map has none")
            center = None
            if rover_id is not None:
                rovers = {r.unique_id: r for r in model.rovers()}
                if rover_id not in rovers:
                    raise ValueError(f"There is no rover {rover_id}")
                center = rovers[rover_id].pos
            sky = hazard.SKY
            if not self.session.running:
                what = "a sky event" if sky else "a hazard"
                raise EventBusyError(f"The simulation has finished; reset it to trigger {what}")
            # The sky shows one sign at a time: the other sky hazard must be
            # neither warning nor raging (its cooldown does not matter).
            blocking = [hazard] + [
                other
                for other in model.hazards.values()
                if sky
                and other is not hazard
                and other.SKY
                and other.phase in ("warning", other.ACTIVE)
            ]
            for event in blocking:
                if event.busy:
                    left = (
                        f", {event.cooldown_left} steps left"
                        if event.phase == "cooldown"
                        else ""
                    )
                    what = "A sky event" if sky else f"A {kind} event"
                    raise EventBusyError(
                        f"{what} is under way (phase {event.phase}{left}); "
                        "wait until it is over"
                    )
            if false_alarm:
                hazard.trigger_false_alarm(center)
            else:
                hazard.trigger_event(center)
            return snapshot_to_dict(self.session.step())

    def terrain_payload(self) -> dict[str, Any]:
        with self._lock:
            model = self.session.model
            key = (int(model.seed), int(getattr(model, "terrain_version", 0)))
            if self._terrain_cache is None or self._terrain_seed != key:
                self._terrain_cache = terrain_payload_from_model(model)
                self._terrain_seed = key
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
