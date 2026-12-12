"""Opt-in grey-card comparison. Renderer runtimes use separate processes."""

import json
import os
import subprocess
import sys
from contextlib import closing
from math import sqrt
from pathlib import Path

import numpy as np


def room_luminance(renderer):
    from unienv_sim import Lighting, ObjectSpec, Pose, RectLight, SceneSpec, make_world
    from unienv_sim.assets import PBRMaterial
    from unienv_sim.conformance.scenes import host
    from unienv_sim.scene import CameraSpec, Intrinsics
    from unienv_sim_assets.layout import ProceduralShell
    from unienv_sim_collection.scenes.shell import build_shell

    shell = ProceduralShell((4.0, 4.0, 2.8), None, None, 0.0)
    materials = {
        slot: (PBRMaterial(name=slot, base_color=(0.18, 0.18, 0.18, 1.0), metallic=0.0, roughness=1.0), 1.0)
        for slot in ('floor', 'wall', 'ceiling')
    }
    physics = {slot: {'dynamic_friction': 0.4, 'restitution': 0.1} for slot in materials}
    wall = build_shell(shell, materials, physics)
    camera = CameraSpec(
        'view',
        (320, 240),
        Intrinsics(300, 300, 160, 120),
        pose=Pose((0.0, -0.6, 1.4), (sqrt(0.5), -sqrt(0.5), 0.0, 0.0)),
        near=0.03,
        far=40.0,
    )
    # Look straight up off axis: even the cropped image edges see only
    # the ceiling, not the emitter or the walls.
    ceiling = CameraSpec('ceiling', (320, 240), camera.intrinsics, pose=Pose((0.0, 1.2, 1.4)), near=0.03, far=40.0)
    panel = RectLight('panel', pose=Pose((0.0, 0.0, 2.68)), power=15000.0, size=(1.0, 1.0))
    rig = Lighting(dome=None, lights=[panel], exposure_ev100=6.5)
    scene = SceneSpec(0.01, objects=[ObjectSpec('shell', wall, fixed=True)], cameras=[camera, ceiling], lighting=rig)
    newton = renderer == 'ovrtx'
    with closing(
        make_world(
            scene,
            physics='isaaclab-newton' if newton else 'mujoco',
            renderer=renderer,
            num_envs=1,
            device='cuda' if newton else 'cpu',
            seed=1,
        )
    ) as world:
        world.reload(seed=1)
        world.reload_stage2()
        world.after_reload()
        frames = world.render_pipeline.render(['view', 'ceiling'])
        wall_y = _luminance(host(frames['view']['rgb']))
        return {'wall': wall_y, 'ceiling_wall': _luminance(host(frames['ceiling']['rgb'])) / wall_y}


def _luminance(rgb):
    # Compare linear Rec.709 Y, not display-encoded channel averages.
    srgb = rgb[0, 20:-20, 20:-20, :3].astype(float) / 255
    linear = np.where(srgb > 0.04045, ((srgb + 0.055) / 1.055) ** 2.4, srgb / 12.92)
    return float(np.mean(linear @ [0.2126, 0.7152, 0.0722]))


def test_cross_renderer_grey_room(tmp_path):
    import pytest

    newton = os.getenv('UNIENV_TEST_OVRTX_PYTHON')
    if not newton:
        pytest.skip('Set UNIENV_TEST_OVRTX_PYTHON to the Newton/OVRTX Python; run pytest under MuJoCo')
    env = dict(os.environ, HF_HUB_OFFLINE='1', UNIENV_ISAAC_BACKEND='isaaclab-newton', PYTORCH_JIT='0')
    measurements = {}
    for renderer in ('gl', 'filament', 'ovrtx'):
        out = tmp_path / renderer
        python = newton if renderer == 'ovrtx' else sys.executable
        subprocess.run([python, __file__, renderer, str(out)], env=env, check=True, timeout=300)
        measurements[renderer] = json.loads(out.read_text())
    print(measurements)
    assert measurements['ovrtx']['wall'] == pytest.approx(0.18, rel=0.15)
    for renderer in ('filament', 'gl'):
        assert measurements[renderer]['wall'] == pytest.approx(measurements['ovrtx']['wall'], rel=0.25), measurements
    reference = measurements['ovrtx']['ceiling_wall']
    assert reference > 0
    assert measurements['filament']['ceiling_wall'] == pytest.approx(reference, rel=0.30), measurements


if __name__ == '__main__':
    Path(sys.argv[2]).write_text(json.dumps(room_luminance(sys.argv[1])))
