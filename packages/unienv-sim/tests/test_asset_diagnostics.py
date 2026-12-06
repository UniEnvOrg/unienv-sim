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


def test_usd_reports_unresolved_composition(tmp_path):
    pytest.importorskip('pxr')
    p = tmp_path/'asset.usda'
    p.write_text('#usda 1.0\n(\n subLayers = [@missing.usda@]\n)\ndef Xform "x" {}\n')
    with pytest.raises(AssetError) as exc:
        get_importer('usd').load(p)
    assert {d.code for d in exc.value.diagnostics} == {'USD_COMPOSITION_ERROR'}


def test_corpus_timeout_reports_import_stage(tmp_path):
    p = tmp_path/'asset.urdf'
    p.write_text('<robot><link name="a"/></robot>')
    report = run_corpus((CorpusSource('tiny',str(p)),), workers=1, timeout=.001)
    outcome, = report.outcomes
    assert outcome.failed == 'import' and outcome.diagnostics[0].code == 'CORPUS_TIMEOUT'
