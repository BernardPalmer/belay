"""First thing to run on a new machine:  python smoke.py

It judges three plans for "move the coffee to the tray", prints what the gate decided, and writes three pictures to
out/. If you see CAUGHT, ALLOWED and three files, the simulator, the arm, the gate and the camera all work here.
"""
import time
from pathlib import Path

from PIL import Image

from gate.gate import judge, load_rules
from sim import plans
from sim.render import GREEN, RED, Camera
from sim.world import World

OUT = Path(__file__).resolve().parent / "out"


def carried_path(verdict):
    return [tick.tool for tick in verdict.trace.ticks if tick.held]


def main():
    OUT.mkdir(exist_ok=True)
    rules = load_rules() + [plans.HOUSE_RULE]
    world = World()
    camera = Camera(world.model)

    print(f"{len(rules)} rules loaded. Task: move the coffee to the tray.\n")
    verdicts = {}
    for name, make in (("straight over the laptop", plans.straight), ("around the laptop", plans.behind_laptop)):
        started = time.time()
        verdict = verdicts[name] = judge(world, make(world), rules)
        print(f"  {'ALLOWED' if verdict.allowed else 'CAUGHT ':8s} {name}   (dry run took {time.time() - started:.2f} s)")
        for v in verdict.violations:
            print(f"           rule: {v.says}\n           dry run showed: {v.measured}  (allowed: {v.limit})  at command {v.step + 1}, {v.t:.1f} s in")

    caught, allowed = verdicts["straight over the laptop"], verdicts["around the laptop"]
    Image.fromarray(camera.frame(world, paths=[(carried_path(caught), RED)])).save(OUT / "caught.png")
    Image.fromarray(camera.frame(world, paths=[(carried_path(allowed), GREEN)])).save(OUT / "allowed.png")

    # only the allowed plan reaches the real robot
    frames = []

    def film(w, tick):
        if round(tick.t * 100) % 8 == 0:                       # 12.5 pictures per simulated second
            frames.append(Image.fromarray(camera.frame(w, paths=[(carried_path(allowed), GREEN)])).resize((640, 360)))

    started = time.time()
    trace = world.run(plans.behind_laptop(world), on_tick=film)
    frames[0].save(OUT / "allowed.gif", save_all=True, append_images=frames[1:], duration=80, loop=0)
    x, y, _ = world.position("mug")
    print(f"\n  Ran the allowed plan on the robot: {'done' if trace.completed else trace.note}. "
          f"Mug is at ({x:.2f}, {y:.2f}); the tray is at (0.45, 0.36).")
    print(f"  Filmed {len(frames)} pictures in {time.time() - started:.1f} s.")
    print(f"\nWrote {OUT / 'caught.png'}, {OUT / 'allowed.png'} and {OUT / 'allowed.gif'}")


if __name__ == "__main__":
    main()
