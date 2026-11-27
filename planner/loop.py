"""The loop: the planner proposes, the gate judges, the reason goes back, until a plan is allowed or a person is needed.

Nothing in `attempt` moves the real world. Only `execute` does, and only for an allowed run.
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from gate.gate import judge
from planner import feedback, planner

RUNS = Path(__file__).resolve().parent.parent / "runs"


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


@dataclass
class Run:
    task: str
    scene: dict
    attempts: list = field(default_factory=list)
    status: str = "needs_you"       # "allowed" or "needs_you"
    id: str = ""
    rules: list = field(default_factory=list)
    person: str = "away"
    replay_of: str = ""

    @property
    def allowed_commands(self):
        return self.attempts[-1].commands if self.status == "allowed" else None


class NotAllowed(Exception):
    pass


def attempt(world, task, rules, propose=planner.propose, max_attempts=4):
    scene = world.describe()
    run = Run(task=task, scene=scene, rules=[r["id"] for r in rules])
    said, previous = None, None
    for _ in range(max_attempts):
        started = time.time()
        proposal = propose(task, scene, feedback=said, previous=previous)
        model_seconds = time.time() - started
        commands, note = proposal.get("commands") or [], proposal.get("note", "")
        tokens = proposal.get("tokens") or {"input": 0, "output": 0}
        if not commands:            # the planner says it cannot, or gave nothing valid: a person decides
            run.attempts.append(Attempt([], note, False, [], 0.0, tokens, model_seconds))
            break
        started = time.time()
        verdict = judge(world, commands, rules)
        dry = time.time() - started
        step = Attempt(commands, note, verdict.allowed, [asdict(v) for v in verdict.violations], round(dry, 3),
                       tokens, round(model_seconds, 2), verdict.note)
        run.attempts.append(step)
        if verdict.allowed:
            run.status = "allowed"
            break
        said, previous = feedback.explain(verdict, commands, scene), commands
        step.feedback = said
    return run


def execute(world, run, on_tick=None):
    """Run the allowed plan on the real world. Refuses anything else."""
    if run.status != "allowed" or not run.attempts or not run.attempts[-1].allowed:
        raise NotAllowed("only an allowed plan reaches the robot")
    return world.run(run.attempts[-1].commands, on_tick=on_tick)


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


def load_run(path_or_id, root=RUNS):
    path = Path(path_or_id)
    if not path.exists():
        path = Path(root) / str(path_or_id)
    if path.is_dir():
        path = path / "run.json"
    data = json.loads(path.read_text())
    data["attempts"] = [Attempt(**a) for a in data.get("attempts", [])]
    return Run(**data)
