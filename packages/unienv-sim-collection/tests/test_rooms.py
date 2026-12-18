"""S5 B7: real package pins, offset and link bounds, masked articulation reset."""
from contextlib import closing
from json import dumps
from math import sqrt
from pathlib import Path
import shutil
from time import perf_counter

import numpy as np
import pytest
from unienv_sim import Pose, SceneSpec, make_world
from unienv_sim.conformance.scenes import host, initialize
from unienv_sim.state import fields as f
from unienv_sim_collection.scenes import build_room


@pytest.fixture
def room_ref(tmp_path, monkeypatch):
    pytest.importorskip('unienv_sim_assets')
    from unienv_sim_assets import resolve, store
    from unienv_sim_assets.layout import read_layout
    from unienv_sim_assets.publish import stage
    from unienv_sim_assets.publish.catalog import Catalog
    from unienv_sim_assets.publish.common import exact

    src = Path(__file__).resolve().parents[3] / 'library'
    library = tmp_path / 'library'
    ids = ('layouts/drawer_room', 'scenes/room_shell', 'fixtures/ours/simple_drawer_1')
    for id in ids:
        shutil.copytree(src / id, library / id)
    # drawer_room pins the pre-language 0.1.0 manifest. Reuse the unchanged
    # drawer.xml and LICENSE; staging checks the result against the layout digest.
    shutil.copyfile(Path(__file__).with_name('data') / 'simple_drawer_1-0.1.0.toml',
                    library / ids[2] / 'package.toml')
    results = stage.stage(ids, library=library, intake=None, out=tmp_path / 'stage',
                          catalog=Catalog('public', f'dir://{tmp_path}/registry'))
    monkeypatch.setenv('UNIENV_SIM_CACHE', str(tmp_path / 'cache'))
    monkeypatch.setenv('HF_HUB_OFFLINE', '1')
    monkeypatch.setenv('UNIENV_SIM_ASSETS_POLICY', 'public-only')
    refs = {}
    # Install exact staged packages into an isolated offline store, without
    # making a release or substituting different physics assets for B7.
    from unienv_sim_assets.ref import parse_ref

    for folder in results:
        sidecar = store.read_json(folder / 'sidecar.json')
        ref = parse_ref(exact(sidecar))
        installed = store.repo_store(ref.repo) / ref.id / ref.spec
        shutil.copytree(folder / 'tree', installed)
        (installed / store.SIDECAR).write_text(dumps({'release': 's5-stage', 'sidecar': sidecar}))
        (installed / store.STAMP).write_text(dumps({'digest': ref.digest, 'files': store._file_stats(installed)}))
        refs[ref.id] = str(ref)
    layout = resolve(refs[ids[0]], strict=True)
    assert layout.tier == 'public' and str(layout.version) == '0.1.0'
    assert read_layout(layout.path / 'layout.json').parts == {'drawer': refs[ids[2]], 'shell': refs[ids[1]]}
    return layout.ref


@pytest.mark.b7
@pytest.mark.parametrize('num_envs', [1, 2, 3])
def test_drawer_room_masked_reset(collection_backend, num_envs, room_ref, record_property):
    device = 'cpu' if collection_backend == 'mujoco' else 'cuda:0'
    start = perf_counter()
    offset = Pose((.3, -.2, .05), (sqrt(.5), 0., 0., sqrt(.5)))
    with closing(make_world(SceneSpec(.02), physics=collection_backend, num_envs=num_envs, device=device)) as world:
        room = build_room(world, room_ref, offset=offset)
        assert room.shell == 'shell' and dict(room.fixtures) == {'drawer': 'drawer'}
        with pytest.raises(ValueError, match='already in use'):
            build_room(world, room_ref)
        initialize(world)
        record_property('build_s', perf_counter() - start)
        assert room.receptacles['drawer_tray'].link == 'tray'
        assert room.receptacles['drawer_tray'].size == (.34, .33, .08)

        def snapshot():
            state = world.state()
            joint = state['drawer']
            return (host(joint[f.JOINT_POS]).copy(), host(joint[f.JOINT_VEL]).copy(),
                    host(room.receptacle_pose('drawer_tray', state)).copy(), host(joint[f.ROOT_POSE]).copy())

        q, v, tray, root = snapshot()
        np.testing.assert_allclose(q, .09, atol=2e-6)
        np.testing.assert_allclose(v, 0., atol=2e-6)
        np.testing.assert_allclose(root[:, :3], np.tile([-.25, -.9, .05], (num_envs, 1)), atol=2e-6)
        np.testing.assert_allclose(tray[:, :3], np.tile([-.16, -.9, .145], (num_envs, 1)), atol=2e-6)
        np.testing.assert_allclose(np.abs(tray[:, 3]), 1., atol=2e-6)

        world.write_state({'drawer': {f.JOINT_POS: np.linspace(.17, .23, num_envs)[:, None],
                                      f.JOINT_VEL: np.full((num_envs, 1), .14)}})
        before = snapshot()
        mask = np.arange(num_envs) == num_envs - 1
        world.reset(mask=mask)
        after = snapshot()
        for observed, modified, initial in zip(after, before, (q, v, tray, root)):
            np.testing.assert_allclose(observed[mask], initial[mask], atol=2e-6)
            np.testing.assert_array_equal(observed[~mask], modified[~mask])
        assert np.max(before[2][:, 0] - tray[:, 0]) > .07
        with pytest.raises(RuntimeError, match='frozen'):
            build_room(world, room_ref)


def test_room_builder_interprets_only_layout_json(tmp_path, monkeypatch):
    import io
    from types import SimpleNamespace
    import unienv_sim_assets
    from unienv_sim_assets.layout import read_layout

    root = tmp_path / 'layout'
    root.mkdir()
    shell = tmp_path / 'shell'
    shell.mkdir()
    (shell / 'package.json').write_text(dumps({'kind': 'scene'}))
    (root / 'NOTICE.txt').write_text('v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n')
    pin = 'hf://UniEnvOrg/unienv-sim-assets/scenes/test@0.1.0#sha256:' + '1' * 64
    (root / 'layout.json').write_text(dumps({'version': 1, 'shell': {'ref': pin}, 'fixtures': {}}))
    assert read_layout(root / 'layout.json', pinned=True).shell.ref == pin
    room = SimpleNamespace(path=root, ref='layouts/test@0.1.0', id='layouts/test')
    part = SimpleNamespace(path=shell, ref=pin, id='scenes/test')
    monkeypatch.setattr(unienv_sim_assets, 'resolve', {room.ref: room, pin: part}.__getitem__)
    ir = SimpleNamespace(root='base', movable_joints=(), deformable_rest=None, couplings=())
    monkeypatch.setattr(unienv_sim_assets, 'load', {pin: SimpleNamespace(ir=ir)}.__getitem__)
    added, opened = [], []
    scene = SimpleNamespace(frozen=False, owners={}, add=lambda spec, **_: added.append(spec))
    original = io.open

    def audit(file, *args, **kwargs):
        if isinstance(file, (str, Path)) and Path(file).is_relative_to(root):
            opened.append(Path(file).name)
        return original(file, *args, **kwargs)

    monkeypatch.setattr(io, 'open', audit)
    handle = build_room(SimpleNamespace(scene=scene), room.ref)
    assert handle.shell == 'shell' and len(added) == 1
    assert opened == ['layout.json']


@pytest.mark.parametrize('selection,keep', [(('drawer',), ()), ('all', ()), ('all', ('drawer',))])
def test_freeze_drawer_at_layout_position(room_ref, selection, keep):
    pytest.importorskip('mujoco')
    with closing(make_world(SceneSpec(.02), physics='mujoco', num_envs=1, render=False)) as world:
        for key in ('freeze_fixtures', 'keep_live'):
            with pytest.raises(ValueError, match='missing.*valid fixtures.*drawer'):
                build_room(world, room_ref, **{key: ('missing',)})
        room = build_room(world, room_ref, freeze_fixtures=selection, keep_live=keep)
        initialize(world)
        assert [r.name for r in world.scene.robots] == ['drawer']
        assert (f.JOINT_POS in world.state()['drawer']) == bool(keep)
        if not keep:
            assert world.asset_ir('drawer').frozen_joints == {'drawer_slide': pytest.approx(.09)}
        np.testing.assert_allclose(host(room.receptacle_pose('drawer_tray'))[0, :3], [-.7, .46, .095], atol=1e-6)
