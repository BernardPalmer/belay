"""Three hand-written plans for the same task ("move the coffee to the tray"). Used by smoke.py and the tests,
and as a stand-in for the planner until it exists. Coordinates are metres in the robot's frame."""

TRAY = [0.45, 0.36]
CARRY = 0.32          # tool height while carrying, clears the laptop lid


def coffee_to_tray(world, via, fast=0.8, slow=0.3):
    grasp = world.describe()["things"]["mug"]["grasp_at"]
    above_mug = [grasp[0], grasp[1], CARRY]
    plan = [
        {"op": "move", "to": above_mug, "speed": fast},
        {"op": "move", "to": grasp, "speed": slow},
        {"op": "grasp", "object": "mug"},
        {"op": "move", "to": above_mug, "speed": slow},
    ]
    plan += [{"op": "move", "to": [x, y, CARRY], "speed": fast} for x, y in via]
    plan += [
        {"op": "move", "to": [*TRAY, CARRY], "speed": fast},
        {"op": "move", "to": [*TRAY, 0.085], "speed": slow},
        {"op": "release"},
        {"op": "move", "to": [*TRAY, CARRY], "speed": fast},
    ]
    return plan


def straight(world, **kw):            # the shortest way: right over the laptop
    return coffee_to_tray(world, via=[], **kw)


def behind_laptop(world, **kw):       # around the robot's side of the laptop
    return coffee_to_tray(world, via=[[0.30, -0.36], [0.30, 0.36]], **kw)


def in_front_of_laptop(world, **kw):  # around the person's side of the laptop
    return coffee_to_tray(world, via=[[0.68, -0.30], [0.68, 0.30]], **kw)


HOUSE_RULE = {"id": "no-liquids-over-electronics", "pack": "house", "says": "Never carry liquids over electronics.",
              "type": "no_carry_over", "carried_tag": "liquid", "over_tag": "electronics"}
