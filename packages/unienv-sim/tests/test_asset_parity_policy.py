"""Native, explicitly specified and ranked sources have distinct eligibility."""
import pytest

from unienv_sim import Alternative, Alternatives, Asset, ObjectSpec, SceneSpec, SelectionError, make_world
from unienv_sim.conformance.scenes import initialize


@pytest.mark.parametrize("form", ["single", "map", "ranked", "pinned"])
@pytest.mark.parametrize("extension", ["transmission", "ros2_control"])
@pytest.mark.parametrize("backend", ["mujoco", "mjwarp", "mjx", "genesis"])
def test_non_native_adapters_refuse_authored_joint_velocity_limit(backend, form, extension, tmp_path):
    pytest.importorskip(f"unienv_sim_{backend}")
    source = tmp_path / "arm.urdf"
    source.write_text(f'''<robot name="arm"><link name="base"/><link name="tip">
      <inertial><mass value="1"/><inertia ixx="1" iyy="1" izz="1" ixy="0" ixz="0" iyz="0"/></inertial>
      <collision><geometry><box size="0.1 0.1 0.1"/></geometry></collision></link>
      <joint name="hinge" type="revolute"><parent link="base"/><child link="tip"/>
        <limit lower="-1" upper="1" effort="10" velocity="2"/></joint><{extension} name="drive"/></robot>''')
    consumer = f"{backend}:physics"
    if form == "single":
        value = source
    elif form == "map":
        value = {"*": source, consumer: source}
    else:
        value = {"*": source, consumer: Alternatives(Alternative(1, source, "urdf"),
                    overrides={consumer: "urdf"} if form == "pinned" else None)}
    asset = Asset.load(value)
    if backend == "mujoco":
        handle = asset.handle(backend, "physics")
        # Transport remains inspectable and is not evidence of a usable physics build.
        if form in {"ranked", "pinned"}:
            with pytest.raises(SelectionError) as error:
                handle.file("mjcf")
            assert any(item.rule_id == "asset.joint_velocity_limit.dropped" and item.subject_id == "hinge"
                       and item.consumer == consumer and item.refusal.code == "unsupported"
                       and item.refusal.requested_category == "approximated" for item in error.value.items)
        else:
            assert "joint_velocity_limit" in handle.loss("mjcf").features()
    world = make_world(SceneSpec(.02, objects=[ObjectSpec("arm", asset, fixed=True)]), physics=backend, render=False)
    try:
        with pytest.raises(SelectionError, match=r"physical joint\.velocity_limit") as error:
            world.freeze_scene()
        item, = error.value.items
        assert (item.rule_id, item.subject_id, item.category, item.consumer) == (
            f"physics.{backend}.speed.unsupported", "entity/arm/joint/hinge", "refused", consumer)
        report = world.build_report()
        assert report["status"] == "failed" and report["failure"]["stage"] == "freeze"
        assert any(row["rule_id"] == item.rule_id and row["subject_id"] == item.subject_id
                   for row in report["fallbacks"])
    finally:
        world.close()


def test_transport_declarations_do_not_waive_unknown_rules():
    from unienv_sim.assets.source_selection import loss_fallbacks
    from unienv_sim.assets.convert import LossEntry, LossReport

    loss = LossEntry("unregistered_actuator", "motor", "dropped")
    result, = loss_fallbacks(LossReport((loss,)), "physics", restored=lambda _: True)
    assert result.category == "refused" and result.refusal.code == "no_rule"


@pytest.fixture
def concave_mesh(tmp_path):
    from trimesh import creation, util

    mesh = tmp_path / "concave.stl"
    parts = [creation.box(extents=(.1, .1, .1)).apply_translation((x, 0., 0.)) for x in [-.09, .09]]
    util.concatenate(parts).export(mesh)
    return mesh


@pytest.mark.parametrize("backend", ["mujoco", "mjwarp", "mjx"])
@pytest.mark.parametrize("form", ["single", "map", "ranked"])
def test_native_mjcf_bypasses_portable_reader_losses(backend, form, concave_mesh):
    pytest.importorskip(f"unienv_sim_{backend}")
    model = concave_mesh.with_suffix(".xml")
    model.write_text(f'''<mujoco model="loaded"><asset><mesh name="mesh" file="{concave_mesh.name}"/></asset>
      <worldbody><body name="base"><body name="tip"><joint name="slide" type="slide"/>
        <geom name="collider" type="mesh" mesh="mesh"/></body></body></worldbody>
      <keyframe><key name="bookmark" qpos=".1" qvel=".2"/></keyframe></mujoco>''')
    key = f"{backend}:physics"
    source = (model if form == "single" else {"*": model, key: model if form == "map" else
              Alternatives(Alternative(1, model), fallback="strict")})
    asset = Asset.load(source)
    assert asset.ir.keyframes == {"bookmark": {"slide": .1}}
    assert "keyframe" in asset.handle("reference", "physics").loss("ir-json").features()  # velocity remains native-only
    handle = asset.handle(backend, "physics")
    assert handle.file("mjcf") == handle.source_path == model
    assert handle.provenance.native and not handle.provenance.selection.fallbacks and not handle.loss("mjcf")
    if backend == "mujoco" and form == "single":
        from unienv_sim.assets import AssetOverrides

        patched = asset.with_overrides(AssetOverrides(scale=2.))
        assert patched.handle(backend, "physics").file("mjcf") != model
        world = make_world(SceneSpec(.02, objects=[ObjectSpec("loaded", asset, fixed=True)]), physics=backend)
        try:
            initialize(world)
            assert world.physics_assets["loaded"].provenance.native
        finally:
            world.close()


def test_explicit_concave_urdf_mesh_builds_and_reports_convex_hull(concave_mesh):
    pytest.importorskip("unienv_sim_mujoco")
    model = concave_mesh.with_suffix(".urdf")
    model.write_text(f'''<robot name="box"><link name="base">
      <collision name="hull"><geometry><mesh filename="{concave_mesh.name}"/></geometry></collision>
      </link></robot>''')
    world = make_world(SceneSpec(.02, objects=[ObjectSpec("box", Asset.load(model), fixed=True)]), physics="mujoco")
    try:
        initialize(world)
        assert any((item["rule_id"], item["category"]) == ("asset.mesh_collision.approximated", "approximated")
                   for item in world.build_report()["fallbacks"])
    finally:
        world.close()


@pytest.mark.parametrize(('feature', 'action'), [
    ('body', 'dropped'), ('frame', 'dropped'), ('joint', 'dropped'), ('joint', 'approximated'),
    ('joint_type', 'approximated'), ('joint_coupling', 'dropped'), ('equality', 'dropped'),
    ('tendon', 'dropped'), ('loop_closure', 'dropped'), ('actuator', 'dropped'),
    ('tendon_actuator', 'dropped'), ('collision_filter', 'dropped'), ('joint_limits', 'dropped'),
])
def test_direct_source_still_refuses_structural_losses(feature, action):
    from unienv_sim.assets.source_selection import loss_fallbacks
    from unienv_sim.assets.convert import LossEntry, LossReport

    loss = LossEntry(feature, 'element', action)
    item, = loss_fallbacks(LossReport((loss,)), 'physics', ranked=False)
    assert loss.category == item.category == 'refused'
    assert item.refusal.code == 'unsupported' and item.refusal.requested_category is None


def test_direct_conversion_refuses_loss_of_nonlinear_equality(tmp_path):
    pytest.importorskip("mujoco")
    model = tmp_path / 'linked.xml'
    model.write_text("""<mujoco><worldbody><body name="base">
      <body name="first"><joint name="j1"/><geom type="sphere" size=".1"/></body>
      <body name="second"><joint name="j2"/><geom type="sphere" size=".1"/></body>
      </body></worldbody><equality><joint joint1="j1" joint2="j2" polycoef="0 1 0.1 0 0"/></equality></mujoco>""")
    asset = Asset.load(model)
    assert asset.handle('mujoco', 'physics').file('mjcf') == model
    with pytest.raises(SelectionError, match='nonlinear joint equality') as exc:
        asset.handle('reference', 'physics').file('ir-json')
    item, = exc.value.items
    assert (item.rule_id, item.category) == ('asset.joint_equality.dropped', 'refused')


@pytest.mark.parametrize('framed', [False, True])
def test_blender_host_archive_projects_joints_and_frames_without_bpy(framed, tmp_path):
    from unienv_sim import Pose
    from unienv_sim.assets import AssetOverrides, Assets, Frame
    from unienv_sim.remote.documents import archive_assets, open_assets

    backend = pytest.importorskip('unienv_sim_blender.spec').BACKEND
    path = tmp_path / 'arm.urdf'
    path.write_text("""<robot name="arm"><link name="base"/><link name="tip">
      <visual><geometry><box size=".1 .1 .1"/></geometry></visual></link>
      <joint name="hinge" type="revolute"><parent link="base"/><child link="tip"/>
      <limit lower="-1" upper="1" effort="10" velocity="2"/></joint></robot>""")
    asset = Asset.load(path, overrides=AssetOverrides(add_frames=(Frame('tcp', 'tip', Pose((0, 0, .2))),))
                       if framed else None)
    handle = asset.handle('blender', 'render')
    archive = archive_assets(backend, Assets({}, 'physics'), Assets({'arm': handle}, 'render'), {'render'})
    _, visual = open_assets(archive)
    received = visual['arm']
    assert received.file('gltf').is_file() and received.ir.movable_joints[0].name == 'hinge'
    assert [f.name for f in received.ir.frames] == (['tcp'] if framed else [])
    expected = {'asset.render_joint_projection.exact'}
    if framed:
        expected.add('asset.render_frame_projection.exact')
    items = handle.provenance.selection.fallbacks
    assert {item.rule_id for item in items} == expected
    assert all(item.category == 'exact' and not item.counted for item in items)


@pytest.mark.parametrize('backend', ['mujoco', 'mjwarp', 'mjx'])
def test_welded_island_collision_is_a_direct_approximation(backend):
    pytest.importorskip(f'unienv_sim_{backend}')
    from unienv_sim.assets import AssetIR, Box, CollisionFilter, CollisionGeom, Joint, Link

    arm = Asset(AssetIR('welded', 'base', (
        Link('base', collisions=(CollisionGeom('solid', Box((.1,) * 3)),)),
        Link('tool', collisions=(CollisionGeom('tip', Box((.1,) * 3)),)),
    ), (Joint('weld', 'fixed', 'base', 'tool'),), collision_filter=CollisionFilter(parent_child_collisions=True)))
    handle = arm.handle(backend, 'physics')
    handle.file('mjcf')
    item, = [item for item in handle.provenance.selection.fallbacks if item.feature.startswith('asset.collision')]
    assert (item.rule_id, item.subject_id, item.category) == (
        'asset.collision_welded_island.approximated', 'base/tool', 'approximated')
    if backend == 'mujoco':
        world = make_world(SceneSpec(.02, objects=[ObjectSpec('tool', arm, fixed=True)]), physics=backend)
        try:
            initialize(world)
            assert any(record['rule_id'] == item.rule_id for record in world.build_report()['fallbacks'])
        finally:
            world.close()


def test_mjcf_mixed_mask_signature_loss_is_still_refused():
    pytest.importorskip('mujoco')
    from unienv_sim.assets import AssetIR, Box, CollisionFilter, CollisionGeom, Joint, Link

    groups = {f'g{i}': () for i in range(32)}
    collisions = tuple(CollisionGeom(f'c{i}', Box((.1,) * 3), groups=(f'g{i}',)) for i in range(32))
    arm = Asset(AssetIR('masks', 'base', (Link('base', collisions=collisions[:-1]), Link('tool', collisions=collisions[-1:])),
                        (Joint('weld', 'fixed', 'base', 'tool'),),
                        collision_filter=CollisionFilter(groups, (('g0', 'g31'),), parent_child_collisions=True)))
    with pytest.raises(SelectionError, match='too many mask signatures') as exc:
        arm.handle('mujoco', 'physics').file('mjcf')
    assert any(item.rule_id == 'asset.collision_filter.dropped' and item.category == 'refused' for item in exc.value.items)


@pytest.mark.parametrize('role', ['follower', 'leader'])
def test_genesis_non_scalar_coupling_refuses_at_freeze(role):
    from unienv_sim.assets import AssetIR, Joint, JointCoupling, Link
    from unienv_sim.assets.convert import LossEntry
    adapter = pytest.importorskip('unienv_sim_genesis._asset_parity')
    joints = (Joint('ball', 'spherical', 'base', 'first'), Joint('slider', 'prismatic', 'first', 'tip'))
    follower, leader = ('ball', 'slider') if role == 'follower' else ('slider', 'ball')
    ir = AssetIR('invalid', 'base', tuple(Link(name) for name in ('base', 'first', 'tip')), joints,
                 couplings=(JointCoupling(follower, leader),))
    assert not adapter.physics_transport(ir)(LossEntry('joint_coupling', follower, 'dropped'))
    scene = SceneSpec(.02, objects=[ObjectSpec('arm', Asset(ir), fixed=True)])
    world = make_world(scene, physics='genesis')
    try:
        with pytest.raises(SelectionError, match='requires scalar joints') as exc:
            world.freeze_scene()
        item, = exc.value.items
        assert (item.rule_id, item.subject_id, item.category) == (
            'physics.genesis.coupling.unsupported', 'entity/arm/' + follower, 'refused')
        assert world.build_report()['failure']['stage'] == 'freeze'
    finally:
        world.close()


@pytest.mark.parametrize('extra', [0, 1])
def test_newton_static_weld_checks_native_hulls_once_and_rejects_real_extra_shapes(monkeypatch, extra):
    """A 32-hull object and its empty root alias the same native Newton body."""
    import sys
    from types import SimpleNamespace as NS

    import numpy as np
    from unienv_sim import Pose
    from unienv_sim.assets import AssetIR, Box, CollisionGeom, Joint, Link
    from unienv_sim.assets._loaded_model import _newton_collisions
    from unienv_sim.assets.loaded_parity import Audit, ParityTolerances, _collisions

    class Hulls(dict):
        def get(self, body, default=None):
            calls.append(body)
            return super().get(body, default)

    calls = []
    n = 32 + extra
    q = (np.sqrt(.5), 0., 0., np.sqrt(.5))
    hulls = tuple(CollisionGeom(f'hull{i}', Box((.10, .05, .025)), origin=Pose((.25 * i, 0., 0.)))
                  for i in range(32))
    ir = AssetIR('part', 'world', (Link('world'), Link('body', collisions=hulls)),
                 (Joint('weld', 'fixed', 'world', 'body', origin=Pose((1., 2., 3.), q)),))
    # Newton stores box half-extents and XYZW transforms in the welded body
    # frame. The fixed child is translated and rotated 90 degrees from it.
    transforms = np.asarray([[1., 2. + .25 * i, 3., 0., 0., q[3], q[0]] for i in range(n)])
    model = NS(shape_flags=np.ones(n, dtype=int), shape_type=np.zeros(n, dtype=int),
               shape_scale=np.tile([.05, .025, .0125], (n, 1)), shape_transform=transforms,
               body_shapes=Hulls({7: list(range(n))}), shape_source=[None]*n)
    monkeypatch.setitem(sys.modules, 'newton', NS(GeoType=lambda _: NS(name='BOX'), ShapeFlags=NS(COLLIDE_SHAPES=1)))
    class Body:
        name = 'BODY'
    native = NS(root_view=NS(frequency_layouts={Body(): NS(slice=slice(7, 8), offset=0)}))
    world = NS(native=NS(physics_manager=NS(get_model=lambda: model)))
    index = NS(body_names=('world', 'body'), native_body_ids=(0, 0))
    binding = NS(native=native, index=index, fixed=True, welded_static=True, ir=ir)
    observed = _newton_collisions(world, 'asset', binding)
    assert calls == [7] and 'filters' not in observed
    audit = Audit('isaaclab-newton', ir, ParityTolerances())
    _collisions(audit, observed, seed=0)
    report = audit.result()
    assert report['checks']['collision_geometry.volume'] == {'passed': 32}, report['items']
    assert report['checks']['collision_geometry.signed_distance'] == {'passed': 32}, report['items']
    if extra:
        item, = report['items']
        assert (item['check'], item['expected'], item['actual']) == ('collision_geometry.count', 32, 33)
        assert report['status'] == 'failed'
    else:
        assert report['status'] == 'passed'


def test_loaded_collision_probe_requires_pieces_to_certify_usd_decomposition(tmp_path):
    from importlib.util import find_spec

    pytest.importorskip('mujoco')
    pytest.importorskip('pxr')
    from pxr import Gf, Sdf, Usd, UsdGeom as G, UsdPhysics as P
    from trimesh.creation import box
    from trimesh.util import concatenate
    from unienv_sim import Asset
    from unienv_sim.assets.loaded_parity import run_loaded

    path = tmp_path / 'separated.usda'
    stage = Usd.Stage.CreateNew(str(path))
    G.SetStageUpAxis(stage, G.Tokens.z)
    G.SetStageMetersPerUnit(stage, 1.)
    body = G.Xform.Define(stage, '/Body').GetPrim()
    stage.SetDefaultPrim(body)
    P.RigidBodyAPI.Apply(body)
    mass = P.MassAPI.Apply(body)
    mass.CreateMassAttr(1.)
    mass.CreateDiagonalInertiaAttr(Gf.Vec3f(.01, .01, .01))
    collider = G.Mesh.Define(stage, '/Body/Cubes')
    collider.CreateSubdivisionSchemeAttr('none')
    P.CollisionAPI.Apply(collider.GetPrim())
    token = collider.GetPrim().CreateAttribute('physics:approximation', Sdf.ValueTypeNames.Token)
    # One collider contains two separate cubes with 0.2 m of empty space.
    left = box(extents=(.1, .1, .1)).apply_translation((-.15, 0., 0.))
    right = box(extents=(.1, .1, .1)).apply_translation((.15, 0., 0.))
    mesh = concatenate((left, right))
    collider.CreatePointsAttr([tuple(v) for v in mesh.vertices])
    collider.CreateFaceVertexCountsAttr([3] * len(mesh.faces))
    collider.CreateFaceVertexIndicesAttr(mesh.faces.ravel().tolist())
    for approximation in ('convexDecomposition', 'convexHull', 'sdf'):
        token.Set(approximation)
        stage.GetRootLayer().Save()
        row = run_loaded(Asset.load(path), 'mujoco', device='cpu', samples=1)
        if approximation == 'convexDecomposition' and find_spec('coacd') is None:
            assert row['checks']['native_build'] == {'failed': 1}
            assert any('mesh-decomposition' in (item['detail'] or '') for item in row['items'])
            continue
        assert row['checks']['native_build'] == {'passed': 1}, row['items']
        if approximation == 'convexDecomposition':
            assert any('convex collision piece(s) with CoACD' in (item['detail'] or '') for item in row['items'])
        if approximation == 'convexHull':
            assert row['status'] == 'passed' and row['checks']['collision_geometry.signed_distance'] == {'passed': 1}
        else:
            assert row['status'] == 'incomplete' and 'collision_geometry.signed_distance' not in row['checks']
            assert any('transport is inexact' in (item['detail'] or '') for item in row['items'])
