"""Exercise published MJCF through Asset.load and the real MJX lifecycle."""
import argparse
import json
from pathlib import Path
from time import perf_counter

import jax
import numpy as np

from unienv_sim import Asset, Pose, RobotSpec, SceneSpec, make_world
from unienv_sim.conformance.scenes import initialize


MODELS = ("franka_fr3/fr3.xml", "universal_robots_ur5e/ur5e.xml", "unitree_go2/go2_mjx.xml")


def probe(root, spec):
    # The authored MJX variant of Go2 is its own canonical source here;
    # the stock model has a different collision model.
    asset = Asset.load(root / spec)
    free = spec.startswith("unitree_go2/")
    scene = SceneSpec(.02, robots=[RobotSpec("robot", asset, fixed_base=not free, base_pose=Pose((0, 0, .45)))])
    start = perf_counter()
    world = initialize(make_world(scene, physics="mjx", num_envs=4, seed=17))
    try:
        initial = world.state()["robot"]
        jax.block_until_ready(initial)
        build_s = perf_counter() - start
        start = perf_counter()
        for _ in range(10):
            world.step()
        stepped = jax.block_until_ready(world.state()["robot"])
        step_s = perf_counter() - start
        assert all(np.isfinite(a).all() for a in stepped.values())
        assert not np.array_equal(stepped["joint_pos"], initial["joint_pos"])
        mask = np.array([True, False, False, True])
        start = perf_counter()
        world.reset(mask=mask)
        reset = jax.block_until_ready(world.state()["robot"])
        reset_s = perf_counter() - start
        for field, vals in reset.items():
            np.testing.assert_allclose(vals[mask], initial[field][mask], rtol=0, atol=1e-6, err_msg=field)
            np.testing.assert_array_equal(vals[~mask], stepped[field][~mask], err_msg=field)
        return dict(model=spec, nq=initial["joint_pos"].shape[-1], bodies=initial["body_pose"].shape[1],
                    build_s=build_s, first_10_steps_s=step_s, reset_s=reset_s)
    finally:
        world.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("menagerie", type=Path)
    parser.add_argument("models", nargs="*", default=MODELS)
    args = parser.parse_args()
    for model in args.models:
        print(json.dumps(probe(args.menagerie, model)), flush=True)
