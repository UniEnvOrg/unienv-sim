"""Hosted Blender reads only canonical particle positions and active slots from Genesis."""
import os

import numpy as np
import pytest

from unienv_sim import (CameraSpec, DeformableMaterial, DeformableSpec, HostConfig, Intrinsics,
                        ParticleBlock, PhysicsSpec, Pose, SceneSpec, make_world)
from unienv_sim.conformance.scenes import initialize
from unienv_sim.state import fields as f


@pytest.mark.skipif(not os.environ.get('BLENDER_ENV'), reason='set BLENDER_ENV to a bpy host environment')
@pytest.mark.parametrize('solver,kind,variant', [('sph', 'liquid', 'cycles'), ('mpm', 'liquid', 'eevee'),
                                                  ('mpm', 'granular', 'cycles')])
def test_genesis_particle_surfaces_over_rpc(solver, kind, variant):
    pytest.importorskip('genesis')
    torch = pytest.importorskip('torch')
    device = os.getenv('UNIENV_GENESIS_TEST_DEVICE', 'cuda' if torch.cuda.is_available() else 'cpu')
    particles = DeformableSpec('fluid', 'particles', ParticleBlock((.16,) * 3), max_particles=27,
                               initial_particles=21, particle_kind=kind, pose=Pose((-.17, 0, 1.)),
                               material=DeformableMaterial(radius=.028, overrides={'genesis': {'solver': solver}}))
    outputs = dict.fromkeys(('rgb', 'depth', 'normals', 'seg_visual'), f'blender.{variant}')
    cam = CameraSpec('cam', (56, 44), Intrinsics(54., 54., 28., 22.), outputs=outputs)
    scene = SceneSpec(.01, deformables=[particles], cameras=[cam], physics=PhysicsSpec(gravity=(0., 0., 0.)))
    world = make_world(scene, physics='genesis', device=device, num_envs=2, render='blender',
                       render_options={'blender': {'device': {'cycles': 'cpu'}}} if variant == 'cycles' else None,
                       render_host=HostConfig(env=os.environ['BLENDER_ENV']))
    try:
        initialize(world)
        keep = np.array([False, True])
        pose = world.state(keep)['fluid'][f.PARTICLE_POS].clone()
        active = world.state(keep)['fluid'][f.PARTICLE_ACTIVE].clone()
        pipe = world.render_pipeline
        original = pipe.render(['cam'], mask=keep)['cam']
        first = original['seg_visual'][0] > 0
        assert first.any()
        # Cryptomatte coverage and unfiltered Z can disagree at silhouette pixels.
        assert np.isfinite(original['depth'][0, first]).mean() > .8
        assert np.isfinite(original['normals'][0, first]).mean() > .8
        assert original['rgb'][0, first].max() > 0
        assert pipe.segmentation_labels('cam', 'visual')[original['seg_visual'][0, first][0]] == 'fluid/surface/surface'
        assert any(item['category'] == 'approximated' and item['rule_id'].startswith('output.blender.particles.')
                   for item in pipe.output_metadata('cam', 'depth')['fallbacks'])
        pose[active] += torch.tensor([.34, 0, 0], device=pose.device)
        # Deactivate all of the first row; the renderer must hide its old geometry.
        world.write_state({'fluid': {f.PARTICLE_ACTIVE: torch.zeros_like(active)}}, mask=~keep)
        world.write_state({'fluid': {f.PARTICLE_POS: pose}}, mask=keep)
        moved = pipe.render(['cam'])['cam']
        assert not moved['seg_visual'][0].any() and np.isinf(moved['depth'][0]).all()
        second = moved['seg_visual'][1] > 0
        assert second.any() and np.where(second)[1].mean() - np.where(first)[1].mean() > 12.
    finally:
        world.close()
