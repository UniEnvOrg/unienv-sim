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
    from unienv_sim_assets.publish import stage
    from unienv_sim_assets.publish.catalog import Catalog
    from unienv_sim_assets.publish.common import exact

    src = Path(__file__).resolve().parents[3] / 'library'
    library = tmp_path / 'library'
    ids = ('layouts/drawer_room', 'scenes/room_shell', 'fixtures/drawer')
    for id in ids:
        shutil.copytree(src / id, library / id)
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
    assert layout.tier == 'public'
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
