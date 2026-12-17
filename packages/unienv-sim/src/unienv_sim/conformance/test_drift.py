"""Measure open-loop L0 drift at matching control ticks; no tolerance gates."""

import numpy as np
import pytest

from unienv_sim import HostConfig, make_world
from unienv_sim.plugins import get_backend
from unienv_sim.state import check_compatible, select
from unienv_sim.state import fields as f

from .pytest_plugin import requested_backends
from . import scenes
from .drift_contract import DRIFT_ANCHOR, DRIFT_CASES
from .scenes import host, initialize


def _drift(reference, candidate, scene, duration, *, anchor_subprocess=False, anchor_python=None):
    if not (get_backend(reference).physics and get_backend(candidate).physics):
        return {"unsupported": "drift needs two physics roles"}
    a = make_world(scene, physics=reference, num_envs=1, seed=91,
                   physics_host=HostConfig(interpreter=anchor_python) if anchor_subprocess else None)
    b = None
    try:
        b = make_world(scene, physics=candidate, num_envs=1, seed=91)
        initialize(a)
        initialize(b)
        compatibility = check_compatible(a.state_space, b.state_space)
        if not compatibility.ok:
            return {"incompatible": [f"{m.key}: {m.detail}" for m in compatibility.mismatches]}
        b.write_state(select(a.state()))
        samples = {}

        def store(name, value):
            samples.setdefault(name, []).append(np.asarray(value, dtype=float).ravel())

        count = round(duration / scene.control_dt)
        for i in range(count):
            for world in (a, b):
                if scene.robots:
                    t = (i+1) * scene.control_dt
                    world.set_actuator_targets("arm", "position", [[.25*np.sin(7*t), .35*np.sin(5*t)]])
                for _ in range(round(scene.control_dt / world.world_timestep)):
                    world.step()
            sa, sb = select(a.state(), "L0"), select(b.state(), "L0")
            sa, sb = ({name: {key: host(value) for key, value in fields.items()}
                       for name, fields in snapshot.items()} for snapshot in (sa, sb))
            for name, fields in sa.items():
                aa, bb = fields[f.ROOT_POSE].astype(float), sb[name][f.ROOT_POSE].astype(float)
                store(f"{name}.root_translation_m", np.linalg.norm(aa[:, :3] - bb[:, :3], axis=-1))
                qa, qb = aa[:, 3:], bb[:, 3:]
                qa /= np.linalg.norm(qa, axis=-1, keepdims=True)
                qb /= np.linalg.norm(qb, axis=-1, keepdims=True)
                store(f"{name}.root_rotation_rad", 4*np.arctan2(np.minimum(np.linalg.norm(qa-qb, axis=-1),
                    np.linalg.norm(qa+qb, axis=-1)), np.maximum(np.linalg.norm(qa-qb, axis=-1),
                    np.linalg.norm(qa+qb, axis=-1))))
                twist = fields[f.ROOT_TWIST] - sb[name][f.ROOT_TWIST]
                store(f"{name}.root_linear_velocity_m_s", np.linalg.norm(twist[:, :3], axis=-1))
                store(f"{name}.root_angular_velocity_rad_s", np.linalg.norm(twist[:, 3:], axis=-1))
                if f.JOINT_POS in fields:  # the drift arm has scalar revolute joints only
                    store(f"{name}.joint_position_rad", fields[f.JOINT_POS] - sb[name][f.JOINT_POS])
                    store(f"{name}.joint_velocity_rad_s", fields[f.JOINT_VEL] - sb[name][f.JOINT_VEL])
        metrics = {}
        for name, rows in samples.items():
            x = np.concatenate(rows)
            metrics[name] = (dict(rms=float(np.sqrt(np.mean(x*x))), max_abs=float(np.max(np.abs(x))))
                             if np.isfinite(x).all() else {"error": "nonfinite trajectory"})
        return {"steps": count, "control_dt_s": scene.control_dt,
                "physics_dt_s": {reference: a.world_timestep, candidate: b.world_timestep}, "metrics": metrics}
    finally:
        a.close()
        if b is not None:
            b.close()


@pytest.mark.parametrize("scene_name, factory, duration", [(name, getattr(scenes, factory), duration) for name, factory, duration in DRIFT_CASES])
def test_report_only_drift(scene_name, factory, duration, pytestconfig, record_property):
    # Drift is only meaningful between simulators: testing backends (the kinematic reference
    # double) are never compared, neither as the anchor nor as a candidate.
    names = [name for name in requested_backends(pytestconfig) if get_backend(name).purpose == "simulator"]
    anchor_python = pytestconfig.getoption("--anchor-python")
    anchor_subprocess = pytestconfig.getoption("--anchor-subprocess") or bool(anchor_python)
    baseline = pytestconfig.getoption("--drift-anchor")
    if baseline and get_backend(baseline).purpose != "simulator":
        pytest.skip(f"drift anchor {baseline!r} is a testing backend, not a simulator")
    if not baseline:
        baseline = DRIFT_ANCHOR if DRIFT_ANCHOR in names else (names[0] if names else None)
    same = pytestconfig.getoption("--drift-same-backend")
    if same and not anchor_python:
        pytest.fail("--drift-same-backend requires --anchor-python")
    pairs = [(baseline, name) for name in names if name != baseline or same]
    if not pairs:
        pytest.skip("drift requires two simulator backends (testing backends are not compared)")
    results = []
    for reference, candidate in pairs:
        try:
            result = _drift(reference, candidate, factory(), duration, anchor_subprocess=anchor_subprocess,
                            anchor_python=anchor_python)
        except (ValueError, RuntimeError, NotImplementedError, KeyError) as exc:
            result = {"error": f"{type(exc).__name__}: {exc}"}
        backend = {"anchor": reference, "anchor_subprocess": anchor_subprocess, "candidate": candidate, "scene": scene_name}
        if anchor_python is not None:
            backend["anchor_python"] = anchor_python
        results.append({**backend, **result})
    record_property("drift", results)
