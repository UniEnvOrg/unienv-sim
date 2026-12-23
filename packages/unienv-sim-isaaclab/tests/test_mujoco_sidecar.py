"""Newton rigid query copies, including opt-in pinned UCMA assets."""
from dataclasses import replace
from itertools import product
import json
import os
from pathlib import Path
from time import perf_counter

import numpy as np
import pytest

from unienv_sim import Asset, ContactPairsSpec, ObjectSlot, ObjectSpec, Pose, RobotSpec, SceneSpec
from unienv_sim.conformance.scenes import arm_scene, contact_scene, initialize
from unienv_sim.errors import UnsupportedError
from unienv_sim_isaaclab._identity import mjwarp_solver

pytestmark = [pytest.mark.gpu, pytest.mark.newton]
_DT = .00202
_OPTIONS = dict(timestep=_DT, solver=dict(enable_multiccd=True, cone='elliptic', impratio=10.,
                                         iterations=100, ls_iterations=50, tolerance=1.e-8))


def _poses(world, sidecar):
    """Compare to current Newton State, *not* MJWarp's pre-integration geom_xpos."""
    import mujoco as mj
    from scipy.spatial.transform import Rotation

    manager = world.native.backend_manager
    mapping = mjwarp_solver(world).mjc_geom_to_newton_shape.numpy()
    model = manager.backend.model
    bodies = manager.backend.state_0.body_q.numpy().astype(float)
    owners = model.shape_body.numpy()
    local = model.shape_transform.numpy().astype(float)
    errors = []
    for row, shapes in enumerate(mapping):
        m, d = sidecar.sync(row)
        assert np.all(shapes >= 0) and len(shapes) == m.ngeom
        parents = owners[shapes]
        roots = np.vstack((bodies, [0., 0., 0., 0., 0., 0., 1.]))[parents]
        base = Rotation.from_quat(roots[:, 3:])
        xyz = roots[:, :3] + base.apply(local[shapes, :3])
        rot = base * Rotation.from_quat(local[shapes, 3:])
        # MuJoCo recentres mesh vertices and aligns their principal axes.
        mesh = m.geom_type == mj.mjtGeom.mjGEOM_MESH
        if np.any(mesh):
            ids = m.geom_dataid[mesh]
            xyz[mesh] += rot[mesh].apply(m.mesh_pos[ids])
            rot[mesh] = rot[mesh] * Rotation.from_quat(np.roll(m.mesh_quat[ids], -1, axis=1))
        actual = Rotation.from_matrix(d.geom_xmat.reshape(-1, 3, 3))
        errors.append((np.max(np.linalg.norm(xyz - d.geom_xpos, axis=1)), np.max((actual.inv() * rot).magnitude())))
    return np.max(errors, axis=0)


def _pair(sidecar, ids):
    return tuple(sorted(map(sidecar.identity, ids)))


def _native_pairs(sidecar, data, *, inactive=None):
    result = [{} for _ in range(data.nworld)]
    n = int(data.nacon.numpy()[0])
    assert n <= data.naconmax and not data.overflow.numpy().any()
    contact = data.contact
    arrays = contact.worldid, contact.geom, contact.efc_address, contact.dist, contact.includemargin
    for i, ids, address, dist, margin in zip(*(a.numpy()[:n] for a in arrays), strict=True):
        if min(ids) < 0:
            continue
        pair = _pair(sidecar, ids)
        if address[0] >= 0:
            result[i][pair] = min(result[i].get(pair, np.inf), float(dist))
        elif inactive is not None and 0 <= dist - margin <= 5e-5:
            inactive.add((i, pair))
    return result


def _compare(sidecar, rows):
    import mujoco as mj

    errors = []
    for i, expected in enumerate(rows):
        m, d = sidecar.env(i)
        actual = {_pair(sidecar, c.geom) for c in d.contact if c.efc_address >= 0 and min(c.geom) >= 0}
        assert actual == set(expected), (i, actual, expected)
        for (a, b), distance in expected.items():
            pairs = product(sidecar.geom_ids(*a), sidecar.geom_ids(*b))
            cpu = min(mj.mj_geomDistance(m, d, x, y, 1., None) for x, y in pairs if x != y)
            errors.append(abs(cpu - distance))
    return max(errors, default=0.)


def _scratch_forward(solver):
    import mujoco_warp as mjw
    import warp as wp

    src = solver.mjw_data
    with wp.ScopedDevice(src.qpos.device):
        scratch = mjw.make_data(solver.mj_model, nworld=src.nworld, naconmax=src.naconmax, njmax=src.njmax)
        for field in ('time', 'qpos', 'qvel', 'act', 'ctrl', 'mocap_pos', 'mocap_quat', 'eq_active',
                      'qacc_warmstart', 'qfrc_applied', 'xfrc_applied', 'history', 'userdata'):
            wp.copy(getattr(scratch, field), getattr(src, field))
        mjw.forward(solver.mjw_model, scratch)
    return scratch


def _snapshot(world):
    from unienv_sim.conformance.scenes import host

    reading = world.contact_pairs()
    assert host(reading.valid).all()
    assert not host(reading.native_overflow).any() and not host(reading.overflow).any()
    names = world.contact_pair_names
    a, b, dist = map(host, (reading.a, reading.b, reading.dist))
    return [{(names[a[i, k]], names[b[i, k]]): float(dist[i, k]) for k in range(count)}
            for i, count in enumerate(host(reading.count))]


def _first_step(world, sidecar, rows):
    """Check the reset/write conversion against the first native solve, without mutating Newton."""
    import mujoco as mj

    for row in rows:
        m, d = sidecar.sync(row)
        assert not d.qacc_warmstart.any()
        mj.mj_fwdVelocity(m, d)
    world.step()
    data = mjwarp_solver(world).mjw_data
    # xpos and cvel are pre-integration. Recover the expected *post*-step
    # qpos independently using the solved velocity (implicitfast).
    xyz, cv = data.xpos.numpy(), data.cvel.numpy()
    q, v = data.qpos.numpy(), data.qvel.numpy()
    for row in rows:
        m, d = sidecar.env(row)
        np.testing.assert_allclose(d.xpos, xyz[row], atol=1e-5, rtol=0)
        np.testing.assert_allclose(d.cvel, cv[row], atol=1e-5, rtol=0)
        np.testing.assert_allclose(d.mocap_pos, data.mocap_pos.numpy()[row], atol=1e-5, rtol=0)
        np.testing.assert_allclose(d.mocap_quat, data.mocap_quat.numpy()[row], atol=1e-5, rtol=0)
        integrated = d.qpos.copy()
        mj.mj_integratePos(m, integrated, v[row].astype(float), m.opt.timestep)
        # Include parked objects at million-metre coordinates: round once to the device precision.
        np.testing.assert_allclose(integrated.astype(np.float32), q[row], atol=1e-5, rtol=0)


def _preview(world):
    import mujoco as mj

    sidecar = world.mujoco_sidecar()
    # Still require trajectory parity on the finger close even if a mesh
    # could encounter the documented CPU/MJWarp narrow-phase discrepancy.
    assert not any(item.affects_preview and item.what != 'mesh_narrow_phase' for item in sidecar.differences)
    m, d = sidecar.sync(0)
    errors = []
    for _ in range(50):
        mj.mj_step(m, d)
        world.step()
        qpos = mjwarp_solver(world).mjw_data.qpos.numpy()[0]
        errors.append(np.max(np.abs(d.qpos - qpos)))
    print('sidecar_preview_max', max(errors))
    assert max(errors) < 1e-3


def _check_contact_fields(sidecar, solver):
    import mujoco as mj

    model = solver.mjw_model
    copies = [sidecar.env(i)[0] for i in range(solver.mjw_data.nworld)]
    for m in copies:
        assert m.opt.enableflags == model.opt.enableflags
        assert m.opt.disableflags == (model.opt.disableflags | mj.mjtDisableBit.mjDSBL_ISLAND)
    for name in ('geom_margin', 'geom_gap', 'geom_solref', 'geom_solimp', 'geom_friction',
                 'geom_condim', 'geom_priority', 'geom_contype', 'geom_conaffinity', 'geom_size',
                 'geom_rbound', 'geom_aabb', 'geom_pos', 'geom_quat', 'geom_dataid', 'body_ipos',
                 'body_iquat', 'body_rootid', 'body_weldid', 'mesh_vert'):
        source = getattr(model, name).numpy()
        for i, m in enumerate(copies):
            if name in sidecar.copied_model_fields:
                expected = source[i % len(source)]
            else:
                expected = source
            actual = getattr(m, name)
            np.testing.assert_array_equal(actual, expected.reshape(actual.shape), err_msg=name)


def _check_midphase(m, d):
    """All contact points (even inactive gap predictions) must survive BVH culling."""
    import mujoco as mj

    def contacts():
        return sorted((tuple(sorted(c.geom)), c.dist, c.efc_address >= 0) for c in d.contact)

    original = m.opt.disableflags
    assert not original & mj.mjtDisableBit.mjDSBL_MIDPHASE
    with_midphase = contacts()
    try:
        m.opt.disableflags |= mj.mjtDisableBit.mjDSBL_MIDPHASE
        mj.mj_fwdPosition(m, d)
        assert contacts() == with_midphase
    finally:
        m.opt.disableflags = original
        mj.mj_fwdPosition(m, d)


def _audit(world, *, steps=1):
    solver = mjwarp_solver(world)
    sidecar = world.mujoco_sidecar()
    assert sidecar is world.mujoco_sidecar()
    assert not any(d.what in ('unresolved_identity', 'model_field') for d in sidecar.differences)
    assert world.native.cfg.physics.num_substeps == 1
    _first_step(world, sidecar, range(world.batch_size))
    for _ in range(steps - 1):
        world.step()
    pos, angle = _poses(world, sidecar)
    _check_contact_fields(sidecar, solver)
    for i in range(world.batch_size):
        _check_midphase(*sidecar.env(i))

    def timed(forward):
        start = perf_counter()
        for _ in range(10):
            for i in range(world.batch_size):
                sidecar.sync(i, forward=forward)
        return (perf_counter() - start) * 100 / world.batch_size

    from unienv_sim_isaaclab._sidecar_bvh import BodyBvh
    trees = BodyBvh(solver.mj_model)
    models = [sidecar.env(i)[0] for i in range(world.batch_size)]
    start = perf_counter()
    for _ in range(10):
        for model in models:
            trees.refit(model)
    refit_ms = (perf_counter() - start) * 100 / world.batch_size
    copy_ms, ms = timed(None), timed('position')
    # qpos after step k-1 is the configuration used by step k's solve.
    world.step()
    rows = _native_pairs(sidecar, solver.mjw_data)
    dist = _compare(sidecar, rows)
    snapshot = _snapshot(world)
    assert snapshot == rows
    snapshot_dist = _compare(sidecar, snapshot)
    for i in range(world.batch_size):
        sidecar.sync(i)
    scratch = _native_pairs(sidecar, _scratch_forward(solver))
    post = _compare(sidecar, scratch)
    print('sidecar_audit', dict(geoms=solver.mj_model.ngeom, fields=len(sidecar.copied_model_fields),
                               pos=float(pos), rad=float(angle), copy_ms=copy_ms, ms=ms, pairs=sum(map(len, rows)),
                               refit_ms=refit_ms, dist=dist, snapshot_dist=snapshot_dist, post=post,
                               differences=sorted({d.what for d in sidecar.differences})))
    assert pos < 1e-5 and angle < 1e-4
    assert ms < 5
    assert max(dist, snapshot_dist, post) < 1.e-4
    return snapshot


def _room(path, n):
    """UCMA tabletop with two parked alternatives of the same convex hull."""
    import xml.etree.ElementTree as ET
    from scipy.spatial import ConvexHull
    from unienv_sim.assets import AssetIR, Box, CollisionGeom, Inertial, Link, TriangleMesh

    xml = ET.parse(path / 'pair.xml')
    box = xml.find('worldbody/geom')
    points = np.fromstring(xml.find('asset/mesh').get('vertex'), sep=' ').reshape(-1, 3)
    hull = ConvexHull(points)
    faces = hull.simplices.copy()
    a, b, c = points[faces].transpose(1, 0, 2)
    swap = np.sum(np.cross(b-a, c-a) * hull.equations[:, :3], axis=1) < 0
    faces[swap] = faces[swap, ::-1]
    mesh = TriangleMesh(tuple(map(tuple, points)), tuple(map(tuple, faces.tolist())))
    poses = np.loadtxt(path / 'poses.csv', delimiter=',')[:n]

    def obj(name, geom, pose, fixed):
        col = CollisionGeom(name, geom, mesh_approximation=None if fixed else 'convex_hull')
        link = Link('root', Inertial(1., inertia=(.002, .002, .003, 0., 0., 0.)), collisions=(col,))
        return ObjectSpec(name, Asset(AssetIR(name, 'root', (link,))), fixed=fixed,
                          pose=Pose(tuple(pose[:3]), tuple(pose[3:])))

    top = obj('top', Box(tuple(np.fromstring(box.get('size'), sep=' ') * 2)),
              np.fromstring(box.get('pos') + ' ' + box.get('quat'), sep=' '), True)
    slot = ObjectSlot('hull', [obj(name, mesh, poses[0], False) for name in ('first', 'other')],
                      mode='park', p=[.5, .5])
    return SceneSpec(_DT, objects=[top], slots=[slot]), {'hull': {'root_pose': poses.astype(np.float32)}}


def _case(key):
    if not (manifest := os.environ.get('UNIENV_SIDECAR_CASES')):
        pytest.skip('set UNIENV_SIDECAR_CASES to JSON mapping rig names to local trees and room to the slot directory')
    return Path(json.loads(Path(manifest).read_text())[key])


def _with_readback(scene):
    return replace(scene, contact_pairs=ContactPairsSpec())


@pytest.mark.parametrize('n', [1, 8])
@pytest.mark.parametrize('case', ['room', 'franka_hand', 'shadow_hand', 'dex3', 'wuji2', 'sharpa_wave',
                                  'gen3', 'iiwa14', 'ur5e', 'xarm7'])
def test_sidecar_ucma(isaac_backend, isaac_world, n, case):
    path = _case(case)
    if case == 'room':
        scene, patch = _room(path, n)
    else:
        scene, patch = SceneSpec(_DT, robots=[RobotSpec('rig', Asset.load(path))]), None
    scene = _with_readback(scene)
    w = initialize(isaac_world(scene, physics=isaac_backend, num_envs=n, seed=123, render=False, options=_OPTIONS))
    if patch:
        w.write_state(patch)
    _audit(w)
    if case == 'room':
        assert any(d.what == 'parked_slots' and d.affects_preview for d in w.mujoco_sidecar().differences)
    if case == 'ur5e':
        import mujoco as mj

        # wrist_2_link mesh: template's geom orientation matches its compiled
        # inertia, but not the per-world principal axes recomputed by Newton.
        template = mjwarp_solver(w).mj_model
        assert mj.mjtSameFrame.mjSAMEFRAME_INERTIAROT in template.geom_sameframe
        m, _ = w.mujoco_sidecar().env(0)
        assert not (m.body_sameframe.any() or m.geom_sameframe.any() or m.site_sameframe.any())
    if case == 'franka_hand':
        # Both finger pairs close while the arms hold their original targets.
        ids = [i for i, a in enumerate(w.asset_ir('rig').actuators) if 'finger' in a.joint]
        assert len(ids) == 4
        w.set_actuator_targets('rig', 'position', np.full((n, 4), .005), actuator_ids=ids)
        w.step()
        _preview(w)


def _world(scene, backend, create, n=1):
    return initialize(create(replace(scene, control_dt=_DT), physics=backend, num_envs=n,
                             seed=123, render=False, options=_OPTIONS))


def test_sidecar_row_isolation_and_write(isaac_backend, isaac_world):
    from unienv_sim_isaaclab.components import BodyProperties

    w = _world(contact_scene(), isaac_backend, isaac_world, 2)
    assert w.capabilities.mujoco_sidecar
    sidecar = w.mujoco_sidecar()
    with pytest.raises(ValueError):
        sidecar.sync(-1)
    props = BodyProperties(w)
    props.set('box', 'friction', [[.35], [.72]])
    props.set('box', 'mass', [[.5], [1.25]])
    w.step()
    w.write_state({'box': {'root_pose': [[.1, .25, .5, .5, .5, .5, .5]],
                           'root_twist': [[.3, .1, .5, .4, .25, .75]]}}, mask=[False, True])
    _first_step(w, sidecar, [1])
    assert {'opt.impratio_invsqrt', 'opt.timestep', 'geom_friction', 'body_mass'} <= set(sidecar.copied_model_fields)
    m, d = sidecar.sync(0)
    other, other_data = sidecar.sync(1)
    assert m is not other and d is not other_data and sidecar.env(0)[0] is m
    gid, = (i for i in range(m.ngeom) if sidecar.identity(i)[0] == 'box')
    bid, = sidecar.body_ids('box', 'box')
    assert sidecar.body_identity(bid) == ('box', 'box')
    assert gid in sidecar.geom_ids(*sidecar.identity(gid))
    assert m.body_mass[bid] == pytest.approx(.5) and other.body_mass[bid] == pytest.approx(1.25)
    assert m.geom_friction[gid, 0] == pytest.approx(.35) and other.geom_friction[gid, 0] == pytest.approx(.72)
    solver = mjwarp_solver(w)
    original = solver.mj_model.body_mass.copy()
    m.body_mass[bid] = 100.
    d.qpos.fill(0.)
    assert other.body_mass[bid] == pytest.approx(1.25)
    np.testing.assert_array_equal(original, solver.mj_model.body_mass)
    with pytest.raises(ValueError, match='forward'):
        sidecar.sync(0, forward='unknown')
    d.geom_xpos.fill(np.nan)
    sidecar.sync(0, forward=None)
    assert np.isnan(d.geom_xpos).all()
    assert m.body_mass[bid] == pytest.approx(.5)
    np.testing.assert_array_equal(d.qpos, solver.mjw_data.qpos.numpy()[0])
    props.set('box', 'mass', [[.8], [2.]])
    w.step()
    sidecar.sync(0)
    assert m.body_mass[bid] == pytest.approx(.8) and other.body_mass[bid] == pytest.approx(1.25)
    assert np.isfinite(d.geom_xpos).all()
    w.reset(mask=[True, False])
    _first_step(w, sidecar, [0])
    w.close()
    with pytest.raises(RuntimeError, match='invalidated'):
        sidecar.sync(0)


def test_sidecar_arm_preview(isaac_backend, isaac_world):
    w = _world(arm_scene(), isaac_backend, isaac_world)
    w.write_state({'arm': {'joint_pos': [[.2, .4]], 'joint_vel': [[-.2, .3]]}})
    sidecar = w.mujoco_sidecar()
    _first_step(w, sidecar, [0])
    m, d = sidecar.sync(0)
    joint, = sidecar.joint_ids('arm', 'elbow')
    assert sidecar.joint_identity(joint) == ('arm', 'elbow')
    for link in ('upper', 'lower'):
        gid, = sidecar.geom_ids('arm', link, link + '_bar')
        assert sidecar.body_identity(m.geom_bodyid[gid]) == ('arm', link)
    assert m.opt.impratio == pytest.approx(10.)
    assert m.opt.timestep == pytest.approx(_DT)
    assert m.opt.tolerance == pytest.approx(1e-6)
    assert 'actuator_gainprm' in sidecar.copied_model_fields
    np.testing.assert_array_equal(d.ctrl, mjwarp_solver(w).mjw_data.ctrl.numpy()[0])
    _preview(w)


def test_sidecar_contacts(isaac_backend, isaac_world):
    w = _world(_with_readback(contact_scene()), isaac_backend, isaac_world)
    w.write_state({'box': {'root_pose': [[0., 0., .0895, 1., 0., 0., 0.]]}})
    rows = _audit(w)
    assert len(rows[0]) == 1
    assert sum(c.efc_address >= 0 for c in w.mujoco_sidecar().env(0)[1].contact) >= 4


def test_sidecar_contact_snapshot(isaac_backend, isaac_world):
    # Include the first solve after a write, before ordinary stepped-row sync.
    scene = _with_readback(contact_scene())
    w = _world(scene, isaac_backend, isaac_world)
    w.write_state({'box': {'root_pose': [[0., 0., .0895, 1., 0., 0., 0.]]}})
    sidecar = w.mujoco_sidecar()
    sidecar.sync(0)
    w.step()
    rows = _snapshot(w)
    assert rows == _native_pairs(sidecar, mjwarp_solver(w).mjw_data)
    assert len(rows[0]) == 1
    assert _compare(sidecar, rows) < 1.e-4


def test_sidecar_refuses_deformables(isaac_backend, isaac_world):
    from unienv_sim import ClothGrid, DeformableSpec

    cloth = DeformableSpec('cloth', 'cloth', ClothGrid((.2, .2), (3, 3)))
    w = initialize(isaac_world(SceneSpec(.01, deformables=[cloth]), physics=isaac_backend, render=False))
    with pytest.raises(UnsupportedError, match='deformables'):
        w.mujoco_sidecar()


def test_sidecar_resting_normal_force(isaac_backend, isaac_world):
    """The current per-world mass matrix, not the template statistic, scales the solve."""
    import mujoco as mj
    import mujoco_warp as mjw
    import warp as wp

    w = initialize(isaac_world(contact_scene(), physics=isaac_backend, render=False, num_envs=2,
                               options={'timestep': .002}))
    from unienv_sim_isaaclab.components import BodyProperties

    masses = np.array([.5, 2.])
    BodyProperties(w).set('box', 'mass', masses[:, None])
    w.step()  # publish randomized masses to the solver before sync
    w.write_state({'box': {'root_pose': np.tile([0., 0., .0899, 1., 0., 0., 0.], (2, 1)),
                           'root_twist': np.zeros((2, 6))}})
    solver = mjwarp_solver(w)
    sidecar = w.mujoco_sidecar()
    forces = []
    for row in range(w.batch_size):
        m, d = sidecar.sync(row, forward='full')
        assert 'dof_armature' in sidecar.copied_model_fields
        np.testing.assert_array_equal(m.dof_armature, solver.mjw_model.dof_armature.numpy()[row])
        assert sum(c.efc_address >= 0 for c in d.contact) >= 4
        out = np.empty(6)
        total = 0.
        for i, contact in enumerate(d.contact):
            if contact.efc_address >= 0:
                mj.mj_contactForce(m, d, i, out)
                total += out[0]
        forces.append(total)
    w.step()
    data = solver.mjw_data
    n = int(data.nacon.numpy()[0])
    with wp.ScopedDevice(data.qpos.device):
        ids = wp.array(np.arange(n, dtype=np.int32))
        output = wp.empty(n, dtype=wp.spatial_vector)
        mjw.contact_force(solver.mjw_model, data, ids, False, output)
    native = np.bincount(data.contact.worldid.numpy()[:n], weights=output.numpy()[:, 0], minlength=w.batch_size)
    print('sidecar_force', forces, 'mjwarp', native)
    np.testing.assert_allclose(forces, native, rtol=.05)
    np.testing.assert_allclose(forces, masses * 9.81, rtol=.05)


@pytest.mark.parametrize('linear', [False, True])
def test_sidecar_preview_limits(isaac_backend, isaac_world, linear):
    from unienv_sim import make_env
    from unienv_sim.nodes import ActuatorTargetNode, CommandLatency

    scene = arm_scene()
    if linear:
        scene = replace(scene, robots=[replace(scene.robots[0], target_interpolation='linear')])
    w = isaac_world(scene, physics=isaac_backend, render=False,
                    options={'timestep': .002, 'newton_contact_pipeline': 'newton'})
    nodes = [ActuatorTargetNode(w, 'drive', 'arm')]
    if not linear:
        nodes.append(CommandLatency(w, 'arm', {'bend': .003, 'raise': 0.}))
    with make_env(w, nodes) as env:
        env.reset()
        with pytest.warns(RuntimeWarning, match='sidecar.differences') as warnings:
            sidecar = w.mujoco_sidecar()
            sidecar.sync(0)
            sidecar.sync(0)
        assert len(warnings) == 1
        assert {'newton_contacts', 'scheduled_targets'} <= {d.what for d in sidecar.differences if d.affects_preview}


def _settled_slot_frame(sidecar, data, slots, *, world=None):
    """Only the tabletop fixture allows a witnessed MJWarp mesh near-miss."""
    import mujoco as mj

    inactive = set()
    rows = _native_pairs(sidecar, data, inactive=inactive)
    if world is not None:
        assert _snapshot(world) == rows  # no tolerance for the readback itself
    matched, missed = set(), set()
    for i, expected in enumerate(rows):
        m, d = sidecar.env(i)
        actual = {}
        for contact in d.contact:
            if contact.efc_address >= 0:
                pair = _pair(sidecar, contact.geom)
                actual[pair] = min(actual.get(pair, np.inf), contact.dist)
        # Every active hull must be touching the tabletop; parked choices
        # never count. A missing CPU pair or an extra native pair is a failure.
        assert len(actual) == len(slots)
        assert {(a[0], b[0]) for a, b in actual} == {(slot.name, 'top') for slot in slots}
        assert expected.keys() <= actual.keys(), (i, expected, actual)
        for pair, dist in actual.items():
            hull, = sidecar.geom_ids(*pair[0])
            top, = sidecar.geom_ids(*pair[1])
            cpu = mj.mj_geomDistance(m, d, hull, top, 1., None)
            if pair in expected:
                assert abs(cpu - expected[pair]) < 1e-4
                matched.add((i, pair))
                continue
            # MJWarp 3.12 sometimes reports a positive few microns when the
            # mesh actually penetrates. Require its inactive witness (<=50 μm
            # from inclusion) and independently verify the CPU penetration.
            assert (i, pair) in inactive, (i, pair, cpu)
            mesh = m.geom_dataid[hull]
            start = m.mesh_vertadr[mesh]
            vertices = m.mesh_vert[start:start + m.mesh_vertnum[mesh]]
            bottom = d.geom_xpos[hull, 2] + np.min(vertices @ d.geom_xmat[hull].reshape(3, 3)[2])
            depth = bottom - (d.geom_xpos[top, 2] + m.geom_size[top, 2])
            assert -5e-4 < cpu < 0 and abs(depth - cpu) < 1e-6 and abs(dist - cpu) < 1e-4
            missed.add((i, pair))
    return matched, missed


def test_sidecar_settled_slots(isaac_backend, isaac_world):
    n = 8
    room, start = _room(_case('room'), n)
    slots, patch = [], {}
    # Six distinct active hulls and six parked alternatives per row.
    for i, (x, y) in enumerate(product((-.09, .09), (-.18, 0., .18))):
        slot = replace(room.slots[0], name=f'hull_{i}')
        slots.append(slot)
        pose = start['hull']['root_pose'].copy()
        pose[:, :3] += [x, y, .02]
        patch[slot.name] = {'root_pose': pose}
    w = _world(_with_readback(replace(room, slots=slots)), isaac_backend, isaac_world, n)
    w.write_state(patch)
    sidecar = w.mujoco_sidecar()
    assert any(d.what == 'mesh_narrow_phase' for d in sidecar.differences)
    solver = mjwarp_solver(w)
    _first_step(w, sidecar, range(n))
    for _ in range(249):  # settle after dropping the hulls from 2 cm
        w.step()
    frames = 250
    previous, pending, misses = set(), set(), 0
    for step in range(frames):
        pos, angle = _poses(w, sidecar)
        assert pos < 1e-5 and angle < 1e-4
        if step == frames - 1:
            # Independent forward at the current post-integration state.
            _, scratch_misses = _settled_slot_frame(sidecar, _scratch_forward(solver), slots)
        w.step()
        matched, missed = _settled_slot_frame(sidecar, solver.mjw_data, slots, world=w)
        # Every miss must match exactly in the preceding or following frame.
        assert pending <= matched
        pending = missed - previous
        previous = matched
        misses += len(missed)
    assert not pending and scratch_misses == missed
    total = frames * n * len(slots)
    print('settled_slot_misses', misses, 'of', total)
    # Observed 0.58-0.79% across four full runs (2026-12-18); 1.5% leaves headroom for
    # run-to-run variation while still catching a real narrow-phase regression.
    assert misses <= .015 * total


def test_sidecar_shadow_grip(isaac_backend, isaac_world):
    from scipy.spatial.transform import Rotation
    from unienv_sim.assets import AssetIR, Capsule, CollisionGeom, Inertial, Link

    # A fixed handle across the right palm, parallel to the finger flexion axes.
    bar = Link('bar', Inertial(.2, inertia=(.001, .001, .001, 0., 0., 0.)),
               collisions=(CollisionGeom('handle', Capsule(.023, .096)),))
    rot, _ = Rotation.align_vectors([[-.28955, .90995, -.2969]], [[0., 0., 1.]])
    handle = ObjectSpec('handle', Asset(AssetIR('handle', 'bar', (bar,))), fixed=True,
                        pose=Pose((.737, -.270, -.050), tuple(rot.as_quat(scalar_first=True))))
    rig = RobotSpec('rig', Asset.load(_case('shadow_hand')))
    w = _world(_with_readback(SceneSpec(_DT, robots=[rig], objects=[handle])), isaac_backend, isaac_world)
    close = {}
    for finger in ('ff', 'mf', 'rf', 'lf'):
        close[f'right_g_{finger}_j2'] = close[f'right_g_{finger}_j3'] = 1.4
        close[f'right_g_{finger}_j4'] = .3 if finger in ('ff', 'lf') else 0.
    ids, targets = zip(*[(i, close[a.joint]) for i, a in enumerate(w.asset_ir('rig').actuators)
                         if a.joint in close], strict=True)
    w.set_actuator_targets('rig', 'position', np.array([targets]), actuator_ids=list(ids))
    pairs, = _audit(w, steps=250)
    assert sum(a[0] == 'handle' for a, b in pairs) >= 6
    assert any(a[0] == b[0] == 'rig' for a, b in pairs)


def test_body_bvh_rotated_inertia():
    """Only body_iquat changes; stale inertia-frame boxes lose the contact."""
    import mujoco as mj
    from unienv_sim_isaaclab._sidecar_bvh import BodyBvh

    m = mj.MjModel.from_xml_string('''<mujoco><worldbody>
      <body><inertial pos=".01 0 0" quat="1 0 0 0" mass="10" diaginertia="1 1 1"/>
        <geom type="box" pos=".5 0 0" size=".2 .15 .02"/>
        <geom type="box" pos=".5 0 -.3" size=".02 .02 .25"/>
      </body>
      <body pos=".5 0 .057"><freejoint/><geom size=".04"/><geom size=".01" pos="0 0 .05"/></body>
    </worldbody></mujoco>''')
    d = mj.MjData(m)
    m.body_sameframe.fill(mj.mjtSameFrame.mjSAMEFRAME_NONE)
    tree = BodyBvh(m)
    mj.mj_fwdPosition(m, d)
    assert d.ncon == 1
    m.body_iquat[1] = [0., 0., 0., 1.]
    mj.mj_fwdPosition(m, d)
    assert d.ncon == 0
    tree.refit(m)
    mj.mj_fwdPosition(m, d)
    assert d.ncon == 1 and d.contact[0].efc_address >= 0
    _check_midphase(m, d)
    mj.mj_step(m, d, nstep=100)
    assert d.qpos[2] == pytest.approx(.06, abs=.002)


def test_sidecar_workstation_hold(isaac_backend, isaac_world):
    """A lowered object must hit the offset table top, not fall through a stale BVH."""
    import mujoco as mj
    from unienv_sim.assets import AssetIR, Box, CollisionGeom, Inertial, Link

    table = Link('base', Inertial(45., (0., 0., .849), (4., 7., 9., 0., 0., 0.)), collisions=(
        CollisionGeom('top', Box((1.2, .75, .04)), Pose((0., 0., .948))),
        CollisionGeom('stand', Box((.1, .1, .90)), Pose((0., 0., .45))),
    ))
    support = ObjectSpec('table', Asset(AssetIR('table', 'base', (table,))), fixed=True)
    box = replace(contact_scene().objects[1], pose=Pose((.4, .2, 1.06)))
    scene = _with_readback(SceneSpec(_DT, objects=[support, box]))
    w = _world(scene, isaac_backend, isaac_world)
    sidecar = w.mujoco_sidecar()
    # 5 mm write: from 2 mm clearance to 3 mm penetration.
    w.write_state({'box': {'root_pose': [[.4, .2, 1.055, 1., 0., 0., 0.]]}})
    m, d = sidecar.sync(0, forward=None)
    mj.mj_fwdPosition(m, d)
    _check_midphase(m, d)
    top, = sidecar.geom_ids('table', 'base', 'top')
    contacts = [c for c in d.contact if c.efc_address >= 0 and top in c.geom]
    assert contacts and min(c.dist for c in contacts) == pytest.approx(-.003, abs=1e-6)
    w.step()
    assert _compare(sidecar, _snapshot(w)) < 1.e-4
    # Restore the unpenetrated pose for the hold, avoiding a corrective impulse.
    w.write_state({'box': {'root_pose': [[.4, .2, 1.06, 1., 0., 0., 0.]], 'root_twist': [[0.] * 6]}})
    m, d = sidecar.sync(0)
    mj.mj_step(m, d, nstep=100)
    bid, = sidecar.body_ids('box', 'box')
    assert d.xpos[bid, 2] == pytest.approx(1.058, abs=.005)


def test_sidecar_kinematic_drop(isaac_backend, isaac_world):
    """Light target vs a kinematic free table and massive floor, at 1020 Hz."""
    import mujoco as mj
    from newton import BodyFlags
    from unienv_sim.assets import AssetIR, Box, CollisionGeom, Inertial, Link, Sphere

    def obj(name, mass, inertia, geom, z, fixed=True):
        props = Inertial(mass, inertia=(*inertia, 0., 0., 0.))
        body = Link('base', props, collisions=(CollisionGeom(name, geom),))
        return ObjectSpec(name, Asset(AssetIR(name, 'base', (body,))), fixed=fixed, pose=Pose((0., 0., z)))

    dt = 1 / 1020
    mass = .04469
    scene = SceneSpec(dt, objects=[
        obj('floor', 14400., (345600., 172812., 172812.), Box((12., 12., .1)), -1.),
        obj('table', 26., (7., 6., 4.), Box((1., .8, .04)), -.02),
        obj('target', mass, (7.15e-6,) * 3, Sphere(.02), .022, fixed=False),
    ])
    w = initialize(isaac_world(scene, physics=isaac_backend, render=False, options=dict(_OPTIONS, timestep=dt)))
    sidecar = w.mujoco_sidecar()
    solver = mjwarp_solver(w)
    table, = sidecar.body_ids('table', 'base')
    target, = sidecar.body_ids('target', 'base')
    flags = w.native.backend_manager.backend.model.body_flags.numpy()
    assert flags[solver.mjc_body_to_newton.numpy()[0, table]] & int(BodyFlags.KINEMATIC)
    m, d = sidecar.sync(0)
    assert m.nv == 6 and m.nmocap == 2
    assert m.body_dofnum[table] == 0 and m.body_mocapid[table] >= 0
    assert m.opt.disableflags & mj.mjtDisableBit.mjDSBL_ISLAND
    assert 'islands' in {diff.what for diff in sidecar.differences}
    assert m.opt.timestep == pytest.approx(dt)
    z = m.jnt_qposadr[m.body_jntadr[target]] + 2
    v = m.body_dofadr[target] + 2
    data = solver.mjw_data
    forces, errors = [], []
    for step in range(1, 205):
        mj.mj_step(m, d)
        w.step()
        if step == 1:
            assert solver.mjw_model.opt.timestep.numpy()[0] == pytest.approx(dt)
        errors.append(abs(d.qpos[z] - data.qpos.numpy()[0, z]))
        if d.qfrc_constraint[v] > 0 or data.qfrc_constraint.numpy()[0, v] > 0:
            forces.append((d.qfrc_constraint[v], data.qfrc_constraint.numpy()[0, v]))
    print('kinematic_drop', 'impact', forces[0], 'settled', forces[-1], '66.7ms', errors[67], 'max', max(errors))
    assert forces[0][0] == pytest.approx(forces[0][1], rel=.05)
    np.testing.assert_allclose(forces[-1], mass * 9.81, rtol=.05)
    assert errors[67] < 5e-6 and max(errors) < 1e-5
    m.opt.disableflags &= ~int(mj.mjtDisableBit.mjDSBL_ISLAND)
    # Re-pose the kinematic table without stepping. Its position and rotation
    # now live in mocap, not in the generalized coordinates.
    w.write_state({'table': {'root_pose': [[.1, .3, -.05, .5, .5, .5, .5]]}})
    _first_step(w, sidecar, [0])
    np.testing.assert_allclose(d.mocap_pos[m.body_mocapid[table]], [.1, .3, -.05], atol=1e-6)
    assert m.opt.disableflags & mj.mjtDisableBit.mjDSBL_ISLAND
