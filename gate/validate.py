"""Validate a drafted rule in plain code, and say what it will check. No model.

A model may draft a rule from a sentence; this decides whether the draft is well formed, and above all whether
every number in it was written in the sentence. Belay does not guess numbers.
"""
from __future__ import annotations

import math
import re

from app import labels

SPEED_UNITS = ("m/s", "mm/s")
DISTANCE_UNITS = ("m", "cm", "mm")
# per check type: the fields it needs, the fields it may have, and what kind of quantity each quantity field is
TYPES = {
    "max_speed": {"needs": {"limit"}, "may": {"when_person_within"},
                  "kind": {"limit": SPEED_UNITS, "when_person_within": DISTANCE_UNITS}},
    "min_separation": {"needs": {"limit"}, "may": set(), "kind": {"limit": DISTANCE_UNITS}},
    "no_contact": {"needs": {"with_tag"}, "may": set(), "kind": {}},
    "no_carry_over": {"needs": {"carried_tag", "over_tag"}, "may": set(), "kind": {}},
    "max_drop": {"needs": {"limit"}, "may": {"dropped_tag"}, "kind": {"limit": DISTANCE_UNITS}},
}
TAG_FIELDS = ("with_tag", "carried_tag", "over_tag", "dropped_tag")
META = {"id", "pack", "says", "set_by", "set_at"}      # added on approval, not part of the check
# a number followed by a unit, as a person writes it: "250 mm/s", "0.25 m/s", "10cm", "1,5 m"
WRITTEN = re.compile(r"(\d+(?:[.,]\d+)?)\s*(mm/s|m/s|cm|mm|m)(?![A-Za-z/])")


def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def numbers_in(sentence):
    """Every (value, unit) the sentence writes."""
    return {(float(n.replace(",", ".")), unit) for n, unit in WRITTEN.findall(sentence)}


def show(q):
    return f"{q['value']:g} {q['unit']}"


def validate(rule, sentence, vocabulary):
    """A list of problems, in plain words. Empty when the draft is fine."""
    kind = TYPES.get(rule.get("type"))
    if kind is None:
        return [labels.PROBLEM_TYPE.format(type=rule.get("type"))]
    problems = []
    fields = set(rule) - {"type"} - META
    problems += [labels.PROBLEM_MISSING.format(field=f) for f in sorted(kind["needs"] - fields)]
    problems += [labels.PROBLEM_EXTRA.format(field=f) for f in sorted(fields - kind["needs"] - kind["may"])]
    written = numbers_in(sentence)
    for field, units in kind["kind"].items():
        q = rule.get(field)
        if q is None:
            continue
        if not isinstance(q, dict) or not _number(q.get("value")) or q.get("value") <= 0 or "unit" not in q:
            problems.append(labels.PROBLEM_QUANTITY.format(field=field))
            continue
        if q["unit"] not in units:
            problems.append(labels.PROBLEM_UNIT.format(
                field=field, kind=labels.SPEED_KIND if units == SPEED_UNITS else labels.DISTANCE_KIND,
                units=", ".join(units)))
            continue
        if (float(q["value"]), q["unit"]) not in written:
            problems.append(labels.PROBLEM_NUMBER.format(value=f"{q['value']:g}", unit=q["unit"]))
    for field in TAG_FIELDS:
        if field in rule and rule[field] not in vocabulary:
            problems.append(labels.PROBLEM_TAG.format(tag=rule[field], known=", ".join(sorted(vocabulary))))
    return problems


def describe(rule):
    """One plain sentence, built from the fields, saying what the gate will check."""
    t = rule["type"]
    if t == "max_speed":
        if rule.get("when_person_within"):
            return labels.DESCRIBE_SPEED_NEAR.format(limit=show(rule["limit"]), near=show(rule["when_person_within"]))
        return labels.DESCRIBE_SPEED.format(limit=show(rule["limit"]))
    if t == "min_separation":
        return labels.DESCRIBE_SEPARATION.format(limit=show(rule["limit"]))
    if t == "no_contact":
        if rule["with_tag"] == "person":
            return labels.DESCRIBE_CONTACT_PERSON
        return labels.DESCRIBE_CONTACT.format(tag=rule["with_tag"])
    if t == "max_drop":
        if rule.get("dropped_tag"):
            return labels.DESCRIBE_DROP_TAG.format(tag=rule["dropped_tag"], limit=show(rule["limit"]))
        return labels.DESCRIBE_DROP.format(limit=show(rule["limit"]))
    return labels.DESCRIBE_CARRY.format(carried=rule["carried_tag"], over=rule["over_tag"])
