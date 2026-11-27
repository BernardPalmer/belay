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
        if until is not None and tick.t > until:
            raise _Stop
        count["ticks"] += 1
        if count["ticks"] % EVERY == 1:
            count["frames"] += 1
            Image.fromarray(camera.frame(w, paths=paths)).save(folder / f"{count['frames']:04d}.jpg", quality=82)

    return on_tick, count


def _t(violation):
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


def still(world, trace, colour, camera, path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(camera.frame(world, paths=[(carried_path(trace), colour)])).save(path, quality=88)
    return path
