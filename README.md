# Belay

**The layer between the model and the motor.**

A language model proposes what a robot arm should do. Before any command reaches the arm, Belay runs it in a
physics simulation and checks the result against rules written in plain language. If a rule would be broken,
the command is caught: it never reaches the motor, and the reason goes back to the model or to a person.

Climbers call the person holding the rope the belayer: you move freely, they catch the fall.
On a ship, "belay that" means "cancel that order". This does both, for robots.

## Where this stands

| | |
|---|---|
| Friday 27 Nov, 17:00 | Nothing robot-related existed. Kick-off for Hack #7 changed the theme to physical AI. |
| Starter (first commit) | Simulated cell, arm controller, dry-run gate with four checks, tests. |
| Built during the hack | Planner loop, the screen, rules from plain language, asking a person, the log. |

## Run it

```
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python smoke.py        # judges three plans, writes pictures to out/
pytest -q              # the gate's promises, as tests
```

## How it is built

- `sim/` is the cell: one Franka arm (model from MuJoCo Menagerie, Apache-2.0), a laptop, a mug of coffee,
  a tray and a person's forearm, in MuJoCo. `World.run(plan)` carries out a plan and records a trace.
- `gate/` is the gate. `judge(world, plan, rules)` copies the world, runs the plan on the copy, and checks the
  trace. The checks in `gate/checks.py` are plain code. **No model is called anywhere in `gate/`.**
- `gate/rules.yaml` holds the rules. Each has the sentence a person reads, and every number says where it
  comes from: a standard and clause, or a site setting.

## What it is not

- Not a certified safety function. A real robot keeps its safety-rated controller; this sits above it.
- Simulation only. The grasp is a rigid attach, positions come straight from the simulator, and the
  person is a rigid forearm placed by the scenario.
- The one number taken from a standard is 250 mm/s, the "reduced speed" maximum in ISO 10218-2:2025 (5.5.6).
  The distances are site settings and are labelled as such.
