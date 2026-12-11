#!/usr/bin/env python3
"""Exercise the functional clearances of the 13 YCB Improved MJCFs in MuJoCo.

Pass the output directory of ``unienv-sim-assets stage``. The dimensions in
these fixtures are in metres in the pinned visual scan's coordinate system;
the wrapper's visual translation maps them into the published body frame.
"""
import argparse
import itertools
import xml.etree.ElementTree as ET
from pathlib import Path

import mujoco as mj
import numpy as np

# Scan axis (XY), foot, interior floor and upper lip (Z), rounded to 0.01 mm.
CUPS_MM = {
    "a": (-0.23, -3.15, -29.10, -21.65, 32.25),
    "b": (-0.31, -2.71, -30.51, -22.67, 33.27),
    "c": (1.78, 2.47, -31.74, -23.92, 34.73),
    "d": (0.07, -3.17, -32.12, -24.36, 36.68),
    "e": (3.28, -3.56, -31.05, -23.14, 39.56),
    "f": (-4.69, -0.35, -31.91, -24.04, 40.12),
    "g": (-1.35, -0.69, -35.56, -27.65, 38.19),
    "h": (-0.16, -1.06, -36.54, -28.52, 38.29),
    "i": (0.04, 0.33, -37.36, -29.03, 38.03),
    "j": (-0.46, -0.63, -37.04, -29.38, 38.32),
}

# Pose of the insertion path in the jaws (XY), and plate width, in mm. The
# scan's tips meet, so insert perpendicular to the broad face of the clamp.
CLAMPS_MM = {
    "large_clamp": (0.65, 21.75, 27.0),
    "medium_clamp": (-1.10, 9.25, 15.0),
}

HOLES_MM = [
    (-32.06, -31.92), (-31.96, 0.99), (-32.38, 33.50),
    (0.71, -31.86), (0.46, 1.09), (0.18, 33.82),
    (33.37, -31.44), (33.03, 1.26), (33.29, 33.95),
]
BOARD = "nine_hole_peg_test"


def numbers(values):
    return " ".join(str(x) for x in values)


def require(condition, message):
    if not condition:
        raise AssertionError(message)


class Scene:
    def __init__(self, package_root):
        self.package_root = package_root
        self.xml = ET.Element("mujoco")
        ET.SubElement(self.xml, "compiler", angle="radian")
        ET.SubElement(self.xml, "option", timestep="0.0005")
        self.asset = ET.SubElement(self.xml, "asset")
        self.world = ET.SubElement(self.xml, "worldbody")

    def add_object(self, name, pos=(0, 0, 0), *, axis=None):
        folder = self.package_root(name)
        xml = ET.parse(folder / f"{name}.xml").getroot()
        for mesh in xml.findall("asset/mesh"):
            if mesh.get("name").endswith("_visual_mesh"):
                continue
            mesh.set("file", str(folder / mesh.get("file")))
            self.asset.append(mesh)
        body = xml.find("worldbody/body")
        offset = np.fromstring(body.find("geom").get("pos"), sep=" ")
        body.remove(body.find("geom"))  # The test exercises the shipped collision only.
        body.remove(body.find("freejoint"))
        if axis is not None:
            ET.SubElement(body, "joint", type="slide", axis=numbers(axis))
        body.set("pos", numbers(pos))
        self.world.append(body)
        return body, offset

    def add_probe(self, kind, pos, size, *, free=False):
        body = ET.SubElement(self.world, "body", name="probe", pos=numbers(pos))
        if free:
            ET.SubElement(body, "freejoint")
        else:
            ET.SubElement(body, "joint", type="slide", axis="0 0 -1")
        ET.SubElement(body, "geom", name="probe_geom", type=kind, size=numbers(size), mass="0.01")

    def compile(self):
        model = mj.MjModel.from_xml_string(ET.tostring(self.xml, encoding="unicode"))
        return model, mj.MjData(model)


def ball(package_root, letter):
    scene = Scene(package_root)
    name = f"{letter}_cups"
    _, v = scene.add_object(name)
    cx, cy, _, floor, rim = np.array(CUPS_MM[letter]) * 0.001
    radius = 0.005
    scene.add_probe("sphere", v + [cx - 0.009, cy, rim + 0.007], [radius], free=True)
    model, data = scene.compile()
    data.qvel[0] = 0.55  # Give the ball enough lateral speed to hit an inner wall.
    touched_wall = False
    for _ in range(3200):
        mj.mj_step(model, data)
        for contact in data.contact:
            for g in contact.geom:
                if "_wall_" in model.geom(g).name:
                    touched_wall = True
    height = data.qpos[2] - v[2] - floor
    lateral = np.linalg.norm(data.qpos[:2] - v[:2] - [cx, cy])
    require(touched_wall, f"{name}: ball did not hit a cup wall")
    require(abs(height - radius) < 0.0004 and lateral < 0.045,
            f"{name}: ball did not remain on the inside floor: height {height * 1000:.2f} mm")
    require(abs(data.qvel[2]) < 0.005, f"{name}: ball still moving vertically after 1.6 s")
    return height * 1000


def nest(package_root, smaller, larger):
    scene = Scene(package_root)
    little, big = (f"{c}_cups" for c in (smaller, larger))
    _, outer = scene.add_object(big)
    body, inner = scene.add_object(little, axis=[0, 0, -1])
    # Set a nonzero yaw, and align the two scan-fit cup axes, not the older
    # package datums. A prismatic guide tests clearance without self-alignment.
    yaw = 0.13
    rotation = np.array([[np.cos(yaw), -np.sin(yaw)], [np.sin(yaw), np.cos(yaw)]])
    ix, iy, foot, _, _ = np.array(CUPS_MM[smaller]) * 0.001
    ox, oy, _, floor, rim = np.array(CUPS_MM[larger]) * 0.001
    lateral = outer[:2] + [ox, oy] - rotation @ (inner[:2] + [ix, iy])
    start_z = outer[2] + rim + 0.005 - (inner[2] + foot)
    pos = np.r_[lateral, start_z]
    body.set("pos", numbers(pos))
    body.attrib.pop("euler")
    body.set("quat", numbers([np.cos(yaw / 2), 0, 0, np.sin(yaw / 2)]))
    model, data = scene.compile()
    expected = rim + 0.005 - floor
    # Verify a small radial clearance independently of the dynamic settling.
    b = model.body(little).id
    data.qpos[0] = expected - 0.0007
    for x, y in itertools.product((-0.00010, 0.00010), repeat=2):
        model.body_pos[b, :2] = pos[:2] + [x, y]
        mj.mj_forward(model, data)
        require(not data.ncon, f"{little} in {big}: interference within clearance")
    model.body_pos[b] = pos
    mj.mj_resetData(model, data)
    mj.mj_step(model, data, nstep=1200)
    require(abs(data.qpos[0] - expected) < 0.0007,
            f"{little} in {big}: stopped at {data.qpos[0] * 1000:.2f} mm, target {expected * 1000:.2f} mm")
    require(abs(data.qvel[0]) < 0.005, f"{little} in {big}: did not settle")
    return (data.qpos[0] - 0.005) * 1000


def plate(package_root, name):
    scene = Scene(package_root)
    _, v = scene.add_object(name)
    x, y, width = np.array(CLAMPS_MM[name]) * 0.001
    scene.add_probe("box", v + [x, y, 0.038], [width / 2, 0.00075, 0.014])
    model, data = scene.compile()
    for travel in np.linspace(0, 0.045, 181):
        data.qpos[0] = travel
        mj.mj_forward(model, data)
        require(not data.ncon, f"{name}: plate blocked at {travel * 1000:.2f} mm")
    # Check there really is a jaw bordering the opening (not a missing hull).
    data.qpos[0] = 0.038
    for direction in (-1, 1):
        model.body_pos[model.body("probe").id, 0] = v[0] + x + direction * 0.003
        mj.mj_forward(model, data)
        require(data.ncon > 0, f"{name}: plate didn't hit the adjacent jaw")
    return width * 1000


def peg(package_root, hole, radius, target_depth=None):
    scene = Scene(package_root)
    _, v = scene.add_object(BOARD)
    x, y = np.array(hole) * 0.001
    half_length = 0.009
    release_tip = 0.02416
    scene.add_probe("cylinder", v + [x, y, release_tip + half_length], [radius, half_length])
    model, data = scene.compile()
    if target_depth is None:
        # A diameter larger than the bore must meet a wall just past the lip.
        for depth in np.linspace(0, 0.003, 31):
            data.qpos[0] = 0.004 + depth
            mj.mj_forward(model, data)
            if data.ncon:
                return depth * 1000
        raise AssertionError(f"hole {hole}: oversized gauge passed the lip")
    mj.mj_step(model, data, nstep=1000)
    depth = data.qpos[0] - 0.004
    require(abs(depth - target_depth) < 0.00085 and abs(data.qvel[0]) < 0.005,
            f"hole {hole}, radius {radius * 1000:.2f} mm: stopped at {depth * 1000:.2f} mm")
    return depth * 1000


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path)
    args = parser.parse_args()
    def package_root(name):
        return (args.stage / "objects/ycb_improved" / name / "0.1.0/tree").resolve()

    errors = []

    def check(label, fn, *values):
        try:
            print(f"{label}: {fn(package_root, *values):.2f} mm")
        except AssertionError as exc:
            errors.append(str(exc))
            print(f"FAIL: {exc}")

    for letter in CUPS_MM:
        check(f"{letter}_cups retained ball (centre above floor)", ball, letter)
    for small, large in itertools.pairwise(CUPS_MM):
        check(f"{small}_cups in {large}_cups (nesting depth)", nest, small, large)
    for name in CLAMPS_MM:
        check(f"{name} plate width", plate, name)
    for i, hole in enumerate(HOLES_MM, 1):
        check(f"hole {i}, 5.7 mm peg (depth)", peg, hole, 0.00285, 0.0099)
        check(f"hole {i}, 3 mm depth gauge (depth)", peg, hole, 0.0015, 0.0119)
        check(f"hole {i}, 6.8 mm gauge (first contact)", peg, hole, 0.0034)
    return bool(errors)


if __name__ == "__main__":
    raise SystemExit(main())
