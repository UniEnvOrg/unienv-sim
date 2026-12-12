"""Opt-in offline smoke test; one renderer and layout per fresh process."""

import json
import os
from contextlib import closing
from math import atan2, cos, hypot, pi, sin
from pathlib import Path

import numpy as np
import pytest
from unienv_sim import Pose, SceneSpec, make_world
from unienv_sim.conformance.scenes import host
from unienv_sim.scene import CameraSpec, Intrinsics
from unienv_sim_collection.scenes import build_room


def test_baked_room_replay(monkeypatch):
    path = os.getenv('UNIENV_TEST_BAKED_ROOM')
    if not path:
        pytest.skip('Set UNIENV_TEST_BAKED_ROOM to a generated layout.json with a primed package cache')
    monkeypatch.setenv('HF_HUB_OFFLINE', '1')
    recipe = json.loads(Path(path).read_text())
    renderer = os.getenv('UNIENV_TEST_ROOM_RENDERER', 'gl')
    newton = renderer == 'ovrtx'
    w, d, h = recipe['shell']['size']
    x, y, z = w * 0.415, -d * 0.433, min(2.4, h - 0.23)
    # View the desk and two walls from the southeast corner.
    a = (-pi / 2 - atan2(z - 0.91, hypot(x, y))) / 2
    b = atan2(x, -y) / 2
    pose = Pose((x, y, z), (cos(b) * cos(a), cos(b) * sin(a), sin(b) * sin(a), sin(b) * cos(a)))
    camera = CameraSpec('view', (800, 536), Intrinsics(348, 348, 400, 268), pose=pose, near=0.03, far=40.0)
    world = make_world(
        SceneSpec(0.01, cameras=[camera]),
        physics='isaaclab-newton' if newton else 'mujoco',
        renderer=renderer,
        num_envs=1,
        device='cuda' if newton else 'cpu',
        seed=1,
    )
    with closing(world):
        handle = build_room(world, recipe)
        assert handle.objects.keys() == recipe['objects'].keys()
        assert handle.fixtures.keys() == recipe['fixtures'].keys()
        world.reload(seed=1)
        world.reload_stage2()
        world.after_reload()
        if renderer == 'gl':
            for _ in range(10):
                world.step()
        rgb = host(world.render_pipeline.render(['view'])['view']['rgb'])[0, :, :, :3]
        assert rgb.shape == (536, 800, 3) and np.isfinite(rgb).all() and rgb.std() > 5
        if dest := os.getenv('UNIENV_TEST_ROOM_FRAME'):
            from PIL import Image

            Image.fromarray(rgb.astype(np.uint8)).save(dest)
