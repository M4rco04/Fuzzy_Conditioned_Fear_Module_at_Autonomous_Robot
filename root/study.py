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
                 the sky, the innate response, conditioned fear and the
                 fixed rule, all with the same fuzzy terrain rules (only on
                 request)

Example:
    uv run study --runs 100 --sens-runs 50 --workers 6
    uv run study --parts conditioning -n 10 --workers 2
    uv run study --parts meteors -n 200 --workers 12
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
    ConditionedFearConfig,
    HomeostatConfig,
    MeteorConfig,
    SimulationConfig,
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
INNATE = "Anxiety ×1, innate response only"
CONDITIONING_METEOR = MeteorConfig(
    enabled=True,
    trigger="scheduled",
    schedule=CONDITIONING_SHOWERS,
    false_alarm_schedule=CONDITIONING_FALSE_ALARMS,
    zone_center="rover",
)
CONDITIONING_CONDITIONS: list[tuple[str, str, int, bool]] = [
    # (condition, navigation mode, rovers, conditioned fear on)
    ("Plain ×1", "online", 1, False),
    ("Fuzzy rules ×1", "fuzzy", 1, False),
    (INNATE, "emotional", 1, False),
    ("Anxiety ×1 + conditioning", "emotional", 1, True),
    ("Swarm ×3 + conditioning", "swarm_emotional", 3, True),
]
CONDITIONED = "Anxiety ×1 + conditioning"
# (A, B, measure): paired tests of the conditioning part.
CONDITIONING_COMPARISONS = [
    # The anticipatory response against the innate one (both shelter while
    # meteors fall; only the conditioned rover does so on the sign).
    (INNATE, CONDITIONED, "exposed_learnt"),
    (INNATE, CONDITIONED, "exposed_after_extinction"),
    (INNATE, CONDITIONED, "damage_per_shower"),
    ("Fuzzy rules ×1", CONDITIONED, "shelter_per_false_alarm"),
    ("Fuzzy rules ×1", CONDITIONED, "exposed_learnt"),
    ("Plain ×1", CONDITIONED, "rovers_survived"),
]
CUE_CHECKPOINT = 10  # steps between saved points of the association curve

# Survival against the number of meteorites: 1-8 meteorites per shower step
# (``MeteorConfig.intensity``, 8-64 per shower) in two protocols, the one of
# the conditioning part (five showers, five signs alone that extinguish the
# fear, a last shower) and ten showers without a false alarm. All four
# conditions drive by the same fuzzy terrain rules (the hybrid rover is the
# fuzzy rover with a learnt sky response), so they differ only in the
# reaction to the sky: none at all, the innate response (shelter while
# meteors fall within reach), conditioned fear (also on the learnt sign) and
# the fixed rule of the fuzzy rover (shelter at every sign, known in advance).
METEOR_INTENSITIES = (1.0, 2.0, 3.0, 4.0, 6.0, 8.0)
METEOR_PROTOCOLS: list[tuple[str, tuple[int, ...], tuple[int, ...]]] = [
    # (protocol, showers, signs without a shower)
    ("5 showers + 5 false alarms", CONDITIONING_SHOWERS, CONDITIONING_FALSE_ALARMS),
    ("10 showers", tuple(range(30, 500, 50)), ()),
]
NO_SKY_RESPONSE = "No sky response"
INNATE_RESPONSE = "Innate response only"
CONDITIONED_FEAR = "Conditioned fear"
FIXED_RULE = "Fixed rule (fuzzy)"
METEOR_CONDITIONS: list[tuple[str, str, ConditionedFearConfig]] = [
    # (condition, navigation mode, sky response)
    (NO_SKY_RESPONSE, "hybrid", ConditionedFearConfig(enabled=False, innate_response=False)),
    (INNATE_RESPONSE, "hybrid", ConditionedFearConfig(enabled=False)),
    (CONDITIONED_FEAR, "hybrid", ConditionedFearConfig(enabled=True)),
    (FIXED_RULE, "fuzzy", ConditionedFearConfig(enabled=False)),
]
# (A, B): what B adds to A, tested at every number of meteorites.
METEOR_COMPARISONS = [
    (NO_SKY_RESPONSE, INNATE_RESPONSE),
    (INNATE_RESPONSE, CONDITIONED_FEAR),
    (CONDITIONED_FEAR, FIXED_RULE),
]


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
    return episode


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
        (f"Terrain: {_map_text(args)}. "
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
                  "`ConditionedFearConfig`. Plain rovers never react; all anxious rovers shelter while "
                  "meteors fall within reach (innate response); only the conditioned rover also "
                  "shelters on the sign alone; fuzzy rules shelter at every sign by a fixed rule. "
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
                  f"{100 * meteor.shelter_protection:.0f}% of the damage. One rover; all four conditions drive "
                  "by the same fuzzy terrain rules and differ only in the reaction to the sky: none, the "
                  "innate response (shelter while meteors fall within reach), conditioned fear (also on the "
                  "learnt sign) and the fixed rule of the fuzzy rover (shelter at every sign, known in "
                  "advance). Without a shelter within reach every rover goes on with its mission."), ""]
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
    report = out / "report.md"
    report.write_text("\n".join(text), encoding="utf-8")
    return report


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
                        choices=["swarm", "ablation", "sensitivity", "noise", "conditioning", "meteors"])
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

    report = write_report(out, args, results, seconds)
    print(report.read_text(encoding="utf-8"))
    print(f"\nResults: {out.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
