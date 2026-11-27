"""Needs you: the person approves the planner's best plan, once. Fake planners, no API.

With the hand at the "on the tray" preset (0.56, 0.36) the fingers lie across the tray. Measured in the dry run:
  - the slow plan released at the tray's centre drops the mug onto the fingers: keep-distance AND never-touch.
  - the same plan released at (0.39, 0.42), 4.6 cm inside the tray's edges, clears the hand: keep-distance only
    (3 cm), and after a second of physics the mug stands upright inside the tray.
"""
import numpy as np
import pytest

from gate.gate import load_rules
from planner import loop
from sim import plans
from sim.world import Trace, World

HAND_ON_TRAY = (0.56, 0.36)
RULES = load_rules() + [plans.HOUSE_RULE]
TASK = "Move the coffee to the tray."


def slow(world):                                    # behind the laptop at 0.22 m/s, released at the tray's centre
    return plans.behind_laptop(world, fast=0.22, slow=0.20)


def slow_near_edge(world):                          # the same, released in a corner of the tray, clear of the hand
    plan = slow(world)
    for c in plan[-4:]:
        if c["op"] == "move":
            c["to"][0], c["to"][1] = 0.39, 0.42
    return plan


def planner_of(*makers, best_effort=False):
    """Proposes the given plans in turn, repeating the last; counts its calls."""
    told = []

    def propose(task, scene, feedback=None, previous=None):
        told.append(feedback)
        make = makers[min(len(told), len(makers)) - 1]
        return {"commands": make(World(person_at=HAND_ON_TRAY)), "note": make.__name__, "best_effort": best_effort}
    propose.told = told
    return propose


def best_plan_run(world, make):
    run = loop.attempt(world, TASK, RULES, propose=planner_of(make, best_effort=True))
    assert run.status == "needs_you" and len(run.attempts) == 1        # a caught best-effort plan stops at once
    return run


def unmoved(world):
    return world.data.time == 0 and world.held is None


def test_a_best_effort_plan_that_only_comes_too_close_may_be_approved_once():
    world = World(person_at=HAND_ON_TRAY)
    run = best_plan_run(world, slow_near_edge)
    assert run.attempts[0].best_effort and not run.attempts[0].allowed
    assert [(r["rule"], r["measured"]) for r in run.in_the_way] == [("keep-distance", "3 cm")]
    assert run.in_the_way[0]["waivable"] and run.approvable
    assert unmoved(world)


def test_approve_once_runs_that_same_plan_without_asking_the_planner(tmp_path):
    world = World(person_at=HAND_ON_TRAY)
    propose = planner_of(slow_near_edge, best_effort=True)
    run = loop.attempt(world, TASK, RULES, propose=propose)
    assert len(propose.told) == 1

    attempt = loop.decide(world, run, RULES, "approve_once", "Ada Lovelace")
    assert len(propose.told) == 1                                       # no second planner call
    assert attempt.commands == run.attempts[0].commands
    assert attempt.allowed and attempt.waived == ["keep-distance"] and run.status == "allowed"
    assert run.decision["choice"] == "approve_once" and run.decision["name"] == "Ada Lovelace"
    assert run.decision["time"] and run.decision["waived"] == ["keep-distance"]

    trace = loop.execute(world, run)
    world._wait(1.0, len(run.attempts[-1].commands), Trace(), None)        # one second of physics, nothing commanded
    low, high = world.box("tray")
    x, y, _ = world.position("mug")
    assert trace.completed and low[0] < x < high[0] and low[1] < y < high[1]
    assert world.data.xmat[world.model.body("mug").id][8] > 0.97         # the mug stands upright

    loop.save(run, tmp_path)
    back = loop.load_run(run.id, root=tmp_path)
    assert back.decision == run.decision and back.attempts[-1].waived == ["keep-distance"]


def test_a_best_effort_plan_that_touches_the_person_gets_feedback_and_another_attempt():
    world = World(person_at=HAND_ON_TRAY)
    propose = planner_of(slow, slow_near_edge, best_effort=True)
    run = loop.attempt(world, TASK, RULES, propose=propose)
    first = run.attempts[0]
    assert first.best_effort and {v["rule"] for v in first.violations} == {"keep-distance", "never-touch-a-person"}
    assert len(run.attempts) == 2                                        # not needs_you after the first
    told = propose.told[1]
    assert '"Stay at least 10 cm away from a person." (a person may waive this once)' in told
    assert '"Never touch a person." (this can never be waived)' in told
    assert run.status == "needs_you" and [r["rule"] for r in run.in_the_way] == ["keep-distance"] and run.approvable
    assert unmoved(world)


def test_a_run_that_ends_on_a_rule_that_cannot_be_waived_can_only_be_rejected():
    world = World(person_at=HAND_ON_TRAY)
    run = loop.attempt(world, TASK, RULES, propose=planner_of(slow, best_effort=True))
    assert run.status == "needs_you" and len(run.attempts) == 5          # it kept trying, up to the limit
    assert {r["rule"] for r in run.in_the_way} == {"keep-distance", "never-touch-a-person"}
    assert not run.approvable
    with pytest.raises(loop.DecisionRefused, match="cannot be waived"):
        loop.decide(world, run, RULES, "approve_once", "Ada")
    assert not run.decision and unmoved(world)
    assert loop.decide(world, run, RULES, "reject", "Ada") is None
    assert run.decision["choice"] == "reject" and run.status == "needs_you" and unmoved(world)


def test_reject_runs_nothing_and_a_decision_needs_a_name():
    world = World(person_at=HAND_ON_TRAY)
    run = best_plan_run(world, slow_near_edge)
    with pytest.raises(loop.DecisionRefused, match="name"):
        loop.decide(world, run, RULES, "reject", "   ")
    assert not run.decision
    assert loop.decide(world, run, RULES, "reject", "Ada") is None
    assert len(run.attempts) == 1 and unmoved(world)
    with pytest.raises(loop.DecisionRefused):                                  # one decision per run
        loop.decide(world, run, RULES, "approve_once", "Ada")


def test_five_caught_plans_without_best_effort_still_need_you_with_the_last_ones_rules():
    world = World(person_at=HAND_ON_TRAY)
    run = loop.attempt(world, TASK, RULES, propose=planner_of(slow_near_edge))
    assert run.status == "needs_you" and len(run.attempts) == 5
    assert [r["rule"] for r in run.in_the_way] == ["keep-distance"] and run.approvable


def test_no_commands_needs_you_with_nothing_in_the_way_even_after_a_caught_attempt():
    calls = []

    def caught_then_gives_up(task, scene, feedback=None, previous=None):
        calls.append(1)
        if len(calls) == 1:
            return {"commands": slow(World(person_at=HAND_ON_TRAY)), "note": "first"}
        return {"commands": [], "note": "This task makes no sense."}
    run = loop.attempt(World(person_at=HAND_ON_TRAY), TASK, RULES, propose=caught_then_gives_up)
    assert run.status == "needs_you" and len(run.attempts) == 2
    assert run.in_the_way == [] and not run.approvable and run.attempts[-1].note == "This task makes no sense."


def test_a_replayed_run_stops_at_the_saved_best_plan_and_approves_it_again():
    world = World(person_at=HAND_ON_TRAY)
    run = best_plan_run(world, slow_near_edge)
    loop.decide(world, run, RULES, "approve_once", "Ada")
    again = World(person_at=HAND_ON_TRAY)
    rerun = loop.attempt(again, TASK, RULES, propose=loop.replayer(run))
    assert rerun.status == "needs_you" and len(rerun.attempts) == 1 and rerun.approvable
    attempt = loop.decide(again, rerun, RULES, "approve_once", "Grace")
    assert attempt.commands == run.attempts[0].commands and attempt.allowed
    assert np.allclose(again.tool(), World(person_at=HAND_ON_TRAY).tool())      # decided, not yet run


def test_a_run_stores_where_the_hand_was_and_older_runs_fall_back_to_the_preset():
    presets = {"away": None, "tray": (0.56, 0.36)}
    run = loop.Run(task=TASK, scene={}, person="tray", hand=[0.58, 0.36])
    assert loop.hand_of(run, presets) == (0.58, 0.36)                  # stored: wins over today's preset
    assert loop.hand_of(loop.Run(task=TASK, scene={}, person="tray"), presets) == (0.56, 0.36)
    assert loop.hand_of(loop.Run(task=TASK, scene={}, person="tray", hand="away"), presets) is None
    kept = loop.load_run("replays/the-drop/run.json")
    assert kept.hand == [0.58, 0.36]
