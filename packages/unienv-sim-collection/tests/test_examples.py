"""X1: rehearse each actual example, then exercise the shared recording gate."""

import importlib
import os
from functools import partial
from pathlib import Path

import pytest


@pytest.mark.b7
@pytest.mark.parametrize('example', ['cluttered_table_fr3_robotiq', 'keypoint_tracking_demo',
                                     'pickplace_fr3_robotiq', 'room_open_drawer_fr3'])
def test_example_replay(collection_backend, example, tmp_path, monkeypatch, record_property):
    pytest.importorskip('unienv_data.replay_buffer')
    pytest.importorskip('h5py')
    pytest.importorskip('unienv_sim_assets')
    from unienv_sim_assets.errors import PackageNotFound

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'examples'))
    monkeypatch.setenv('HF_HUB_OFFLINE', '1')
    monkeypatch.setenv('UNIENV_SIM_ASSETS_POLICY', 'public-only')
    from _rollout import check_reset, record_demo, verify_demo

    demo = importlib.import_module(example)
    options = {}
    if example != 'keypoint_tracking_demo' and (robot := os.environ.get('UNIENV_SIM_X1_ROBOT_REF')):
        options['robot_ref'] = robot
    if example == 'room_open_drawer_fr3' and (layout := os.environ.get('UNIENV_SIM_X1_ROOM_REF')):
        options['room_ref'] = layout
    factory = partial(demo.build, backend=collection_backend, **options)
    try:
        check_reset(factory)
    except PackageNotFound as exc:
        pytest.skip(f'Stage the public X1 package refs for offline B7: {exc}')
    path = record_demo(factory, tmp_path, steps=demo.STEPS)
    licenses = ('Apache-2.0',) if example == 'keypoint_tracking_demo' else ('Apache-2.0', 'BSD-2-Clause')
    result = verify_demo(factory, path, expected_licenses=licenses)
    record_property('deterministic_reset', True)
    record_property('mask_isolation', True)
    for key, value in result.items():
        record_property(key, value)


def test_tool_profile_uses_mount_declaration_in_exported_tcp(tmp_path, monkeypatch):
    from types import SimpleNamespace

    import numpy as np
    from unienv_sim import Pose
    from unienv_sim.assets import AssetIR, Frame, Link
    from unienv_sim_collection.embodiments import EEFS

    pytest.importorskip('unienv_sim_assets')
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'examples'))
    from _robot import tool_profile

    # Rotate the exported TCP about mount X. Neither signed axis below
    # matches the built-in Robotiq profile; the mount prefix is arbitrary.
    (tmp_path / 'package.json').write_text('{"frame":{"approach":"+z","open":"-y"}}')
    hand = SimpleNamespace(manifest=SimpleNamespace(path=tmp_path / 'manifest.json'),
                           interface=SimpleNamespace(role='eef'))
    mount = SimpleNamespace(child='hand', prefix='tool_')
    assembly = SimpleNamespace(parts={'hand': hand}, mounts=(mount,))
    tcp = Pose(quat=(2**-.5, 2**-.5, 0., 0.))
    ir = AssetIR('test', 'base', (Link('base'),), keyframes={'home': {}},
                 frames=(Frame('tool_mount', 'base'), Frame('tip', 'base', tcp)))
    emb = SimpleNamespace(asset=SimpleNamespace(ir=ir, composition=assembly),
                          frames={'arm': 'tip'}, eefs={'arm': EEFS['robotiq_2f85']})
    profile = tool_profile(emb)
    np.testing.assert_allclose(profile.approach_axis, (0., 1., 0.), atol=1e-7)
    np.testing.assert_allclose(profile.open_axis, (0., 0., 1.), atol=1e-7)
