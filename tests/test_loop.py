"""The loop's promises, with fake planners: no API and no key needed."""
import numpy as np
import pytest

from gate.gate import judge, load_rules
from planner import feedback, loop, planner
from sim import plans
from sim.world import World

ALL = load_rules() + [plans.HOUSE_RULE]


def fake(*makers):
    """A planner that proposes the given hand-written plans in turn, repeating the last one."""
    calls = []

    def propose(task, scene, feedback=None, previous=None):
        calls.append({"feedback": feedback, "previous": previous})
        make = makers[min(len(calls), len(makers)) - 1]
        return {"commands": make(World()), "note": make.__name__, "tokens": {"input": 10, "output": 5}}
    propose.calls = calls
    return propose


def test_caught_then_allowed():
    world = World()
    propose = fake(plans.straight, plans.behind_laptop)
    run = loop.attempt(world, "Move the coffee to the tray.", ALL, propose=propose)
    assert [a.allowed for a in run.attempts] == [False, True]
    assert run.attempts[0].violations[0]["rule"] == "no-liquids-over-electronics"
    assert run.status == "allowed"
    assert propose.calls[1]["previous"] == run.attempts[0].commands
    assert "Never carry liquids over electronics." in propose.calls[1]["feedback"]


def test_always_caught_needs_you_after_five_and_the_real_world_has_not_moved():
    world = World()
    tool, mug, clock = world.tool().copy(), world.position("mug"), world.data.time
    run = loop.attempt(world, "Move the coffee to the tray.", ALL, propose=fake(plans.straight))
    assert run.status == "needs_you" and len(run.attempts) == 5
    assert not any(a.allowed for a in run.attempts)
    assert np.allclose(world.tool(), tool) and np.allclose(world.position("mug"), mug) and world.data.time == clock
    assert world.held is None


def test_feedback_names_the_rule_and_the_laptops_box():
    world = World()
    plan = plans.straight(world)
    scene = world.describe()
    text = feedback.explain(judge(world, plan, ALL), plan, scene)
    lo, hi = scene["things"]["laptop"]["low"], scene["things"]["laptop"]["high"]
    assert '"Never carry liquids over electronics."' in text
    assert f"The laptop occupies x {lo[0]:.2f} to {hi[0]:.2f}, y {lo[1]:.2f} to {hi[1]:.2f}, up to z {hi[2]:.2f}." in text
    assert "It did not reach the robot." in text and "command 5 (move to [0.45, 0.36, 0.32])" in text


def test_feedback_for_a_plan_out_of_reach_says_stay_within_reach():
    world = World()
    plan = [{"op": "move", "to": [1.4, 0.0, 0.3], "speed": 0.5}]
    text = feedback.explain(judge(world, plan, ALL), plan, world.describe())
    assert "could not reach" in text and "Stay within reach." in text


def test_execute_refuses_a_run_that_is_not_allowed():
    world = World()
    run = loop.attempt(world, "Move the coffee to the tray.", ALL, propose=fake(plans.straight), max_attempts=1)
    with pytest.raises(loop.NotAllowed):
        loop.execute(world, run)
    assert world.data.time == 0


def test_no_commands_stops_and_needs_you():
    def gives_up(task, scene, feedback=None, previous=None):
        return {"commands": [], "note": "cannot", "tokens": {}}
    run = loop.attempt(World(), "Move the coffee to the tray.", ALL, propose=gives_up)
    assert run.status == "needs_you" and len(run.attempts) == 1


def test_a_saved_run_loads_back(tmp_path):
    world = World()
    run = loop.attempt(world, "Move the coffee to the tray.", ALL, propose=fake(plans.straight, plans.behind_laptop))
    folder = loop.save(run, root=tmp_path)
    back = loop.load_run(folder)
    assert back.status == "allowed" and back.attempts[1].commands == run.attempts[1].commands
    assert loop.load_run(run.id, root=tmp_path).id == run.id


@pytest.mark.parametrize("bad", [
    {"commands": [{"op": "jump", "to": None, "speed": None, "object": None}], "note": ""},
    {"commands": [{"op": "move", "to": [0.4, 0.1], "speed": 0.5, "object": None}], "note": ""},
    {"commands": [{"op": "move", "to": [0.4, 0.1, float("nan")], "speed": 0.5, "object": None}], "note": ""},
    {"commands": [{"op": "move", "to": [0.4, 0.1, 0.3], "speed": 1.5, "object": None}], "note": ""},
    {"commands": [{"op": "release", "to": None, "speed": None, "object": None}] * 21, "note": ""},
])
def test_the_planner_rejects_invalid_plans_in_code(bad):
    with pytest.raises(planner.InvalidPlan):
        planner.validate(bad)


def test_the_planner_keeps_only_the_fields_each_command_needs():
    commands, note = planner.validate({"note": "ok", "commands": [
        {"op": "move", "to": [0.4, 0.1, 0.3], "speed": 0.5, "object": None},
        {"op": "grasp", "to": None, "speed": None, "object": "mug"},
        {"op": "release", "to": None, "speed": None, "object": None}]})
    assert commands == [{"op": "move", "to": [0.4, 0.1, 0.3], "speed": 0.5}, {"op": "grasp", "object": "mug"},
                        {"op": "release"}] and note == "ok"
