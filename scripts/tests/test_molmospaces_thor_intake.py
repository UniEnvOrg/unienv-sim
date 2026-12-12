import io
import os
from pathlib import Path, PurePosixPath
import runpy
import tarfile
import tomllib

import numpy as np
from types import SimpleNamespace

import pytest


REPO = Path(__file__).resolve().parents[2]
INTAKE = runpy.run_path(str(REPO / 'scripts/prepare_molmospaces_thor_intake.py'))
NAME = 'Pilot_1'
SHELL_MASS = runpy.run_path(str(REPO / 'scripts/_molmospaces_surface_mass.py'))
ROOT = f'{NAME}_mesh/{NAME}_mesh.usda'
DOC = b'    doc = """converter info\n"""\n'


def archive(entries):
    zstd = pytest.importorskip('zstandard')
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode='w') as dest:
        for name, data in entries:
            entry = tarfile.TarInfo(name)
            entry.size = len(data)
            dest.addfile(entry, io.BytesIO(data))
    return zstd.ZstdCompressor().compress(buffer.getvalue())


def test_thor_read_mesh_limits_closure_and_scrubs_only_documentation():
    tex = f'{NAME}_mesh/Textures/diffuse.png'
    source = b'#usda 1.0\n(\n' + DOC + b'    metersPerUnit = 1\n)\n'
    staged = INTAKE['read_mesh_variant'](archive([(ROOT, source), (tex, b'pixels'),
                                                 (f'{NAME}_prim/Nested/ignored.usda', b'ignored')]), NAME)
    assert staged == {PurePosixPath(Path(ROOT).name): source.replace(DOC, b''),
                      PurePosixPath('Textures/diffuse.png'): b'pixels'}


@pytest.mark.parametrize('bad', ['../bad.png', 'Textures/../../bad.png', 'Textures/bad.usda', 'Textures/bad\\.png'])
def test_thor_mesh_rejects_invalid_selected_member(bad):
    packed = archive([(ROOT, DOC), (f'{NAME}_mesh/{bad}', b'bad')])
    with pytest.raises(ValueError, match='Unexpected member'):
        INTAKE['read_mesh_variant'](packed, NAME)


def test_thor_fetch_requires_exact_range_and_digest(monkeypatch):
    from hashlib import sha256

    fetch = INTAKE['fetch_member']
    expected = f'bytes 5-7/{INTAKE["SHARD_SIZE"]}'
    response = SimpleNamespace(status=206, headers={'Content-Range': expected})

    class FakeResponse(io.BytesIO):
        @property
        def status(self):
            return response.status

        @property
        def headers(self):
            return response.headers

    def open_member(request, *, timeout):
        assert request.get_header('Range') == 'bytes=5-7' and timeout > 0
        assert request.full_url.startswith(INTAKE['SHARD'])
        return FakeResponse(b'tar')

    monkeypatch.setitem(fetch.__globals__, 'urlopen', open_member)
    assert fetch(5, 3, sha256(b'tar').hexdigest()) == b'tar'
    with pytest.raises(ValueError, match='SHA-256'):
        fetch(5, 3, sha256(b'bad').hexdigest())
    response.headers['Content-Range'] = 'bytes 0-2/10'
    with pytest.raises(ValueError, match='exact pinned member range'):
        fetch(5, 3, sha256(b'tar').hexdigest())


@pytest.mark.parametrize('name', list(INTAKE['ASSETS']))
def test_thor_pilot_stage_preserves_geometry_and_inverts_joint_coordinates(name, tmp_path):
    from shutil import copyfile, copytree

    intake = os.environ.get('UNIENV_SIM_THOR_INTAKE')
    if not intake:
        pytest.skip('set UNIENV_SIM_THOR_INTAKE to the pinned local intake')
    from pxr import Gf, Usd, UsdGeom, UsdPhysics, UsdShade
    from unienv_sim.assets import Asset

    id = Path('fixtures/molmospaces') / name.lower()
    source = tmp_path / 'source'
    if not (Path(intake) / id / 'source').is_dir():
        pytest.skip('asset not selected for this intake')
    copytree(Path(intake) / id / 'source', source)
    copyfile(REPO / 'library' / id / 'asset.usda', tmp_path / 'asset.usda')
    if name == 'IKEACabinet_1':
        copyfile(Path(intake) / id / 'board_normals.usda', tmp_path / 'board_normals.usda')
        INTAKE['author_board_normals'](source / f'{name}_mesh.usda', tmp_path / 'repro.usda')
        assert (tmp_path / 'board_normals.usda').read_bytes() == (tmp_path / 'repro.usda').read_bytes()
    original, wrapped = (Usd.Stage.Open(str(p)) for p in (source / f'{name}_mesh.usda', tmp_path / 'asset.usda'))
    assert not original.GetCompositionErrors() and not wrapped.GetCompositionErrors()
    assert UsdGeom.GetStageUpAxis(wrapped) == 'Z'
    expected = 0
    removed = 0
    root = wrapped.GetDefaultPrim()
    up = root.GetAttribute('xformOp:orient:uniEnvStanding').Get()
    rotation = Gf.Matrix4d(1.).SetRotate(Gf.Rotation(up))
    source_xf, target_xf = UsdGeom.XformCache(), UsdGeom.XformCache()
    dummy = root.GetPath().AppendPath(f'Geometry/{name}')
    for p in original.Traverse():
        q = wrapped.GetPrimAtPath(p.GetPath())
        if p.IsA(UsdGeom.Mesh):
            if name in INTAKE['DOORS'] and p.HasAPI(UsdPhysics.CollisionAPI):
                assert not q.IsActive()
                continue
            assert UsdGeom.Mesh(p).GetPointsAttr().Get() == UsdGeom.Mesh(q).GetPointsAttr().Get()
        if not p.IsA(UsdPhysics.Joint):
            continue
        if not q.IsActive():
            assert p.IsA(UsdPhysics.FixedJoint)
            assert UsdPhysics.Joint(p).GetBody1Rel().GetTargets() == [dummy]
            removed += 1
            continue
        before, after = UsdPhysics.Joint(p), UsdPhysics.Joint(q)
        assert after.GetBody1Rel().GetTargets() == before.GetBody0Rel().GetTargets()
        (p0,), (p1,) = before.GetBody0Rel().GetTargets(), before.GetBody1Rel().GetTargets()
        (q0,), (q1,) = after.GetBody0Rel().GetTargets(), after.GetBody1Rel().GetTargets()
        assert q1 == p0 and (q0 != dummy if p1 == dummy else q0 == p1)
        for source_body, target_body, src_pos, dst_pos, src_rot, dst_rot in (
            (p1, q0, before.GetLocalPos1Attr(), after.GetLocalPos0Attr(), before.GetLocalRot1Attr(), after.GetLocalRot0Attr()),
            (p0, q1, before.GetLocalPos0Attr(), after.GetLocalPos1Attr(), before.GetLocalRot0Attr(), after.GetLocalRot1Attr()),
        ):
            src = source_xf.GetLocalToWorldTransform(original.GetPrimAtPath(source_body))
            dst = target_xf.GetLocalToWorldTransform(wrapped.GetPrimAtPath(target_body))
            expected_pos = rotation.Transform(src.Transform(Gf.Vec3d(src_pos.Get())))
            np.testing.assert_allclose(dst.Transform(Gf.Vec3d(dst_pos.Get())), expected_pos, atol=1e-7, rtol=0.)
            expected_rot = rotation.ExtractRotationQuat() * src.ExtractRotationQuat() * Gf.Quatd(src_rot.Get())
            actual_rot = dst.ExtractRotationQuat() * Gf.Quatd(dst_rot.Get())
            assert abs(Gf.Dot(actual_rot.GetNormalized(), expected_rot.GetNormalized())) == pytest.approx(1., abs=1e-8)
        for cls in (UsdPhysics.RevoluteJoint, UsdPhysics.PrismaticJoint):
            if p.IsA(cls):
                a, b = cls(p), cls(q)
                assert b.GetLowerLimitAttr().Get() == -a.GetUpperLimitAttr().Get()
                assert b.GetUpperLimitAttr().Get() == -a.GetLowerLimitAttr().Get()
                expected += 1
    model = Asset.load(tmp_path / 'asset.usda').ir
    moving = [j for j in model.movable_joints if j.name != model.scene_base]
    assert expected > 0 and len(moving) == expected
    if name in INTAKE['DOORS']:
        assert len(moving) == 2
        hinge, handle = moving
        assert (hinge.limits.lower, hinge.limits.upper) == pytest.approx((-np.pi/2, 0.), abs=1e-5)
        assert (handle.limits.lower, handle.limits.upper) == pytest.approx((0., np.pi/2), abs=1e-5)
        _check_door_clearance(model, hinge, handle)
    else:
        assert all(j.limits.lower < 0. and j.limits.upper == 0. for j in moving)

    assert removed == 1 and not wrapped.GetPrimAtPath(dummy).IsActive()
    with (REPO / 'library' / id / 'package.toml').open('rb') as package:
        physics = tomllib.load(package)['attribution']['physics']
    assert physics['mass_basis'] and physics['mass_reference'].startswith('https://')
    mass, dry_friction = physics['mass_kg'], physics['friction']
    parts = SHELL_MASS['estimate'](model, mass)
    assert sum(link.inertial.mass for link in model.links if link.inertial) == pytest.approx(mass)
    for link in model.links:
        if not link.visuals:
            assert link.inertial is None
            continue
        _, expected_mass, center, tensor = parts[link.name]
        assert link.inertial.mass == pytest.approx(expected_mass)
        np.testing.assert_allclose(link.inertial.com, center, rtol=0., atol=5e-8)
        a, b, c, xy, xz, yz = link.inertial.inertia
        np.testing.assert_allclose(((a, xy, xz), (xy, b, yz), (xz, yz, c)), tensor, rtol=3e-6, atol=6e-8 * np.linalg.norm(tensor, ord=2))
        for geom in link.collisions:
            assert geom.contact.friction == pytest.approx(dry_friction)
    if name == 'IKEACabinet_1':
        shader, = (UsdShade.Shader(p) for p in wrapped.Traverse() if p.IsA(UsdShade.Shader)
                   and UsdShade.Shader(p).GetIdAttr().Get() == 'UsdPreviewSurface')
        assert shader.GetInput('metallic').Get() == 0.
        assert shader.GetInput('roughness').Get() == pytest.approx(.65)
        assert shader.GetInput('diffuseColor').HasConnectedSource()
        assert not shader.GetInput('normal')
        meshes = {p.GetName(): UsdGeom.Mesh(p) for p in wrapped.Traverse() if p.IsA(UsdGeom.Mesh)}
        for key in INTAKE['_BOARD_MESHES']:
            mesh = meshes[key]
            normals = np.asarray(mesh.GetNormalsAttr().Get())
            assert mesh.GetNormalsInterpolation() == 'uniform'
            assert len(normals) == len(mesh.GetFaceVertexCountsAttr().Get())
            np.testing.assert_allclose(np.linalg.norm(normals, axis=1), 1., atol=2e-7)
        assert not meshes['skruvby_sideboard_door_1_handle'].GetNormalsAttr().HasAuthoredValueOpinion()


def test_shell_integration_matches_square_lamina():
    square = np.asarray([[[-1., -1., 0.], [1., -1., 0.], [1., 1., 0.]],
                         [[-1., -1., 0.], [1., 1., 0.], [-1., 1., 0.]]])
    delta = (4., -2., .7)
    area, center, inertia = SHELL_MASS['shell_integrals'](square + delta)
    assert area == pytest.approx(4.)
    np.testing.assert_allclose(center, delta)
    np.testing.assert_allclose(inertia, np.diag((1/3, 1/3, 2/3)), atol=1e-12)


def _check_door_clearance(model, hinge, handle):
    """Check separating axes of the jamb and panel through both full strokes."""
    from itertools import product
    from unienv_sim.state.kinematics import body_poses_from_joints, compose_pose, rotate
    from unienv_sim.state.layout import joint_reference_position, joint_slices
    from unienv_interface.backends import NumpyComputeBackend

    angles = [np.linspace(j.limits.lower, j.limits.upper, 91) for j in (hinge, handle)]
    pairs = np.array(list(product(*angles)))
    q = np.tile(np.concatenate([joint_reference_position(j) for j in model.movable_joints]), (len(pairs), 1))
    slices = joint_slices(model)
    q[:, [slices[j.name][0] for j in (hinge, handle)]] = pairs
    root = np.tile([0., 0., 0., 1., 0., 0., 0.], (len(q), 1))
    poses = body_poses_from_joints(model, root, q)
    corners = np.array(list(product((-.5, .5), repeat=3)))
    boxes = {}
    for i, link in enumerate(model.links):
        boxes[link.name] = []
        for geom in link.collisions:
            local = np.array((*geom.origin.position, *geom.origin.quat))
            xf = compose_pose(poses[:, i], np.broadcast_to(local, poses[:, i].shape))
            vertices = rotate(xf[:, None, 3:], corners * geom.geometry.size, NumpyComputeBackend) + xf[:, None, :3]
            boxes[link.name].append(vertices)
    frame, (panel,), grips = (boxes[n] for n in (hinge.parent, hinge.child, handle.child))
    assert len(frame) == 3 and len(grips) == 4
    for fixed in frame:
        for moving in (panel, *grips):
            gap = np.maximum(moving.min(1) - fixed.max(1), fixed.min(1) - moving.max(1))
            assert gap.max(1).min() > .001
    # Spindle and grip boxes stay outside the slab along the rotating normal.
    normal = panel[:, 4] - panel[:, 0]
    normal /= np.linalg.norm(normal, axis=1, keepdims=True)
    for grip in grips:
        separation = np.einsum('nvi,ni->nv', grip - panel.mean(1, keepdims=True), normal)
        clearance = np.linalg.norm(panel[0, 4] - panel[0, 0]) / 2 + .001
        assert separation.min() > clearance or separation.max() < -clearance


@pytest.mark.parametrize('name', list(INTAKE['KITCHEN']))
def test_thor_kitchen_modules(name, tmp_path):
    """Check the usable worktop envelope and swept clearances, not just q=0."""
    from itertools import combinations, product
    from shutil import copyfile, copytree
    from unienv_interface.backends import NumpyComputeBackend
    from unienv_sim.assets import Asset
    from unienv_sim.state.kinematics import body_poses_from_joints, compose_pose, rotate
    from unienv_sim.state.layout import joint_reference_position, joint_slices

    intake = os.environ.get('UNIENV_SIM_THOR_INTAKE')
    id = Path('fixtures/molmospaces') / name.lower()
    if not intake or not (Path(intake) / id / 'source').is_dir():
        pytest.skip('select this module in UNIENV_SIM_THOR_INTAKE')
    copytree(Path(intake) / id / 'source', tmp_path / 'source')
    copyfile(REPO / 'library' / id / 'asset.usda', tmp_path / 'asset.usda')
    model = Asset.load(tmp_path / 'asset.usda').ir
    with (REPO / 'library' / id / 'package.toml').open('rb') as f:
        physics = tomllib.load(f)['attribution']['physics']
    assert sum(l.inertial.mass for l in model.links if l.inertial) == pytest.approx(physics['mass_kg'])
    joints = [j for j in model.movable_joints if j.name != model.scene_base]
    drawers = name == 'Cabinet_Drawers_60'
    corner = name == 'Cabinet_Corner_120'
    wall = name == 'Cabinet_Wall_60'
    assert len(joints) == (0 if corner else 3 if drawers else 2)
    count = 441 if drawers else 81
    q = np.tile([a for j in model.movable_joints for a in joint_reference_position(j)], (count, 1))
    for j in joints:
        assert j.type == ('prismatic' if drawers else 'revolute')
        assert j.limits.lower == 0.
        assert j.limits.upper == pytest.approx(.44 if drawers else np.deg2rad(80.))
        q[:, joint_slices(model)[j.name][0]] = np.linspace(0., j.limits.upper, count)
    poses = body_poses_from_joints(model, np.tile([0., 0., 0., 1., 0., 0., 0.], (count, 1)), q)
    width = int(name.rsplit('_', 1)[1]) / 100
    shapes = []
    tops = []
    for i, link in enumerate(model.links):
        for geom in link.collisions:
            local = np.array((*geom.origin.position, *geom.origin.quat))
            xf = compose_pose(poses[:, i], np.broadcast_to(local, poses[:, i].shape))
            points = np.array(list(product((-.5, .5), repeat=3))) * geom.geometry.size
            v = rotate(xf[:, None, 3:], points, NumpyComputeBackend) + xf[:, None, :3]
            lo, hi = v.min((0, 1)), v.max((0, 1))
            assert max(abs(lo[1]), abs(hi[1])) <= width / 2 + 1e-7
            shapes.append((link.name, geom.name, lo, hi))
            if geom.name.startswith('contact_top'):
                assert hi[2] == pytest.approx(.901)
                tops.append((lo, hi))
    if not wall:
        depth = 1.2 if corner else .682
        np.testing.assert_allclose(np.min(tops, axis=(0, 1)), [-depth/2, -width/2, .871], atol=1e-7)
        np.testing.assert_allclose(np.max(tops, axis=(0, 1)), [depth/2, width/2, .901], atol=1e-7)
    # Each moving link has just one independent joint. Disjoint full-stroke
    # box envelopes also cover mixed configurations, not just synchronous ones.
    for (a, ga, lo, hi), (b, gb, low, high) in combinations(shapes, 2):
        if a != b:
            assert np.maximum(low - hi, lo - high).max() > .001, (ga, gb)


def test_kitchen_intake_reuses_pins_and_rejects_texture_collisions(monkeypatch, tmp_path):
    prepare = INTAKE['prepare']
    calls = []

    def fetch(*pin):
        calls.append(pin)
        return pin

    def read(member, name):
        return {PurePosixPath(name + '.usda'): b'usd', PurePosixPath('Textures/grain.png'): b'wood'}

    monkeypatch.setitem(prepare.__globals__, 'sleep', lambda _: None)
    monkeypatch.setitem(prepare.__globals__, 'fetch_member', fetch)
    monkeypatch.setitem(prepare.__globals__, 'read_mesh_variant', read)
    prepare(tmp_path / 'ok', INTAKE['KITCHEN'])
    assert len(calls) == len(set(calls)) == 3
    wall = tmp_path / 'ok/fixtures/molmospaces/cabinet_wall_60/source'
    assert [p.name for p in wall.glob('*.usda')] == ['Cabinet_Straight_02.usda']
    monkeypatch.setitem(prepare.__globals__, 'read_mesh_variant',
                        lambda _, name: {PurePosixPath('Textures/grain.png'): name.encode()})
    with pytest.raises(ValueError, match='Conflicting intake path'):
        prepare(tmp_path / 'bad', ['Cabinet_Base_60'])
    assert not (tmp_path / 'bad').exists()


@pytest.mark.parametrize('name', list(INTAKE['FURNITURE']))
def test_thor_furniture(name, tmp_path):
    from shutil import copyfile, copytree

    intake = os.environ.get('UNIENV_SIM_THOR_INTAKE')
    id = Path('fixtures/molmospaces') / name.lower()
    if not intake or not (Path(intake) / id / 'source').is_dir():
        pytest.skip('select this furniture in UNIENV_SIM_THOR_INTAKE')
    from unienv_sim.assets import Asset

    copytree(Path(intake) / id / 'source', tmp_path / 'source')
    copyfile(REPO / 'library' / id / 'asset.usda', tmp_path / 'asset.usda')
    model = Asset.load(tmp_path / 'asset.usda').ir
    with (REPO / 'library' / id / 'package.toml').open('rb') as f:
        physics = tomllib.load(f)['attribution']['physics']
    assert sum(l.inertial.mass for l in model.links if l.inertial) == pytest.approx(physics['mass_kg'])
    boxes = [(np.array(g.origin.position), np.array(g.geometry.size) / 2)
             for link in model.links for g in link.collisions]
    assert min(c[2] - r[2] for c, r in boxes) == pytest.approx(0., abs=1e-6)
    if name.startswith('Dining_Table'):
        assert 0.74 < max(c[2] + r[2] for c, r in boxes) < 0.76
        # Open knee space and a continuous supporting surface.
        for c, r in boxes:
            assert (c[2] - r[2] >= .65 or abs(c[0]) - r[0] > .35 or abs(c[1]) - r[1] > .55)
        assert any(r[0] > .49 and r[1] > .73 for c, r in boxes)
    if name in ('Nightstand_46', 'Dresser_96'):
        from itertools import combinations
        from unienv_sim.state.kinematics import link_pose_map

        joints = [j for j in model.movable_joints if j.name != model.scene_base]
        count, travel = (1, .285) if name == 'Nightstand_46' else (4, .350)
        assert len(joints) == count
        for joint in joints:
            assert joint.type == 'prismatic' and joint.limits.lower == 0.
            assert joint.limits.upper == pytest.approx(travel)
        poses = [link_pose_map(model, {j.name: q for j in joints}) for q in (0., travel)]
        sweep = []
        for link in model.links:
            if not link.collisions:
                continue
            for p in poses:
                np.testing.assert_allclose(p[link.name].quat, [1., 0., 0., 0.])
            lo, hi = (np.array(p[link.name].position) for p in poses)
            if link.name.startswith('drawer_'):
                np.testing.assert_allclose(hi - lo, [travel, 0., 0.])
            for g in link.collisions:
                np.testing.assert_allclose(g.origin.quat, [1., 0., 0., 0.])
                c, r = np.array(g.origin.position), np.array(g.geometry.size) / 2
                sweep.append((link.name, lo + c - r, hi + c + r))
        # The union of endpoint boxes is an exact envelope for each +X slide.
        for (a, lo, hi), (b, low, high) in combinations(sweep, 2):
            if a != b:
                assert np.maximum(low - hi, lo - high).max() > .001, (a, b)
