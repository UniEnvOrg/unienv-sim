"""Measure split pose synchronization separately from camera rendering."""
import argparse
import json
from statistics import median
from time import perf_counter

import jax
import numpy as np

from unienv_sim import CameraSpec, Intrinsics, ObjectSpec, Pose, SceneSpec, make_world
from unienv_sim.conformance.scenes import asset, host, initialize


def probe(name, n, repeats):
    scene = SceneSpec(.02, cameras=[CameraSpec("front", (64, 48), Intrinsics(50, 50, 31.5, 23.5),
                        outputs={"depth": None})], objects=[ObjectSpec("box", asset("box.urdf"), pose=Pose((0, 0, 1)))])
    world = initialize(make_world(scene, physics="mjx", render=name, num_envs=n))
    try:
        pipe = world.render_pipeline
        renderer = pipe.renderers[name]
        if name == "mjwarp":
            import torch
            wait = lambda: torch.cuda.synchronize(renderer.device)
        else:
            wait = lambda: None
        world.step()
        snapshot = jax.block_until_ready(world.state())
        src = snapshot["box"]["body_pose"]
        if name == "mjwarp":
            native = renderer._tensor(src)
            same_ptr = native.is_cuda and native.data_ptr() == src.unsafe_buffer_pointer()
        else:
            same_ptr = False
        renderer.sync(snapshot)
        jax.block_until_ready(pipe.render(["front"]))
        wait()
        sync_s, render_s = [], []
        for _ in range(repeats):
            start = perf_counter()
            # Only sync sees the device snapshot here. CPU MuJoCo deliberately
            # materializes NumPy arrays; MJWarp consumes the DLPack buffer.
            renderer.sync(snapshot)
            wait()
            sync_s.append(perf_counter() - start)
            start = perf_counter()
            frame = pipe.render(["front"])["front"]["depth"]
            # Both backends may return native arrays, not JAX arrays.
            wait()
            jax.block_until_ready(frame)
            render_s.append(perf_counter() - start)
        np.testing.assert_allclose(host(frame)[:, 24, 32], np.asarray(src[:, 0, 2])-.09, atol=.002)
        return {"renderer": name, "rows": n, "same_buffer": bool(same_ptr),
                "sync_ms": 1000*median(sync_s), "pipeline_depth_ms": 1000*median(render_s)}
    finally:
        world.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=30)
    parser.add_argument("--rows", type=int, nargs="+", default=[1, 64])
    args = parser.parse_args()
    for count in args.rows:
        for backend in ("mjwarp", "mujoco"):
            print(json.dumps(probe(backend, count, args.repeats)), flush=True)
