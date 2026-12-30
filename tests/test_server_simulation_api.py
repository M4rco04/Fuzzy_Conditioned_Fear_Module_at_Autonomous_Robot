"""HTTP server regression tests for terrain and live simulation."""

from __future__ import annotations

import http.client
import json
import re
import threading
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

import pytest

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


def _request_static(url: str):
    with urllib.request.urlopen(url, timeout=10) as response:
        return response.status, response.headers.get("Content-Type"), response.read()


@pytest.fixture
def running_server():
    server = WebServer(
        port=0, width=8, height=8, num_rovers=0, seed=17
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.port}"
    finally:
        server.shutdown()
        thread.join(timeout=5)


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


def test_a_shower_falls_around_the_rover_the_viewer_follows():
    from urllib.error import HTTPError

    from config.config import ConditionedFearConfig, MeteorConfig

    server = WebServer(
        port=0, width=20, height=20, num_rovers=2, seed=17, navigation_mode="emotional",
        meteor=MeteorConfig(enabled=True, trigger="manual", zone_center="random"),
        conditioned_fear=ConditionedFearConfig(enabled=True),
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.port}"
    try:
        _, before = _request_json(base + "/api/simulation/state")
        rover = before["rovers"][1]
        assert rover["sky_response"] == "conditioned"
        assert rover["sees_shower"] is False
        assert before["environment"]["response_threshold"] == 0.5
        assert before["environment"]["slowdown_threshold"] == 0.25
        assert before["environment"]["impact_radius"] == 3
        _, warned = _request_json(
            base + "/api/simulation/meteor", method="POST",
            payload=json.dumps({"rover_id": rover["rover_id"]}).encode(),
        )
        assert warned["environment"]["phase"] == "warning"
        # The zone lies around the rover where it stood when the sign began.
        assert warned["environment"]["center"] == list(rover["position"])

        _request_json(base + "/api/simulation/reset", method="POST", payload=b"{}")
        with pytest.raises(HTTPError) as refused:
            _request_json(
                base + "/api/simulation/false-alarm", method="POST",
                payload=json.dumps({"rover_id": 99}).encode(),
            )
        assert refused.value.code == 400
        assert "no rover 99" in json.loads(refused.value.read().decode("utf-8"))["error"]
    finally:
        server.shutdown()
        thread.join(timeout=5)


def test_the_viewer_starts_with_meteors_on_the_panel_button(monkeypatch):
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
    assert seen["meteor"].enabled and seen["meteor"].trigger == "manual"
    assert seen["conditioned_fear"].enabled
    module.main(["--no-meteors"])
    assert not seen["meteor"].enabled
    module.main(["--meteors", "--meteor-trigger", "scheduled", "--meteor-schedule", "40"])
    assert seen["meteor"].trigger == "scheduled" and seen["meteor"].schedule == (40,)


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
    # A learnt sign: only conditioned fear sends the rover to a shelter.
    model.rovers()[0].learn_cue(tuple(model.config.meteor.sky_signature), paired=True)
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
    # The flight starts on the sign and ends with the shower.
    assert {"seeking", "in_shelter", "no_shelter"} & set(states)
    for _ in range(40):
        snapshot = runtime.step()
    assert snapshot["rovers"][0]["shelter_state"] is None


def _relative_imports(source: str) -> set[str]:
    static_import = re.compile(
        r"""\b(?:import|export)\s+(?:[^'"]*?\sfrom\s*)?["'](\.{1,2}/[^'"]+)["']""",
        re.DOTALL,
    )
    dynamic_import = re.compile(
        r"""\bimport\s*\(\s*["'](\.{1,2}/[^'"]+)["']\s*\)"""
    )
    return set(static_import.findall(source)) | set(dynamic_import.findall(source))


class _HTMLAssetParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.references: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        reference = attributes.get("src") if tag == "script" else None
        if tag == "link":
            reference = attributes.get("href")
        if reference:
            self.references.append(reference)


def _assert_served(base_url: str, url_path: str, expected_content_type: str | None = None):
    status, content_type, body = _request_static(base_url + url_path)
    assert status == 200, url_path
    assert body
    if expected_content_type:
        assert content_type is not None
        assert content_type.startswith(expected_content_type), (url_path, content_type)


def test_all_javascript_modules_and_relative_imports_are_served(running_server):
    root = Path(__file__).resolve().parents[1] / "server"
    javascript_root = root / "js"
    module_paths = set()

    for source_path in javascript_root.rglob("*.js"):
        relative_source = source_path.relative_to(root).as_posix()
        module_paths.add("/" + relative_source)
        source = source_path.read_text(encoding="utf-8")
        for specifier in _relative_imports(source):
            target = (source_path.parent / specifier).resolve()
            assert target.is_file(), f"{source_path}: missing import {specifier}"
            relative_target = target.relative_to(root).as_posix()
            module_paths.add("/" + relative_target)

    for module_path in sorted(module_paths):
        _assert_served(running_server, module_path, "text/javascript")


def test_index_html_assets_are_served(running_server):
    root = Path(__file__).resolve().parents[1] / "server"
    parser = _HTMLAssetParser()
    parser.feed((root / "index.html").read_text(encoding="utf-8"))

    for reference in parser.references:
        assert reference.startswith("/"), reference
        local_path = root / reference.lstrip("/")
        assert local_path.is_file(), reference
        expected_type = "text/javascript" if local_path.suffix == ".js" else None
        _assert_served(running_server, reference, expected_type)


@pytest.mark.parametrize(
    "target",
    ["/js/../server.py", "/js/%2e%2e/server.py", "/../config/config.py"],
)
def test_static_path_traversal_is_rejected(running_server, target):
    parsed = urlparse(running_server)
    connection = http.client.HTTPConnection(parsed.hostname, parsed.port, timeout=10)
    try:
        connection.request("GET", target)
        response = connection.getresponse()
        body = response.read()
        assert response.status in (403, 404)
        assert b"from __future__ import annotations" not in body
        assert b"SimulationConfig" not in body
    finally:
        connection.close()
