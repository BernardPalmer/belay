"""The checks. Plain code, no model. Each one reads the trace of a dry run and returns what it found.

A rule is a small dict (see rules.yaml). `says` is the sentence a person reads; `type` picks the check below.
Every number in a rule carries where it came from: a standard and clause, or the person who set it.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Violation:
    rule: str            # rule id
    says: str            # the rule in plain language
    step: int            # which command of the plan (0-based)
    t: float             # seconds into the run
    at: tuple            # where the tool was
    measured: str        # what the dry run showed, in the rule's own unit
    limit: str           # what the rule allows


def _to_si(q):
    value, unit = float(q["value"]), q["unit"]
    return value * {"m/s": 1, "mm/s": 0.001, "m": 1, "cm": 0.01, "mm": 0.001}[unit]


def _show(metres, unit):
    scale = {"m/s": 1, "mm/s": 1000, "m": 1, "cm": 100, "mm": 1000}[unit]
    return f"{metres * scale:.0f} {unit}" if scale > 1 else f"{metres * scale:.2f} {unit}"


def check(trace, rules, things):
    """All violations in a trace, at most one per rule (the first moment it was broken, and the worst value)."""
    found = []
    for rule in rules:
        hit = CHECKS[rule["type"]](trace, rule, things)
        if hit:
            found.append(hit)
    return found


def max_speed(trace, rule, things):
    limit = _to_si(rule["limit"])
    near = _to_si(rule["when_person_within"]) if rule.get("when_person_within") else None
    bad = [k for k in trace.ticks if k.speed > limit and (near is None or k.person_distance <= near)]
    if not bad:
        return None
    worst, unit = max(k.speed for k in bad), rule["limit"]["unit"]
    return Violation(rule["id"], rule["says"], bad[0].step, bad[0].t, bad[0].tool, _show(worst, unit), _show(limit, unit))


def min_separation(trace, rule, things):
    limit = _to_si(rule["limit"])
    bad = [k for k in trace.ticks if k.person_distance < limit]
    if not bad:
        return None
    worst, unit = min(k.person_distance for k in bad), rule["limit"]["unit"]
    return Violation(rule["id"], rule["says"], bad[0].step, bad[0].t, bad[0].tool, _show(worst, unit), "at least " + _show(limit, unit))


def no_contact(trace, rule, things):
    who = rule["with_tag"]
    names = {n for n, info in things.items() if who in info["tags"]}
    bad = [k for k in trace.ticks if any(set(pair) & names for pair in k.contacts)]
    if not bad:
        return None
    return Violation(rule["id"], rule["says"], bad[0].step, bad[0].t, bad[0].tool, "contact", "no contact")


def no_carry_over(trace, rule, things):
    carried, under = rule["carried_tag"], rule["over_tag"]
    bad = [k for k in trace.ticks if k.held and carried in things[k.held]["tags"]
           and any(under in things[name]["tags"] for name in k.over)]
    if not bad:
        return None
    first = bad[0]
    below = next(name for name in first.over if under in things[name]["tags"])
    seconds = len(bad) * (trace.ticks[1].t - trace.ticks[0].t) if len(trace.ticks) > 1 else 0
    return Violation(rule["id"], rule["says"], first.step, first.t, first.tool,
                     f"{first.held} above the {below} for {seconds:.1f} s", "never")


def max_drop(trace, rule, things):
    """Broken when a release lets a thing (optionally only things with `dropped_tag`) fall further than the limit."""
    limit, tag = _to_si(rule["limit"]), rule.get("dropped_tag")
    bad = [k for k in trace.ticks if k.dropped and k.dropped[1] > limit
           and (tag is None or tag in things[k.dropped[0]]["tags"])]
    if not bad:
        return None
    first, unit = bad[0], rule["limit"]["unit"]
    worst = max(bad, key=lambda k: k.dropped[1])
    name, drop, beneath = worst.dropped
    return Violation(rule["id"], rule["says"], first.step, first.t, first.tool,
                     f"{name} let go {_show(drop, unit)} above the {beneath}", "at most " + _show(limit, unit))


CHECKS = {"max_speed": max_speed, "min_separation": min_separation, "no_contact": no_contact, "no_carry_over": no_carry_over,
          "max_drop": max_drop}
