"""The screen's server. Python standard library only, single-threaded on purpose.

One World and one Camera are made at start-up on the main thread, and every request is handled on that same
thread, so all drawing happens on the main thread (macOS). One attempt per request, so the page can show each
attempt as soon as it exists.

    python app/server.py [--no-browser] [--port 8765]
"""
from __future__ import annotations

import argparse
import json
import sys
import webbrowser
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402

from app import labels  # noqa: E402
from film import film_last_attempt  # noqa: E402
from gate import gate  # noqa: E402
from planner import loop, planner  # noqa: E402
from sim import plans  # noqa: E402
from sim.render import Camera  # noqa: E402
from sim.world import World  # noqa: E402

WEB = Path(__file__).resolve().parent / "web"
HOST, PORT = "127.0.0.1", 8765
PERSON = {"away": None, "laptop": (0.86, 0.02), "tray": (0.66, 0.36)}
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".js": "text/javascript; charset=utf-8", ".jpg": "image/jpeg", ".woff2": "font/woff2",
         ".json": "application/json", ".txt": "text/plain; charset=utf-8"}


class Cell:
    """What the server holds: one world, one camera, and the runs of this session. Main thread only."""

    def __init__(self, propose=planner.propose, runs=loop.RUNS, kept=loop.REPLAYS):
        self.world = World()
        self.camera = Camera(self.world.model)
        self.person = "away"
        self.propose = propose
        self.runs_root, self.kept = Path(runs), Path(kept)
        self.live = {}              # run id -> (run, rules, propose)
        self.last = None

    # ---------- rules ----------
    @staticmethod
    def rules():
        return gate.load_rules()

    @staticmethod
    def house_on():
        path = gate.HOUSE_RULES
        house = (yaml.safe_load(path.read_text()) or []) if path.exists() else []
        return any(r.get("id") == plans.HOUSE_RULE["id"] for r in house)

    @staticmethod
    def set_house(on):
        path = gate.HOUSE_RULES
        house = (yaml.safe_load(path.read_text()) or []) if path.exists() else []
        house = [r for r in house if r.get("id") != plans.HOUSE_RULE["id"]] + ([plans.HOUSE_RULE] if on else [])
        path.write_text(yaml.safe_dump(house, sort_keys=False, allow_unicode=True) if house else "")

    @staticmethod
    def shown(rule):
        numbers = [{"text": f"{v['value']:g} {v['unit']}", "source": v.get("source", "")}
                   for v in rule.values() if isinstance(v, dict) and "value" in v and "unit" in v]
        return {"id": rule["id"], "says": rule["says"], "pack": rule.get("pack", "house"), "numbers": numbers}

    # ---------- the API ----------
    def state(self):
        return {"labels": labels.UI, "person": self.person, "house_on": self.house_on(),
                "rules": [self.shown(r) for r in self.rules()], "last_run": self.last and self.shown_run(self.last),
                "kept": loop.kept_runs(self.kept)}

    def shown_run(self, run):
        return {**asdict(run), "finished": run.status != "running", "base": f"/runs/{run.id}/"}

    def scene(self, body):
        if body.get("reset"):
            self.world.reset(PERSON[self.person])
        if body.get("person") in PERSON:
            self.person = body["person"]
            self.world.place_person(PERSON[self.person])
        return {"person": self.person, "still": f"/scene.jpg?t={self.world.data.time:.3f}-{self.person}"}

    def start(self, body):
        task = (body.get("task") or "").strip() or labels.UI["task_placeholder"]
        propose, replay = self.propose, body.get("replay") or ""
        if replay:
            if replay not in loop.kept_runs(self.kept):
                raise LookupError(replay)
            propose = loop.replayer(loop.load_run(self.kept / replay / "run.json"))
        rules = self.rules()
        run = loop.start(self.world, task, rules)
        run.person, run.replay_of = self.person, replay
        loop.save(run, self.runs_root)
        self.live[run.id] = (run, rules, propose)
        self.last = run
        return {"run": self.shown_run(run)}

    def next(self, body):
        if body.get("run_id") not in self.live:
            raise LookupError(body.get("run_id"))
        run, rules, propose = self.live[body["run_id"]]
        if run.status == "running":
            loop.step(self.world, run, rules, propose)
            film_last_attempt(self.world, run, self.camera, self.runs_root / run.id)
            loop.save(run, self.runs_root)
        return {"run": self.shown_run(run), "finished": run.status != "running"}

    def house(self, body):
        self.set_house(bool(body.get("on")))
        return self.state()


def _inside(root, rest):
    root = Path(root).resolve()
    path = (root / rest).resolve()
    return path if path.is_relative_to(root) and path.is_file() else None


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):          # quiet: the terminal is for the person running it
        pass

    def _send(self, status, body, kind="application/json", cache=False):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "max-age=3600" if cache else "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _file(self, path, cache=False):
        if path is None:
            return self._send(404, {"error": "not found"})
        self._send(200, path.read_bytes(), TYPES.get(path.suffix, "application/octet-stream"), cache)

    def do_GET(self):
        cell, path = self.server.cell, urlparse(self.path).path
        if path == "/":
            return self._file(WEB / "index.html")
        if path == "/api/state":
            return self._send(200, cell.state())
        if path == "/scene.jpg":
            return self._send(200, cell.camera.jpeg(cell.world), "image/jpeg")
        if path.startswith("/runs/"):
            return self._file(_inside(cell.runs_root, path[len("/runs/"):]), cache=True)
        if path.startswith("/replays/"):
            return self._file(_inside(cell.kept, path[len("/replays/"):]), cache=True)
        return self._file(_inside(WEB, path.lstrip("/")))

    def do_POST(self):
        cell, path = self.server.cell, urlparse(self.path).path
        routes = {"/api/task/start": cell.start, "/api/task/next": cell.next, "/api/scene": cell.scene,
                  "/api/house": cell.house}
        if path not in routes:
            return self._send(404, {"error": "not found"})
        try:
            size = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(size) or b"{}")
            return self._send(200, routes[path](body))
        except LookupError as error:
            return self._send(404, {"error": f"unknown: {error}"})
        except Exception as error:                 # shown on the page, so a person can see what broke
            return self._send(500, {"error": f"{type(error).__name__}: {error}"})


def make_server(cell, port=PORT, host=HOST):
    server = HTTPServer((host, port), Handler)
    server.cell = cell
    return server


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--port", type=int, default=PORT)
    args = ap.parse_args()
    server = make_server(Cell(), args.port)
    url = f"http://{HOST}:{args.port}/"
    print(url)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
