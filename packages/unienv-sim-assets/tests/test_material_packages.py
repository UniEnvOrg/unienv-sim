import json
import pytest

from unienv_sim.assets import Asset
from unienv_sim.physics.materials import MATERIALS, apply_physics
from unienv_sim_assets.spec import read_spec, package_json
from unienv_sim_assets.publish.stage import manifest_document


def test_material_table():
    assert len(MATERIALS) == 16
    for p in MATERIALS.values():
        assert p.source and p.density > 0
        assert p.static_friction >= p.dynamic_friction > 0 and 0 <= p.restitution <= 1


def test_material_package(tmp_path):
    file = tmp_path / 'package.toml'
    maps = ['base_color', 'normal', 'orm']
    data = '''id="material/test"
kind="material"
[sources]
"*"="base_color.jpg"
[metadata]
physical_class="hardwood"
tile_size_m=1.25
[metadata.maps]
''' + ''.join(f'{k}="{k}.jpg"\n' for k in maps) + ''.join(f'''
[[external]]
name="{k}"
path="{k}.jpg"
url="https://example.org/{k}.jpg"
sha256="{'a'*64}"
''' for k in maps)
    file.write_text(data)
    assert json.loads(package_json(read_spec(file)))['metadata']['maps']['orm'] == 'orm.jpg'
    for bad in [data.replace('1.25', '0'), data.replace('hardwood', 'unknown'), data.replace('orm=', 'ao=')]:
        file.write_text(bad)
        with pytest.raises(ValueError):
            read_spec(file)


def test_physics_roundtrip(tmp_path):
    file = tmp_path / 'package.toml'
    file.write_text('''id="objects/toy"
kind="object"
[sources]
"*"="toy.urdf"
[physics]
material_class="rubber"
[physics.links.base]
material_class="glass"
[physics.links.base.colliders.extra]
material_class="steel"
''')
    spec = read_spec(file)
    (tmp_path/'toy.urdf').write_text('''<robot name="toy"><link name="base">
      <collision name="main"><geometry><box size="1 1 1"/></geometry></collision>
      <collision name="extra"><origin xyz="1 0 0"/><geometry><box size="1 1 1"/></geometry></collision>
    </link></robot>''')
    (tmp_path/'manifest.json').write_text(json.dumps(manifest_document(spec, {}, {})))
    asset = Asset.load(tmp_path)
    assert asset.ir.links[0].inertial.mass == pytest.approx(10350)
    assert asset.physics_provenance['base/extra/friction'] == 'derived:material_class:steel'
    assert asset.ir.links[0].collisions[0].contact.restitution == MATERIALS['glass'].restitution
    assert apply_physics(asset.ir, {'material_class': 'rubber'}) == (asset.ir, {})


def test_authored_mjcf(tmp_path):
    pytest.importorskip('mujoco')
    (tmp_path/'manifest.json').write_text(json.dumps({'version': 1, 'sources': {'*':'a.xml'},
        'physics': {'material_class':'steel'}}))
    (tmp_path/'a.xml').write_text('''<mujoco><worldbody><body name="item"><freejoint/>
      <geom name="main" type="box" size=".5 .5 .5" mass="3" friction="1 .1 .1"/>
      <geom name="extra" type="box" size=".1 .1 .1" mass="2"/></body></worldbody></mujoco>''')
    a = Asset.load(tmp_path)
    assert a.ir.links[0].inertial.mass == 5
    c, d = a.ir.links[0].collisions
    assert c.contact.friction == 1 and d.contact.friction == MATERIALS['steel'].dynamic_friction
    assert 'item/main/friction' not in a.physics_provenance


@pytest.mark.parametrize('authored,expected', [('', 7850), ('float physics:mass = 4', 4),
                                               ('float physics:density = 300', 300)])
def test_usd_computed_tensor_is_not_always_missing_mass(tmp_path, authored, expected):
    pytest.importorskip('pxr.UsdPhysics')
    (tmp_path/'manifest.json').write_text(json.dumps({'version': 1, 'sources': {'*': 'a.usda'},
        'physics': {'material_class': 'steel'}}))
    (tmp_path/'a.usda').write_text('''#usda 1.0
(
    metersPerUnit = 1
    upAxis = "Z"
    defaultPrim = "Box"
)
def Cube "Box" (
    prepend apiSchemas = ["PhysicsRigidBodyAPI", "PhysicsCollisionAPI", "PhysicsMassAPI"]
)
{
    double size = 1
    ''' + authored + '''
}
''')
    asset = Asset.load(tmp_path)
    assert asset.ir.links[0].inertial.mass == expected
    assert ('Box/mass' in asset.physics_provenance) == (not authored)


def test_authored_material_maps(tmp_path):
    path = tmp_path / 'package.toml'
    recipe = '''id="material/test"
kind="material"
[sources]
"*"="color.png"
[metadata]
physical_class="laminate"
tile_size_m=0.4
[metadata.maps]
base_color="color.png"
normal="normal.png"
orm="orm.png"
[licenses]
"**"="CC0-1.0"
[attribution]
author="UniEnv"
generator="scripts/generate_table_finishes.py"
parameters={seed=3}
[files]
"color.png"="repo:color.png"
"normal.png"="repo:normal.png"
"orm.png"="repo:orm.png"
'''
    path.write_text(recipe)
    assert read_spec(path).files['normal.png'] == 'repo:normal.png'
    for key in ('"**"', 'author', 'generator', 'parameters'):
        path.write_text('\n'.join(line for line in recipe.splitlines() if not line.startswith(key)))
        with pytest.raises(ValueError):
            read_spec(path)
    path.write_text(recipe.replace('repo:orm.png', 'intake:orm.png'))
    with pytest.raises(ValueError, match='SHA-pinned'):
        read_spec(path)
    path.write_text(recipe.replace('"orm.png"="repo:orm.png"', '''[[external]]
name="orm"
url="github:Example/Materials"
path="."
include=["orm.png"]
rev="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"'''))
    with pytest.raises(ValueError, match='SHA-pinned'):
        read_spec(path)


_COMPLIANCE = dict(stiffness=250., damping=2., priority=2, impedance=.4)


@pytest.mark.parametrize('bad', [dict(priority=True), dict(priority=0), dict(stiffness=-1),
                                 dict(impedance=1), dict(damping=float('nan')), dict(solimp=.5)])
def test_validate_contact_compliance(bad):
    from unienv_sim.physics.materials import validate_physics

    with pytest.raises(ValueError, match='compliance'):
        validate_physics({'compliance': _COMPLIANCE | bad})


def test_compliance_conflicts():
    from unienv_sim.physics.materials import validate_physics

    with pytest.raises(ValueError, match='material_class'):
        validate_physics({'compliance': _COMPLIANCE, 'material_class': 'rubber'})


def test_compliance_package(tmp_path):
    pytest.importorskip('pxr.UsdPhysics')
    pytest.importorskip('mujoco')
    from dataclasses import replace
    from unienv_sim.physics.materials import ContactCompliance
    from unienv_sim_assets.publish.parity import (
        _compliance_evidence, _require_auditable_usd_contact, _verify_compliance,
    )

    file = tmp_path / 'package.toml'
    file.write_text('''id="objects/foam"
kind="object"
[sources]
"*"="a.xml"
[physics.compliance]
stiffness=250
damping=2
priority=2
impedance=0.4
[attribution.physics.compliance]
points=4
stiffness_N_per_mm=1.0
''')
    spec = read_spec(file)
    assert json.loads(package_json(spec))['physics']['compliance'] == _COMPLIANCE
    source = tmp_path / 'a.xml'
    source.write_text('''<mujoco><worldbody><body name="item"><freejoint/>
      <inertial pos="0 0 0" mass=".02" diaginertia=".00001 .00001 .00001"/>
      <geom name="main" type="box" size=".05 .03 .01" friction=".7 .003 .0001"/>
      <geom name="extra" type="box" size=".05 .03 .01" pos="0 0 .02"/>
    </body></worldbody></mujoco>''')
    raw = Asset.load(source)
    (tmp_path/'manifest.json').write_text(json.dumps(manifest_document(spec, {}, {})))
    asset = Asset.load(tmp_path)
    handle = asset.handle('mujoco', 'physics')
    assert handle.file('mjcf') != source and not handle.native
    assert asset.handle('mujoco', 'render').file('mjcf') == source
    link = asset.ir.links[0]
    assert link.inertial == raw.ir.links[0].inertial
    assert link.visuals == raw.ir.links[0].visuals
    assert [g.contact.friction for g in link.collisions] == [.7, 1.]
    c = link.collisions[0].contact
    assert c.restitution == 0
    assert c.backends['mujoco']['solref'] == pytest.approx((-7500., -60.))
    assert c.backends['mujoco']['friction'] == (.7, .003, .0001)
    assert _compliance_evidence(spec, asset)['declared_calibration']['points'] == 4
    tuning = ContactCompliance.parse(_COMPLIANCE)
    with pytest.raises(ValueError, match='restitution'):
        tuning.apply(replace(c, restitution=.7), .02)
    with pytest.raises(ValueError, match='native contact tuning'):
        tuning.apply(c, .02)
    mjcf = asset.export('mjcf', tmp_path/'mjcf', role='physics').path
    usd = asset.export('usd', tmp_path/'usd', role='physics').path
    changed = manifest_document(spec, {}, {})
    changed['physics'] = {'compliance': _COMPLIANCE | {'damping': 4.}}
    (tmp_path/'manifest.json').write_text(json.dumps(changed))
    assert Asset.load(tmp_path).handle('mujoco', 'physics').file('mjcf') != handle.file('mjcf')
    with pytest.raises(ValueError, match='unverified native'):
        _require_auditable_usd_contact(usd)
    usd.write_text(usd.read_text().replace('physxMaterial:compliantContactDamping', 'missing', 1))
    with pytest.raises(ValueError, match='Damping'):
        _verify_compliance(mjcf, usd, _COMPLIANCE, .02, 2)
    with pytest.raises(ValueError, match='MJCF compliance mismatch'):
        _verify_compliance(mjcf, usd, _COMPLIANCE | {'priority': 1}, .02, 2)
