"""The gate: dry-run a plan on a shadow copy of the world, check the trace, and say allowed or caught."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from gate.checks import check
from sim.world import THINGS

RULES = Path(__file__).resolve().parent / "rules.yaml"
HOUSE_RULES = Path(__file__).resolve().parent / "house_rules.yaml"     # the site's own rules, written by a person


@dataclass
class Verdict:
    allowed: bool
    violations: list = field(default_factory=list)
    trace: object = None
    note: str = ""          # set when the plan could not even be carried out (out of reach, bad command)


def load_rules(path=RULES, house=None):
    """The standard rules plus the house rules (`house` defaults to HOUSE_RULES, looked up at call time)."""
    house = HOUSE_RULES if house is None else Path(house)
    rules = yaml.safe_load(Path(path).read_text()) or []
    if house.exists():
        rules += yaml.safe_load(house.read_text()) or []
    return rules


def judge(world, plan, rules):
    """Nothing here touches the real robot: the plan runs on a copy."""
    shadow = world.clone()
    trace = shadow.run(plan)
    if not trace.completed:
        return Verdict(False, [], trace, trace.note)
    found = check(trace, rules, THINGS)
    return Verdict(not found, found, trace)
