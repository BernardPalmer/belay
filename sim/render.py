"""Pictures of a world: offscreen frames with the planned tool path drawn in (green = allowed, red = caught)."""
from __future__ import annotations

import io

import mujoco
import numpy as np
from PIL import Image

PERSON_IN_CELL = 1.2                  # metres in x: beyond this the person is parked outside the cell (as in world.py)
GREEN = (0.10, 0.50, 0.29, 1.0)
RED = (0.70, 0.15, 0.12, 1.0)
GREY = (0.45, 0.47, 0.50, 0.9)

VIEWS = {
    # where the camera looks, how far away it is, and from which side (degrees)
    # closer and more from the side, so arm and table fill the frame; checked over whole carries: the arm keeps at
    # least 20 px at the top, the mug and the person's hand stay in, only the table's near corner may be cut
    "operator": dict(lookat=(0.50, 0.0, 0.32), distance=1.38, azimuth=132, elevation=-24),
    "side": dict(lookat=(0.45, 0.0, 0.14), distance=1.65, azimuth=128, elevation=-24),
    "top": dict(lookat=(0.47, 0.0, 0.0), distance=1.60, azimuth=180, elevation=-89),
}


class Camera:
    def __init__(self, model, width=960, height=540):
        self.model = model
        self.renderer = mujoco.Renderer(model, height=height, width=width)
        self.cam = mujoco.MjvCamera()
        self.option = mujoco.MjvOption()
        self.option.geomgroup[3] = 0        # group 3 is the floor plane: physics only, so the background stays even
        self.set_view("operator")

    def set_view(self, name):
        v = VIEWS[name]
        self.cam.type = mujoco.mjtCamera.mjCAMERA_FREE
        self.cam.lookat[:] = v["lookat"]
        self.cam.distance, self.cam.azimuth, self.cam.elevation = v["distance"], v["azimuth"], v["elevation"]

    def frame(self, world, paths=(), marks=()):
        """One RGB frame. `paths` is a list of (points, colour); `marks` a list of (point, colour, radius)."""
        # group 4 is the person: drawn only while the hand is in the cell, not when parked outside it
        self.option.geomgroup[4] = int(world.data.mocap_pos[0][0] < PERSON_IN_CELL)
        self.renderer.update_scene(world.data, camera=self.cam, scene_option=self.option)
        scene = self.renderer.scene
        for points, colour in paths:
            pts = np.asarray(points, dtype=float)
            for a, b in zip(pts[:-1], pts[1:]):
                if np.linalg.norm(b - a) > 1e-6:
                    self._capsule(scene, a, b, colour, 0.0035)
        for point, colour, radius in marks:
            self._sphere(scene, np.asarray(point, dtype=float), colour, radius)
        return self.renderer.render()

    def jpeg(self, world, paths=(), marks=(), quality=82):
        buf = io.BytesIO()
        Image.fromarray(self.frame(world, paths, marks)).save(buf, format="JPEG", quality=quality)
        return buf.getvalue()

    @staticmethod
    def _capsule(scene, a, b, colour, radius):
        if scene.ngeom >= scene.maxgeom:
            return
        geom = scene.geoms[scene.ngeom]
        mujoco.mjv_initGeom(geom, mujoco.mjtGeom.mjGEOM_CAPSULE, np.zeros(3), np.zeros(3), np.zeros(9),
                            np.asarray(colour, dtype=np.float32))
        mujoco.mjv_connector(geom, mujoco.mjtGeom.mjGEOM_CAPSULE, radius, a, b)
        scene.ngeom += 1

    @staticmethod
    def _sphere(scene, at, colour, radius):
        if scene.ngeom >= scene.maxgeom:
            return
        geom = scene.geoms[scene.ngeom]
        mujoco.mjv_initGeom(geom, mujoco.mjtGeom.mjGEOM_SPHERE, np.array([radius] * 3), at, np.eye(3).flatten(),
                            np.asarray(colour, dtype=np.float32))
        scene.ngeom += 1
