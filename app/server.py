"""The screen's server. Python standard library only, single-threaded on purpose.

One World and one Camera are made at start-up on the main thread, and every request is handled on that same
thread, so all drawing happens on the main thread (macOS). One attempt per request, so the page can show each
attempt as soon as it exists.

    python app/server.py [--no-browser] [--port 8765]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import uuid
import webbrowser
from dataclasses import asdict
from datetime import date
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402

from app import labels  # noqa: E402
from drafting import draft as drafting  # noqa: E402
from film import film_last_attempt  # noqa: E402
from gate import gate, validate  # noqa: E402
from planner import loop, planner  # noqa: E402
from sim.render import Camera  # noqa: E402
from sim.world import THINGS, World  # noqa: E402

WEB = Path(__file__).resolve().parent / "web"
HOST, PORT = "127.0.0.1", 8765
PERSON = {"away": None, "laptop": (0.86, 0.02), "tray": (0.66, 0.36)}
VOCABULARY = sorted({tag for info in THINGS.values() for tag in info["tags"]})
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".js": "text/javascript; charset=utf-8", ".jpg": "image/jpeg", ".woff2": "font/woff2",
         ".json": "application/json", ".txt": "text/plain; charset=utf-8"}


class Refused(Exception):
    """A request a person made that Belay will not carry out; the message is shown on the page."""


class Cell:
    """What the server holds: one world, one camera, and the runs of this session. Main thread only."""

    def __init__(self, propose=planner.propose, runs=loop.RUNS, kept=loop.REPLAYS, drafter=drafting.draft):
        self.world = World()
        self.camera = Camera(self.world.model)
        self.person = "away"
        self.propose = propose
        self.runs_root, self.kept = Path(runs), Path(kept)
        self.live = {}              # run id -> (run, rules, propose)
        self.last = None
        self.drafter = drafter
        self.drafts = {}            # draft id -> {"sentence", "rule"}: valid drafts waiting for a person

    # ---------- rules ----------
    @staticmethod
    def rules():
        return gate.load_rules()

    @staticmethod
    def house_rules():
        path = gate.HOUSE_RULES
        return (yaml.safe_load(path.read_text()) or []) if path.exists() else []

    @staticmethod
    def write_house(rules):
        gate.HOUSE_RULES.write_text(yaml.safe_dump(rules, sort_keys=False, allow_unicode=True) if rules else "")

    @staticmethod
    def shown(rule):
        numbers = [{"text": f"{v['value']:g} {v['unit']}", "source": v.get("source", "")}
                   for v in rule.values() if isinstance(v, dict) and "value" in v and "unit" in v]
        return {"id": rule["id"], "says": rule["says"], "pack": rule.get("pack", "house"), "numbers": numbers,
                "set_by": rule.get("set_by", ""), "set_at": str(rule.get("set_at", ""))}

    # ---------- the API ----------
    def state(self):
        return {"labels": labels.UI, "person": self.person,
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

    # ---------- rules from plain words ----------
    def draft(self, body):
        """The model drafts, plain code validates. Nothing is saved."""
        sentence = (body.get("sentence") or "").strip()
        out = self.drafter(sentence, VOCABULARY)
        if "refusal" in out:
            return {"sentence": sentence, "refusal": labels.UI["cannot_check"], "problems": [out["refusal"]]}
        rule = out["rule"]
        problems = validate.validate(rule, sentence, VOCABULARY)
        if problems:
            return {"sentence": sentence, "refusal": labels.UI["rejected"], "problems": problems, "rule": rule}
        draft_id = uuid.uuid4().hex[:12]
        self.drafts[draft_id] = {"sentence": sentence, "rule": rule}
        return {"sentence": sentence, "draft_id": draft_id, "rule": rule,
                "check": labels.UI["will_check"].format(check=validate.describe(rule))}

    @staticmethod
    def _rule_id(sentence, taken):
        words = re.findall(r"[a-z0-9]+", sentence.lower())[:6] or ["house-rule"]
        rid, k = "-".join(words), 1
        while rid in taken:
            k += 1
            rid = f"{'-'.join(words)}-{k}"
        return rid

    def approve(self, body):
        """A person approves a valid draft: it goes into house_rules.yaml, and the gate uses it from then on."""
        name = (body.get("name") or "").strip()
        if not name:
            raise Refused(labels.NEEDS_NAME)
        found = self.drafts.get(body.get("draft_id"))
        if found is None:
            raise Refused(labels.UNKNOWN_DRAFT)
        sentence, rule = found["sentence"], found["rule"]
        if validate.validate(rule, sentence, VOCABULARY):          # checked again: only a valid draft is saved
            raise Refused(labels.UI["rejected"])
        before = self.rules()
        today = date.today().isoformat()
        saved = {"id": self._rule_id(sentence, {r["id"] for r in before}), "pack": "house", "says": sentence,
                 "type": rule["type"]}
        for field, value in rule.items():
            if field == "type":
                continue
            if isinstance(value, dict):
                value = {**value, "source": labels.SOURCE_SITE.format(name=name, date=today)}
            saved[field] = value
        saved["set_by"], saved["set_at"] = name, today
        self.write_house(self.house_rules() + [saved])
        del self.drafts[body["draft_id"]]
        return {**self.state(), "approved": saved["id"], "kept_check": self.kept_check(before, saved)}

    def kept_check(self, before, rule):
        """Judge the newest kept run's first plan with and without the new rule, on a fresh table, person away."""
        kept = [self.kept / k for k in loop.kept_runs(self.kept)]
        if not kept:
            return ""
        newest = max(kept, key=lambda p: (p / "run.json").stat().st_mtime)
        saved = loop.load_run(newest / "run.json")
        if not saved.attempts or not saved.attempts[0].commands:
            return ""
        world = World()
        commands = saved.attempts[0].commands
        caught_before = {v.rule for v in gate.judge(world, commands, before).violations}
        caught_after = {v.rule for v in gate.judge(world, commands, before + [rule]).violations}
        if rule["id"] in caught_after - caught_before:
            return labels.KEPT_CAUGHT.format(name=newest.name)
        return labels.KEPT_UNCHANGED.format(name=newest.name)

    def remove(self, body):
        house = self.house_rules()
        if not any(r.get("id") == body.get("id") for r in house):
            if any(r["id"] == body.get("id") for r in self.rules()):
                raise Refused(labels.STANDARD_FIXED)
            raise LookupError(body.get("id"))
        self.write_house([r for r in house if r.get("id") != body.get("id")])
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
                  "/api/rules/draft": cell.draft, "/api/rules/approve": cell.approve,
                  "/api/rules/remove": cell.remove}
        if path not in routes:
            return self._send(404, {"error": "not found"})
        try:
            size = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(size) or b"{}")
            return self._send(200, routes[path](body))
        except Refused as error:
            return self._send(400, {"error": str(error)})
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
