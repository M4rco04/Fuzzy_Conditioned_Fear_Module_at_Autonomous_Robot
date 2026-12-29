"""Command-line options for the sudden hazards and conditioned fear.

Shared by ``uv run server`` and ``uv run simulate`` so the flags mean the
same in both (``uv run study`` sets the hazards of its protocols itself).
Every hazard has the same set of flags (``--storms``, ``--storm-trigger``,
``--storm-rate``, ...); the meteor ones keep their older spelling
(``--meteors``, ``--meteor-schedule``, ``--false-alarm-schedule``).
"""

from __future__ import annotations

import argparse
from dataclasses import replace
from typing import Any

from config.config import (
    EVENT_TRIGGERS,
    CollapseConfig,
    ConditionedFearConfig,
    MeteorConfig,
    RockfallConfig,
    SimulationConfig,
    StormConfig,
)

# name in SimulationConfig -> (config class, what one event is, its danger)
HAZARD_FLAGS = {
    "storm": (StormConfig, "a darkened sky", "lightning strikes"),
    "rockfall": (RockfallConfig, "a tremor of the ground", "rocks falling from the walls of a gorge"),
    "collapse": (CollapseConfig, "the rim tilting and cracking", "the edge breaking off"),
}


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


def _zone(flag: str, zone: Any) -> Any:
    if zone in ("random", "rover"):
        return zone
    try:
        x, y = (int(v) for v in str(zone).split(","))
    except ValueError as error:
        raise SystemExit(f"{flag} must be random, rover or x,y (got {zone!r})") from error
    return (x, y)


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
        choices=EVENT_TRIGGERS,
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
        help="Conditioned fear of the warning signals (default: on when any "
        "hazard is switched on by a flag).",
    )
    group.add_argument("--cue-learning-rate", type=float, default=None,
                       help="Rescorla-Wagner learning rate per paired event "
                       f"(default {conditioned.learning_rate}).")
    group.add_argument("--cue-extinction-rate", type=float, default=None,
                       help="Extinction rate per signal without the danger "
                       f"(default {conditioned.extinction_rate}).")

    group = parser.add_argument_group("storms, rockfalls and edge collapses")
    for name, (config_cls, signal, danger) in HAZARD_FLAGS.items():
        defaults = config_cls()
        group.add_argument(
            f"--{name}s",
            action=argparse.BooleanOptionalAction,
            default=None,
            help=f"{danger.capitalize()} preceded by {signal} (default off; the viewer "
            f"still starts one on its button, unless --no-{name}s).",
        )
        group.add_argument(
            f"--{name}-trigger",
            choices=EVENT_TRIGGERS,
            default=None,
            help=f"random, scheduled (--{name}-schedule) or manual (default {defaults.trigger}).",
        )
        rate_help = {
            "collapse": "Chance per step on the rim that the edge under a rover starts to give way",
            "rockfall": "Chance per step at the bottom of a gorge that rocks start to fall over a rover",
        }.get(name, "Chance per idle step that a warning starts")
        group.add_argument(
            f"--{name}-rate",
            type=float,
            default=None,
            help=f"{rate_help} (random trigger; default {defaults.rate_per_step}).",
        )
        group.add_argument(
            f"--{name}-schedule",
            type=_steps,
            default=None,
            help=f"Steps at which {signal} followed by {danger} starts.",
        )
        group.add_argument(
            f"--{name}-false-alarm-schedule",
            type=_steps,
            default=None,
            help=f"Steps at which {signal} comes without {danger}.",
        )
        group.add_argument(
            f"--{name}-zone",
            default=None,
            help=f"Centre of the zone: random, rover or x,y (default {defaults.zone_center}).",
        )
    group.add_argument(
        "--storm-intensity",
        type=float,
        default=None,
        help=f"Mean number of lightning strikes per storm step (default {StormConfig().intensity}).",
    )
    group.add_argument(
        "--steep-fall-probability",
        type=float,
        default=None,
        help="Chance that a rover entering a steep slope falls (default: its "
        "slope decides, or the traction model when it is on).",
    )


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
        meteor["zone_center"] = _zone("--meteor-zone", args.meteor_zone)

    overrides: dict[str, Any] = {"meteor": replace(base.meteor, **meteor)}
    switched_on = bool(args.meteors)
    for name in HAZARD_FLAGS:
        changes: dict[str, Any] = {}
        enabled = getattr(args, f"{name}s", None)
        if enabled is not None:
            changes["enabled"] = bool(enabled)
            switched_on = switched_on or bool(enabled)
        trigger = getattr(args, f"{name}_trigger", None)
        if trigger is not None:
            changes["trigger"] = trigger
        rate = getattr(args, f"{name}_rate", None)
        if rate is not None:
            changes["rate_per_step"] = float(rate)
        schedule = getattr(args, f"{name}_schedule", None)
        if schedule is not None:
            changes["schedule"] = tuple(schedule)
        false_alarms = getattr(args, f"{name}_false_alarm_schedule", None)
        if false_alarms is not None:
            changes["false_alarm_schedule"] = tuple(false_alarms)
        zone = getattr(args, f"{name}_zone", None)
        if zone is not None:
            changes["zone_center"] = _zone(f"--{name}-zone", zone)
        if name == "storm" and getattr(args, "storm_intensity", None) is not None:
            changes["intensity"] = float(args.storm_intensity)
        overrides[name] = replace(getattr(base, name), **changes)

    conditioned: dict[str, Any] = {}
    if args.conditioned_fear is not None:
        conditioned["enabled"] = bool(args.conditioned_fear)
    elif switched_on:
        conditioned["enabled"] = True
    if args.cue_learning_rate is not None:
        conditioned["learning_rate"] = float(args.cue_learning_rate)
    if args.cue_extinction_rate is not None:
        conditioned["extinction_rate"] = float(args.cue_extinction_rate)
    overrides["conditioned_fear"] = replace(base.conditioned_fear, **conditioned)
    fall = getattr(args, "steep_fall_probability", None)
    if fall is not None:
        overrides["steep_slope_fall_probability"] = float(fall)
    return overrides


__all__ = ["HAZARD_FLAGS", "add_event_arguments", "event_config_overrides"]
