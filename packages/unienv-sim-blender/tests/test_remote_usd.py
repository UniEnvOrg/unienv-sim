"""Opt-in native USD + RPC probe; task env needs the mesh, USD and MJCF extras."""
from dataclasses import replace
import os
from pathlib import Path

import numpy as np
import pytest

from unienv_sim import Asset, HostConfig, make_world
from unienv_sim.conformance.scenes import asset, initialize
from unienv_sim.conformance.test_render import _projection_scene


@pytest.mark.skipif(not os.environ.get('BLENDER_ENV'), reason='set BLENDER_ENV to a bpy host environment')
def test_native_usd_link_identity_over_rpc():
    pytest.importorskip('pxr.Usd')
    pytest.importorskip('mujoco')
    box = asset('box.urdf')
    usd = box.handle('blender', 'render').file('usd')
    # The visual-only USD intentionally omits the canonical physics topology.
    with pytest.warns(UserWarning, match='ASSET_INCONSISTENT'):
        source = Asset.load({'*': Path(box.sources['*']), 'blender:render': usd}, strict=False)
    scene = _projection_scene('blender.eevee', ('rgb', 'depth', 'seg_link'))
    scene = replace(scene, objects=[replace(obj, asset=source) for obj in scene.objects])
    world = make_world(scene, physics='mujoco', render='blender',
                       render_host=HostConfig(env=os.environ['BLENDER_ENV']))
    try:
        initialize(world)
        frames = world.render_pipeline.render(['camera'])['camera']
        assert set(np.unique(frames['seg_link'])) == {0, 1, 2}
        assert frames['depth'][0, 26, 68] == pytest.approx(1.46, abs=.001)
    finally:
        world.close()
