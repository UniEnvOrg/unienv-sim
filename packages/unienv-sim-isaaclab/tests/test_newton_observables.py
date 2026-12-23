"""Check observations across graph replay, resets and a solver rebuild."""
import numpy as np
import pytest

from unienv_sim import NativeElement, Pose
from unienv_sim.conformance.scenes import arm_scene, contact_scene, host, initialize
from unienv_sim.nodes import JointTorqueNode
from unienv_sim.plugins import backends
from unienv_sim.state import fields as f

pytestmark = [pytest.mark.gpu, pytest.mark.newton]


def test_shared_effort_and_partial_checkpoint(isaac_backend, isaac_world):
    w = isaac_world(arm_scene(), physics=isaac_backend, render=False, num_envs=2)
    impl = backends()[isaac_backend].distribution
    arm = JointTorqueNode(w, 'both', impl=impl, entity='arm', joints=['shoulder', 'elbow'])
    elbow = JointTorqueNode(w, 'distal', impl=impl, entity='arm', joints=['elbow'])
    selected = [True, False]

    def effort(node=arm):
        return host(node.get_observation()['effort']).copy()

    for _ in range(2):
        initialize(w)
        arm.after_reload()
        elbow.after_reload()
        assert np.isnan(effort()).all()
        w.write_state({'arm': {f.JOINT_POS: [[.1, .4], [-.1, -.2]]}})
        w.step()
        saved = effort()
        assert np.isfinite(saved).all() and not np.allclose(saved[:, 0], saved[:, 1])
        np.testing.assert_array_equal(saved[:, 1:], effort(elbow))
        # On this fixed-base two-hinge rig the compiled DOFs are shoulder, elbow.
        solver = w.native.backend_manager.backend.solver
        np.testing.assert_array_equal(saved, solver.mjw_data.qfrc_actuator.numpy())
        checkpoint = w.native_state(mask=selected)
        w.step()
        second = effort()
        q = host(w.state()['arm'][f.JOINT_POS]).copy()
        w.reset(mask=selected)
        assert np.isnan(effort()[0]).all()
        np.testing.assert_array_equal(effort()[1], second[1])
        w.write_native_state(checkpoint, mask=selected)
        np.testing.assert_array_equal(effort(), [saved[0], second[1]])
        np.testing.assert_array_equal(host(w.state()['arm'][f.JOINT_POS])[1], q[1])
        w.step()
        np.testing.assert_array_equal(effort()[0], second[0])
        np.testing.assert_array_equal(host(w.state()['arm'][f.JOINT_POS])[0], q[0])


def test_loaded_contact_force_audit(isaac_backend, isaac_world):
    from unienv_sim_isaaclab._upstream import audit_newton_contacts

    scene = contact_scene()
    scene.objects[1].pose = Pose((0., 0., .0899))
    world = isaac_world(scene, physics=isaac_backend, render=False, options={'timestep': .002})
    world.scene.add_native_element(NativeElement('loaded_parity_contacts', 'isaaclab-newton:physics', 'sensor',
                                           {'type': 'contact_group', 'entity': 'box', 'bodies': ['box']}))
    initialize(world)
    for _ in range(60):
        world.step()
    audit = audit_newton_contacts(world)
    assert audit['active_contacts'] == 4
    assert sum(c['force_n'] for c in audit['strongest_contacts']) == pytest.approx(2 * 9.81, rel=.05)
    assert len({tuple(c['shape_ids']) for c in audit['strongest_contacts']}) == 1
    world.write_state({'box': {'root_pose': [[0., 0., .3, 1., 0., 0., 0.]]}})
    world.step()
    assert audit_newton_contacts(world)['active_contacts'] == 0


@pytest.mark.parametrize('kind,rest', [('revolute', 2.62), ('prismatic', .125)])
def test_spring_units(isaac_backend, isaac_world, tmp_path, kind, rest):
    """Generated and referenced physics must give the solver the same SI spring."""
    from unienv_sim import Asset, ObjectSpec, SceneSpec
    from unienv_sim.assets.ir import AssetIR, CollisionGeom, Inertial, Joint, JointLimits, Link, Sphere

    inertia = Inertial(1., inertia=(1., 1., 1., 0., 0., 0.))
    links = (Link('base', inertia, collisions=(CollisionGeom('base', Sphere(.05)),)),
             Link('load', inertia, collisions=(CollisionGeom('load', Sphere(.05)),)))
    joint = Joint('spring', kind, 'base', 'load', Pose((0, 0, .3)), limits=JointLimits(-3., 3.),
                  stiffness=.05, springref=rest, damping=.00125)
    asset = Asset(AssetIR('rig', 'base', links, (joint,)))
    reference = Asset.load(asset.export('usd', tmp_path).path)
    scene = SceneSpec(.002, objects=[ObjectSpec('generated', asset, fixed=True),
                                   ObjectSpec('referenced', reference, Pose((1., 0., 0.)), fixed=True)])
    w = initialize(isaac_world(scene, physics=isaac_backend, render=False))
    sidecar = w.mujoco_sidecar()
    cpu, _ = sidecar.sync(0)
    np.testing.assert_allclose(cpu.qpos_spring, rest, atol=1.e-6)
    np.testing.assert_allclose(cpu.dof_damping, .00125, atol=1.e-7)
    m = w.native.backend_manager.backend.solver.mjw_model
    assert m.nq == 2
    np.testing.assert_allclose(m.qpos_spring.numpy(), rest, atol=1.e-6)
    np.testing.assert_allclose(m.jnt_stiffness.numpy(), .05, atol=1.e-7)
    np.testing.assert_allclose(m.dof_damping.numpy(), .00125, atol=1.e-7)
    # Changes queued after build must also reach the preview without a step.
    w.native_assets['generated'].write_joint_viscous_friction_coefficient_to_sim_index(
        joint_viscous_friction_coeff=.025)
    cpu, _ = sidecar.sync(0)
    np.testing.assert_allclose(sorted(cpu.dof_damping), [.00125, .025], atol=1.e-7)
    np.testing.assert_allclose(m.dof_damping.numpy()[0], cpu.dof_damping)
