"""Figures for ``root/study.py``.

Colour = variant family, always the same: blue = plain algorithm, orange =
anxiety mechanism, aqua = swarm (first three validated dark-mode slots).
Conditions within a family are told apart by their axis labels, never by
extra hues.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.analytics.analysis_plots import (
    SURFACE,
    TEXT,
    TEXT_MUTED,
    VARIANT_COLORS,
    _save,
    _style,
)

BLUE, ORANGE, AQUA, VIOLET = VARIANT_COLORS


def _family_color(condition: str) -> str:
    name = condition.lower()
    if name.startswith("swarm"):
        return AQUA
    if name.startswith("fuzzy"):
        return VIOLET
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
    rover), aqua the innate response, orange conditioned fear (the anxiety
    mechanism), violet the fixed rule (fuzzy rules). The lines keep this
    order from bottom to top, so only neighbouring hues meet (validated as
    adjacent pairs on the dark surface)."""

    name = condition.lower()
    if "innate" in name:
        return AQUA
    if "conditioned" in name:
        return ORANGE
    if "rule" in name or "fuzzy" in name:
        return VIOLET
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


__all__ = [
    "plot_ablation", "plot_conditioning", "plot_meteors", "plot_noise", "plot_sensitivity", "plot_swarm_controls",
]

