"""HTTP server for the Mars terrain and live rover simulation."""

from __future__ import annotations

import json
import mimetypes
from functools import partial
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from config.config import SimulationConfig
from server.simulation_runtime import EventBusyError, SimulationRuntime
from server.terrain_data import generate_terrain_grid as _generate_terrain_grid

WEBSITE_ROOT = Path(__file__).parent
STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
}
STATIC_DIRECTORIES = {"js", "textures", "models"}


def _resolve_static_file(url_path: str) -> tuple[Path, str] | None:
    """Resolve an allowed static URL without permitting traversal or symlink escapes."""
    try:
        decoded_path = unquote(url_path, errors="strict")
    except UnicodeDecodeError:
        return None

    if "\\" in decoded_path or "\x00" in decoded_path or not decoded_path.startswith("/"):
        return None

    if decoded_path in STATIC_FILES:
        relative_path, content_type = STATIC_FILES[decoded_path]
        allowed_root = WEBSITE_ROOT
    else:
        parts = decoded_path[1:].split("/")
        if (
            not parts
            or any(part in ("", ".", "..") or ":" in part for part in parts)
            or parts[0] not in STATIC_DIRECTORIES
        ):
            return None
        relative_path = str(Path(*parts))
        allowed_root = WEBSITE_ROOT / parts[0]
        content_type = ""

    try:
        website_root = WEBSITE_ROOT.resolve(strict=True)
        allowed_root = allowed_root.resolve(strict=True)
        allowed_root.relative_to(website_root)
        file_path = (WEBSITE_ROOT / relative_path).resolve(strict=True)
        file_path.relative_to(allowed_root)
    except (OSError, RuntimeError, ValueError):
        return None

    if not file_path.is_file():
        return None

    if not content_type:
        if file_path.suffix.lower() == ".js":
            content_type = "text/javascript; charset=utf-8"
        elif file_path.suffix.lower() == ".glb":
            content_type = "model/gltf-binary"
        else:
            guessed_type, _ = mimetypes.guess_type(str(file_path))
            content_type = guessed_type or "application/octet-stream"
            if content_type.startswith("text/"):
                content_type += "; charset=utf-8"
    return file_path, content_type


def generate_terrain_grid(width: int, height: int) -> dict[str, Any]:
    """Backward-compatible static terrain payload."""

    return _generate_terrain_grid(width, height)


class TerrainRequestHandler(BaseHTTPRequestHandler):
    """Serve the browser app, terrain payload and live simulation API."""

    def __init__(
        self,
        request: Any,
        client_address: Any,
        server: Any,
        *,
        web_server: WebServer,
    ) -> None:
        self.web_server = web_server
        super().__init__(request, client_address, server)

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        static_file = _resolve_static_file(path)
        if static_file is not None:
            self._send_static_file(*static_file)
        elif path == "/api/terrain":
            self._send_json(self.web_server.runtime.terrain_payload())
        elif path == "/api/simulation/state":
            self._send_json(self.web_server.runtime.snapshot())
        elif path == "/api/simulation/config":
            self._send_json(self.web_server.runtime.metadata())
        else:
            self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        try:
            payload = self._read_json()
        except (TypeError, ValueError) as error:
            self._send_json({"error": str(error)}, status=HTTPStatus.BAD_REQUEST)
            return

        try:
            if path == "/api/simulation/step":
                self._send_json(self.web_server.runtime.step())
            elif path in ("/api/simulation/meteor", "/api/simulation/false-alarm"):
                rover_id = payload.get("rover_id")
                self._send_json(
                    self.web_server.runtime.trigger_meteor(
                        false_alarm=path.endswith("false-alarm"),
                        rover_id=int(rover_id) if rover_id is not None else None,
                    )
                )
            elif path == "/api/simulation/hazard":
                # {"kind": "meteor" | "storm" | "rockfall" | "collapse",
                #  "false_alarm": bool, "rover_id": int}
                rover_id = payload.get("rover_id")
                self._send_json(
                    self.web_server.runtime.trigger_hazard(
                        str(payload.get("kind", "")),
                        false_alarm=bool(payload.get("false_alarm", False)),
                        rover_id=int(rover_id) if rover_id is not None else None,
                    )
                )
            elif path == "/api/simulation/reset":
                seed = payload.get("seed")
                self._send_json(
                    self.web_server.runtime.reset(
                        seed=int(seed) if seed is not None else None
                    )
                )
            else:
                self.send_error(HTTPStatus.NOT_FOUND, "Not found")
        except EventBusyError as error:
            self._send_json({"error": str(error)}, status=HTTPStatus.CONFLICT)
        except (ValueError, TypeError) as error:
            self._send_json(
                {"error": str(error)}, status=HTTPStatus.BAD_REQUEST
            )

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0:
            return {}
        body = self.rfile.read(length)
        try:
            parsed = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ValueError("Invalid JSON body") from error
        if not isinstance(parsed, dict):
            raise TypeError("JSON body must be an object")
        return parsed

    def _send_static_file(self, file_path: Path, content_type: str) -> None:
        try:
            body = file_path.read_bytes()
        except FileNotFoundError:
            self.send_error(HTTPStatus.NOT_FOUND, "Website file not found")
            return
        self._send_response(body, content_type)

    def _send_json(
        self,
        payload: Any,
        *,
        status: HTTPStatus = HTTPStatus.OK,
    ) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_response(self, body: bytes, content_type: str) -> None:
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class WebServer:
    """Serve the terrain viewer and a stateful simulation session."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 8000,
        width: int = 50,
        height: int = 50,
        num_rovers: int = 3,
        seed: int = 2025,
        navigation_mode: str = "scaffold",
        mission_mode: str = "exploration",
        max_steps: int = 500,
        solar_charging: bool = True,
        map_source: str | None = None,
        cell_m: float | None = None,
        gorges_enabled: bool = False,
        gorge_extent: str = "full",
        **config_overrides: Any,
    ) -> None:
        if width <= 0 or height <= 0:
            raise ValueError("Terrain dimensions must be positive")

        self.host = host
        self.width = width
        self.height = height
        config = SimulationConfig(
            width=width,
            height=height,
            seed=seed,
            num_rovers=num_rovers,
            navigation_mode=navigation_mode,
            mission_mode=mission_mode,
            max_steps=max_steps,
            solar_charging=solar_charging,
            map_source=map_source or SimulationConfig().map_source,
            cell_m=cell_m,
            procedural_gorges_enabled=gorges_enabled,
            procedural_gorge_extent=gorge_extent,
            **config_overrides,
        )
        config.validate()
        self.config = config
        self.runtime = SimulationRuntime(config)

        handler = partial(TerrainRequestHandler, web_server=self)
        self._http_server = ThreadingHTTPServer((host, port), handler)
        self.port = int(self._http_server.server_address[1])

    def serve_forever(self) -> None:
        print(f"Web server running at http://{self.host}:{self.port}")
        self._http_server.serve_forever()

    def shutdown(self) -> None:
        self._http_server.shutdown()
        self._http_server.server_close()


def main(argv: list[str] | None = None) -> None:
    import argparse

    from config.cli import add_event_arguments, event_config_overrides
    from config.config import MAP_SOURCES, MISSION_MODES, NAVIGATION_MODES

    parser = argparse.ArgumentParser(description="Live 3D Mars rover viewer.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument(
        "--navigation-mode",
        default="scaffold",
        choices=NAVIGATION_MODES,
        help="Rover algorithm: scaffold (non-scientific walker), online, "
        "emotional (stress/fear), fuzzy (expert fuzzy rules, no learning), "
        "swarm_emotional (fear shared by radio) or hybrid (fuzzy rules for the "
        "terrain, conditioned fear of the sky sign).",
    )
    parser.add_argument("--mission-mode", default="exploration", choices=MISSION_MODES)
    parser.add_argument("--rovers", type=int, default=3)
    parser.add_argument("--seed", type=int, default=2025)
    parser.add_argument("--max-steps", type=int, default=500)
    parser.add_argument("--map", dest="map_source", default=SimulationConfig().map_source,
                        choices=MAP_SOURCES,
                        help="Terrain: mars (Jezero crater), atacama (Atacama Desert), "
                        "or procedural. The seed picks a real-map window or generates "
                        "procedural terrain.")
    parser.add_argument("--cell-m", type=float, default=None,
                        help="Size of one hex cell in metres (default: 50 mars, 20 atacama).")
    parser.add_argument(
        "--gorges",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="Enable procedural gorge and canyon generation.",
    )
    parser.add_argument(
        "--gorge-extent",
        choices=("full", "partial"),
        default="full",
        help="Procedural gorge extent: full trunk or partial trunk.",
    )
    parser.add_argument(
        "--charging",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Solar charging on SafeRegolith (--no-charging disables it).",
    )
    add_event_arguments(parser)
    args = parser.parse_args(argv)
    if args.meteors is None:
        # The panel button starts a shower in every viewer session; without
        # --meteors none falls by itself, so the run stays as it was.
        args.meteors = True
        args.meteor_trigger = args.meteor_trigger or "manual"
    for hazard in ("storm", "rockfall", "collapse"):
        # The same for the other hazards: their buttons work, and nothing
        # happens by itself unless the flag is given.
        if getattr(args, f"{hazard}s") is None:
            setattr(args, f"{hazard}s", True)
            setattr(args, f"{hazard}_trigger", getattr(args, f"{hazard}_trigger") or "manual")

    print(
        f"Navigation: {args.navigation_mode} | mission: {args.mission_mode} | "
        f"rovers: {args.rovers} | seed: {args.seed} | map: {args.map_source}"
    )
    WebServer(
        host=args.host,
        port=args.port,
        num_rovers=args.rovers,
        seed=args.seed,
        navigation_mode=args.navigation_mode,
        mission_mode=args.mission_mode,
        max_steps=args.max_steps,
        solar_charging=args.charging,
        map_source=args.map_source,
        cell_m=args.cell_m,
        gorges_enabled=args.gorges,
        gorge_extent=args.gorge_extent,
        **event_config_overrides(args),
    ).serve_forever()


if __name__ == "__main__":
    main()
