"""Pinch, lift, turn and release a towel with two scripted free jaws.

Run once per simulator environment, e.g.:
    python benchmark_towel_fold.py mujoco --envs 2 --out results
"""
import argparse
import json
from math import cos, sin
from pathlib import Path
from time import perf_counter

import numpy as np

from unienv_sim import CameraSpec, Intrinsics, Pose, make_world
from unienv_sim.state.arrays import to_numpy
from unienv_sim_collection.tasks.towel_fold import ENDS, JAW, RADIUS, TowelFoldTask, drive, towel_scene


def layer_gap(rest, points):
    """Minimum vertical gap sampled at upper vertices above lower triangles.

    Ignore the hinge row and return None if the panels do not overlap. A
    negative gap means the intended upper layer has passed through the lower.
    """
    x = rest.vertices[:, 0]
    p = points[x < 0, None]
    faces = rest.faces[(x[rest.faces] >= 0).all(axis=1)]
    a, b, c = points[faces].transpose(1, 0, 2)

    def det(u, v):
        return u[..., 0]*v[..., 1] - u[..., 1]*v[..., 0]

    d = det(b-a, c-a)
    valid = np.abs(d) > 1.e-12
    d = np.where(valid, d, 1.)
    u, v = det(p-a, c-a)/d, det(b-a, p-a)/d
    inside = valid & (np.minimum(np.minimum(u, v), 1-u-v) >= -1.e-6)
    gaps = p[..., 2] - (a[:, 2] + u*(b-a)[:, 2] + v*(c-a)[:, 2])
    return float(gaps[inside].min()) if inside.any() else None


def run(world, task, folder):
    from PIL import Image

    world.reload()
    world.reload_stage2()
    world.after_reload()
    task.after_reload()
    rest = world.rest_geometry('towel')
    edge = rest.vertices[:, 0] == rest.vertices[:, 0].min()
    dt = world.world_timestep
    pinch, apex, place, _, _, end = (round(t/dt) for t in ENDS)
    frames = {pinch: 'pinch', apex: 'lift', place: 'place', end: 'settled'}
    slip = np.zeros(world.batch_size)
    peak_speed = np.zeros_like(slip)
    elapsed = 0.
    for i in range(1, end+1):
        start = perf_counter()
        drive(world, (i-1)*dt)
        world.step()
        state = world.state()
        points = to_numpy(state['towel']['vertex_pos'])
        velocity = to_numpy(state['towel']['vertex_vel'])
        if not (np.isfinite(points).all() and np.isfinite(velocity).all()):
            raise RuntimeError(f'Non-finite towel state after step {i}')
        peak_speed = np.maximum(peak_speed, np.linalg.norm(velocity, axis=-1).max(axis=1))
        if pinch <= i <= place:
            center = sum(to_numpy(state[key]['root_pose'])[:, :3] for key in ('upper', 'lower'))/2
            # Rotation is about Y. The whole gripped edge lies on this axis.
            offset = points[:, edge] - center[:, None] - rest.vertices[edge] * (0., 1., 0.)
            slip = np.maximum(slip, np.sqrt(np.mean(np.sum(offset**2, axis=-1), axis=1)))
            if i == apex:
                lift = points[:, edge, 2].mean(axis=1).copy()
            if i == pinch:
                initial = points[:, edge, 2].mean(axis=1).copy()
        if i > 5:  # exclude first-step compilation and capture
            elapsed += perf_counter() - start
        if i in frames:
            image = world.render_pipeline.render(['view'])['view']['rgb'][0]
            Image.fromarray(to_numpy(image)).save(folder / f'{frames[i]}.png')
    score = task.evaluate({'points': state['towel']['vertex_pos'], 'velocity': state['towel']['vertex_vel']})
    rows = []
    for j, p in enumerate(points):
        gap = layer_gap(rest, p)
        rows.append(dict(slip_mm=float(1000*slip[j]), lift_mm=float(1000*(lift[j]-initial[j])),
                         held=bool(slip[j] < JAW[0]/2), peak_speed_m_s=float(peak_speed[j]),
                         stable=bool(peak_speed[j] < 5.), settled=bool(to_numpy(score.success)[j]),
                         gap_mm=None if gap is None else 1000*gap,
                         penetration_mm=None if gap is None else 1000*max(0., 2*RADIUS-gap),
                         **{k: float(to_numpy(v)[j]) for k, v in score.info.items()}))
    return dict(backend=world.backend_name, envs=world.batch_size, dt=dt,
                env_steps_s=(end-5)*world.batch_size/elapsed, rows=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('backend', choices=['mujoco', 'isaaclab-newton', 'genesis'])
    parser.add_argument('--envs', type=int, default=2)
    parser.add_argument('--out', type=Path, default=Path('towel-results'))
    parser.add_argument('--newton-renderer', choices=['ovrtx', 'warp'], default='ovrtx',
                        help='Use OVRTX for two-sided cloth lighting, or Warp for native flat triangle shading.')
    args = parser.parse_args()
    if args.envs < 1:
        parser.error("--envs must be positive")
    folder = args.out / args.backend
    folder.mkdir(parents=True, exist_ok=True)
    scene = towel_scene()
    angle, yaw = -2.07, .48
    a, b = angle/2, yaw/2
    pose = Pose((.016 + .36*sin(yaw), -.36*cos(yaw), .320),
                (cos(b)*cos(a), cos(b)*sin(a), sin(b)*sin(a), sin(b)*cos(a)))
    scene.cameras = [CameraSpec('view', (480, 320), Intrinsics(530, 530, 240, 160), pose=pose)]
    renderer = {'mujoco': 'gl', 'isaaclab-newton': args.newton_renderer, 'genesis': 'raster'}[args.backend]
    world = make_world(scene, physics=args.backend, renderer=renderer, num_envs=args.envs, seed=1,
                       device='cpu' if args.backend == 'mujoco' else 'cuda')
    try:
        report = run(world, TowelFoldTask(world), folder)
        report['renderer'] = renderer
        text = json.dumps(report, indent=2, allow_nan=False)
        print(text)
        (folder / 'metrics.json').write_text(text + '\n')
    finally:
        world.close()


if __name__ == '__main__':
    main()
