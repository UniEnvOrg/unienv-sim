"""Loaded gravity check for single-actor articulated fixtures."""
from math import isfinite

import numpy as np

from .. import ObjectSpec, Pose, RobotSpec, SceneSpec, make_world
from ..conformance.scenes import host as to_host, initialize


def fixed_root_drop(asset, backend, *, device=None, host=None, seed=0, duration=.25, options=None, control_dt=.02):
    """Measure physical root readback during a fixed-base build under gravity.

    Sample the physical link, not the scene anchor's root state. Do not add a
    floor: it could catch a wrongly free chassis and mask the regression.
    """
    ir = asset.intrinsic_ir
    base = ir.standalone_scene_base
    if not any(j is not ir.scene_base_joint for j in ir.movable_joints):
        return {'status': 'skipped', 'detail': 'no internal moving joints'}
    if ir.scene_base and base is None:
        return {'status': 'skipped', 'detail': 'anchored scene containing a separate floating actor'}
    actor = base.child if base else ir.root
    pose = Pose((.1, -.2, .8))
    scene = (SceneSpec(control_dt, robots=[RobotSpec('fixture', asset, base_pose=pose, fixed_base=True)])
             if asset.intrinsic_scale == 1 and asset.intrinsic_mass is None else SceneSpec(control_dt, objects=[ObjectSpec('fixture', asset, pose=pose, fixed=True)]))
    world = make_world(scene, physics=backend, render=False, device=device, physics_host=host, seed=seed, options=options)
    try:
        initialize(world, seed=seed)
        # A client-side asset_ir can still describe the authored free base.
        # The host publishes the actual body order and movable joints after welding.
        adapter = world._composed_world
        index = world.index['fixture']
        k = index.body_names.index(actor)
        if host is not None:
            exposed = base is not None and base.name in index.joint_names
        else:
            exposed = world.asset_ir('fixture').standalone_scene_base is not None
        from ..state import fields
        from ._loaded_model import link_poses

        def observed():
            state = world.state()['fixture']
            if fields.BODY_POSE in state:
                return np.asarray(to_host(state[fields.BODY_POSE]))[0, k].astype(float)
            # Isaac's public state may omit body poses; use the same native
            # observation as the loaded audit, never a canonical FK guess.
            poses = adapter._loaded_parity('fixture', 'poses') if host is not None else link_poses(adapter, 'fixture')
            if poses is None:
                raise ValueError('backend does not report physical link poses')
            return np.asarray(poses[actor] if isinstance(poses, dict) else np.asarray(poses)[:, k])[0]

        first = observed()
        elapsed, max_shift, max_rotation = 0., 0., 0.
        while elapsed < duration:
            step = world.step()
            if not isfinite(step) or step <= 0.:
                raise ValueError('invalid step duration in fixed-root gravity check')
            elapsed += step
            now = observed()
            if not np.isfinite(now).all() or not np.isfinite(first).all():
                return {'status': 'failed', 'detail': 'nonfinite physical root pose'}
            max_shift = max(max_shift, float(np.linalg.norm(now[:3] - first[:3])))
            q = now[3:] / np.linalg.norm(now[3:])
            q0 = first[3:] / np.linalg.norm(first[3:])
            max_rotation = max(max_rotation, float(4. * np.arctan2(min(np.linalg.norm(q - q0), np.linalg.norm(q + q0)),
                                                                max(np.linalg.norm(q - q0), np.linalg.norm(q + q0)))))
        ok = max_shift <= 1e-4 and max_rotation <= 1e-3 and not exposed
        return {'status': 'passed' if ok else 'failed', 'link': actor, 'elapsed_s': elapsed,
                'max_shift_m': max_shift, 'max_rotation_rad': max_rotation,
                'exposed_free_placement': exposed}
    finally:
        world.close()
