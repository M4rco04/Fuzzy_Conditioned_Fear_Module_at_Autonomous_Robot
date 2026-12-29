"""Regression baseline: episode metrics of the default settings.

Recorded before the meteor and conditioned-fear extension, and again when the
rover stopped charging next to a dust storm while its battery covers the way
out (``solar_reserve``, ``src/navigation/energy.py``). That rule changed only
the runs in which the time spent charging changed; the others stayed equal.
Recorded again when strong fears of the terrain came to fade slower
(``fear_persistence`` = 0.8, 18 December 2026): only ``swarm_emotional/1``
changed; with ``fear_persistence`` = 0 every run equals the previous record.

``python -m tests.baseline`` rewrites ``tests/data/baseline_metrics.json``;
run it only on a commit whose behaviour is the reference.
"""

from __future__ import annotations

import json
from pathlib import Path

from config.config import SimulationConfig
from src.analytics.metrics import collect_episode_metrics
from src.model.model import MarsSimulation

BASELINE_PATH = Path(__file__).parent / "data" / "baseline_metrics.json"
MODES = ("online", "emotional", "fuzzy", "swarm_emotional")
SEEDS = (0, 1, 2)
MAX_STEPS = 150


def baseline_runs(**overrides) -> dict[str, dict]:
    """Run every mode and seed; key ``"<mode>/<seed>"``."""

    result: dict[str, dict] = {}
    for mode in MODES:
        for seed in SEEDS:
            config = SimulationConfig(
                width=30,
                height=30,
                seed=seed,
                num_rovers=2,
                navigation_mode=mode,
                mission_mode="exploration",
                max_steps=MAX_STEPS,
                **overrides,
            )
            model = MarsSimulation(config=config)
            while model.running:
                model.step()
            metrics = collect_episode_metrics(model)
            metrics["terrain_hash"] = model.terrain_hash()
            result[f"{mode}/{seed}"] = json.loads(json.dumps(metrics))
    return result


if __name__ == "__main__":  # pragma: no cover - maintenance script
    BASELINE_PATH.write_text(
        json.dumps(baseline_runs(), indent=1, sort_keys=True), encoding="utf-8"
    )
    print(f"wrote {BASELINE_PATH}")
