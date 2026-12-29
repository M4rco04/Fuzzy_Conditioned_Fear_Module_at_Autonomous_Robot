"""The all-hazards part of ``uv run study``: three terrains, six rover
types (the swarm and the hybrid rover with conditioning off among them),
both missions."""

from __future__ import annotations

import math

import pandas as pd
import pytest

import tests.conftest  # noqa: F401  (import order of the package)
from config.config import (
    CollapseConfig,
    ConditionedFearConfig,
    MeteorConfig,
    RockfallConfig,
    SimulationConfig,
    StormConfig,
)
from root import study
from root.analyze import TESTS


def _args(*parts, runs=2):
    return study.build_parser().parse_args(["--parts", *parts, "-n", str(runs)])


def test_hazards_is_a_study_part_on_request_only():
    assert "hazards" not in study.build_parser().parse_args([]).parts
    tasks = study.build_tasks(_args("hazards", runs=2), SimulationConfig(max_steps=500))
    assert len(tasks) == len(study.HAZARD_MAPS) * len(study.HAZARD_CONDITIONS) * len(TESTS) * 2
    assert {task[2] for task in tasks} == {terrain for terrain, _ in study.HAZARD_MAPS}
    assert {task[5] for task in tasks} == {"online", "emotional", "swarm_emotional", "fuzzy", "hybrid"}
    assert {task[7] for task in tasks} == set(TESTS)
    # One rover each, the swarm three.
    assert {task[6] for task in tasks if task[1] == study.SWARM} == {3}
    assert all(task[6] == 1 for task in tasks if task[1] != study.SWARM)


def test_every_task_has_all_four_hazards_at_random_around_the_rover():
    tasks = study.build_tasks(_args("hazards", runs=1), SimulationConfig(max_steps=500))
    defaults = {"meteor": MeteorConfig(), "storm": StormConfig(), "rockfall": RockfallConfig(),
                "collapse": CollapseConfig()}
    for task in tasks:
        config = task[3]
        for name, default in defaults.items():
            hazard = getattr(config, name)
            assert hazard.enabled and hazard.trigger == "random"
            assert hazard.rate_per_step == pytest.approx(study.HAZARD_RATE_FACTOR * default.rate_per_step)
        # Every shower and storm comes to the rover (rocks fall on it at the
        # bottom of a gorge and an edge gives way under it anyway), so every
        # event is a trial.
        assert {config.meteor.zone_center, config.storm.zone_center} == {"rover"}
        # The sky warns longer than by default (time to reach the rocks once
        # the sign is learnt); the ground keeps its warnings.
        assert config.meteor.warning_steps == config.storm.warning_steps == study.HAZARD_SKY_WARNING_STEPS
        assert study.HAZARD_SKY_WARNING_STEPS > MeteorConfig().warning_steps
        assert config.rockfall.warning_steps == RockfallConfig().warning_steps
        assert config.collapse.warning_steps == CollapseConfig().warning_steps
        # The pairing window follows the warning, so the danger still pairs
        # with the longer sign.
        assert config.conditioned_fear.pairing_window_steps is None
        assert config.conditioned_fear.enabled
        # One pairing is enough for the signal alone to trigger the response.
        assert config.conditioned_fear.learning_rate >= config.conditioned_fear.response_threshold


def test_one_pairing_is_enough_by_default():
    fear = ConditionedFearConfig()
    assert fear.learning_rate * fear.asymptote >= fear.response_threshold


def test_checkpoints_carry_the_last_value_and_forget_a_destroyed_rover():
    nan = float("nan")
    result = {
        # (step, rovers operational [%], mean stress, terrain discovered [%])
        "curve": [(1, 100.0, 5.0, 3.0), (2, 0.0, nan, 4.0)],
        "signal_curves": {"sky_sign": [0.75, nan], "storm_sky": [0.0, nan], "tremor": [0.0, nan],
                          "tilt": [0.0, nan]},
        "condition_curves": {"hull": [65.0, nan], "wheels": [90.0, nan]},
    }
    out = study.hazard_checkpoints(result, 50)
    assert out["op_0025"] == out["op_0050"] == 0.0
    assert out["cov_0050"] == 4.0
    assert math.isnan(out["stress_0025"]) and math.isnan(out["v_sky_sign_0050"])
    assert out["stress_mean"] == 5.0
    # A destroyed rover has no condition left to show, at a checkpoint or at the end.
    assert math.isnan(out["hull_0025"]) and math.isnan(out["wheels_0050"])
    assert math.isnan(out["hull_end"]) and math.isnan(out["wheels_end"])
    alive = study.hazard_checkpoints({"curve": [(1, 100.0, 5.0, 3.0)], "signal_curves": {"sky_sign": [0.75]},
                                      "condition_curves": {"hull": [65.0], "wheels": [90.0]}}, 25)
    assert alive["op_0025"] == 100.0 and alive["v_sky_sign_0025"] == 0.75
    assert math.isnan(alive["v_tilt_0025"])  # no curve recorded for it
    # A rover that reached its goal keeps its condition to the end of the course.
    assert alive["hull_0025"] == alive["hull_end"] == 65.0
    assert alive["wheels_0025"] == alive["wheels_end"] == 90.0


def test_rocks_fall_only_at_the_bottom_of_a_gorge_and_more_often_there():
    """Rocks fall over a rover at the bottom of a gorge (four times the old
    rate per step of 0.005 anywhere), never elsewhere."""

    rockfall = RockfallConfig()
    assert rockfall.rate_per_step == pytest.approx(4 * 0.005)
    assert rockfall.gorge_width >= 2 and rockfall.wall_min_cells > 1


def test_trials_give_the_association_after_each_event():
    result = {"signal_trials": [
        {"sky_sign": [0.75, 0.9375], "storm_sky": [0.75], "tremor": [], "tilt": []},
        {"sky_sign": [0.75], "storm_sky": [], "tremor": [0.0], "tilt": []},
    ]}
    out = study.hazard_trials(result)
    assert out["trial_sky_sign_1"] == 0.75 and out["trial_sky_sign_2"] == 0.9375
    assert out["trial_storm_sky_1"] == 0.75 and out["trial_tremor_1"] == 0.0
    assert math.isnan(out["trial_tilt_1"]) and math.isnan(out[f"trial_sky_sign_{study.HAZARD_TRIALS}"])
    frame = pd.DataFrame([{"condition": study.EMOTIONAL, **out}, {"condition": study.EMOTIONAL,
                          **study.hazard_trials({"signal_trials": [{"sky_sign": [0.25]}]})}])
    curve = study.hazard_trial_curve(frame, ["condition"]).set_index(["signal", "event"])
    assert curve.loc[("sky_sign", 0), "mean"] == 0.0
    assert curve.loc[("sky_sign", 1), "mean"] == pytest.approx(0.5)
    assert curve.loc[("sky_sign", 1), "n"] == 2 and curve.loc[("sky_sign", 1), "learnt"] == 0.5
    assert curve.loc[("sky_sign", 2), "n"] == 1
    assert curve.loc[("tilt", 1), "n"] == 0


def test_the_terrains_are_mars_atacama_and_the_gorge_map():
    tasks = study.build_tasks(_args("hazards", runs=1), SimulationConfig(max_steps=500))
    maps = {task[2]: task[3] for task in tasks}
    assert maps["Mars (Jezero crater)"].map_source == "mars"
    assert maps["Atacama Desert"].map_source == "atacama"
    gorge = maps["Procedural gorge"]
    assert gorge.map_source == "procedural" and gorge.procedural_gorges_enabled
    # The same hazards on every terrain.
    assert len({(c.meteor, c.storm, c.rockfall, c.collapse) for c in maps.values()}) == 1


def _episode(terrain, condition, test, seed, survived, lost_cause=None):
    learner = condition in (study.EMOTIONAL, study.SWARM, study.HYBRID)
    row = {
        "part": "hazards", "terrain": terrain, "condition": condition, "test": test, "seed": seed,
        "rovers": 1, "rovers_survived": survived, "rovers_at_goal": survived if test == "goal_navigation" else 0,
        "terrain_discovered_pct": 20.0 + seed, "fear_imprints": 0,
        "fears_per_rover": 2.0 if condition == study.EMOTIONAL else 0.0,
        "rovers_fearing_safe_ground": 0, "meteor_hits": 1, "storm_hits": 0, "rockfall_hits": 2,
        "collapse_falls": 0, "meteor_showers": 2, "storm_events": 1, "rockfall_events": 3, "collapse_events": 0,
        "meteor_damage": 10.0, "storm_damage": 0.0, "rockfall_damage": 16.0, "collapse_damage": 0.0,
        "signals_learnt": 2 if learner else 0, "sky_sign_learnt": int(learner), "storm_sky_learnt": 0,
        "tremor_learnt": int(learner), "tilt_learnt": 0,
        "meteor_signal_reactions": 1 if learner else 0, "storm_signal_reactions": 0,
        "rockfall_signal_reactions": 2 if learner else 0, "collapse_signal_reactions": 0,
        "stress_mean": 10.0,
        # Condition at the end: only a rover still operational has one.
        "hull_end": 80.0 - seed if survived else float("nan"),
        "wheels_end": 95.0 if survived else float("nan"),
    }
    for cause in study.HAZARD_LOSSES:
        row[f"lost_to_{cause}"] = int(cause == lost_cause)
    for signal in study.HAZARD_SIGNALS.values():
        for k in range(1, study.HAZARD_TRIALS + 1):
            row[f"trial_{signal}_{k}"] = (0.75 if learner else 0.0) if k <= 2 else float("nan")
    for step in (25, 50):
        row[f"op_{step:04d}"] = 100.0 if step == 25 or survived else 0.0
        row[f"cov_{step:04d}"] = 10.0 + step / 5
        alive = survived or step == 25
        row[f"v_sky_sign_{step:04d}"] = (0.75 if learner else 0.0) if alive else float("nan")
        for name, value in (("stress", 10.0), ("hull", 90.0), ("wheels", 97.0)):
            row[f"{name}_{step:04d}"] = value if alive else float("nan")
    return row


def _frame():
    """Six seeds per terrain, rover type and mission; the standard rover loses
    four of them to lightning."""

    rows = []
    for terrain, _ in study.HAZARD_MAPS:
        for condition, *_ in study.HAZARD_CONDITIONS:
            for test in TESTS:
                for seed in range(6):
                    lost = condition == study.STANDARD and seed < 4
                    rows.append(_episode(terrain, condition, test, seed, 0 if lost else 1,
                                         "lightning" if lost else None))
    return pd.DataFrame(rows)


def test_tables_split_the_losses_by_cause_and_test_per_terrain():
    frame = _frame()
    rates = study.hazard_rows(frame).set_index(["terrain", "test", "condition"])
    standard = rates.loc[("Atacama Desert", "exploration", study.STANDARD)]
    assert standard["survival_rate"] == 2 / 6
    assert standard["lost_to_lightning_rate"] == 4 / 6
    assert standard["lost_to_meteors_rate"] == 0.0
    assert standard["rockfall_hits_per_rover"] == 2.0
    assert standard["signals_learnt_per_rover"] == 0.0 and standard["signal_reactions_per_rover"] == 0.0
    hybrid = rates.loc[("Atacama Desert", "exploration", study.HYBRID)]
    assert hybrid["signals_learnt_per_rover"] == 2.0
    assert hybrid["sky_sign_learnt_per_rover"] == 1.0 and hybrid["tilt_learnt_per_rover"] == 0.0
    assert hybrid["signal_reactions_per_rover"] == 3.0
    assert hybrid["rockfall_damage_per_rover"] == 16.0
    emotional = rates.loc[("Atacama Desert", "exploration", study.EMOTIONAL)]
    assert emotional["fears_per_rover_mean"] == 2.0
    pooled = study.hazard_rows(frame, ["terrain", "condition"]).set_index(["terrain", "condition"])
    assert pooled.loc[("Atacama Desert", study.STANDARD), "survival_rate"] == 2 / 6
    curves = study.hazard_curves(frame, ["terrain", "test", "condition"])
    survival = curves[(curves["series"] == "op") & (curves["condition"] == study.STANDARD)
                      & (curves["terrain"] == "Atacama Desert") & (curves["test"] == "exploration")]
    assert list(survival.sort_values("step")["mean"]) == pytest.approx([100.0, 100 * 2 / 6])
    learning = study.hazard_curves(frame, ["condition"])
    sky = learning[(learning["series"] == "v_sky_sign") & (learning["condition"] == study.HYBRID)]
    assert list(sky.sort_values("step")["mean"]) == [0.75, 0.75]
    standard_sky = learning[(learning["series"] == "v_sky_sign") & (learning["condition"] == study.STANDARD)]
    # Destroyed rovers drop out of the association curve.
    assert list(standard_sky.sort_values("step")["n"]) == [6 * 2 * 3, 2 * 2 * 3]
    tests = study.hazard_tests(frame)
    # Terrains x comparisons x 2 missions x 2 measures.
    assert len(tests) == len(study.HAZARD_MAPS) * len(study.HAZARD_COMPARISONS) * len(TESTS) * 2
    survival = tests[(tests["measure"] == "rovers_survived") & (tests["comparison"] == "Fuzzy vs Standard")]
    assert (survival["difference"] > 0).all()
    assert "p_holm" in tests
    trials = study.hazard_trial_curve(frame, ["condition"])
    text = "\n".join(study._hazard_report(study.hazard_rows(frame), tests, None, trials))
    assert "## 7. All hazards on three terrains" in text
    assert "After event 1" in text and "0.75 (100%" in text


def test_measures_per_event_divide_by_the_events_the_rover_faced():
    rates = study.hazard_rows(_frame()).set_index(["terrain", "test", "condition"])
    hybrid = rates.loc[("Mars (Jezero crater)", "goal_navigation", study.HYBRID)]
    # Six episodes, each with 2 showers (10 damage), 1 storm (none) and
    # 3 rockfalls (16 damage); 1 reaction to the sky sign, 2 to a tremor.
    assert hybrid["meteor_events_total"] == 12
    assert hybrid["meteor_damage_per_event"] == pytest.approx(5.0)
    assert hybrid["storm_damage_per_event"] == 0.0
    assert hybrid["rockfall_damage_per_event"] == pytest.approx(16 / 3)
    assert hybrid["meteor_reactions_per_event"] == pytest.approx(0.5)
    assert hybrid["rockfall_reactions_per_event"] == pytest.approx(2 / 3)
    # No edge collapsed: nothing to divide by.
    assert math.isnan(hybrid["collapse_falls_per_event"])
    assert math.isnan(hybrid["collapse_reactions_per_event"])
    fuzzy = rates.loc[("Mars (Jezero crater)", "goal_navigation", study.FUZZY)]
    assert fuzzy["meteor_reactions_per_event"] == 0.0


def test_pooled_tests_pair_the_same_seed_on_the_same_terrain():
    frame = _frame()
    pooled = study.hazard_pooled_tests(frame)
    assert len(pooled) == len(study.HAZARD_COMPARISONS) * len(TESTS) * 2
    assert set(pooled["terrain"]) == {"All three"}
    # Six seeds on each of the three terrains, not six pairs in all.
    assert set(pooled["pairs"]) == {6 * len(study.HAZARD_MAPS)}
    assert frame["seed"].dtype.kind == "i"  # the frame itself untouched
    survival = pooled[(pooled["measure"] == "rovers_survived") & (pooled["comparison"] == "Fuzzy vs Standard")]
    assert list(survival["difference"]) == pytest.approx([4 / 6, 4 / 6])
    assert "p_holm" in pooled
    text = "\n".join(study._hazard_report(study.hazard_rows(frame), study.hazard_tests(frame), pooled))
    assert "over all three terrains at once" in text
    assert "Falls per collapse" in text


def test_the_condition_at_the_end_counts_only_the_survivors():
    rates = study.hazard_rows(_frame()).set_index(["terrain", "test", "condition"])
    standard = rates.loc[("Atacama Desert", "exploration", study.STANDARD)]
    # Seeds 4 and 5 survive (hull 76 and 75); the four lost rovers do not count.
    assert standard["hull_end_n"] == 2
    assert standard["hull_end_mean"] == pytest.approx(75.5)
    assert standard["wheels_end_mean"] == pytest.approx(95.0)
    hybrid = rates.loc[("Atacama Desert", "exploration", study.HYBRID)]
    assert hybrid["hull_end_n"] == 6 and hybrid["hull_end_mean"] == pytest.approx(77.5)
    curves = study.hazard_curves(_frame(), ["terrain", "test", "condition"])
    hull = curves[(curves["series"] == "hull") & (curves["condition"] == study.STANDARD)
                  & (curves["terrain"] == "Atacama Desert") & (curves["test"] == "exploration")]
    # Over the rovers still operational: all six at step 25, two at step 50.
    assert list(hull.sort_values("step")["n"]) == [6, 2]


def test_every_hazard_figure_is_drawn(tmp_path):
    from src.analytics import study_plots

    frame = _frame()
    rates = study.hazard_rows(frame)
    curves = study.hazard_curves(frame, ["terrain", "test", "condition"])
    plots = tmp_path / "plots"
    paths = [
        study_plots.plot_hazard_survival(rates, curves, plots / "hazard_survival.png"),
        study_plots.plot_hazard_route(rates, plots / "hazard_route.png"),
        study_plots.plot_hazard_coverage(frame, curves, plots / "hazard_coverage.png"),
        study_plots.plot_hazard_condition(rates, curves, "hull", plots / "hazard_hull.png"),
        study_plots.plot_hazard_condition(rates, curves, "wheels", plots / "hazard_wheels.png"),
        study_plots.plot_hazard_stress(rates, curves, plots / "hazard_stress.png"),
        study_plots.plot_hazard_fears(rates, plots / "hazard_fears.png"),
        study_plots.plot_hazard_damage(study.hazard_rows(frame, ["terrain", "condition"]),
                                       plots / "hazard_damage.png"),
        study_plots.plot_hazard_learning(study.hazard_curves(frame, ["condition"]),
                                         study.hazard_trial_curve(frame, ["condition"]), 0.5,
                                         plots / "hazard_learning.png"),
    ]
    for path in paths:
        assert path.exists() and path.stat().st_size > 0


def test_the_swarm_compares_with_one_rover_per_rover():
    """Three rovers against one: the share of rovers that survived (Wilcoxon);
    two single rovers keep their 0/1 outcome (exact McNemar)."""

    rows = []
    for seed in range(6):
        for condition, survived in ((study.EMOTIONAL, int(seed < 3)), (study.HYBRID, 1)):
            rows.append(_episode("Mars (Jezero crater)", condition, "exploration", seed, survived))
        swarm = _episode("Mars (Jezero crater)", study.SWARM, "exploration", seed, 2)
        swarm["rovers"] = 3
        rows.append(swarm)
    frame = pd.DataFrame(rows)
    tests = study.hazard_tests(frame)
    survival = tests[(tests["measure"] == "rovers_survived")
                     & (tests["test"] == TESTS["exploration"])].set_index("comparison")
    swarm = survival.loc["Swarm vs Emotional"]
    assert swarm["mean_a"] == pytest.approx(0.5) and swarm["mean_b"] == pytest.approx(2 / 3)
    assert swarm["method"] == "Wilcoxon"
    single = survival.loc["Hybrid vs Emotional"]
    assert single["mean_b"] == 1.0 and single["method"] == "McNemar (exact)"
    assert frame["rovers_survived"].max() == 2  # the frame itself untouched
    rates = study.hazard_rows(frame).set_index(["terrain", "test", "condition"])
    assert rates.loc[("Mars (Jezero crater)", "exploration", study.SWARM), "survival_rate"] == pytest.approx(2 / 3)
