"""Films and stills of a run. Main thread only: one Camera, made by the caller, used here and nowhere else."""
from __future__ import annotations

from pathlib import Path

from PIL import Image

from planner import loop
from sim.render import GREEN, RED

EVERY = 8                      # one picture every 8th control tick: 12.5 pictures per simulated second


class _Stop(Exception):
    pass


def carried_path(trace):
    return [tick.tool for tick in trace.ticks if tick.held]


def _recorder(camera, folder, paths, until=None):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    count = {"ticks": 0, "frames": 0}

    def on_tick(w, tick):
        count["ticks"] += 1
        last = until is not None and tick.t >= until       # the moment the rule was first broken: always a frame
        if count["ticks"] % EVERY == 1 or last:
            count["frames"] += 1
            Image.fromarray(camera.frame(w, paths=paths)).save(folder / f"{count['frames']:04d}.jpg", quality=82)
        if last:
            raise _Stop

    return on_tick, count


def _t(violation):
    if violation is None:          # a plan that could not be carried out: film it to where it stopped
        return None
    return violation["t"] if isinstance(violation, dict) else violation.t


def caught_film(world, commands, violation, camera, folder):
    """The caught plan on a copy of the world, up to the moment it first broke the rule. Path in red."""
    path = carried_path(world.clone().run(commands))
    on_tick, count = _recorder(camera, folder, [(path, RED)], until=_t(violation))
    try:
        world.clone().run(commands, on_tick=on_tick)
    except _Stop:
        pass
    return count["frames"]


def allowed_film(world, run, camera, folder):
    """The allowed plan on the REAL world, path in green. Goes through loop.execute, so only an allowed run moves.
    Returns (frame count, trace)."""
    path = carried_path(world.clone().run(run.allowed_commands or []))
    on_tick, count = _recorder(camera, folder, [(path, GREEN)])
    trace = loop.execute(world, run, on_tick=on_tick)
    return count["frames"], trace


def film_last_attempt(world, run, camera, folder):
    """Film the newest attempt of a run into <folder>/attempt-<n>/. A caught plan is filmed on a copy, up to the
    first broken rule. An allowed plan is carried out on the real world (through loop.execute) and filmed.
    Records the film on the attempt and returns the real trace when the robot moved, else None."""
    n = len(run.attempts)
    a = run.attempts[-1]
    if not a.commands:
        return None
    name = f"attempt-{n}"
    trace = None
    if a.allowed:
        a.frames, trace = allowed_film(world, run, camera, Path(folder) / name)
    else:
        a.frames = caught_film(world, a.commands, a.violations[0] if a.violations else None, camera,
                               Path(folder) / name)
    a.film = name
    return trace


def still(world, trace, colour, camera, path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(camera.frame(world, paths=[(carried_path(trace), colour)])).save(path, quality=88)
    return path
