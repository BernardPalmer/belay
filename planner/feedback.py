"""What the planner is told when its plan is caught. Plain code, no model."""
from __future__ import annotations

from app import labels


def _n(v, places=2):
    s = f"{float(v):.{places}f}"
    return "0." + "0" * places if s == "-0." + "0" * places else s


def _short(v):
    return f"{round(float(v), 3):g}"


def _command(cmd):
    if cmd.get("op") == "move":
        x, y, z = (_short(v) for v in cmd["to"])
        return labels.COMMAND_MOVE.format(x=x, y=y, z=z)
    if cmd.get("op") == "grasp":
        return labels.COMMAND_GRASP.format(object=cmd.get("object"))
    return labels.COMMAND_RELEASE


def _box(name, scene):
    thing = scene["things"][name]
    lo, hi = thing["low"], thing["high"]
    return labels.THING_BOX.format(name=name, x0=_n(lo[0]), x1=_n(hi[0]), y0=_n(lo[1]), y1=_n(hi[1]), z1=_n(hi[2]))


def _concerns(violation, trace, scene):
    """The things a violation is about: what was under the carried thing, or else the person."""
    tick = next((k for k in (trace.ticks if trace else []) if k.t == violation.t), None)
    under = [name for name in (tick.over if tick else ()) if f"above the {name}" in violation.measured]
    if under:
        return under
    return ["person"] if "person" in scene["things"] else []


def explain(verdict, plan, scene):
    if verdict.note:
        return "\n".join([labels.COULD_NOT_HEAD, labels.COULD_NOT_NOTE.format(note=verdict.note), labels.TRY_AGAIN])
    lines, boxes = [labels.CAUGHT_HEAD], []
    for n, v in enumerate(verdict.violations, 1):
        x, y, z = (_n(c) for c in v.at)
        lines += [labels.CAUGHT_RULE.format(n=n, says=v.says),
                  labels.CAUGHT_MEASURED.format(measured=v.measured, limit=v.limit),
                  labels.CAUGHT_WHERE.format(n=v.step + 1, command=_command(plan[v.step]), x=x, y=y, z=z)]
        boxes += [name for name in _concerns(v, verdict.trace, scene) if name not in boxes]
    lines += [_box(name, scene) for name in boxes]
    lines.append(labels.TRY_AGAIN)
    return "\n".join(lines)
