"""Single-episode headless launcher.

Marek owns the final interactive/presentation orchestration.  This runner
already uses the public ``SimulationSession`` contract so a web or desktop
front-end can replace the print loop without touching the simulation core.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path

from config.cli import add_event_arguments, event_config_overrides
from config.config import MAP_SOURCES, SimulationConfig
from src.simulation.session import SimulationSession, snapshot_to_dict


def _configure_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run one Mars rover anxiety episode headlessly."
    )
    parser.add_argument("--config", type=Path, default=None)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--width", type=int, default=50)
    parser.add_argument("--height", type=int, default=50)
    parser.add_argument("--rovers", type=int, default=3)
    parser.add_argument(
        "--navigation-mode",
        choices=("scaffold", "online", "emotional", "fuzzy", "swarm_emotional"),
        default="scaffold",
    )
    parser.add_argument(
        "--mission-mode",
        choices=("exploration", "goal_navigation"),
        default="exploration",
    )
    parser.add_argument("--max-steps", type=int, default=None)
    parser.add_argument("--map", dest="map_source", default=None,
                        choices=MAP_SOURCES,
                        help="Terrain: mars (Jezero crater), atacama (Atacama Desert), "
                        "or procedural. The seed picks a real-map window or generates "
                        "procedural terrain.")
    parser.add_argument("--cell-m", type=float, default=None,
                        help="Size of one hex cell in metres (default: 50 mars, 20 atacama).")
    parser.add_argument("--output", type=Path, default=None)
    add_event_arguments(parser)
    parser.add_argument(
        "--gorges",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Enable procedural gorge and canyon generation (needs --map procedural).",
    )
    parser.add_argument(
        "--gorge-extent",
        choices=("full", "partial"),
        default=None,
        help="Procedural gorge extent: full trunk (default) or partial trunk.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    _configure_console()
    args = build_parser().parse_args(argv)
    config = (
        SimulationConfig.load(args.config)
        if args.config is not None
        else SimulationConfig()
    )
    config = replace(
        config,
        seed=args.seed,
        width=args.width,
        height=args.height,
        num_rovers=args.rovers,
        navigation_mode=args.navigation_mode,
        mission_mode=args.mission_mode,
        targets=None if args.mission_mode == "exploration" else config.targets,
        map_source=args.map_source or config.map_source,
        cell_m=args.cell_m if args.cell_m is not None else config.cell_m,
        procedural_gorges_enabled=(
            args.gorges if args.gorges is not None else config.procedural_gorges_enabled
        ),
        procedural_gorge_extent=args.gorge_extent or config.procedural_gorge_extent,
    )
    # Flags given on the command line override the --config file; the rest
    # of its meteor / conditioning settings is kept.
    config = replace(config, **event_config_overrides(args, config))
    config.validate()

    # TODO(Marek): final presentation orchestration and mission presets.
    # Keep this CLI contract stable; the session/API/viewer are ready.
    try:
        session = SimulationSession(config)
        snapshot = session.run(max_steps=args.max_steps)
    except NotImplementedError as error:
        print(str(error), file=sys.stderr)
        return 2

    print(
        f"seed={snapshot.seed} step={snapshot.step} "
        f"mode={snapshot.navigation_mode}/{snapshot.mission_mode} "
        f"scientific={snapshot.is_scientific}"
    )
    print(
        f"termination={snapshot.termination_reason} "
        f"coverage={snapshot.metrics.get('coverage_discovered', 0):.3f} "
        f"success={snapshot.metrics.get('mission_success')}"
    )
    for rover in snapshot.rovers:
        print(
            f"R{rover.rover_id} pos={rover.position} "
            f"battery={rover.battery:5.1f} stress={rover.stress_level:5.1f} "
            f"wheel={rover.wheel_condition:5.1f} hull={rover.hull_condition:5.1f} "
            f"status={rover.mission_status:16s} fear={rover.fear_records}"
        )

    environment = session.model.environment
    if environment.enabled:
        print(
            f"meteors: showers={environment.showers} "
            f"false_alarms={environment.false_alarms} "
            f"impacts={environment.impacts_total}"
        )

    output = args.output or Path("results") / f"single_seed_{snapshot.seed}"
    output.mkdir(parents=True, exist_ok=True)
    episode = snapshot_to_dict(snapshot)
    # The snapshot keeps only the last events; the complete history of the
    # sky and of every rover's conditioning trials goes alongside.
    episode["environment_history"] = environment.history
    episode["event_log"] = session.model.event_log
    episode["cue_trials"] = {
        str(rover.unique_id): list(getattr(rover, "cue_trials", []))
        for rover in session.model.rovers()
    }
    (output / "episode.json").write_text(
        json.dumps(episode, indent=2, sort_keys=True, default=str),
        encoding="utf-8",
    )
    print(f"Wrote {output / 'episode.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
