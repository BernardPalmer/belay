"""Give the planner a task, let the gate judge every plan, and run the first allowed one.

    python run_task.py "Move the coffee to the tray." [--house-rule] [--person away|laptop|tray] [--replay <run>]
    python run_task.py --keep <run id> <name>        copies runs/<id> to replays/<name>, to replay and commit
"""
import argparse

from app import labels
from film import allowed_film, caught_film, still
from gate.gate import load_rules
from planner import loop, planner
from sim import plans
from sim.render import GREEN, RED, Camera
from sim.world import World

PERSON = {"away": None, "laptop": (0.86, 0.02), "tray": (0.56, 0.36)}


def same_check(a, b):
    """Two rules that check the same thing: same type and same tags (the id and wording may differ)."""
    tags = ("with_tag", "carried_tag", "over_tag")
    return a.get("type") == b.get("type") and all(a.get(t) == b.get(t) for t in tags)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("task", nargs="?")
    ap.add_argument("--house-rule", action="store_true")
    ap.add_argument("--person", choices=list(PERSON), default=None)
    ap.add_argument("--replay")
    ap.add_argument("--keep", nargs=2, metavar=("RUN_ID", "NAME"))
    args = ap.parse_args()
    if args.keep:
        print(labels.KEPT.format(folder=loop.keep(*args.keep)))
        return
    if not args.task:
        ap.error("the task is required")

    rules = load_rules()
    if args.house_rule and not any(same_check(r, plans.HOUSE_RULE) for r in rules):
        rules.append(plans.HOUSE_RULE)
    saved = loop.load_run(args.replay) if args.replay else None
    if saved is not None and args.person is None:      # a replay puts the hand where it was when the run was saved
        person, hand = saved.person or "away", loop.hand_of(saved, PERSON)
    else:
        person = args.person or "away"
        hand = PERSON[person]
    world = World(person_at=hand)
    camera = Camera(world.model)

    packs = {}
    for r in rules:
        packs[r.get("pack", "site")] = packs.get(r.get("pack", "site"), 0) + 1
    print(labels.TASK.format(task=args.task))
    print(labels.RULES.format(n=len(rules), packs=", ".join(f"{n} {p}" for p, n in packs.items())))
    print(labels.PERSON_AWAY if hand is None else labels.PERSON.format(
        where=labels.PERSON_WHERE_AT.format(where=labels.PERSON_WHERE.get(person, person), x=hand[0], y=hand[1])))

    propose, source = planner.propose, ""
    if saved is not None:
        source = args.replay
        propose = loop.replayer(saved)
        print(labels.REPLAY_HEAD.format(source=source))
    print()

    run = loop.attempt(world, args.task, rules, propose=propose)
    run.person, run.replay_of = person, source
    run.hand = list(hand) if hand else "away"
    folder = loop.save(run)

    for n, a in enumerate(run.attempts, 1):
        word = labels.VERDICT["allowed" if a.allowed else "caught" if a.commands else "needs_you"].upper()
        if args.replay:
            print(labels.ATTEMPT_REPLAY.format(n=n, verdict=word, dry=a.dry_run_seconds))
        else:
            print(labels.ATTEMPT.format(n=n, verdict=word, dry=a.dry_run_seconds, model=a.model_seconds,
                                        inp=a.tokens.get("input", 0), out=a.tokens.get("output", 0)))
        if a.note:
            print(labels.PLANNER_NOTE.format(note=a.note))
        if not a.commands:
            print(labels.NO_COMMANDS)
        if a.problem:
            print(labels.PROBLEM_LINE.format(note=a.problem))
        for v in a.violations:
            print(labels.RULE_LINE.format(says=v["says"]))
            print(labels.MEASURED_LINE.format(measured=v["measured"], limit=v["limit"], step=v["step"] + 1, t=v["t"]))
        if a.commands and not a.allowed:
            trace = world.clone().run(a.commands)
            still(world, trace, RED, camera, folder / f"attempt-{n}-caught.jpg")
            if a.violations:
                caught_film(world, a.commands, a.violations[0], camera, folder / f"attempt-{n}-film")

    print()
    if run.status == "allowed":
        _, trace = allowed_film(world, run, camera, folder / "allowed-film")
        still(world, trace, GREEN, camera, folder / "allowed.jpg")
        x, y, _ = world.position("mug")
        tx, ty, _ = world.position("tray")
        result = labels.OUTCOME_DONE if trace.completed else trace.note
        print(labels.OUTCOME_ALLOWED.format(verdict=labels.VERDICT["allowed"].upper(), result=result,
                                            x=x, y=y, tx=tx, ty=ty))
    else:
        print(labels.OUTCOME_NEEDS_YOU.format(verdict=labels.VERDICT["needs_you"].upper(), n=len(run.attempts)))
        for r in run.in_the_way:
            print(labels.IN_THE_WAY_LINE.format(says=r["says"], measured=r.get("measured", ""),
                                                waivable=labels.IN_THE_WAY_WAIVABLE if r["waivable"] else ""))

    if args.replay:
        print(labels.TOTALS_REPLAY.format(source=source))
    else:
        tokens = {"input": sum(a.tokens.get("input", 0) for a in run.attempts),
                  "output": sum(a.tokens.get("output", 0) for a in run.attempts)}
        print(labels.TOTALS.format(model=sum(a.model_seconds for a in run.attempts), calls=len(run.attempts),
                                   inp=tokens["input"], out=tokens["output"], cost=planner.cost(tokens)))
    print(labels.WROTE.format(folder=folder))


if __name__ == "__main__":
    main()
