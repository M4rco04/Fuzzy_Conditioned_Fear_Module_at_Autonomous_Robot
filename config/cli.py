"""Command-line options for meteor showers and conditioned fear.

Shared by ``uv run server``, ``uv run simulate`` and ``uv run study`` so the
flags mean the same everywhere.
"""

from __future__ import annotations

import argparse
from dataclasses import replace
from typing import Any

from config.config import (
    METEOR_TRIGGERS,
    ConditionedFearConfig,
    MeteorConfig,
    SimulationConfig,
)


def _steps(text: str) -> tuple[int, ...]:
    text = text.strip()
    if not text:
        return ()
    try:
        return tuple(int(part) for part in text.split(","))
    except ValueError as error:
        raise argparse.ArgumentTypeError(
            f"expected comma-separated steps, e.g. 40,120 (got {text!r})"
        ) from error


def add_event_arguments(parser: argparse.ArgumentParser) -> None:
    # Every default is None ("not given"): a flag left out keeps the value of
    # the base configuration (a --config file or the dataclass defaults).
    meteor, conditioned = MeteorConfig(), ConditionedFearConfig()
    group = parser.add_argument_group("meteor showers and conditioned fear")
    group.add_argument(
        "--meteors",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Meteor showers preceded by a warning sign in the sky (default off; "
        "the viewer still starts one on the button, unless --no-meteors).",
    )
    group.add_argument(
        "--meteor-trigger",
        choices=METEOR_TRIGGERS,
        default=None,
        help="random (rate per step), scheduled (--meteor-schedule) or manual "
        f"(API / panel buttons only). Default {meteor.trigger}.",
    )
    group.add_argument("--meteor-rate", type=float, default=None,
                       help="Chance per idle step that a warning starts (random trigger; "
                       f"default {meteor.rate_per_step}).")
    group.add_argument("--meteor-schedule", type=_steps, default=None,
                       help="Steps at which a warning followed by a shower starts, e.g. 40,120.")
    group.add_argument("--false-alarm-schedule", type=_steps, default=None,
                       help="Steps at which a warning without a shower starts, e.g. 200,240.")
    group.add_argument("--meteor-intensity", type=float, default=None,
                       help=f"Mean number of impacts per shower step (default {meteor.intensity}).")
    group.add_argument("--meteor-zone", default=None,
                       help="Centre of the shower zone: random, rover or x,y (default random).")
    group.add_argument(
        "--conditioned-fear",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Conditioned fear of the sky sign (default: on with --meteors).",
    )
    group.add_argument("--cue-learning-rate", type=float, default=None,
                       help="Rescorla-Wagner learning rate per paired shower "
                       f"(default {conditioned.learning_rate}).")
    group.add_argument("--cue-extinction-rate", type=float, default=None,
                       help="Extinction rate per warning without a shower "
                       f"(default {conditioned.extinction_rate}).")


def event_config_overrides(
    args: argparse.Namespace, base: SimulationConfig | None = None
) -> dict[str, Any]:
    """``SimulationConfig`` keyword arguments for the flags that were given.

    Starts from ``base`` (e.g. a ``--config`` file), so settings the command
    line does not mention, such as ``warning_steps``, are kept.
    """

    base = base or SimulationConfig()
    meteor: dict[str, Any] = {}
    if args.meteors is not None:
        meteor["enabled"] = bool(args.meteors)
    if args.meteor_trigger is not None:
        meteor["trigger"] = args.meteor_trigger
    if args.meteor_rate is not None:
        meteor["rate_per_step"] = float(args.meteor_rate)
    if args.meteor_schedule is not None:
        meteor["schedule"] = tuple(args.meteor_schedule)
    if args.false_alarm_schedule is not None:
        meteor["false_alarm_schedule"] = tuple(args.false_alarm_schedule)
    if args.meteor_intensity is not None:
        meteor["intensity"] = float(args.meteor_intensity)
    if args.meteor_zone is not None:
        zone: Any = args.meteor_zone
        if zone not in ("random", "rover"):
            try:
                x, y = (int(v) for v in str(zone).split(","))
            except ValueError as error:
                raise SystemExit(
                    f"--meteor-zone must be random, rover or x,y (got {zone!r})"
                ) from error
            zone = (x, y)
        meteor["zone_center"] = zone
    conditioned: dict[str, Any] = {}
    if args.conditioned_fear is not None:
        conditioned["enabled"] = bool(args.conditioned_fear)
    elif args.meteors:
        conditioned["enabled"] = True
    if args.cue_learning_rate is not None:
        conditioned["learning_rate"] = float(args.cue_learning_rate)
    if args.cue_extinction_rate is not None:
        conditioned["extinction_rate"] = float(args.cue_extinction_rate)
    return {
        "meteor": replace(base.meteor, **meteor),
        "conditioned_fear": replace(base.conditioned_fear, **conditioned),
    }


__all__ = ["add_event_arguments", "event_config_overrides"]
