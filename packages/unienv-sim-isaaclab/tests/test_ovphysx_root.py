"""Floating articulation roots must be selected by the IR, not by the PhysX tree heuristic."""
from dataclasses import replace
import os

import numpy as np
import pytest


def test_floating_ovphysx_root_is_body(tmp_path, monkeypatch):
    usd = pytest.importorskip('pxr.Usd')
    physics = pytest.importorskip('pxr.UsdPhysics')
    from unienv_sim import Asset, Pose
    from unienv_sim.assets import AssetIR, Box, CollisionGeom, Inertial, Joint, JointLimits, Link
    from unienv_sim_isaaclab._usd import spawn_physics

    monkeypatch.setenv('UNIENV_SIM_CACHE', str(tmp_path / 'cache'))
    mass = Inertial(.1, inertia=(.001, .001, .001, 0., 0., 0.))
    link = Link('base', mass, collisions=(CollisionGeom('box', Box((.02, .02, .02))),))
    joint = Joint('axis', 'revolute', 'base', 'arm', Pose((0., 0., .1)), limits=JointLimits(-1., 1.))
    asset = Asset(AssetIR('tool', 'base', (link, replace(link, name='arm')), (joint,)))
    stage = usd.Stage.CreateInMemory()
    links, *_ = spawn_physics(stage, '/Tool', asset.handle('ovphysx', 'physics'),
                              (0., 0., 0., 1., 0., 0., 0.), False, consumer='ovphysx')
    assert [p for p in stage.Traverse() if p.HasAPI(physics.ArticulationRootAPI)] == [links['base']]
    assert links['base'].HasAPI(physics.RigidBodyAPI)


_PINS = {
    'computer_terminal_pos_c01': 'c3e69f0c0866ba26011a2018889eee2b2289288b28aead42076dec0a1214fddc',
    'equipment_machine_vise_c01': 'bcd4d3a4c934e978d9a650e48744378fafebbb64cc30217587654c2ea6d812b8',
}


def _native_poses(world, key, names):
    # world.body_poses may use FK from the reported root. Check the actual links too.
    import warp as wp
    from ovphysx.types import TensorType

    view = world.native_assets[key].root_view
    assert view.body_names[0] == 'L0_' + world.asset_ir(key).root
    order = [view.body_names.index(f'L{i}_{name}') for i, name in enumerate(names)]
    physics = world.native.backend_manager.get_physx_instance()
    binding = physics.create_tensor_binding(prim_paths=view.prim_paths, tensor_type=TensorType.ARTICULATION_LINK_POSE)
    try:
        buf = wp.zeros(binding.shape, dtype=wp.float32, device=world.device)
        binding.read(buf)
        return buf.numpy()[0, order][:, [0, 1, 2, 6, 3, 4, 5]]
    finally:
        binding.destroy()


@pytest.mark.gpu
def test_floating_ovphysx_root_matches_mujoco(isaac_backend):
    """Run separately with the two pinned packages cached and UNIENV_TEST_MUJOCO_PYTHON set."""
    if isaac_backend != 'ovphysx' or not os.getenv('UNIENV_TEST_OVPHYSX_ROOT') or not os.getenv('UNIENV_TEST_MUJOCO_PYTHON'):
        pytest.skip('Set UNIENV_TEST_OVPHYSX_ROOT=1 and UNIENV_TEST_MUJOCO_PYTHON with cached pins')
    from unienv_sim import Asset, ObjectSpec, PhysicsSpec, Pose, SceneSpec, make_world
    from unienv_sim.conformance.scenes import host, initialize
    from unienv_sim.remote import HostConfig
    from unienv_sim.state import fields as f
    from unienv_sim_assets.resolver import load

    objects = []
    for i, (key, digest) in enumerate(_PINS.items()):
        ref = f'hf://UniEnvOrg/unienv-sim-assets/objects/simready/{key}@0.1.1#sha256:{digest}'
        ir = load(ref, strict=True, offline=True).intrinsic_ir
        # Discard only the standalone USD world placement; test ObjectSpec placement instead.
        base = ir.standalone_scene_base
        joints = tuple(replace(j, origin=Pose()) if j is base else j for j in ir.joints)
        objects.append(ObjectSpec(key, Asset(replace(ir, joints=joints)), pose=Pose((i * 2., 0., .5))))

    def run(backend, device):
        host_config = HostConfig(interpreter=os.environ["UNIENV_TEST_MUJOCO_PYTHON"]) if backend == "mujoco" else None
        world = make_world(SceneSpec(.005, objects=objects, physics=PhysicsSpec(gravity=(0., 0., 0.))),
                           physics=backend, device=device, num_envs=1,
                           physics_host=host_config,
                           render=False, seed=0, options={'timestep': .005})
        samples = []
        try:
            initialize(world, seed=0)
            for phase in ('spawn', 'write', 'step', 'reset'):
                if phase == 'write':
                    for key in _PINS:
                        pose = host(world.state()[key][f.ROOT_POSE]).copy()
                        pose[0, :3] += [.125, 0., .25]
                        world.write_state({key: {f.ROOT_POSE: pose}})
                elif phase == 'step':
                    world.step()
                elif phase == 'reset':
                    world.reset(seed=0)
                for key in _PINS:
                    poses = host(world.body_poses(key))[0].copy()
                    if backend == 'ovphysx':
                        names = [link.name for link in world.asset_ir(key).links]
                        np.testing.assert_allclose(_native_poses(world, key, names), poses, atol=2e-5)
                    samples.append(poses)
            return np.concatenate(samples)
        finally:
            world.close()

    expected = run('mujoco', 'cpu')
    np.testing.assert_allclose(run('ovphysx', 'cuda:0'), expected, atol=1e-4)
