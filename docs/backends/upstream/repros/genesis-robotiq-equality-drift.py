"""Measure Genesis 1.5 affine drift from the Robotiq G7 hand probe, without UniEnv."""
import argparse
import json
from pathlib import Path
from xml.etree import ElementTree as ET

import genesis as gs
import mujoco as mj
import numpy as np


# Deterministic, contact-free seed-0 hand pose. Order is native MJCF order.
Q = np.array([.3238461063742332, -.42266302912627846, -.11032802690477306, .8450864946236513,
              .3238461063742332, -.19638208280014446, .16096735737925244, .12098143456220724])
DT = .002


def measure(source, mode):
    gs.init(backend=gs.cpu, precision='32', logging_level='warning')
    reference = mj.MjModel.from_xml_path(str(source))
    data = mj.MjData(reference)
    names = [reference.joint(i).name for i in range(reference.njnt)]
    offsets = reference.qpos0
    tree = ET.parse(source).getroot()
    for mesh in tree.findall('asset/mesh'):
        mesh.set('file', str(source.parent / mesh.get('file')))
    # Install the same scalar position drive and two preload targets with
    # public APIs. Keep original masses, geometry, kinematics and damping.
    tree.remove(tree.find('actuator'))
    knee = tree.find('.//default[@class="spring_link"]/joint')
    for name in ('stiffness', 'springref'):
        knee.attrib.pop(name)
    if mode != 'authored':
        for eq in tree.find('equality'):
            eq.set('solref', '0 1' if mode == 'defaults' else '.005 1')
            eq.set('solimp', '.9 .95 .001' if mode == 'defaults' else '.9999 .9999 .001')
    scene = gs.Scene(sim_options=gs.options.SimOptions(dt=DT, gravity=(0, 0, 0)),
                     rigid_options=gs.options.RigidOptions(enable_neutral_collision=True, enable_adjacent_collision=True),
                     show_viewer=False)
    entity = scene.add_entity(gs.morphs.MJCF(file=tree, visualization=False, collision=False))
    scene.build()
    dofs = [entity.get_joint(name).dofs_idx_local[0] for name in names]
    springs = np.flatnonzero(reference.jnt_stiffness)
    knees = [dofs[i] for i in springs]
    entity.set_dofs_kp([100.], dofs[:1])
    entity.set_dofs_kv([10.], dofs[:1])
    entity.set_dofs_force_range([-5.], [5.], dofs[:1])
    entity.set_dofs_kp(reference.jnt_stiffness[springs], knees)
    entity.set_dofs_kv([0.] * len(knees), knees)
    entity.set_dofs_force_range([-np.inf] * len(knees), [np.inf] * len(knees), knees)
    for delta in (0., .005):
        scene.reset()
        entity.set_dofs_position(Q - offsets, dofs, zero_velocity=True)
        entity.control_dofs_position(reference.qpos_spring[springs] - offsets[springs], knees)
        entity.control_dofs_position([Q[0] + delta - offsets[0]], dofs[:1])
        for i in range(round(.1 / DT)):
            scene.step()
            if i == 0 and not delta:
                velocity = entity.get_dofs_velocity(dofs).cpu().numpy()
                print(json.dumps(dict(genesis=gs.__version__, mode=mode, timestep_s=DT,
                                      joint_names=names, preload_velocity_rad_s=velocity.tolist())))
            # This is only an FK/contact observation of the Genesis state;
            # no MuJoCo integration, forces or pose corrections are used.
            data.qpos[:] = entity.get_dofs_position(dofs).cpu().numpy() + offsets
            mj.mj_fwdPosition(reference, data)
            assert data.ncon == 0, 'contact would invalidate the matched native control'
        errors = data.efc_pos[data.efc_type == int(mj.mjtConstraint.mjCNSTR_EQUALITY)]
        assert len(errors) == 7  # two 3D point loops and one scalar affine equality
        print(json.dumps(dict(genesis=gs.__version__, mode=mode, command_rad=delta,
                              point_gap_um=1e6 * float(np.linalg.norm(errors[:6].reshape(-1, 3), axis=1).max()),
                              affine_gap_urad=1e6 * float(abs(errors[-1])))))
    scene.destroy()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='staged Robotiq hand model.xml (with adjacent assets/)')
    parser.add_argument('--mode', choices=('authored', 'defaults', 'near-hard'), default='authored')
    args = parser.parse_args()
    measure(args.source.resolve(), args.mode)
