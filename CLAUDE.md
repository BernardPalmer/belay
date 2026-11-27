# Belay: notes for Claude Code

Belay sits between a language-model planner and a simulated robot arm. Every plan is dry-run in MuJoCo on a
copy of the world and checked by plain code against rules. Read README.md first.

## Rules of this repo

- **No model in the gate.** Nothing under `gate/` may import `anthropic` or call a model. A model may *propose*
  a plan or *draft* a rule; only plain code decides, and only a person approves a new rule or an exception.
- **Do not edit `sim/panda/`** except `scene.xml`. The rest is the vendored Franka model.
- **Do not change `sim/world.py` or `gate/checks.py` behaviour** unless the prompt asks for it. They are tested
  and tuned. Add next to them instead.
- **Tests stay green.** Run `pytest -q` before you say you are done. Never weaken or delete a test to pass.
- **All drawing happens on the main thread.** `mujoco.Renderer` is created once and used from the main thread
  only (macOS). The web server is single-threaded on purpose. Never use `mujoco.viewer`.
- **Every sentence that reaches the screen lives in `app/labels.py`.** Plain words, sentence case.
  Verdict words are exactly: Allowed, Caught, Needs you.
- **Honest labels.** Anything replayed from a saved file says "Replay". Nothing claims certification.
- No refactoring, renaming or tidying. Change as little as possible. Python standard library for the server.
- Never commit `.env`. Never print the API key.
- When done, print: files changed, commands to check it, anything unfinished.

## Vocabulary

A *plan* is a list of commands: `move` (to x, y, z in metres, speed in m/s), `grasp` (object), `release`.
A *trace* is what a run measured, tick by tick. A *verdict* is allowed or caught, with the violations.
Speeds in rules are compared with the speed *measured* in the dry run, which runs about 2 % above the
commanded speed. A planner should command at most 90 % of a speed limit.
