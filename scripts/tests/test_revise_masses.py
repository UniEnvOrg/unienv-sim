"""Exercise the reviewed table against real locked recipes and the canonical importers."""

import csv
import shutil
from types import SimpleNamespace
import xml.etree.ElementTree as ET

import numpy as np
import pytest

pytest.importorskip('pxr.Usd')
pytest.importorskip('manifold3d')
pytest.importorskip('mujoco')
from pxr import Gf, Usd, UsdGeom, UsdPhysics
from scripts import revise_masses as cli
from unienv_sim.assets import Asset
from unienv_sim.assets.ir import Inertial, Link
from unienv_sim.assets._kinematics import tensor
from unienv_sim_assets.publish import stage
from unienv_sim_assets.publish.catalog import Catalog
from unienv_sim_assets.spec import read_lock, read_spec

ID = 'objects/test/sample'
BASIS = 'Empty: 200 g shell + 50 g lid gives 0.25 kg; estimate, not a weighing.'
OLD = 'Dynamic: 0.375000 kg from scan dimensions, not measurements.'


def _usd(path):
    stage = Usd.Stage.CreateNew(str(path))
    UsdGeom.SetStageMetersPerUnit(stage, 1)
    UsdGeom.SetStageUpAxis(stage, 'Z')
    UsdPhysics.SetStageKilogramsPerUnit(stage, 1)
    root = UsdGeom.Xform.Define(stage, '/model')
    stage.SetDefaultPrim(root.GetPrim())
    root.AddTranslateOp().Set((0.1, 0.2, 0.3))
    root.AddRotateZOp().Set(30)
    UsdPhysics.RigidBodyAPI.Apply(root.GetPrim())
    api = UsdPhysics.MassAPI.Apply(root.GetPrim())
    api.CreateMassAttr(0.375)
    api.CreateCenterOfMassAttr((0.01, 0, 0))
    api.CreateDiagonalInertiaAttr((0.003125, 0.0040625, 0.0015625))
    api.CreatePrincipalAxesAttr(Gf.Quatf(1, 0, 0, 0))
    # Two overlapping boxes with an asymmetric overlap: the union is one 20 x 10 x 30 cm box.
    for name, x, width in [('a', -0.02, 0.16), ('b', 0.05, 0.1)]:
        shape = UsdGeom.Cube.Define(stage, '/model/' + name)
        shape.CreateSizeAttr(1)
        shape.AddTranslateOp().Set((x, 0, 0))
        shape.AddScaleOp().Set((width, 0.1, 0.3))
        UsdPhysics.CollisionAPI.Apply(shape.GetPrim())
    stage.GetRootLayer().Save()


def _publish(tmp_path, version='0.1.0'):
    envelope, = stage.stage([ID], library=tmp_path / 'library', intake=None, out=tmp_path / 'stage',
                            catalog=Catalog('public', f'dir://{tmp_path}/catalog'))
    shutil.copytree(envelope / 'tree', tmp_path / 'packages' / ID / version)


def _fixture(tmp_path, fmt='mjcf', mode='scale', stale=False):
    directory = tmp_path / 'library' / ID
    directory.mkdir(parents=True)
    files = ''
    if fmt == 'usd':
        source = 'asset.usda'
        _usd(directory / source)
        fields = '[attribution.physics]\nmass_kg = 0.375\nmass_basis = "Old"'
    else:
        source = 'model.xml'
        inferred = fmt == 'inferred'
        inertial = '' if inferred else ('<inertial pos=".01 0 0" mass="0.375" '
                                        'diaginertia=".003125 .0040625 .0015625"/>')
        (directory / source).write_text(f'''<mujoco><compiler inertiafromgeom="{str(inferred).lower()}"/>
<worldbody><body name="model"><freejoint/>{inertial}
<geom type="box" group="3" size=".1 .05 .15" mass="0.375"/>
</body></worldbody></mujoco>''')
        fields = '[metadata]\nmass = 0.375\n[attribution.mass]\nmethod = "Old"'
        if fmt == 'abo':
            files += '"DERIVATION.md" = "repo:DERIVATION.md"\n'
            (directory / 'DERIVATION.md').write_text(f'Header\n\n{OLD}\n\nTail\n')
            fields = f'simulation_model = "{OLD} Tail"\n[metadata]\nmass = 0.375'
    if stale:
        files += '"custom.txt" = "repo:custom.txt"\n'
        (directory / 'custom.txt').write_text('A 0.375 kg object.')
    (directory / 'package.toml').write_text(f'''id = "{ID}"
version = "0.1.0"
kind = "object"
[sources]
"*" = "{source}"
[files]
"{source}" = "repo:{source}"
{files}[licenses]
"**" = "MIT"
[attribution]
{fields}
''')
    _publish(tmp_path)
    digest = read_lock(directory / 'package.lock.json').digest
    table = tmp_path / 'table.csv'
    row = dict(zip(cli.FIELDS, (ID, digest, '/model' if fmt == 'usd' else 'model', '0.25', mode, BASIS)))
    with table.open('w', newline='') as f:
        writer = csv.DictWriter(f, cli.FIELDS)
        writer.writeheader()
        writer.writerow(row)
    assert cli.read_table(table) == [row]
    args = ['--table', str(table), '--packages', str(tmp_path / 'packages'), '--library', str(tmp_path / 'library')]
    return directory, args


def _run(tmp_path, args, ok=True):
    code = cli.main(args)
    with (tmp_path / 'table.report.csv').open() as f:
        result, = csv.DictReader(f)
    assert code == int(not ok), result['detail']
    return result


@pytest.mark.parametrize('fmt,mode', [('usd', 'scale'), ('usd', 'solid'), ('mjcf', 'scale'),
                                     ('abo', 'solid'), ('inferred', 'solid')])
def test_mass_and_tensor(tmp_path, fmt, mode):
    directory, args = _fixture(tmp_path, fmt, mode)
    before = {p: p.read_bytes() for p in directory.iterdir()}
    preview = _run(tmp_path, args)
    assert preview['status'] == 'change' and preview['bump'] == 'revision'
    assert all(path.read_bytes() == data for path, data in before.items())
    assert _run(tmp_path, args + ['--write']) == preview
    assert read_lock(directory / 'package.lock.json').digest == preview['digest']
    spec = read_spec(directory / 'package.toml')
    assert str(spec.version) == '0.1.0'
    path = directory / spec.sources['*']
    link, = Asset.load(path).intrinsic_ir.links
    com = [0.01 if mode == 'scale' else 0, 0, 0]
    inertia = np.diag([.1, .13, .05]) * (.25 / 12)
    if fmt == 'usd':
        assert spec.attribution['physics']['mass_kg'] == .25
        c, s = np.cos(np.pi / 6), np.sin(np.pi / 6)
        rot = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
        inertia = rot @ inertia @ rot.T
        com = rot @ com + [.1, .2, .3]
        if mode == 'solid':
            assert float(preview['overlap']) == pytest.approx(6 / 26)
    else:
        assert spec.metadata['mass'] == .25
        assert len(ET.parse(path).findall('.//inertial')) == 1
        assert ET.parse(path).find('.//geom').get('mass') is None
        if fmt == 'abo':
            paragraph = spec.attribution['simulation_model'].removesuffix(' Tail')
            assert (directory / 'DERIVATION.md').read_text() == f'Header\n\n{paragraph}\n\nTail\n'
    assert BASIS in (directory / 'package.toml').read_text()
    assert '0.375' not in (directory / 'package.toml').read_text()
    assert link.inertial.mass == pytest.approx(.25)
    np.testing.assert_allclose(link.inertial.com, com, atol=1e-7)
    np.testing.assert_allclose(tensor(link.inertial.inertia), inertia, atol=1e-9)


@pytest.mark.parametrize('error', ['Wrong lock digest', 'Stale mass', 'finite mass'])
def test_no_write_on_refusal(tmp_path, error):
    directory, args = _fixture(tmp_path, stale=error == 'Stale mass')
    path = tmp_path / 'table.csv'
    if error == 'Wrong lock digest':
        digest = cli.read_table(path)[0]['digest']
        path.write_text(path.read_text().replace(digest, 'sha256:' + '0' * 64))
    elif error == 'finite mass':
        path.write_text(path.read_text().replace('0.25,scale', '0.001,scale'))
    assert error in _run(tmp_path, args + ['--write'], False)['detail']
    assert 'mass="0.375"' in (directory / 'model.xml').read_text()


def test_refit_uses_new_collision_only(tmp_path):
    directory, args = _fixture(tmp_path, mode='solid')
    path = directory / 'model.xml'
    path.write_text(path.read_text().replace('size=', 'pos=".02 0 0" size='))
    spec = directory / 'package.toml'
    spec.write_text(spec.read_text().replace('0.1.0', '0.1.1'))
    _publish(tmp_path, '0.1.1')
    assert 'digest' in _run(tmp_path, args, False)['detail']
    args += ['--refit', ID]
    assert '0.02' in _run(tmp_path, args)['after_com']
    path.write_text(path.read_text().replace('<freejoint/>', '<freejoint name="changed"/>'))
    assert 'outside collider' in _run(tmp_path, args, False)['detail']


@pytest.mark.parametrize('moments', [(0, 1, 1), (1, 1, 3)])
def test_invalid_principal_moments(moments):
    link = Link('model', Inertial(1, inertia=(*moments, 0, 0, 0)))
    with pytest.raises(ValueError, match='Nonphysical'):
        cli._body(SimpleNamespace(intrinsic_ir=SimpleNamespace(links=(link,))), 'model')
