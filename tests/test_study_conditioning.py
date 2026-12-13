"""The conditioning part of ``uv run study``."""

from __future__ import annotations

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
