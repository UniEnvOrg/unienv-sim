"""Headless MuJoCo trajectories for asset previews; only commands are eased."""
from itertools import pairwise

import numpy as np


def _loops(ir, states):
    """Max anchor gap (and weld rotation error) at *every* integration step."""
    from unienv_sim.state.kinematics import body_poses_from_joints, compose_pose

    if not ir.loop_closures:
        return []
    root = np.broadcast_to([0., 0., 0., 1., 0., 0., 0.], (len(states), 7))
    poses = body_poses_from_joints(ir, root, states)
    by_name = {link.name: poses[:, i] for i, link in enumerate(ir.links)}
    results = []
    for loop in ir.loop_closures:
        a, b = (compose_pose(by_name[link], np.array((*anchor.position, *anchor.quat)))
                for link, anchor in ((loop.link_a, loop.anchor_a), (loop.link_b, loop.anchor_b)))
        gap = float(np.linalg.norm(a[:, :3] - b[:, :3], axis=1).max())
        row = {"name": loop.name, "max_anchor_residual_m": gap}
        if loop.kind == "weld":
            dot = np.abs(np.sum(a[:, 3:] * b[:, 3:], axis=1)).clip(0., 1.)
            row["max_rotation_residual_rad"] = float((2 * np.arccos(dot)).max())
        results.append(row)
    return results


def _bounded_drive(joint, inertia, distance, velocity, effort_limit):
    """Critically damped showcase feedback; effort is capped, never a state write."""
    rate = 35.  # rad/s of controller bandwidth, independent of joint units
    wanted = inertia * rate * (rate * distance - 2 * velocity)
    limit = effort_limit or (joint.limits.effort if joint.limits else None)
    if limit is None:  # conservative showcase-only cap in N (slide) or N·m (hinge)
        limit = 30. if joint.type == "prismatic" else 1.
    return np.clip(wanted, -limit, limit)


def simulate(asset, home, keys, fps, duration, *, passive_object):
    """Simulate a fixed-base, zero-gravity copy of the stock native model.

    ``keys`` are (segment label, canonical target, joint names being tested).
    The scene's resolved native drives, equality constraints, contact geoms,
    contact pairs and exclusions are preserved. A passive object may be pulled
    with bounded generalized force, not an authored actuator or a pose write.
    """
    import mujoco as mj
    from unienv_sim import RobotSpec, SceneSpec, make_world
    from unienv_sim.assets._closed_chain_probe import linked_joints
    from unienv_sim.conformance.scenes import initialize
    from unienv_sim.scene import PhysicsSpec
    from unienv_sim.state import joint_slices

    ir = asset.ir
    slices = joint_slices(ir)
    initial = {n: float(home[s]) if w == 1 else tuple(home[s:s+w]) for n, (s, w, _, _) in slices.items()}
    substeps = 40
    scene = SceneSpec(1 / fps, robots=[RobotSpec("asset", asset, fixed_base=True, initial_joint_positions=initial)],
                      physics=PhysicsSpec(gravity=(0., 0., 0.), backends={"mujoco": {
                          "adapter": {"timestep": 1 / (substeps * fps)}, "option": {"integrator": "implicitfast"},
                      }}))
    world = make_world(scene, physics="mujoco", render=False, seed=0)
    try:
        initialize(world)
        # Use a detached copy: showcase forces never leak into the backend or
        # the package, and contact readback is available at native-step cadence.
        part = world._part_at("asset", 0)
        model, data = world.native_snapshot(0)
    finally:
        world.close()
    joints = {j.name: j for j in ir.movable_joints}
    native = dict(zip(part.index.joint_names, part.index.native_joint_ids, strict=True))
    scalar = {n: (int(model.jnt_qposadr[i]), int(model.jnt_dofadr[i])) for n, i in native.items()
              if i >= 0 and slices[n][1] == 1}
    position_kinds = {"position", "pid"}
    position_joints = {a.joint for a in ir.actuators if a.kind in position_kinds}
    # Prefer the authored position servo if both a servo and motor share a joint.
    drives = [(a, aid, scale) for a, (aid, scale) in zip(ir.actuators, part.control, strict=True)
              if a.kind in position_kinds or a.joint not in position_joints]
    driven = {a.joint for a, _, _ in drives}
    requested = {n for _, _, names in keys for n in names}
    external = ((requested & scalar.keys()) - driven - linked_joints(ir)) if passive_object else set()
    missed_drive = requested - driven - external
    # Do not disable (or patch) individual contact pairs. Ensure even a stock
    # model whose global option disabled contact runs with its pair rules on.
    model.opt.disableflags &= ~int(mj.mjtDisableBit.mjDSBL_CONTACT)
    if ir.loop_closures:
        closure_types = (mj.mjtEq.mjEQ_CONNECT, mj.mjtEq.mjEQ_WELD)
        active = np.count_nonzero(data.eq_active & np.isin(model.eq_type, closure_types))
        if model.opt.disableflags & int(mj.mjtDisableBit.mjDSBL_EQUALITY) or active < len(ir.loop_closures):
            return data.qpos[part.q][None].copy(), {"engine": "MuJoCo", "segments": [],
                "self_collision": True, "stopped": "The loaded solver is missing an active loop equality."}
    mj.mj_forward(model, data)
    q_indices = part.q
    native_start = data.qpos[q_indices].copy()
    mass = np.empty((model.nv, model.nv))
    mj.mj_fullM(model, data, mass)
    inertia = {n: max(float(mass[dof, dof]), 1e-8) for n, (_, dof) in scalar.items()}
    reports, frames, states = [], [native_start], [native_start]
    body_names = {b: name for name, b in zip(part.index.body_names, part.index.native_body_ids, strict=True)}
    per_segment = max(12, round(fps * duration / len(keys)))
    failed = None
    for (_, start, _), (label, goal, tested) in pairwise([("home", home, ()), *keys]):
        contacts = set()
        for i in range(1, per_segment * substeps + 1):
            # Ease the target over the first 65%; hold it for the remainder to
            # give the mechanism time to respond. The solver writes all qpos.
            t = min(1., i / (per_segment * substeps * .65))
            command = start + (goal - start) * ((1 - np.cos(np.pi * t)) / 2)
            for actuator, aid, scale in drives:
                n = actuator.joint
                target = command[slices[n][0]]
                q, v = scalar[n]
                if actuator.kind == "effort":
                    target = _bounded_drive(joints[n], inertia[n], target - data.qpos[q], data.qvel[v],
                                            actuator.effort_limit)
                elif actuator.kind == "velocity":
                    limit = actuator.velocity_limit or (joints[n].limits.velocity if joints[n].limits else None) or 1.
                    target = np.clip(20. * (target - data.qpos[q]), -limit, limit)
                data.ctrl[aid] = target * scale
            for n in external:
                q, v = scalar[n]
                data.qfrc_applied[v] = _bounded_drive(joints[n], inertia[n], command[slices[n][0]] - data.qpos[q],
                                                      data.qvel[v], None)
            expected = data.time + model.opt.timestep
            mj.mj_step(model, data)
            if not np.isclose(data.time, expected, rtol=0., atol=1e-9) or not np.isfinite(data.qpos).all():
                failed = f"Simulation stopped in {label}: MuJoCo could not advance a finite state."
                break
            observed = data.qpos[q_indices].copy()
            states.append(observed)
            if i % substeps == 0:
                frames.append(observed)
            for i_contact in range(data.ncon):
                contact = data.contact[i_contact]
                if contact.efc_address >= 0:
                    pair = tuple(sorted(int(model.geom_bodyid[g]) for g in contact.geom if g >= 0))
                    if len(pair) == 2 and pair[0] != pair[1]:
                        contacts.add(pair)
        remaining = []
        for n in tested:
            offset = slices[n][0]
            error = abs(float(goal[offset] - states[-1][offset]))
            unit = "m" if joints[n].type == "prismatic" else "rad"
            if error > (0.0005 if unit == "m" else 0.01):
                remaining.append({"joint": n, "distance": round(error, 7), "unit": unit})
        pairs = [[body_names.get(b) or mj.mj_id2name(model, mj.mjtObj.mjOBJ_BODY, b) or f"body {b}" for b in pair]
                 for pair in sorted(contacts)]
        reports.append({"key": label, "remaining": remaining, "self_contacts": pairs})
        if failed:
            break
    if len(frames) == 1 and len(states) > 1:
        frames.append(states[-1])  # keep the last finite state if a segment stopped early
    show = {"engine": "MuJoCo", "self_collision": True, "segments": reports,
            "loop_closure": _loops(ir, np.asarray(states))}
    if external:
        show["external_pull"] = sorted(external)
    if missed_drive:
        show["undriven"] = sorted(missed_drive)
    if failed:
        show["stopped"] = failed
    return np.asarray(frames), show
