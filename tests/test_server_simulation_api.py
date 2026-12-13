"""HTTP server regression tests for terrain and live simulation."""

from __future__ import annotations

import json
import threading
import urllib.request
from pathlib import Path

from server.server import STATIC_FILES, WebServer


def _request_json(url: str, method: str = "GET", payload: bytes | None = None):
    request = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method=method,
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        return response.status, json.loads(response.read().decode("utf-8"))


def test_server_terrain_and_simulation_api():
    server = WebServer(
        port=0, width=8, height=8, num_rovers=2, seed=17
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.port}"
    try:
        status, terrain = _request_json(base + "/api/terrain")
        assert status == 200
        assert terrain["width"] == 8
        assert len(terrain["cells"]) == 64
        assert {
            "x",
            "y",
            "type",
            "color",
            "elevation",
            "slope",
        } <= set(terrain["cells"][0])

        status, snapshot = _request_json(base + "/api/simulation/state")
        assert status == 200
        assert snapshot["step"] == 0
        assert len(snapshot["rovers"]) == 2
        assert "metrics" in snapshot

        status, stepped = _request_json(
            base + "/api/simulation/step", method="POST", payload=b"{}"
        )
        assert status == 200
        assert stepped["step"] == 1

        status, reset = _request_json(
            base + "/api/simulation/reset", method="POST", payload=b"{}"
        )
        assert status == 200
        assert reset["step"] == 0
    finally:
        server.shutdown()
        thread.join(timeout=5)


def test_all_registered_static_files_exist():
    root = Path(__file__).resolve().parents[1] / "server"
    for path, (relative, _) in STATIC_FILES.items():
        assert (root / relative).is_file(), path


def test_meteor_api_triggers_sky_warning():
    from urllib.error import HTTPError

    from config.config import MeteorConfig

    server = WebServer(
        port=0,
        width=10,
        height=10,
        num_rovers=1,
        seed=17,
        navigation_mode="online",
        meteor=MeteorConfig(enabled=True, trigger="manual", warning_steps=2),
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.port}"
    try:
        status, snapshot = _request_json(base + "/api/simulation/state")
        assert status == 200
        assert snapshot["environment"]["enabled"] is True
        assert snapshot["environment"]["phase"] == "idle"
        assert "meteor_hits" in snapshot["rovers"][0]

        status, warned = _request_json(
            base + "/api/simulation/meteor", method="POST", payload=b"{}"
        )
        assert status == 200
        assert warned["environment"]["phase"] == "warning"
        assert warned["environment"]["cs_active"] is True

        _request_json(base + "/api/simulation/reset", method="POST", payload=b"{}")
        status, alarm = _request_json(
            base + "/api/simulation/false-alarm", method="POST", payload=b"{}"
        )
        assert status == 200
        assert alarm["environment"]["phase"] == "warning"
        for _ in range(2):
            _, alarm = _request_json(
                base + "/api/simulation/step", method="POST", payload=b"{}"
            )
        assert alarm["environment"]["false_alarms"] == 1
        assert alarm["environment"]["showers"] == 0
    finally:
        server.shutdown()
        thread.join(timeout=5)

    plain = WebServer(port=0, width=8, height=8, num_rovers=1, seed=17)
    thread = threading.Thread(target=plain.serve_forever, daemon=True)
    thread.start()
    try:
        try:
            _request_json(
                f"http://127.0.0.1:{plain.port}/api/simulation/meteor",
                method="POST",
                payload=b"{}",
            )
        except HTTPError as error:
            assert error.code == 400
        else:  # pragma: no cover - must not happen
            raise AssertionError("meteor trigger must fail when showers are off")
    finally:
        plain.shutdown()
        thread.join(timeout=5)


def test_api_snapshot_carries_the_conditioned_fear_of_the_sky():
    from config.config import ConditionedFearConfig, MeteorConfig

    server = WebServer(
        port=0,
        width=12,
        height=12,
        num_rovers=1,
        seed=17,
        navigation_mode="emotional",
        meteor=MeteorConfig(
            enabled=True,
            trigger="manual",
            warning_steps=2,
            duration_steps=3,
            intensity=0.0,
            zone_center="rover",
        ),
        conditioned_fear=ConditionedFearConfig(enabled=True),
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.port}"
    try:
        _, snapshot = _request_json(base + "/api/simulation/state")
        rover = snapshot["rovers"][0]
        for key in ("cue_association", "cue_fear", "sheltering", "paired_trials", "unpaired_trials"):
            assert key in rover
        assert rover["cue_association"] == 0.0

        _request_json(base + "/api/simulation/meteor", method="POST", payload=b"{}")
        for _ in range(7):  # warning 2, shower 3, then the trial closes
            _, snapshot = _request_json(
                base + "/api/simulation/step", method="POST", payload=b"{}"
            )
        rover = snapshot["rovers"][0]
        assert rover["paired_trials"] == 1
        assert rover["cue_association"] > 0.0
    finally:
        server.shutdown()
        thread.join(timeout=2)


def test_a_second_trigger_during_a_sky_event_is_refused():
    from urllib.error import HTTPError

    from config.config import MeteorConfig

    server = WebServer(
        port=0,
        width=10,
        height=10,
        num_rovers=1,
        seed=17,
        navigation_mode="online",
        meteor=MeteorConfig(enabled=True, trigger="manual", warning_steps=3),
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.port}"
    try:
        status, first = _request_json(base + "/api/simulation/meteor", method="POST", payload=b"{}")
        assert status == 200 and first["environment"]["phase"] == "warning"
        for path in ("/api/simulation/meteor", "/api/simulation/false-alarm"):
            try:
                _request_json(base + path, method="POST", payload=b"{}")
            except HTTPError as error:
                assert error.code == 409
            else:
                raise AssertionError("a second trigger must be refused")
        _, state = _request_json(base + "/api/simulation/state")
        assert state["step"] == first["step"]  # the refused click did not step
        assert state["environment"]["event_id"] == 1
    finally:
        server.shutdown()
        thread.join(timeout=5)


def test_a_trigger_on_a_finished_run_is_refused():
    import pytest

    from config.config import MeteorConfig, SimulationConfig
    from server.simulation_runtime import EventBusyError, SimulationRuntime

    runtime = SimulationRuntime(SimulationConfig(
        width=10, height=10, num_rovers=1, seed=17, navigation_mode="online", max_steps=3,
        meteor=MeteorConfig(enabled=True, trigger="manual")))
    while runtime.snapshot()["running"]:
        runtime.step()
    with pytest.raises(EventBusyError, match="finished"):
        runtime.trigger_meteor()
    assert runtime.snapshot()["environment"]["phase"] == "idle"
    runtime.reset()
    assert runtime.trigger_meteor()["environment"]["phase"] == "warning"


def test_the_snapshot_counts_imprints_and_radio_associations():
    from config.config import ConditionedFearConfig, MeteorConfig, SimulationConfig
    from server.simulation_runtime import SimulationRuntime

    runtime = SimulationRuntime(SimulationConfig(
        width=12, height=12, num_rovers=2, seed=5, navigation_mode="swarm_emotional",
        meteor=MeteorConfig(enabled=True, trigger="manual"),
        conditioned_fear=ConditionedFearConfig(enabled=True)))
    rover = runtime.session.model.rovers()[0]
    rover.cue_trials.extend([{"type": "radio"}, {"type": "one_act"}])
    rover.cue_imprints_one_act = 1
    data = next(r for r in runtime.snapshot()["rovers"] if r["rover_id"] == rover.unique_id)
    assert data["cue_imprints"] == 1 and data["cue_radio"] == 1


def test_the_terrain_payload_lists_the_shelters():
    from config.config import MeteorConfig, SimulationConfig
    from server.simulation_runtime import SimulationRuntime
    from src.navigation.shelter import is_shelter

    runtime = SimulationRuntime(SimulationConfig(
        width=20, height=20, num_rovers=1, seed=7, navigation_mode="emotional",
        meteor=MeteorConfig(enabled=True, trigger="manual")))
    model = runtime.session.model
    expected = sorted([x, y] for x in range(20) for y in range(20) if is_shelter(model, (x, y)))
    assert expected and sorted(runtime.terrain_payload()["shelters"]) == expected


def test_the_snapshot_shows_where_the_rover_shelters():
    from config.config import ConditionedFearConfig, MeteorConfig, SimulationConfig
    from server.simulation_runtime import SimulationRuntime
    from src.navigation.shelter import is_shelter

    runtime = SimulationRuntime(SimulationConfig(
        width=30, height=30, num_rovers=1, seed=7, navigation_mode="emotional",
        meteor=MeteorConfig(enabled=True, trigger="manual", zone_center="rover", intensity=0.0,
                            duration_steps=8),
        conditioned_fear=ConditionedFearConfig(enabled=True)))
    model = runtime.session.model
    snapshot = runtime.trigger_meteor()
    states = []
    for _ in range(12):
        rover = snapshot["rovers"][0]
        states.append(rover["shelter_state"])
        if rover["shelter_state"] == "seeking":
            assert is_shelter(model, tuple(rover["shelter_target"]))
        if rover["shelter_state"] == "in_shelter":
            assert rover["shelter_target"] == rover["position"]
            assert is_shelter(model, tuple(rover["position"]))
        if rover["shelter_state"] is None:
            assert rover["shelter_target"] is None
        snapshot = runtime.step()
    # The innate response starts when the meteors fall and ends with them.
    assert {"seeking", "in_shelter", "no_shelter"} & set(states)
    for _ in range(40):
        snapshot = runtime.step()
    assert snapshot["rovers"][0]["shelter_state"] is None


def test_every_imported_viewer_module_is_served():
    """A module missing from STATIC_FILES is a 404 that breaks the whole 3D view."""

    import re
    from pathlib import Path

    from server.server import STATIC_FILES

    root = Path(__file__).resolve().parents[1] / "server"
    served = {path for path, _ in STATIC_FILES.values()}
    missing = []
    for module in (root / "js").rglob("*.js"):
        text = module.read_text(encoding="utf-8")
        for spec in re.findall(r"""(?:from|import)\s*\(?\s*["'](\.{1,2}/[^"']+)["']""", text):
            target = (module.parent / spec).resolve().relative_to(root).as_posix()
            if target not in served:
                missing.append(f"{module.relative_to(root)} -> {target}")
    assert not missing, missing
