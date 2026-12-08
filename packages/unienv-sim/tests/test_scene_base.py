from dataclasses import replace
from itertools import combinations
from pathlib import Path
from types import SimpleNamespace

import pytest

from unienv_sim import Asset, RobotSpec, SceneSpec
from unienv_sim.assets.ir import Plane
from unienv_sim.assets.validate import validate_ir
from unienv_sim.errors import UnsupportedError
from unienv_sim.plugins.capabilities import PhysicsCapabilities
from unienv_sim.world._asset_plan import _check_physics_assets


BASE = '<body name="robot" pos="0 0 .3"><freejoint name="base_position"/><geom name="base_geom" size=".05"/></body>'
FLOOR = '<geom name="floor" type="plane" size="0 0 .05"/>'


def load(tmp_path, world, extra=''):
    pytest.importorskip('mujoco')
    p = tmp_path / 'wrapper.xml'
    p.write_text(f'<mujoco><worldbody>{world}</worldbody>{extra}</mujoco>')
    return Asset.load(p), p


@pytest.mark.parametrize('other,custom', [
    ('<body name="scenery"><joint name="hinged_mount"/><geom size=".05"/></body>', ''),
    ('<body name="prop"><freejoint/><geom size=".05"/></body>', ''),
    ('<body name="fixed_gripper"><body name="finger"><joint type="slide"/><geom size=".05"/></body></body>', ''),
    ('', '<custom><text name="unienv_sim_explicit_world_tree" data="1"/></custom>'),
])
def test_internal_free_joint_is_not_scene_placement(tmp_path, other, custom):
    asset, _ = load(tmp_path, FLOOR + other + BASE, custom)
    assert asset.ir.scene_base is None and asset.ir.root == 'world'
    assert asset.ir.scene_base_joint is None
    assert any(j.type == 'floating' for j in asset.ir.movable_joints)


def test_empty_world_still_uses_entity_placement(tmp_path):
    asset, _ = load(tmp_path, BASE)
    assert asset.ir.root == 'robot' and not asset.ir.movable_joints
    assert asset.ir.scene_base is None
    assert any(d.code == 'MJCF_FREE_BASE' for d in asset.diagnostics)


def test_world_site_and_equality_are_not_discarded(tmp_path):
    asset, _ = load(tmp_path, '<site name="anchor"/>' + BASE,
                    '<equality><connect name="tether" body1="robot" anchor="0 0 .3"/></equality>')
    assert asset.ir.scene_base == 'base_position'
    assert [f.link for f in asset.ir.frames] == ['world']
    assert {asset.ir.loop_closures[0].link_a, asset.ir.loop_closures[0].link_b} == {'robot', 'world'}


def test_wrapper_validation_and_planning(tmp_path):
    asset, _ = load(tmp_path, FLOOR + BASE)
    assert not any(d.severity == 'error' for d in validate_ir(asset.ir))
    bad = replace(asset.ir, scene_base='unbound')
    assert any(d.code == 'SCENE_BASE_INVALID' for d in validate_ir(bad))
    plan = lambda capability: SimpleNamespace(name='probe', physics=SimpleNamespace(capabilities=PhysicsCapabilities(
        unsupported_internal_joints=frozenset({'floating'}), scene_base_lowering=capability)))
    handles = {'probe': ({'wrapper': asset}, {})}
    scene = SceneSpec(.01, robots=[RobotSpec('wrapper', asset)])
    _check_physics_assets(plan(True), handles, scene)
    with pytest.raises(UnsupportedError, match='unsupported internal joint coordinates') as refusal:
        _check_physics_assets(plan(False), handles, scene)
    assert refusal.value.items[0].category == 'refused'
    scene = replace(scene, robots=[RobotSpec('wrapper', asset, fixed_base=False)])
    with pytest.raises(UnsupportedError, match='anchored world root') as refusal:
        _check_physics_assets(plan(True), handles, scene)
    assert refusal.value.items[0].category == 'refused'


def test_non_wrapper_content_hash_matches_old_format(tmp_path):
    pytest.importorskip('mujoco')
    p = tmp_path / 'fixed.xml'
    p.write_text('<mujoco model="fixed"><worldbody><body name="block"><geom name="box" '
                 'type="box" size=".1 .2 .3"/></body></worldbody></mujoco>\n')
    ir = Asset.load(p).ir
    # 4.1 removed per-geom solmix; each baseline was generated on main
    # with its matching native wheel, before adding the IR field.
    expected = ('a763365623da9045779c63b74fc23677dedc5987d1ee555ec6407bcfe5f28e59'
                if 'solmix' in ir.links[1].collisions[0].contact.backends['mujoco'] else
                '97592bb446046a425a44a5765417c08e14d8ba303ed88ae0cfb381e6677116ef')
    assert ir.content_hash() == expected


def test_scene_eligibility_matches_native_for_every_geom_pair(tmp_path):
    mj = pytest.importorskip('mujoco')
    from unienv_sim.assets.exporters.primitives import collision_groups_exclude, groups_for

    asset, p = load(tmp_path, '''
      <geom name="floor" type="plane" size="0 0 .05" friction=".42 .015 .003"
            solref=".03 .8" contype="0" conaffinity="2"/>
      <body name="mount" pos="2 0 0"><geom name="bar" size=".1" contype="8" conaffinity="2"/></body>
      <body name="robot" pos="0 0 .3"><freejoint name="base_position"/>
        <geom name="allowed" size=".05" contype="2" conaffinity="8"/>
        <geom name="blocked" size=".03" contype="4" conaffinity="0"/>
        <body name="leg" pos="1 0 0"><joint type="slide"/>
          <geom name="foot" size=".06" contype="2" conaffinity="8"/></body>
      </body>''', '<contact><exclude body1="leg" body2="mount"/></contact>')
    ir = asset.ir
    assert ir.scene_base == 'base_position' and ir.anchored_links == {'world', 'mount'}
    m = mj.MjModel.from_xml_path(str(p))
    filt = ir.collision_filter
    geoms = {g.name: (link.name, g) for link in ir.links for g in link.collisions}
    assert set(geoms) == {m.geom(i).name for i in range(m.ngeom)}
    exclusions = {frozenset(pair) for pair in filt.exclude_pairs}
    pairs = {int(x) for x in m.exclude_signature}
    for i, j in combinations(range(m.ngeom), 2):
        u, v = sorted(map(int, (m.geom_bodyid[i], m.geom_bodyid[j])))
        a, b = int(m.body_weldid[u]), int(m.body_weldid[v])
        parent = a and b and (a == m.body_weldid[m.body_parentid[b]] or b == m.body_weldid[m.body_parentid[a]])
        expected = (a != b and not parent and ((u << 16) | v) not in pairs
                    and bool((m.geom_contype[i] & m.geom_conaffinity[j]) | (m.geom_contype[j] & m.geom_conaffinity[i])))
        x, g = geoms[m.geom(i).name]
        y, h = geoms[m.geom(j).name]
        got = x != y and frozenset((x, y)) not in exclusions and not collision_groups_exclude(
            filt.group_exclusions, groups_for(filt, x, g), groups_for(filt, y, h))
        assert got == expected, (g.name, h.name)
    floor = geoms['floor'][1]
    assert floor.geometry == Plane((0., 0.))
    native = floor.contact.backends['mujoco']
    assert native['friction'] == (.42, .015, .003) and native['solref'] == (.03, .8)


def test_usd_scene_wrapper_lowers_only_the_mobile_subtree(tmp_path):
    usd = pytest.importorskip('pxr.Usd')
    from pxr import UsdGeom, UsdPhysics
    from unienv_sim.assets import get_exporter

    asset, _ = load(tmp_path, FLOOR + BASE[:-7] + '<body name="child"><joint/><geom size=".05"/></body></body>')
    result = get_exporter('usd').export(asset.ir, tmp_path / 'export', role='physics')
    stage = usd.Stage.Open(str(result.path))
    links = {p.GetDisplayName(): p for p in stage.Traverse() if p.GetCustomDataByKey('unienvSimLink')}
    assert not links['world'].HasAPI(UsdPhysics.RigidBodyAPI)
    assert links['robot'].HasAPI(UsdPhysics.ArticulationRootAPI)
    assert all(links[name].HasAPI(UsdPhysics.RigidBodyAPI) for name in ('robot', 'child'))
    assert not any(p.IsA(UsdPhysics.FixedJoint) for p in stage.Traverse())
    plane, = (p for p in stage.Traverse() if p.IsA(UsdGeom.Plane))
    assert plane.GetParent() == links['world']
    reread = Asset.load(result.path).ir
    assert reread.scene_base == 'base_position' and reread.anchored_links == {'world'}
    assert reread.links[0].collisions[0].geometry == Plane((0., 0.))


@pytest.mark.parametrize('relative,wrapped', [
    ('unitree_go2/scene.xml', True), ('google_barkour_v0/scene_barkour.xml', True),
    ('franka_emika_panda/scene.xml', False), ('robotiq_2f85/scene.xml', False),
    ('shadow_hand/scene_right.xml', False), ('hello_robot_stretch_3/scene.xml', False),
])
def test_scene_base_menagerie(relative, wrapped):
    pytest.importorskip('mujoco')
    from unienv_sim.assets import AssetError

    p = Path.home() / '.cache/unienv_sim/corpus/mujoco_menagerie' / relative
    if not p.is_file():
        pytest.skip('optional Menagerie corpus not present')
    try:
        ir = Asset.load(p).ir
    except AssetError as exc:
        if 'barkour' in relative and 'Error opening file' in str(exc):
            pytest.skip(f'optional corpus fixture with missing dependency: {exc}')
        raise
    assert (ir.scene_base is not None) is wrapped


def test_pinned_actuator_probe_keeps_floating_fk_and_native_source_separate(tmp_path):
    from unienv_sim.assets.loaded_parity import run_loaded
    from unienv_sim_mujoco._parity import authored_model

    child = '<body name="link" pos=".2 0 0"><joint name="slider" type="slide"/><geom size=".05" density="100"/></body>'
    asset, _ = load(tmp_path, FLOOR + BASE[:-7] + child + '</body>',
                    '<actuator><motor joint="slider" ctrlrange="-1 1"/></actuator>')
    pin = asset.ir.with_pinned_scene_base()
    assert pin.scene_base is None and pin.joints[0].type == 'fixed'
    assert pin.joints[0].origin == asset.ir.scene_base_joint.origin
    assert pin.links == asset.ir.links and pin.collision_filter == asset.ir.collision_filter
    assert authored_model(asset.ir).nv == 7
    assert authored_model(pin, fixed=True).nv == 1
    report = run_loaded(asset, 'mujoco', samples=2)
    assert report['status'] == 'passed', report['items']
    assert report['evidence']['actuator_probe_pin']['joint'] == 'base_position'
    assert report['checks']['kinematics.position'] == {'passed': 6}
    assert report['checks']['actuator_response'] == {'passed': 1}


def test_isolated_free_robot_is_pinned_only_in_actuator_probe(tmp_path, monkeypatch):
    import unienv_sim as sim
    from unienv_sim.assets.loaded_parity import run_loaded

    child = '<body name="link" pos=".2 0 0"><joint name="slider" type="slide"/><geom size=".05" density="100"/></body>'
    asset, _ = load(tmp_path, BASE[:-7] + child + '</body>',
                    '<actuator><motor joint="slider" ctrlrange="-1 1"/></actuator>')
    assert asset.ir.scene_base is None
    make_world = sim.make_world
    base_mobility = []

    def capture(scene, **options):
        base_mobility.append(scene.robots[0].fixed_base)
        # Pinning the root is a scene option, not an IR export: the probe
        # must keep native stiffness and impedance from the selected source.
        assert scene.robots[0].asset is asset
        return make_world(scene, **options)

    monkeypatch.setattr(sim, 'make_world', capture)
    report = run_loaded(asset, 'mujoco', samples=2)
    assert base_mobility == [True, False]
    assert report['evidence']['actuator_probe_pin']['coordinate'] == 'entity_root'
    assert report['checks']['kinematics.position'] == {'passed': 4}
    assert report['checks']['actuator_response'] == {'passed': 1}
    assert report['status'] == 'passed', report['items']
