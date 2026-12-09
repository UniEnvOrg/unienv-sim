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
    pytest.importorskip("mujoco")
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
    assert (a.name, a.joint, a.kind) == ("close", "driver", "position")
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
    source = tmp_path / "tendon-equality.xml"
    source.write_text('''<mujoco><worldbody>
      <body><joint name="one" type="slide" ref=".1"/><geom size=".05" mass=".1"/></body>
      <body><joint name="two" type="slide" ref=".2"/><geom size=".05" mass=".1"/></body>
      </worldbody><tendon><fixed name="pair"><joint joint="one" coef="1"/>
      <joint joint="two" coef="-1"/></fixed></tendon>
      <equality><tendon name="equal" tendon1="pair" polycoef=".2 0 0 0 0"/></equality></mujoco>''')
    result = get_importer("mjcf").load(source)
    coupling, = result.ir.couplings
    assert (coupling.follower, coupling.leader) == ("one", "two")
    assert (coupling.multiplier, coupling.offset) == pytest.approx((1., .1))
    assert coupling.source.file == str(source) and "/equality" in coupling.source.element_path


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
