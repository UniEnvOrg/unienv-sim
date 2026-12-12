import io
import os
from pathlib import Path
import runpy
from shutil import copyfile, copytree
import tomllib

import numpy as np
import pytest

REPO = Path(__file__).resolve().parents[2]
INTAKE = runpy.run_path(str(REPO / 'scripts/prepare_artvip_intake.py'))


def test_intake_rejects_unpinned_bytes_without_leaving_a_tree(tmp_path):
    def changed(url, *, timeout):
        assert INTAKE['REVISION'] in url and not url.endswith('.py')
        return io.BytesIO(b'changed upstream')

    out = tmp_path / 'intake'
    with pytest.raises(ValueError, match='checksum mismatch'):
        INTAKE['prepare'](out, fetch=changed)
    assert not out.exists()


@pytest.mark.parametrize('name', tuple(INTAKE['ASSETS']))
def test_staged_closure_is_passive_with_authored_mass_and_contact(name, tmp_path):
    root = os.environ.get('UNIENV_SIM_ARTVIP_INTAKE')
    if not root:
        pytest.skip('set UNIENV_SIM_ARTVIP_INTAKE to the pinned intake')
    from pxr import Sdf, Usd, UsdGeom, UsdPhysics, UsdUtils
    from unienv_sim import Asset

    id = Path('fixtures/artvip') / name
    folder = REPO / 'library' / id
    copytree(Path(root) / id / 'source', tmp_path / 'source')
    path = tmp_path / 'asset.usda'
    copyfile(folder / 'asset.usda', path)
    stage = Usd.Stage.Open(str(path))
    assert UsdGeom.GetStageUpAxis(stage) == 'Z'
    assert not stage.GetCompositionErrors()
    layers, assets, missing = UsdUtils.ComputeAllDependencies(Sdf.AssetPath(str(path)))
    assert not missing
    assert {Path(p).suffix for p in assets} <= {'.png'}
    assert all(Path(p).is_relative_to(tmp_path) for p in (*assets, *(l.realPath for l in layers)))
    assert not any(attr.GetName().startswith('omni:scripting:') for p in stage.Traverse() for attr in p.GetAttributes())
    joints = [p for p in stage.Traverse() if p.IsA(UsdPhysics.Joint)]
    assert len(joints) == INTAKE['ASSETS'][name]['drive_count']
    assert all(p.IsA(UsdPhysics.PrismaticJoint) and not p.HasAPI(UsdPhysics.DriveAPI, 'linear') for p in joints)
    physics = tomllib.loads((folder / 'package.toml').read_text())['attribution']['physics']
    ir = Asset.load(path).ir
    assert ir.scene_base is not None
    assert sum(j.name != ir.scene_base for j in ir.movable_joints) == len(joints)
    assert sum(link.inertial.mass for link in ir.links if link.inertial) == pytest.approx(physics['mass_kg'])
    for link in ir.links:
        if link.inertial is None:
            assert not link.visuals and not link.collisions
            continue
        a, b, c, xy, xz, yz = link.inertial.inertia
        values = np.linalg.eigvalsh(((a, xy, xz), (xy, b, yz), (xz, yz, c)))
        assert min(values) > 0. and 2. * max(values) < sum(values)
        for coll in link.collisions:
            assert coll.contact.friction == pytest.approx(physics['friction'])
    if name == 'l_dishwasher_1':
        decal = stage.GetPrimAtPath('/root/E_body_1/P_cbb09d7720a4b93b')
        assert decal.IsA(UsdGeom.Mesh)
        assert UsdPhysics.CollisionAPI(decal).GetCollisionEnabledAttr().Get() is False


@pytest.mark.parametrize('name', tuple(INTAKE['ASSETS']))
def test_portable_colliders_allow_slide_travel_and_support_objects(name, tmp_path):
    root = os.environ.get('UNIENV_SIM_ARTVIP_INTAKE')
    if not root:
        pytest.skip('set UNIENV_SIM_ARTVIP_INTAKE to the pinned intake')
    pytest.importorskip('mujoco')
    from unienv_sim import Asset, ObjectSpec, Pose, RobotSpec, SceneSpec, make_world
    from unienv_sim.assets import Box
    from unienv_sim.conformance.scenes import host, initialize
    from unienv_sim.scene.spec import PhysicsSpec
    from unienv_sim.state import fields, joint_slices
    from unienv_sim.state.kinematics import link_pose_map

    id = Path('fixtures/artvip') / name
    copytree(Path(root) / id / 'source', tmp_path / 'source')
    path = tmp_path / 'asset.usda'
    copyfile(REPO / 'library' / id / 'asset.usda', path)
    asset = Asset.load(path)
    ir = asset.ir
    joints = [j for j in ir.movable_joints if j.name != ir.scene_base]
    geometry = {link.name: link.collisions for link in ir.links}

    # Independent swept-volume test. Physics engines sometimes suppress parent–child
    # contacts, so joint stepping alone would not detect an obstructed slide.
    from scipy.spatial.transform import Rotation

    def volumes(link, transforms):
        parent = transforms[link]
        r = Rotation.from_quat(parent.quat, scalar_first=True)
        for g in geometry[link]:
            assert isinstance(g.geometry, Box)
            center = np.asarray(parent.position) + r.apply(g.origin.position)
            rr = r * Rotation.from_quat(g.origin.quat, scalar_first=True)
            axes = np.abs(rr.as_matrix())
            np.testing.assert_allclose(axes.sum(axis=1), 1., atol=1e-6)
            np.testing.assert_allclose(axes.max(axis=1), 1., atol=1e-6)
            half = axes @ (np.asarray(g.geometry.size) / 2)
            yield center - half, center + half

    sweeps = {}
    for j in joints:
        closed = {m.name: 0. for m in joints}
        others = [m.child for m in joints if m != j] + [j.parent]
        fixed_parts = link_pose_map(ir, closed)
        target = j.limits.upper if j.limits.upper > 0 else j.limits.lower
        opened = link_pose_map(ir, {**closed, j.name: target})
        # Slides translate along X (trays) or Y (bypass panels). The union AABB of each
        # primitive at start and finish is its exact continuous swept box.
        for ((c0, c1), (o0, o1)) in zip(volumes(j.child, fixed_parts), volumes(j.child, opened), strict=True):
            lo, hi = np.minimum(c0, o0), np.maximum(c1, o1)
            sweeps.setdefault(j.name, []).append((lo, hi))
            for other in others:
                for a, b in volumes(other, fixed_parts):
                    assert min(np.minimum(b, hi) - np.maximum(a, lo)) <= 1e-5, (name, j.name, other)

    if name.startswith('wardrobe_'):
        # Also check arbitrary simultaneous positions, not just one door at a time.
        (a, b), (c, d) = [boxes[0] for boxes in sweeps.values()]
        assert max(a[0] - d[0], c[0] - b[0]) == pytest.approx(.018)
        assert sorted(j.limits.upper - j.limits.lower for j in joints) == pytest.approx(
            [.30, .50 if name == 'wardrobe_4' else .30])

    # Drop three 30 mm probes on the left, centre and right of the closed top.
    probe = tmp_path / 'probe.urdf'
    probe.write_text('''<robot name="probe"><link name="body">
      <inertial><mass value="0.03"/><inertia ixx="0.0000027" ixy="0" ixz="0" iyy="0.0000027" iyz="0" izz="0.0000027"/></inertial>
      <collision><geometry><sphere radius="0.015"/></geometry></collision>
      </link></robot>''')
    top = {'cabinet_4': .4948, 'l_dishwasher_1': .470, 'wardrobe_4': 2.2941, 'wardrobe_8': 2.2941}[name]
    loads = [ObjectSpec(f'probe_{i}', str(probe), pose=Pose((0., y, top + .12)))
             for i, y in enumerate((-.13, 0., .13))]
    scene = SceneSpec(.01, robots=[RobotSpec('fixture', asset)], objects=loads,
                      physics=PhysicsSpec(gravity=(0., 0., -9.81)))
    world = make_world(scene, physics='mujoco', seed=0)
    try:
        initialize(world)
        for _ in range(220):
            world.step()
        for load in loads:
            z = host(world.body_poses(load.name))[0, 0, 2]
            assert z == pytest.approx(top + .015, abs=.002), (name, load.name, z)
        slices = joint_slices(world.asset_ir('fixture'))
        position = host(world.state()['fixture'][fields.JOINT_POS])
        for joint in joints:
            index = slices[joint.name][0]
            for q in np.linspace(joint.limits.lower, joint.limits.upper, 9):
                sample = position.copy()
                sample[0, index] = q
                world.write_state({'fixture': {fields.JOINT_POS: world.backend.asarray(sample, device=world.device)}})
                world.step()
                assert host(world.state()['fixture'][fields.JOINT_POS])[0, index] == pytest.approx(q, abs=.001)
            world.write_state({'fixture': {fields.JOINT_POS: world.backend.asarray(position, device=world.device)}})
    finally:
        world.close()
