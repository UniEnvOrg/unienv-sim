"""One-substep CPU/Newton parity on pinned UCMA trees and a park-slot fixture.

Run cpu, then newton in the corresponding simulator environments, then compare.
The input JSON maps rig names to locked tree directories, plus "room" to the
park-slot study directory containing pair.xml and poses.csv. Physics only.

    python scripts/contact_pairs_parity.py cpu cases.json results
    python scripts/contact_pairs_parity.py newton cases.json results
    python scripts/contact_pairs_parity.py compare cases.json results

Repeat with --ticks 68, --grips (hand-object and self contacts), or --fixtures
(settled single/piecewise boxes and a between-tick touch). To time stepping,
add --benchmark to newton. Each run alternates three pairs of fresh worlds.
"""
import argparse
import json
from pathlib import Path
import time
import xml.etree.ElementTree as ET

import numpy as np


def body(name, geometry, xyz, *, fixed=False, quat=(1., 0., 0., 0.)):
    from unienv_sim import Asset, ObjectSpec, Pose
    from unienv_sim.assets.ir import AssetIR, CollisionGeom, Inertial, Link, TriangleMesh

    approximation = 'convex_hull' if isinstance(geometry, TriangleMesh) else None
    collision = CollisionGeom(name, geometry, mesh_approximation=approximation)
    link = Link('root', Inertial(1., inertia=(.002, .002, .003, 0., 0., 0.)), collisions=(collision,))
    return ObjectSpec(name, Asset(AssetIR(name, 'root', (link,))), pose=Pose(tuple(xyz), tuple(quat)), fixed=fixed)


def room(path, n):
    from scipy.spatial import ConvexHull
    from unienv_sim import ObjectSlot
    from unienv_sim.assets.ir import Box, TriangleMesh

    xml = ET.parse(path / 'pair.xml')
    box = xml.find('worldbody/geom')
    top = body('top', Box(tuple(2 * np.fromstring(box.get('size'), sep=' '))),
               np.fromstring(box.get('pos'), sep=' '), quat=np.fromstring(box.get('quat'), sep=' '), fixed=True)
    vertices = np.fromstring(xml.find('asset/mesh').get('vertex'), sep=' ').reshape(-1, 3)
    hull = ConvexHull(vertices)
    faces = hull.simplices.copy()
    a, b, c = vertices[faces].transpose(1, 0, 2)
    flip = (np.cross(b - a, c - a) * hull.equations[:, :3]).sum(axis=1) < 0
    faces[flip] = faces[flip, ::-1]
    mesh = TriangleMesh(tuple(map(tuple, vertices)), tuple(map(tuple, faces.tolist())))
    poses = np.loadtxt(path / 'poses.csv', delimiter=',', dtype=np.float32)[:n].copy()
    poses[:, 2] -= .0003  # Ensure touching rather than grazing at float32 precision.
    choices = [body(name, mesh, poses[0, :3], quat=poses[0, 3:]) for name in ('first', 'other')]
    return dict(objects=[top], slots=[ObjectSlot('hull', choices, mode='park', p=[.5, .5])]), poses


def probe_pose(world):
    """Rest a free sphere 0.2 mm into the upper support point of a real rig collider."""
    import mujoco as mj

    model, data = world.native_snapshot(0)
    mj.mj_forward(model, data)
    upper = []
    for i in range(model.ngeom):
        if not (model.geom_contype[i] or model.geom_conaffinity[i]) or not model.geom(i).name.startswith('__entity0:'):
            continue
        rotation = data.geom_xmat[i].reshape(3, 3)
        direction = rotation[2]
        size = model.geom_size[i]
        kind = mj.mjtGeom(model.geom_type[i]).name.removeprefix('mjGEOM_')
        if kind == 'MESH':
            mesh = model.geom_dataid[i]
            start = model.mesh_vertadr[mesh]
            points = model.mesh_vert[start:start + model.mesh_vertnum[mesh]]
            point = points[np.argmax(points @ direction)]
        elif kind == 'BOX':
            point = np.sign(direction) * size
        elif kind in ('SPHERE', 'CAPSULE'):
            point = direction * size[0]
            if kind == 'CAPSULE':
                point[2] += np.sign(direction[2]) * size[1]
        elif kind == 'CYLINDER':
            point = direction * size[0] / max(1.e-12, np.linalg.norm(direction[:2]))
            point[2] = np.sign(direction[2]) * size[1]
        else:
            raise ValueError(kind)
        upper.append(data.geom_xpos[i] + rotation @ point)
    xyz = max(upper, key=lambda p: p[2]) + [0., 0., .0198]
    return [*xyz, 1., 0., 0., 0.]


# 50 mm ball centres in the partially closed left hand at the default arm
# keyframe. Poses picked by fitting to fingertip surfaces in the CPU model.
GRIPS = {
    'franka_hand': (.74082640, .25616090, -.01017657),
    'sharpa_wave': (.71706822, .25073401, -.05195201),
    'dex3': (.67845227, .26816205, -.04571792),
    'wuji2': (.69700946, .26202163, -.04095316),
    'shadow_hand': (.72113024, .25417764, -.04766185),
}


def closed_hand(world, name):
    """Flex within authored limits, preserving the arm and opposite hand."""
    model = world.native_model(0)
    q = world.state()['rig']['joint_pos'][0].copy()
    index = world.index['rig']
    for i, joint in enumerate(index.joint_names):
        if not joint.startswith('left_g'):
            continue
        lo, hi = model.jnt_range[index.native_joint_ids[i]]
        if name == 'franka_hand':
            q[i] = .024
        elif name == 'dex3':
            q[i] = hi * .73 if 'thumb' in joint else lo * .67
        elif name == 'wuji2':
            if 'abd' not in joint:
                q[i] = hi * (.30 if 'thumb' in joint else .63)
        elif name == 'shadow_hand':
            if joint.endswith(('j4', 'j5')):
                q[i] = hi * .45 if '_th_' in joint else 0.
            else:
                q[i] = hi * (.25 if '_th_' in joint else .63)
        elif 'AA' not in joint:
            q[i] = hi * .43
    return q.tolist()


FIXTURES = ('box', 'pieces', 'touch')


def fixture(name):
    from unienv_sim import Asset, ObjectSpec, Pose
    from unienv_sim.assets.ir import AssetIR, Box, CollisionGeom, Inertial, Link, Sphere, TriangleMesh

    if name == 'touch':
        return [body('fixed', Sphere(.05), (0., 0., 0.), fixed=True),
                body('moving', Sphere(.05), (-.02, 0., .0998))]
    floor = body('floor', Box((1., 1., .1)), (0., 0., -.05), fixed=True)
    if name == 'box':
        return [floor, body('moving', Box((.16, .1, .08)), (0., 0., .05))]
    # One disconnected IR collider. Both feet must aggregate under one identity.
    import trimesh

    mesh = trimesh.util.concatenate([trimesh.creation.box((.04, .1, .08)).apply_translation([x, 0, 0])
                                     for x in (-.06, .06)])
    shape = TriangleMesh(tuple(map(tuple, mesh.vertices)), tuple(map(tuple, mesh.faces.tolist())))
    feet = CollisionGeom('feet', shape, mesh_approximation='convex_decomposition')
    link = Link('root', Inertial(1., inertia=(.002, .005, .006, 0., 0., 0.)), collisions=(feet,))
    return [floor, ObjectSpec('moving', Asset(AssetIR('moving', 'root', (link,))),
                              fixed=False, pose=Pose((0., 0., .05)))]


def read(world, *, touch_steps=None, expected_points=None):
    from unienv_sim.conformance.scenes import host

    names = world.contact_pair_names
    r = world.contact_pairs()
    assert host(r.valid).all() and not host(r.overflow).any() and not host(r.native_overflow).any()
    assert (host(r.union_steps) == (touch_steps or 1)).all()
    if touch_steps:
        assert not host(r.count).any() and (host(r.union.count) == 1).all()
        r = r.union
        assert not host(r.overflow).any() and not host(r.native_overflow).any()
    if expected_points:
        assert (host(r.count) == 1).all() and (host(r.points)[:, 0] == expected_points).all()
        np.testing.assert_allclose(host(r.normal_force)[:, 0], 9.81, rtol=.05)
    a, b, dist, force = map(host, (r.a, r.b, r.dist, r.normal_force))
    return [{str((names[a[i, j]], names[b[i, j]])): [float(dist[i, j]), float(force[i, j])]
             for j in range(count)} for i, count in enumerate(host(r.count))]


def run(name, path, mode, n, target, ticks, benchmark, grips):
    from unienv_sim import Asset, ContactPairsSpec, RobotSpec, SceneSpec, make_world
    from unienv_sim.assets.ir import Sphere
    from unienv_sim.conformance.scenes import initialize

    solver = dict(cone='elliptic', impratio=10., iterations=100, ls_iterations=50, tolerance=1.e-8)
    options = dict(timestep=1 / (15 * ticks))
    if mode == 'cpu':
        backend = 'mujoco'
        options['option'] = solver
    else:
        backend = 'isaaclab-newton'
        options['solver'] = dict(solver, enable_multiccd=True)
        if grips:
            options["newton_contact_capacity"] = 512  # Broadphase candidates on closed hands.
    if name in FIXTURES:
        kwargs = dict(objects=fixture(name))
        entity = 'moving'
    elif name == 'room':
        kwargs, poses = room(path, n)
        entity = 'hull'
    else:
        kwargs = dict(robots=[RobotSpec('rig', Asset.load(path))], objects=[body('probe', Sphere(.025 if grips else .02), (0., 0., 3.))])
        entity = 'probe'
    # Isaac only permits one live world. Alternate identical fresh builds in
    # one process rather than mutating callbacks after graph construction.
    samples = {False: [], True: []}
    for enabled in ([False, True] * 3 if mode == 'newton' and benchmark else [True]):
        scene = SceneSpec(1 / 15, **kwargs, contact_pairs=ContactPairsSpec() if enabled else None,
                          fallback_policy={'mujoco': {'joint.velocity_limit': ('host_substep_clamp', 'reject')}})
        w = make_world(scene, physics=backend, render=False, num_envs=n, options=options, seed=123)
        try:
            initialize(w)
            q = None
            if name == 'touch':
                w.write_state({entity: {'root_twist': np.tile([5., 0., 0., 0., 0., 0.], (n, 1))}})
                for _ in range(ticks):
                    w.step()
                poses = None
            elif name in FIXTURES:
                # Settle in the CPU reference first; share start poses and zero velocities.
                if mode == 'cpu':
                    for _ in range(ticks * 10):
                        w.step()
                    poses = w.state()[entity]['root_pose'].copy()
                else:
                    poses = np.array(json.loads(target.with_suffix('.cpu').read_text())['poses'], np.float32)
            elif grips:
                q = (closed_hand(w, name) if mode == 'cpu' else json.loads(target.with_suffix('.cpu').read_text())['q'])
                poses = np.tile(np.float32([*GRIPS[name], 1, 0, 0, 0]), (n, 1))
                w.write_state({'rig': {'joint_pos': np.tile(np.float32(q), (n, 1))}})
            elif name != 'room':
                if mode == 'cpu':
                    poses = np.tile(np.float32(probe_pose(w)), (n, 1))
                else:
                    poses = np.array(json.loads(target.with_suffix('.cpu').read_text())['poses'], np.float32)
            if poses is not None:
                w.write_state({entity: {'root_pose': poses, 'root_twist': np.zeros((n, 6))}})
                w.step()
            if enabled:
                rows = read(w, touch_steps=ticks if name == 'touch' else None,
                            expected_points={'pieces': 8, 'box': 4}.get(name))
                result = dict(q=q, poses=None if poses is None else poses.tolist(), names=w.contact_pair_names, rows=rows)
                target.with_suffix('.' + mode).write_text(json.dumps(result, indent=2))
                print('result', name, mode, n, len(result['names']), result['rows'][0], flush=True)
            if mode == 'newton' and benchmark:
                samples[enabled].extend(bench(w))
                values = samples[enabled]
                print('bench', target.name, enabled, len(values), np.percentile(values, [25, 50, 75]), flush=True)
                target.with_suffix('.on' if enabled else '.off').write_text(json.dumps(values))
        finally:
            w.close()


def bench(w):
    import torch

    for _ in range(600):
        w.step()
    samples = []
    torch.cuda.synchronize()
    for _ in range(12):
        start = time.perf_counter()
        for _ in range(100):
            w.step()
        torch.cuda.synchronize()
        samples.append((time.perf_counter() - start) * 1e4)  # us / step
    return samples


def compare(target, grips):
    cpu, gpu = [json.loads(target.with_suffix('.' + mode).read_text()) for mode in ('cpu', 'newton')]
    assert cpu.get('q') == gpu.get('q') and cpu['poses'] == gpu['poses'], target
    assert cpu['names'] == gpu['names'] and all(link != '?' for _, link, _ in cpu['names']), target
    distances, forces = [], []
    for left, right in zip(cpu['rows'], gpu['rows'], strict=True):
        assert left.keys() == right.keys() and left, (target, left, right)
        for key, (dist, force) in left.items():
            distances.append(abs(dist - right[key][0]))
            forces.append(abs(force - right[key][1]) / max(force, 1.e-8))
    print(target.name, len(distances), 'mm', max(distances) * 1000, '%', max(forces) * 100)
    assert max(distances) <= .0001 and (grips or max(forces) <= .05)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('cpu', 'newton', 'compare'))
    parser.add_argument('cases', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('--rig', nargs='+')
    parser.add_argument('--ticks', type=int, choices=(33, 68), default=33)
    parser.add_argument('--envs', type=int, choices=(1, 8), nargs='+', default=(1, 8))
    suite = parser.add_mutually_exclusive_group()
    suite.add_argument('--grips', action='store_true', help='Compare dynamic finger/object distances and sets')
    suite.add_argument('--fixtures', action='store_true', help='Settled contacts and a between-tick hit')
    parser.add_argument('--benchmark', action='store_true')
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    cases = (dict.fromkeys(FIXTURES, '.') if args.fixtures else json.loads(args.cases.read_text()))
    for name in args.rig or (GRIPS if args.grips else cases):
        for n in args.envs:
            target = args.out / (('grip_' if args.grips else '') + f'{name}_{n}_{args.ticks}')
            if args.mode == 'compare':
                compare(target, args.grips)
            else:
                run(name, Path(cases[name]), args.mode, n, target, args.ticks, args.benchmark, args.grips)


if __name__ == '__main__':
    main()
