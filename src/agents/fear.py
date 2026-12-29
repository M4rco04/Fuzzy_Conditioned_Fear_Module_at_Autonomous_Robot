"""Fear memory records and matching helpers."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

from src.model.types import RGB, Position, clamp, rgb_distance

FearSource = Literal["self", "radio", "context", "mixed"]


@dataclass
class FearRecord:
    """One imprinted visual signature.

    ``intensity`` is normalized to 0..1.  ``source_position`` lets the
    visualization and result tables explain where a radio fear came from.
    """

    signature: RGB
    intensity: float = 1.0
    visits: int = 1
    last_seen_step: int = 0
    source_position: Position | None = None
    source: FearSource = "self"

    def __post_init__(self) -> None:
        self.signature = tuple(int(channel) for channel in self.signature)  # type: ignore[assignment]
        self.intensity = clamp(self.intensity, 0.0, 1.0)


@dataclass(frozen=True)
class FearView:
    """Immutable, decayed view of a fear record for navigation."""

    signature: RGB
    intensity: float
    last_seen_step: int
    source_position: Position | None
    source: str


def find_matching_record(
    records: dict[RGB, FearRecord] | dict[RGB, FearView],
    signature: RGB,
    tolerance: float,
) -> tuple[RGB, FearRecord | FearView] | None:
    """Find the nearest signature within ``tolerance``."""

    best: tuple[float, RGB, FearRecord | FearView] | None = None
    for key, record in records.items():
        distance = rgb_distance(key, signature)
        if distance <= tolerance and (best is None or distance < best[0]):
            best = (distance, key, record)
    if best is None:
        return None
    return (best[1], best[2])


def effective_intensity(
    record: FearRecord,
    *,
    current_step: int,
    decay: float,
    persistence: float = 0.0,
) -> float:
    """Intensity of a fear ``age`` steps after its last imprint.

    The fear fades at the rate ``decay * (1 - persistence * I)``: the
    stronger it is, the slower it fades, and the faster once it has grown
    weak. The solution of ``dI/dt = -decay * I * (1 - persistence * I)``:

        I(age) = I0 * f / (1 - p * I0 + p * I0 * f),  f = exp(-decay * age)

    ``persistence`` = 0 gives the plain exponential decay ``I0 * f``; it must
    stay below 1, or a full fear would never fade.
    """

    age = max(0, int(current_step) - int(record.last_seen_step))
    fade = math.exp(-max(0.0, decay) * age)
    strength = clamp(persistence, 0.0, 1.0) * record.intensity
    return record.intensity * fade / (1.0 - strength + strength * fade)


def fear_cost(
    record: FearRecord,
    *,
    current_step: int,
    decay: float,
    weight: float,
    persistence: float = 0.0,
) -> float:
    return weight * effective_intensity(
        record, current_step=current_step, decay=decay, persistence=persistence
    )


__all__ = [
    "FearRecord",
    "FearSource",
    "FearView",
    "effective_intensity",
    "fear_cost",
    "find_matching_record",
]
