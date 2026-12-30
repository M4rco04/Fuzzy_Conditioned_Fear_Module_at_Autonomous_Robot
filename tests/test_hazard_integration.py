"""The storms, rockfalls and edge collapses in the whole program: switched on
but never started they change nothing, and the command line, the API, the
snapshot and the metrics carry them."""

from __future__ import annotations

import argparse
import json
import threading

import pytest

from config.cli import add_event_arguments, event_config_overrides
from config.config import (
    CollapseConfig,
    ConditionedFearConfig,
    RockfallConfig,
    SimulationConfig,
    StormConfig,
)
from src.analytics.metrics import collect_episode_metrics, collect_rover_metrics
from src.model.model import MarsSimulation
from src.simulation.session import snapshot_to_dict
from tests.test_wall_hazards import RIM, charging_rover, world


def _routes(config: SimulationConfig):
    model = MarsSimulation(config=config)
    while model.running:
        model.step()
    return [
        (list(r.path), r.battery, r.hull_condition, r.wheel_condition, r.mission_status)
        for r in model.rovers()
    ]


@pytest.mark.parametrize(
    "mode, rovers, gorges",
    [
        ("emotional", 1, True),
        ("fuzzy", 1, True),
        ("hybrid", 1, False),
        ("swarm_emotional", 2, True),
        ("online", 1, False),
    ],
)
def test_hazards_switched_on_but_never_started_change_nothing(mode, rovers, gorges):
    base = {
        "width": 30,
        "height": 30,
        "max_steps": 120,
        "exploration_budget": 120,
        "seed": 2,
        "num_rovers": rovers,
        "navigation_mode": mode,
        "mission_mode": "exploration",
    }
    if gorges:
        base.update(map_source="procedural", procedural_gorges_enabled=True)
    plain = _routes(SimulationConfig(**base))
    silent = _routes(
        SimulationConfig(
            **base,
            storm=StormConfig(enabled=True, trigger="manual"),
            rockfall=RockfallConfig(enabled=True, trigger="manual"),
            # Random, but never: draws only from its own stream.
            collapse=CollapseConfig(enabled=True, trigger="random", rate_per_step=0.0),
            conditioned_fear=ConditionedFearConfig(enabled=True),
        )
    )
    assert plain == silent


def _parse(*argv: str) -> dict:
    parser = argparse.ArgumentParser()
    add_event_arguments(parser)
    return event_config_overrides(parser.parse_args(list(argv)))


def test_the_command_line_switches_each_hazard_on():
    overrides = _parse(
        "--storms",
        "--storm-trigger",
        "scheduled",
        "--storm-schedule",
        "40,80",
        "--storm-intensity",
        "2",
        "--rockfalls",
        "--rockfall-rate",
        "0.01",
        "--rockfall-false-alarm-schedule",
        "120",
        "--collapses",
        "--collapse-zone",
        "rover",
        "--steep-fall-probability",
        "0.3",
    )
    storm, rockfall, collapse = (overrides[n] for n in ("storm", "rockfall", "collapse"))
    assert storm.enabled and storm.trigger == "scheduled" and storm.schedule == (40, 80)
    assert storm.intensity == 2.0
    assert rockfall.enabled and rockfall.rate_per_step == 0.01
    assert rockfall.false_alarm_schedule == (120,)
    assert collapse.enabled and collapse.zone_center == "rover"
    assert overrides["steep_slope_fall_probability"] == 0.3
    # A hazard switched on by a flag brings conditioned fear with it.
    assert overrides["conditioned_fear"].enabled
    assert not overrides["meteor"].enabled
    quiet = _parse()
    assert not any(quiet[n].enabled for n in ("storm", "rockfall", "collapse"))
    assert not quiet["conditioned_fear"].enabled
    assert "steep_slope_fall_probability" not in quiet


def test_the_viewer_starts_with_every_hazard_on_its_button(monkeypatch):
    import server.server as module

    seen: dict = {}

    class Recorder:
        def __init__(self, **kwargs):
            seen.clear()
            seen.update(kwargs)

        def serve_forever(self):
            pass

    monkeypatch.setattr(module, "WebServer", Recorder)
    module.main(["--rovers", "1"])
    for name in ("storm", "rockfall", "collapse"):
        assert seen[name].enabled and seen[name].trigger == "manual"
    module.main(["--no-storms", "--rockfall-trigger", "random"])
    assert not seen["storm"].enabled
    assert seen["rockfall"].enabled and seen["rockfall"].trigger == "random"


def test_the_hazard_api_starts_a_storm_and_refuses_a_second_sky_sign():
    from urllib.error import HTTPError

    from config.config import MeteorConfig
    from server.server import WebServer
    from tests.test_server_simulation_api import _request_json

    server = WebServer(
        port=0,
        width=10,
        height=10,
        num_rovers=1,
        seed=17,
        navigation_mode="emotional",
        meteor=MeteorConfig(enabled=True, trigger="manual"),
        storm=StormConfig(enabled=True, trigger="manual", warning_steps=2),
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.port}"
    try:
        status, warned = _request_json(
            base + "/api/simulation/hazard",
            method="POST",
            payload=json.dumps({"kind": "storm", "rover_id": 0}).encode(),
        )
        assert status == 200
        storm = warned["environment"]["hazards"]["storm"]
        assert storm["phase"] == "warning" and storm["sky_color"] is not None
        assert warned["environment"]["sky_enabled"] is True
        # One sign in the sky at a time: a shower must wait for the storm.
        with pytest.raises(HTTPError) as refused:
            _request_json(base + "/api/simulation/meteor", method="POST", payload=b"{}")
        assert refused.value.code == 409
        with pytest.raises(HTTPError) as unknown:
            _request_json(
                base + "/api/simulation/hazard",
                method="POST",
                payload=json.dumps({"kind": "flood"}).encode(),
            )
        assert unknown.value.code == 400
    finally:
        server.shutdown()
        thread.join(timeout=5)


def test_the_snapshot_and_the_metrics_carry_a_fall_with_the_edge():
    from server.simulation_runtime import SimulationRuntime

    model = world(collapse={}, overturn_recovery_probability=0.0)
    rover = charging_rover(model, RIM)
    runtime = SimulationRuntime(model.config)
    runtime.session.model = model
    snapshot = runtime.trigger_hazard("collapse", rover_id=rover.unique_id)
    state = snapshot["environment"]["hazards"]["collapse"]
    assert state["phase"] == "warning" and state["available"] is True
    assert snapshot["rovers"][0]["feels_tilt"] is True
    assert snapshot["rovers"][0]["hazard_response"] == "conditioned"
    for _ in range(2):
        snapshot = runtime.step()
    view = snapshot["rovers"][0]
    assert view["collapse_falls"] == 1 and view["tilt_association"] >= 0.5
    environment = snapshot["environment"]
    assert environment["terrain_version"] >= 1
    assert {change["cause"] for change in environment["terrain_changes"]} == {"collapse"}
    assert environment["hazards"]["collapse"]["collapsed"]
    payload = runtime.terrain_payload()
    cell = next(c for c in payload["cells"] if (c["x"], c["y"]) == RIM)
    assert cell["type"] == "SteepSlope"
    json.dumps(snapshot)  # the whole snapshot stays JSON

    rover_metrics = collect_rover_metrics(rover)
    assert rover_metrics["collapse_falls"] == 1
    assert rover_metrics["tilt_imprints_one_act"] == 1
    episode = collect_episode_metrics(model)
    assert episode["collapse_events"] == 1 and episode["lost_to_collapse"] == 1
    assert episode["terrain_changes"] >= 1
    assert snapshot_to_dict(runtime.session.snapshot())["environment"]["hazards_enabled"]
