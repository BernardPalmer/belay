"""Needs you: one signed exception. Fake planners, no API.

With the hand at the "by the tray" preset (0.58, 0.36) the fingers lie over the tray. Measured in the dry run:
  - the slow plan released at the tray's centre drops the mug onto the fingers: keep-distance AND never-touch.
  - the same plan released at the tray's near edge (x 0.40) clears the fingers: keep-distance only (2 cm).
"""
import numpy as np
import pytest

from gate.gate import load_rules
from planner import loop
from sim import plans
from sim.world import World

HAND_ON_TRAY = (0.58, 0.36)
RULES = load_rules() + [plans.HOUSE_RULE]
TASK = "Move the coffee to the tray."


def slow(world):                                    # behind the laptop at 0.22 m/s, released at the tray's centre
    return plans.behind_laptop(world, fast=0.22, slow=0.20)


def slow_near_edge(world):                          # the same, released at the tray's near edge, clear of the fingers
    plan = slow(world)
    for c in plan[-4:]:
        if c["op"] == "move":
            c["to"][0] = 0.40
    return plan


def planner_of(*makers):
    """Proposes the given plans in turn, repeating the last; records what it was told."""
    told = []

    def propose(task, scene, feedback=None, previous=None):
        told.append(feedback)
        make = makers[min(len(told), len(makers)) - 1]
        return {"commands": make(World(person_at=HAND_ON_TRAY)), "note": make.__name__}
    propose.told = told
    return propose


def needs_you(world, make):
    run = loop.attempt(world, TASK, RULES, propose=planner_of(make))
    assert run.status == "needs_you" and len(run.attempts) == 4
    return run


def unmoved(world):
    return world.data.time == 0 and world.held is None


def test_hand_by_the_tray_needs_you_and_may_be_approved_once():
    world = World(person_at=HAND_ON_TRAY)
    run = needs_you(world, slow_near_edge)
    assert [r["rule"] for r in run.in_the_way] == ["keep-distance"]
    assert run.in_the_way[0]["waivable"] and run.approvable
    assert unmoved(world)


def test_approve_once_runs_the_plan_and_saves_the_signed_decision(tmp_path):
    world = World(person_at=HAND_ON_TRAY)
    run = needs_you(world, slow_near_edge)
    propose = planner_of(slow_near_edge)
    attempt = loop.decide(world, run, RULES, "approve_once", "Ada Lovelace", propose)
    assert "A person has allowed coming closer than the distance rule this one time." in propose.told[0]
    assert "Stay at or below 0.2 m/s for the whole plan." in propose.told[0]
    assert attempt.allowed and attempt.waived == ["keep-distance"] and run.status == "allowed"
    assert run.decision["choice"] == "approve_once" and run.decision["name"] == "Ada Lovelace"
    assert run.decision["time"] and run.decision["waived"] == ["keep-distance"]

    trace = loop.execute(world, run)
    low, high = world.box("tray")
    x, y, _ = world.position("mug")
    assert trace.completed and low[0] < x < high[0] and low[1] < y < high[1]

    loop.save(run, tmp_path)
    back = loop.load_run(run.id, root=tmp_path)
    assert back.decision == run.decision and back.attempts[-1].waived == ["keep-distance"]


def test_approve_once_with_a_plan_that_would_touch_the_person_runs_nothing():
    world = World(person_at=HAND_ON_TRAY)
    run = needs_you(world, slow_near_edge)
    attempt = loop.decide(world, run, RULES, "approve_once", "Ada", planner_of(slow))
    assert not attempt.allowed
    assert {v["rule"] for v in attempt.violations} == {"never-touch-a-person"}   # keep-distance is waived, not this
    assert run.status == "needs_you" and run.decision["choice"] == "approve_once"
    with pytest.raises(loop.NotAllowed):
        loop.execute(world, run)
    assert unmoved(world)


def test_a_run_stopped_by_never_touch_can_only_be_rejected():
    world = World(person_at=HAND_ON_TRAY)
    run = needs_you(world, slow)
    assert {r["rule"] for r in run.in_the_way} == {"keep-distance", "never-touch-a-person"}
    assert not run.approvable
    with pytest.raises(loop.DecisionRefused, match="cannot be waived"):
        loop.decide(world, run, RULES, "approve_once", "Ada", planner_of(slow_near_edge))
    assert not run.decision
    assert loop.decide(world, run, RULES, "reject", "Ada", planner_of(slow)) is None
    assert run.decision["choice"] == "reject" and run.status == "needs_you"


def test_reject_runs_nothing_and_a_decision_needs_a_name():
    world = World(person_at=HAND_ON_TRAY)
    run = needs_you(world, slow_near_edge)
    called = planner_of(slow_near_edge)
    with pytest.raises(loop.DecisionRefused, match="name"):
        loop.decide(world, run, RULES, "reject", "   ", called)
    assert not run.decision
    assert loop.decide(world, run, RULES, "reject", "Ada", called) is None
    assert called.told == [] and len(run.attempts) == 4 and unmoved(world)
    with pytest.raises(loop.DecisionRefused):                                  # one decision per run
        loop.decide(world, run, RULES, "approve_once", "Ada", called)


def test_the_planner_giving_up_with_nothing_caught_has_nothing_to_approve():
    def gives_up(task, scene, feedback=None, previous=None):
        return {"commands": [], "note": "I cannot do this."}
    run = loop.attempt(World(), TASK, RULES, propose=gives_up)
    assert run.status == "needs_you" and run.in_the_way == [] and not run.approvable


def test_a_replayed_decision_uses_the_saved_approved_plan():
    world = World(person_at=HAND_ON_TRAY)
    run = needs_you(world, slow_near_edge)
    loop.decide(world, run, RULES, "approve_once", "Ada", planner_of(slow_near_edge))
    again = World(person_at=HAND_ON_TRAY)
    replay = loop.replayer(run)
    rerun = loop.attempt(again, TASK, RULES, propose=replay)
    assert rerun.status == "needs_you"
    attempt = loop.decide(again, rerun, RULES, "approve_once", "Grace", replay)
    assert attempt.commands == run.attempts[-1].commands and attempt.allowed
    assert np.allclose(again.tool(), World(person_at=HAND_ON_TRAY).tool())      # decided, not yet run
