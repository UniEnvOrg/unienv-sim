"""Nyx camera, lens and lighting checks."""
from types import SimpleNamespace as NS

import numpy as np
import pytest
from unienv_sim import CameraSpec, DomeLight, Intrinsics, Lighting, Pose, SceneSpec
from unienv_sim.conformance.scenes import host, initialize


def test_nyx_dome_rows_share_files_and_collapse_equal_maps(monkeypatch, tmp_path):
    from unienv_sim_genesis._render import nyx

    monkeypatch.setattr(nyx, '_nyx_environment', lambda dome, texture: (dome.rotation, texture))
    monkeypatch.setattr(nyx, '_nyx_dome_texture', lambda texture, layout: tmp_path / texture)
    for name in ('a.png', 'b.png'):
        (tmp_path / name).write_bytes(name.encode())
    adapter = nyx.Nyx.__new__(nyx.Nyx)
    adapter.cameras = NS(world=NS(_files=NS(name=tmp_path)))
    adapter._dome_textures = {}
    a = Lighting(dome=DomeLight(texture='a.png'))
    b = Lighting(dome=DomeLight(texture='b.png'))
    rotated = Lighting(dome=DomeLight(texture='a.png', rotation=1.))
    shared, = adapter._env_maps((a, a, a))
    maps = adapter._env_maps((a, b, rotated))
    assert maps[0] == shared and maps[1][1] != shared[1]
    assert maps[2] == (1., shared[1])
    assert len(adapter._dome_textures) == 2


@pytest.mark.gpu
@pytest.mark.nyx
def test_nyx_per_env_dome_yaw_and_masked_edit(world_factory, tmp_path):
    from PIL import Image

    # Longitudes +X,+Y,-X,-Y. Looking at +X samples them in reverse order as yaw increases.
    palette = np.array([(1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 1, 0)], np.uint8)
    path = tmp_path / 'sectors.png'
    band = palette[((np.arange(256) + 32) // 64 + 2) % 4]
    Image.fromarray(np.tile(band, (128, 1, 1)) * 255).save(path)
    dome = DomeLight(texture=str(path), intensity=160., runtime_control=True)
    camera = CameraSpec('sky', (64, 48), Intrinsics(60., 60., 32., 24.),
                        pose=Pose((0., 0., 2.), (.5, -.5, .5, -.5)), outputs={'rgb': 'genesis.nyx'})
    scene = SceneSpec(.02, cameras=[camera], lighting=Lighting(dome=dome, lights=()))
    opts = {'genesis': {'nyx_spp': 4, 'nyx_denoise': False}}
    pipe = initialize(world_factory(scene, num_envs=4, render_options=opts)).render_pipeline

    def patches():
        return host(pipe.render(['sky'])['sky']['rgb'])[:, 20:28, 28:36].mean((1, 2))

    shared = patches()
    pipe.set_dome(rotation=np.arange(4) * (np.pi / 2))
    before = patches()
    np.testing.assert_array_equal(before > 80., palette[[0, 3, 2, 1]])
    saved = pipe.render_state()
    mask = np.array([False, True, False, False])
    pipe.set_dome(mask=mask, color=(1., 1., .5), intensity=80., rotation=np.pi)
    after = patches()
    np.testing.assert_array_equal(after[~mask], before[~mask])
    assert max(after[1, :2]) < 5 and 30 < after[1, 2] < before[2, 2] - 30
    pipe.write_render_state(saved)
    np.testing.assert_array_equal(patches(), before)
    pipe.set_dome(rotation=0.)
    np.testing.assert_array_equal(patches(), shared)
