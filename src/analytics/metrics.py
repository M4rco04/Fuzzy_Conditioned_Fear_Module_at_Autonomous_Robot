"""Data collection and episode-level metrics (Wiktor's analytics layer)."""

from __future__ import annotations

from collections.abc import Iterable
from statistics import fmean
from typing import Any

import mesa


def _mean(values: Iterable[float]) -> float:
    values = list(values)
    return float(fmean(values)) if values else 0.0


def _alive(model: Any) -> int:
    return sum(1 for rover in model.rovers() if rover.is_active)


def _model_fear_own(model: Any) -> int:
    return sum(rover.fear_events_own for rover in model.rovers())


def _model_fear_received(model: Any) -> int:
    return sum(rover.fear_events_received for rover in model.rovers())


def _model_fear_records(model: Any) -> int:
    return sum(len(rover.anxiety_memory) for rover in model.rovers())


def _model_destroyed(model: Any) -> int:
    return sum(1 for rover in model.rovers() if rover.is_destroyed)


def _model_overturned(model: Any) -> int:
    return sum(1 for rover in model.rovers() if rover.is_overturned)


def _model_goal_reached(model: Any) -> int:
    return sum(
        1 for rover in model.rovers() if rover.mission_status == "goal_reached"
    )


def _model_radio_sent(model: Any) -> int:
    return int(getattr(model.swarm, "total_sent", 0))


def setup_datacollector(model: Any) -> mesa.DataCollector:
    """Configure Mesa's standard collector plus the project's metrics."""


    def mean_stress(m: Any) -> float:
        return _mean(r.stress_level for r in m.rovers())

    def max_stress(m: Any) -> float:
        return max((r.stress_level for r in m.rovers()), default=0.0)

    def mean_battery(m: Any) -> float:
        return _mean(r.battery for r in m.rovers())

    def min_battery(m: Any) -> float:
        return min((r.battery for r in m.rovers()), default=0.0)

    def coverage_visited(m: Any) -> float:
        return m.coverage()[0]

    def coverage_discovered(m: Any) -> float:
        return m.coverage()[1]

    collector = mesa.DataCollector(
        model_reporters={
            "step": lambda m: m.step_count,
            "alive_rovers": _alive,
            "mean_battery": mean_battery,
            "min_battery": min_battery,
            "mean_stress": mean_stress,
            "max_stress": max_stress,
            "fear_events_own": _model_fear_own,
            "fear_events_received": _model_fear_received,
            "fear_records_total": _model_fear_records,
            "coverage_visited": coverage_visited,
            "coverage_discovered": coverage_discovered,
            "destroyed": _model_destroyed,
            "overturned": _model_overturned,
            "goal_reached": _model_goal_reached,
            "radio_packets_sent": _model_radio_sent,
            "radio_packets_received": lambda m: int(
                getattr(m, "radio_packets_received", 0)
            ),
            "termination_reason": lambda m: m.termination_reason,
        },
        agent_reporters={
            "position": lambda a: a.pos,
            "battery": lambda a: a.battery,
            "stress_level": lambda a: a.stress_level,
            "wheel_condition": lambda a: a.wheel_condition,
            "hull_condition": lambda a: a.hull_condition,
            "mission_status": lambda a: a.mission_status,
            "target": lambda a: a.target,
            "fear_events_own": lambda a: a.fear_events_own,
            "fear_events_received": lambda a: a.fear_events_received,
            "moves": lambda a: a.moves,
            "fear_entries": lambda a: a.fear_entries,
            "current_terrain": lambda a: (
                a.current_terrain_type.value
                if a.current_terrain_type is not None
                else None
            ),
        },
    )
    collector.agenttype_reporters = {}
    model.datacollector = collector
    return collector


def fears_safe_ground(rover: Any, level: float = 0.1) -> bool:
    """Panic indicator: the rover fears plain safe regolith."""

    from src.environment.terrain import SafeRegolith
    from src.model.types import hex_to_rgb

    return rover.fear_intensity(hex_to_rgb(SafeRegolith.color)) >= level


def collect_rover_metrics(rover: Any) -> dict[str, Any]:
    mean_stress = (
        rover.stress_sum / rover.stress_samples if rover.stress_samples else 0.0
    )
    strategy_stats: dict[str, Any] = {}
    if getattr(rover, "strategy", None) is not None:
        try:
            strategy_stats = dict(rover.strategy.statistics())
        except (AttributeError, NotImplementedError):
            strategy_stats = {}
    return {
        "rover_id": int(rover.unique_id),
        "alive": bool(rover.is_active),
        "mission_status": rover.mission_status,
        "steps_active": int(rover.moves),
        "moves": int(rover.moves),
        "backtracks": int(rover.backtracks),
        "unique_visited": len(rover.visited),
        "path_length": len(rover.path),
        "battery_used": 100.0 - float(rover.battery),
        "final_battery": float(rover.battery),
        "hull_damage": 100.0 - float(rover.hull_condition),
        "wheel_damage": 100.0 - float(rover.wheel_condition),
        "mean_stress": float(mean_stress),
        "max_stress": float(rover.stress_level),
        "critical_events": int(rover.critical_events),
        "fear_events_own": int(rover.fear_events_own),
        "fear_events_received": int(rover.fear_events_received),
        "fear_records": len(rover.anxiety_memory),
        "fear_entries": int(rover.fear_entries),
        "forced_fear_entries": int(rover.forced_fear_entries),
        "blocked_moves": int(rover.blocked_moves),
        "collisions": int(rover.collisions),
        "overturns": int(rover.overturns),
        "recoveries": int(rover.recoveries),
        "digging_out": bool(rover.is_digging),
        "waypoints_reached": int(rover.waypoints_reached)
        + int(rover.mission_status == "goal_reached"),
        "stuck_events": int(rover.stuck_events),
        "context_imprints": int(rover.context_imprints),
        "fears_safe_ground": fears_safe_ground(rover),
        "charging_steps": int(rover.charging_steps),
        "dust_shaded_charging_steps": int(rover.dust_shaded_charging_steps),
        "energy_charged": float(rover.energy_charged),
        "destroyed": bool(rover.is_destroyed),
        "overturned": bool(rover.is_overturned),
        "loss_cause": rover.loss_cause,
        "goal_reached": rover.mission_status == "goal_reached",
        "goal_step": rover.goal_step,
        "meteor_hits": int(rover.meteor_hits),
        "central_meteor_hits": int(rover.central_meteor_hits),
        "meteor_damage": float(rover.meteor_damage),
        "damage_during_shower": float(rover.damage_during_shower),
        "exposed_shower_steps": int(rover.exposed_shower_steps),
        "cue_association_final": float(rover.cue_association()),
        "paired_trials": int(rover.paired_trials),
        "unpaired_trials": int(rover.unpaired_trials),
        "cue_imprints_one_act": int(rover.cue_imprints_one_act),
        "shelter_steps": int(rover.shelter_steps),
        "false_alarm_shelter_steps": int(rover.false_alarm_shelter_steps),
        **hazard_rover_measures(rover),
        "target": rover.target,
        "final_position": rover.pos,
        "strategy_statistics": strategy_stats,
    }


# Measures of the storms, rockfalls and edge collapses per rover, named
# ``<hazard>_<measure>`` (src/agents/rover.py ``hazard_stats``): hits within
# reach, direct hits, damage (hull, and battery for lightning), steps within
# reach of the danger out of shelter; an edge collapse is a fall.
HAZARD_MEASURES = {
    "storm": ("hits", "direct_hits", "damage", "exposed_steps"),
    "rockfall": ("hits", "direct_hits", "damage", "exposed_steps"),
    "collapse": ("falls", "damage"),
}


# The four warning signals: the sky sign of a meteor shower, the dark storm
# sky, the tremor before a rockfall and the tilt before an edge collapse.
WARNING_SIGNALS = ("sky_sign", "storm_sky", "tremor", "tilt")
_SKY_SIGNALS = {"meteor": "sky_sign", "storm": "storm_sky"}


def signal_trials(rover: Any) -> dict[str, list[float]]:
    """Association of each warning signal after each of its conditioning
    trials, in order: one trial per event the rover lived through (own,
    by radio or imprinted in one act)."""

    trials: dict[str, list[float]] = {name: [] for name in WARNING_SIGNALS}
    hazard_of = getattr(rover, "_sky_hazard_of", None)
    for trial in getattr(rover, "cue_trials", []):
        if hazard_of is None:
            break
        if "signature" not in trial or "V_after" not in trial:
            continue
        name = _SKY_SIGNALS.get(hazard_of(tuple(trial["signature"])))
        if name is not None:
            trials[name].append(float(trial["V_after"]))
    for name, cue in getattr(rover, "ground_cues", {}).items():
        if name in trials:
            trials[name].extend(float(t["V_after"]) for t in cue.trials if "V_after" in t)
    return trials


def signal_peaks(rover: Any) -> dict[str, float]:
    """Highest association each warning signal reached in the episode (after
    any trial: own, by radio or imprinted in one act)."""

    return {name: max([0.0, *values]) for name, values in signal_trials(rover).items()}


def hazard_rover_measures(rover: Any) -> dict[str, Any]:
    """Hits, damage and exposure per hazard, the ground signals' associations
    and trials, the steps spent getting away from the walls, the warning
    signals learnt (association at the response threshold at least once) and
    the reactions started on a signal alone."""

    stats = getattr(rover, "hazard_stats", {})
    out: dict[str, Any] = {}
    for hazard, values in stats.items():
        for measure in HAZARD_MEASURES.get(hazard, ()):
            value = values.get(measure, 0)
            out[f"{hazard}_{measure}"] = float(value) if measure == "damage" else int(value)
    for hazard, count in getattr(rover, "signal_reactions", {}).items():
        out[f"{hazard}_signal_reactions"] = int(count)
    model = getattr(rover, "model", None)
    config = getattr(getattr(model, "config", None), "conditioned_fear", None)
    if config is not None and hasattr(rover, "cue_trials"):
        threshold = float(config.response_threshold)
        learnt = {name: int(peak >= threshold) for name, peak in signal_peaks(rover).items()}
        for name, flag in learnt.items():
            out[f"{name}_learnt"] = flag
        out["signals_learnt"] = sum(learnt.values())
    for name, cue in getattr(rover, "ground_cues", {}).items():
        out[f"{name}_association_final"] = float(rover.ground_association(name))
        out[f"{name}_paired_trials"] = int(cue.paired_trials)
        out[f"{name}_unpaired_trials"] = int(cue.unpaired_trials)
        out[f"{name}_imprints_one_act"] = int(cue.imprints_one_act)
    if hasattr(rover, "away_steps"):
        out["away_steps"] = int(rover.away_steps)
        out["false_alarm_away_steps"] = int(rover.false_alarm_away_steps)
    return out


def collect_episode_metrics(model: Any) -> dict[str, Any]:
    rovers = model.rovers()
    n = len(rovers)
    coverage_visited, coverage_discovered = model.coverage()
    goal_mode = model.config.mission_mode == "goal_navigation"
    if goal_mode:
        mission_success = bool(rovers) and all(
            rover.mission_status == "goal_reached" for rover in rovers
        )
    else:
        mission_success = (
            coverage_discovered >= model.config.coverage_target
            and not any(rover.is_destroyed for rover in rovers)
        )

    return {
        "mission_success": mission_success,
        "survival_rate": (
            sum(
                1
                for rover in rovers
                if not rover.is_destroyed
                and not rover.is_overturned
            )
            / n
            if n
            else 0.0
        ),
        "coverage_visited": coverage_visited,
        "coverage_discovered": coverage_discovered,
        "mean_battery": _mean(r.battery for r in rovers),
        "min_battery": min((r.battery for r in rovers), default=0.0),
        "mean_stress": _mean(r.stress_level for r in rovers),
        "max_stress": max((r.stress_level for r in rovers), default=0.0),
        "fear_events_own": sum(r.fear_events_own for r in rovers),
        "fear_events_received": sum(
            r.fear_events_received for r in rovers
        ),
        "fear_records_total": sum(len(r.anxiety_memory) for r in rovers),
        "radio_packets_sent": int(getattr(model.swarm, "total_sent", 0)),
        "radio_packets_received": int(
            getattr(model, "radio_packets_received", 0)
        ),
        "fear_entries_total": sum(r.fear_entries for r in rovers),
        "forced_fear_entries_total": sum(
            r.forced_fear_entries for r in rovers
        ),
        "blocked_moves_total": sum(r.blocked_moves for r in rovers),
        "collisions": sum(r.collisions for r in rovers),
        "overturns": sum(r.overturns for r in rovers),
        "recoveries": sum(r.recoveries for r in rovers),
        "waypoints_reached": sum(
            r.waypoints_reached + int(r.mission_status == "goal_reached")
            for r in rovers
        ),
        "stuck_events": sum(r.stuck_events for r in rovers),
        "context_imprints": sum(r.context_imprints for r in rovers),
        "fears_safe_ground": sum(1 for r in rovers if fears_safe_ground(r)),
        "charging_steps": sum(r.charging_steps for r in rovers),
        "dust_shaded_charging_steps": sum(
            r.dust_shaded_charging_steps for r in rovers
        ),
        "energy_charged": sum(r.energy_charged for r in rovers),
        "destroyed": sum(1 for r in rovers if r.is_destroyed),
        "overturned": sum(1 for r in rovers if r.is_overturned),
        "goal_reached": sum(
            1 for r in rovers if r.mission_status == "goal_reached"
        ),
        "meteor_showers": int(model.environment.showers),
        "meteor_false_alarms": int(model.environment.false_alarms),
        "meteor_impacts": int(model.environment.impacts_total),
        "meteor_hits": sum(r.meteor_hits for r in rovers),
        "central_meteor_hits": sum(r.central_meteor_hits for r in rovers),
        "lost_to_meteors": sum(1 for r in rovers if r.loss_cause == "meteor"),
        "meteor_damage": sum(r.meteor_damage for r in rovers),
        "damage_during_shower": sum(r.damage_during_shower for r in rovers),
        "exposed_shower_steps": sum(r.exposed_shower_steps for r in rovers),
        "cue_association_mean": _mean(r.cue_association() for r in rovers),
        "paired_trials": sum(r.paired_trials for r in rovers),
        "unpaired_trials": sum(r.unpaired_trials for r in rovers),
        "shelter_steps": sum(r.shelter_steps for r in rovers),
        "false_alarm_shelter_steps": sum(r.false_alarm_shelter_steps for r in rovers),
        **hazard_episode_measures(model, rovers),
        "steps": int(model.step_count),
        "termination_reason": model.termination_reason,
        "navigation_mode": model.config.navigation_mode,
        "mission_mode": model.config.mission_mode,
        "num_rovers": n,
    }


def hazard_episode_measures(model: Any, rovers: list[Any]) -> dict[str, Any]:
    """Events, hits, losses and reactions of the storms, rockfalls and edge
    collapses, summed over the rovers (the meteors have their own keys)."""

    out: dict[str, Any] = {}
    hazards = getattr(model, "hazards", {})
    for name in ("storm", "rockfall", "collapse"):
        hazard = hazards.get(name)
        if hazard is None:
            continue
        out[f"{name}_events"] = int(hazard.events)
        out[f"{name}_false_alarms"] = int(hazard.false_alarms)
    per_rover = [hazard_rover_measures(rover) for rover in rovers]
    keys = [key for key in (per_rover[0] if per_rover else {}) if not key.endswith("_final")]
    for key in keys:
        out[key] = sum(measures[key] for measures in per_rover)
    for name in ("tremor", "tilt"):
        key = f"{name}_association_final"
        if per_rover and key in per_rover[0]:
            out[f"{name}_association_mean"] = _mean(m[key] for m in per_rover)
    for cause in ("lightning", "rockfall", "collapse"):
        out[f"lost_to_{cause}"] = sum(1 for r in rovers if r.loss_cause == cause)
    out["terrain_changes"] = len(getattr(model, "terrain_changes", []))
    return out


def model_step_rows(model: Any) -> list[dict[str, Any]]:
    """Return per-step model metrics from Mesa's DataCollector."""

    frame = model.datacollector.get_model_vars_dataframe().reset_index()
    return frame.to_dict(orient="records")


def rover_step_rows(model: Any) -> list[dict[str, Any]]:
    """Return per-rover, per-step metrics from Mesa's DataCollector."""

    frame = model.datacollector.get_agent_vars_dataframe().reset_index()
    return frame.to_dict(orient="records")


__all__ = [
    "WARNING_SIGNALS",
    "collect_episode_metrics",
    "collect_rover_metrics",
    "model_step_rows",
    "rover_step_rows",
    "setup_datacollector",
    "signal_peaks",
    "signal_trials",
]
