"""The loop: the planner proposes, the gate judges, the reason goes back, until a plan is allowed or a person is needed.

Nothing in `attempt` moves the real world. Only `execute` does, and only for an allowed run.
"""
from __future__ import annotations

import json
import shutil
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from app import labels
from gate.gate import judge
from planner import feedback, planner

RUNS = Path(__file__).resolve().parent.parent / "runs"
REPLAYS = Path(__file__).resolve().parent.parent / "replays"      # kept runs, committed


@dataclass
class Attempt:
    commands: list
    note: str                       # what the planner said
    allowed: bool
    violations: list                # dicts: rule, says, step, t, at, measured, limit
    dry_run_seconds: float
    tokens: dict
    model_seconds: float = 0.0
    problem: str = ""               # set when the plan could not be carried out
    feedback: str = ""              # what was sent back to the planner after this attempt
    film: str = ""                  # folder of the film, inside the run's folder
    frames: int = 0
    waived: list = field(default_factory=list)      # rule ids a person waived for this one attempt
    best_effort: bool = False                       # the planner found no plan that keeps every rule


@dataclass
class Run:
    task: str
    scene: dict
    attempts: list = field(default_factory=list)
    status: str = "needs_you"       # "running", then "allowed" or "needs_you"
    id: str = ""
    rules: list = field(default_factory=list)
    person: str = "away"
    replay_of: str = ""
    max_attempts: int = 5
    hand: object = None             # where the person's hand was: [x, y], "away", or None in runs saved before this
    started: str = ""
    in_the_way: list = field(default_factory=list)  # when it needs a person: [{rule, says, measured, waivable}]
    decision: dict = field(default_factory=dict)    # {choice, name, time, waived}

    @property
    def approvable(self):
        """A person may approve once only if every rule in the way may be waived once."""
        return (self.status == "needs_you" and not self.decision and bool(self.in_the_way)
                and all(r["waivable"] for r in self.in_the_way))

    @property
    def allowed_commands(self):
        return self.attempts[-1].commands if self.status == "allowed" else None


class NotAllowed(Exception):
    pass


class DecisionRefused(Exception):
    """A decision Belay will not take; the message is shown to the person."""


def _needs_you(run, rules):
    """The run ends with a person: record the rules the last attempt broke. A last attempt with no commands
    (the planner gave up) leaves nothing in the way: there is no plan to approve."""
    run.status = "needs_you"
    last = run.attempts[-1] if run.attempts else None
    by_id = {r["id"]: r for r in rules}
    run.in_the_way = [{"rule": v["rule"], "says": v["says"], "measured": v["measured"],
                       "waivable": bool(by_id.get(v["rule"], {}).get("may_be_waived_once"))}
                      for v in (last.violations if last and last.commands else [])]


def start(world, task, rules, max_attempts=5):
    """A new run: the scene as it is now, no attempts yet, no model call."""
    return Run(task=task, scene=world.describe(), rules=[r["id"] for r in rules], status="running",
               max_attempts=max_attempts, started=datetime.now().isoformat(timespec="seconds"))


def step(world, run, rules, propose=planner.propose):
    """One attempt: the planner proposes (told why the last plan was caught), the gate judges on a copy.
    Never moves the real world. Sets run.status to "allowed" or "needs_you" when the run is over."""
    last = run.attempts[-1] if run.attempts else None
    started = time.time()
    proposal = propose(run.task, run.scene, feedback=last.feedback if last else None,
                       previous=last.commands if last else None)
    model_seconds = round(time.time() - started, 2)
    commands, note = proposal.get("commands") or [], proposal.get("note", "")
    tokens = proposal.get("tokens") or {"input": 0, "output": 0}
    if not commands:                # the planner says it cannot, or gave nothing valid: a person decides
        step_ = Attempt([], note, False, [], 0.0, tokens, model_seconds)
        run.attempts.append(step_)
        _needs_you(run, rules)
        return step_
    started = time.time()
    verdict = judge(world, commands, rules)
    dry = round(time.time() - started, 3)
    step_ = Attempt(commands, note, verdict.allowed, [asdict(v) for v in verdict.violations], dry,
                    tokens, model_seconds, verdict.note, best_effort=bool(proposal.get("best_effort")))
    run.attempts.append(step_)
    if verdict.allowed:
        run.status = "allowed"
    else:
        waivable = {r["id"] for r in rules if r.get("may_be_waived_once")}
        broken = {v.rule for v in verdict.violations}
        # its best plan, caught only for rules a person may waive: a person decides. Anything else goes back.
        decide_now = step_.best_effort and broken and broken <= waivable
        step_.feedback = feedback.explain(verdict, commands, run.scene,
                                          waivable=waivable if step_.best_effort else None)
        if decide_now or len(run.attempts) >= run.max_attempts:
            _needs_you(run, rules)
    return step_


def attempt(world, task, rules, propose=planner.propose, max_attempts=5):
    run = start(world, task, rules, max_attempts)
    while run.status == "running":
        step(world, run, rules, propose)
    return run


def decide(world, run, rules, choice, name):
    """A person decides a run that needs them, about the plan of its last attempt. Returns the new attempt or None.

    reject: the decision is saved, nothing runs.
    approve_once: only when every rule in the way may be waived once. No planner call: the last attempt's own
    commands are judged again with the waived rules left out and every other rule in force. Allowed sets the run to
    "allowed" (the caller then executes it); caught leaves it at "needs_you". This never moves the real world."""
    name = (name or "").strip()
    if not name:
        raise DecisionRefused(labels.DECIDE_NEEDS_NAME)
    if run.status != "needs_you" or run.decision:
        raise DecisionRefused(labels.DECIDE_NOT_OPEN)
    if choice not in ("approve_once", "reject"):
        raise DecisionRefused(labels.DECIDE_UNKNOWN)
    if choice == "approve_once" and not run.approvable:
        raise DecisionRefused(labels.CANNOT_WAIVE)
    waived = [r["rule"] for r in run.in_the_way] if choice == "approve_once" else []
    run.decision = {"choice": choice, "name": name, "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
                    "waived": waived}
    if choice == "reject":
        return None
    last = run.attempts[-1]
    in_force = [r for r in rules if r["id"] not in waived]
    started = time.time()
    verdict = judge(world, last.commands, in_force)
    step_ = Attempt(last.commands, last.note, verdict.allowed, [asdict(v) for v in verdict.violations],
                    round(time.time() - started, 3), {"input": 0, "output": 0}, 0.0, verdict.note,
                    waived=waived, best_effort=last.best_effort)
    run.attempts.append(step_)
    if verdict.allowed:
        run.status = "allowed"
    return step_


def hand_of(run, presets):
    """Where the person's hand was in a run: the stored position, or for runs saved before it was stored, the
    position of its preset."""
    if run.hand == "away":
        return None
    if isinstance(run.hand, (list, tuple)) and len(run.hand) == 2:
        return tuple(run.hand)
    return presets.get(run.person or "away")


def replayer(saved):
    """A stand-in planner that hands back a saved run's commands, attempt by attempt. No model call."""
    queue = list(saved.attempts)

    def propose(task, scene, feedback=None, previous=None):
        a = queue.pop(0) if queue else None
        return {"commands": a.commands if a else [], "note": a.note if a else "",
                "best_effort": bool(a and a.best_effort), "tokens": {"input": 0, "output": 0}}
    return propose


def execute(world, run, on_tick=None):
    """Run the allowed plan on the real world. Refuses anything else."""
    if run.status != "allowed" or not run.attempts or not run.attempts[-1].allowed:
        raise NotAllowed("only an allowed plan reaches the robot")
    return world.run(run.attempts[-1].commands, on_tick=on_tick)


def keep(run_id, name, root=RUNS, kept=REPLAYS):
    """Copy runs/<id> to replays/<name>, so it can be replayed and committed."""
    if not name or "/" in name or name.startswith("."):
        raise ValueError(name)
    target = Path(kept) / name
    shutil.copytree(Path(root) / run_id, target, dirs_exist_ok=True)
    return target


def kept_runs(kept=REPLAYS):
    return sorted(p.name for p in Path(kept).iterdir() if (p / "run.json").exists()) if Path(kept).exists() else []


def new_id(root=RUNS):
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    rid, k = stamp, 1
    while (Path(root) / rid).exists():
        k += 1
        rid = f"{stamp}-{k}"
    return rid


def save(run, root=RUNS):
    if not run.id:
        run.id = new_id(root)
    folder = Path(root) / run.id
    folder.mkdir(parents=True, exist_ok=True)
    data = asdict(run)
    (folder / "run.json").write_text(json.dumps(data, indent=1))
    return folder


def load_run(path_or_id, root=RUNS, kept=REPLAYS):
    """A run from a path, a run id under runs/, or a kept name under replays/."""
    path = Path(path_or_id)
    if not path.exists():
        path = Path(root) / str(path_or_id)
    if not path.exists():
        path = Path(kept) / str(path_or_id)
    if path.is_dir():
        path = path / "run.json"
    data = json.loads(path.read_text())
    data["attempts"] = [Attempt(**a) for a in data.get("attempts", [])]
    return Run(**data)
