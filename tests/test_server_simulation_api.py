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
