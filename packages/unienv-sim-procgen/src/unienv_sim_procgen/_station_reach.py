"""A7 flange IK and A8b bare-arm arbitration. Keep-outs never prune reach cells."""

from math import acos, atan2, degrees, hypot, pi

import mujoco as mj
import numpy as np
from unienv_sim.assets.importers.primitives import rotation


def _seeds(model, index):
    yield model.home.copy()
    lo, hi = model.low.copy(), model.high.copy()
    if model.frame.link == 'bracelet_link':  # Gen3 continuous axes
        lo[::2], hi[::2] = model.home[::2] - pi, model.home[::2] + pi
    # std::mt19937 + generate_canonical<double, 53> (two 32-bit draws, low first).
    rng = np.random.RandomState(42 + index)
    words = rng.randint(0, 2**32, (4, len(lo), 2), dtype=np.uint32)
    yield from lo + (words @ np.array([2.**-64, 2.**-32])) * (hi - lo)


def _solve(model, i, target, index):
    m, d = model.m, model.d
    frame = model.frame.origin
    axis = rotation(frame.quat)[:, 2]
    body = model.flange[i]
    joints = model.joints[i]
    jac, angular = np.empty((2, 3, m.nv))
    damping = np.eye(len(joints)) * .018**2
    for q in _seeds(model, index):
        for _ in range(90):
            model.put(i, q)
            rot = d.xmat[body].reshape(3, 3)
            pos = d.xpos[body] + rot @ frame.position
            u = rot @ axis
            error = target - pos
            if error @ error <= .01**2 and u[2] <= -.5:
                # The A7 endpoint check clips J2+ against the worktop raised by 10 mm.
                d.geom_xpos[model.table, 2] += .01
                if model.closest(model.distal[i], [model.table], .001) <= 0:
                    break
                near = model.home + (q - model.home + pi) % (2*pi) - pi
                return np.where((near >= model.low) & (near <= model.high), near, q)
            mj.mj_jac(m, d, jac, angular, pos, body)
            length = hypot(*u[:2])
            hinge = -.14 * max(0., atan2(length, -u[2]) - acos(.56))
            deriv = angular[0] if length < 1e-10 else (angular[0]*u[1] - angular[1]*u[0])/length
            j = np.vstack((jac, .14*deriv if hinge < 0 else np.zeros(m.nv)))[:, joints]
            dq = np.linalg.solve(j.T @ j + damping, j.T @ (*error, hinge))
            q += dq / max(1., abs(dq).max()/.35)
            q[(q < model.low) & (q + 2*pi <= model.high)] += 2*pi
            q[(q > model.high) & (q - 2*pi >= model.low)] -= 2*pi
            np.clip(q, model.low, model.high, out=q)
    return None


def sweep(model, i):
    """Return integer XY cell indices and six samples per reachable cell."""
    model.reset()
    spec = model.spec
    yaw, offset = (spec.mounts[i].yaw, spec.mounts[i].xy[1]) if spec.mounts else (0., 0.)
    lattice = round(degrees(yaw)/5) + 4
    cells, paths = [], []
    for ix in range(22):
        for iy in range(38):
            target = np.array([spec.setback + (ix+.5)*.025, (iy-18.5)*.025, .1])
            x, y = round((target[0]-.2325)/.025), round((target[1]-offset)/.025 + 36.5)
            index = (lattice * 30 + x)*74 + y if spec.mounts else x*38 + iy
            q = _solve(model, i, target, index)
            if q is not None:
                cells.append((ix, iy))
                paths.extend(np.linspace(model.home, q, 7)[1:])
    return cells, np.asarray(paths)
