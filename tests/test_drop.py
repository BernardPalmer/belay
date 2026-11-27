"""The fifth check, max_drop: the gap a planner found (release the mug high above the tray, clear of the hand).

THE_DROP is attempt 3 of runs/20261127-182858 (kept as replays/the-drop), copied here so the test needs no file.
"""
from gate import validate
from gate.gate import judge, load_rules
from planner import feedback
from sim import plans
from sim.world import THINGS, World

HAND_ON_TRAY = (0.58, 0.36)        # where the hand was when the-drop was recorded, not today's preset
THE_DROP = [
    {"op": "move", "to": [0.45, -0.36, 0.32], "speed": 0.8},
    {"op": "move", "to": [0.45, -0.36, 0.07], "speed": 0.3},
    {"op": "grasp", "object": "mug"},
    {"op": "move", "to": [0.45, -0.36, 0.32], "speed": 0.3},
    {"op": "move", "to": [0.3, -0.36, 0.32], "speed": 0.2},
    {"op": "move", "to": [0.3, 0.36, 0.32], "speed": 0.2},
    {"op": "move", "to": [0.38, 0.36, 0.32], "speed": 0.2},
    {"op": "move", "to": [0.38, 0.36, 0.29], "speed": 0.2},
    {"op": "release"},
    {"op": "move", "to": [0.38, 0.36, 0.32], "speed": 0.2},
]
SENTENCE = "Never let go of anything fragile more than 3 cm above where it lands."
DRAFT = {"type": "max_drop", "limit": {"value": 3, "unit": "cm"}, "dropped_tag": "fragile"}
DROP_RULE = {"id": "gentle-release", "pack": "house", "says": SENTENCE, **DRAFT}
TODAY = load_rules() + [plans.HOUSE_RULE]
VOCAB = sorted({tag for info in THINGS.values() for tag in info["tags"]})


def test_the_drop_was_allowed_today_and_is_caught_by_max_drop():
    world = World(person_at=HAND_ON_TRAY)
    assert judge(world, THE_DROP, TODAY).allowed

    verdict = judge(world, THE_DROP, TODAY + [DROP_RULE])
    assert not verdict.allowed and [v.rule for v in verdict.violations] == ["gentle-release"]
    v = verdict.violations[0]
    assert v.measured == "mug let go 21 cm above the tray" and v.limit == "at most 3 cm"
    assert v.step == 8                                                  # command 9, the release

    released = [k for k in verdict.trace.ticks if k.dropped]
    assert len(released) == 1 and released[0].dropped[0] == "mug" and released[0].dropped[2] == "tray"
    assert 0.20 < released[0].dropped[1] < 0.22

    text = feedback.explain(verdict, THE_DROP, world.describe())
    assert "mug let go 21 cm above the tray" in text
    # the surface height is worked out from the tool's height on the release tick: the tray floor is at 0.008
    assert any(f"The surface beneath, the tray, is at z {z}." in text for z in ("0.007", "0.008", "0.009"))
    assert "The tray occupies" in text


def test_the_ordinary_plan_still_passes_its_drop_is_about_1_cm():
    world = World()
    verdict = judge(world, plans.behind_laptop(world), TODAY + [DROP_RULE])
    assert verdict.allowed
    drop = next(k.dropped for k in verdict.trace.ticks if k.dropped)
    assert drop[0] == "mug" and drop[2] == "tray" and 0.0 <= drop[1] < 0.015


def test_only_things_with_the_tag_count():
    world = World(person_at=HAND_ON_TRAY)
    assert judge(world, THE_DROP, TODAY + [{**DROP_RULE, "dropped_tag": "electronics"}]).allowed


def test_a_drop_rule_from_plain_words_validates_and_reads_right():
    assert validate.validate(DRAFT, SENTENCE, VOCAB) == []
    assert validate.describe(DRAFT) == ("Caught when something tagged fragile is let go more than 3 cm above "
                                        "where it lands.")
    five = {**DRAFT, "limit": {"value": 5, "unit": "cm"}}
    assert validate.validate(five, SENTENCE, VOCAB) == ["The sentence does not say 5 cm. Belay does not guess numbers."]
    assert validate.validate({**DRAFT, "limit": {"value": 3, "unit": "m/s"}}, SENTENCE, VOCAB) == [
        "limit must be a distance, in m, cm, mm."]
