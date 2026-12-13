"""CPU-only MuJoCo bake. No dependency on MuJoCo at replay time."""

from contextlib import closing
from dataclasses import replace

import numpy as np
from unienv_sim import Pose, SceneSpec, make_world
from unienv_sim.assets import Asset, AssetIR, Box, CollisionGeom, Link
from unienv_sim.scene import ObjectSpec, RobotSpec
from unienv_sim.state.fields import JOINT_POS, ROOT_POSE, ROOT_TWIST
from unienv_sim_assets import load
from unienv_sim_assets.layout import Placement, passive_prop_joints
from unienv_sim_collection.scenes.rooms import baked_asset


def stable(initial, previous, pose, velocity):
    return (
        np.isfinite(pose).all()
        and np.linalg.norm(pose[:3] - initial[:3]) < 0.025
        and abs(pose[3:] @ initial[3:]) > 0.995
        and np.linalg.norm(pose[:3] - previous[:3]) < 0.001
        and abs(pose[3:] @ previous[3:]) > 0.99999
        and np.linalg.norm(velocity[:3]) < 0.015
        and np.linalg.norm(velocity[3:]) < 0.05
    )


def stable_joints(joints, samples):
    # Check the whole hold: a swinging lid can pass through the same angle twice.
    tolerances = [0.002 if j.type == 'prismatic' else 0.05 for j in joints]
    return np.all(np.ptp(samples, axis=0) <= tolerances)


def settle(scene, placements):
    import mujoco

    width, depth, _ = scene['size']
    floor = CollisionGeom('floor', Box((width, depth, 0.1)), Pose((0.0, 0.0, -0.05)))
    base = Asset(AssetIR('floor', 'base', (Link('base', collisions=(floor,)),)))
    objects, robots = [ObjectSpec('shell', base, fixed=True)], []
    assets, initial, props = {}, {}, {}
    for p in placements:
        if p.item.ref not in assets:
            src = baked_asset(load(p.item.ref, offline=True), p.item.physics)
            # Preserve actual collision geometry, joints and contacts. Don't
            # upload textures or build render meshes just to run dynamics.
            ir = src.ir
            assets[p.item.ref] = Asset(replace(ir, links=tuple(replace(l, visuals=()) for l in ir.links)))
        asset = assets[p.item.ref]
        pose = Pose(tuple(p.position), p.quat)
        if p.item.kind == 'fixture' and asset.ir.movable_joints:
            joints = Placement(p.name, p.item.ref, pose, 0.0, p.initial_open or {}).initial_positions(asset.ir)
            robots.append(
                RobotSpec(p.name, asset, base_pose=pose, fixed_base=True, initial_joint_positions=joints)
            )
        else:
            if asset.ir.movable_joints:
                if p.item.fixed:
                    raise ValueError(f'{p.name}: articulated objects must be dynamic')
                props[p.name] = passive_prop_joints(asset.ir)
            objects.append(ObjectSpec(p.name, asset, pose=pose, fixed=p.item.fixed))
        if not p.item.fixed:
            initial[p.name] = np.array([*pose.position, *pose.quat])
    spec = SceneSpec(0.01, objects=objects, robots=robots)
    with closing(make_world(spec, physics='mujoco', device='cpu', seed=0)) as world:
        world.reload(seed=0)
        world.reload_stage2()
        world.after_reload()
        for _ in range(250):
            world.step()
        state = world.state()
        previous = {name: np.array(state[name][ROOT_POSE][0], copy=True) for name in initial}
        samples = {name: [state[name][JOINT_POS][0].copy()] for name in props}
        for _ in range(100):
            world.step()
            if samples:
                state = world.state()
                for name, trace in samples.items():
                    trace.append(state[name][JOINT_POS][0].copy())
        state = world.state()
        result = []
        for p in placements:
            if p.item.fixed:
                result.append(p)
                continue
            if p.name in samples and not stable_joints(props[p.name], samples[p.name]):
                continue
            values = state[p.name]
            pose = np.asarray(values[ROOT_POSE][0], dtype=float)
            if stable(initial[p.name], previous[p.name], pose, np.asarray(values[ROOT_TWIST][0])):
                result.append(
                    replace(p, position=pose[:3].copy(), quat=tuple(pose[3:] / np.linalg.norm(pose[3:])))
                )
    if initial and not any(not p.item.fixed for p in result):
        raise ValueError('No dynamic objects stayed upright and stationary during MuJoCo settle')
    return result, mujoco.__version__
