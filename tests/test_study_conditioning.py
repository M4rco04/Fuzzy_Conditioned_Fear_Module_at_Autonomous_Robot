"""The conditioning part of ``uv run study``."""

from __future__ import annotations

import math
from itertools import pairwise

import pandas as pd

import tests.conftest  # noqa: F401  (import order of the package)
from config.config import SimulationConfig
from root import study


def _args(*parts, runs=2):
    return study.build_parser().parse_args(["--parts", *parts, "-n", str(runs)])


def test_conditioning_is_a_study_part_on_request_only():
    assert "conditioning" not in study.build_parser().parse_args([]).parts
    tasks = study.build_tasks(_args("conditioning"), SimulationConfig(max_steps=500))
    assert len(tasks) == len(study.CONDITIONING_CONDITIONS) * 2
    by_condition = {task[1]: task for task in tasks}
    learner = by_condition[study.CONDITIONED][3]
    assert learner.meteor.enabled and learner.conditioned_fear.enabled
    control = by_condition[study.INNATE][3]
    assert control.meteor.enabled and not control.conditioned_fear.enabled
    assert control.meteor == learner.meteor  # same showers for both


def test_other_parts_get_no_meteors():
    tasks = study.build_tasks(_args("noise", runs=1), SimulationConfig(max_steps=500))
    assert all(not task[3].meteor.enabled for task in tasks)


def _episode(condition, seed, rovers, damage, false_alarm_steps, curve):
    row = {
        "part": "conditioning", "condition": condition, "test": "exploration", "seed": seed,
        "rovers": rovers, "rovers_survived": rovers, "rovers_at_goal": 0,
        "terrain_discovered_pct": 10.0, "fear_imprints": 0, "fears_per_rover": 0.0,
        "rovers_fearing_safe_ground": 0, "meteor_hits": rovers, "damage_during_shower": damage,
        "false_alarm_shelter_steps": false_alarm_steps, "shelter_steps": false_alarm_steps,
        "cue_association": curve[-1], "paired_trials": 3 * rovers, "unpaired_trials": 5 * rovers,
        "exposed_learnt": 2.0, "exposed_after_extinction": 1.0, "damage_per_shower": 1.5,
        "shelter_per_false_alarm": 0.5,
    }
    row.update({f"cue_v_{10 * (i + 1):04d}": v for i, v in enumerate(curve)})
    return row


def test_tables_are_per_rover_and_the_curve_follows_the_protocol():
    frame = pd.DataFrame([
        _episode(study.CONDITIONED, 1, 1, 6.0, 2, [0.0, 0.35, 0.58, 0.46]),
        _episode(study.CONDITIONED, 2, 1, 4.0, 4, [0.0, 0.35, 0.58, 0.46]),
        _episode("Swarm ×3 + conditioning", 1, 3, 30.0, 6, [0.0, 0.5, 0.7, 0.6]),
        _episode("Swarm ×3 + conditioning", 2, 3, 30.0, 6, [0.0, 0.5, 0.7, 0.6]),
    ])
    rates = study.conditioning_rows(frame).set_index("condition")
    assert rates.loc[study.CONDITIONED, "damage_during_shower_mean"] == 5.0
    assert rates.loc["Swarm ×3 + conditioning", "damage_during_shower_mean"] == 10.0
    assert rates.loc["Swarm ×3 + conditioning", "meteor_hits_mean"] == 1.0
    curve = study.conditioning_curve(frame)
    learner = curve[curve["condition"] == study.CONDITIONED].sort_values("step")
    assert list(learner["step"]) == [10, 20, 30, 40]
    assert list(learner["mean"]) == [0.0, 0.35, 0.58, 0.46]


def test_the_curve_follows_only_the_rovers_still_operational():
    nan = float("nan")
    frame = pd.DataFrame([
        _episode(study.CONDITIONED, 1, 1, 6.0, 2, [0.0, 0.5, 0.4, 0.32]),
        # Destroyed with V = 1 after the second checkpoint: not a rover that
        # failed to unlearn the sign.
        _episode(study.CONDITIONED, 2, 1, 6.0, 0, [0.0, 1.0, nan, nan]),
    ])
    learner = study.conditioning_curve(frame).sort_values("step")
    assert list(learner["mean"]) == [0.0, 0.75, 0.4, 0.32]
    assert list(learner["n"]) == [2, 2, 1, 1]


def test_a_destroyed_rover_leaves_the_association_curve(monkeypatch):
    from root import analyze

    config = study._apply(
        SimulationConfig(width=30, height=30, max_steps=60, exploration_budget=60),
        {"meteor": study.CONDITIONING_METEOR,
         "conditioned_fear": study.ConditionedFearConfig(enabled=True)},
    )
    build = analyze.MarsSimulation

    def destroyed_at_step_20(config):
        model = build(config=config)
        step = model.step

        def step_and_destroy():
            step()
            if model.step_count == 20:
                for rover in model.rovers():
                    rover.is_destroyed = True

        model.step = step_and_destroy
        return model

    monkeypatch.setattr(analyze, "MarsSimulation", destroyed_at_step_20)
    curve = analyze._run_one((config, "emotional", "emotional", 1, "exploration", 3))["cue_curve"]
    assert len(curve) >= 20
    assert not math.isnan(curve[18]) and math.isnan(curve[19])


def test_episode_columns_of_a_conditioning_run():
    config = study._apply(
        SimulationConfig(width=30, height=30, max_steps=60, exploration_budget=60),
        {"meteor": study.CONDITIONING_METEOR,
         "conditioned_fear": study.ConditionedFearConfig(enabled=True)},
    )
    episode = study._task(("conditioning", study.CONDITIONED, None, config, study.CONDITIONED,
                           "emotional", 1, "exploration", 3))
    assert episode["meteor_showers"] >= 1
    for column in ("damage_during_shower", "false_alarm_shelter_steps", "cue_association",
                   "paired_trials", "unpaired_trials", "exposed_shower_steps", "exposed_learnt",
                   "exposed_after_extinction", "exposed_shower_1", "damage_per_shower",
                   "shelter_per_false_alarm"):
        assert column in episode
    assert [k for k in episode if k.startswith("cue_v_")] == [f"cue_v_{s:04d}" for s in range(10, 61, 10)]


def _result(operational, exposure, events, damage=None, shelter=None):
    n = len(operational)
    return {"operational_curve": operational, "exposure_curve": exposure,
            "shower_damage_curve": damage or [0.0] * n,
            "false_alarm_shelter_curve": shelter or [0] * n, "sky_events": events}


def _shower(event_id, onset, start, end):
    return [{"type": "meteor_warning", "step": onset, "event_id": event_id},
            {"type": "meteor_shower_start", "step": start, "event_id": event_id},
            {"type": "meteor_shower_end", "step": end, "event_id": event_id}]


def test_a_shower_no_rover_faced_is_undefined_not_zero():
    # Shower 1 at 2-5 (exposed 2 steps), rover destroyed at step 6, shower 2
    # at 8-10 never faced.
    operational = [1, 1, 1, 1, 1, 0, 0, 0, 0, 0]
    exposure = [0, 0, 1, 2, 2, 2, 2, 2, 2, 2]
    out = study.sky_event_measures(_result(operational, exposure,
                                           _shower(1, 2, 3, 5) + _shower(2, 8, 9, 10)), showers=2)
    assert out["exposed_shower_1"] == 2.0
    assert out["exposed_shower_2"] != out["exposed_shower_2"]  # NaN
    assert out["exposed_after_extinction"] != out["exposed_after_extinction"]


def test_windows_follow_the_event_history_not_the_schedule():
    # The event started late (waited for a cooldown): its exposure at steps
    # 7-8 belongs to it, whatever the schedule said.
    operational = [2] * 10
    exposure = [0, 0, 0, 0, 0, 0, 2, 4, 4, 4]
    out = study.sky_event_measures(_result(operational, exposure, _shower(1, 6, 7, 9)), showers=1)
    assert out["exposed_shower_1"] == 2.0  # 4 rover-steps / 2 rovers faced


def test_shelter_per_false_alarm_counts_only_alarms_faced():
    operational = [1, 1, 1, 1, 1, 0, 0, 0]
    shelter = [0, 1, 2, 2, 2, 2, 2, 2]
    events = [{"type": "meteor_warning", "step": 2, "event_id": 1},
              {"type": "meteor_false_alarm_end", "step": 4, "event_id": 1},
              {"type": "meteor_warning", "step": 7, "event_id": 2},
              {"type": "meteor_false_alarm_end", "step": 8, "event_id": 2}]
    out = study.sky_event_measures(_result(operational, [0] * 8, events, shelter=shelter), showers=0)
    assert out["shelter_per_false_alarm"] == 2.0  # the 2nd alarm (rover gone) is not a 0


def test_paired_tests_skip_seeds_without_a_value():
    nan = float("nan")
    frame = pd.DataFrame(
        [{"test": "exploration", "condition": "A", "seed": s, "m": v} for s, v in enumerate([1.0, 2.0, nan, 4.0])]
        + [{"test": "exploration", "condition": "B", "seed": s, "m": v} for s, v in enumerate([0.5, nan, 1.0, 2.0])]
    )
    row = study.paired_test(frame, "A", "B", "exploration", "m")
    assert row["pairs"] == 2 and row["mean_a"] == 2.5 and row["mean_b"] == 1.25


def test_meteors_is_a_study_part_on_request_only():
    assert "meteors" not in study.build_parser().parse_args([]).parts
    tasks = study.build_tasks(_args("meteors"), SimulationConfig(max_steps=500))
    assert len(tasks) == (len(study.METEOR_PROTOCOLS) * len(study.METEOR_INTENSITIES)
                          * len(study.METEOR_CONDITIONS) * 2)
    for part, condition, value, config, _, mode, rovers, test, _ in tasks:
        assert (part, rovers, test) == ("meteors", 1, "exploration")
        assert config.meteor.enabled and config.meteor.intensity == value
    protocols = {study.meteor_protocol(task[3].meteor) for task in tasks}
    assert protocols == {name for name, _, _ in study.METEOR_PROTOCOLS}
    first = study.METEOR_PROTOCOLS[0]
    assert (first[1], first[2]) == (study.CONDITIONING_SHOWERS, study.CONDITIONING_FALSE_ALARMS)
    # Events must not overlap: each fits in the gap to the next one.
    meteor = study.CONDITIONING_METEOR
    for _, showers, alarms in study.METEOR_PROTOCOLS:
        starts = sorted(showers + alarms)
        gap = meteor.warning_steps + meteor.duration_steps + meteor.cooldown_steps
        assert all(b - a >= gap for a, b in pairwise(starts))
    by_condition = {task[1]: task for task in tasks}
    fear = {name: task[3].conditioned_fear for name, task in by_condition.items()}
    modes = {name: task[5] for name, task in by_condition.items()}
    # The same fuzzy terrain rules everywhere: the hybrid rover is the fuzzy
    # one with a learnt sky response.
    assert modes == {study.NO_SKY_RESPONSE: "hybrid", study.INNATE_RESPONSE: "hybrid",
                     study.CONDITIONED_FEAR: "hybrid", study.FIXED_RULE: "fuzzy"}
    assert not fear[study.NO_SKY_RESPONSE].innate_response
    assert fear[study.INNATE_RESPONSE].innate_response and not fear[study.INNATE_RESPONSE].enabled
    assert fear[study.CONDITIONED_FEAR].enabled


def _meteor_episode(condition, value, seed, survived, lost_to_meteors, exposed, protocol="10 showers"):
    return {
        "part": "meteors", "protocol": protocol, "condition": condition, "value": value, "test": "exploration",
        "seed": seed,
        "rovers": 1, "rovers_survived": survived, "rovers_at_goal": 0, "terrain_discovered_pct": 10.0,
        "fear_imprints": 0, "fears_per_rover": 0.0, "rovers_fearing_safe_ground": 0,
        "lost_to_meteors": lost_to_meteors, "central_meteor_hits": lost_to_meteors,
        "exposed_per_shower": exposed, "damage_per_shower": 10.0 * exposed,
        "shelter_per_false_alarm": float("nan") if protocol == "10 showers" else exposed,
    }


def test_meteor_tables_tests_report_and_figure(tmp_path):
    rows = []
    for value in (1.0, 4.0):
        for seed in range(6):
            # Without a reaction the rover dies to meteorites on every second
            # map at 1 meteorite per step and on every map at 4; the others
            # survive (the fuzzy rule loses one map to the terrain).
            dies = seed % 2 == 0 or value == 4.0
            rows.append(_meteor_episode(study.NO_SKY_RESPONSE, value, seed, int(not dies), int(dies), 6.0))
            rows.append(_meteor_episode(study.INNATE_RESPONSE, value, seed, 1, 0, 2.5))
            rows.append(_meteor_episode(study.CONDITIONED_FEAR, value, seed, 1, 0, 2.0))
            rows.append(_meteor_episode(study.FIXED_RULE, value, seed, int(seed != 5), 0, 1.0))
    # The other protocol: everybody survives.
    rows += [_meteor_episode(c, 1.0, s, 1, 0, 1.0, protocol="5 showers + 5 false alarms")
             for c, _, _ in study.METEOR_CONDITIONS for s in range(6)]
    frame = pd.DataFrame(rows)
    rates = study.meteor_rows(frame).set_index(["protocol", "value", "condition"])
    ten = "10 showers"
    assert rates.loc[(ten, 1.0, study.NO_SKY_RESPONSE), "survival_rate"] == 0.5
    assert rates.loc[(ten, 4.0, study.NO_SKY_RESPONSE), "lost_to_meteors_rate"] == 1.0
    assert rates.loc[(ten, 4.0, study.FIXED_RULE), "lost_to_meteors_rate"] == 0.0
    assert rates.loc[(ten, 4.0, study.FIXED_RULE), "survival_rate"] == 5 / 6
    assert rates.loc[(ten, 1.0, study.CONDITIONED_FEAR), "exposed_per_shower_mean"] == 2.0
    assert rates.loc[("5 showers + 5 false alarms", 1.0, study.NO_SKY_RESPONSE), "survival_rate"] == 1.0
    tests = study.meteor_tests(frame)
    # Per protocol: every number of meteorites plus the mean over all of them.
    assert len(tests) == (2 + 1) * len(study.METEOR_COMPARISONS) + (1 + 1) * len(study.METEOR_COMPARISONS)
    innate = f"{study.INNATE_RESPONSE} vs {study.NO_SKY_RESPONSE}"
    first = tests[(tests.protocol == ten) & (tests.meteorites_per_step == "4") & (tests.comparison == innate)]
    assert first["difference"].iloc[0] == 1.0 and first["pairs"].iloc[0] == 6
    assert first["method"].iloc[0] == "McNemar (exact)"
    pooled = tests[(tests.protocol == ten) & (tests.meteorites_per_step == "mean of all") & (tests.comparison == innate)]
    assert pooled["method"].iloc[0] == "Wilcoxon" and pooled["difference"].iloc[0] == 0.75
    assert "p_holm" in tests

    from src.analytics import study_plots

    rates = study.meteor_rows(frame)
    figure = study_plots.plot_meteors(rates, study.CONDITIONING_METEOR, tmp_path / "plots" / "meteors.png")
    assert figure.exists()
    args = study.build_parser().parse_args(["--parts", "meteors", "-n", "6"])
    report = study.write_report(tmp_path, args, {"simulations": len(frame), "meteors": (rates, tests)}, None)
    text = report.read_text(encoding="utf-8")
    assert "## 6. Survival against the number of meteorites" in text
    assert "| 10 showers " in text and "| 4 (32) " in text and study.FIXED_RULE in text
    assert "Paired tests of survival, 5 showers + 5 false alarms" in text
    alarms = text.split("Steps in shelter per false alarm faced")[1].split("\n\n")[1]
    assert "5 showers + 5 false alarms" in alarms and "10 showers" not in alarms


def test_report_only_names_the_saved_runs(tmp_path):
    rows = [_meteor_episode(c, v, s, 1, 0, 1.0, protocol="5 showers + 5 false alarms")
            for c, _, _ in study.METEOR_CONDITIONS for v in (1.0, 8.0) for s in range(1000, 1006)]
    # No rover without a sky response is left when the signs come alone.
    for row in rows:
        if row["condition"] == study.NO_SKY_RESPONSE and row["value"] == 8.0:
            row["shelter_per_false_alarm"] = float("nan")
    pd.DataFrame(rows).to_csv(tmp_path / "episodes.csv", index=False)
    (tmp_path / "run.json").write_text('{"simulations": 48, "seconds": 948.0}', encoding="utf-8")
    assert study.main(["--parts", "meteors", "--report-only", "--output", str(tmp_path)]) == 0
    text = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "seeds 1000–1005" in text and "6 simulations per condition" in text
    assert "run time 15.8 min" in text
    alarms = text.split("Steps in shelter per false alarm faced")[1].split("\n\n")[1]
    eight = next(line for line in alarms.splitlines() if "| 8 (64) " in line)
    assert eight.split("|")[3].strip() == "–" and "nan" not in alarms


def test_episode_columns_of_a_meteor_run():
    config = study._apply(
        SimulationConfig(width=30, height=30, max_steps=60, exploration_budget=60),
        {"meteor": study.replace(study.CONDITIONING_METEOR, intensity=4.0),
         "conditioned_fear": study.ConditionedFearConfig(enabled=True)},
    )
    episode = study._task(("meteors", study.CONDITIONED_FEAR, 4.0, config, study.CONDITIONED_FEAR,
                           "hybrid", 1, "exploration", 3))
    assert episode["value"] == 4.0 and episode["meteor_showers"] >= 1
    assert episode["protocol"] == "5 showers + 5 false alarms"
    for column in ("lost_to_meteors", "central_meteor_hits", "exposed_per_shower", "damage_per_shower"):
        assert column in episode
    assert not [k for k in episode if k.startswith("cue_v_")]
