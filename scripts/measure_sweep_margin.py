"""Static sweep-prop tilt checks (CPU MuJoCo). Run from anywhere, optionally passing prop IDs.

Rotate gravity, not the geometry, to avoid acceleration of the support. Start
from rest at each inclination. The dry pad uses the prop's own Coulomb value
(MuJoCo takes max). A second, high-friction pad isolates tipping and rolling.
"""

import sys
from math import cos, radians, sin
from pathlib import Path

import mujoco as mj
import numpy as np

PROPS = Path(__file__).resolve().parents[1] / "library/objects/props"
NAMES = tuple(
    p.parent.name
    for p in sorted(PROPS.glob("*/package.toml"))
    if "scripts/generate_sweep_props.py" in p.read_text()
)


def pad(name):
    spec = mj.MjSpec.from_file(str(PROPS / name / "model.xml"))
    spec.worldbody.add_geom(
        name="pad", type=mj.mjtGeom.mjGEOM_PLANE, size=[0.2, 0.2, 0.02], friction=[0.01, 0.00005, 0.00001]
    )
    model = spec.compile()
    model.opt.timestep = 0.0005
    model.opt.cone = mj.mjtCone.mjCONE_ELLIPTIC
    model.opt.impratio = 100.0
    model.opt.tolerance = 1e-10
    # With mm-thick bodies the default 20 ms spring is too soft for a tilt gauge.
    model.geom_solref[:] = (0.003, 1.0)
    model.geom_solimp[:, :3] = (0.95, 0.99, 0.0001)
    return model


def moves(model, angle, direction, *, tip):
    data = mj.MjData(model)
    model.geom("pad").friction[0] = 14.0 if tip else 0.01
    model.opt.gravity[:] = (0, 0, -9.81)
    mj.mj_step(model, data, nstep=100)
    start = data.qpos[:2].copy()
    a, phi = radians(angle), radians(direction)
    model.opt.gravity[:] = 9.81 * np.array((sin(a) * cos(phi), sin(a) * sin(phi), -cos(a)))
    mj.mj_step(model, data, nstep=320)
    return bool(data.xmat[1, 8] < cos(radians(5)) if tip else np.linalg.norm(data.qpos[:2] - start) > 0.00025)


def onset(model, *, tip):
    # Keep the earliest onset across headings. Above 84 degrees the diagnostic
    # friction may itself saturate, so explicitly censor rather than extrapolate.
    best = 85
    for direction in range(0, 360, 45):
        lo, hi = 0, best
        while hi - lo > 1:
            angle = (lo + hi) // 2
            if moves(model, angle, direction, tip=tip):
                hi = angle
            else:
                lo = angle
        best = hi
    return best if best < 85 else ">84"


if __name__ == "__main__":
    print("ID  mass_g  friction  slide_deg  tip_deg")
    for name in sys.argv[1:] or NAMES:
        model = pad(name)
        print(
            name,
            round(1000 * model.body_mass[1], 4),
            model.geom_friction[1, 0],
            onset(model, tip=False),
            onset(model, tip=True),
            flush=True,
        )
