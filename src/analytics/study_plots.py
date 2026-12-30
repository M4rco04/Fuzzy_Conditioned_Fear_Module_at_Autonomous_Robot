"""Figures for ``root/study.py``.

Colour = variant family, always the same: blue = plain algorithm, orange =
anxiety mechanism, aqua = swarm, violet = fuzzy rules, magenta = hybrid
(validated dark-mode slots). Conditions within a family are told apart by
their axis labels, never by extra hues; only the hazard figures give the
hybrid rover with conditioning off a hue of its own (yellow).
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import colors as mcolors
from matplotlib.patches import Patch

from src.analytics.analysis_plots import (
    SURFACE,
    TEXT,
    TEXT_MUTED,
    VARIANT_COLORS,
    _save,
    _style,
)

BLUE, ORANGE, AQUA, VIOLET, MAGENTA = VARIANT_COLORS
YELLOW = "#d28e05"  # the hybrid rover with conditioning off (hazard figures)


def _family_color(condition: str) -> str:
    name = condition.lower()
    if name.startswith("swarm"):
        return AQUA
    if name.startswith("fuzzy"):
        return VIOLET
    if name.startswith("hybrid"):
        return MAGENTA
    if name.startswith("plain") or "plain" in name:
        return BLUE
    return ORANGE


def _bars(axis, labels, values, lows, highs, colors, percent=True, horizontal=False):
    scale = 100 if percent else 1
    values = np.asarray(values, float) * scale
    err = np.vstack([values - np.asarray(lows, float) * scale, np.asarray(highs, float) * scale - values])
    positions = np.arange(len(labels))
    if horizontal:
        axis.barh(positions, values, height=0.62, color=colors, zorder=2)
        axis.errorbar(values, positions, xerr=err, fmt="none", ecolor=TEXT_MUTED, capsize=3, lw=1, zorder=3)
        for y, v, hi in zip(positions, values, np.asarray(highs, float) * scale):
            axis.text(hi + (2 if percent else 0.5), y, f"{v:.0f}%" if percent else f"{v:.1f}",
                      va="center", color=TEXT, fontsize=8)
        axis.set_yticks(positions, labels)
        axis.invert_yaxis()
        axis.grid(axis="x", alpha=0.5, zorder=0)
    else:
        axis.bar(positions, values, width=0.62, color=colors, zorder=2)
        axis.errorbar(positions, values, yerr=err, fmt="none", ecolor=TEXT_MUTED, capsize=3, lw=1, zorder=3)
        for x, v, hi in zip(positions, values, np.asarray(highs, float) * scale):
            axis.text(x, hi + (2 if percent else 0.8), f"{v:.0f}%" if percent else f"{v:.1f}",
                      ha="center", va="bottom", color=TEXT, fontsize=8)
        axis.set_xticks(positions, labels, rotation=20, ha="right")
        axis.grid(axis="y", alpha=0.5, zorder=0)


def plot_swarm_controls(rates: pd.DataFrame, path: Path) -> Path:
    _style()
    explore = rates[rates["test"] == "exploration"]
    goal = rates[rates["test"] == "goal_navigation"]
    fig, axes = plt.subplots(1, 3, figsize=(16, 4.8))
    labels = list(explore["condition"])
    colors = [_family_color(c) for c in labels]
    _bars(axes[0], labels, explore["survival_rate"], explore["survival_ci_low"], explore["survival_ci_high"], colors)
    axes[0].set_ylim(0, 112)
    axes[0].set_title("Exploration: rover survival [%]", loc="left")
    sem = explore["terrain_discovered_sem"] * 1.96
    _bars(axes[1], labels, explore["terrain_discovered_mean"], explore["terrain_discovered_mean"] - sem,
          explore["terrain_discovered_mean"] + sem, colors, percent=False)
    axes[1].set_title("Exploration: terrain discovered [%]", loc="left")
    axes[1].set_ylim(0, max(explore["terrain_discovered_mean"] + sem) * 1.18)
    _bars(axes[2], list(goal["condition"]), goal["route_completed_rate"], goal["route_completed_ci_low"],
          goal["route_completed_ci_high"], colors)
    axes[2].set_ylim(0, 112)
    axes[2].set_title("Goal navigation: route completed [%]", loc="left")
    fig.suptitle("Swarm controls (per rover, 95% CI; blue = plain, orange = anxiety, aqua = swarm)",
                 x=0.01, ha="left", fontsize=11)
    fig.tight_layout()
    return _save(fig, path)


def plot_ablation(rates: pd.DataFrame, path: Path) -> Path:
    _style()
    conditions = list(dict.fromkeys(rates["condition"]))
    colors = [BLUE if "plain" in c.lower() else ORANGE if c == "Full model" else "#a8532f" for c in conditions]
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.6), sharey=True)
    for axis, test, column, title in (
        (axes[0], "exploration", "survival", "Exploration: rover survival [%]"),
        (axes[1], "goal_navigation", "route_completed", "Goal navigation: route completed [%]"),
    ):
        sub = rates[rates["test"] == test].set_index("condition").loc[conditions]
        _bars(axis, conditions, sub[f"{column}_rate"], sub[f"{column}_ci_low"], sub[f"{column}_ci_high"],
              colors, horizontal=True)
        full = sub.loc["Full model", f"{column}_rate"] * 100
        axis.axvline(full, color=ORANGE, ls=":", lw=1.2)
        axis.set_xlim(0, 112)
        axis.set_title(title, loc="left")
    fig.suptitle("Ablations of the anxiety model (single rover, 95% CI; dotted = full model)",
                 x=0.01, ha="left", fontsize=11)
    fig.tight_layout()
    return _save(fig, path)


def plot_sensitivity(rates: pd.DataFrame, parameters: Mapping[str, tuple], path: Path) -> Path:
    _style()
    plain = rates[rates["condition"] == "plain"]
    fig, axes = plt.subplots(2, len(parameters), figsize=(5 * len(parameters), 7), sharey=True)
    rows = (("exploration", "survival", "Exploration: survival [%]"),
            ("goal_navigation", "route_completed", "Goal: route completed [%]"))
    for col, (parameter, (label, values, default)) in enumerate(parameters.items()):
        for row, (test, column, ylabel) in enumerate(rows):
            axis = axes[row][col]
            sub = rates[(rates["condition"] == parameter) & (rates["test"] == test)].sort_values("value")
            x = np.arange(len(sub))
            axis.plot(x, sub[f"{column}_rate"] * 100, color=ORANGE, lw=2, marker="o", ms=5, label="Anxiety")
            axis.fill_between(x, sub[f"{column}_ci_low"] * 100, sub[f"{column}_ci_high"] * 100,
                              color=ORANGE, alpha=0.15, lw=0)
            ref = plain[plain["test"] == test].iloc[0]
            axis.axhline(ref[f"{column}_rate"] * 100, color=BLUE, ls="--", lw=1.5, label="Plain (reference)")
            axis.axhspan(ref[f"{column}_ci_low"] * 100, ref[f"{column}_ci_high"] * 100, color=BLUE, alpha=0.08)
            if default in list(sub["value"]):
                axis.axvline(list(sub["value"]).index(default), color=TEXT_MUTED, ls=":", lw=1)
            axis.set_xticks(x, [f"{v:g}" for v in sub["value"]])
            axis.set_ylim(0, 105)
            axis.grid(alpha=0.5)
            if row == 0:
                axis.set_title(label, loc="left")
            if row == 1:
                axis.set_xlabel("value (dotted = default)")
            if col == 0:
                axis.set_ylabel(ylabel)
    axes[0][0].legend(frameon=False, loc="upper right")
    fig.suptitle("Sensitivity of the anxiety rover (95% CI)", x=0.01, ha="left", fontsize=11)
    fig.tight_layout()
    return _save(fig, path)


def plot_noise(rates: pd.DataFrame, path: Path) -> Path:
    _style()
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.2))
    for condition in dict.fromkeys(rates["condition"]):
        sub = rates[rates["condition"] == condition].sort_values("value")
        color = _family_color(condition)
        axes[0].plot(sub["value"], sub["survival_rate"] * 100, color=color, lw=2, marker="o", ms=5, label=condition)
        axes[0].fill_between(sub["value"], sub["survival_ci_low"] * 100, sub["survival_ci_high"] * 100,
                             color=color, alpha=0.15, lw=0)
        axes[1].plot(sub["value"], sub["fears_per_rover_mean"], color=color, lw=2, marker="o", ms=5, label=condition)
    axes[0].set_ylim(0, 105)
    axes[0].set_title("Exploration: rover survival [%]", loc="left")
    axes[1].set_title("Remembered dangerous terrains per rover", loc="left")
    axes[1].set_ylim(bottom=0)
    for axis in axes:
        axis.set_xlabel("Camera RGB noise σ (per channel)")
        axis.grid(alpha=0.5)
    axes[0].legend(frameon=False)
    fig.suptitle("Effect of camera noise (band = 95% CI)", x=0.01, ha="left", fontsize=11)
    fig.tight_layout()
    return _save(fig, path)


def plot_conditioning(rates: pd.DataFrame, curve: pd.DataFrame, meteor, path: Path) -> Path:
    """Association curve with the protocol marked, and the shower damage."""

    _style()
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.4), gridspec_kw={"width_ratios": [1.6, 1]})
    axis = axes[0]
    for start in meteor.schedule:
        shower = start + meteor.warning_steps
        axis.axvspan(shower, shower + meteor.duration_steps, color=TEXT_MUTED, alpha=0.25, lw=0)
    for start in meteor.false_alarm_schedule:
        axis.axvline(start, color=TEXT_MUTED, lw=1, ls=":")
    for condition in dict.fromkeys(curve["condition"]):
        sub = curve[curve["condition"] == condition].sort_values("step")
        if sub["mean"].max() <= 0:
            continue  # never learns (plain, fuzzy rules, conditioning off)
        color = _family_color(condition)
        axis.plot(sub["step"], sub["mean"], color=color, lw=2, label=condition)
        axis.fill_between(sub["step"], sub["mean"] - 1.96 * sub["sem"], sub["mean"] + 1.96 * sub["sem"],
                          color=color, alpha=0.15, lw=0)
    axis.set_ylim(0, 1.05)
    axis.set_xlabel("Step (grey bands: showers; dotted: sign without a shower)")
    axis.set_title("Association V with the sky sign", loc="left")
    axis.grid(alpha=0.5)
    axis.legend(frameon=False, loc="upper right")
    labels = list(rates["condition"])
    values = rates["exposed_learnt_mean"].to_numpy(float)
    sem = rates["exposed_learnt_sem"].fillna(0).to_numpy(float)
    _bars(axes[1], labels, values, values - 1.96 * sem, values + 1.96 * sem,
          [_family_color(c) for c in labels], percent=False, horizontal=True)
    axes[1].set_title("Steps out of shelter under falling meteors, per shower\n(sign learnt)", loc="left")
    fig.suptitle("Conditioned fear of the sky sign (band and bars = 95% CI)", x=0.01, ha="left", fontsize=11)
    fig.tight_layout()
    return _save(fig, path)


def _sky_color(condition: str) -> str:
    """Hue of a reaction to the sky (meteor figure): blue none (as the plain
    rover), aqua unconditioned fear only (in
    result files older than the flight by conditioned fear alone), orange conditioned fear (the
    anxiety mechanism). The lines keep this order from bottom to top, so only
    neighbouring hues meet (validated as adjacent pairs on the dark
    surface). Result files written before the rename call unconditioned fear
    the innate response."""

    name = condition.lower()
    if "unconditioned" in name or "innate" in name:
        return AQUA
    if "conditioned" in name:
        return ORANGE
    return BLUE


def plot_meteors(rates: pd.DataFrame, meteor, path: Path) -> Path:
    """Survival against the number of meteorites, one panel per protocol."""

    _style()
    protocols = list(dict.fromkeys(rates["protocol"]))
    fig, axes = plt.subplots(1, len(protocols), figsize=(6.4 * len(protocols), 4.6), sharey=True, squeeze=False)
    for axis, protocol in zip(axes[0], protocols):
        part = rates[rates["protocol"] == protocol]
        values = sorted(part["value"].unique())
        for condition in dict.fromkeys(part["condition"]):
            sub = part[part["condition"] == condition].sort_values("value")
            color = _sky_color(condition)
            axis.plot(sub["value"], sub["survival_rate"] * 100, label=condition, color=color, lw=2, marker="o",
                      ms=6, mec=SURFACE, mew=1.5, solid_capstyle="round", zorder=3)
            axis.fill_between(sub["value"], sub["survival_ci_low"] * 100, sub["survival_ci_high"] * 100,
                              color=color, alpha=0.12, lw=0, zorder=2)
        axis.set_xticks(values, [f"{v:g}\n({v * meteor.duration_steps:g})" for v in values])
        axis.set_xlabel("Meteorites per shower step (per shower)")
        axis.set_title(protocol, loc="left")
        axis.set_ylim(0, 102)
        axis.grid(alpha=0.5)
    axes[0][0].set_ylabel("Rover survival [%]")
    axes[0][0].legend(frameon=False, loc="upper right")
    fig.suptitle("Survival against the number of meteorites: the same fuzzy terrain rules, a different reaction "
                 "to the sky (band = 95% CI)", x=0.01, ha="left", fontsize=11)
    fig.tight_layout()
    return _save(fig, path)


# Rover types of the hazard figures, in this order (validated as adjacent
# pairs on the dark surface): blue standard (as the plain rover), orange
# emotional (the anxiety mechanism), aqua swarm, violet fuzzy, yellow hybrid
# with conditioning off, magenta hybrid. The same hue means the same rover
# type in every panel of every hazard figure (and of the main experiment).
HAZARD_ROVER_COLORS = {
    "Standard": BLUE,
    "Emotional": ORANGE,
    "Swarm": AQUA,
    "Fuzzy": VIOLET,
    "Hybrid (unconditioned only)": YELLOW,
    "Hybrid": MAGENTA,
}
HAZARD_SIGNAL_TITLES = {
    "sky_sign": "Sky sign (meteor shower)",
    "storm_sky": "Dark storm sky (lightning)",
    "tremor": "Tremor (rock avalanche)",
    "tilt": "Tilt (edge collapse)",
}


def _rover_types(frame: pd.DataFrame) -> list[str]:
    present = set(frame["condition"])
    known = [c for c in HAZARD_ROVER_COLORS if c in present]
    return known + [c for c in dict.fromkeys(frame["condition"]) if c not in known]


def _grouped_bars(axis, frame: pd.DataFrame, groups: list[str], conditions: list[str], column: str,
                  low: str | None = None, high: str | None = None, sem: str | None = None,
                  scale: float = 1.0, labels: str | None = None, zero_labels: bool = True) -> None:
    """One bar per rover type in each group (terrain); error bars from an
    interval (``low``/``high``) or 1.96 standard errors (``sem``); with
    ``labels`` (a format, e.g. ``"{:.0f}%"``) the value above each bar (not
    above a zero with ``zero_labels=False``)."""

    width = 0.8 / max(1, len(conditions))
    positions = np.arange(len(groups))
    for index, condition in enumerate(conditions):
        rows = frame[frame["condition"] == condition].set_index("terrain").reindex(groups)
        values = rows[column].to_numpy(float) * scale
        x = positions - 0.4 + width * (index + 0.5)
        axis.bar(x, values, width=width * 0.88, color=HAZARD_ROVER_COLORS.get(condition, TEXT_MUTED),
                 label=condition, zorder=2)
        err = None
        if low is not None and high is not None:
            err = np.vstack([values - rows[low].to_numpy(float) * scale, rows[high].to_numpy(float) * scale - values])
        elif sem is not None:
            half = 1.96 * np.nan_to_num(rows[sem].to_numpy(float)) * scale
            err = np.vstack([np.minimum(half, values), half])
        if err is not None:
            err = np.nan_to_num(np.clip(err, 0, None))
            axis.errorbar(x, values, yerr=err, fmt="none", ecolor=TEXT_MUTED, capsize=2, lw=0.9, zorder=3)
        if labels is not None:
            tops = values + (err[1] if err is not None else 0)
            for xi, value, top in zip(x, values, tops):
                if value == 0 and not zero_labels:
                    continue
                # A dash where there is nothing to measure (no survivors).
                text, y = (labels.format(value), top) if np.isfinite(value) else ("–", 0.0)
                axis.annotate(text, (xi, y), xytext=(0, 2), textcoords="offset points", ha="center",
                              va="bottom", color=TEXT_MUTED, fontsize=7)
    axis.set_xticks(positions, [g.replace(" (", "\n(") for g in groups])
    # Fixed, so a group whose bars are all missing keeps its place.
    axis.set_xlim(-0.5, len(groups) - 0.5)
    axis.grid(axis="y", alpha=0.5, zorder=0)
    axis.set_axisbelow(True)


def _legend_top(fig, axis, conditions: list[str]) -> None:
    handles, labels = axis.get_legend_handles_labels()
    order = [labels.index(c) for c in conditions if c in labels]
    if not order:
        return  # nothing drawn in this panel (too few rovers for a curve)
    fig.legend([handles[i] for i in order], [labels[i] for i in order], frameon=False, loc="upper right",
               ncol=len(order), bbox_to_anchor=(0.995, 0.995))


MISSION_TITLES = {"exploration": "Exploration", "goal_navigation": "Goal navigation"}


def _measure_figure(rates: pd.DataFrame, curves: pd.DataFrame | None, rows: list[tuple[str, str]], bars: dict,
                    series: str | None, curve_label: str, suptitle: str, path: Path,
                    limits: tuple[float, float] | None = None, curve_limits: tuple[float, float] | None = None,
                    labels: str = "{:.0f}") -> Path:
    """One measure in one file: per mission (row) the value at the end of the
    mission, grouped by terrain with 95% CI, and (with ``series``) its course
    over the steps on each terrain, one bar or line per rover type."""

    _style()
    terrains = list(dict.fromkeys(rates["terrain"]))
    conditions = _rover_types(rates)
    columns = 1 + (len(terrains) if series else 0)
    width = 13.0 if columns == 1 else 5.4 * (columns + 0.35)
    fig = plt.figure(figsize=(width, 4.6 * len(rows) + 0.6))
    grid = fig.add_gridspec(len(rows), columns, width_ratios=[1.35] + [1] * (columns - 1))
    legend_axis = None
    for row, (test, bar_title) in enumerate(rows):
        axis = fig.add_subplot(grid[row, 0])
        _grouped_bars(axis, rates[rates["test"] == test], terrains, conditions, labels=labels, **bars)
        axis.set_title(f"{MISSION_TITLES.get(test, test)}: {bar_title}", loc="left")
        axis.set_ylim(*(limits or (0, None)))
        if limits is None:
            axis.set_ylim(0, axis.get_ylim()[1] * 1.06)
        legend_axis = legend_axis or axis
        if not series or curves is None:
            continue
        sub = curves[curves["test"] == test]
        for col, terrain in enumerate(terrains, start=1):
            axis = fig.add_subplot(grid[row, col])
            for condition in conditions:
                _curve(axis, sub[sub["terrain"] == terrain], condition, series)
            axis.set_title(f"{terrain} · {MISSION_TITLES.get(test, test).lower()}", loc="left")
            axis.set_ylim(*(curve_limits or (0, None)))
            axis.set_xlim(0, None)
            axis.grid(alpha=0.5)
            if col == 1:
                axis.set_ylabel(curve_label)
            if row == len(rows) - 1:
                axis.set_xlabel("Step")
    _legend_top(fig, legend_axis, conditions)
    fig.suptitle(suptitle, x=0.01, ha="left", fontsize=11)
    fig.tight_layout(rect=(0, 0, 1, 0.98))
    return _save(fig, path)


BOTH_MISSIONS = ["exploration", "goal_navigation"]
CURVE_NOTE = "lines: mean over the rovers still operational, drawn while at least {} are; band = 95% CI"


def plot_hazard_survival(rates: pd.DataFrame, curves: pd.DataFrame, path: Path) -> Path:
    """Survival per terrain and rover type, at the end and over the steps."""

    return _measure_figure(
        rates, curves, [(test, "rovers that survived [%]") for test in BOTH_MISSIONS],
        {"column": "survival_rate", "low": "survival_ci_low", "high": "survival_ci_high", "scale": 100},
        "op", "Rovers operational [%]",
        "Rover survival under all four hazards (bars: end of the mission, 95% Wilson interval; lines: rovers still "
        "operational, band = 95% CI)", path, limits=(0, 105), curve_limits=(0, 102), labels="{:.0f}%")


def plot_hazard_route(rates: pd.DataFrame, path: Path) -> Path:
    """Route completion in goal navigation per terrain and rover type."""

    return _measure_figure(
        rates, None, [("goal_navigation", "route completed [%]")],
        {"column": "route_completed_rate", "low": "route_completed_ci_low", "high": "route_completed_ci_high",
         "scale": 100},
        None, "", "Route completed under all four hazards (95% Wilson interval)", path, limits=(0, 105),
        labels="{:.0f}%")


def _grouped_boxes(axis, frame: pd.DataFrame, groups: list[str], conditions: list[str], column: str,
                   labels: str = "{:.1f}") -> None:
    """One box per rover type in each group (terrain) over the simulations:
    median and quartiles, whiskers to 1.5 IQR, every simulation a faint dot;
    the median written above the whisker."""

    width = 0.8 / max(1, len(conditions))
    positions = np.arange(len(groups))
    rng = np.random.default_rng(0)
    for index, condition in enumerate(conditions):
        color = HAZARD_ROVER_COLORS.get(condition, TEXT_MUTED)
        rows = frame[frame["condition"] == condition]
        data, places = [], []
        for group, x in zip(groups, positions - 0.4 + width * (index + 0.5)):
            values = rows.loc[rows["terrain"] == group, column].astype(float).dropna().to_numpy()
            if len(values):
                data.append(values)
                places.append(x)
        if not data:
            continue
        box = axis.boxplot(
            data, positions=places, widths=width * 0.72, showfliers=False, patch_artist=True,
            medianprops={"color": TEXT, "lw": 1.6}, whiskerprops={"color": color, "lw": 1.1},
            capprops={"color": color, "lw": 1.1}, boxprops={"lw": 1.3}, zorder=3,
        )
        for patch in box["boxes"]:
            patch.set_facecolor(mcolors.to_rgba(color, 0.22))
            patch.set_edgecolor(color)
        for x, values, cap in zip(places, data, box["caps"][1::2]):
            jitter = rng.uniform(-width * 0.28, width * 0.28, len(values))
            axis.scatter(x + jitter, values, s=5, color=color, alpha=0.35, lw=0, zorder=2)
            top = max(float(cap.get_ydata()[0]), float(values.max()))
            axis.annotate(labels.format(float(np.median(values))), (x, top), xytext=(0, 3),
                          textcoords="offset points", ha="center", va="bottom", color=TEXT_MUTED, fontsize=7)
    axis.set_xticks(positions, [g.replace(" (", "\n(") for g in groups])
    axis.set_xlim(-0.5, len(groups) - 0.5)
    axis.grid(axis="y", alpha=0.5, zorder=0)
    axis.set_axisbelow(True)


def plot_hazard_coverage(episodes: pd.DataFrame, curves: pd.DataFrame, path: Path) -> Path:
    """Terrain discovered in exploration: per simulation at the end (box
    plot) and its mean course over the steps."""

    _style()
    frame = episodes[episodes["test"] == "exploration"]
    terrains = list(dict.fromkeys(episodes["terrain"]))
    conditions = _rover_types(episodes)
    steps = int(curves.loc[curves["series"] == "cov", "step"].max()) if not curves.empty else 0
    columns = 1 + len(terrains)
    fig = plt.figure(figsize=(5.4 * (columns + 0.35), 5.2))
    grid = fig.add_gridspec(1, columns, width_ratios=[1.35] + [1] * (columns - 1))
    axis = fig.add_subplot(grid[0, 0])
    _grouped_boxes(axis, frame, terrains, conditions, "terrain_discovered_pct")
    axis.set_title(f"Exploration: terrain discovered after {steps} steps [%]", loc="left")
    axis.set_ylim(0, axis.get_ylim()[1] * 1.05)
    sub = curves[curves["test"] == "exploration"]
    for col, terrain in enumerate(terrains, start=1):
        line_axis = fig.add_subplot(grid[0, col])
        for condition in conditions:
            _curve(line_axis, sub[sub["terrain"] == terrain], condition, "cov")
        line_axis.set_title(f"{terrain} · exploration", loc="left")
        line_axis.set_ylim(0, None)
        line_axis.set_xlim(0, None)
        line_axis.grid(alpha=0.5)
        line_axis.set_xlabel("Step")
        if col == 1:
            line_axis.set_ylabel("Terrain discovered [%] (mean)")
    handles = [Patch(facecolor=mcolors.to_rgba(HAZARD_ROVER_COLORS.get(c, TEXT_MUTED), 0.22),
                     edgecolor=HAZARD_ROVER_COLORS.get(c, TEXT_MUTED), label=c) for c in conditions]
    fig.legend(handles=handles, frameon=False, loc="upper right", ncol=len(handles), bbox_to_anchor=(0.995, 0.995))
    fig.suptitle("Terrain discovered in exploration under all four hazards (boxes: simulations at the end of the "
                 "mission, median and quartiles, whiskers 1.5 IQR, dots = simulations; lines: mean, band = 95% CI; "
                 "a lost rover keeps what it discovered)", x=0.01, ha="left", fontsize=11)
    fig.tight_layout(rect=(0, 0, 1, 0.98))
    return _save(fig, path)


def plot_hazard_condition(rates: pd.DataFrame, curves: pd.DataFrame, part: str, path: Path) -> Path:
    """Hull (``part="hull"``) or wheel condition [%]: of the survivors at the
    end of the mission and of the rovers still operational over the steps."""

    name = {"hull": "Hull", "wheels": "Wheel"}[part]
    return _measure_figure(
        rates, curves, [(test, f"{name.lower()} condition of the survivors [%]") for test in BOTH_MISSIONS],
        {"column": f"{part}_end_mean", "sem": f"{part}_end_sem"},
        part, f"{name} condition [%]",
        f"{name} condition under all four hazards (bars: rovers that survived, at the end of the mission, 95% CI; "
        + CURVE_NOTE.format(MIN_CURVE_ROVERS) + ")", path, limits=(0, 105), curve_limits=(0, 102))


def plot_hazard_stress(rates: pd.DataFrame, curves: pd.DataFrame, path: Path) -> Path:
    """Stress: its mean over the mission and its course over the steps."""

    return _measure_figure(
        rates, curves, [(test, "mean stress over the mission") for test in BOTH_MISSIONS],
        {"column": "stress_mean", "sem": "stress_mean_sem"},
        "stress", "Mean stress",
        "Stress under all four hazards (bars: mean over the steps a rover was operational, 95% CI; "
        + CURVE_NOTE.format(MIN_CURVE_ROVERS) + ")", path, labels="{:.1f}")


def plot_hazard_fears(rates: pd.DataFrame, path: Path) -> Path:
    """Learnt fears per rover: warning signals learnt (of four) and terrain
    fears in memory, per mission, terrain and rover type."""

    _style()
    terrains = list(dict.fromkeys(rates["terrain"]))
    conditions = _rover_types(rates)
    fig, axes = plt.subplots(2, 2, figsize=(17, 9.8), squeeze=False)
    for row, test in enumerate(BOTH_MISSIONS):
        frame = rates[rates["test"] == test]
        mission = MISSION_TITLES[test]
        signals, terrain = axes[row]
        _grouped_bars(signals, frame, terrains, conditions, "signals_learnt_per_rover", sem="signals_learnt_sem",
                      labels="{:.1f}", zero_labels=False)
        signals.set_title(f"{mission}: warning signals learnt per rover (of 4)", loc="left")
        signals.set_ylim(0, 4.3)
        _grouped_bars(terrain, frame, terrains, conditions, "fears_per_rover_mean", sem="fears_per_rover_sem",
                      labels="{:.1f}", zero_labels=False)
        terrain.set_title(f"{mission}: terrain fears in memory per rover", loc="left")
        terrain.set_ylim(0, terrain.get_ylim()[1] * 1.08)
    _legend_top(fig, axes[0][0], conditions)
    fig.suptitle("Learnt fears under all four hazards (mean, 95% CI; a signal counts as learnt once its association "
                 "reached the response threshold)", x=0.01, ha="left", fontsize=11)
    fig.tight_layout(rect=(0, 0, 1, 0.98))
    return _save(fig, path)


def plot_hazard_damage(rates: pd.DataFrame, path: Path) -> Path:
    """Per hazard (both missions pooled): rovers lost, the damage (or falls)
    per event faced and the share of events answered on the warning signal
    alone, grouped by terrain, one bar per rover type."""

    _style()
    terrains = list(dict.fromkeys(rates["terrain"]))
    conditions = _rover_types(rates)
    hazards = [
        ("meteors", "meteor", "Meteor showers", "meteor_damage_per_event", "hull damage per shower", 1),
        ("lightning", "storm", "Storms", "storm_damage_per_event", "hull damage per storm", 1),
        ("rockfall", "rockfall", "Rock avalanches", "rockfall_damage_per_event", "hull damage per rockfall", 1),
        ("collapse", "collapse", "Edge collapses", "collapse_falls_per_event", "falls per collapse [%]", 100),
    ]
    fig, axes = plt.subplots(3, 5, figsize=(26, 12.5))
    for col, (loss, hazard, title, per_event, label, scale) in enumerate(hazards):
        top, middle, bottom = axes[0][col], axes[1][col], axes[2][col]
        _grouped_bars(top, rates, terrains, conditions, f"lost_to_{loss}_rate", scale=100)
        top.set_title(f"{title}: rovers lost [%]", loc="left")
        _grouped_bars(middle, rates, terrains, conditions, per_event, scale=scale)
        middle.set_title(f"{title}: {label}", loc="left")
        _grouped_bars(bottom, rates, terrains, conditions, f"{hazard}_reactions_per_event", scale=100)
        bottom.set_title(f"{title}: answered on the signal alone [%]", loc="left")
        for axis in (top, middle, bottom):
            axis.set_ylim(0, None)
    other = axes[0][4]
    _grouped_bars(other, rates, terrains, conditions, "lost_to_other_rate", scale=100)
    other.set_title("Terrain, wheels, battery: rovers lost [%]", loc="left")
    other.set_ylim(0, None)
    damage = axes[1][4]
    rates = rates.copy()
    rates["hazard_damage_per_rover"] = sum(rates[f"{hazard}_damage_per_rover"] for _, hazard, *_ in hazards)
    _grouped_bars(damage, rates, terrains, conditions, "hazard_damage_per_rover")
    damage.set_title("All four: hull damage per rover", loc="left")
    damage.set_ylim(0, None)
    reactions = axes[2][4]
    _grouped_bars(reactions, rates, terrains, conditions, "signal_reactions_per_rover")
    reactions.set_title("All four: reactions to a signal alone per rover", loc="left")
    reactions.set_ylim(0, None)
    _legend_top(fig, axes[0][0], conditions)
    fig.suptitle("Losses, damage per event and anticipatory reactions per hazard (exploration and goal navigation "
                 "pooled; every event comes to the rover)", x=0.01, ha="left", fontsize=11)
    fig.tight_layout(rect=(0, 0, 1, 0.98))
    return _save(fig, path)


# Points of a time course measured over fewer rovers than this are not drawn
# (the mean of the last few survivors is noise).
MIN_CURVE_ROVERS = 10


def _curve(axis, curves: pd.DataFrame, condition: str, series: str, scale: float = 1.0) -> None:
    sub = curves[(curves["condition"] == condition) & (curves["series"] == series)].sort_values("step")
    sub = sub[sub["n"] >= MIN_CURVE_ROVERS]
    if sub.empty:
        return
    color = HAZARD_ROVER_COLORS.get(condition, TEXT_MUTED)
    mean = sub["mean"].to_numpy(float) * scale
    half = 1.96 * sub["sem"].to_numpy(float) * scale
    axis.plot(sub["step"], mean, color=color, lw=2, label=condition, solid_capstyle="round", zorder=3)
    axis.fill_between(sub["step"], mean - half, mean + half, color=color, alpha=0.12, lw=0, zorder=2)


def _threshold(axis, threshold: float) -> None:
    axis.axhline(threshold, color=TEXT_MUTED, ls=":", lw=1.2, zorder=1)
    axis.text(0.98, threshold - 0.015, f"response threshold {threshold:g}", color=TEXT_MUTED, fontsize=8,
              ha="right", va="top", transform=axis.get_yaxis_transform())


def plot_hazard_learning(curves: pd.DataFrame, trials: pd.DataFrame | None, threshold: float, path: Path) -> Path:
    """Association of each warning signal (all terrains and missions), for the
    rover types that learn: after each event of its hazard the rover lived
    through (top) and over the steps (bottom); the response threshold
    dotted."""

    _style()
    learners = [c for c in _rover_types(curves) if c in ("Emotional", "Swarm", "Hybrid")] or _rover_types(curves)
    # Side by side around each event, 0.12 apart.
    offsets = [0.12 * (index - (len(learners) - 1) / 2) for index in range(len(learners))]
    by_event = trials is not None and not trials.empty
    rows = 2 if by_event else 1
    fig, axes = plt.subplots(rows, len(HAZARD_SIGNAL_TITLES), figsize=(22, 4.8 * rows + 0.4), squeeze=False)
    if by_event:
        for axis, (signal, title) in zip(axes[0], HAZARD_SIGNAL_TITLES.items()):
            firsts = []
            for offset, condition in zip(offsets, learners):
                sub = trials[(trials["condition"] == condition) & (trials["signal"] == signal)].sort_values("event")
                sub = sub[sub["n"] >= MIN_CURVE_ROVERS]
                if sub.empty:
                    continue
                color = HAZARD_ROVER_COLORS.get(condition, TEXT_MUTED)
                x = sub["event"].to_numpy(float) + offset
                mean = sub["mean"].to_numpy(float)
                half = 1.96 * sub["sem"].to_numpy(float)
                axis.plot(x, mean, color=color, lw=2, marker="o", ms=7, mec=SURFACE, mew=1.5, label=condition,
                          zorder=3)
                axis.errorbar(x, mean, yerr=half, fmt="none", ecolor=color, elinewidth=1.2, capsize=3, zorder=2)
                first = sub[sub["event"] == 1]
                if not first.empty:
                    firsts.append((condition, first.iloc[0]))
            if firsts:
                # One named block under the first event, where no line runs:
                # each rover's value and its share at the threshold.
                lines = [f"{c} {r['mean']:.2f} ({100 * r['learnt']:.0f}% learnt)" for c, r in firsts]
                low = min(float(r["mean"]) for _, r in firsts)
                axis.text(1.14, low - 0.05, "After event 1:\n" + "\n".join(lines), color=TEXT, fontsize=8,
                          va="top", ha="left", linespacing=1.4)
            _threshold(axis, threshold)
            axis.set_title(f"{title}: after each event", loc="left")
            axis.set_ylim(0, 1.02)
            events = int(trials["event"].max())
            axis.set_xticks(range(events + 1), ["before"] + [str(k) for k in range(1, events + 1)])
            axis.set_xlim(-0.35, events + 0.35)
            axis.set_xlabel("Events of this hazard the rover lived through")
            axis.grid(alpha=0.5)
        axes[0][0].set_ylabel("Association V (mean, 95% CI)")
    for axis, (signal, title) in zip(axes[-1], HAZARD_SIGNAL_TITLES.items()):
        for condition in learners:
            _curve(axis, curves, condition, f"v_{signal}")
        _threshold(axis, threshold)
        axis.set_title(f"{title}: over the steps", loc="left")
        axis.set_ylim(0, 1.02)
        axis.set_xlim(0, None)
        axis.set_xlabel("Step")
        axis.grid(alpha=0.5)
    axes[-1][0].set_ylabel("Association V (mean over rovers operational)")
    _legend_top(fig, axes[-1][0], learners)
    fig.suptitle("Learning of the warning signals (all terrains and missions; the standard and fuzzy rovers and the "
                 "hybrid one with conditioning off learn nothing). Top: after the 1st, 2nd, ... event of the hazard, "
                 "over the rovers that lived through that many.\nBottom: over the steps, mean over all rovers still "
                 "operational, also those that have not met the hazard yet (so it rises with the share that has).",
                 x=0.01, ha="left", fontsize=11)
    # tight_layout keeps room for the suptitle itself; the rect only spares the
    # band above it (the suptitle stands at y = 0.98).
    fig.tight_layout(rect=(0, 0, 1, 0.98))
    return _save(fig, path)


__all__ = [
    "plot_ablation", "plot_conditioning", "plot_hazard_condition", "plot_hazard_coverage", "plot_hazard_damage",
    "plot_hazard_fears", "plot_hazard_learning", "plot_hazard_route", "plot_hazard_stress", "plot_hazard_survival",
    "plot_meteors", "plot_noise", "plot_sensitivity", "plot_swarm_controls",
]

