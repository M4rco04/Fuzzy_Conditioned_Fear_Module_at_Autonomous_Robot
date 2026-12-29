"""Conditioned fear of the ground signals: the tremor before a rockfall and
the tilt before an edge collapse.

The sky signs are camera readings, matched by colour (``cue_memory`` of the
rover). A ground signal is felt by the inertial sensors or not, so each one
has a single association ``V`` here. The learning rules are those of the sky
sign (``ConditionedFearConfig``): one trial per event; paired when the danger
of that event reached the rover (a Rescorla-Wagner step, or a one-act imprint
after a homeostat alarm caused by it), unpaired when the signal came without
it (extinction). From ``response_threshold`` the association triggers the
reflex: get away from the steep walls.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

# Ground signal -> the hazard it warns of (a name of ``SimulationConfig``).
GROUND_SIGNALS = {"tremor": "rockfall", "tilt": "collapse"}


@dataclass
class GroundCue:
    """Association of one ground signal with the danger that follows it."""

    name: str
    hazard: str
    # V when last changed, and the step of that change (time decay).
    value: float = 0.0
    last_step: int = 0
    visits: int = 0
    source: str = "self"
    # The signal is felt in this step.
    felt: bool = False
    trial: dict[str, Any] | None = None
    trials: list[dict[str, Any]] = field(default_factory=list)
    paired_trials: int = 0
    unpaired_trials: int = 0
    imprints_one_act: int = 0
    # Events learnt from already (own trial or a peer's radio message).
    events: set[int] = field(default_factory=set)

    def association(self, step: int, decay: float) -> float:
        """``V * exp(-decay * age)``, as the records of the terrain fear."""

        if self.value <= 0.0:
            return 0.0
        age = max(0, int(step) - int(self.last_step))
        return self.value * math.exp(-max(0.0, float(decay)) * age)


__all__ = ["GROUND_SIGNALS", "GroundCue"]
