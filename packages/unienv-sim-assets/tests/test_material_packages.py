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
