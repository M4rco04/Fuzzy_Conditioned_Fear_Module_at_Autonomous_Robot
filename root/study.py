"""Publication study: controls, ablations, sensitivity and camera noise.

All experiments use **held-out maps** (seeds from ``--base-seed``, default
1000) that were not used while the model parameters were calibrated
(``uv run tune`` uses seeds 0-99), and the frozen default parameters from
``config/config.py``. ``--map`` picks the terrain (Jezero crater on Mars by
default, or the Atacama Desert).

Parts:
  swarm        - which part of the swarm helps: more rovers, a shared map,
                 or shared fear?
  ablation     - what each element of the anxiety model contributes
  sensitivity  - how results change with S_crit, fear weight and fear decay
  noise        - survival as a function of camera RGB noise
  conditioning - meteor showers preceded by a sky sign: acquisition,
                 response and extinction of the conditioned fear (an
                 extension, not in the papers; only on request)
  meteors      - survival against the number of meteorites: no reaction to
                 the sky, unconditioned fear only and conditioned fear, all
                 with the same fuzzy terrain rules (only on request)
  hazards      - all four sudden hazards at once (meteors, storms,
                 rockfalls, edge collapses; random, at the default rates,
                 around the rover) on the Mars, Atacama and procedural gorge
                 maps, for the standard, emotional, fuzzy and hybrid rover
                 (also with conditioning off) and the swarm, in both missions
                 (only on request; ``--map`` does not apply, the part runs
                 all three)

Example:
    uv run study --runs 100 --sens-runs 50 --workers 6
    uv run study --parts conditioning -n 10 --workers 2
    uv run study --parts meteors -n 200 --workers 12
    uv run study --parts hazards -n 200 --workers 14 --output results/study_hazards
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import Any

import pandas as pd

from config.config import (
    MAP_SOURCES,
    CollapseConfig,
    ConditionedFearConfig,
    HomeostatConfig,
    MeteorConfig,
    RockfallConfig,
    SimulationConfig,
    StormConfig,
)
from root.analyze import TESTS, _map_text, _run_one
from src.analytics.benchmark import rate_interval

PLAIN, ANXIETY = "Plain", "Anxiety"

# (condition, navigation mode, rovers, config overrides)
SWARM_CONDITIONS: list[tuple[str, str, int, dict[str, Any]]] = [
    ("Plain ×1", "online", 1, {}),
    ("Anxiety ×1", "emotional", 1, {}),
    ("Fuzzy rules ×1", "fuzzy", 1, {}),
    ("Plain ×3", "online", 3, {}),
    ("Anxiety ×3 (no radio)", "emotional", 3, {}),
    ("Swarm: shared map only", "swarm_emotional", 3, {"swarm_share_fear": False}),
    ("Swarm: map + fear", "swarm_emotional", 3, {}),
]

ABLATIONS: list[tuple[str, dict[str, Any]]] = [
    ("Full model", {}),
    ("Spec. homeostat (wear, S_crit 75)", {"homeostat": HomeostatConfig.specification()}),
    ("Smoothed-stress trigger", {"homeostat": HomeostatConfig(imprint_on_instantaneous=False)}),
    ("No slip alarm", {"homeostat": HomeostatConfig(slip_alarm_steps=0)}),
    ("No accumulated-stress alarm", {"homeostat": HomeostatConfig(chronic_alarm=0.0)}),
    ("No context imprint", {"context_imprint_weight": 0.0}),
    ("No fear decay", {"fear_decay": 0.0}),
    ("No crossing limit in exploration", {"explore_max_aversion": 1000.0}),
    ("No look before step", {"look_before_step": False}),
    ("All-or-nothing fear (no grading)", {"homeostat": HomeostatConfig(graded_fear=False)}),
    ("Leaky accumulated stress (0.9)", {"homeostat": HomeostatConfig(chronic_retention=0.9)}),
    ("No stress-driven risk aversion", {"stress_risk_aversion": 0.0}),
    ("Risk-neutral route cost", {"risk_aversion": 0.0, "stress_risk_aversion": 0.0}),
]

SENSITIVITY: dict[str, tuple[str, list[float], float]] = {
    # parameter: (label, values, default)
    "s_crit": ("Stress threshold S_crit", [30, 40, 50, 55, 65, 75], 55),
    "fear_weight": ("Fear weight (cost per feared cell)", [5, 10, 20, 30, 60, 100], 30),
    "fear_decay": ("Fear decay per step", [0.0, 0.0025, 0.005, 0.01, 0.02, 0.05], 0.005),
    "alpha_safe": ("Safe slope alpha_safe [deg] (traction limit 19.7)", [14, 16, 18, 20, 22, 25], 20),
}

NOISE_LEVELS = [0.0, 2.5, 5.0, 10.0, 15.0, 20.0, 30.0]
NOISE_VARIANTS = [("Plain ×1", "online", 1), ("Anxiety ×1", "emotional", 1), ("Swarm ×3", "swarm_emotional", 3)]


# Conditioning protocol (exploration, 500 steps): four showers announced by
# the sky sign (acquisition; from the 2nd-3rd on the sign alone sends the
# rover to shelter), five signs without a shower (extinction), one more
# shower after extinction (the anticipation is gone). Each shower falls around
# a rover; events are 50 steps apart (longer than warning + shower + cooldown).
CONDITIONING_SHOWERS = (30, 80, 130, 180, 480)
CONDITIONING_FALSE_ALARMS = (230, 280, 330, 380, 430)
# Showers after which the sign has been learnt (exposure compared there).
LEARNT_SHOWERS = (2, 3, 4)
NO_CONDITIONING = "Anxiety ×1, no conditioning"
CONDITIONING_METEOR = MeteorConfig(
    enabled=True,
    trigger="scheduled",
    schedule=CONDITIONING_SHOWERS,
    false_alarm_schedule=CONDITIONING_FALSE_ALARMS,
    zone_center="rover",
)
CONDITIONED = "Anxiety ×1 + conditioning"
# The fuzzy terrain rules with the same conditioned fear of
# the sky as the conditioned anxious rover.
HYBRID_SKY = "Hybrid ×1 + conditioning"
CONDITIONING_CONDITIONS: list[tuple[str, str, int, bool]] = [
    # (condition, navigation mode, rovers, conditioned fear on)
    ("Plain ×1", "online", 1, False),
    ("Fuzzy rules ×1", "fuzzy", 1, False),
    (NO_CONDITIONING, "emotional", 1, False),
    (CONDITIONED, "emotional", 1, True),
    ("Swarm ×3 + conditioning", "swarm_emotional", 3, True),
    (HYBRID_SKY, "hybrid", 1, True),
]
# (A, B, measure): paired tests of the conditioning part.
CONDITIONING_COMPARISONS = [
    # Conditioned fear against none (only it sends a rover to a shelter).
    (NO_CONDITIONING, CONDITIONED, "exposed_learnt"),
    (NO_CONDITIONING, CONDITIONED, "exposed_after_extinction"),
    (NO_CONDITIONING, CONDITIONED, "damage_per_shower"),
    ("Fuzzy rules ×1", CONDITIONED, "shelter_per_false_alarm"),
    ("Fuzzy rules ×1", CONDITIONED, "exposed_learnt"),
    ("Plain ×1", CONDITIONED, "rovers_survived"),
    # The whole fear module on top of the same fuzzy terrain rules.
    ("Fuzzy rules ×1", HYBRID_SKY, "exposed_learnt"),
    ("Fuzzy rules ×1", HYBRID_SKY, "rovers_survived"),
]
CUE_CHECKPOINT = 10  # steps between saved points of the association curve

# Survival against the number of meteorites: 1-8 meteorites per shower step
# (``MeteorConfig.intensity``, 8-64 per shower) in two protocols, the one of
# the conditioning part (five showers, five signs alone that extinguish the
# fear, a last shower) and ten showers without a false alarm. Both
# conditions are the hybrid rover, so they drive by the same fuzzy terrain
# rules and differ only in the reaction to the sky: none at all (conditioning
# off, as the fuzzy rover) and conditioned fear (a learnt sign triggers the
# flight to a shelter).
METEOR_INTENSITIES = (1.0, 2.0, 3.0, 4.0, 6.0, 8.0)
METEOR_PROTOCOLS: list[tuple[str, tuple[int, ...], tuple[int, ...]]] = [
    # (protocol, showers, signs without a shower)
    ("5 showers + 5 false alarms", CONDITIONING_SHOWERS, CONDITIONING_FALSE_ALARMS),
    ("10 showers", tuple(range(30, 500, 50)), ()),
]
NO_SKY_RESPONSE = "No sky response"
CONDITIONED_FEAR = "Conditioned fear"
METEOR_CONDITIONS: list[tuple[str, str, ConditionedFearConfig]] = [
    # (condition, navigation mode, sky response)
    (NO_SKY_RESPONSE, "hybrid", ConditionedFearConfig(enabled=False)),
    (CONDITIONED_FEAR, "hybrid", ConditionedFearConfig(enabled=True)),
]
# (A, B): what B adds to A, tested at every number of meteorites.
METEOR_COMPARISONS = [
    (NO_SKY_RESPONSE, CONDITIONED_FEAR),
]


# All four sudden hazards at once, started at random at the default rates
# (HAZARD_RATE_FACTOR) and around the rover: a meteor shower or a storm
# centred on it, rocks from the walls of a gorge onto it at the bottom of the
# gorge (never beside a lone rock), an edge that gives way under it on a rim.
# So every event is a trial the rover can learn from (a sign seen while the
# danger falls far away would be an unpaired trial, i.e. extinction). The
# sky warns longer than by default (HAZARD_SKY_WARNING_STEPS instead of 3): a
# rover that learnt the sign has the time to reach the rocks before the
# shower or the storm comes. Rockfalls and edge collapses keep their warnings (2 steps).
# The default zones and damage. One rover (the swarm: three), both missions,
# the three test terrains. The rover types differ in the reaction: the
# standard and the fuzzy rovers have no fear module and react to no hazard
# (the fuzzy rules value only the terrain); the emotional and hybrid rovers
# and the swarm learn the warning signals (one pairing is enough), and only
# this conditioned fear makes them flee (to the rocks from meteors and
# lightning, away from the walls from rocks and a breaking edge); the emotional rovers learn the terrain too, the hybrid one knows
# it from the fuzzy rules. The swarm: three
# emotional rovers sharing their map and fears by radio; a shower or a storm
# is centred on one of them at random, rocks and edges start under any of
# them, and survival and route completion are per rover.
HAZARD_RATE_FACTOR = 1.0
HAZARD_SKY_WARNING_STEPS = 5
HAZARD_MAPS: list[tuple[str, dict[str, Any]]] = [
    # (terrain, config overrides); cell size: each map's default
    ("Mars (Jezero crater)", {"map_source": "mars", "procedural_gorges_enabled": False, "cell_m": None}),
    ("Atacama Desert", {"map_source": "atacama", "procedural_gorges_enabled": False, "cell_m": None}),
    ("Procedural gorge", {"map_source": "procedural", "procedural_gorges_enabled": True, "cell_m": None}),
]
STANDARD, EMOTIONAL, SWARM, FUZZY, HYBRID = "Standard", "Emotional", "Swarm", "Fuzzy", "Hybrid"
HAZARD_CONDITIONS: list[tuple[str, str, int, dict[str, Any]]] = [
    # (condition, navigation mode, rovers, config overrides)
    (STANDARD, "online", 1, {}),
    (EMOTIONAL, "emotional", 1, {}),
    (SWARM, "swarm_emotional", 3, {}),
    (FUZZY, "fuzzy", 1, {}),
    (HYBRID, "hybrid", 1, {}),
]
ALL_HAZARDS: dict[str, Any] = {
    "meteor": MeteorConfig(
        enabled=True, zone_center="rover", rate_per_step=HAZARD_RATE_FACTOR * MeteorConfig().rate_per_step,
        warning_steps=HAZARD_SKY_WARNING_STEPS,
    ),
    "storm": StormConfig(
        enabled=True, zone_center="rover", rate_per_step=HAZARD_RATE_FACTOR * StormConfig().rate_per_step,
        warning_steps=HAZARD_SKY_WARNING_STEPS,
    ),
    "rockfall": RockfallConfig(enabled=True, rate_per_step=HAZARD_RATE_FACTOR * RockfallConfig().rate_per_step),
    "collapse": CollapseConfig(enabled=True, rate_per_step=HAZARD_RATE_FACTOR * CollapseConfig().rate_per_step),
    "conditioned_fear": ConditionedFearConfig(enabled=True),
}
# (A, B, what B - A isolates), tested per terrain and mission.
HAZARD_COMPARISONS = [
    (STANDARD, FUZZY, "expert rules for the terrain"),
    (STANDARD, EMOTIONAL, "learnt terrain fear + conditioned fear"),
    (FUZZY, HYBRID, "conditioned fear on top of the rules"),
    (EMOTIONAL, HYBRID, "expert rules instead of learnt terrain fear"),
    (EMOTIONAL, SWARM, "three emotional rovers sharing map and fears (per rover; terrain: the whole swarm)"),
]
# Causes of a loss: the four hazards and the rest (terrain, wheels, battery).
HAZARD_LOSSES = ("meteors", "lightning", "rockfall", "collapse", "other")
# Hazard -> its warning signal (``src/analytics/metrics.py``) and the column
# counting its events (dangers that came, false alarms not included).
HAZARD_SIGNALS = {"meteor": "sky_sign", "storm": "storm_sky", "rockfall": "tremor", "collapse": "tilt"}
HAZARD_EVENTS = {"meteor": "meteor_showers", "storm": "storm_events", "rockfall": "rockfall_events",
                 "collapse": "collapse_events"}
# Time courses saved per simulation every HAZARD_CHECKPOINT steps: rovers
# operational [%], terrain discovered [%], mean stress and the association of
# each warning signal (mean over the rovers still operational).
HAZARD_CHECKPOINT = 25
HAZARD_SERIES = ("op", "cov", "stress", "hull", "wheels", *(f"v_{signal}" for signal in HAZARD_SIGNALS.values()))
# Association of each warning signal after the 1st ... HAZARD_TRIALS-th event
# of its hazard a rover lived through (one conditioning trial per event).
HAZARD_TRIALS = 4


def _apply(config: SimulationConfig, overrides: dict[str, Any]) -> SimulationConfig:
    homeostat = overrides.get("homeostat")
    rest = {k: v for k, v in overrides.items() if k != "homeostat"}
    for name in ("s_crit", "alpha_safe"):
        if name in rest:
            homeostat = replace(homeostat or config.homeostat, **{name: rest.pop(name)})
    config = replace(config, **rest)
    if homeostat is not None:
        config = replace(config, homeostat=homeostat)
    config.validate()
    return config


def _task(task: tuple[str, str, float | None, SimulationConfig, str, str, int, str, int]) -> dict[str, Any]:
    part, condition, value, config, variant, mode, rovers, test, seed = task
    result = _run_one((config, variant, mode, rovers, test, seed))
    episode = result["episode"]
    episode.update(part=part, condition=condition, value=value)
    if part == "conditioning":
        # Association curve at fixed steps; the last value is carried to the
        # end (NaN when the run ended because no rover was operational).
        curve = result["cue_curve"] or [0.0]
        for step in range(CUE_CHECKPOINT, config.max_steps + 1, CUE_CHECKPOINT):
            episode[f"cue_v_{step:04d}"] = curve[min(step, len(curve)) - 1]
    if part in ("conditioning", "meteors"):
        episode.update(sky_event_measures(result, len(config.meteor.schedule)))
    if part == "meteors":
        episode["protocol"] = meteor_protocol(config.meteor)
    if part == "hazards":
        episode["terrain"] = value
        episode.update(hazard_checkpoints(result, config.max_steps))
        episode.update(hazard_trials(result))
    return episode


def hazard_checkpoints(result: dict[str, Any], max_steps: int) -> dict[str, float]:
    """Time courses of one simulation at fixed steps (``HAZARD_SERIES``).

    After the end of a run the last value is carried on: a destroyed rover
    stays at 0% operational, a rover at its goal at 100%; the stress, the
    hull and wheel condition and the associations are NaN once no rover is
    operational (a destroyed rover keeps its last values and would hide the
    rest of the course). ``hull_end`` and ``wheels_end``: the condition at
    the end of the run, NaN unless a rover is still operational.
    """

    curve = result["curve"]
    series: dict[str, list[float]] = {
        "op": [float(c[1]) for c in curve],
        "cov": [float(c[3]) for c in curve],
        "stress": [float(c[2]) for c in curve],
    }
    condition = result.get("condition_curves") or {}
    for name in ("hull", "wheels"):
        series[name] = [float(v) for v in condition.get(name, [])]
    signals = result.get("signal_curves") or {}
    for signal in HAZARD_SIGNALS.values():
        series[f"v_{signal}"] = [float(v) for v in signals.get(signal, [])]
    out: dict[str, float] = {}
    for name, values in series.items():
        for step in range(HAZARD_CHECKPOINT, max_steps + 1, HAZARD_CHECKPOINT):
            out[f"{name}_{step:04d}"] = values[min(step, len(values)) - 1] if values else math.nan
    stress = [v for v in series["stress"] if not math.isnan(v)]
    out["stress_mean"] = sum(stress) / len(stress) if stress else math.nan
    for name in ("hull", "wheels"):
        out[f"{name}_end"] = series[name][-1] if series[name] else math.nan
    return out


def hazard_trials(result: dict[str, Any]) -> dict[str, float]:
    """``trial_<signal>_<k>``: the association of a warning signal after the
    k-th event of its hazard a rover lived through (the mean over the rovers
    of the simulation that lived through k such events; NaN when none did)."""

    rovers = result.get("signal_trials") or []
    out: dict[str, float] = {}
    for signal in HAZARD_SIGNALS.values():
        for k in range(1, HAZARD_TRIALS + 1):
            values = [trials[signal][k - 1] for trials in rovers if len(trials.get(signal, ())) >= k]
            out[f"trial_{signal}_{k}"] = sum(values) / len(values) if values else math.nan
    return out


def hazard_trial_curve(frame: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    """Per group and warning signal: the association after the k-th event of
    its hazard (mean, standard error, number of rovers ``n`` and the share at
    the response threshold), from 0 before the first event."""

    threshold = ALL_HAZARDS["conditioned_fear"].response_threshold
    rows = []
    for key, group in frame.groupby(keys, sort=False):
        key = key if isinstance(key, tuple) else (key,)
        for signal in HAZARD_SIGNALS.values():
            rows.append({**dict(zip(keys, key)), "signal": signal, "event": 0, "mean": 0.0, "sem": 0.0,
                         "n": len(group), "learnt": 0.0})
            for k in range(1, HAZARD_TRIALS + 1):
                column = f"trial_{signal}_{k}"
                values = group[column].astype(float).dropna() if column in group else pd.Series(dtype=float)
                rows.append({
                    **dict(zip(keys, key)),
                    "signal": signal,
                    "event": k,
                    "mean": float(values.mean()) if len(values) else math.nan,
                    "sem": float(values.sem()) if len(values) > 1 else 0.0,
                    "n": len(values),
                    "learnt": float((values >= threshold).mean()) if len(values) else math.nan,
                })
    return pd.DataFrame(rows)


def meteor_protocol(meteor: MeteorConfig) -> str:
    for name, showers, alarms in METEOR_PROTOCOLS:
        if (tuple(meteor.schedule), tuple(meteor.false_alarm_schedule)) == (showers, alarms):
            return name
    return f"{len(meteor.schedule)} showers + {len(meteor.false_alarm_schedule)} false alarms"


def sky_event_measures(result: dict[str, Any], showers: int) -> dict[str, float]:
    """Measures per sky event a rover actually faced.

    The windows come from the event history (an event may wait for the
    cooldown), and each value is divided by the rovers operational when the
    sign appeared. An event no rover faced (all destroyed, run over) is NaN,
    not 0: a rover that is gone was not "never exposed", and the paired tests
    drop such seeds instead of rewarding the condition that dies sooner.
    """

    nan = float("nan")
    operational = result["operational_curve"]

    def at(curve: list, step: int) -> float:
        # Cumulative value after ``step`` (0 before the first step).
        if step <= 0 or not curve:
            return 0.0
        return float(curve[min(step, len(curve)) - 1])

    events: dict[int, dict[str, int]] = {}
    for entry in result["sky_events"]:
        events.setdefault(int(entry["event_id"]), {})[entry["type"]] = int(entry["step"])
    shower_windows, alarm_windows = [], []
    for event in (events[key] for key in sorted(events)):
        onset = event.get("meteor_warning")
        if onset is None:
            continue
        faced = at(operational, onset)
        if "meteor_shower_start" in event:
            end = event.get("meteor_shower_end")
            shower_windows.append((onset, end, faced))
        elif "meteor_false_alarm_end" in event:
            alarm_windows.append((onset, event["meteor_false_alarm_end"], faced))

    def per_event(curve: list, window: tuple[int, int | None, float]) -> float:
        onset, end, faced = window
        if end is None or faced <= 0:
            return nan
        return (at(curve, end) - at(curve, onset - 1)) / faced

    out: dict[str, float] = {}
    exposure = [per_event(result["exposure_curve"], w) for w in shower_windows]
    damage = [per_event(result["shower_damage_curve"], w) for w in shower_windows]
    exposure += [nan] * (showers - len(exposure))
    damage += [nan] * (showers - len(damage))
    for index, value in enumerate(exposure[:showers], 1):
        out[f"exposed_shower_{index}"] = value

    def mean(values: list[float]) -> float:
        values = [v for v in values if not math.isnan(v)]
        return sum(values) / len(values) if values else nan

    out["exposed_learnt"] = mean([exposure[i - 1] for i in LEARNT_SHOWERS if i <= showers])
    out["exposed_after_extinction"] = exposure[showers - 1] if showers else nan
    out["exposed_per_shower"] = mean(exposure)
    out["damage_per_shower"] = mean(damage)
    alarms = [per_event(result["false_alarm_shelter_curve"], w) for w in alarm_windows]
    out["shelter_per_false_alarm"] = mean(alarms)
    return out


def build_tasks(args: argparse.Namespace, base: SimulationConfig) -> list[tuple]:
    seeds = list(range(args.base_seed, args.base_seed + args.runs))
    sens_seeds = seeds[: args.sens_runs]
    tasks: list[tuple] = []
    if "swarm" in args.parts:
        for condition, mode, rovers, overrides in SWARM_CONDITIONS:
            config = _apply(base, overrides)
            for test in TESTS:
                tasks += [("swarm", condition, None, config, condition, mode, rovers, test, s) for s in seeds]
    if "ablation" in args.parts:
        for condition, overrides in ABLATIONS:
            config = _apply(base, overrides)
            for test in TESTS:
                tasks += [("ablation", condition, None, config, ANXIETY, "emotional", 1, test, s) for s in seeds]
        for test in TESTS:  # reference without anxiety
            tasks += [("ablation", "No anxiety (plain)", None, base, PLAIN, "online", 1, test, s) for s in seeds]
    if "sensitivity" in args.parts:
        for parameter, (_, values, _) in SENSITIVITY.items():
            for value in values:
                config = _apply(base, {parameter: value})
                for test in TESTS:
                    tasks += [("sensitivity", parameter, value, config, ANXIETY, "emotional", 1, test, s) for s in sens_seeds]
        for test in TESTS:  # parameters do not affect the plain rover: one reference
            tasks += [("sensitivity", "plain", None, base, PLAIN, "online", 1, test, s) for s in sens_seeds]
    if "noise" in args.parts:
        for sigma in NOISE_LEVELS:
            config = _apply(base, {"rgb_noise_sigma": sigma})
            for name, mode, rovers in NOISE_VARIANTS:
                tasks += [("noise", name, sigma, config, name, mode, rovers, "exploration", s) for s in seeds]
    if "conditioning" in args.parts:
        for condition, mode, rovers, conditioned in CONDITIONING_CONDITIONS:
            config = _apply(base, {
                "meteor": CONDITIONING_METEOR,
                "conditioned_fear": ConditionedFearConfig(enabled=conditioned),
            })
            tasks += [("conditioning", condition, None, config, condition, mode, rovers, "exploration", s)
                      for s in seeds]
    if "meteors" in args.parts:
        for _, showers, alarms in METEOR_PROTOCOLS:
            for intensity in METEOR_INTENSITIES:
                meteor = replace(CONDITIONING_METEOR, schedule=showers, false_alarm_schedule=alarms,
                                 intensity=intensity)
                for condition, mode, fear in METEOR_CONDITIONS:
                    config = _apply(base, {"meteor": meteor, "conditioned_fear": fear})
                    tasks += [("meteors", condition, intensity, config, condition, mode, 1, "exploration", s)
                              for s in seeds]
    if "hazards" in args.parts:
        for terrain, overrides in HAZARD_MAPS:
            for condition, mode, rovers, extra in HAZARD_CONDITIONS:
                config = _apply(base, {**overrides, **ALL_HAZARDS, **extra})
                for test in TESTS:
                    tasks += [("hazards", condition, terrain, config, condition, mode, rovers, test, s)
                              for s in seeds]
    return tasks


# ----------------------------------------------------------------------
# Statistics
# ----------------------------------------------------------------------
def rate_rows(frame: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    """Per group: rover survival and route completion with a 95% interval."""

    rows = []
    for key, group in frame.groupby(keys, sort=False, dropna=False):
        key = key if isinstance(key, tuple) else (key,)
        rovers = int(group["rovers"].sum())
        survived = int(group["rovers_survived"].sum())
        at_goal = int(group["rovers_at_goal"].sum())
        s_low, s_high = rate_interval(group["rovers_survived"], group["rovers"])
        g_low, g_high = rate_interval(group["rovers_at_goal"], group["rovers"])
        rows.append(
            {
                **dict(zip(keys, key)),
                "simulations": len(group),
                "rovers_total": rovers,
                "survival_rate": survived / rovers,
                "survival_ci_low": s_low,
                "survival_ci_high": s_high,
                "route_completed_rate": at_goal / rovers,
                "route_completed_ci_low": g_low,
                "route_completed_ci_high": g_high,
                "terrain_discovered_mean": float(group["terrain_discovered_pct"].mean()),
                "terrain_discovered_sem": float(group["terrain_discovered_pct"].sem()),
                "fear_imprints_mean": float(group["fear_imprints"].mean()),
                "fears_per_rover_mean": float(group["fears_per_rover"].mean()),
                "rovers_fearing_safe_ground": int(group["rovers_fearing_safe_ground"].sum()),
            }
        )
    return pd.DataFrame(rows)


def paired_test(frame: pd.DataFrame, a: str, b: str, test: str, column: str) -> dict[str, Any]:
    """Paired by seed: exact McNemar for 0/1 outcomes, Wilcoxon otherwise."""

    from scipy.stats import binomtest, wilcoxon

    sub = frame[frame["test"] == test]
    x = sub[sub["condition"] == a].set_index("seed")[column].astype(float)
    y = sub[sub["condition"] == b].set_index("seed")[column].astype(float)
    common = x.index.intersection(y.index)
    x, y = x.loc[common], y.loc[common]
    # Seeds where a measure is undefined for either condition (e.g. no rover
    # left to face the event) are not compared.
    keep = x.notna() & y.notna()
    x, y = x[keep], y[keep]
    common = x.index
    binary = set(x.unique()) | set(y.unique()) <= {0.0, 1.0}
    if binary:
        better, worse = int(((x == 0) & (y == 1)).sum()), int(((x == 1) & (y == 0)).sum())
        p = binomtest(min(better, worse), better + worse, 0.5).pvalue if better + worse else 1.0
        method = "McNemar (exact)"
    else:
        p = float(wilcoxon(x, y).pvalue) if (y - x).abs().sum() > 0 else 1.0
        method = "Wilcoxon"
    return {
        "test": TESTS[test],
        "comparison": f"{b} vs {a}",
        "measure": column,
        "mean_a": float(x.mean()),
        "mean_b": float(y.mean()),
        "difference": float(y.mean() - x.mean()),
        "pairs": len(common),
        "method": method,
        "p_value": p,
    }


def holm(frame: pd.DataFrame) -> pd.DataFrame:
    """Holm correction across all comparisons of one table."""

    if frame.empty:
        return frame
    order = frame["p_value"].sort_values().index
    m, running = len(order), 0.0
    adjusted = {}
    for rank, index in enumerate(order):
        running = max(running, min(1.0, (m - rank) * frame.loc[index, "p_value"]))
        adjusted[index] = running
    frame = frame.copy()
    frame["p_holm"] = pd.Series(adjusted)
    frame["significant"] = frame["p_holm"] < 0.05
    return frame


SWARM_COMPARISONS = [
    # (a, b, what b - a isolates)
    ("Plain ×1", "Anxiety ×1", "anxiety, single rover"),
    ("Plain ×1", "Fuzzy rules ×1", "expert fuzzy rules, single rover"),
    ("Anxiety ×1", "Fuzzy rules ×1", "expert rules instead of learned fear"),
    ("Plain ×3", "Anxiety ×3 (no radio)", "anxiety, three rovers"),
    ("Anxiety ×3 (no radio)", "Swarm: shared map only", "sharing the map"),
    ("Swarm: shared map only", "Swarm: map + fear", "sharing fear by radio"),
    ("Anxiety ×3 (no radio)", "Swarm: map + fear", "whole swarm communication"),
]


def swarm_tests(frame: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for a, b, effect in SWARM_COMPARISONS:
        for test in TESTS:
            for column in ("rovers_survived", "terrain_discovered_pct", "rovers_at_goal"):
                if test == "exploration" and column == "rovers_at_goal":
                    continue
                if test == "goal_navigation" and column == "terrain_discovered_pct":
                    continue
                row = paired_test(frame, a, b, test, column)
                row["isolated_effect"] = effect
                rows.append(row)
    return holm(pd.DataFrame(rows))


def ablation_tests(frame: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for condition, _ in ABLATIONS[1:]:
        for test, column in (("exploration", "rovers_survived"), ("goal_navigation", "rovers_at_goal")):
            rows.append(paired_test(frame, "Full model", condition, test, column))
    for test, column in (("exploration", "rovers_survived"), ("goal_navigation", "rovers_at_goal")):
        rows.append(paired_test(frame, "No anxiety (plain)", "Full model", test, column))
    return holm(pd.DataFrame(rows))


def conditioning_rows(frame: pd.DataFrame) -> pd.DataFrame:
    """Per condition: survival plus the meteor and conditioning measures,
    per rover (a swarm sums them over its rovers)."""

    rates = rate_rows(frame, ["condition"])
    frame = frame.copy()
    for column in ("meteor_hits", "damage_during_shower", "false_alarm_shelter_steps",
                   "shelter_steps", "paired_trials", "unpaired_trials"):
        frame[column] = frame[column].astype(float) / frame["rovers"]
    extra = frame.groupby("condition", sort=False).agg(
        meteor_hits_mean=("meteor_hits", "mean"),
        damage_during_shower_mean=("damage_during_shower", "mean"),
        damage_during_shower_sem=("damage_during_shower", "sem"),
        exposed_learnt_mean=("exposed_learnt", "mean"),
        exposed_learnt_sem=("exposed_learnt", "sem"),
        exposed_after_extinction_mean=("exposed_after_extinction", "mean"),
        damage_per_shower_mean=("damage_per_shower", "mean"),
        damage_per_shower_sem=("damage_per_shower", "sem"),
        shelter_per_false_alarm_mean=("shelter_per_false_alarm", "mean"),
        false_alarm_shelter_steps_mean=("false_alarm_shelter_steps", "mean"),
        shelter_steps_mean=("shelter_steps", "mean"),
        cue_association_mean=("cue_association", "mean"),
        paired_trials_mean=("paired_trials", "mean"),
        unpaired_trials_mean=("unpaired_trials", "mean"),
    )
    return rates.merge(extra, left_on="condition", right_index=True)


def conditioning_curve(frame: pd.DataFrame) -> pd.DataFrame:
    """Mean association with the sky sign per condition and step, over the
    simulations with a rover still operational at that step (``n``)."""

    columns = sorted(c for c in frame.columns if c.startswith("cue_v_"))
    rows = []
    for condition, group in frame.groupby("condition", sort=False):
        for column in columns:
            values = group[column].astype(float).dropna()
            rows.append({
                "condition": condition,
                "step": int(column.removeprefix("cue_v_")),
                "mean": float(values.mean()) if len(values) else float("nan"),
                "sem": float(values.sem()) if len(values) > 1 else 0.0,
                "n": len(values),
            })
    return pd.DataFrame(rows)


def conditioning_tests(frame: pd.DataFrame) -> pd.DataFrame:
    return holm(pd.DataFrame(
        [paired_test(frame, a, b, "exploration", column) for a, b, column in CONDITIONING_COMPARISONS]
    ))


def meteor_rows(frame: pd.DataFrame) -> pd.DataFrame:
    """Per protocol, number of meteorites and condition: survival, rovers
    lost to meteorites (both per rover, 95% interval) and the exposure and
    damage per shower faced."""

    keys = ["protocol", "value", "condition"]
    rates = rate_rows(frame, keys)
    rows = []
    for key, group in frame.groupby(keys, sort=False):
        low, high = rate_interval(group["lost_to_meteors"], group["rovers"])
        rows.append({
            **dict(zip(keys, key)),
            "lost_to_meteors_rate": float(group["lost_to_meteors"].sum() / group["rovers"].sum()),
            "lost_to_meteors_ci_low": low,
            "lost_to_meteors_ci_high": high,
            "central_hits_per_rover": float(group["central_meteor_hits"].sum() / group["rovers"].sum()),
            "exposed_per_shower_mean": float(group["exposed_per_shower"].mean()),
            "exposed_per_shower_sem": float(group["exposed_per_shower"].sem()),
            "damage_per_shower_mean": float(group["damage_per_shower"].mean()),
            "shelter_per_false_alarm_mean": float(group["shelter_per_false_alarm"].mean()),
        })
    return rates.merge(pd.DataFrame(rows), on=keys)


def _mean_survival_test(frame: pd.DataFrame, a: str, b: str) -> dict[str, Any]:
    """Wilcoxon over the seeds of the survival averaged over all numbers of
    meteorites (one value per map, so the pairs stay independent)."""

    from scipy.stats import wilcoxon

    means = frame.groupby(["condition", "seed"])["rovers_survived"].mean()
    x, y = means.loc[a], means.loc[b]
    common = x.index.intersection(y.index)
    x, y = x.loc[common], y.loc[common]
    return {
        "test": TESTS["exploration"],
        "comparison": f"{b} vs {a}",
        "measure": "rovers_survived",
        "mean_a": float(x.mean()),
        "mean_b": float(y.mean()),
        "difference": float(y.mean() - x.mean()),
        "pairs": len(common),
        "method": "Wilcoxon",
        "p_value": float(wilcoxon(x, y).pvalue) if (y - x).abs().sum() > 0 else 1.0,
    }


def meteor_tests(frame: pd.DataFrame) -> pd.DataFrame:
    """Paired survival tests per protocol: McNemar at every number of
    meteorites and Wilcoxon for the mean over all of them; Holm within each
    protocol."""

    tables = []
    for protocol in dict.fromkeys(frame["protocol"]):
        sub, rows = frame[frame["protocol"] == protocol], []
        for value in sorted(sub["value"].unique()):
            for a, b in METEOR_COMPARISONS:
                row = paired_test(sub[sub["value"] == value], a, b, "exploration", "rovers_survived")
                rows.append({**row, "protocol": protocol, "meteorites_per_step": f"{value:g}"})
        for a, b in METEOR_COMPARISONS:
            rows.append({**_mean_survival_test(sub, a, b), "protocol": protocol, "meteorites_per_step": "mean of all"})
        tables.append(holm(pd.DataFrame(rows)))
    return pd.concat(tables, ignore_index=True) if tables else pd.DataFrame()


HAZARD_PER_ROVER = (
    # hits and damage
    "meteor_hits", "storm_hits", "rockfall_hits", "collapse_falls",
    "meteor_damage", "storm_damage", "rockfall_damage", "collapse_damage",
    # learning: signals learnt (at the response threshold at least once),
    # reactions started on a signal alone, terrain fears
    "signals_learnt", *(f"{signal}_learnt" for signal in HAZARD_SIGNALS.values()),
    *(f"{hazard}_signal_reactions" for hazard in HAZARD_SIGNALS),
)


def hazard_rows(frame: pd.DataFrame, keys: list[str] | None = None) -> pd.DataFrame:
    """Per terrain, mission and rover type (or ``keys``): survival and route
    completion (95% interval), the rovers lost to each hazard, hits, damage,
    the warning signals learnt and the reactions to a signal alone per rover,
    the terrain fears, the mean stress and the events per simulation."""

    keys = keys or ["terrain", "test", "condition"]
    rates = rate_rows(frame, keys)
    frame = frame.copy()
    for column in (*(f"lost_to_{cause}" for cause in HAZARD_LOSSES), *HAZARD_PER_ROVER, "meteor_showers",
                   "storm_events", "rockfall_events", "collapse_events"):
        if column not in frame:
            frame[column] = 0
    for column in ("stress_mean", "hull_end", "wheels_end"):
        if column not in frame:
            frame[column] = math.nan
    rows = []
    for key, group in frame.groupby(keys, sort=False):
        key = key if isinstance(key, tuple) else (key,)
        rovers = float(group["rovers"].sum())
        row = dict(zip(keys, key))
        for cause in HAZARD_LOSSES:
            row[f"lost_to_{cause}_rate"] = float(group[f"lost_to_{cause}"].sum()) / rovers
        for column in HAZARD_PER_ROVER:
            row[f"{column}_per_rover"] = float(group[column].sum()) / rovers
        row["signal_reactions_per_rover"] = sum(row[f"{hazard}_signal_reactions_per_rover"]
                                                for hazard in HAZARD_SIGNALS)
        # Per event the rover faced (all events come to it): hull damage, the
        # share of edge collapses it fell with and the share of events it
        # answered on the warning signal alone (the first one of a kind cannot
        # be answered so: the signal is not learnt yet).
        for hazard, events in HAZARD_EVENTS.items():
            count = float(group[events].sum())
            row[f"{hazard}_events_total"] = count
            row[f"{hazard}_damage_per_event"] = float(group[f"{hazard}_damage"].sum()) / count if count else math.nan
            row[f"{hazard}_reactions_per_event"] = (
                float(group[f"{hazard}_signal_reactions"].sum()) / count if count else math.nan
            )
        count = row["collapse_events_total"]
        row["collapse_falls_per_event"] = float(group["collapse_falls"].sum()) / count if count else math.nan
        for column in ("meteor_showers", "storm_events", "rockfall_events", "collapse_events"):
            row[f"{column}_mean"] = float(group[column].mean())
        row["signals_learnt_sem"] = float((group["signals_learnt"] / group["rovers"]).sem())
        row["fears_per_rover_sem"] = float(group["fears_per_rover"].sem())
        row["stress_mean"] = float(group["stress_mean"].mean())
        row["stress_mean_sem"] = float(group["stress_mean"].sem())
        # Hull and wheel condition [%] of the rovers that finished the
        # mission operational (NaN when none did).
        for name in ("hull", "wheels"):
            values = group[f"{name}_end"].astype(float).dropna()
            row[f"{name}_end_mean"] = float(values.mean()) if len(values) else math.nan
            row[f"{name}_end_sem"] = float(values.sem()) if len(values) > 1 else math.nan
            row[f"{name}_end_n"] = len(values)
        rows.append(row)
    return rates.merge(pd.DataFrame(rows), on=keys)


def _per_rover(frame: pd.DataFrame) -> pd.DataFrame:
    """Survivors and rovers at the goal as a share of the rovers of each
    simulation, so the swarm (three rovers) and a single rover compare per
    rover (Wilcoxon); for one rover the 0/1 outcome (McNemar) stays."""

    frame = frame.copy()
    for column in ("rovers_survived", "rovers_at_goal"):
        frame[column] = frame[column].astype(float) / frame["rovers"].astype(float)
    return frame


def hazard_pooled_tests(frame: pd.DataFrame) -> pd.DataFrame:
    """The comparisons of ``hazard_tests`` over all three terrains at once
    (pairs: the same terrain and seed), per mission; Holm within this table."""

    pooled = _per_rover(frame)
    pooled["seed"] = pooled["terrain"].astype(str) + ":" + pooled["seed"].astype(str)
    rows = []
    for a, b, effect in HAZARD_COMPARISONS:
        for test in TESTS:
            columns = ["rovers_survived", "terrain_discovered_pct" if test == "exploration" else "rovers_at_goal"]
            for column in columns:
                row = paired_test(pooled, a, b, test, column)
                rows.append({**row, "terrain": "All three", "isolated_effect": effect})
    return holm(pd.DataFrame(rows))


def hazard_curves(frame: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    """Mean time course of each series (``HAZARD_SERIES``) per group, over the
    simulations where it is defined (``n``)."""

    rows = []
    for key, group in frame.groupby(keys, sort=False):
        key = key if isinstance(key, tuple) else (key,)
        for series in HAZARD_SERIES:
            columns = sorted(c for c in group.columns if c.startswith(f"{series}_") and c[len(series) + 1:].isdigit())
            for column in columns:
                values = group[column].astype(float).dropna()
                rows.append({
                    **dict(zip(keys, key)),
                    "series": series,
                    "step": int(column[len(series) + 1:]),
                    "mean": float(values.mean()) if len(values) else math.nan,
                    "sem": float(values.sem()) if len(values) > 1 else 0.0,
                    "n": len(values),
                })
    return pd.DataFrame(rows)


def hazard_tests(frame: pd.DataFrame) -> pd.DataFrame:
    """Paired tests by seed per terrain: survival in both missions, terrain
    discovered in exploration and route completion in goal navigation (per
    rover, ``_per_rover``); Holm over the whole table."""

    frame = _per_rover(frame)
    rows = []
    for terrain in dict.fromkeys(frame["terrain"]):
        sub = frame[frame["terrain"] == terrain]
        for a, b, effect in HAZARD_COMPARISONS:
            for test in TESTS:
                columns = ["rovers_survived",
                           "terrain_discovered_pct" if test == "exploration" else "rovers_at_goal"]
                for column in columns:
                    row = paired_test(sub, a, b, test, column)
                    rows.append({**row, "terrain": terrain, "isolated_effect": effect})
    return holm(pd.DataFrame(rows))


# ----------------------------------------------------------------------
# Report
# ----------------------------------------------------------------------
def _num(value: float, digits: int = 2) -> str:
    """A mean for a table; a dash where no rover was left to measure it."""

    return "–" if pd.isna(value) else f"{value:.{digits}f}"


def _pct(rate: float, low: float, high: float) -> str:
    return f"{100 * rate:.1f}% [{100 * low:.0f}–{100 * high:.0f}]"


def _p(p: float) -> str:
    return "< 0.001" if p < 0.001 else f"{p:.3f}"


def _table(headers: list[str], rows: list[list[str]]) -> str:
    widths = [max(len(h), *(len(r[i]) for r in rows)) for i, h in enumerate(headers)]
    line = lambda vals: "| " + " | ".join(v.ljust(w) for v, w in zip(vals, widths)) + " |"
    return "\n".join([line(headers), "|" + "|".join("-" * (w + 2) for w in widths) + "|", *(line(r) for r in rows)])


def _test_table(tests: pd.DataFrame, extra: str | None = None) -> str:
    headers = ["Test", "Comparison", *( [extra.replace("_", " ").capitalize()] if extra else []),
               "Measure", "A", "B", "B − A", "p", "p (Holm)", "Significant"]
    rows = []
    for r in tests.itertuples():
        rows.append([
            r.test, r.comparison, *([getattr(r, extra)] if extra else []), r.measure,
            f"{r.mean_a:.2f}", f"{r.mean_b:.2f}", f"{r.difference:+.2f}",
            _p(r.p_value), _p(r.p_holm), "yes" if r.significant else "no",
        ])
    return _table(headers, rows)


def write_report(out: Path, args: argparse.Namespace, results: dict[str, Any], seconds: float | None) -> Path:
    text = [
        "# Publication study",
        "",
        (("Terrain: Mars (Jezero crater), the Atacama Desert and the procedural map with a gorge (section 7). "
          if set(results) - {"simulations"} == {"hazards"} else f"Terrain: {_map_text(args)}. ")
        +
        f"Held-out maps: seeds {args.base_seed}–{args.base_seed + args.runs - 1} (the parameters were tuned on seeds 0–99, `uv run tune`). "
        f"Frozen default parameters. {args.runs} simulations per condition and test; sensitivity uses "
        f"the first {args.sens_runs} seeds. Brackets: 95% interval (Wilson; bootstrap over simulations for several rovers). Paired tests by seed, "
        "Holm-corrected within each table. Survival and route completion are per rover."),
        "",
        f"Total simulations: {results['simulations']}"
        + (f", run time {seconds / 60:.1f} min." if seconds is not None else "."),
        "",
    ]
    if "swarm" in results:
        rates, tests = results["swarm"]
        text += ["## 1. Swarm controls", "",
                 ("Plain, anxious and fuzzy rovers, and which part of the swarm helps: more rovers, "
                 "a shared map, or shared fear?"), ""]
        text.append(_table(
            ["Test", "Condition", "Rover survival", "Route completed", "Terrain discovered [%]"],
            [[TESTS[r.test], r.condition, _pct(r.survival_rate, r.survival_ci_low, r.survival_ci_high),
              _pct(r.route_completed_rate, r.route_completed_ci_low, r.route_completed_ci_high) if r.test == "goal_navigation" else "–",
              f"{r.terrain_discovered_mean:.1f} ± {1.96 * r.terrain_discovered_sem:.1f}" if r.test == "exploration" else "–"]
             for r in rates.itertuples()]))
        text += ["", "Paired tests (measure = survivors / discovered terrain / rovers at goal per simulation):", "",
                 _test_table(tests, "isolated_effect"), "", "![swarm controls](plots/swarm_controls.png)", ""]
    if "ablation" in results:
        rates, tests = results["ablation"]
        text += ["## 2. Ablations (single rover with anxiety)", ""]
        text.append(_table(
            ["Condition", "Exploration: survival", "Goal: route completed", "Fears per rover (expl.)", "Fear safe ground (expl.)"],
            [[c,
              _pct(*rates[(rates.condition == c) & (rates.test == "exploration")][["survival_rate", "survival_ci_low", "survival_ci_high"]].iloc[0]),
              _pct(*rates[(rates.condition == c) & (rates.test == "goal_navigation")][["route_completed_rate", "route_completed_ci_low", "route_completed_ci_high"]].iloc[0]),
              f"{rates[(rates.condition == c) & (rates.test == 'exploration')]['fears_per_rover_mean'].iloc[0]:.1f}",
              str(int(rates[(rates.condition == c) & (rates.test == 'exploration')]['rovers_fearing_safe_ground'].iloc[0]))]
             for c in rates["condition"].unique()]))
        text += ["", "Paired tests against the full model (and full model vs no anxiety):", "",
                 _test_table(tests), "", "![ablations](plots/ablation.png)", ""]
    if "sensitivity" in results:
        rates = results["sensitivity"]
        text += ["## 3. Sensitivity (single rover with anxiety)", "",
                 ("One parameter changed at a time, the others at their defaults. The plain rover does not "
                 "depend on these parameters and is shown as a reference."), ""]
        for parameter, (label, _, default) in SENSITIVITY.items():
            sub = rates[rates["condition"] == parameter]
            text += [f"**{label}** (default {default:g})", ""]
            text.append(_table(
                ["Value", "Exploration: survival", "Goal: route completed"],
                [[f"{v:g}",
                  _pct(*sub[(sub.value == v) & (sub.test == "exploration")][["survival_rate", "survival_ci_low", "survival_ci_high"]].iloc[0]),
                  _pct(*sub[(sub.value == v) & (sub.test == "goal_navigation")][["route_completed_rate", "route_completed_ci_low", "route_completed_ci_high"]].iloc[0])]
                 for v in sorted(sub["value"].unique())]))
            text.append("")
        plain = rates[rates["condition"] == "plain"]
        text += [
            "Plain rover (reference): exploration survival "
            + _pct(*plain[plain.test == "exploration"][["survival_rate", "survival_ci_low", "survival_ci_high"]].iloc[0])
            + ", route completed "
            + _pct(*plain[plain.test == "goal_navigation"][["route_completed_rate", "route_completed_ci_low", "route_completed_ci_high"]].iloc[0])
            + ".", "", "![sensitivity](plots/sensitivity.png)", ""]
    if "noise" in results:
        rates = results["noise"]
        text += ["## 4. Camera noise (exploration)", "",
                 "Survival per rover as a function of the camera RGB noise σ (per channel).", ""]
        conditions = list(dict.fromkeys(rates["condition"]))
        text.append(_table(
            ["σ", *conditions],
            [[f"{s:g}", *[_pct(*rates[(rates.value == s) & (rates.condition == c)][["survival_rate", "survival_ci_low", "survival_ci_high"]].iloc[0]) for c in conditions]]
             for s in sorted(rates["value"].unique())]))
        text += ["", "![camera noise](plots/noise.png)", ""]
    if "conditioning" in results:
        rates, tests, curve = results["conditioning"]
        text += ["## 5. Conditioned fear of the sky sign (meteor showers)", "",
                 ("An extension of the papers. Exploration, one shower around a rover at steps "
                  f"{', '.join(map(str, CONDITIONING_SHOWERS[:-1]))} (acquisition), the sky sign without a shower at "
                  f"{', '.join(map(str, CONDITIONING_FALSE_ALARMS))} (extinction) and one more shower at "
                  f"{CONDITIONING_SHOWERS[-1]} (after extinction). Each shower is announced by the sign "
                  f"({CONDITIONING_METEOR.warning_steps} steps). Defaults of `MeteorConfig` and "
                  "`ConditionedFearConfig`. Only the conditioned fear of the learnt sign sends a rover to a "
                  "shelter, where it stays until the shower is over; plain rovers and the anxious rover "
                  "without conditioning never shelter; the fuzzy rover has no fear module and shelters neither "
                  "on the sign nor while meteors fall; the hybrid rover drives by the fuzzy rules and has "
                  "the same conditioned fear as the conditioned anxious rover. "
                  "*Exposed steps*: steps out of shelter with meteors within reach, per shower and "
                  f"rover, mean over showers {', '.join(map(str, LEARNT_SHOWERS))} (sign learnt) and in "
                  "the last shower (after extinction); this is what the anticipation changes. The "
                  "per-event measures count only the events a rover faced while operational (a "
                  "destroyed rover is not \"unexposed\"; the paired tests skip such seeds). Damage "
                  "depends on rare direct hits and needs many runs. Survival differs between the "
                  "modes mostly because of the terrain (the same ranking without meteors, see "
                  "section 1)."), ""]
        text.append(_table(
            ["Condition", "Rover survival", "Exposed steps / shower (learnt / after extinction)",
             "Meteor hits / rover", "Damage / shower faced",
             "Shelter steps / false alarm faced", "Final association V", "Trials paired / unpaired"],
            [[r.condition, _pct(r.survival_rate, r.survival_ci_low, r.survival_ci_high),
              f"{_num(r.exposed_learnt_mean)} / {_num(r.exposed_after_extinction_mean)}",
              f"{r.meteor_hits_mean:.2f}",
              f"{r.damage_per_shower_mean:.2f} ± {1.96 * (r.damage_per_shower_sem if r.damage_per_shower_sem == r.damage_per_shower_sem else 0):.2f}",
              _num(r.shelter_per_false_alarm_mean), f"{r.cue_association_mean:.2f}",
              f"{r.paired_trials_mean:.1f} / {r.unpaired_trials_mean:.1f}"]
             for r in rates.itertuples()]))
        text += ["", ("Association V fades slowly between trials (`ConditionedFearConfig.decay`); "
                      "the swarm also learns from radio packets."), "",
                 ("Association V with the sky sign (mean over the rovers still operational; a destroyed "
                  "rover keeps its last V and would hide the extinction):"), ""]
        conditioned = curve[curve["condition"] == CONDITIONED]
        marks = sorted({s + CONDITIONING_METEOR.warning_steps + CONDITIONING_METEOR.duration_steps + CUE_CHECKPOINT
                        for s in CONDITIONING_SHOWERS} | {s + CONDITIONING_METEOR.warning_steps + CUE_CHECKPOINT
                                                          for s in CONDITIONING_FALSE_ALARMS} | {CUE_CHECKPOINT})
        points = []
        for mark in marks:
            row = conditioned[conditioned["step"] >= mark].head(1)
            if not row.empty:
                points.append([str(int(row["step"].iloc[0])), _num(row["mean"].iloc[0], 3),
                               str(int(row["n"].iloc[0]))])
        text.append(_table(["Step", f"V ({CONDITIONED})", "Rovers operational"], points))
        text += ["", "Paired tests:", "", _test_table(tests), "",
                 "![conditioned fear](plots/conditioning.png)", ""]
    if "meteors" in results:
        rates, tests = results["meteors"]
        meteor = CONDITIONING_METEOR
        protocols = [p for p, _, _ in METEOR_PROTOCOLS if p in set(rates["protocol"])]
        schedules = "; ".join(
            f"*{name}*: showers at {', '.join(map(str, showers))}"
            + (f", the sign alone at {', '.join(map(str, alarms))}" if alarms else "")
            for name, showers, alarms in METEOR_PROTOCOLS if name in protocols)
        text += ["## 6. Survival against the number of meteorites", "",
                 (f"Exploration, {', '.join(f'{v:g}' for v in METEOR_INTENSITIES)} meteorites per shower step on "
                  f"average (`MeteorConfig.intensity`; a shower lasts {meteor.duration_steps} steps, so "
                  f"{', '.join(f'{v * meteor.duration_steps:g}' for v in METEOR_INTENSITIES)} per shower), "
                  f"each shower around the rover and announced by the sign ({meteor.warning_steps} steps). "
                  f"Two protocols: {schedules} (the first is that of section 5; the signs alone extinguish "
                  f"the fear before the last shower). A meteorite destroys a rover in its cell "
                  f"({meteor.direct_hull_damage:g} hull points) and damages one up to {meteor.impact_radius} "
                  f"cells away ({meteor.splash_hull_damage:g}/d²); a shelter takes "
                  f"{100 * meteor.shelter_protection:.0f}% of the damage. One rover; both conditions "
                  "drive by the same fuzzy terrain rules and differ only in the reaction to the sky: none "
                  "(conditioning off) and conditioned fear (the learnt sign sends the rover to a shelter). "
                  "Without a shelter within reach every rover goes on with its mission."), ""]
        conditions = [c for c, _, _ in METEOR_CONDITIONS if c in set(rates["condition"])]
        keys = [(p, v) for p in protocols for v in sorted(rates[rates.protocol == p]["value"].unique())]

        def cell(protocol: str, value: float, condition: str, columns: tuple[str, ...]) -> str:
            row = rates[(rates.protocol == protocol) & (rates.value == value) & (rates.condition == condition)]
            if row.empty:
                return "–"
            if len(columns) == 3:
                return _pct(*row[list(columns)].iloc[0])
            return _num(row[columns[0]].iloc[0])

        headers = ["Protocol", "Meteorites / step (/ shower)", *conditions]
        for title, columns in (
            ("Rover survival", ("survival_rate", "survival_ci_low", "survival_ci_high")),
            ("Rovers lost to meteorites (the other losses: terrain, wheels, battery)",
             ("lost_to_meteors_rate", "lost_to_meteors_ci_low", "lost_to_meteors_ci_high")),
            ("Steps out of shelter under falling meteors, per shower faced (mean)", ("exposed_per_shower_mean",)),
        ):
            text += [f"{title}:", ""]
            text.append(_table(headers, [[p, f"{v:g} ({v * meteor.duration_steps:g})",
                                          *[cell(p, v, c, columns) for c in conditions]] for p, v in keys]))
            text.append("")
        alarm_keys = [(p, v) for p, v in keys if any(name == p and alarms for name, _, alarms in METEOR_PROTOCOLS)]
        if alarm_keys:
            text += [("Steps in shelter per false alarm faced (mean; the price of answering the sign; "
                      "– where no rover was left to face one):"), ""]
            text.append(_table(headers, [[p, f"{v:g} ({v * meteor.duration_steps:g})",
                                          *[cell(p, v, c, ("shelter_per_false_alarm_mean",)) for c in conditions]]
                                         for p, v in alarm_keys]))
            text.append("")
        for protocol in protocols:
            text += [(f"Paired tests of survival, {protocol} (McNemar at each number of meteorites; Wilcoxon "
                      "over the maps for the survival averaged over all numbers; Holm within the table):"), "",
                     _test_table(tests[tests["protocol"] == protocol], "meteorites_per_step"), ""]
        text += ["![survival against the number of meteorites](plots/meteors.png)", ""]
    if "hazards" in results:
        text += _hazard_report(*results["hazards"])
    report = out / "report.md"
    report.write_text("\n".join(text), encoding="utf-8")
    return report


def _hazard_report(rates: pd.DataFrame, tests: pd.DataFrame, pooled_tests: pd.DataFrame | None = None,
                   trial_curve: pd.DataFrame | None = None) -> list[str]:
    meteor, storm, rockfall, collapse = (ALL_HAZARDS[name] for name in ("meteor", "storm", "rockfall", "collapse"))
    fear = ALL_HAZARDS["conditioned_fear"]
    rate = ("the default rate" if HAZARD_RATE_FACTOR == 1.0
            else f"{HAZARD_RATE_FACTOR:g} times the default rate")
    text = ["## 7. All hazards on three terrains", "",
            ("Meteor showers, storms with lightning, rockfalls and edge collapses together, each started at "
             f"random at {rate} (per idle step: meteors "
             f"{meteor.rate_per_step:g}, storms {storm.rate_per_step:g}; rocks {rockfall.rate_per_step:g} per step "
             f"of a rover at the bottom of a gorge, an edge collapse {collapse.rate_per_step:g} per step of a rover "
             "on a rim) and around the rover: a shower or a storm is centred on it, rocks fall from the walls of "
             "the gorge onto the foot of the walls near it (nowhere else: a lone steep block or the slip face of "
             "a dune is no gorge wall), an edge gives way under it. So every event is a trial the rover can learn "
             "from. Warning signals: "
             f"{meteor.warning_steps} steps before a shower and {storm.warning_steps} before a storm (default "
             f"{MeteorConfig().warning_steps}), so a rover that learnt the sign can reach the rocks in time; "
             f"{rockfall.warning_steps} before rocks fall, {collapse.warning_steps} before an edge gives way. "
             "Default zones and damage. One rover (the swarm: three); exploration and goal navigation on the Jezero "
             "crater (Mars), the Atacama Desert and the procedural map with a gorge. The rover types differ in "
             "their reaction: the standard and the fuzzy rovers have no fear module and react to no hazard (the "
             "fuzzy rules value only the terrain); the emotional and hybrid rovers and the swarm learn the "
             "warning signals, and only this conditioned fear makes them flee (to the rocks from meteors and "
             "lightning, away from the walls from rocks and a breaking edge; the emotional rovers "
             "learn the terrain too, the hybrid one knows it from the fuzzy rules). The swarm is three emotional rovers that share their "
             "map and fears by radio; a shower or a storm is centred on one of them at random, rocks and an edge "
             "start under any of them, and its survival and route completion are per rover (its tests against "
             "the single emotional rover compare the share of rovers, Wilcoxon). One pairing of a signal with its "
             f"danger is enough (learning rate {fear.learning_rate:g}, response threshold "
             f"{fear.response_threshold:g}): from then on the signal alone raises the conditioned stress and "
             "sends the rover to shelter or away from the wall."), ""]
    text += ["![survival](plots/hazard_survival.png)", "", "![route completed](plots/hazard_route.png)", "",
             "![terrain discovered](plots/hazard_coverage.png)", ""]
    text.append(_table(
        ["Terrain", "Mission", "Rover", "Survival", "Route completed", "Terrain discovered [%]",
         "Lost to meteors / lightning / rocks / collapse / other [%]"],
        [[r.terrain, TESTS[r.test], r.condition, _pct(r.survival_rate, r.survival_ci_low, r.survival_ci_high),
          _pct(r.route_completed_rate, r.route_completed_ci_low, r.route_completed_ci_high)
          if r.test == "goal_navigation" else "–",
          f"{r.terrain_discovered_mean:.1f}" if r.test == "exploration" else "–",
          " / ".join(f"{100 * getattr(r, f'lost_to_{cause}_rate'):.1f}" for cause in HAZARD_LOSSES)]
         for r in rates.itertuples()]))
    text += ["", ("Learnt fears and reactions per rover (mean): warning signals learnt (out of four: sky sign, "
                  "storm sky, tremor, tilt; association at the response threshold at least once) and the share "
                  "of rovers that learnt each, reactions started on a signal alone before the danger came, "
                  "terrain fears in memory (emotional rover) and the mean stress:"), ""]
    text.append(_table(
        ["Terrain", "Mission", "Rover", "Signals learnt", "Sky sign / storm sky / tremor / tilt [%]",
         "Reactions to a signal alone", "Terrain fears", "Mean stress"],
        [[r.terrain, TESTS[r.test], r.condition, f"{r.signals_learnt_per_rover:.2f}",
          " / ".join(f"{100 * getattr(r, f'{signal}_learnt_per_rover'):.0f}" for signal in HAZARD_SIGNALS.values()),
          f"{r.signal_reactions_per_rover:.2f}", f"{r.fears_per_rover_mean:.1f}", _num(r.stress_mean, 1)]
         for r in rates.itertuples()]))
    text += ["", "![learnt fears](plots/hazard_fears.png)", ""]
    if trial_curve is not None and not trial_curve.empty:
        text += [("Association of each warning signal after the first, second, ... event of its hazard the rover "
                  "lived through (all terrains and missions; mean over the rovers that lived through that many, "
                  "and the share of them at the response threshold):"), ""]
        learners = [c for c in (EMOTIONAL, SWARM, HYBRID) if c in set(trial_curve["condition"])]
        rows = []
        for condition in learners:
            for signal in HAZARD_SIGNALS.values():
                sub = trial_curve[(trial_curve["condition"] == condition) & (trial_curve["signal"] == signal)
                                  & (trial_curve["event"] > 0)].sort_values("event")
                rows.append([condition, signal.replace("_", " ")] + [
                    "–" if not r.n else f"{r.mean:.2f} ({100 * r.learnt:.0f}%, n={r.n:.0f})"
                    for r in sub.itertuples()])
        text.append(_table(["Rover", "Signal"] + [f"After event {k}" for k in range(1, HAZARD_TRIALS + 1)], rows))
        text.append("")
    text += ["![learning of the warning signals](plots/hazard_learning.png)", "",
             "![stress](plots/hazard_stress.png)"]
    text += ["", ("Hull and wheel condition of the rovers that finished the mission operational (mean at the end; "
                  "a rover is lost at 0):"), ""]
    text.append(_table(
        ["Terrain", "Mission", "Rover", "Survivors", "Hull [%]", "Wheels [%]"],
        [[r.terrain, TESTS[r.test], r.condition, f"{r.hull_end_n:.0f}", _num(r.hull_end_mean, 1),
          _num(r.wheels_end_mean, 1)]
         for r in rates.itertuples()]))
    text += ["", "![hull condition](plots/hazard_hull.png)", "", "![wheel condition](plots/hazard_wheels.png)"]
    text += ["", ("Per event the rover faced (all events come to it): hull damage, the share of edge collapses it fell "
                  "with, and the share of events it answered on the warning signal alone (the first event of a kind "
                  "cannot be: its signal is not learnt yet):"), ""]
    text.append(_table(
        ["Terrain", "Mission", "Rover", "Damage per shower / storm / rockfall", "Falls per collapse",
         "Answered on the signal: showers / storms / rockfalls / collapses [%]"],
        [[r.terrain, TESTS[r.test], r.condition,
          " / ".join(_num(getattr(r, f"{hazard}_damage_per_event"), 1) for hazard in ("meteor", "storm", "rockfall")),
          _num(r.collapse_falls_per_event, 2),
          " / ".join(_num(100 * getattr(r, f"{hazard}_reactions_per_event"), 0) for hazard in HAZARD_SIGNALS)]
         for r in rates.itertuples()]))
    text += ["", "Events per simulation, hits and hull damage per rover (mean):", ""]
    text.append(_table(
        ["Terrain", "Mission", "Rover", "Showers / storms / rockfalls / collapses",
         "Meteor / lightning / rock hits, falls", "Damage: meteors / lightning / rocks / falls"],
        [[r.terrain, TESTS[r.test], r.condition,
          (f"{r.meteor_showers_mean:.1f} / {r.storm_events_mean:.1f} / {r.rockfall_events_mean:.1f} / "
           f"{r.collapse_events_mean:.1f}"),
          (f"{r.meteor_hits_per_rover:.2f} / {r.storm_hits_per_rover:.2f} / {r.rockfall_hits_per_rover:.2f} / "
           f"{r.collapse_falls_per_rover:.2f}"),
          " / ".join(f"{getattr(r, f'{hazard}_damage_per_rover'):.1f}" for hazard in HAZARD_SIGNALS)]
         for r in rates.itertuples()]))
    text += ["", "![losses, damage and reactions per hazard](plots/hazard_damage.png)", "",
             "Paired tests by seed (Holm over the whole table):", "",
             _test_table(tests, "terrain"), ""]
    if pooled_tests is not None and not pooled_tests.empty:
        text += [("The same comparisons over all three terrains at once (pairs: the same terrain and seed, 600 per "
                  "mission; Holm within this table):"), "", _test_table(pooled_tests), ""]
    return text


# ----------------------------------------------------------------------
# CLI
# ----------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Controls, ablations, sensitivity and noise study.")
    parser.add_argument("-n", "--runs", type=int, default=100, help="Simulations per condition and test.")
    parser.add_argument("--sens-runs", type=int, default=50, help="Simulations per sensitivity point.")
    parser.add_argument("--base-seed", type=int, default=1000, help="First held-out seed.")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--parts", nargs="+", default=["swarm", "ablation", "sensitivity", "noise"],
                        choices=["swarm", "ablation", "sensitivity", "noise", "conditioning", "meteors", "hazards"])
    parser.add_argument("--max-steps", type=int, default=500)
    parser.add_argument("--map", dest="map_source", default=SimulationConfig().map_source,
                        choices=MAP_SOURCES,
                        help="Terrain: mars (Jezero crater), atacama (Atacama Desert), "
                        "or procedural. The seed picks a real-map window or generates "
                        "procedural terrain.")
    parser.add_argument("--cell-m", type=float, default=None,
                        help="Size of one hex cell in metres (default: 50 mars, 20 atacama).")
    parser.add_argument("--gorges", action=argparse.BooleanOptionalAction, default=False,
                        help="Enable procedural gorge and canyon generation.")
    parser.add_argument("--gorge-extent", choices=("full", "partial"), default="full",
                        help="Procedural gorge extent: full trunk or partial trunk.")
    parser.add_argument("--output", type=Path, default=Path("results") / "study")
    parser.add_argument("--report-only", action="store_true",
                        help="Rebuild tables, figures and the report from the saved episodes.csv (no simulations).")
    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    out = args.output
    (out / "plots").mkdir(parents=True, exist_ok=True)
    if args.report_only:
        frame = pd.read_csv(out / "episodes.csv")
        # The header names the maps and runs of the saved episodes, not the
        # defaults of this command line.
        main_seeds = frame.loc[frame["part"] != "sensitivity", "seed"]
        seeds = main_seeds if len(main_seeds) else frame["seed"]
        args.base_seed, args.runs = int(seeds.min()), int(seeds.nunique())
        sens_seeds = frame.loc[frame["part"] == "sensitivity", "seed"]
        if len(sens_seeds):
            args.sens_runs = int(sens_seeds.nunique())
        saved = out / "run.json"
        seconds = json.loads(saved.read_text(encoding="utf-8")).get("seconds") if saved.exists() else None
    else:
        base = SimulationConfig(
            max_steps=args.max_steps,
            exploration_budget=args.max_steps,
            map_source=args.map_source,
            cell_m=args.cell_m,
            procedural_gorges_enabled=args.gorges,
            procedural_gorge_extent=args.gorge_extent,
        )
        tasks = build_tasks(args, base)
        print(f"Running {len(tasks)} simulations on held-out seeds {args.base_seed}+ ...")
        start = time.perf_counter()
        with ProcessPoolExecutor(max_workers=max(1, args.workers)) as executor:
            episodes = []
            for index, episode in enumerate(executor.map(_task, tasks, chunksize=8), 1):
                episodes.append(episode)
                if index % 200 == 0 or index == len(tasks):
                    print(f"  {index}/{len(tasks)}  ({(time.perf_counter() - start) / 60:.1f} min)", flush=True)
        seconds = time.perf_counter() - start
        frame = pd.DataFrame(episodes)
        # Saved before the tables and figures, so a failure there loses nothing
        # (rebuild with --report-only).
        frame.to_csv(out / "episodes.csv", index=False, float_format="%.6g")
        (out / "run.json").write_text(
            json.dumps({"simulations": len(frame), "seconds": round(seconds, 1)}), encoding="utf-8")

    from src.analytics import study_plots

    results: dict[str, Any] = {"simulations": len(frame)}
    if "swarm" in args.parts:
        sub = frame[frame["part"] == "swarm"]
        rates, tests = rate_rows(sub, ["test", "condition"]), swarm_tests(sub)
        rates.to_csv(out / "swarm_controls.csv", index=False, float_format="%.4f")
        tests.to_csv(out / "swarm_tests.csv", index=False, float_format="%.4g")
        study_plots.plot_swarm_controls(rates, out / "plots" / "swarm_controls.png")
        results["swarm"] = (rates, tests)
    if "ablation" in args.parts:
        sub = frame[frame["part"] == "ablation"]
        rates, tests = rate_rows(sub, ["test", "condition"]), ablation_tests(sub)
        rates.to_csv(out / "ablation.csv", index=False, float_format="%.4f")
        tests.to_csv(out / "ablation_tests.csv", index=False, float_format="%.4g")
        study_plots.plot_ablation(rates, out / "plots" / "ablation.png")
        results["ablation"] = (rates, tests)
    if "sensitivity" in args.parts:
        sub = frame[frame["part"] == "sensitivity"]
        rates = rate_rows(sub, ["test", "condition", "value"])
        rates.to_csv(out / "sensitivity.csv", index=False, float_format="%.4f")
        study_plots.plot_sensitivity(rates, SENSITIVITY, out / "plots" / "sensitivity.png")
        results["sensitivity"] = rates
    if "noise" in args.parts:
        sub = frame[frame["part"] == "noise"]
        rates = rate_rows(sub, ["condition", "value"])
        rates.to_csv(out / "noise.csv", index=False, float_format="%.4f")
        study_plots.plot_noise(rates, out / "plots" / "noise.png")
        results["noise"] = rates
    if "conditioning" in args.parts:
        sub = frame[frame["part"] == "conditioning"]
        rates, tests, curve = conditioning_rows(sub), conditioning_tests(sub), conditioning_curve(sub)
        rates.to_csv(out / "conditioning.csv", index=False, float_format="%.4f")
        tests.to_csv(out / "conditioning_tests.csv", index=False, float_format="%.4g")
        curve.to_csv(out / "conditioning_curve.csv", index=False, float_format="%.4f")
        study_plots.plot_conditioning(
            rates, curve, CONDITIONING_METEOR, out / "plots" / "conditioning.png"
        )
        results["conditioning"] = (rates, tests, curve)
    if "meteors" in args.parts:
        sub = frame[frame["part"] == "meteors"]
        rates, tests = meteor_rows(sub), meteor_tests(sub)
        rates.to_csv(out / "meteors.csv", index=False, float_format="%.4f")
        tests.to_csv(out / "meteor_tests.csv", index=False, float_format="%.4g")
        study_plots.plot_meteors(rates, CONDITIONING_METEOR, out / "plots" / "meteors.png")
        results["meteors"] = (rates, tests)
    if "hazards" in args.parts:
        sub = frame[frame["part"] == "hazards"]
        rates, tests, pooled_tests = hazard_rows(sub), hazard_tests(sub), hazard_pooled_tests(sub)
        pooled = hazard_rows(sub, ["terrain", "condition"])  # both missions
        curves = hazard_curves(sub, ["terrain", "test", "condition"])
        learning = hazard_curves(sub, ["condition"])  # all terrains and missions
        trial_curve = hazard_trial_curve(sub, ["condition"])
        rates.to_csv(out / "hazards.csv", index=False, float_format="%.4f")
        trial_curve.to_csv(out / "hazard_learning.csv", index=False, float_format="%.4f")
        tests.to_csv(out / "hazard_tests.csv", index=False, float_format="%.4g")
        pooled_tests.to_csv(out / "hazard_tests_pooled.csv", index=False, float_format="%.4g")
        curves.to_csv(out / "hazard_curves.csv", index=False, float_format="%.4f")
        threshold = ALL_HAZARDS["conditioned_fear"].response_threshold
        plots = out / "plots"
        study_plots.plot_hazard_survival(rates, curves, plots / "hazard_survival.png")
        study_plots.plot_hazard_route(rates, plots / "hazard_route.png")
        study_plots.plot_hazard_coverage(sub, curves, plots / "hazard_coverage.png")
        study_plots.plot_hazard_condition(rates, curves, "hull", plots / "hazard_hull.png")
        study_plots.plot_hazard_condition(rates, curves, "wheels", plots / "hazard_wheels.png")
        study_plots.plot_hazard_stress(rates, curves, plots / "hazard_stress.png")
        study_plots.plot_hazard_fears(rates, plots / "hazard_fears.png")
        study_plots.plot_hazard_damage(pooled, plots / "hazard_damage.png")
        study_plots.plot_hazard_learning(learning, trial_curve, threshold, plots / "hazard_learning.png")
        results["hazards"] = (rates, tests, pooled_tests, trial_curve)

    report = write_report(out, args, results, seconds)
    print(report.read_text(encoding="utf-8"))
    print(f"\nResults: {out.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
