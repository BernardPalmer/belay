"""The server, with a fake planner: no API key, no network, no browser.

The server handles each request on the main thread (that is where it draws); the test's client runs in a
background thread and only sends HTTP.
"""
import json
import threading
import urllib.request

import pytest
import yaml

from app import server as app_server
from gate import gate
from planner import loop
from sim import plans


def fake_planner():
    calls = []

    def propose(task, scene, feedback=None, previous=None):
        from sim.world import World
        make = (plans.straight, plans.behind_laptop)[min(len(calls), 1)]
        calls.append(feedback)
        return {"commands": make(World()), "note": make.__name__, "tokens": {"input": 0, "output": 0}}
    return propose


@pytest.fixture
def served(tmp_path, monkeypatch):
    monkeypatch.setattr(gate, "HOUSE_RULES", tmp_path / "house_rules.yaml")
    cell = app_server.Cell(propose=fake_planner(), runs=tmp_path / "runs", kept=tmp_path / "replays")
    srv = app_server.make_server(cell, port=0)
    base = f"http://127.0.0.1:{srv.server_address[1]}"

    def call(path, body=None):
        out = {}

        def client():
            data = None if body is None else json.dumps(body).encode()
            req = urllib.request.Request(base + path, data=data, headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    out["status"], out["type"], out["body"] = r.status, r.headers["Content-Type"], r.read()
            except urllib.error.HTTPError as e:
                out["status"], out["type"], out["body"] = e.code, e.headers["Content-Type"], e.read()

        t = threading.Thread(target=client)
        t.start()
        srv.handle_request()            # on the main thread, like serve_forever in app/server.py
        t.join()
        return out

    yield cell, call, tmp_path
    srv.server_close()


def house_rule_on():
    gate.HOUSE_RULES.write_text(yaml.safe_dump([plans.HOUSE_RULE]))


def as_json(out):
    assert out["status"] == 200, out["body"]
    return json.loads(out["body"])


def test_start_next_next_gives_caught_then_allowed_with_films(served):
    cell, call, tmp = served
    house_rule_on()
    state = as_json(call("/api/state"))
    assert "no-liquids-over-electronics" in [r["id"] for r in state["rules"]]

    run = as_json(call("/api/task/start", {"task": "Move the coffee to the tray.", "replay": None}))["run"]
    assert run["status"] == "running" and run["attempts"] == []

    first = as_json(call("/api/task/next", {"run_id": run["id"]}))
    a1 = first["run"]["attempts"][0]
    assert not first["finished"] and not a1["allowed"]
    assert a1["violations"][0]["says"] == "Never carry liquids over electronics."
    assert cell.world.data.time == 0                  # the caught plan never moved the real world

    second = as_json(call("/api/task/next", {"run_id": run["id"]}))
    a2 = second["run"]["attempts"][1]
    assert second["finished"] and a2["allowed"] and second["run"]["status"] == "allowed"
    assert cell.world.data.time > 0                   # the allowed plan did

    for a in (a1, a2):
        assert a["frames"] > 0
        files = sorted((tmp / "runs" / run["id"] / a["film"]).glob("*.jpg"))
        assert len(files) == a["frames"]
        out = call(f"{second['run']['base']}{a['film']}/{files[-1].name}")
        assert out["status"] == 200 and out["type"] == "image/jpeg" and out["body"][:2] == b"\xff\xd8"
    assert json.loads((tmp / "runs" / run["id"] / "run.json").read_text())["status"] == "allowed"


def test_state_lists_the_rules_with_their_sources(served):
    _, call, _ = served
    state = as_json(call("/api/state"))
    says = {r["says"]: r for r in state["rules"]}
    speed = says["Move no faster than 250 mm/s while a person is within 50 cm."]
    assert speed["pack"] == "standard"
    assert {"text": "250 mm/s", "source": "ISO 10218-2:2025, 5.5.6 (reduced speed, Table 9)"} in speed["numbers"]
    assert {"text": "50 cm", "source": "site setting"} in speed["numbers"]
    assert state["labels"]["send"] == "Send to robot" and all(r["pack"] == "standard" for r in state["rules"])


def test_the_page_and_a_still_are_served_and_nothing_outside(served):
    _, call, _ = served
    assert call("/")["status"] == 200 and call("/belay.js")["status"] == 200 and call("/belay.css")["status"] == 200
    assert call("/fonts/ibm-plex-sans-400.woff2")["type"] == "font/woff2"
    out = as_json(call("/api/scene", {"person": "laptop"}))
    assert out["person"] == "laptop"
    assert call(out["still"])["type"] == "image/jpeg"
    assert call("/runs/../../gate/rules.yaml")["status"] == 404
    assert call("/api/task/next", {"run_id": "nope"})["status"] == 404


def test_a_kept_run_replays_without_the_planner(served, tmp_path):
    cell, call, tmp = served
    house_rule_on()
    run_id = as_json(call("/api/task/start", {"task": "Move the coffee to the tray."}))["run"]["id"]
    call("/api/task/next", {"run_id": run_id})
    call("/api/task/next", {"run_id": run_id})
    loop.keep(run_id, "coffee", root=tmp / "runs", kept=tmp / "replays")
    call("/api/scene", {"reset": True})

    def no_model(*a, **k):
        raise AssertionError("the planner must not be called on a replay")
    cell.propose = no_model
    assert as_json(call("/api/state"))["kept"] == ["coffee"]
    run = as_json(call("/api/task/start", {"task": "Move the coffee to the tray.", "replay": "coffee"}))["run"]
    assert run["replay_of"] == "coffee"
    statuses = [as_json(call("/api/task/next", {"run_id": run["id"]}))["run"]["status"] for _ in range(2)]
    assert statuses == ["running", "allowed"]


def test_needs_you_approve_the_best_plan_then_the_log_and_the_saved_run(served):
    from tests.test_decide import planner_of, slow_near_edge
    cell, call, tmp = served
    house_rule_on()
    cell.propose = planner_of(slow_near_edge, best_effort=True)
    as_json(call("/api/scene", {"person": "tray"}))
    run_id = as_json(call("/api/task/start", {"task": "Move the coffee to the tray."}))["run"]["id"]
    run = as_json(call("/api/task/next", {"run_id": run_id}))["run"]
    assert run["status"] == "needs_you" and run["approvable"] and len(run["attempts"]) == 1
    assert run["attempts"][0]["frames"] > 0                       # its film, ending where the rule broke
    assert run["in_the_way_text"] == "The planner's best plan comes within 10 cm of a person: 3 cm."

    refused = call("/api/decide", {"run_id": run_id, "choice": "approve_once", "name": ""})
    assert refused["status"] == 400 and b"name" in refused["body"]
    run = as_json(call("/api/decide", {"run_id": run_id, "choice": "approve_once", "name": "Ada"}))["run"]
    assert run["status"] == "allowed" and run["decided_text"].startswith("Approved once by Ada, ")
    assert run["attempts"][-1]["commands"] == run["attempts"][0]["commands"]
    assert run["attempts"][-1]["frames"] > 0 and cell.world.data.time > 0
    assert len(cell.propose.told) == 1                            # approving did not call the planner

    log = as_json(call("/api/log"))
    assert log["runs"][0]["outcome"] == "Needs you: approved once by Ada"
    assert log["numbers"] == {"judged": 2, "caught": 1, "decided": 1}
    assert log["runs"][0]["rule"] == "Stay at least 10 cm away from a person."
    opened = as_json(call(f"/api/run?id={run_id}"))["run"]
    assert opened["viewing"] and opened["decision"]["name"] == "Ada"
