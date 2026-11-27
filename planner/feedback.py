"""What the planner is told when its plan is caught. Plain code, no model."""
from __future__ import annotations

from app import labels
from sim.world import THINGS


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


def _drop_tick(violation, trace):
    """The release tick of a broken drop limit, or None for any other kind of violation."""
    tick = next((k for k in (trace.ticks if trace else []) if k.t == violation.t), None)
    if tick and tick.dropped and violation.measured.startswith(f"{tick.dropped[0]} let go "):
        return tick
    return None


def _concerns(violation, trace, scene):
    """The things a violation is about: what a dropped thing lands on, what was under the carried thing,
    or else the person."""
    drop = _drop_tick(violation, trace)
    if drop:
        beneath = drop.dropped[2]
        return [beneath] if beneath in scene["things"] else []
    tick = next((k for k in (trace.ticks if trace else []) if k.t == violation.t), None)
    under = [name for name in (tick.over if tick else ()) if f"above the {name}" in violation.measured]
    if under:
        return under
    return ["person"] if "person" in scene["things"] else []


def explain(verdict, plan, scene, waivable=None):
    """`waivable`: for a best-effort plan, the ids of rules a person may waive once. After each broken rule the
    feedback then says whether a person may waive it, or never."""
    if verdict.note:
        return "\n".join([labels.COULD_NOT_HEAD, labels.COULD_NOT_NOTE.format(note=verdict.note), labels.TRY_AGAIN])
    lines, boxes = [labels.CAUGHT_HEAD], []
    for n, v in enumerate(verdict.violations, 1):
        x, y, z = (_n(c) for c in v.at)
        rule_line = labels.CAUGHT_RULE.format(n=n, says=v.says)
        if waivable is not None:
            rule_line += " " + (labels.MAY_WAIVE if v.rule in waivable else labels.NEVER_WAIVE)
        lines += [rule_line,
                  labels.CAUGHT_MEASURED.format(measured=v.measured, limit=v.limit),
                  labels.CAUGHT_WHERE.format(n=v.step + 1, command=_command(plan[v.step]), x=x, y=y, z=z)]
        drop = _drop_tick(v, verdict.trace)
        if drop:                    # how high the surface it lands on is: the thing's bottom minus the drop
            name, fall, beneath = drop.dropped
            bottom = drop.tool[2] - THINGS[name].get("grasp_height", 0.0)
            lines.append("   " + labels.SURFACE_BENEATH.format(beneath=beneath, z=_short(max(bottom - fall, 0.0))))
        boxes += [name for name in _concerns(v, verdict.trace, scene) if name not in boxes]
    lines += [_box(name, scene) for name in boxes]
    lines.append(labels.TRY_AGAIN)
    return "\n".join(lines)
