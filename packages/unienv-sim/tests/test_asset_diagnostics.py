"""Minimal source regressions for asset diagnostics; no downloaded fixtures."""

import json
from pathlib import Path
import sys

import pytest

from unienv_sim.assets import AssetError, get_importer
from unienv_sim.assets.corpus import CorpusSource, run_corpus


@pytest.mark.parametrize(("fragment", "code"), [
    ('<link name="a"/><link name="a"/>', 'DUPLICATE_NAME'),
    ('<link name="a"/><link name="b"/>', 'TREE_ROOT_INVALID'),
    ('<link name="a"/><joint name="j" type="fixed"><parent link="a"/><child link="missing"/></joint>', 'UNKNOWN_REFERENCE'),
    ('''<link name="a"/><link name="b"/>
        <joint name="j" type="prismatic"><parent link="a"/><child link="b"/><axis xyz="0 0 0"/></joint>''', 'JOINT_AXIS_INVALID'),
    ('''<link name="a"/><link name="b"/><link name="c"/>
        <joint name="j" type="fixed"><parent link="a"/><child link="c"/></joint>
        <joint name="k" type="fixed"><parent link="b"/><child link="c"/></joint>''', 'TREE_MULTIPLE_PARENTS'),
    ('<link name="a"><inertial><mass value="bad"/></inertial></link>', 'URDF_INVALID_ELEMENT'),
])
def test_urdf_invalid_features(tmp_path, fragment, code):
    path = tmp_path / 'model.urdf'
    path.write_text(f'<robot name="demo">\n{fragment}\n</robot>')
    with pytest.raises(AssetError) as exc:
        get_importer('urdf').load(path)
    diag = next(d for d in exc.value.diagnostics if d.code == code)
    assert diag.file == str(path) and diag.line and diag.hint


def test_urdf_recovers_generator_typography_and_zero_frames(tmp_path):
    path = tmp_path / 'model.urdf'
    path.write_bytes(b''' \n<?xml version="0.0"?>
    <robot name="demo">
      <link name="a"><inertial><mass value="0"/><inertia ixx="0" iyy="0" izz="0" ixy="0" ixz="0" iyz="0"/></inertial></link>
      <link name="b"><visual><geometry><sphere radius="0"/></geometry></visual></link>
      <joint name="j" type="fixed"><parent link="a"/><child link="b"/><axis xyz="0 0 0"/></joint>
    </robot>\x00''')
    result = get_importer('urdf').load(path)
    codes = {d.code for d in result.diagnostics}
    assert codes == {'URDF_XML_RECOVERED', 'URDF_MASSLESS_INERTIAL', 'URDF_GEOMETRY_DEGENERATE',
                     'URDF_UNUSED_AXIS_IGNORED', 'URDF_MISSING_INERTIAL'}
    assert result.ir.links[0].inertial is None and not result.ir.links[1].visuals


def test_urdf_texture_material_uri_and_duplicate_geometry_recoveries(tmp_path):
    folder = tmp_path / 'widget'; folder.mkdir(); path = folder / 'model.urdf'
    (folder / 'mesh.obj').write_text('v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n')
    path.write_text('''<robot name="demo"><link name="a">
     <visual name="same"><geometry><mesh filename="package:///widget/mesh.obj"/></geometry>
       <material name="unknown"/></visual>
     <visual name="same"><geometry><sphere radius="1"/></geometry>
       <material name="paint"><texture filename="missing.png"/></material></visual>
    </link><link name="b"/><link name="c"/>
    <joint type="prismatic" name="j"><parent link="a"/><child link="b"/><limit lower="2" upper="1"/></joint>
    <joint type="prismatic" name="k"><parent link="a"/><child link="c"/></joint></robot>''')
    out = get_importer('urdf').load(path)
    assert {d.code for d in out.diagnostics} == {'URDF_PACKAGE_URI_NORMALIZED','URDF_MATERIAL_NOT_FOUND',
        'URDF_GEOM_RENAMED','TEXTURE_NOT_FOUND','URDF_MISSING_INERTIAL','JOINT_LIMIT_INVERTED','URDF_LIMIT_MISSING'}
    assert out.ir.joints[0].limits.lower == 1 and out.ir.joints[1].limits is None
    assert out.ir.links[0].visuals[0].name != out.ir.links[0].visuals[1].name


@pytest.mark.parametrize(("fmt", "module", "code"), [
    ('mjcf', 'mujoco', 'MJCF_MUJOCO_UNAVAILABLE'),
    ('gltf', 'pygltflib', 'GLTF_DEPENDENCY_UNAVAILABLE'),
    ('usd', 'pxr', 'USD_DEPENDENCY_UNAVAILABLE'),
])
def test_missing_optional_import_dependencies(monkeypatch, fmt, module, code):
    monkeypatch.setitem(sys.modules, module, None)
    with pytest.raises(AssetError) as exc:
        get_importer(fmt).load(Path('not-read.'+fmt))
    assert {d.code for d in exc.value.diagnostics} == {code}


def test_invalid_gltf_reports_empty_scene_and_missing_buffer(tmp_path):
    pytest.importorskip('pygltflib')
    p = tmp_path/'asset.gltf'
    p.write_text(json.dumps({'asset':{'version':'2.0'}, 'scenes':[{'nodes':[]}],
                             'buffers':[{'uri':'missing.bin','byteLength':12}]}))
    with pytest.raises(AssetError) as exc:
        get_importer('gltf').load(p)
    assert {d.code for d in exc.value.diagnostics} == {'GLTF_NO_TRIANGLES','GLTF_BUFFER_NOT_FOUND'}


def test_usd_reports_unresolved_composition(tmp_path, capfd):
    pytest.importorskip('pxr')
    p = tmp_path/'asset.usda'
    p.write_text('#usda 1.0\n(\n subLayers = [@missing.usda@]\n)\ndef Xform "x" {}\n')
    with pytest.raises(AssetError) as exc:
        get_importer('usd').load(p)
    diagnostics = {d.code: d for d in exc.value.diagnostics}
    assert diagnostics['USD_COMPOSITION_ERROR'].file == str(p)
    from pxr import Tf
    if hasattr(Tf, "DiagnosticTrap"):
        warning = diagnostics['USD_NATIVE_WARNING']
        assert warning.native[0].library == "OpenUSD Tf" and "missing.usda" in warning.native[0].text
        assert "missing.usda" not in capfd.readouterr().err


def test_corpus_timeout_reports_import_stage(tmp_path):
    p = tmp_path/'asset.urdf'
    p.write_text('<robot><link name="a"/></robot>')
    report = run_corpus((CorpusSource('tiny',str(p)),), workers=1, timeout=.001)
    outcome, = report.outcomes
    assert outcome.failed == 'import' and outcome.diagnostics[0].code == 'CORPUS_TIMEOUT'


def test_importer_registry_missing_and_bad_entry_point(monkeypatch):
    from unienv_sim.assets import convert

    with pytest.raises(AssetError) as exc:
        get_importer('not-a-format')
    assert exc.value.diagnostics[0].code == 'IMPORTER_NOT_FOUND'

    class BadEntry:
        name = 'bad'
        value = 'does_not_exist:Importer'

        def load(self):
            raise ImportError('bad package')

    monkeypatch.setattr(convert, 'entry_points', lambda **kw: [BadEntry()])
    with pytest.raises(AssetError) as exc:
        get_importer('urdf')
    assert exc.value.diagnostics[0].code == 'IMPORTER_ENTRY_POINT_ERROR'


def test_urdf_wrong_root_and_mesh_format(tmp_path):
    path = tmp_path/'asset.urdf'
    path.write_text('<not-a-robot/>')
    with pytest.raises(AssetError) as exc:
        get_importer('urdf').load(path)
    assert exc.value.diagnostics[0].code == 'URDF_ROOT_INVALID'
    (tmp_path/'present.xyz').write_text('0 0 0')
    path.write_text('<robot><link name="a"><visual><geometry><mesh filename="present.xyz"/></geometry></visual></link></robot>')
    with pytest.raises(AssetError) as exc:
        get_importer('urdf').load(path)
    assert any(d.code == 'URDF_MESH_FORMAT_UNSUPPORTED' and d.line == 1 for d in exc.value.diagnostics)


@pytest.mark.parametrize(('fmt','content','code','dep'), [
    ('gltf', '{truncated', 'GLTF_READ_ERROR', 'pygltflib'),
    ('usda', '#usda 1.0\ndef Xform "bad" {', 'USD_READ_ERROR', 'pxr'),
    ('usda', '''#usda 1.0
    def Mesh "bad" {
      point3f[] points = [(0,0,0),(1,0,0),(0,1,0)]
      int[] faceVertexCounts = [3]
      int[] faceVertexIndices = [0,1,4]
    }''', 'USD_MESH_TOPOLOGY_INVALID', 'pxr'),
])
def test_structurally_invalid_visual_formats(tmp_path, fmt, content, code, dep):
    pytest.importorskip(dep)
    p = tmp_path/f'asset.{fmt}'
    p.write_text(content)
    with pytest.raises(AssetError) as exc:
        get_importer(fmt).load(p)
    assert any(d.code == code and d.hint for d in exc.value.diagnostics)


def test_collada_export_reports_native_broken_image_reference(tmp_path):
    pytest.importorskip("trimesh")
    pytest.importorskip("collada")
    from unienv_sim.assets import AssetIR, Link, Mesh, Provenance, VisualGeom, get_exporter

    path = tmp_path / "broken.dae"
    path.write_text('''<COLLADA xmlns="http://www.collada.org/2005/11/COLLADASchema" version="1.4.1">
      <asset/><library_effects><effect id="paint"><profile_COMMON>
        <newparam sid="surface"><surface type="2D"><init_from>missing</init_from></surface></newparam>
        <technique sid="common"><lambert/></technique>
      </profile_COMMON></effect></library_effects>
      <library_visual_scenes><visual_scene id="Scene"/></library_visual_scenes>
      <scene><instance_visual_scene url="#Scene"/></scene></COLLADA>''')
    geom = VisualGeom("mesh", Mesh(path.name))
    ir = AssetIR("broken", "root", (Link("root", visuals=(geom,)),),
                 provenance=Provenance(str(tmp_path / "asset.urdf"), "urdf", "hash", "test", "1"))
    with pytest.raises(AssetError) as exc:
        get_exporter("gltf").export(ir, tmp_path / "out")
    d, = exc.value.diagnostics
    assert d.code == "MESH_CONVERSION" and d.file == str(path)
    assert d.native[0].library == "trimesh" and "Missing image 'missing'" in d.native[0].text


def test_override_and_repair_warnings_are_actionable():
    from unienv_sim.assets import (ActuatorOverride, AssetIR, AssetOverrides, Inertial, Joint,
                                   Link, LinkOverride, apply_overrides, repair_inertia)

    ir = AssetIR('demo','a',(Link('a'),Link('b', Inertial(1))), (Joint('j','fixed','a','b'),), deformable_rest='rest.obj')
    patches = AssetOverrides(links={'a': LinkOverride(mass=1), 're:[': LinkOverride(mass=1)},
                             actuators={'j': ActuatorOverride(kind='nonsense', kp=1)}, scale=2)
    out, diagnostics = apply_overrides(ir, patches)
    assert {d.code for d in diagnostics} == {'OVERRIDE_INVALID_PATTERN', 'OVERRIDE_INERTIAL_INCOMPLETE',
           'OVERRIDE_ACTUATOR_KIND_INVALID', 'OVERRIDE_ACTUATOR_KIND_REQUIRED', 'OVERRIDE_DEFORMABLE_UNSCALED'}
    assert all(d.hint for d in diagnostics)
    assert not out.actuators
    assert apply_overrides(ir, AssetOverrides(scale=-1))[1][0].code == 'OVERRIDE_INVALID_SCALE'
    assert repair_inertia(ir)[1][0].code == 'INERTIA_REPAIR_SKIPPED'


@pytest.mark.parametrize(('target','fmt'), [('urdf+glb','urdf'), ('usd','usda')])
def test_import_derives_mass_for_a_collidable_root_without_inertial(tmp_path, target, fmt):
    if fmt == 'usda':
        pytest.importorskip('pxr')
    from unienv_sim.assets import AssetIR, Box, CollisionGeom, Link, get_exporter

    ir = AssetIR('demo','body',(Link('body', collisions=(CollisionGeom('collider', Box((1.,1.,1.))),)),))
    result = get_exporter(target).export(ir,tmp_path)
    imported = get_importer(fmt).load(result.path)
    reimport = imported.ir
    body = next(l for l in reimport.links if l.name == 'body')
    assert body.inertial.mass == 1000. and body.inertial.source == 'computed'
    assert body.inertial.inertia == pytest.approx((1000/6, 1000/6, 1000/6, 0., 0., 0.))
    assert any(entry.feature == 'derived_inertia' and entry.action == 'approximated' for entry in imported.loss.entries)
    assert [(g.name, g.geometry, g.origin) for g in body.collisions] == [("collider", Box((1.,1.,1.)), ir.links[0].collisions[0].origin)]
    assert not reimport.collision_filter.group_exclusions


def test_only_explicitly_zero_fixed_urdf_children_keep_massless_marker(tmp_path):
    pytest.importorskip('mujoco')
    pytest.importorskip('pxr')
    from unienv_sim import Asset
    from unienv_sim.assets.ir import MINIMAL_LINK_INERTIAL
    from unienv_sim.assets._consistency import compare_structure

    path = tmp_path / 'hand.urdf'
    zero = '<inertial><mass value="0"/><inertia ixx="0" iyy="0" izz="0" ixy="0" ixz="0" iyz="0"/></inertial>'
    box = '<collision><geometry><box size=".1 .1 .1"/></geometry></collision>'
    path.write_text(f'''<robot name="hand"><link name="base"/><link name="fixed">{zero}{box}</link>
        <link name="moving">{zero}{box}</link><link name="implicit">{box}</link>
        <joint type="fixed" name="weld"><parent link="base"/><child link="fixed"/></joint>
        <joint type="fixed" name="implicit_weld"><parent link="base"/><child link="implicit"/></joint>
        <joint type="continuous" name="hinge"><parent link="base"/><child link="moving"/></joint></robot>''')
    asset = Asset.load(path)
    links = {l.name:l for l in asset.ir.links}
    assert links['fixed'].fixed_massless and links['fixed'].inertial is None
    assert not links['moving'].fixed_massless and links['moving'].inertial.mass == pytest.approx(1.)
    assert not links['implicit'].fixed_massless and links['implicit'].inertial.mass == pytest.approx(1.)
    assert asset.ir.from_dict(asset.ir.to_dict()) == asset.ir
    for target, ext in [('urdf+glb', 'urdf'), ('usd', 'usda'), ('mjcf', 'xml')]:
        result = asset.export(target, tmp_path / ext)
        imported = get_importer(ext).load(result.path).ir
        actual = next(l for l in imported.links if l.name == 'fixed')
        assert actual.inertial.mass == pytest.approx(MINIMAL_LINK_INERTIAL.mass)
        assert actual.inertial.inertia == pytest.approx(MINIMAL_LINK_INERTIAL.inertia)
        assert any(entry.item == 'fixed' and entry.feature == 'inertia' and entry.action == 'approximated' for entry in result.loss.entries)
    from dataclasses import replace
    ir = asset.ir
    malformed = replace(ir, links=tuple(replace(l, inertial=replace(MINIMAL_LINK_INERTIAL, mass=10.), fixed_massless=False)
                                       if l.name=='fixed' else l for l in ir.links))
    assert any(diff.item=='fixed' and diff.field=='inertial.mass' for diff in compare_structure(ir, malformed))


def test_usd_density_is_used_in_portable_ir_not_reauthored_to_native(tmp_path):
    pytest.importorskip('pxr')
    from unienv_sim import Asset

    path = tmp_path/'density.usda'
    path.write_text('''#usda 1.0
    (defaultPrim = "Body"; upAxis = "Z"; metersPerUnit = 1)
    def Xform "Body" (prepend apiSchemas = ["PhysicsRigidBodyAPI", "PhysicsMassAPI"]) {
      float physics:density = 2700
      def Cube "Collider" (prepend apiSchemas = ["PhysicsCollisionAPI"]) {
        double size = 0.2
      }
    }
    ''')
    original = path.read_bytes()
    asset = Asset.load({'*': path, 'isaaclab': path})
    body = next(l for l in asset.ir.links if l.collisions)
    assert body.inertial.mass == pytest.approx(2700 * .2**3)
    assert body.inertial.inertia == pytest.approx((body.inertial.mass * .2**2 / 6,) * 3 + (0.,) * 3)
    assert any(d.code == 'USD_INERTIA_COMPUTED' for d in asset.diagnostics)
    handle = asset.handle('isaaclab', 'physics')
    assert handle.file('usd') == path and handle.native and path.read_bytes() == original


def test_dynamic_nonvolumetric_collider_refuses_before_solver_build():
    pytest.importorskip("unienv_sim_mujoco")
    from types import SimpleNamespace as NS
    from unienv_sim import Asset, ObjectSpec, SceneSpec
    from unienv_sim.assets import AssetIR, CollisionGeom, Link, Plane
    from unienv_sim.world._asset_plan import _check_physics_assets
    from unienv_sim.plugins import get_backend

    asset = Asset(AssetIR('floor', 'floor', (Link('floor', collisions=(CollisionGeom('floor', Plane()),)),)))
    backend = get_backend('mujoco')
    handles = {'mujoco': ({'surface': NS(ir=asset.ir, input_path=None)}, {})}
    with pytest.raises(ValueError, match='moving colliders lack usable mass properties.*repair'):
        _check_physics_assets(backend, handles, SceneSpec(.01, objects=[ObjectSpec('surface',asset)]))
    _check_physics_assets(backend, handles, SceneSpec(.01, objects=[ObjectSpec('surface',asset,fixed=True)]))


@pytest.mark.parametrize('transport', ['inline', 'usd', 'urdf', 'obj'])
@pytest.mark.parametrize('reversed_shell', [False, True])
def test_signed_collision_volume_keeps_cavity(tmp_path, monkeypatch, transport, reversed_shell):
    t = pytest.importorskip('trimesh')
    from unienv_sim.assets import AssetIR, CollisionGeom, Link, TriangleMesh
    from unienv_sim.assets.importers.primitives import Findings
    from unienv_sim.assets.repair import derive_missing_inertia

    cavity = t.creation.box(extents=(1., 1., 1.))
    cavity.invert()
    shell = t.util.concatenate((t.creation.box(extents=(2., 2., 2.)), cavity))
    if reversed_shell:
        shell.invert()
    assert shell.is_watertight and shell.is_winding_consistent
    assert shell.volume == pytest.approx(-7. if reversed_shell else 7.)
    if transport in ('inline', 'usd'):
        geometry = TriangleMesh(tuple(map(tuple, shell.vertices)), tuple(map(tuple, shell.faces)))
        ir = AssetIR('fixture', 'body', (Link('body', collisions=(CollisionGeom('shell', geometry),)),))
        if transport == 'inline':
            findings = Findings(tmp_path / 'fixture')
            result = findings.result(derive_missing_inertia(ir, findings))
        else:
            pytest.importorskip('pxr')
            from unienv_sim.assets import get_exporter

            path = get_exporter('usd').export(ir, tmp_path).path
            result = get_importer('usd').load(path)
    else:
        path = tmp_path / 'shell.obj'
        shell.export(path)
        if transport == 'urdf':
            path = tmp_path / 'fixture.urdf'
            path.write_text('<robot name="demo"><link name="body"><collision><geometry>'
                            '<mesh filename="shell.obj"/></geometry></collision></link></robot>')
        monkeypatch.setenv('UNIENV_SIM_CACHE', str(tmp_path / 'cache'))
        result = get_importer(path.suffix[1:]).load(path)
    body, = (link for link in result.ir.links if link.collisions)
    inertia = body.inertial
    assert inertia.mass == pytest.approx(7000.)
    assert inertia.com == pytest.approx((0., 0., 0.))
    assert inertia.inertia == pytest.approx((31000 / 6.,) * 3 + (0.,) * 3)
    assert any(e.feature in ('derived_inertia', 'inertia_inferred') and e.action == 'approximated'
               for e in result.loss.entries)
    repairs = [e.detail for e in result.loss.entries if 'winding repair' in e.detail]
    if reversed_shell:
        detail, = repairs
        assert 'inverted the whole mesh' in detail and '-7 to 7 m³' in detail
    else:
        assert not repairs


def test_reversed_urdf_mesh_builds_as_dynamic_mujoco_asset(tmp_path, monkeypatch):
    pytest.importorskip('mujoco')
    t = pytest.importorskip('trimesh')
    from unienv_sim import Asset, ObjectSpec, SceneSpec, make_world
    from unienv_sim.conformance.scenes import initialize

    monkeypatch.setenv('UNIENV_SIM_CACHE', str(tmp_path / 'cache'))
    mesh = t.creation.box(extents=(.2, .3, .4))
    mesh.invert()
    mesh.export(tmp_path / 'box.obj')
    path = tmp_path / 'body.urdf'
    path.write_text('<robot name="demo"><link name="body"><collision><geometry>'
                    '<mesh filename="box.obj"/></geometry></collision></link></robot>')
    asset = Asset.load(path)
    assert asset.ir.links[0].inertial.mass == pytest.approx(24.)
    world = make_world(SceneSpec(.01, objects=[ObjectSpec('box', asset)]), physics='mujoco')
    try:
        initialize(world)
    finally:
        world.close()


def test_closed_zero_signed_volume_is_not_solid():
    t = pytest.importorskip('trimesh')
    import numpy as np
    from unienv_sim.assets.importers.primitives import solid_mesh

    positive = t.creation.box()
    negative = positive.copy()
    negative.apply_translation((3., 0., 0.))
    negative.invert()
    mesh = t.util.concatenate((positive, negative))
    assert mesh.is_watertight and mesh.is_winding_consistent
    with np.errstate(invalid='ignore', divide='ignore'):
        assert mesh.volume == 0.
    assert solid_mesh(mesh) == (None, False, None)


def test_collision_inertia_skips_zero_volume_instead_of_losing_solid(tmp_path):
    pytest.importorskip('trimesh')
    from unienv_sim.assets import AssetIR, Box, CollisionGeom, Link, TriangleMesh
    from unienv_sim.assets.importers.primitives import Findings
    from unienv_sim.assets.repair import derive_missing_inertia

    triangle = CollisionGeom('open_triangle', TriangleMesh(((0., 0., 0.), (1., 0., 0.), (0., 1., 0.)), ((0, 1, 2),)))
    cube = CollisionGeom('cube', Box((1., 1., 1.)))
    ir = AssetIR('fixture', 'body', (Link('body', collisions=(triangle, cube)),))
    findings = Findings(tmp_path / 'fixture')
    result = derive_missing_inertia(ir, findings)
    assert result.links[0].inertial.mass == pytest.approx(1000.)
    assert any(e.feature == 'derived_inertia' and e.action == 'approximated'
               and "skipped collision 'open_triangle': no usable positive volume" in e.detail for e in findings.losses)


def test_collision_inertia_reports_winding_repair_that_changes_volume(tmp_path):
    t = pytest.importorskip('trimesh')
    from unienv_sim.assets import AssetIR, CollisionGeom, Link, TriangleMesh
    from unienv_sim.assets.importers.primitives import Findings
    from unienv_sim.assets.repair import derive_missing_inertia

    cube = t.creation.box()
    face = int(cube.face_normals[:, 0].argmax())
    cube.faces[face] = cube.faces[face][::-1]
    assert cube.is_watertight and not cube.is_winding_consistent and cube.volume != pytest.approx(1.)
    mesh = TriangleMesh(tuple(map(tuple, cube.vertices)), tuple(map(tuple, cube.faces)))
    ir = AssetIR('fixture', 'body', (Link('body', collisions=(CollisionGeom('cube', mesh),)),))
    findings = Findings(tmp_path / 'fixture')
    result = derive_missing_inertia(ir, findings)
    assert result.links[0].inertial.mass == pytest.approx(1000.)
    assert any('winding repair changed signed collision volume' in e.detail for e in findings.losses)


@pytest.mark.parametrize(('compiler', 'defaults', 'klass', 'inertial', 'mass_property', 'expected'), [
    ('', '', '', '<inertial pos="0 0 0" mass="0" diaginertia="0 0 0"/>', '', None),
    ('', '', '', '', 'density="0"', None),
    ('', '', '', '', 'mass="0"', None),
    ('', '<default><default class="shim"><geom density="0"/></default></default>',
     'childclass="shim"', '', '', None),
    ('<compiler inertiafromgeom="false"/>', '', '', '', 'density="1000"', None),
    ('<compiler inertiafromgeom="false"/>', '', '', '', '', 24.),
    ('', '', '', '', 'density="2000"', 48.),
])
def test_fixed_mjcf_inertia_only_filled_when_unauthored(tmp_path, compiler, defaults, klass, inertial,
                                                     mass_property, expected):
    mj = pytest.importorskip('mujoco')
    path = tmp_path / 'fixed.xml'
    path.write_text(f'<mujoco>{compiler}{defaults}<worldbody>\n<body name="fixed" {klass}>\n{inertial}\n'
                    f'<geom type="box" size=".1 .15 .2" {mass_property}/>\n</body></worldbody></mujoco>')
    result = get_importer('mjcf').load(path)
    body = next(link for link in result.ir.links if link.name == 'fixed')
    if expected is None:
        assert body.inertial is None
        assert not result.loss.entries
        assert mj.MjModel.from_xml_path(str(path)).body_mass[1] == 0.
    else:
        assert body.inertial.mass == pytest.approx(expected)
        assert ('derived_inertia' in result.loss.features()) == (expected == 24.)
