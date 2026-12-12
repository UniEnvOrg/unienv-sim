import json
import os
from hashlib import file_digest
from pathlib import Path
import runpy
import tomllib
from zipfile import ZipFile

import pytest

ROOT = Path(__file__).resolve().parents[2]
INTAKE = runpy.run_path(str(ROOT / 'scripts/prepare_lightwheel_kitchen_intake.py'))


def test_rejects_unpinned_archive_without_leaving_an_intake(tmp_path):
    archive = tmp_path / 'changed.zip'
    with ZipFile(archive, 'w') as zip_:
        zip_.writestr('NVIDIA-cache.untrusted', b'not the official archive')
    out = tmp_path / 'intake'
    with pytest.raises(ValueError, match='ZIP checksum mismatch'):
        INTAKE['prepare'](archive, out)
    assert not out.exists()


def test_recipes_scope_license_and_member_hashes():
    for id_, (model, members) in INTAKE['ASSETS'].items():
        root = ROOT / 'library' / id_
        spec = tomllib.loads((root / 'package.toml').read_text())
        assert spec['id'] == id_
        assert spec['licenses'] == {'**': 'CC-BY-NC-4.0'}
        assert 'Lightwheel AI' in (root / 'NOTICE').read_text()
        assert 'Attribution-NonCommercial 4.0 International' in (root / 'LICENSE.txt').read_text()
        assert spec['attribution']['upstream_description_sha256'] == members[model]
        expected = {'source/' + str(Path(name).relative_to(Path(model).parent)) for name in members}
        assert {k for k, v in spec['files'].items() if v.startswith('intake:')} == expected
        assert not any(k.lower().endswith(('.mdl', '.py', '.json')) for k in expected)


@pytest.mark.skipif(not os.getenv('UNIENV_LIGHTWHEEL_NC_ZIP'), reason='requires official Lightwheel ZIP')
def test_replays_pinned_extraction_and_matches_portable_dependency_closures(tmp_path):
    from shutil import copyfile

    from pxr import Sdf, Usd, UsdGeom, UsdPhysics, UsdShade, UsdUtils
    from unienv_sim import Asset

    out = tmp_path / 'intake'
    INTAKE['prepare'](Path(os.environ['UNIENV_LIGHTWHEEL_NC_ZIP']), out)
    for id_, (model, members) in INTAKE['ASSETS'].items():
        lib, local = ROOT / 'library' / id_, out / id_
        spec = tomllib.loads((lib / 'package.toml').read_text())
        lock = json.loads((lib / 'package.lock.json').read_text())
        for leaf in ('asset.usda', 'LICENSE.txt', 'NOTICE'):
            copyfile(lib / leaf, local / leaf)
        path = local / 'asset.usda'
        stage = Usd.Stage.Open(str(path))
        assert not stage.GetCompositionErrors()
        assert UsdGeom.GetStageMetersPerUnit(stage) == 1.
        assert not stage.GetRootLayer().customLayerData
        layers, assets, missing = UsdUtils.ComputeAllDependencies(Sdf.AssetPath(str(path)))
        assert not missing
        dependencies = {Path(layer.realPath) for layer in layers} | {Path(p) for p in assets}
        assert dependencies == {path, *(local / k for k in spec['files'] if k.startswith('source/'))}
        assert set(spec['files']) | {'manifest.json', 'package.json'} == set(lock['files'])
        for file in spec['files']:
            with (local / file).open('rb') as stream:
                assert file_digest(stream, 'sha256').hexdigest() == lock['files'][file]
        for prim in stage.TraverseAll():
            for attr in prim.GetAuthoredAttributes():
                assert not attr.GetName().startswith(('physxCookedData:', 'outputs:mdl:', 'omni:scripting:'))
            if prim.IsA(UsdShade.Shader):
                assert 'mdl' not in UsdShade.NodeDefAPI(prim).GetSourceTypes()
        ir = Asset.load(path).ir
        mass = sum(link.inertial.mass for link in ir.links if link.inertial)
        assert mass == pytest.approx(spec['attribution']['physics']['mass_kg'])
        expected_joints = {'toaster003': 2, 'range_hood015': 4, 'door012': 3, 'kitchen_disk001': 0}
        assert sum(j.type in ('revolute', 'prismatic') for j in ir.movable_joints) == expected_joints[id_.split('/')[-1]]
        assert all(UsdPhysics.MeshCollisionAPI(prim).GetApproximationAttr().Get() != 'sdf'
                   for prim in stage.Traverse() if prim.HasAPI(UsdPhysics.MeshCollisionAPI))
        native_joints = [p.GetName() for p in stage.Traverse() if p.IsA(UsdPhysics.Joint)]
        assert len(set(native_joints)) == len(native_joints)
        if id_.endswith('/range_hood015'):
            assert all(j.limits.upper - j.limits.lower == pytest.approx(.003)
                       for j in ir.movable_joints if j.type == 'prismatic')
            bound = UsdGeom.BBoxCache(Usd.TimeCode.Default(), ['default', 'render'])
            largest_dimension = max(bound.ComputeWorldBound(stage.GetDefaultPrim()).ComputeAlignedRange().GetSize())
            assert largest_dimension == pytest.approx(.926465, abs=1e-5)
        if id_.endswith('/toaster003'):
            assert sum(p.IsA(UsdGeom.Cube) and p.HasAPI(UsdPhysics.CollisionAPI) for p in stage.Traverse()) == 11
