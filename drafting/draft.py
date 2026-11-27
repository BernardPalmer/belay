"""Draft a rule from one sentence. One Claude call with two tools: propose_rule and cannot_express.

The model only drafts. gate/validate.py checks the draft in plain code, and a person approves it on the screen
before the gate uses it. Besides planner/, this is the only place that may call a model.
"""
from __future__ import annotations

from pathlib import Path

import anthropic
from dotenv import load_dotenv

from app import labels

ROOT = Path(__file__).resolve().parent.parent
MODEL = "claude-sonnet-5-5"
SYSTEM = (Path(__file__).resolve().parent / "prompt.txt").read_text()
TYPES = ["max_speed", "min_separation", "no_contact", "no_carry_over", "max_drop"]
SPEED_UNITS, DISTANCE_UNITS = ["m/s", "mm/s"], ["m", "cm", "mm"]
FIELDS = ("limit", "when_person_within", "with_tag", "carried_tag", "over_tag", "dropped_tag")


def _tools(vocabulary):
    tag = {"anyOf": [{"type": "string", "enum": sorted(vocabulary)}, {"type": "null"}]}
    quantity = {"anyOf": [{"type": "object", "additionalProperties": False, "required": ["value", "unit"],
                           "properties": {"value": {"type": "number"},
                                          "unit": {"type": "string", "enum": SPEED_UNITS + DISTANCE_UNITS}}},
                          {"type": "null"}]}
    return [
        {"name": "propose_rule",
         "description": "Draft the rule as one of the five checks. Fields the check does not use are null.",
         "strict": True,
         "input_schema": {"type": "object", "additionalProperties": False, "required": ["type", *FIELDS],
                          "properties": {"type": {"type": "string", "enum": TYPES}, "limit": quantity,
                                         "when_person_within": quantity, "with_tag": tag, "carried_tag": tag,
                                         "over_tag": tag, "dropped_tag": tag}}},
        {"name": "cannot_express",
         "description": "The sentence cannot be checked as written: a number is missing, or no check fits.",
         "strict": True,
         "input_schema": {"type": "object", "additionalProperties": False, "required": ["reason"],
                          "properties": {"reason": {"type": "string"}}}},
    ]


def draft(sentence, vocabulary):
    """Return {"rule": {...}} or {"refusal": "..."}, each with "tokens". The rule holds only the check's fields."""
    load_dotenv(ROOT / ".env")
    client = anthropic.Anthropic()
    tokens = {"input": 0, "output": 0}
    request = dict(
        model=MODEL,
        max_tokens=16000,
        system=SYSTEM,
        tools=_tools(vocabulary),
        tool_choice={"type": "auto"},   # forced tool_choice is rejected by this model; strict + prompt instead
        messages=[{"role": "user", "content": f"Vocabulary of tags: {', '.join(sorted(vocabulary))}\n\n"
                                              f"Sentence: {sentence}"}],
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    reason = ""
    for _attempt in range(2):
        try:
            response = client.beta.messages.create(**request)
        except anthropic.APIError as error:
            return {"refusal": labels.DRAFTER_UNREACHABLE.format(reason=type(error).__name__), "tokens": tokens}
        tokens["input"] += response.usage.input_tokens or 0
        tokens["output"] += response.usage.output_tokens or 0
        if response.stop_reason in ("refusal", "max_tokens"):
            reason = f"model stopped: {response.stop_reason}"
            continue
        calls = [b for b in response.content if b.type == "tool_use" and b.name in ("propose_rule", "cannot_express")]
        if len(calls) != 1:
            reason = f"expected one tool call, got {len(calls)}"
            continue
        data = calls[0].input
        if calls[0].name == "cannot_express":
            return {"refusal": str(data.get("reason", "")), "tokens": tokens}
        rule = {"type": data.get("type")}
        rule.update({k: data[k] for k in FIELDS if data.get(k) is not None})
        return {"rule": rule, "tokens": tokens}
    return {"refusal": labels.DRAFTER_NO_ANSWER.format(reason=reason), "tokens": tokens}
