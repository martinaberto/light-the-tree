"""A tiny local web server: serves web/ and lets the page talk to the game.

  GET  /api/state            everything the screens and the lab panel show (JSON)
  POST /api/<action>         a tap, e.g. /api/connect with {"name": "BA HALO 108"}

Only listens on this computer (127.0.0.1).
"""

import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .game import Game

# The actions the page may call, and the game method each one runs.
ACTIONS = {
    "chooseHeadset": "choose_headset",
    "connect": "connect",                              # {"name": ...}
    "cancelChoosingHeadset": "cancel_choosing_headset",
    "startDemo": "start_demo",
    "restartCalibration": "restart_calibration",
    "startCalibrationRecording": "start_calibration_recording",
    "startLighting": "start_lighting",
    "playAgain": "play_again",
    "togglePause": "toggle_pause",
    "disconnect": "disconnect",
    "setSim": "set_sim",                               # {"eyes_closed": true} / {"o1_contact": false}
    "mark": "mark",                                    # {"text": ...}
    "startProtocol": "start_protocol",
    "stopProtocol": "stop_protocol",
}


def make_server(game: Game, web_dir: Path, port: int) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path.split("?")[0] == "/api/state":
                return self._send(200, json.dumps(game.state()).encode(), "application/json")

            relative = self.path.split("?")[0].lstrip("/") or "index.html"
            file = (web_dir / relative).resolve()
            if web_dir.resolve() not in file.parents or not file.is_file():
                return self._send(404, b"Not found", "text/plain")
            content_type = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
            self._send(200, file.read_bytes(), content_type)

        def do_POST(self):
            action = self.path.removeprefix("/api/")
            if action not in ACTIONS:
                return self._send(404, b"Unknown action", "text/plain")
            length = int(self.headers.get("Content-Length") or 0)
            arguments = json.loads(self.rfile.read(length) or b"{}")
            getattr(game, ACTIONS[action])(**arguments)
            self._send(200, b"{}", "application/json")

        def _send(self, status: int, body: bytes, content_type: str):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):   # keep the console quiet
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
