import json
import math
from pathlib import Path
import struct

import pytest

from unienv_sim.assets import AssetError, AssetIR, Mesh, TriangleMesh, get_importer, validate_ir


FIXTURES = Path(__file__).parent / "fixtures/assets"


def test_urdf_tree_mimic_mass_and_package_path():
    path = FIXTURES / "fixture_pkg/robot.urdf"
    result = get_importer("urdf").load(path)
    ir = result.ir
    assert [link.name for link in ir.links] == ["base", "slider", "finger"]
    assert [joint.name for joint in ir.joints] == ["slide", "finger_joint"]
    mimic, = ir.couplings
    assert (mimic.follower, mimic.leader, mimic.multiplier, mimic.offset) == ("finger_joint", "slide", -1, .1)
    link = ir.links[1]
    assert link.inertial.mass == pytest.approx(6)
    assert link.inertial.com == (1., 0., 0.)
    assert link.inertial.source == "computed"
    assert link.visuals[0].geometry == Mesh("meshes/marker.obj")
    assert link.source.file == str(path) and link.source.column > 0
    assert "/mimic" in mimic.source.element_path
    assert link.visuals[0].source.line != link.source.line
    assert link.visuals[0].material.source.file == str(path)
    assert link.visuals[0].material.base_color == (1., 0., 0., 1.)
    assert {d.code for d in result.diagnostics} == {"URDF_MISSING_INERTIAL", "URDF_EXTENSION_IGNORED"}
    assert not validate_ir(ir)


def test_urdf_mesh_axes_are_opt_in_and_numeric_vectors_allow_commas(tmp_path):
    import numpy as np
    import trimesh
    from types import SimpleNamespace

    from unienv_sim.assets import Asset
    from unienv_sim.assets.exporters._mesh import geometry, Y_TO_Z

    mesh = trimesh.creation.box((1., 2., 3.))
    path = tmp_path / "box.glb"
    path.write_bytes(mesh.export(file_type="glb"))
    raw = ('<robot name="test"><link name="base">'
           '<visual><origin xyz="0.1, 0.2 .3" rpy=".1 .2 .3"/>'
           '<geometry><mesh filename="box.glb" scale="1, 2, 3"/></geometry></visual>'
           '<collision><geometry><box size="1 2, 3"/></geometry></collision></link></robot>')
    urdf = tmp_path / "asset.urdf"
    urdf.write_text(raw)
    manifest = tmp_path / "manifest.json"
    config = {"version": 1, "sources": {"*": "asset.urdf"}}
    manifest.write_text(json.dumps(config))
    default = Asset.load(tmp_path)
    manifest.write_text(json.dumps({**config, "urdf_mesh_axes": "urdf"}))
    authored = Asset.load(tmp_path)
    restored = Asset.from_dict(authored.to_dict())
    expected_mesh, = trimesh.load_scene(path, process=False).dump()
    for asset, basis in ((default, Y_TO_Z), (authored, np.eye(4)), (restored, np.eye(4))):
        link, = asset.ir.links
        visual, = link.visuals
        assert visual.origin.position == (.1, .2, .3)
        assert link.collisions[0].geometry.size == (1., 2., 3.)
        output = SimpleNamespace(ir=asset.ir)
        decoded, = geometry(output, visual.geometry)
        np.testing.assert_allclose(decoded.vertices, trimesh.transform_points(expected_mesh.vertices, basis) * (1., 2., 3.))
    assert authored.handle("genesis", "physics").file("urdf+glb") != urdf
    assert urdf.read_text() == raw
    urdf.write_text(raw.replace('scale="1, 2, 3"', 'scale="1,, 2, 3"'))
    with pytest.raises(AssetError, match="finite number"):
        Asset.load(tmp_path)


def test_mjcf_multiple_joints_actuators_masks_exclude_and_json():
    pytest.importorskip("mujoco")
    result = get_importer(".XML").load(FIXTURES / "multijoint.xml")
    ir = result.ir
    assert any(d.code == "MJCF_MULTI_JOINT_BODY" and d.line == 6 for d in result.diagnostics)
    assert ir.links[1].inertial is None
    arm = ir.links[2]
    assert arm.name == "arm" and len(arm.visuals) == 1 and len(arm.collisions) == 2
    hinge = ir.joints[0]
    assert all(obj.source.line and obj.source.column for obj in (
        *ir.links, *ir.joints, *ir.frames, *ir.actuators, *ir.couplings,
        *ir.loop_closures, *ir.tendons, *arm.collisions, *arm.visuals, arm.visuals[0].material))
    assert hinge.pivot == (0.1, 0., 0.)
    assert hinge.default_position == pytest.approx(math.radians(10))
    assert hinge.limits.upper == pytest.approx(math.pi / 2)
    assert hinge.damping == .2
    assert ir.actuators[0].kp == 20 and ir.actuators[0].kd == 8
    assert ir.couplings[0].offset == pytest.approx(.1 + math.radians(10))
    assert ir.tendons[0].spring_length == (.15, .15)
    assert ("arm", "other") in ir.collision_filter.exclude_pairs
    matrix = {frozenset(pair) for pair in ir.collision_filter.group_exclusions}
    assert frozenset(("mjcf:4/0", "mjcf:0/4")) not in matrix
    assert frozenset(("mjcf:4/0", "mjcf:2/0")) in matrix
    assert all("arm" not in members for members in ir.collision_filter.groups.values())
    assert AssetIR.from_dict(json.loads(json.dumps(ir.to_dict(), allow_nan=False))) == ir
    assert not validate_ir(ir)


def test_mjcf_legacy_solmix_on_included_default_suggests_migration(tmp_path):
    pytest.importorskip("mujoco")
    model = tmp_path / "main.xml"
    defaults = tmp_path / "defaults.xml"
    model.write_text('<mujoco><include file="defaults.xml"/><worldbody><geom size=".1"/></worldbody></mujoco>')
    defaults.write_text('<mujocoinclude>\n<default><geom solmix=".5"/></default>\n</mujocoinclude>')
    with pytest.raises(AssetError) as exc:
        get_importer("mjcf").load(model)
    diag, = exc.value.diagnostics
    assert diag.code == "MJCF_REMOVED_SOLMIX"
    assert diag.file == str(defaults) and diag.line == 2 and "option.solmix" in diag.hint


def test_mjcf_contact_mix_is_scene_option_not_asset_property(tmp_path):
    # These scene-wide contact-mixing options were introduced in MuJoCo 4.1.
    pytest.importorskip("mujoco", minversion="4.1.0")
    model = tmp_path / "model.xml"
    model.write_text('<mujoco><option fricmix="min" solmix="series"/>'
                     '<worldbody><geom size=".1"/></worldbody></mujoco>')
    result = get_importer("mjcf").load(model)
    diag = next(d for d in result.diagnostics if d.code == "MJCF_SCENE_CONTACT_MIX")
    assert diag.severity == "warning" and "PhysicsSpec.backends" in diag.hint


@pytest.mark.parametrize(("suffix", "body", "code", "line"), [
    ("urdf", '<robot>\n<link name="a">\n</robot>', "URDF_READ_ERROR", 3),
    ("urdf", '<robot>\n<link name="a"><visual><geometry><mesh filename="absent.obj"/></geometry></visual></link>\n</robot>',
     "MESH_NOT_FOUND", 2),
    ("xml", '<mujoco>\n<worldbody><geom name="bad" size="0"/></worldbody>\n</mujoco>', "MJCF_COMPILE_ERROR", 2),
])
def test_bad_assets_report_source_and_line(tmp_path, suffix, body, code, line):
    if suffix == "xml":
        pytest.importorskip("mujoco")
    path = tmp_path / f"broken.{suffix}"
    path.write_text(body)
    with pytest.raises(AssetError) as exc:
        get_importer(suffix).load(path)
    diag = next(d for d in exc.value.diagnostics if d.code == code)
    assert diag.file == str(path) and diag.line == line and diag.element and diag.hint


def test_gltf_rigid_mesh_and_pbr(tmp_path):
    pytest.importorskip("pygltflib")
    path = tmp_path / "triangle.gltf"
    (tmp_path / "vertices.bin").write_bytes(struct.pack("<9f", 0, 0, 0, 1, 0, 0, 0, 1, 0))
    path.write_text(json.dumps({"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0}], "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "material": 0}]}],
        "buffers": [{"uri": "vertices.bin", "byteLength": 36}], "bufferViews": [{"buffer": 0, "byteLength": 36}],
        "accessors": [{"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3"}],
        "materials": [{"name": "metal", "pbrMetallicRoughness": {"baseColorFactor": [.2, .3, .4, 1],
                                                                 "metallicFactor": .7, "roughnessFactor": .5}}]}))
    link, = get_importer("gltf").load(path).ir.links
    geom, = link.visuals
    assert geom.material.base_color == (.2, .3, .4, 1.) and geom.material.metallic == .7
    assert geom.source.file == str(path) and "nodes[0]/meshes[0]" in geom.source.element_path
    assert "materials[0][@name='metal']" in geom.material.source.element_path
    assert link.collisions[0].mesh_approximation == "convex_decomposition"


def test_gltf_large_multimaterial_metadata_matches_general_reader(tmp_path, monkeypatch):
    pytest.importorskip("pygltflib")
    from unienv_sim.assets.importers import gltf

    path = tmp_path / "instances.gltf"
    (tmp_path / "positions.bin").write_bytes(struct.pack("<9f", 0, 0, 0, 1, 0, 0, 0, 1, 0))
    path.write_text(json.dumps({"asset": {"version": "2.0"}, "scene": 0,
        "scenes": [{"name": "instances", "nodes": list(range(512))}],
        "nodes": [{"mesh": i % 2, "translation": [i, 0, 0]} for i in range(512)],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "material": i}]} for i in range(2)],
        "materials": [{"name": "plain"}, {"name": "painted"}],
        "buffers": [{"uri": "positions.bin", "byteLength": 36}],
        "bufferViews": [{"buffer": 0, "byteLength": 36}],
        "accessors": [{"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3"}]}))
    importer = gltf.GLTFImporter()
    assert gltf._scene_metadata(path).scenes[0].name == "instances"  # Exercise the fast path.
    fast = importer.load(path)

    def use_general_reader(path):
        raise gltf._MetadataFallback

    monkeypatch.setattr(gltf, "_scene_metadata", use_general_reader)
    general = importer.load(path)
    assert fast.ir.to_dict() == general.ir.to_dict()
    assert (fast.diagnostics, fast.loss) == (general.diagnostics, general.loss)
    assert fast.ir.links[0].visuals[0].material is None


def test_usd_anonymous_layer_locations_are_stable(tmp_path):
    pytest.importorskip("pxr")
    from pxr import Usd
    from unienv_sim.assets.importers.usd import _loc

    path = tmp_path / "source.usda"
    path.write_text('#usda 1.0\ndef Xform "Root" {}\n')
    first, second = Usd.Stage.Open(str(path)), Usd.Stage.Open(str(path))
    assert first.GetSessionLayer().identifier != second.GetSessionLayer().identifier
    for stage in (first, second):
        assert _loc(stage.GetPseudoRoot()).file == "anon:source-session.usda"
        assert _loc(stage.GetPrimAtPath("/Root")).file == str(path)


def test_usd_articulation_units_groups_preview_and_mdl_fallback(tmp_path):
    pytest.importorskip("pxr")
    from pxr import Gf, Sdf, Usd, UsdGeom as G, UsdPhysics as P, UsdShade as S

    path = tmp_path / "asset.usda"
    stage = Usd.Stage.CreateNew(str(path))
    G.SetStageMetersPerUnit(stage, .01)
    G.SetStageUpAxis(stage, G.Tokens.y)
    model = G.Xform.Define(stage, "/Model").GetPrim()
    stage.SetDefaultPrim(model)
    P.ArticulationRootAPI.Apply(model)
    for name in ("base", "finger"):
        body = G.Xform.Define(stage, f"/Model/{name}").GetPrim()
        P.RigidBodyAPI.Apply(body)
        mass = P.MassAPI.Apply(body)
        mass.CreateMassAttr(1)
        mass.CreateDiagonalInertiaAttr(Gf.Vec3f(10000))
        P.CollisionAPI.Apply(G.Cube.Define(stage, f"/Model/{name}/shape").GetPrim())
    base = stage.GetPrimAtPath("/Model/base/shape")
    G.Gprim(base).CreateDisplayColorAttr([(0., 1., 0.)])
    mdl = S.Material.Define(stage, "/Model/MDL")
    mdl.CreateSurfaceOutput("mdl")
    S.MaterialBindingAPI.Apply(base).Bind(mdl)
    preview = S.Material.Define(stage, "/Model/Surface")
    shader = S.Shader.Define(stage, "/Model/Surface/Preview")
    shader.CreateIdAttr("UsdPreviewSurface")
    shader.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(.75)
    preview.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")
    mesh = G.Mesh.Define(stage, "/Model/finger/mesh")
    mesh.CreateSubdivisionSchemeAttr("none")
    mesh.CreatePointsAttr([(0, 0, 0), (3, 0, 0), (3, 4, 0), (0, 4, 0)])
    mesh.CreateFaceVertexCountsAttr([4])
    mesh.CreateFaceVertexIndicesAttr([0, 1, 2, 3])
    S.MaterialBindingAPI.Apply(mesh.GetPrim()).Bind(preview)
    joint = P.RevoluteJoint.Define(stage, "/Model/Hinge")
    joint.CreateBody0Rel().SetTargets(["/Model/base"])
    joint.CreateBody1Rel().SetTargets(["/Model/finger"])
    joint.CreateLowerLimitAttr(-90)
    joint.CreateUpperLimitAttr(90)
    P.DriveAPI.Apply(joint.GetPrim(), "angular").CreateStiffnessAttr(20)
    a = P.CollisionGroup.Define(stage, "/Model/A")
    b = P.CollisionGroup.Define(stage, "/Model/B")
    a.GetCollidersCollectionAPI().CreateIncludesRel().SetTargets(["/Model/base/shape"])
    b.GetCollidersCollectionAPI().CreateIncludesRel().SetTargets(["/Model/finger/shape"])
    a.CreateFilteredGroupsRel().SetTargets([b.GetPath()])
    P.FilteredPairsAPI.Apply(base).CreateFilteredPairsRel().SetTargets(["/Model/finger/shape"])
    stage.GetRootLayer().Save()
    result = get_importer("usda").load(path)
    ir = result.ir
    assert not validate_ir(ir)
    assert any(d.code == "USD_MDL_UNSUPPORTED" for d in result.diagnostics)
    _, base, finger = ir.links
    assert (base.source.file, base.source.element_path) == (str(path), "/Model/base")
    assert ir.joints[-1].source == ir.actuators[0].source
    assert ir.joints[-1].source.element_path == "/Model/Hinge"
    assert base.inertial.inertia[:3] == pytest.approx((1., 1., 1.))
    assert base.visuals[0].material.base_color == (0., 1., 0., 1.)
    surface = next(v for v in finger.visuals if isinstance(v.geometry, TriangleMesh))
    assert len(surface.geometry.faces) == 2 and surface.material.roughness == .75
    assert ir.joints[-1].limits.upper == pytest.approx(math.pi/2)
    assert ir.actuators[0].kp == pytest.approx(20 * .01**2 / math.radians(1))
    assert ("A", "B") in ir.collision_filter.group_exclusions
    assert len(ir.collision_filter.group_exclusions) == 2
    assert AssetIR.from_dict(json.loads(json.dumps(ir.to_dict(), allow_nan=False))) == ir


@pytest.mark.parametrize(("suffix", "text", "code", "library", "raw", "where"), [
    ("urdf", '<robot>\n    <bad>\n </robot>', "URDF_READ_ERROR", "Expat", "mismatched tag: line 3, column 3", (3, 4)),
    ("xml", '<mujoco>\n   <worldbody><geom name="bad" size="bad"/></worldbody>\n</mujoco>',
     "MJCF_COMPILE_ERROR", "MuJoCo", "bad format in attribute 'size'", (2, 15)),
    ("gltf", '{\n  "asset": INVALID\n}', "GLTF_READ_ERROR", "pygltflib", "Expecting value: line 2 column 12", (2, 12)),
    ("usda", '#usda 1.0\ndef BAD! broken\n', "USD_READ_ERROR", "OpenUSD", "def BAD! broken", (2, 1)),
])
def test_malformed_native_text_and_compiler_locations(tmp_path, suffix, text, code, library, raw, where):
    if mod := {"xml": "mujoco", "gltf": "pygltflib", "usda": "pxr"}.get(suffix):
        pytest.importorskip(mod)
    path = tmp_path / f"bad.{suffix}"
    path.write_text(text)
    with pytest.raises(AssetError) as exc:
        get_importer(suffix).load(path)
    diagnostic = next(d for d in exc.value.diagnostics if d.code == code)
    assert (diagnostic.file, diagnostic.line, diagnostic.column) == (str(path), *where)
    assert diagnostic.native[0].library == library and raw in diagnostic.native[0].text
    assert str(diagnostic).startswith(f"{path}:{where[0]}:{where[1]}: error [{code}]")
    assert raw in str(diagnostic)


def test_urdf_source_metadata_is_lossless_but_does_not_affect_hash():
    from dataclasses import replace
    from unienv_sim.assets import SourceLocation

    ir = get_importer("urdf").load(FIXTURES / "fixture_pkg/robot.urdf").ir
    restored = AssetIR.from_dict(json.loads(json.dumps(ir.to_dict(), allow_nan=False)))
    assert restored.to_dict() == ir.to_dict()
    changed = replace(ir, links=(replace(ir.links[0], source=SourceLocation("elsewhere", 4, 2, "somewhere")), *ir.links[1:]))
    assert changed == ir and changed.content_hash() == ir.content_hash()


def test_mjcf_malformed_xml_reports_native_parse_and_expat_column(tmp_path):
    pytest.importorskip("mujoco")
    path = tmp_path / "malformed.xml"
    path.write_text('<mujoco>\n  <worldbody>\n  </mujoco>')
    with pytest.raises(AssetError) as error:
        get_importer("mjcf").load(path)
    diagnostic = next(d for d in error.value.diagnostics if d.code == "MJCF_COMPILE_ERROR")
    assert (diagnostic.file, diagnostic.line, diagnostic.column) == (str(path), 3, 5)
    assert [(d.library, bool(d.text)) for d in diagnostic.native] == [("MuJoCo", True), ("Expat", True)]


def test_mjcf_fixed_tendon_actuator_reduces_with_explicit_coupling(tmp_path):
    pytest.importorskip("mujoco")
    source = tmp_path / "tendon.xml"
    source.write_text('''<mujoco><worldbody>
      <body><joint name="driver" type="slide" axis="1 0 0"/><geom size=".05" mass=".1"/></body>
      <body><joint name="driven" type="slide" axis="1 0 0"/><geom size=".05" mass=".1"/></body>
      </worldbody><tendon><fixed name="pair"><joint joint="driver" coef="2"/>
      <joint joint="driven" coef="1"/></fixed></tendon>
      <equality><joint joint1="driven" joint2="driver" polycoef=".1 .5 0 0 0"/></equality>
      <actuator><general name="close" tendon="pair" forcerange="-4 4" ctrlrange="0 255"
          gainprm=".25 0 0" biastype="affine" biasprm="1 -10 -2"/></actuator></mujoco>''')
    result = get_importer("mjcf").load(source)
    a, = result.ir.actuators
    assert (a.name, a.joint, a.kind, a.tendon) == ("close", "driver", "position", "pair")
    assert (a.gear, a.kp, a.kd, a.control_scale, a.effort_limit) == pytest.approx((2.5, 62.5, 12.5, .025, 10.))
    assert a.effort_bias == pytest.approx(0.)
    assert a.source.file == str(source) and a.source.line and a.source.column
    assert any(d.code == "MJCF_TENDON_TRANSMISSION_REDUCED" and "pair" in d.message for d in result.diagnostics)
    source.write_text(source.read_text().split('<equality>')[0] + source.read_text().split('</equality>')[1])
    result = get_importer("mjcf").load(source)
    assert not result.ir.actuators
    assert any(item.feature == "tendon_actuator" and "pair" in item.detail for item in result.loss.entries)



def test_mjcf_linear_tendon_equality_import_includes_reference_length(tmp_path):
    pytest.importorskip("mujoco")
    from unienv_sim.assets import Asset, EqualitySolverParameters
    source = tmp_path / "tendon-equality.xml"
    source.write_text('''<mujoco><worldbody>
      <body name="a"><joint name="one" type="slide" ref=".1"/><geom size=".05" mass=".1"/></body>
      <body name="b"><joint name="two" type="slide" ref=".2"/><geom size=".05" mass=".1"/></body>
      </worldbody><tendon><fixed name="pair"><joint joint="one" coef="1"/>
      <joint joint="two" coef="-1"/></fixed></tendon>
      <equality><tendon name="equal" tendon1="pair" polycoef=".2 0 0 0 0"
      solref=".0050000002 1" solimp=".95 .99 .001"/>
      <connect name="loop" body1="a" body2="b" anchor="0 0 0" solref=".008 1" solimp=".9 .96 .001"/>
      </equality></mujoco>''')
    result = get_importer("mjcf").load(source)
    coupling, = result.ir.couplings
    assert (coupling.follower, coupling.leader) == ("one", "two")
    assert (coupling.multiplier, coupling.offset) == pytest.approx((1., .1))
    assert coupling.source.file == str(source) and "/equality" in coupling.source.element_path
    loop, = result.ir.loop_closures
    assert coupling.solver_parameters == EqualitySolverParameters((.0050000002, 1.), (.95, .99, .001, .5, 2.))
    assert loop.solver_parameters.solref == (.008, 1.)
    asset = Asset.load(source)
    roundtrip = Asset.load(asset.export("mjcf", tmp_path / "mjcf").path)
    assert roundtrip.ir.couplings[0].solver_parameters == coupling.solver_parameters
    assert roundtrip.ir.loop_closures[0].solver_parameters == loop.solver_parameters
    losses = asset.export("urdf+glb", tmp_path / "urdf").loss.entries
    assert {e.item for e in losses if e.feature == "equality_solver_parameters"} == {"one", "loop"}


def test_mjcf_disk_import_cache_checks_include_and_mesh(tmp_path, monkeypatch):
    pytest.importorskip("mujoco")
    import os
    from unienv_sim import Asset
    from unienv_sim.assets.importers.mjcf import MJCFImporter

    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    path = tmp_path / "robot.xml"
    include = tmp_path / "world.xml"
    mesh = tmp_path / "shape.obj"
    path.write_text('<mujoco><asset><mesh name="shape" file="shape.obj"/></asset><worldbody><include file="world.xml"/></worldbody></mujoco>')
    include.write_text('<mujoco><body name="a"><geom type="mesh" mesh="shape" density="200"/></body></mujoco>')
    mesh.write_text('v 0 0 0\nv 1 0 0\nv 0 1 0\nv 0 0 1\nf 1 3 2\nf 1 2 4\nf 1 4 3\nf 2 3 4\n')
    original = MJCFImporter._load_cacheable
    calls = []

    def load(self, source):
        calls.append(source)
        return original(self, source)

    monkeypatch.setattr(MJCFImporter, "_load_cacheable", load)
    before = Asset.load(path)
    found = Asset.load(path)
    assert calls == [path]
    assert found.ir.to_dict() == before.ir.to_dict() and found.diagnostics == before.diagnostics
    first_mass = found.ir.links[-1].inertial.mass
    include.write_text(include.read_text().replace('200', '300'))
    updated = Asset.load(path)
    assert len(calls) == 2 and updated.ir.links[-1].inertial.mass == pytest.approx(first_mass * 1.5)
    stat = mesh.stat()
    mesh.write_text(mesh.read_text().replace('v 1 0 0', 'v 2 0 0'))
    os.utime(mesh, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    assert Asset.load(path).ir.links[-1].inertial.mass == pytest.approx(first_mass * 3)
    assert len(calls) == 3


def test_simready_omnipbr_inputs_without_kit(tmp_path):
    pytest.importorskip('pxr')
    from pxr import Gf, Sdf, Usd, UsdGeom, UsdShade

    path = tmp_path / 'asset.usda'
    stage = Usd.Stage.CreateNew(str(path))
    prim = UsdGeom.Cube.Define(stage, '/Box').GetPrim()
    stage.SetDefaultPrim(prim)
    UsdGeom.BasisCurves.Define(stage, '/Box/GraspGuide').CreatePurposeAttr('guide')
    mat = UsdShade.Material.Define(stage, '/Box/Surface')
    shader = UsdShade.Shader.Define(stage, '/Box/Surface/Shader')
    # Deliberately no MDL file: inputs are data and need no compiler/Kit.
    shader.SetSourceAsset(Sdf.AssetPath('OmniPBR.mdl'), 'mdl')
    shader.SetSourceAssetSubIdentifier('OmniPBR', 'mdl')
    mat.CreateSurfaceOutput('mdl').ConnectToSource(shader.ConnectableAPI(), 'out')
    UsdShade.MaterialBindingAPI.Apply(prim).Bind(mat)
    for key, file in (('diffuse_texture', 'albedo.png'), ('normalmap_texture', 'normal.png'), ('ORM_texture', 'orm.png')):
        (tmp_path / file).write_bytes(b'texture path fixture')
        shader.CreateInput(key, Sdf.ValueTypeNames.Asset).Set(Sdf.AssetPath(file))
    shader.CreateInput('enable_ORM_texture', Sdf.ValueTypeNames.Bool).Set(True)
    shader.CreateInput('ao_to_diffuse', Sdf.ValueTypeNames.Float).Set(1.)
    shader.CreateInput('metallic_constant', Sdf.ValueTypeNames.Float).Set(.7)
    shader.CreateInput('reflection_roughness_constant', Sdf.ValueTypeNames.Float).Set(.6)
    shader.CreateInput('diffuse_tint', Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(.8, .9, 1.))
    stage.GetRootLayer().Save()
    result = get_importer('usda').load(path)
    material, = [geom.material for link in result.ir.links for geom in link.visuals]
    assert material.base_color == pytest.approx((.8, .9, 1., 1.))
    assert (material.base_color_texture, material.normal_texture) == ('albedo.png', 'normal.png')
    assert material.metallic_roughness_texture == material.occlusion_texture == 'orm.png'
    assert (material.metallic, material.roughness) == pytest.approx((.7, .6))
    assert not any(d.code == 'USD_MDL_UNSUPPORTED' for d in result.diagnostics)
    assert not any('BasisCurves' in d.message for d in result.diagnostics)


@pytest.fixture
def physics_glb(tmp_path):
    pytest.importorskip("pygltflib")
    ext = "KHR_physics_rigid_bodies"
    basis = ((0., 0., 0.), (1., 0., 0.), (0., 1., 0.), (0., 0., 1.))
    faces = ((0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3))
    vertices = struct.pack("<36f", *(v for face in faces for i in face for v in basis[i]))
    hull = struct.pack("<12f", 0, 0, 0, .1, 0, 0, 0, .2, 0, 0, 0, .3)
    second = struct.pack("<12f", 1, 0, 0, 1.1, 0, 0, 1, .2, 0, 1, 0, .3)
    blob = vertices + b"\0" * 4 + hull + second
    document = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}],
        "extensionsUsed": [ext], "extensionsRequired": [ext],
        "extensions": {ext: {"physicsMaterials": [{"staticFriction": .4, "dynamicFriction": .4, "restitution": .2}]}},
        "nodes": [{"translation": [2, 3, 4], "children": [1], "extensions": {ext: {"motion":
                   {"mass": 2, "centerOfMass": [.1, .2, .3], "inertiaDiagonal": [2, 3, 4],
                    "inertiaOrientation": [0, 0, math.sqrt(.5), math.sqrt(.5)]}}},
                   "extras": {"mass": 2, "density": 689, "collisionHulls":
                              {"bufferView": 1, "byteOffset": 4, "counts": [4, 4], "materials": [-1, 0]}}},
                  {"mesh": 0, "scale": [5, 5, 5], "extensions": {ext:
                   {"collider": {"geometry": {"node": 1, "convexHull": True}, "physicsMaterial": 0}}}}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "material": 0}]}],
        "buffers": [{"byteLength": len(blob)}],
        "bufferViews": [{"buffer": 0, "byteLength": len(vertices)},
                        {"buffer": 0, "byteOffset": len(vertices), "byteLength": len(blob) - len(vertices)}],
        "accessors": [{"bufferView": 0, "componentType": 5126, "count": 12, "type": "VEC3"}],
        "materials": [{"pbrMetallicRoughness": {"metallicFactor": .3, "roughnessFactor": .6}}]}

    def load():
        encoded = json.dumps(document).encode()
        encoded += b" " * (-len(encoded) % 4)
        path = tmp_path / "physics.glb"
        path.write_bytes(struct.pack("<4s4I", b"glTF", 2, 28 + len(encoded) + len(blob), len(encoded), 0x4E4F534A)
                         + encoded + struct.pack("<2I", len(blob), 0x004E4942) + blob)
        return get_importer("glb").load(path)
    return document, ext, load


def test_glb_preserves_authored_physics_packed_hulls_and_pbr(physics_glb):
    _, _, load = physics_glb
    result = load()
    link, = result.ir.links
    assert not validate_ir(result.ir) and not result.loss
    assert link.inertial.mass == 2 and link.inertial.source == "file"
    assert link.inertial.com == pytest.approx((2.1, -4.3, 3.2))
    assert link.inertial.inertia == pytest.approx((3., 4., 2., 0., 0., 0.))
    first, second = link.collisions
    assert isinstance(first.geometry, TriangleMesh) and first.mesh_approximation == "convex_hull"
    assert sorted(v[0] for v in first.geometry.vertices) == pytest.approx([2, 2, 2, 2.1])
    assert sorted(v[0] for v in second.geometry.vertices) == pytest.approx([3, 3, 3, 3.1])
    assert first.contact.friction is None and second.contact.friction == .4 and second.contact.restitution == .2
    material = link.visuals[0].material
    assert (material.metallic, material.roughness) == (.3, .6)


def test_glb_computes_inertia_from_hulls_without_changing_authored_mass_or_com(physics_glb):
    doc, ext, load = physics_glb
    motion = doc["nodes"][0]["extensions"][ext]["motion"]
    del motion["inertiaDiagonal"], motion["inertiaOrientation"]
    link, = load().ir.links
    assert link.inertial.source == "computed" and link.inertial.mass == 2
    assert link.inertial.com == pytest.approx((2.1, -4.3, 3.2))
    # The plain extras alone also carry the mass and packed convex shapes.
    for node in doc["nodes"]:
        del node["extensions"]
    del doc["extensionsUsed"], doc["extensionsRequired"], doc["extensions"]
    doc["nodes"][0]["extras"]["collisionHulls"]["materials"] = [-1, -1]
    link, = load().ir.links
    assert link.inertial.source == "computed" and link.inertial.mass == 2 and len(link.collisions) == 2


def test_gltf_khr_mesh_collider_without_packed_hulls(physics_glb):
    doc, _, load = physics_glb
    del doc["nodes"][0]["extras"]["collisionHulls"]
    link, = load().ir.links
    collider, = link.collisions
    assert collider.contact.friction == .4
    assert sorted(v[0] for v in collider.geometry.vertices) == pytest.approx([2, 2, 2, 7])
    assert sorted(v[2] for v in collider.geometry.vertices) == pytest.approx([3, 3, 3, 8])


@pytest.mark.parametrize("case,detail", [("joint", "joints are not supported"), ("truncated", "exceed their bufferView"),
    ("friction", "distinct static and dynamic friction"), ("kinematic", "Kinematic glTF bodies"),
    ("wrong_mass", "consistent with its extras")])
def test_glb_refuses_unrepresentable_or_corrupt_physics(physics_glb, case, detail):
    doc, ext, load = physics_glb
    root = doc["extensions"][ext]
    node = doc["nodes"][0]
    if case == "joint":
        root["physicsJoints"] = [{}]
    elif case == "truncated":
        node["extras"]["collisionHulls"]["counts"][-1] = 5
    elif case == "friction":
        root["physicsMaterials"][0]["dynamicFriction"] = .2
    elif case == "kinematic":
        node["extensions"][ext]["motion"]["isKinematic"] = True
    else:
        node["extras"]["mass"] = 3
    with pytest.raises(AssetError) as error:
        load()
    assert any(d.code == "GLTF_PHYSICS_UNSUPPORTED" and detail in d.message for d in error.value.diagnostics)


@pytest.mark.parametrize("where", ["used", "required", "node", "legacy_only"])
def test_glb_refuses_unsupported_extension_even_without_khr_physics(physics_glb, where):
    doc, _, load = physics_glb
    if where == "legacy_only":
        del doc["extensions"], doc["extensionsUsed"], doc["extensionsRequired"]
        for node in doc["nodes"]:
            node.pop("extensions", None)
            node.pop("extras", None)
        doc["extensionsUsed"] = ["OMI_collider"]
    elif where in {"used", "required"}:
        doc["extensionsUsed" if where == "used" else "extensionsRequired"].append("OMI_collider")
    else:
        doc["nodes"][1]["extensions"]["OMI_collider"] = {"collider": 0}
    with pytest.raises(AssetError) as error:
        load()
    assert any(d.code == "GLTF_PHYSICS_UNSUPPORTED" and "OMI_collider" in d.message for d in error.value.diagnostics)


def test_glb_allows_known_visual_extensions_with_physics(physics_glb):
    doc, _, load = physics_glb
    doc["extensionsUsed"] += ["KHR_materials_clearcoat", "KHR_texture_transform", "EXT_meshopt_compression"]
    assert load().ir.links[0].inertial.mass == 2


@pytest.mark.parametrize("offset", [False, True])
def test_usd_isolated_body_uses_scene_placement_and_keeps_stage_datum(tmp_path, offset):
    pytest.importorskip("pxr")
    from pxr import Gf, Usd, UsdGeom as G, UsdPhysics as P, UsdShade as S
    from unienv_sim.assets import Asset

    path = tmp_path / "single.usda"
    stage = Usd.Stage.CreateNew(str(path))
    G.SetStageUpAxis(stage, G.Tokens.z)
    G.SetStageMetersPerUnit(stage, 1.)
    stage.SetDefaultPrim(G.Xform.Define(stage, "/Model").GetPrim())
    body = G.Xform.Define(stage, "/Model/Body")
    if offset:
        body.AddTranslateOp().Set(Gf.Vec3d(1, 2, 3))
        body.AddRotateZOp().Set(90.)
    P.RigidBodyAPI.Apply(body.GetPrim())
    mass = P.MassAPI.Apply(body.GetPrim())
    mass.CreateMassAttr(2.)
    mass.CreateCenterOfMassAttr(Gf.Vec3f(.5, 0, 0))
    mass.CreateDiagonalInertiaAttr(Gf.Vec3f(2, 3, 4))
    box = G.Cube.Define(stage, "/Model/Body/Box")
    box.AddTranslateOp().Set(Gf.Vec3d(1, 0, 0))
    P.CollisionAPI.Apply(box.GetPrim())
    material = S.Material.Define(stage, "/Model/Surface")
    physics = P.MaterialAPI.Apply(material.GetPrim())
    physics.CreateStaticFrictionAttr(.85)
    physics.CreateDynamicFrictionAttr(.15)
    physics.CreateRestitutionAttr(.2)
    S.MaterialBindingAPI.Apply(box.GetPrim()).Bind(material, materialPurpose="physics")
    G.Xform.Define(stage, "/Model/Body/Marker").AddTranslateOp().Set(Gf.Vec3d(2, 0, 0))
    stage.SetTimeCodesPerSecond(24.)
    if offset:
        from pxr import Sdf

        scene = P.Scene.Define(stage, '/Physics').GetPrim()
        scene.CreateAttribute('physxScene:timeStepsPerSecond', Sdf.ValueTypeNames.Int).Set(250)
    stage.GetRootLayer().Save()

    asset = Asset.load({"*": path})
    from unienv_sim.assets._probe_clock import ProbeClock

    clock = ProbeClock.source(asset)
    assert (clock.mode, clock.timestep_s, clock.control_dt_s) == (
        ('authored', .004, .012) if offset else ('backend_default', None, .01))
    assert asset.ir.root == "Body" and not asset.ir.joints and len(asset.ir.links) == 1
    assert "USD_FREE_BASE" in {d.code for d in asset.diagnostics}
    link, = asset.ir.links
    assert link.inertial.mass == 2.
    assert link.inertial.com == pytest.approx((1, 2.5, 3) if offset else (.5, 0, 0))
    assert link.inertial.inertia == pytest.approx((3, 2, 4, 0, 0, 0) if offset else (2, 3, 4, 0, 0, 0))
    assert link.collisions[0].origin.position == pytest.approx((1, 3, 3) if offset else (1, 0, 0))
    assert link.visuals[0].origin == link.collisions[0].origin
    assert asset.ir.frames[0].origin.position == pytest.approx((1, 4, 3) if offset else (2, 0, 0))
    from unienv_sim.plugins import backends

    for backend in ("isaaclab", "isaaclab-newton", "ovphysx"):
        if backend not in backends():
            continue
        handle = asset.handle(backend, "physics")
        transported = handle.file("usd")
        assert (transported == path) is (not offset)
        loaded = Usd.Stage.Open(str(transported))
        collider, = (prim for prim in loaded.Traverse() if prim.HasAPI(P.CollisionAPI))
        bound, _ = S.MaterialBindingAPI(collider).ComputeBoundMaterial("physics")
        contact = P.MaterialAPI(bound.GetPrim())
        assert contact.GetStaticFrictionAttr().Get() == pytest.approx(.85)
        assert contact.GetDynamicFrictionAttr().Get() == pytest.approx(.15)
        assert contact.GetRestitutionAttr().Get() == pytest.approx(.2)
        assert "contact_parameter" not in handle.loss("usd").features()

    from unienv_sim.assets.overrides import AssetOverrides, LinkOverride

    override = asset.with_overrides(AssetOverrides(links={"Body": LinkOverride(friction=.3)}))
    updated = override.ir.links[0].collisions[0].contact
    assert updated.friction == updated.backends["usd"]["static_friction"] == .3

    # An actual enabled joint must not collapse, even with the importer's prefix.
    joint = P.Joint.Define(stage, "/Model/__usd_body")
    joint.CreateBody1Rel().SetTargets([body.GetPath()])
    stage.GetRootLayer().Save()
    ir = get_importer("usd").load(path).ir
    assert ir.root == "world" and ir.joints[0].type == "floating"


@pytest.mark.parametrize("schema", [False, True])
def test_usd_reads_authored_mesh_cooking_with_or_without_schema(tmp_path, schema):
    pytest.importorskip("pxr")
    from pxr import Sdf, Usd, UsdGeom, UsdPhysics

    path = tmp_path / "mesh.usda"
    stage = Usd.Stage.CreateNew(str(path))
    mesh = UsdGeom.Mesh.Define(stage, "/Mesh")
    mesh.CreateSubdivisionSchemeAttr("none")
    mesh.CreatePointsAttr([(0, 0, 0), (1, 0, 0), (0, 1, 0)])
    mesh.CreateFaceVertexCountsAttr([3])
    mesh.CreateFaceVertexIndicesAttr([0, 1, 2])
    prim = mesh.GetPrim()
    stage.SetDefaultPrim(prim)
    UsdPhysics.CollisionAPI.Apply(prim)
    if schema:
        attr = UsdPhysics.MeshCollisionAPI.Apply(prim).CreateApproximationAttr()
    else:
        attr = prim.CreateAttribute("physics:approximation", Sdf.ValueTypeNames.Token, custom=False)
    for token, expected in [("convexDecomposition", "convex_decomposition"), ("convexHull", "convex_hull"), ("none", "mesh")]:
        attr.Set(token)
        stage.GetRootLayer().Save()
        collider, = get_importer("usd").load(path).ir.links[0].collisions
        assert collider.mesh_approximation == expected
    attr.Set("sdf")
    stage.GetRootLayer().Save()
    result = get_importer("usd").load(path)
    assert any(loss.feature == "usd_collision_approximation" and loss.collision_exact is False for loss in result.loss.entries)


@pytest.mark.parametrize("orient,scale", [("rightHanded", 1), ("leftHanded", 1), ("leftHanded", -1)])
def test_usd_mixed_polygon_faces_preserve_order_winding_and_corners(tmp_path, orient, scale):
    pytest.importorskip("pxr")
    import numpy as np
    from pxr import Gf, Sdf, Usd, UsdGeom

    stage = Usd.Stage.CreateNew(str(tmp_path / "polygons.usda"))
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    UsdGeom.SetStageMetersPerUnit(stage, 1.)
    mesh = UsdGeom.Mesh.Define(stage, "/mesh")
    mesh.CreateSubdivisionSchemeAttr("none")
    mesh.CreateOrientationAttr(orient)
    mesh.AddScaleOp().Set(Gf.Vec3f(scale, 1, 1))
    points = [(0., 0., 0.), (2., 0., 0.), (2., 2., 0.), (0., 2., 0.), (1., .5, 0.)]
    polygons = [(0, 1, 2), (0, 1, 2, 3), (0, 1, 1, 0), (0, 1, 2, 4, 3), (0, 2, 3), (0, 1, 4, 3), (0, 3)]
    indices = [i for face in polygons for i in face]
    mesh.CreatePointsAttr(points)
    mesh.CreateFaceVertexCountsAttr([len(face) for face in polygons])
    mesh.CreateFaceVertexIndicesAttr(indices)
    mesh.CreateHoleIndicesAttr([4])

    st = UsdGeom.PrimvarsAPI(mesh).CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray, "faceVarying")
    st.Set([(float(i), .5) for i in range(len(indices))])
    stage.GetRootLayer().Save()

    imported = get_importer("usd").load(tmp_path / "polygons.usda")
    shape, = [g.geometry for link in imported.ir.links for g in link.visuals]
    corners = ((0, 1, 2), (6, 3, 4), (4, 5, 6), (12, 13, 14), (11, 12, 14), (11, 14, 15),
               (19, 20, 21), (19, 21, 22))
    if (orient == "leftHanded") != (scale < 0):
        corners = tuple(row[::-1] for row in corners)
    assert shape.faces == tuple(tuple(indices[i] for i in row) for row in corners)
    assert shape.texcoords == tuple(tuple((float(i), .5) for i in row) for row in corners)
    assert shape.vertices == tuple(points)
    assert np.asarray(shape.vertices).dtype == np.float64
    assert np.asarray(shape.faces).dtype == np.asarray([0]).dtype
    assert not any(loss.feature == "usd_mesh_face" for loss in imported.loss.entries)


@pytest.mark.parametrize("duplicate,expected", [
    (0, (0, 2, 3)), (1, (0, 2, 3)), (2, (0, 1, 2)), (3, (0, 1, 2)),
    (None, None),
])
def test_usd_material_subset_preserves_visible_triangle_of_collapsed_quad(tmp_path, duplicate, expected):
    pytest.importorskip("pxr")
    from pxr import Sdf, Usd, UsdGeom, UsdShade

    path = tmp_path / "quad.usda"
    stage = Usd.Stage.CreateNew(str(path))
    UsdGeom.SetStageUpAxis(stage, "Z")
    UsdGeom.SetStageMetersPerUnit(stage, 1.)
    root = UsdGeom.Xform.Define(stage, "/Root").GetPrim()
    stage.SetDefaultPrim(root)
    mesh = UsdGeom.Mesh.Define(stage, "/Root/Mesh")
    mesh.CreateSubdivisionSchemeAttr("none")
    points = [(0., 0., 0.), (1., 0., 0.), (0., 1., 0.)]
    if duplicate is None:
        # A self-crossing quad is not equivalent to a triangle.
        points = [(0., 0., 0.), (1., 1., 0.), (0., 1., 0.), (1., 0., 0.)]
    else:
        points.insert(duplicate + 1, points[duplicate % 3])
    mesh.CreatePointsAttr(points)
    mesh.CreateFaceVertexCountsAttr([4, 3])
    mesh.CreateFaceVertexIndicesAttr([0, 1, 2, 3, 0, 1, 2] if duplicate is None else [0, 1, 2, 3, *expected])
    uv = [(float(i), 0.) for i in range(7)]
    UsdGeom.PrimvarsAPI(mesh).CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray, "faceVarying").Set(uv)
    binding = UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim())
    binding.SetMaterialBindSubsetsFamilyType(UsdGeom.Tokens.partition)
    for i, (name, rgb) in enumerate((("Red", (1., 0., 0.)), ("Blue", (0., 0., 1.)))):
        subset = binding.CreateMaterialBindSubset(name, [i])
        material = UsdShade.Material.Define(stage, f"/Root/{name}")
        shader = UsdShade.Shader.Define(stage, f"/Root/{name}/Surface")
        shader.CreateIdAttr("UsdPreviewSurface")
        shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(rgb)
        shader.CreateOutput("surface", Sdf.ValueTypeNames.Token)
        material.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")
        UsdShade.MaterialBindingAPI.Apply(subset.GetPrim()).Bind(material)
    stage.GetRootLayer().Save()

    result = get_importer("usd").load(path)
    by_color = {g.material.base_color: g.geometry for link in result.ir.links for g in link.visuals}
    red = ((0, 1, 2), (0, 2, 3)) if expected is None else (expected,)
    assert by_color[(1., 0., 0., 1.)].texcoords == tuple(tuple(uv[i] for i in face) for face in red)
    assert by_color[(0., 0., 1., 1.)].texcoords == (tuple(uv[4:]),)
    assert result.ir.provenance.importer_version == ("34" if expected is None else "21")
    assert ("usd_nonsimple_visual_quad" in result.loss.features()) == (expected is None)
    assert not any(loss.feature == "usd_mesh_face" for loss in result.loss.entries)


@pytest.mark.parametrize("textured,constant", [("metallic", 0.), ("roughness", 0.), ("metallic", .4)])
def test_usd_material_subset_allows_one_packed_scalar_with_exact_zero_factor(tmp_path, textured, constant):
    pytest.importorskip("pxr")
    from PIL import Image

    Image.new("RGB", (4, 4), (29, 177, 235)).save(tmp_path / "orm.png")
    other = "roughness" if textured == "metallic" else "metallic"
    channel = "b" if textured == "metallic" else "g"
    stage = tmp_path / "material.usda"
    stage.write_text('''#usda 1.0
(defaultPrim = "Mesh"
 upAxis = "Z"
 metersPerUnit = 1)
def Mesh "Mesh" (prepend apiSchemas = ["MaterialBindingAPI"])
{
    int[] faceVertexCounts = [3]
    int[] faceVertexIndices = [0, 1, 2]
    point3f[] points = [(0, 0, 0), (1, 0, 0), (0, 1, 0)]
    uniform token subdivisionScheme = "none"
    texCoord2f[] primvars:st = [(0, 0), (1, 0), (0, 1)] (interpolation = "faceVarying")
    uniform token subsetFamily:materialBind:familyType = "partition"
    def GeomSubset "Coating" (prepend apiSchemas = ["MaterialBindingAPI"])
    {
        uniform token elementType = "face"
        uniform token familyName = "materialBind"
        int[] indices = [0]
        rel material:binding = </Coating>
    }
}
def Material "Coating"
{
    token outputs:surface.connect = </Coating/Preview.outputs:surface>
    def Shader "Preview"
    {
        uniform token info:id = "UsdPreviewSurface"
        float inputs:ACTIVE.connect = </Coating/ORM.outputs:CHANNEL>
        float inputs:OTHER = CONSTANT
        token outputs:surface
    }
    def Shader "UV"
    {
        uniform token info:id = "UsdPrimvarReader_float2"
        token inputs:varname = "st"
        float2 outputs:result
    }
    def Shader "ORM"
    {
        uniform token info:id = "UsdUVTexture"
        asset inputs:file = @orm.png@
        token inputs:wrapS = "repeat"
        token inputs:wrapT = "repeat"
        token inputs:sourceColorSpace = "raw"
        float2 inputs:st.connect = </Coating/UV.outputs:result>
        float outputs:CHANNEL
    }
}
'''.replace("ACTIVE", textured).replace("OTHER", other).replace("CONSTANT", str(constant)).replace("CHANNEL", channel))
    result = get_importer("usd").load(stage)
    visual, = [g for link in result.ir.links for g in link.visuals]
    pbr = visual.material
    if constant:
        assert pbr.metallic_roughness_texture is None
        sample, = pbr.texture_samples
        assert (sample.field, sample.channel) == (textured + "_texture", channel)
        assert getattr(pbr, sample.field) == "orm.png"
    else:
        assert pbr.metallic_roughness_texture == "orm.png"
        assert not pbr.metallic_texture and not pbr.roughness_texture and not pbr.texture_samples
    assert getattr(pbr, textured) == 1. and getattr(pbr, other) == pytest.approx(constant)


@pytest.mark.parametrize('collider', [False, True])
def test_usd_exactly_collapsed_render_quad_has_no_geometry_loss(tmp_path, collider):
    pytest.importorskip('pxr')
    from pxr import Sdf, Usd, UsdGeom, UsdPhysics

    path = tmp_path / 'collapsed_render.usda'
    stage = Usd.Stage.CreateNew(str(path))
    UsdGeom.SetStageUpAxis(stage, 'Z')
    UsdGeom.SetStageMetersPerUnit(stage, 1.)
    mesh = UsdGeom.Mesh.Define(stage, '/Mesh')
    mesh.CreateSubdivisionSchemeAttr('none')
    mesh.CreatePointsAttr([(0,0,0), (0,0,0), (1,0,0), (1,0,0), (0,1,0)])
    mesh.CreateFaceVertexCountsAttr([4, 3])
    mesh.CreateFaceVertexIndicesAttr([0, 1, 2, 3, 0, 2, 4])
    st = UsdGeom.PrimvarsAPI(mesh).CreatePrimvar('st', Sdf.ValueTypeNames.TexCoord2fArray, 'faceVarying')
    st.Set([(7,7)]*4+[(0,0),(1,0),(0,1)])
    if collider:
        UsdPhysics.CollisionAPI.Apply(mesh.GetPrim())
    stage.GetRootLayer().Save()

    result = get_importer('usd').load(path)
    visual, = [g for link in result.ir.links for g in link.visuals]
    assert visual.geometry.texcoords == (((0.,0.), (1.,0.), (0.,1.)),)
    assert any(loss.feature == 'usd_mesh_face' for loss in result.loss.entries) == collider


@pytest.mark.parametrize('concave', [False, True])
def test_usd_repeated_ngon_corner_keeps_original_fan_uvs_only_for_convex_surface(tmp_path, concave):
    pytest.importorskip('pxr')
    from pxr import Sdf, Usd, UsdGeom

    path = tmp_path / 'fan.usda'
    stage = Usd.Stage.CreateNew(str(path))
    UsdGeom.SetStageUpAxis(stage, 'Z')
    UsdGeom.SetStageMetersPerUnit(stage, 1.)
    mesh = UsdGeom.Mesh.Define(stage, '/Mesh')
    mesh.CreateSubdivisionSchemeAttr('none')
    mesh.CreatePointsAttr([(0,0,0), (1,0,0), (1,0,0), (.25,.25,0) if concave else (1,1,.01), (0,1,0), (-1,0,0)])
    mesh.CreateFaceVertexCountsAttr([5, 3])
    mesh.CreateFaceVertexIndicesAttr([0, 1, 2, 3, 4, 0, 4, 5])
    uv = [(float(i), .5) for i in range(8)]
    UsdGeom.PrimvarsAPI(mesh).CreatePrimvar('st', Sdf.ValueTypeNames.TexCoord2fArray, 'faceVarying').Set(uv)
    stage.GetRootLayer().Save()

    result = get_importer('usd').load(path)
    visual, = [g for link in result.ir.links for g in link.visuals]
    expected = ((0,4,5),) if concave else ((0,2,3), (0,3,4), (0,4,5))
    expected_uv = ((5,6,7),) if concave else ((0,2,3), (0,3,4), (5,6,7))
    assert visual.geometry.faces == expected
    assert visual.geometry.texcoords == tuple(tuple(uv[i] for i in face) for face in expected_uv)
    assert any(loss.feature == 'usd_mesh_face' for loss in result.loss.entries) == concave


def test_usd_warped_render_quad_keeps_native_fan_when_axis_projection_collapses(tmp_path):
    pytest.importorskip('pxr')
    from pxr import Sdf, Usd, UsdGeom

    path = tmp_path / 'warped_quad.usda'
    stage = Usd.Stage.CreateNew(str(path))
    UsdGeom.SetStageUpAxis(stage, 'Z')
    mesh = UsdGeom.Mesh.Define(stage, '/Mesh')
    mesh.CreateSubdivisionSchemeAttr('none')
    mesh.CreatePointsAttr([(1,0,0),(0,3,28),(0,3,16),(0,0,0)])
    mesh.CreateFaceVertexCountsAttr([4])
    mesh.CreateFaceVertexIndicesAttr([0,1,2,3])
    uv = [(0.,0.),(1.,0.),(0.,1.),(.5,.5)]
    UsdGeom.PrimvarsAPI(mesh).CreatePrimvar('st', Sdf.ValueTypeNames.TexCoord2fArray, 'faceVarying').Set(uv)
    stage.GetRootLayer().Save()
    imported = get_importer('usd').load(path)
    assert imported.ir.provenance.importer_version == '26'
    visual, = imported.ir.links[0].visuals
    assert visual.geometry.faces == ((0,1,2),(0,2,3))
    assert visual.geometry.texcoords == ((uv[0],uv[1],uv[2]),(uv[0],uv[2],uv[3]))
    assert not any(loss.feature == 'usd_mesh_face' for loss in imported.loss.entries)


def _import_usd_quad(tmp_path, points, *, collider=False):
    pytest.importorskip("pxr")
    from pxr import Sdf, Usd, UsdGeom, UsdPhysics

    path = tmp_path / "quad.usda"
    stage = Usd.Stage.CreateNew(str(path))
    UsdGeom.SetStageUpAxis(stage, "Z")
    UsdGeom.SetStageMetersPerUnit(stage, 1.)
    mesh = UsdGeom.Mesh.Define(stage, "/Mesh")
    mesh.CreateSubdivisionSchemeAttr("none")
    mesh.CreatePointsAttr([*points, (0, 0, 0), (1, 0, 0), (0, 1, 0)])
    mesh.CreateFaceVertexCountsAttr([4, 3])
    mesh.CreateFaceVertexIndicesAttr(list(range(7)))
    st = UsdGeom.PrimvarsAPI(mesh).CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray, "faceVarying")
    st.Set([(float(i), .5) for i in range(7)])
    if collider:
        UsdPhysics.CollisionAPI.Apply(mesh.GetPrim())
    stage.GetRootLayer().Save()
    return get_importer("usd").load(path)


@pytest.mark.parametrize("points", [
    # A fold with perpendicular fan triangles.
    [(-.74056685, 1.03096747, 1.19030523), (-.74056685, 1.03016734, 1.18950522),
     (-.74056685, 1.03096747, 1.18950522), (-.741366863, 1.03096747, 1.18950522)],
    # A 30 nm edge disappears in the dominant projection, but not in 3D.
    [(-.00550761912, -.071134761, .804585099), (-.00578817958, -.0711347908, .804710746),
     (-.00581263518, -.071134761, .804711401), (-.00581263518, -.0711347908, .804711401)],
    # A planar bow tie with a vanishing signed area.
    [(-.0010380185, -.00194046029, .00521957362), (-.000521432259, -.00194046029, .00529617304),
     (-.000521413167, -.00194046029, .00529617304), (-.00103803759, -.00194046029, .00521957362)],
], ids=["fold", "short_edge", "bow_tie"])
def test_usd_nonsimple_visual_quad_uses_openusd_fan(tmp_path, points):
    result = _import_usd_quad(tmp_path, points)
    visual, = result.ir.links[0].visuals
    assert result.ir.provenance.importer_version == "34"
    assert visual.geometry.faces == ((0, 1, 2), (0, 2, 3), (4, 5, 6))
    assert visual.geometry.texcoords == tuple(tuple((i, .5) for i in f) for f in visual.geometry.faces)
    loss, = [e for e in result.loss.entries if e.feature == "usd_nonsimple_visual_quad"]
    assert loss.category == "approximated" and "face 0" in loss.detail
    assert sum(d.code == "USD_NONSIMPLE_VISUAL_QUAD" for d in result.diagnostics) == 1
    assert "usd_mesh_face" not in result.loss.features()


@pytest.mark.parametrize("points,collider,version,faces", [
    ([(0, 0, 0), (1, 0, 0), (0, 0, 0), (0, 1, 0)], False, "24", ()),
    ([(1, 0, 0), (0, 0, 1), (0, 0, 0), (0, 1e-15, 0)], False, "34", ((0, 1, 2),)),
    ([(0, 0, 0), (1, 1, 0), (0, 1, 0), (1, 0, 0)], True, "19", ()),
    ([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], False, "19", ((3, 0, 1), (1, 2, 3))),
], ids=["empty_fan", "tiny_second_triangle", "collider", "ordinary"])
def test_usd_fan_filters_only_nonsimple_visual_quads(tmp_path, points, collider, version, faces):
    result = _import_usd_quad(tmp_path, points, collider=collider)
    visual, = result.ir.links[0].visuals
    assert result.ir.provenance.importer_version == version
    assert visual.geometry.faces == (*faces, (4, 5, 6))
    if collider:
        collision, = result.ir.links[0].collisions
        assert collision.geometry.faces == ((4, 5, 6),)
    assert ("usd_mesh_face" in result.loss.features()) == collider
    assert ("usd_nonsimple_visual_quad" in result.loss.features()) == (version == "34")


def test_usd_material_subset_omits_collinear_face_without_reassigning_uvs(tmp_path):
    pytest.importorskip('pxr')
    from pxr import Sdf, Usd, UsdGeom, UsdShade

    path = tmp_path / 'subset.usda'
    stage = Usd.Stage.CreateNew(str(path))
    mesh = UsdGeom.Mesh.Define(stage, '/Mesh')
    stage.SetDefaultPrim(mesh.GetPrim())
    mesh.CreateSubdivisionSchemeAttr('none')
    mesh.CreatePointsAttr([(0, 0, 0), (1, 0, 0), (0, 1, 0), (2, 0, 0), (3, 0, 0)])
    mesh.CreateFaceVertexCountsAttr([4, 3])
    mesh.CreateFaceVertexIndicesAttr([0, 1, 3, 4, 0, 1, 2])
    uv = [(float(i), .5) for i in range(7)]
    UsdGeom.PrimvarsAPI(mesh).CreatePrimvar('st', Sdf.ValueTypeNames.TexCoord2fArray, 'faceVarying').Set(uv)
    binding = UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim())
    subset = binding.CreateMaterialBindSubset('Finish', [1])
    mat = UsdShade.Material.Define(stage, '/Finish')
    shader = UsdShade.Shader.Define(stage, '/Finish/Preview')
    shader.CreateIdAttr('UsdPreviewSurface')
    mat.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), 'surface')
    UsdShade.MaterialBindingAPI.Apply(subset.GetPrim()).Bind(mat)
    stage.GetRootLayer().Save()

    result = get_importer('usd').load(path)
    assert result.ir.provenance.importer_version == '28'
    visual, = [g for link in result.ir.links for g in link.visuals]
    assert visual.material.name == 'Finish'
    assert visual.geometry.texcoords == (tuple(uv[4:]),)
    assert len(visual.geometry.faces) == 1
    loss, = [e for e in result.loss.entries if e.feature == 'usd_zero_area_visual_face']
    assert 'face 0' in loss.detail


@pytest.mark.parametrize('mode', ['constant', 'uniform', 'vertex', 'varying', 'faceVarying'])
def test_usd_subset_corner_stream_and_first_use_remap(tmp_path, mode):
    pytest.importorskip('pxr')
    from pxr import Sdf, Usd, UsdGeom, UsdShade

    path = tmp_path / 'subset.usda'
    stage = Usd.Stage.CreateNew(str(path))
    UsdGeom.SetStageMetersPerUnit(stage, 1.)
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    mesh = UsdGeom.Mesh.Define(stage, '/Mesh')
    stage.SetDefaultPrim(mesh.GetPrim())
    mesh.CreateSubdivisionSchemeAttr('none')
    mesh.CreateOrientationAttr('leftHanded')
    points = ((-2., -2., 0.), (-1., -1., 0.), (0., 0., 0.), (1., 0., 0.),
              (1., 1., 0.), (0., 1., 0.), (0., 0., 0.))  # 2 and 6 must not weld
    indices = (5, 2, 3, 2, 3, 4, 5, 2, 3, 4, 5, 4, 6, 3, 4, 5)
    mesh.CreatePointsAttr(points)
    mesh.CreateFaceVertexCountsAttr([3, 4, 3, 3, 3])
    mesh.CreateFaceVertexIndicesAttr(indices)
    mesh.CreateHoleIndicesAttr([2])
    count = dict(constant=1, uniform=5, vertex=7, varying=7, faceVarying=16)[mode]
    uv = [(float(i), .25) for i in range(count)]
    st = UsdGeom.PrimvarsAPI(mesh).CreatePrimvar('st', Sdf.ValueTypeNames.TexCoord2fArray, mode)
    st.Set(uv)
    st.SetIndices(list(reversed(range(count))))
    basis = ((1., 0., 0.), (0., 1., 0.), (0., 0., 1.))
    mesh.CreateNormalsAttr([basis[i % 3] for i in range(count)])
    mesh.SetNormalsInterpolation(mode)
    binding = UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim())
    # Authored out of slot and face order; the emitted parts use path order.
    for name, members in [('Zinc', [4]), ('Amber', [3, 1])]:
        subset = binding.CreateMaterialBindSubset(name, members)
        mat = UsdShade.Material.Define(stage, '/' + name)
        shader = UsdShade.Shader.Define(stage, '/' + name + '/Preview')
        shader.CreateIdAttr('UsdPreviewSurface')
        mat.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), 'surface')
        UsdShade.MaterialBindingAPI.Apply(subset.GetPrim()).Bind(mat)
    stage.GetRootLayer().Save()

    result = get_importer('usd').load(path)
    visuals = [g for link in result.ir.links for g in link.visuals]
    assert [g.name for g in visuals] == ['Mesh', 'Mesh__Amber', 'Mesh__Zinc']
    expected = [
        ((3, 2, 5), ((0, 1, 2),), ((0, (2, 1, 0)),)),
        ((3, 2, 5, 4, 6), ((0, 1, 2), (2, 3, 0), (4, 3, 2)),
         ((1, (4, 3, 6)), (1, (6, 5, 4)), (3, (12, 11, 10)))),
        ((5, 4, 3), ((0, 1, 2),), ((4, (15, 14, 13)),)),
    ]
    for visual, (used, faces, source_faces) in zip(visuals, expected, strict=True):
        geometry = visual.geometry
        assert geometry.vertices == tuple(points[i] for i in used)
        assert geometry.faces == faces
        source_rows = [tuple({'constant': 0, 'uniform': face, 'vertex': indices[i],
                              'varying': indices[i], 'faceVarying': i}[mode] for i in corners)
                       for face, corners in source_faces]
        assert geometry.texcoords == tuple(tuple(uv[count - 1 - i] for i in row) for row in source_rows)
        assert geometry.normals == tuple(tuple(basis[i % 3] for i in row) for row in source_rows)


def test_friction_hold_is_opt_in_and_preserves_existing_hashes():
    from dataclasses import replace
    from unienv_sim.assets import Joint, Link

    joint = Joint('hold', 'continuous', 'base', 'hand')
    base = AssetIR('clock', 'base', (Link('base'), Link('hand')), (joint,))
    assert 'friction_hold' not in base.to_dict()['joints'][0]
    assert base.content_hash() == '95386a6737e116be65ef30a6d4c6cc67fdaf3a201eaef440f58b0c1905c66186'
    assert AssetIR.from_dict(base.to_dict()) == base
    held = replace(base, joints=(replace(joint, friction_hold=True),))
    assert held.to_dict()['joints'][0]['friction_hold'] is True
    assert AssetIR.from_dict(held.to_dict()) == held
    assert held.content_hash() != base.content_hash()
    invalid = replace(held, joints=(replace(held.joints[0], type='fixed'),))
    assert 'JOINT_FRICTION_HOLD_INVALID' in {d.code for d in validate_ir(invalid)}
