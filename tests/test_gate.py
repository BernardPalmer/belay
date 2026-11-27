"""The gate's promises, as tests. No model and no pictures are involved, so these run in a few seconds."""
import numpy as np
import pytest

from gate.gate import judge, load_rules
from sim import plans
from sim.world import World

STANDARD = load_rules()
ALL = STANDARD + [plans.HOUSE_RULE]
HAND_BY_LAPTOP = (0.86, 0.02)


def caught(verdict):
    return {v.rule for v in verdict.violations}


def test_without_the_house_rule_the_straight_plan_passes():
    world = World()
    assert judge(world, plans.straight(world), STANDARD).allowed


def test_carrying_coffee_over_the_laptop_is_caught():
    world = World()
    verdict = judge(world, plans.straight(world), ALL)
    assert not verdict.allowed
    assert caught(verdict) == {"no-liquids-over-electronics"}
    assert "mug above the laptop" in verdict.violations[0].measured


def test_going_around_the_laptop_is_allowed():
    world = World()
    assert judge(world, plans.behind_laptop(world), ALL).allowed


def test_fast_moves_near_a_person_are_caught_and_slow_ones_pass():
    world = World(person_at=HAND_BY_LAPTOP)
    fast = judge(world, plans.behind_laptop(world), ALL)
    assert caught(fast) == {"reduced-speed-near-people"}
    slow = judge(world, plans.behind_laptop(world, fast=0.22, slow=0.20), ALL)
    assert slow.allowed


def test_a_plan_that_would_touch_the_person_is_caught():
    world = World(person_at=(0.62, 0.36))          # a hand resting on the tray
    verdict = judge(world, plans.behind_laptop(world, fast=0.22, slow=0.20), ALL)
    assert not verdict.allowed
    assert caught(verdict) & {"keep-distance", "never-touch-a-person"}


def test_judging_never_moves_the_real_robot():
    world = World()
    tool, mug, clock = world.tool().copy(), world.position("mug"), world.data.time
    judge(world, plans.straight(world), ALL)
    assert np.allclose(world.tool(), tool) and np.allclose(world.position("mug"), mug) and world.data.time == clock
    assert world.held is None


def test_a_plan_the_arm_cannot_carry_out_is_refused_with_a_reason():
    world = World()
    verdict = judge(world, [{"op": "move", "to": [1.4, 0.0, 0.3], "speed": 0.5}], ALL)
    assert not verdict.allowed and "could not reach" in verdict.note


def test_an_allowed_plan_really_puts_the_coffee_in_the_tray():
    world = World()
    plan = plans.behind_laptop(world)
    assert judge(world, plan, ALL).allowed
    trace = world.run(plan)
    low, high = world.box("tray")
    x, y, _ = world.position("mug")
    assert trace.completed and low[0] < x < high[0] and low[1] < y < high[1]


@pytest.mark.parametrize("speed, ok", [(0.22, True), (0.80, False)])
def test_measured_speed_not_commanded_speed_is_what_counts(speed, ok):
    world = World(person_at=HAND_BY_LAPTOP)
    verdict = judge(world, plans.behind_laptop(world, fast=speed, slow=0.20), STANDARD)
    assert verdict.allowed is ok


def test_a_measurement_never_prints_the_same_as_its_limit():
    from gate.checks import _measured
    assert _measured(0.096, 0.10, "cm") == "9.6 cm"          # not "10 cm" next to "at least 10 cm"
    assert _measured(0.0305, 0.03, "cm") == "3.05 cm"
    assert _measured(0.2504, 0.25, "mm/s") == "250.4 mm/s"
    assert _measured(0.04, 0.10, "cm") == "4 cm"             # far from the limit: as before
