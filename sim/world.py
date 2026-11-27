"""The simulated cell: one Franka arm, three tagged things and a person's forearm, in MuJoCo.

Two worlds are made from this class. The *real* one is the robot. The *shadow* one is a copy the gate uses to
dry-run a plan before the real robot is allowed to move. Both run the same physics and the same controller.

A plan is a list of commands, and this is the whole vocabulary a planner may use:
    {"op": "move", "to": [x, y, z], "speed": 0.8}     straight line of the tool point, metres and metres/second
    {"op": "grasp", "object": "mug"}                  close on an object the tool is already at
    {"op": "release"}                                 let go

Honest simplifications (say them out loud): the grasp is a rigid attach, not friction; perception is given
(positions come straight from the simulator); the person is a rigid forearm that does not move by itself.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from pathlib import Path

import mujoco
import numpy as np

SCENE = Path(__file__).resolve().parent / "panda" / "scene.xml"

# What the things in the scene *are*. Rules talk about tags, never about geometry.
THINGS = {
    "mug": {"tags": ["liquid", "fragile"], "graspable": True, "grip_width": 0.060, "grasp_height": 0.070},
    "laptop": {"tags": ["electronics"], "graspable": False},
    "tray": {"tags": ["container"], "graspable": False},
    "person": {"tags": ["person"], "graspable": False},
}

HOME_Q = np.array([0.0, 0.0, 0.0, -1.57079, 0.0, 1.57079, -0.7853])
TOOL_OFFSET = np.array([0.0, 0.0, 0.1034])      # hand frame -> point between the fingertips
CONTROL_EVERY = 5                               # physics steps per control tick (500 Hz physics, 100 Hz control)
MAX_ACCEL = 1.5                                 # m/s^2, average acceleration of the ease-in and ease-out
MIN_RAMP = 0.40                                 # seconds, shortest ease-in the arm is asked to follow
ACTUATOR_LAG = 0.1                              # seconds: damping / stiffness of the Panda position actuators
PERSON_AWAY = np.array([1.60, 0.0, 0.03])       # parked outside the cell


@dataclass
class Tick:
    """One control tick of a run: everything a rule may need to know about that instant."""
    t: float
    step: int                    # index of the command being executed
    tool: tuple                  # tool point, world, metres
    speed: float                 # measured tool speed, m/s
    held: str | None             # name of the thing in the gripper
    person_distance: float       # closest approach of arm or held thing to the person, metres
    over: tuple                  # names of things directly underneath the held thing
    contacts: tuple              # pairs like ("robot", "person") that are touching
    dropped: tuple | None = None  # on the tick a held thing is let go: (thing, drop in metres, what is beneath)


@dataclass
class Trace:
    ticks: list = field(default_factory=list)
    completed: bool = True       # False when a command could not be carried out
    note: str = ""


class World:
    def __init__(self, person_at=None):
        self.model = mujoco.MjModel.from_xml_path(str(SCENE))
        self.data = mujoco.MjData(self.model)
        m = self.model
        self.hand = m.body("hand").id
        self.arm_qpos = np.array([m.joint(f"joint{i}").qposadr[0] for i in range(1, 8)])
        self.arm_dof = np.array([m.joint(f"joint{i}").dofadr[0] for i in range(1, 8)])
        self.lo, self.hi = m.jnt_range[[m.joint(f"joint{i}").id for i in range(1, 8)]].T
        self.owner = self._geom_owners()
        self.arm_geoms = [g for g in range(m.ngeom) if self.owner[g] == "robot" and m.geom_contype[g]]
        self.reach_geoms = [g for g in self.arm_geoms
                            if m.body(m.geom_bodyid[g]).name in ("link5", "link6", "link7", "hand", "left_finger", "right_finger")]
        self.person_geoms = [g for g in range(m.ngeom) if self.owner[g] == "person"]
        self.held: str | None = None
        self._held_rel = None            # pose of the held thing in the hand frame (pos, 3x3)
        self.q_cmd = HOME_Q.copy()
        self.reset(person_at)

    # ---------- set-up ----------
    def _geom_owners(self):
        m = self.model
        owners = []
        for g in range(m.ngeom):
            body = m.geom_bodyid[g]
            root = m.body_rootid[body]
            name = m.body(root).name
            if name in THINGS:
                owners.append(name)
            elif name == "link0":
                owners.append("robot")
            else:
                owners.append("cell")
        return owners

    def reset(self, person_at=None):
        m, d = self.model, self.data
        mujoco.mj_resetData(m, d)
        d.qpos[self.arm_qpos] = HOME_Q
        d.qpos[m.joint("finger_joint1").qposadr[0]] = 0.04
        d.qpos[m.joint("finger_joint2").qposadr[0]] = 0.04
        d.ctrl[:7] = HOME_Q
        d.ctrl[7] = 255
        self.q_cmd = HOME_Q.copy()
        self.held, self._held_rel = None, None
        self.place_person(person_at)
        mujoco.mj_forward(m, d)
        self.down = d.xmat[self.hand].reshape(3, 3).copy()     # tool pointing straight down, kept for every move

    def place_person(self, at=None, yaw=0.0):
        """Put the person's hand at a point on the table (the fingertips point back along -x after yaw=0)."""
        pos = PERSON_AWAY if at is None else np.array([at[0], at[1], 0.03])
        self.data.mocap_pos[0] = pos
        self.data.mocap_quat[0] = np.array([np.cos(yaw / 2), 0, 0, np.sin(yaw / 2)])
        mujoco.mj_forward(self.model, self.data)

    def clone(self):
        """A shadow copy with the same state: what the gate dry-runs on."""
        other = copy.copy(self)
        other.data = mujoco.MjData(self.model)
        mujoco.mj_copyData(other.data, self.model, self.data)
        other.q_cmd = self.q_cmd.copy()
        other._held_rel = None if self._held_rel is None else (self._held_rel[0].copy(), self._held_rel[1].copy())
        return other

    # ---------- reading the world ----------
    def tool(self):
        return self.data.xpos[self.hand] + self.data.xmat[self.hand].reshape(3, 3) @ TOOL_OFFSET

    def position(self, name):
        return self.data.xpos[self.model.body(name).id].copy()

    def box(self, name):
        """World-aligned bounding box of a thing: (low corner, high corner)."""
        m, d = self.model, self.data
        lows, highs = [], []
        for g in range(m.ngeom):
            if self.owner[g] != name:
                continue
            centre, half = m.geom_aabb[g, :3], m.geom_aabb[g, 3:]
            rot = d.geom_xmat[g].reshape(3, 3)
            c = d.geom_xpos[g] + rot @ centre
            h = np.abs(rot) @ half
            lows.append(c - h)
            highs.append(c + h)
        return np.min(lows, axis=0), np.max(highs, axis=0)

    def describe(self):
        """What a planner is told about the scene. Plain numbers, metres."""
        out = {"tool": [round(float(v), 3) for v in self.tool()], "holding": self.held, "things": {}}
        for name, info in THINGS.items():
            if name == "person" and self.position("person")[0] > 1.2:
                continue
            low, high = self.box(name)
            out["things"][name] = {
                "tags": info["tags"], "graspable": info["graspable"],
                "centre": [round(float(v), 3) for v in (low + high) / 2],
                "low": [round(float(v), 3) for v in low], "high": [round(float(v), 3) for v in high],
            }
            if info["graspable"]:
                p = self.position(name)
                out["things"][name]["grasp_at"] = [round(float(p[0]), 3), round(float(p[1]), 3),
                                                   round(float(low[2] + info["grasp_height"]), 3)]
        return out

    # ---------- acting ----------
    def run(self, plan, on_tick=None, speed_scale=1.0):
        """Carry out a plan. Returns the trace. `on_tick(world, tick)` is called every control tick (rendering)."""
        trace = Trace()
        for i, cmd in enumerate(plan):
            op = cmd.get("op")
            if op == "move":
                ok, note = self._move(np.array(cmd["to"], dtype=float), float(cmd.get("speed", 0.25)) * speed_scale,
                                      i, trace, on_tick)
            elif op == "grasp":
                ok, note = self._grasp(cmd.get("object"), i, trace, on_tick)
            elif op == "release":
                ok, note = self._release(i, trace, on_tick)
            else:
                ok, note = False, f"unknown command {op!r}"
            if not ok:
                trace.completed, trace.note = False, f"command {i + 1}: {note}"
                break
        return trace

    def _move(self, goal, speed, i, trace, on_tick):
        if not (0.02 <= speed <= 2.0):
            return False, f"speed {speed} m/s is outside what the arm can do (0.02 to 2.0)"
        start = self.tool().copy()
        length = float(np.linalg.norm(goal - start))
        if length < 1e-4:
            return True, ""
        direction = (goal - start) / length
        dt = self.model.opt.timestep * CONTROL_EVERY
        self.q_cmd = self.data.qpos[self.arm_qpos].copy()
        # speed profile: ease in, cruise, ease out (smooth ramps, so the arm is never asked to jump)
        ramp = max(speed / MAX_ACCEL, MIN_RAMP)
        peak = min(speed, length / ramp)           # short moves never reach the asked speed
        cruise = (length - peak * ramp) / peak
        total = 2 * ramp + cruise

        def ease(u):                       # speed fraction at ramp fraction u, and the distance fraction covered
            return u * u * (3 - 2 * u), u ** 3 - 0.5 * u ** 4

        t, settle = 0.0, 0
        while True:
            t += dt
            if t < ramp:
                f, g = ease(t / ramp)
                s, v = peak * ramp * g, peak * f
            elif t < ramp + cruise:
                s, v = 0.5 * peak * ramp + peak * (t - ramp), peak
            elif t < total:
                f, g = ease((total - t) / ramp)
                s, v = length - peak * ramp * g, peak * f
            else:
                s, v = length, 0.0
            self._servo(start + direction * s, direction * v, dt)
            self._tick(i, trace, on_tick)
            if t >= total:
                settle += 1
                error = float(np.linalg.norm(self.tool() - goal))
                if error < 0.004:
                    return True, ""
                if settle > 150:
                    return False, f"could not reach {np.round(goal, 3).tolist()} (stopped {error * 100:.1f} cm short)"

    def _servo(self, want, feed_forward, dt):
        """One step of differential inverse kinematics: move the joint targets so the tool follows `want`."""
        m, d = self.model, self.data
        here = self.tool()
        jac_p, jac_r = np.zeros((3, m.nv)), np.zeros((3, m.nv))
        mujoco.mj_jac(m, d, jac_p, jac_r, here, self.hand)
        jac = np.vstack([jac_p[:, self.arm_dof], jac_r[:, self.arm_dof]])
        turn = self.down @ d.xmat[self.hand].reshape(3, 3).T
        twist = 0.5 * np.array([turn[2, 1] - turn[1, 2], turn[0, 2] - turn[2, 0], turn[1, 0] - turn[0, 1]])
        target = np.concatenate([feed_forward + 6.0 * (want - here), 6.0 * twist])
        damped = jac @ jac.T + 1e-4 * np.eye(6)
        pinv = jac.T @ np.linalg.inv(damped)
        dq = pinv @ target
        # use the spare joint to drift back toward the home posture without moving the tool
        dq += (np.eye(7) - pinv @ jac) @ (0.5 * (HOME_Q - d.qpos[self.arm_qpos]))
        self.q_cmd = np.clip(self.q_cmd + dq * dt, self.lo, self.hi)
        # the actuators are position servos with damping kd = 0.1 * kp; adding 0.1 * dq cancels the lag it causes
        d.ctrl[:7] = np.clip(self.q_cmd + ACTUATOR_LAG * dq, self.lo, self.hi)

    def _grasp(self, name, i, trace, on_tick):
        info = THINGS.get(name)
        if not info or not info["graspable"]:
            return False, f"{name!r} is not something the arm can pick up"
        if self.held:
            return False, f"already holding the {self.held}"
        low, _ = self.box(name)
        grasp_at = self.position(name)
        grasp_at[2] = low[2] + info["grasp_height"]
        gap = float(np.linalg.norm(self.tool() - grasp_at))
        if gap > 0.03:
            return False, f"the tool is {gap * 100:.0f} cm from the {name}; move to its grasp point first"
        self.data.ctrl[7] = 255 * info["grip_width"] / 0.08
        self._wait(0.35, i, trace, on_tick)
        m, d = self.model, self.data
        body = m.body(name).id
        rot_h = d.xmat[self.hand].reshape(3, 3)
        self._held_rel = (rot_h.T @ (d.xpos[body] - d.xpos[self.hand]), rot_h.T @ d.xmat[body].reshape(3, 3))
        self.held = name
        return True, ""

    def _release(self, i, trace, on_tick):
        self._dropped = self._drop() if self.held else None
        self.held, self._held_rel = None, None
        self.data.ctrl[7] = 255
        self._wait(0.35, i, trace, on_tick)
        return True, ""

    def _wait(self, seconds, i, trace, on_tick):
        for _ in range(int(seconds / (self.model.opt.timestep * CONTROL_EVERY))):
            self._tick(i, trace, on_tick)

    def _carry(self):
        """The held thing rides with the hand (rigid attach)."""
        m, d = self.model, self.data
        joint = m.body(self.held).jntadr[0]
        qadr, vadr = m.jnt_qposadr[joint], m.jnt_dofadr[joint]
        rot_h = d.xmat[self.hand].reshape(3, 3)
        quat = np.zeros(4)
        mujoco.mju_mat2Quat(quat, (rot_h @ self._held_rel[1]).flatten())
        d.qpos[qadr:qadr + 3] = d.xpos[self.hand] + rot_h @ self._held_rel[0]
        d.qpos[qadr + 3:qadr + 7] = quat
        d.qvel[vadr:vadr + 6] = 0

    def _tick(self, i, trace, on_tick):
        m, d = self.model, self.data
        before = self.tool().copy()
        for _ in range(CONTROL_EVERY):
            if self.held:
                self._carry()
            # the real Franka cancels its own weight and Coriolis forces in its controller; do the same here
            d.qfrc_applied[self.arm_dof] = d.qfrc_bias[self.arm_dof]
            mujoco.mj_step(m, d)
        if self.held:
            self._carry()
            mujoco.mj_kinematics(m, d)
        speed = float(np.linalg.norm(self.tool() - before) / (m.opt.timestep * CONTROL_EVERY))
        tick = Tick(t=round(float(d.time), 4), step=i, tool=tuple(round(float(v), 4) for v in self.tool()),
                    speed=round(speed, 4), held=self.held, person_distance=round(self._person_distance(), 4),
                    over=self._over(), contacts=self._contacts(), dropped=getattr(self, "_dropped", None))
        self._dropped = None
        trace.ticks.append(tick)
        if on_tick:
            on_tick(self, tick)

    # ---------- what the rules measure ----------
    def _person_distance(self):
        m, d = self.model, self.data
        if d.mocap_pos[0][0] > 1.2:
            return 9.0
        mine = list(self.reach_geoms)
        if self.held:
            mine += [g for g in range(m.ngeom) if self.owner[g] == self.held and m.geom_contype[g]]
        best, fromto = 9.0, np.zeros(6)
        for a in mine:
            for b in self.person_geoms:
                best = min(best, mujoco.mj_geomDistance(m, d, a, b, 2.0, fromto))
        return max(best, 0.0)

    def _drop(self):
        """How far the held thing will fall when let go: from its lowest point to the highest surface directly
        beneath its centre (the top of a part of a thing whose footprint holds the centre, else the table, z = 0)."""
        m, d = self.model, self.data
        low, high = self.box(self.held)
        cx, cy = (low[:2] + high[:2]) / 2
        surface, beneath = 0.0, "table"
        for g in range(m.ngeom):
            name = self.owner[g]
            if name not in THINGS or name == self.held or not m.geom_contype[g]:
                continue
            rot = d.geom_xmat[g].reshape(3, 3)
            c = d.geom_xpos[g] + rot @ m.geom_aabb[g, :3]
            h = np.abs(rot) @ m.geom_aabb[g, 3:]
            top = c[2] + h[2]
            if abs(cx - c[0]) <= h[0] and abs(cy - c[1]) <= h[1] and surface < top <= low[2] + 0.002:
                surface, beneath = float(top), name
        return (self.held, round(float(low[2]) - surface, 4), beneath)

    def _over(self):
        if not self.held:
            return ()
        low, high = self.box(self.held)
        centre = (low + high) / 2
        under = []
        for name in THINGS:
            if name in (self.held, "person"):
                continue
            lo, hi = self.box(name)
            if lo[0] <= centre[0] <= hi[0] and lo[1] <= centre[1] <= hi[1] and low[2] >= lo[2]:
                under.append(name)
        return tuple(under)

    def _contacts(self):
        """Who is touching whom, by owner name. The arm and the thing it holds never count as touching each other."""
        pairs = set()
        for k in range(self.data.ncon):
            contact = self.data.contact[k]
            a, b = self.owner[contact.geom1], self.owner[contact.geom2]
            if a != b and ("person" in (a, b) or "robot" in (a, b)):
                pairs.add(tuple(sorted((a, b))))
        return tuple(sorted(pairs))
