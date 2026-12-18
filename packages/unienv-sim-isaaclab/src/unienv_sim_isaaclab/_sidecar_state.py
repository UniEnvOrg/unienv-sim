"""Read Newton's public joint state before the next MJWarp substep consumes it."""
import mujoco as mj
import numpy as np
from newton import JointType

from . import _lab_api as lab


def _pose(xyzw):
    return xyzw[[0, 1, 2, 6, 3, 4, 5]].astype(float)


def _inverse(pose):
    out = np.empty(7)
    mj.mju_negPose(out[:3], out[3:], pose[:3], pose[3:])
    return out


def _compose(a, b):
    out = np.empty(7)
    mj.mju_mulPose(out[:3], out[3:], a[:3], a[3:], b[:3], b[3:])
    return out


def _rotate(q, v):
    out = np.empty(3)
    mj.mju_rotVecQuat(out, v, q)
    return out


def written_state(world, solver, row, m, d):
    """The cloner repeats one template. SolverMuJoCo updates qpos/qvel only at step entry."""
    model, state = lab.newton_model(world), lab.state_0(world)
    n = world.batch_size

    def read(array, count):
        width = count // n
        return array[row * width:(row + 1) * width].numpy()

    nj, nq, nv = model.joint_count, model.joint_coord_count, model.joint_dof_count
    q, v = read(state.joint_q, nq), read(state.joint_qd, nv)
    q_start = read(model.joint_q_start, nj) - row * (nq // n)
    v_start = read(model.joint_qd_start, nj) - row * (nv // n)
    child = read(model.joint_X_c, nj)
    parent = read(model.joint_X_p, nj)
    types = read(model.joint_type, nj)
    widths = read(model.joint_dof_dim, nj).sum(axis=1)
    ref = getattr(getattr(model, 'mujoco', None), 'dof_ref', None)
    if ref is not None:
        ref = read(ref, nv)
    for j, (p, u) in enumerate(zip(solver.mj_q_start.numpy(), solver.mj_qd_start.numpy(), strict=True)):
        if p < 0 or not widths[j]:  # loop or fixed joint
            continue
        a, b = q_start[j], v_start[j]
        if types[j] == JointType.FREE:
            # Parent-frame COM velocity -> world origin velocity and body angular velocity.
            anchor = _pose(parent[j])
            pose = _compose(_compose(anchor, _pose(q[a:a+7])), _inverse(_pose(child[j])))
            d.qpos[p:p+7] = pose
            omega = _rotate(anchor[3:], v[b+3:b+6])
            body = m.jnt_bodyid[m.dof_jntid[u]]
            offset = _rotate(pose[3:], m.body_ipos[body])
            d.qvel[u:u+3] = _rotate(anchor[3:], v[b:b+3]) - np.cross(omega, offset)
            d.qvel[u+3:u+6] = _rotate(_inverse(pose)[3:], omega)
        elif types[j] == JointType.BALL:
            anchor = _pose(child[j])
            r = np.r_[np.zeros(3), np.roll(q[a:a+4], 1)]
            d.qpos[p:p+4] = _compose(_compose(anchor, r), _inverse(anchor))[3:]
            d.qvel[u:u+3] = _rotate(_compose(anchor, _inverse(r))[3:], v[b:b+3])
        else:
            width = widths[j]
            d.qpos[p:p+width] = q[a:a+width] + (ref[b:b+width] if ref is not None else 0.)
            d.qvel[u:u+width] = v[b:b+width]
    if m.nmocap:
        for k, joint in enumerate(solver.mjc_mocap_to_newton_jnt.numpy()[row]):
            if joint >= 0:
                j = joint - row * (nj // n)
                anchor = _pose(parent[j])
                # A kinematic free root can be compiled as a mocap body.
                # Its pose includes joint motion, unlike fixed mocap roots.
                if types[j] == JointType.FREE:
                    a = q_start[j]
                    anchor = _compose(anchor, _pose(q[a:a+7]))
                pose = _compose(anchor, _inverse(_pose(child[j])))
                d.mocap_pos[k], d.mocap_quat[k] = pose[:3], pose[3:]
    # MJWarp's timestep is assigned by step(), not at template compilation.
    m.opt.timestep = lab.solver_dt(world)
    if not world._checkpoint_contact_rows[row]:
        d.qacc_warmstart.fill(0.)
