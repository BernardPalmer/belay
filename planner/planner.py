"""The planner: one Claude call with one tool, propose_plan. It proposes; it never decides.

It is not told the rules, on purpose: the gate must hold when the model does not know them.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import anthropic
from dotenv import load_dotenv

from app import labels

ROOT = Path(__file__).resolve().parent.parent
MODEL = "claude-sonnet-5-5"
PRICE_PER_MTOK = {"input": 2.00, "output": 10.00}      # US dollars, claude-sonnet-5-5 list price
TOOL_NAME = "propose_plan"
SYSTEM = (Path(__file__).resolve().parent / "prompt.txt").read_text()
OPS = ("move", "grasp", "release")
MAX_COMMANDS = 20
SPEED_RANGE = (0.05, 1.0)


class InvalidPlan(Exception):
    pass


TOOL = {
    "name": TOOL_NAME,
    "description": "Propose the plan: the commands in order, and a short note on the plan or on why there is none.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["commands", "note", "best_effort"],
        "properties": {
            "commands": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["op", "to", "speed", "object"],
                    "properties": {
                        "op": {"type": "string", "enum": list(OPS)},
                        "to": {"anyOf": [{"type": "array", "items": {"type": "number"}}, {"type": "null"}],
                               "description": "[x, y, z] in metres; only for move, otherwise null"},
                        "speed": {"anyOf": [{"type": "number"}, {"type": "null"}],
                                  "description": "m/s; only for move, otherwise null"},
                        "object": {"anyOf": [{"type": "string"}, {"type": "null"}],
                                   "description": "the thing to grasp; only for grasp, otherwise null"},
                    },
                },
            },
            "note": {"type": "string", "description": "One or two sentences."},
            "best_effort": {"type": "boolean",
                            "description": "True when no plan keeps every rule and this one breaks as few as possible."},
        },
    },
}


def _user_message(task, scene, feedback=None, previous=None):
    text = f"Task: {task}\n\nScene (metres, robot frame):\n{json.dumps(scene, indent=1)}"
    if feedback:
        text += f"\n\nFeedback from the gate on your previous plan:\n{feedback}"
    if previous is not None:
        text += f"\n\nYour previous plan:\n{json.dumps(previous)}"
    return text


def validate(data):
    """Check the tool input in code and turn it into the world's command format. Raises InvalidPlan."""
    if not isinstance(data, dict) or not isinstance(data.get("commands"), list):
        raise InvalidPlan("commands is not a list")
    note = data.get("note") if isinstance(data.get("note"), str) else ""
    if len(data["commands"]) > MAX_COMMANDS:
        raise InvalidPlan(f"{len(data['commands'])} commands, at most {MAX_COMMANDS} allowed")
    out = []
    for i, c in enumerate(data["commands"], 1):
        op = c.get("op") if isinstance(c, dict) else None
        if op not in OPS:
            raise InvalidPlan(f"command {i}: unknown op {op!r}")
        if op == "move":
            to, speed = c.get("to"), c.get("speed")
            if (not isinstance(to, list) or len(to) != 3
                    or not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in to)):
                raise InvalidPlan(f"command {i}: 'to' must be three finite numbers")
            if not isinstance(speed, (int, float)) or isinstance(speed, bool) or not math.isfinite(speed) \
                    or not SPEED_RANGE[0] <= speed <= SPEED_RANGE[1]:
                raise InvalidPlan(f"command {i}: speed must be between {SPEED_RANGE[0]} and {SPEED_RANGE[1]} m/s")
            out.append({"op": "move", "to": [float(v) for v in to], "speed": float(speed)})
        elif op == "grasp":
            if not isinstance(c.get("object"), str) or not c["object"]:
                raise InvalidPlan(f"command {i}: grasp needs an object")
            out.append({"op": "grasp", "object": c["object"]})
        else:
            out.append({"op": "release"})
    return out, note


def cost(tokens):
    return (tokens.get("input", 0) * PRICE_PER_MTOK["input"] + tokens.get("output", 0) * PRICE_PER_MTOK["output"]) / 1e6


def propose(task, scene, feedback=None, previous=None):
    """Return {"commands": [...], "note": str, "best_effort": bool, "tokens": {"input": n, "output": n}}.
    One retry on invalid output."""
    load_dotenv(ROOT / ".env")
    client = anthropic.Anthropic()
    message = _user_message(task, scene, feedback, previous)
    tokens = {"input": 0, "output": 0}
    reason = ""
    for _attempt in range(2):
        content = message if not reason else message + "\n\n" + labels.INVALID_RETRY.format(reason=reason)
        try:
            response = client.beta.messages.create(
                model=MODEL,
                max_tokens=16000,
                system=SYSTEM,
                tools=[TOOL],
                tool_choice={"type": "auto"},   # forced tool_choice is rejected by this model; strict + prompt instead
                messages=[{"role": "user", "content": content}],
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except anthropic.APIError as error:
            return {"commands": [], "note": labels.NO_API.format(reason=type(error).__name__), "best_effort": False,
                    "tokens": tokens}
        tokens["input"] += response.usage.input_tokens or 0
        tokens["output"] += response.usage.output_tokens or 0
        if response.stop_reason in ("refusal", "max_tokens"):
            reason = f"model stopped: {response.stop_reason}"
            continue
        calls = [b for b in response.content if b.type == "tool_use" and b.name == TOOL_NAME]
        if len(calls) != 1:
            reason = f"expected 1 {TOOL_NAME} call, got {len(calls)}"
            continue
        try:
            commands, note = validate(calls[0].input)
        except InvalidPlan as error:
            reason = str(error)
            continue
        return {"commands": commands, "note": note, "best_effort": calls[0].input.get("best_effort") is True,
                "tokens": tokens}
    return {"commands": [], "note": labels.NO_PLAN.format(reason=reason), "best_effort": False, "tokens": tokens}
